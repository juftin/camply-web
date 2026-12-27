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
from typing import TYPE_CHECKING, Any, TypeVar
from weakref import WeakKeyDictionary

import structlog
from pydantic import TypeAdapter

from camply.server.config import RuntimeMode, backend_config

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

SEARCH_CACHE_PREFIX = "camply:search:v1"
SEARCH_CACHE_EPOCH_KEY = f"{SEARCH_CACHE_PREFIX}:epoch"
SEARCH_CACHE_TTL_SECONDS = 2_592_000  # 30 days (keeps keys volatile for LFU eviction)
_FAILURE_BACKOFF_SECONDS = 30.0
_SOCKET_TIMEOUT_SECONDS = 0.5

T = TypeVar("T")

_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, Redis] = WeakKeyDictionary()
_state: dict[str, float] = {"unavailable_until": 0.0}


def _is_cache_enabled() -> bool:
    """Return True when Valkey search caching should be attempted."""
    if aioredis is None:
        return False
    if backend_config.runtime_mode != RuntimeMode.DISTRIBUTED:
        return False
    if not backend_config.valkey_url:
        return False
    return time.monotonic() >= _state["unavailable_until"]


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
    _state["unavailable_until"] = time.monotonic() + _FAILURE_BACKOFF_SECONDS
    logger.debug(
        "Valkey search cache unavailable; falling back to database",
        error=str(exc),
    )


def build_search_cache_key(
    endpoint: str,
    params: dict[str, Any],
    epoch: str = "0",
) -> str:
    """Build a deterministic Valkey key for an epoch, endpoint, and normalized params."""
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


async def get_cached_search(
    endpoint: str,
    params: dict[str, Any],
    adapter: TypeAdapter[T],
    ttl_seconds: int = SEARCH_CACHE_TTL_SECONDS,
) -> T | None:
    """Fetch and deserialize a cached search response, refreshing its sliding TTL."""
    if ttl_seconds <= 0:
        return None
    client = _get_client()
    if client is None:
        return None
    try:
        epoch = await _get_epoch(client)
        key = build_search_cache_key(endpoint, params, epoch=epoch)
        raw = await client.getex(key, ex=ttl_seconds)
    except (RedisError, OSError, TimeoutError) as exc:
        _mark_unavailable(exc)
        return None
    if raw is None:
        return None
    try:
        return adapter.validate_json(raw)
    except Exception as exc:
        logger.debug(
            "Failed to deserialize cached search payload", key=key, error=str(exc)
        )
        return None


async def set_cached_search(
    endpoint: str,
    params: dict[str, Any],
    adapter: TypeAdapter[T],
    value: T,
    ttl_seconds: int = SEARCH_CACHE_TTL_SECONDS,
) -> None:
    """Serialize and store a search response in Valkey, ignoring cache errors."""
    if ttl_seconds <= 0:
        return
    client = _get_client()
    if client is None:
        return
    try:
        epoch = await _get_epoch(client)
        key = build_search_cache_key(endpoint, params, epoch=epoch)
        payload = adapter.dump_json(value)
        await client.set(key, payload, ex=ttl_seconds)
    except (RedisError, OSError, TimeoutError) as exc:
        _mark_unavailable(exc)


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
    _state["unavailable_until"] = 0.0
