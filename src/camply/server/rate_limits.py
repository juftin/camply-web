"""Expiring fixed-window rate limits and alert cooldowns with graceful Valkey fallback."""

from __future__ import annotations

import asyncio
import hashlib
import math
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING, Any, Protocol, cast
from weakref import WeakKeyDictionary

import structlog

from camply.server.config import BackendConfig, RuntimeMode
from camply.server.metrics import API_RATE_LIMIT_FALLBACKS_TOTAL

try:
    import redis.asyncio as aioredis
    from redis.exceptions import RedisError
except ModuleNotFoundError as exc:
    if exc.name not in ("redis", "redis.asyncio"):
        raise
    aioredis = None  # type: ignore[assignment]
    RedisError = Exception  # type: ignore[assignment,misc]

if TYPE_CHECKING:
    from redis.asyncio import Redis

logger = structlog.getLogger(__name__)

MAX_MEMORY_BUCKETS = 16_384
MAX_COOLDOWN_KEYS = 1024
VALKEY_TIMEOUT_SECONDS = 0.5
VALKEY_BACKOFF_SECONDS = 30.0
DEFAULT_FALLBACK_DIVISOR = 2

_CONSUME_LUA = """
local count = tonumber(redis.call("GET", KEYS[1]) or "0")
if count >= tonumber(ARGV[1]) then
    return math.max(1, redis.call("PTTL", KEYS[1]))
end
if count == 0 then
    redis.call("SET", KEYS[1], 1, "PX", ARGV[2])
else
    redis.call("INCR", KEYS[1])
end
return 0
"""


@dataclass(frozen=True)
class Policy:
    """Stable scope label, request budget, and fixed window length in seconds."""

    scope: str
    limit: int
    window: int


class RateLimits(Protocol):
    """Contract for fixed-window request quotas and distributed cooldown keys."""

    async def consume(self, policy: Policy, subject: str) -> int:
        """Return 0 when admitted or a positive ``Retry-After`` delay in seconds."""

    async def try_acquire_cooldown(self, key: str, ttl_seconds: int) -> bool:
        """Return True once per ``ttl_seconds`` window for ``key``."""

    async def close(self) -> None:
        """Release underlying connections on shutdown."""


@dataclass
class _Window:
    """Mutable request counter and monotonic expiration timestamp for one bucket."""

    count: int
    expires: float


_MAX_EXPIRED_SWEEP = 4


def _evict_lru(
    store: OrderedDict[Any, Any],
    capacity: int,
    is_expired: Callable[[Any], bool],
) -> None:
    """Bound ``store`` in O(1) time by pruning a few oldest expired entries then LRU."""
    if len(store) < capacity:
        return
    for _ in range(_MAX_EXPIRED_SWEEP):
        if not store:
            return
        oldest_key, oldest_value = next(iter(store.items()))
        if not is_expired(oldest_value):
            break
        del store[oldest_key]
    while len(store) >= capacity:
        store.popitem(last=False)


class MemoryRateLimits:
    """Thread-safe bounded LRU fixed-window limiter that never fails closed with 503."""

    def __init__(
        self,
        max_buckets: int = MAX_MEMORY_BUCKETS,
        max_cooldowns: int = MAX_COOLDOWN_KEYS,
    ) -> None:
        self._capacity = max(1, max_buckets)
        self._max_cooldowns = max(1, max_cooldowns)
        self._windows: OrderedDict[tuple[str, str], _Window] = OrderedDict()
        self._cooldowns: OrderedDict[str, float] = OrderedDict()
        self._lock = Lock()

    def _evict_windows(self, now: float) -> None:
        """Drop expired oldest entries, then LRU-evict if still at capacity."""
        _evict_lru(self._windows, self._capacity, lambda window: window.expires <= now)

    async def consume(self, policy: Policy, subject: str) -> int:
        """Consume one unit from the fixed window for ``(policy.scope, subject)``."""
        key = (policy.scope, subject)
        with self._lock:
            now = time.monotonic()
            window = self._windows.get(key)
            if window is not None and window.expires <= now:
                del self._windows[key]
                window = None
            if window is None:
                self._evict_windows(now)
                window = _Window(count=0, expires=now + policy.window)
                self._windows[key] = window
            else:
                self._windows.move_to_end(key)
            if window.count >= policy.limit:
                return max(1, math.ceil(window.expires - now))
            window.count += 1
            return 0

    async def try_acquire_cooldown(self, key: str, ttl_seconds: int) -> bool:
        """Acquire an in-process cooldown token for ``ttl_seconds``."""
        if ttl_seconds <= 0:
            return True
        with self._lock:
            now = time.monotonic()
            expires = self._cooldowns.get(key)
            if expires is not None and expires > now:
                return False
            _evict_lru(
                self._cooldowns,
                self._max_cooldowns,
                lambda exp: exp <= now,
            )
            self._cooldowns[key] = now + ttl_seconds
            self._cooldowns.move_to_end(key)
            return True

    async def close(self) -> None:
        """Release no external resources."""


