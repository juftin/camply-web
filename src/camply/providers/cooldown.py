"""
Shared in-process per-provider cooldown gate, Retry-After parsing, and pacing.

Coordinates HTTP 429 cooldown windows, bounded in-flight concurrency, and
optional minimum start-interval spacing across concurrent requests and provider
instances within a process without external infrastructure.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from weakref import ReferenceType, WeakKeyDictionary, ref

import structlog

from camply.providers.transport_config import (
    DEFAULT_PROVIDER_MAX_CONCURRENCY,
    DEFAULT_PROVIDER_MAX_COOLDOWN_SECONDS,
    DEFAULT_PROVIDER_MIN_INTERVAL_SECONDS,
    TransportEvent,
    emit_transport_event,
)

logger = structlog.getLogger(__name__)


def _parse_http_date_delta(cleaned: str, now_utc: datetime | None) -> float | None:
    """Parse an RFC 9110 HTTP-date string into a UTC delta in seconds."""
    try:
        parsed_dt = parsedate_to_datetime(cleaned)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None

    if parsed_dt is None:
        return None

    if parsed_dt.tzinfo is None:
        parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)

    reference = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)

    return (parsed_dt - reference).total_seconds()


def parse_retry_after(
    raw_header: str | None,
    *,
    max_seconds: float,
    now_utc: datetime | None = None,
) -> float | None:
    """
    Parse an HTTP ``Retry-After`` header in delta-seconds or RFC 9110 HTTP-date format.

    Parameters
    ----------
    raw_header : str | None
        Raw ``Retry-After`` header value from an HTTP response.
    max_seconds : float
        Upper clamp in seconds so extreme upstream headers cannot stall workers.
    now_utc : datetime | None, optional
        Reference UTC timestamp for deterministic testing of HTTP-date headers.

    Returns
    -------
    float | None
        Positive clamped delay in seconds, or ``None`` when the header is missing,
        unparseable, non-finite, or non-positive.
    """
    cleaned = raw_header.strip() if raw_header is not None else ""
    if not cleaned:
        return None

    delay: float | None
    try:
        delay = float(cleaned)
    except ValueError:
        delay = _parse_http_date_delta(cleaned, now_utc)

    if delay is None or not math.isfinite(delay) or delay <= 0.0:
        return None
    return min(delay, max_seconds)


class ProviderCooldownGate:
    """
    In-process shared cooldown, concurrency cap, and pacing gate for one provider.

    Pending and active attempts share a semaphore in their event loop.
    Weak references to both keys and values let a contended semaphore and its
    bound loop be collected when attempts finish.

    Parameters
    ----------
    provider_name : str
        Concrete provider class name (e.g., ``RecreationGovProvider``).
    max_concurrency : int, optional
        Maximum concurrent in-flight upstream requests (``0`` disables the cap).
    min_interval_seconds : float, optional
        Minimum spacing in seconds between outgoing request starts (``0.0`` disables).
    max_cooldown_seconds : float, optional
        Maximum single cooldown window in seconds (default ``60.0``).
    """

    def __init__(
        self,
        provider_name: str,
        max_concurrency: int = DEFAULT_PROVIDER_MAX_CONCURRENCY,
        min_interval_seconds: float = DEFAULT_PROVIDER_MIN_INTERVAL_SECONDS,
        max_cooldown_seconds: float = DEFAULT_PROVIDER_MAX_COOLDOWN_SECONDS,
    ) -> None:
        self.provider_name = provider_name
        self.max_concurrency = max_concurrency
        self.min_interval_seconds = min_interval_seconds
        self.max_cooldown_seconds = max_cooldown_seconds
        self._cooldown_until: float = 0.0
        self._last_request_at: float = -math.inf
        self._semaphores: WeakKeyDictionary[
            asyncio.AbstractEventLoop, ReferenceType[asyncio.Semaphore]
        ] = WeakKeyDictionary()

    @property
    def cooldown_until(self) -> float:
        """Return the current monotonic cooldown deadline."""
        return self._cooldown_until

    def remaining_cooldown(self) -> float:
        """Return remaining active cooldown seconds (``0.0`` when idle)."""
        return max(0.0, self._cooldown_until - time.monotonic())

    def reset(self) -> None:
        """Clear cooldown and pacing timestamps (primarily for tests)."""
        self._cooldown_until = 0.0
        self._last_request_at = -math.inf

    def trigger_cooldown(self, delay_seconds: float, *, reason: str = "429") -> float:
        """
        Extend the provider's shared cooldown deadline monotonically.

        Parameters
        ----------
        delay_seconds : float
            Requested cooldown delay in seconds before clamping.
        reason : str, optional
            Low-cardinality trigger reason (default ``"429"``).

        Returns
        -------
        float
            Clamped delay in seconds applied to the candidate deadline.
        """
        if not math.isfinite(delay_seconds) or delay_seconds <= 0.0:
            return 0.0
        clamped = min(delay_seconds, self.max_cooldown_seconds)
        candidate = time.monotonic() + clamped
        if candidate > self._cooldown_until:
            self._cooldown_until = candidate
            logger.warning(
                "Provider cooldown triggered",
                provider=self.provider_name,
                delay_seconds=round(clamped, 3),
                reason=reason,
            )
        return clamped

    async def wait_for_cooldown(self, *, reason: str = "429") -> float:
        """
        Wait until any active shared cooldown deadline has elapsed.

        Returns
        -------
        float
            Total seconds slept across all observed cooldown extensions.
        """
        total_waited = 0.0
        while True:
            remaining = self._cooldown_until - time.monotonic()
            if remaining <= 0.0:
                return total_waited
            logger.debug(
                "Provider cooldown active; waiting",
                provider=self.provider_name,
                delay_seconds=round(remaining, 3),
                reason=reason,
            )
            emit_transport_event(
                TransportEvent(
                    kind="cooldown_wait",
                    provider=self.provider_name,
                    reason=reason,
                    delay_seconds=remaining,
                )
            )
            await asyncio.sleep(remaining)
            total_waited += remaining

    @asynccontextmanager
    async def slot(self, *, wait_cooldown: bool = True) -> AsyncIterator[None]:
        """Admit an attempt after checking cooldown and pacing at dispatch."""
        semaphore = self._get_semaphore()
        while True:
            if wait_cooldown:
                await self.wait_for_cooldown()
            if semaphore is not None:
                await semaphore.acquire()
            try:
                if wait_cooldown and self.remaining_cooldown() > 0.0:
                    continue
                now = time.monotonic()
                pacing_wait = self._last_request_at + self.min_interval_seconds - now
                if pacing_wait <= 0.0:
                    self._last_request_at = now
                    yield
                    return
            finally:
                if semaphore is not None:
                    semaphore.release()
            await asyncio.sleep(pacing_wait)

    def _get_semaphore(self) -> asyncio.Semaphore | None:
        """Return the loop-scoped concurrency semaphore, or ``None`` if uncapped."""
        if self.max_concurrency <= 0:
            return None
        loop = asyncio.get_running_loop()
        reference = self._semaphores.get(loop)
        semaphore = reference() if reference is not None else None
        if semaphore is None:
            semaphore = asyncio.Semaphore(self.max_concurrency)
            self._semaphores[loop] = ref(semaphore)
        return semaphore
