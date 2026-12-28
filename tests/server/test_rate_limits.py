"""Unit tests for bounded LRU MemoryRateLimits and resilient ValkeyRateLimits."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from camply.server.config import BackendConfig, RuntimeMode
from camply.server.rate_limits import (
    MemoryRateLimits,
    Policy,
    ValkeyRateLimits,
    build_rate_limits,
)


@pytest.mark.asyncio
async def test_memory_rate_limits_fixed_window_and_expiry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Counters allow up to limit, return positive Retry-After, and reset on expiry."""
    now = 100.0
    monkeypatch.setattr("camply.server.rate_limits.time.monotonic", lambda: now)

    limiter = MemoryRateLimits(max_buckets=16)
    policy = Policy("test", limit=2, window=10)

    assert await limiter.consume(policy, "client-a") == 0
    assert await limiter.consume(policy, "client-a") == 0
    retry = await limiter.consume(policy, "client-a")
    assert retry == 10
    assert await limiter.consume(policy, "client-b") == 0

    now = 111.0
    assert await limiter.consume(policy, "client-a") == 0


@pytest.mark.asyncio
async def test_memory_rate_limits_lru_eviction_never_raises_503() -> None:
    """Saturating bucket capacity evicts least-recently-used entries cleanly."""
    limiter = MemoryRateLimits(max_buckets=3)
    policy = Policy("discovery", limit=1, window=60)

    assert await limiter.consume(policy, "ip-1") == 0
    assert await limiter.consume(policy, "ip-2") == 0
    assert await limiter.consume(policy, "ip-3") == 0
    # Touch ip-1 so ip-2 becomes least-recently-used (though ip-1 is blocked).
    assert await limiter.consume(policy, "ip-1") > 0
    # Adding ip-4 evicts ip-2 rather than failing closed.
    assert await limiter.consume(policy, "ip-4") == 0
    # ip-2 got evicted and starts fresh; ip-1 remained tracked.
    assert await limiter.consume(policy, "ip-1") > 0


@pytest.mark.asyncio
async def test_memory_cooldown_suppresses_repeats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """try_acquire_cooldown admits once per TTL window."""
    now = 50.0
    monkeypatch.setattr("camply.server.rate_limits.time.monotonic", lambda: now)
    limiter = MemoryRateLimits()

    assert await limiter.try_acquire_cooldown("alerts", 300) is True
    assert await limiter.try_acquire_cooldown("alerts", 300) is False
    now = 351.0
    assert await limiter.try_acquire_cooldown("alerts", 300) is True


@pytest.mark.asyncio
async def test_valkey_rate_limits_evaluates_lua_and_converts_pttl() -> None:
    """Valkey limiter returns 0 on admit and ceil(ms/1000) when rejected."""
    client = MagicMock()
    client.eval = AsyncMock(side_effect=[0, 2300])
    client.set = AsyncMock(side_effect=[True, False])
    client.aclose = AsyncMock()

    limiter = ValkeyRateLimits("redis://unused:6379/0")
    limiter._get_client = lambda: client  # type: ignore[method-assign]
    policy = Policy("discovery", limit=10, window=60)

    assert await limiter.consume(policy, "203.0.113.1") == 0
    assert await limiter.consume(policy, "203.0.113.1") == 3
    assert await limiter.try_acquire_cooldown("alert", 300) is True
    assert await limiter.try_acquire_cooldown("alert", 300) is False


@pytest.mark.asyncio
async def test_valkey_rate_limits_degrades_to_halved_local_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valkey errors trigger backoff and enforce halved per-worker memory limits."""
    now = 10.0
    monkeypatch.setattr("camply.server.rate_limits.time.monotonic", lambda: now)

    failing = MagicMock()
    failing.eval = AsyncMock(side_effect=OSError("connection refused"))
    failing.set = AsyncMock(side_effect=OSError("connection refused"))

    limiter = ValkeyRateLimits(
        "redis://unused:6379/0",
        failure_backoff_seconds=30.0,
        fallback_divisor=2,
    )
    limiter._get_client = lambda: (  # type: ignore[method-assign]
        None if now < limiter._unavailable_until else failing
    )
    policy = Policy("discovery", limit=4, window=60)

    # First call hits Valkey error, backs off, and uses halved limit (2).
    assert await limiter.consume(policy, "203.0.113.9") == 0
    assert failing.eval.await_count == 1
    assert await limiter.consume(policy, "203.0.113.9") == 0
    assert failing.eval.await_count == 1
    assert await limiter.consume(policy, "203.0.113.9") > 0

    # After backoff expires, Valkey is queried again.
    now = 45.0
    healthy = MagicMock()
    healthy.eval = AsyncMock(return_value=0)
    limiter._get_client = lambda: healthy  # type: ignore[method-assign]
    assert await limiter.consume(policy, "203.0.113.9") == 0
    healthy.eval.assert_awaited_once()


def test_build_rate_limits_respects_storage_and_runtime_mode() -> None:
    """Standalone and memory mode select MemoryRateLimits; distributed uses Valkey."""
    standalone = BackendConfig(
        runtime_mode=RuntimeMode.STANDALONE, api_rate_limit_storage="auto"
    )
    assert isinstance(build_rate_limits(standalone), MemoryRateLimits)

    mem_override = BackendConfig(
        runtime_mode=RuntimeMode.DISTRIBUTED, api_rate_limit_storage="memory"
    )
    assert isinstance(build_rate_limits(mem_override), MemoryRateLimits)

    distributed = BackendConfig(
        runtime_mode=RuntimeMode.DISTRIBUTED,
        api_rate_limit_storage="auto",
        rate_limit_valkey_url="redis://custom-rl:6379/0",
    )
    rl = build_rate_limits(distributed)
    assert isinstance(rl, ValkeyRateLimits)
    assert rl._url == "redis://custom-rl:6379/0"