class ValkeyRateLimits:
    """Shared Valkey limiter with automatic backoff and stricter local fallback."""

    def __init__(
        self,
        url: str,
        *,
        fallback: MemoryRateLimits | None = None,
        failure_backoff_seconds: float = VALKEY_BACKOFF_SECONDS,
        fallback_divisor: int = DEFAULT_FALLBACK_DIVISOR,
    ) -> None:
        """Initialize a Valkey-backed rate limiter with local fallback.

        Parameters
        ----------
        url : str
            Valkey/Redis connection URL for shared quota counters.
        fallback : MemoryRateLimits | None, default=None
            Optional in-process limiter used during Valkey outages.
        failure_backoff_seconds : float, default=30.0
            Duration to bypass Valkey after a connection or command error.
        fallback_divisor : int, default=2
            Divisor applied to policy limits per worker while degraded.
        """
        if aioredis is None:
            raise RuntimeError(
                "Valkey API quotas require installing 'camply-web[distributed]'."
            )
        self._url = url
        self._fallback = fallback or MemoryRateLimits()
        self._failure_backoff_seconds = failure_backoff_seconds
        self._fallback_divisor = max(1, fallback_divisor)
        self._unavailable_until = 0.0
        self._clients: WeakKeyDictionary[asyncio.AbstractEventLoop, Redis] = (
            WeakKeyDictionary()
        )

    def _get_client(self) -> Redis | None:
        """Return a loop-scoped async Redis client unless currently backed off."""
        if aioredis is None or time.monotonic() < self._unavailable_until:
            return None
        loop = asyncio.get_running_loop()
        client = self._clients.get(loop)
        if client is None:
            client = aioredis.Redis.from_url(
                self._url,
                socket_connect_timeout=VALKEY_TIMEOUT_SECONDS,
                socket_timeout=VALKEY_TIMEOUT_SECONDS,
                max_connections=64,
            )
            self._clients[loop] = client
        return client

    def _mark_unavailable(self, exc: Exception) -> None:
        """Back off Valkey calls briefly and record the degradation metric."""
        self._unavailable_until = time.monotonic() + self._failure_backoff_seconds
        API_RATE_LIMIT_FALLBACKS_TOTAL.inc()
        logger.warning(
            "Valkey rate limiter unavailable; degrading to per-worker memory limits",
            error_type=type(exc).__name__,
            backoff_seconds=self._failure_backoff_seconds,
        )

    def _fallback_policy(self, policy: Policy) -> Policy:
        """Tighten limits per worker while Valkey is unavailable."""
        return Policy(
            scope=policy.scope,
            limit=max(1, policy.limit // self._fallback_divisor),
            window=policy.window,
        )

    async def consume(self, policy: Policy, subject: str) -> int:
        """Consume one request via Valkey Lua script, falling back cleanly on outage."""
        client = self._get_client()
        if client is None:
            API_RATE_LIMIT_FALLBACKS_TOTAL.inc()
            return await self._fallback.consume(self._fallback_policy(policy), subject)

        digest = hashlib.sha256(subject.encode("utf-8")).hexdigest()
        key = f"camply:api-quota:{policy.scope}:{digest}"
        try:
            async with asyncio.timeout(VALKEY_TIMEOUT_SECONDS):
                remaining = await cast(
                    Awaitable[object],
                    client.eval(
                        _CONSUME_LUA, 1, key, policy.limit, policy.window * 1000
                    ),
                )
        except (RedisError, OSError, TimeoutError) as exc:
            self._mark_unavailable(exc)
            return await self._fallback.consume(self._fallback_policy(policy), subject)

        if not isinstance(remaining, int) or remaining < 0:
            self._mark_unavailable(RuntimeError("Invalid Valkey rate-limit response"))
            return await self._fallback.consume(self._fallback_policy(policy), subject)
        return math.ceil(remaining / 1000)

    async def try_acquire_cooldown(self, key: str, ttl_seconds: int) -> bool:
        """Acquire a shared cooldown token in Valkey with local fallback."""
        if ttl_seconds <= 0:
            return True
        client = self._get_client()
        if client is None:
            return await self._fallback.try_acquire_cooldown(key, ttl_seconds)
        namespaced = f"camply:cooldown:{key}"
        try:
            async with asyncio.timeout(VALKEY_TIMEOUT_SECONDS):
                acquired = await client.set(namespaced, "1", nx=True, ex=ttl_seconds)
                return bool(acquired)
        except (RedisError, OSError, TimeoutError) as exc:
            self._mark_unavailable(exc)
            return await self._fallback.try_acquire_cooldown(key, ttl_seconds)

    async def close(self) -> None:
        """Close all loop-scoped Valkey connections."""
        clients = list(self._clients.values())
        self._clients.clear()
        for client in clients:
            try:
                await client.aclose()
            except Exception:
                logger.debug(
                    "Ignoring error while closing Valkey rate-limit client",
                    exc_info=True,
                )


def build_rate_limits(config: BackendConfig) -> RateLimits:
    """Construct the configured rate-limit backend for the current runtime."""
    url = config.rate_limit_valkey_url or config.valkey_url
    if config.api_rate_limit_storage == "valkey":
        return ValkeyRateLimits(url=url)
    if (
        config.api_rate_limit_storage == "auto"
        and config.runtime_mode == RuntimeMode.DISTRIBUTED
        and aioredis is not None
        and bool(url)
    ):
        return ValkeyRateLimits(url=url)
    return MemoryRateLimits()
