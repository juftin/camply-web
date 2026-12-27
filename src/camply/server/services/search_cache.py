"""
Optional Valkey-backed response cache for public search endpoints.

Uses ``redis.asyncio`` when the ``distributed`` extra is installed and the
server runs in distributed mode. Any missing dependency or Valkey error
degrades gracefully to direct database queries without failing requests.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeVar
from weakref import WeakKeyDictionary

import structlog
from pydantic import TypeAdapter

from camply.core.search import SEARCH_CACHE_EPOCH_KEY, SEARCH_CACHE_PREFIX
from camply.server.config import RuntimeMode, backend_config
from camply.server.metrics import SEARCH_CACHE_REQUESTS_TOTAL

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

SEARCH_CACHE_TTL_SECONDS = 2_592_000  # 30 days (keeps keys volatile for LFU eviction)
_FAILURE_BACKOFF_SECONDS = 30.0
_SOCKET_TIMEOUT_SECONDS = 0.5

T = TypeVar("T")


@dataclass
class _BackoffState:
    """Track temporary Valkey unavailability without module-level globals."""

    unavailable_until: float = 0.0


_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, Redis] = WeakKeyDictionary()
_backoff = _BackoffState()


def _is_cache_enabled() -> bool:
    """Return True when Valkey search caching should be attempted."""
    if aioredis is None:
        return False
    if backend_config.runtime_mode != RuntimeMode.DISTRIBUTED:
        return False
    if not backend_config.valkey_url:
        return False
    return time.monotonic() >= _backoff.unavailable_until


def _get_client() -> Redis | None:
    """Return a loop-scoped async Redis client, or None when disabled."""
    if not _is_cache_enabled() or aioredis is None:
        return None
    loop = asyncio.get_running_loop()
    client = _clients.get(loop)
    if client is None:
        client = aioredis.Redis.from_url(
            backend_config.valkey_url,
            decode_responses=False,
            socket_timeout=_SOCKET_TIMEOUT_SECONDS,
            socket_connect_timeout=_SOCKET_TIMEOUT_SECONDS,
        )
        _clients[loop] = client
    return client


def _mark_unavailable(exc: Exception) -> None:
    """Temporarily back off Valkey calls after a connection or command error."""
    _backoff.unavailable_until = time.monotonic() + _FAILURE_BACKOFF_SECONDS
    logger.debug(
        "Valkey search cache unavailable; falling back to database",
        error=str(exc),
    )


def build_search_cache_key(
    endpoint: str,
    params: dict[str, Any],
    epoch: str = "0",
) -> str:
    """Build a deterministic Valkey key for an epoch, endpoint, and parameters.

    Parameters
    ----------
    endpoint : str
        Logical search endpoint identifier (for example, ``"search"``).
    params : dict[str, Any]
        Normalized query and filter parameters.
    epoch : str, default="0"
        Catalog invalidation epoch read from Valkey.

    Returns
    -------
    str
        Deterministic Valkey cache key.
    """
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"{SEARCH_CACHE_PREFIX}:{epoch}:{endpoint}:{digest}"


async def _get_epoch(client: Redis) -> str:
    """Fetch the current catalog cache epoch from Valkey (defaults to '0')."""
    raw = await client.get(SEARCH_CACHE_EPOCH_KEY)
    if raw is None:
        return "0"
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace") or "0"
    return str(raw) or "0"


async def cached_search(
    endpoint: str,
    params: dict[str, Any],
    adapter: TypeAdapter[T],
    loader: Callable[[], Awaitable[T]],
) -> T:
    """Return a cached search response or compute, cache, and return it.

    Captures the catalog epoch once before calling ``loader`` so an
    in-flight catalog sync cannot cause pre-sync results to be stored
    under the new epoch.

    Parameters
    ----------
    endpoint : str
        Logical search endpoint identifier.
    params : dict[str, Any]
        Normalized query and filter parameters.
    adapter : TypeAdapter[T]
        Pydantic ``TypeAdapter`` for JSON serialization and validation.
    loader : Callable[[], Awaitable[T]]
        Async factory invoked on cache miss or Valkey unavailability.

    Returns
    -------
    T
        Deserialized cached response or freshly loaded response.
    """
    client = _get_client()
    cache_key: str | None = None
    if client is None:
        SEARCH_CACHE_REQUESTS_TOTAL.labels(result="bypass").inc()
    else:
        try:
            epoch = await _get_epoch(client)
            cache_key = build_search_cache_key(endpoint, params, epoch=epoch)
            raw = await client.getex(cache_key, ex=SEARCH_CACHE_TTL_SECONDS)
        except (RedisError, OSError, TimeoutError) as exc:
            _mark_unavailable(exc)
            SEARCH_CACHE_REQUESTS_TOTAL.labels(result="error").inc()
            client = None
            raw = None
        if raw is not None:
            try:
                parsed = adapter.validate_json(raw)
            except Exception as exc:
                logger.debug(
                    "Failed to deserialize cached search payload",
                    key=cache_key,
                    error=str(exc),
                )
                SEARCH_CACHE_REQUESTS_TOTAL.labels(result="error").inc()
            else:
                SEARCH_CACHE_REQUESTS_TOTAL.labels(result="hit").inc()
                return parsed
        elif client is not None:
            SEARCH_CACHE_REQUESTS_TOTAL.labels(result="miss").inc()

    result = await loader()

    if client is not None and cache_key is not None and _is_cache_enabled():
        try:
            payload = adapter.dump_json(result)
            await client.set(cache_key, payload, ex=SEARCH_CACHE_TTL_SECONDS)
        except (RedisError, OSError, TimeoutError) as exc:
            _mark_unavailable(exc)
            SEARCH_CACHE_REQUESTS_TOTAL.labels(result="error").inc()

    return result


async def close_search_cache() -> None:
    """Close any loop-scoped Valkey clients created for search caching."""
    clients = list(_clients.values())
    _clients.clear()
    for client in clients:
        try:
            await client.aclose()
        except Exception:
            logger.debug(
                "Ignoring error while closing Valkey search cache client", exc_info=True
            )


def reset_search_cache() -> None:
    """Reset in-memory client registry and failure backoff (for tests)."""
    _clients.clear()
    _backoff.unavailable_until = 0.0
