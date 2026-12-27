"""Tests for optional Valkey-backed search result caching."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from camply.db.models import Search
from camply.server.config import RuntimeMode, backend_config
from camply.server.services import search_cache


class _FakeRedis:
    """In-memory async Redis/Valkey stub for deterministic cache tests."""

    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}
        self.get_calls: list[tuple[str, int | None]] = []
        self.set_calls: list[tuple[str, bytes, int | None]] = []
        self.closed = False

    async def get(self, key: str) -> bytes | None:
        return self.store.get(key)

    async def getex(self, key: str, ex: int | None = None) -> bytes | None:
        self.get_calls.append((key, ex))
        return self.store.get(key)

    async def incr(self, key: str) -> int:
        current = int((self.store.get(key) or b"0").decode("utf-8"))
        nxt = current + 1
        self.store[key] = str(nxt).encode("utf-8")
        return nxt

    async def set(self, key: str, value: bytes, ex: int | None = None) -> bool:
        self.set_calls.append((key, value, ex))
        self.store[key] = value
        return True

    async def aclose(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def _clean_search_cache() -> Generator[None, None, None]:
    """Ensure each test starts and ends with a clean search cache state."""
    search_cache.reset_search_cache()
    yield
    search_cache.reset_search_cache()


def test_build_search_cache_key_normalizes_params() -> None:
    """Equivalent parameter dicts produce identical keys regardless of key order."""
    k1 = search_cache.build_search_cache_key(
        "search", {"term": "yosemite", "limit": 20, "state": "CA"}
    )
    k2 = search_cache.build_search_cache_key(
        "search", {"state": "CA", "limit": 20, "term": "yosemite"}
    )
    k3 = search_cache.build_search_cache_key(
        "explore", {"state": "CA", "limit": 20, "term": "yosemite"}
    )
    assert k1 == k2
    assert k1 != k3
    assert k1.startswith(f"{search_cache.SEARCH_CACHE_PREFIX}:0:search:")


def test_search_uses_valkey_cache_on_repeat_requests(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Second identical search hits Valkey instead of querying the database."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    algo_mock = AsyncMock(return_value=[])
    monkeypatch.setattr(Search, "algorithm", algo_mock)

    first = test_client.get("/api/search", params={"q": "yosemite"})
    assert first.status_code == 200
    assert first.json() == []
    assert algo_mock.await_count == 1
    assert len(fake_redis.set_calls) == 1

    # Alias `query` should hit the same normalized cache key as `q` and refresh TTL.
    second = test_client.get("/api/search", params={"query": "yosemite"})
    assert second.status_code == 200
    assert second.json() == []
    assert algo_mock.await_count == 1
    assert len(fake_redis.get_calls) == 2
    assert fake_redis.get_calls[1][1] == search_cache.SEARCH_CACHE_TTL_SECONDS


def test_search_explore_and_map_endpoints_cache_responses(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explore and map endpoints populate and read from Valkey when available."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    # /api/search/explore
    explore_mock = AsyncMock(return_value=([], 0, {}))
    monkeypatch.setattr(Search, "search", explore_mock)
    assert (
        test_client.get("/api/search/explore", params={"q": "pines"}).status_code == 200
    )
    assert (
        test_client.get("/api/search/explore", params={"q": "pines"}).status_code == 200
    )
    assert explore_mock.await_count == 1

    # /api/search/map/summary
    assert (
        test_client.get("/api/search/map/summary", params={"q": "pines"}).status_code
        == 200
    )
    assert (
        test_client.get("/api/search/map/summary", params={"q": "pines"}).status_code
        == 200
    )

    # /api/search/map
    map_params: dict[str, Any] = {
        "west": -125.0,
        "south": 32.0,
        "east": -114.0,
        "north": 42.0,
        "zoom": 6,
    }
    assert test_client.get("/api/search/map", params=map_params).status_code == 200
    assert test_client.get("/api/search/map", params=map_params).status_code == 200

    # /api/search/map/members
    member_params: dict[str, Any] = {
        "west": -125.0,
        "south": 32.0,
        "east": -114.0,
        "north": 42.0,
        "cell_id": "6:0:0",
    }
    assert (
        test_client.get("/api/search/map/members", params=member_params).status_code
        == 200
    )
    assert (
        test_client.get("/api/search/map/members", params=member_params).status_code
        == 200
    )

    # 1 set per distinct endpoint (4 endpoints above)
    assert len(fake_redis.set_calls) == 4


def test_standalone_mode_skips_valkey(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Standalone mode never attempts to connect to Valkey."""
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.STANDALONE)
    factory = MagicMock()
    monkeypatch.setattr(search_cache.aioredis.Redis, "from_url", factory)

    response = test_client.get("/api/search", params={"q": "pines"})
    assert response.status_code == 200
    factory.assert_not_called()


def test_missing_redis_dependency_degrades_gracefully(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the distributed extra (redis), search falls back to DB cleanly."""
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "aioredis", None)

    response = test_client.get("/api/search/explore", params={"q": "pines"})
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data["items"], list)
    assert isinstance(data["total"], int)


def test_valkey_error_falls_back_and_backs_off(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Valkey connection/command error falls back to DB and triggers backoff."""
    failing_client = MagicMock()
    failing_client.get = AsyncMock(side_effect=OSError("connection refused"))
    failing_client.getex = AsyncMock(side_effect=OSError("connection refused"))
    failing_client.set = AsyncMock(side_effect=OSError("connection refused"))

    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(
        search_cache.aioredis.Redis, "from_url", lambda *a, **kw: failing_client
    )

    first = test_client.get("/api/search", params={"q": "pines"})
    assert first.status_code == 200
    assert failing_client.get.await_count == 1
    # Because get() failed and triggered backoff, set() was skipped as well.
    assert failing_client.set.await_count == 0

    # Subsequent request during backoff window does not call Valkey at all.
    second = test_client.get("/api/search", params={"q": "pines"})
    assert second.status_code == 200
    assert failing_client.get.await_count == 1


def test_epoch_bump_invalidates_cached_search(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bumping the Valkey epoch invalidates prior search cache entries in O(1)."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    algo_mock = AsyncMock(return_value=[])
    monkeypatch.setattr(Search, "algorithm", algo_mock)

    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    assert algo_mock.await_count == 1

    # Simulate catalog sync bumping the shared epoch key.
    fake_redis.store[search_cache.SEARCH_CACHE_EPOCH_KEY] = b"1"
    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    assert algo_mock.await_count == 2


def test_toctou_epoch_bump_during_loader_does_not_poison_new_epoch(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An epoch bump during an in-flight DB query does not write stale data to the new epoch."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    async def _slow_algo(*args: Any, **kwargs: Any) -> list[Any]:
        # Simulate catalog.sync_provider completing while DB query is running.
        fake_redis.store[search_cache.SEARCH_CACHE_EPOCH_KEY] = b"1"
        return []

    algo_mock = AsyncMock(side_effect=_slow_algo)
    monkeypatch.setattr(Search, "algorithm", algo_mock)

    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    assert algo_mock.await_count == 1
    assert len(fake_redis.set_calls) == 1
    # Stored key must belong to pre-query epoch "0", not new epoch "1".
    written_key = fake_redis.set_calls[0][0]
    assert written_key.startswith(f"{search_cache.SEARCH_CACHE_PREFIX}:0:search:")

    # Next request reads epoch "1" and misses the stale epoch "0" entry.
    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    assert algo_mock.await_count == 2


def test_corrupt_cached_payload_falls_back_to_db(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Corrupt JSON in Valkey is ignored and overwritten from the database."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    algo_mock = AsyncMock(return_value=[])
    monkeypatch.setattr(Search, "algorithm", algo_mock)

    # First call populates a valid entry so we know the exact cache key.
    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    cache_key = fake_redis.set_calls[0][0]
    fake_redis.store[cache_key] = b"{corrupt-json"

    # Second call sees corrupt payload, falls back to DB, and repairs the key.
    assert test_client.get("/api/search", params={"q": "yosemite"}).status_code == 200
    assert algo_mock.await_count == 2
    assert fake_redis.store[cache_key] == b"[]"


def test_set_error_triggers_backoff(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Valkey write failure still returns DB results and triggers backoff."""
    failing_set_client = MagicMock()
    failing_set_client.get = AsyncMock(return_value=None)
    failing_set_client.getex = AsyncMock(return_value=None)
    failing_set_client.set = AsyncMock(side_effect=OSError("read-only replica"))

    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(
        search_cache.aioredis.Redis, "from_url", lambda *a, **kw: failing_set_client
    )

    first = test_client.get("/api/search", params={"q": "pines"})
    assert first.status_code == 200
    assert failing_set_client.set.await_count == 1

    second = test_client.get("/api/search", params={"q": "pines"})
    assert second.status_code == 200
    assert failing_set_client.get.await_count == 1


@pytest.mark.asyncio
async def test_close_search_cache_closes_clients_and_ignores_errors() -> None:
    """close_search_cache() closes all loop clients and suppresses close errors."""
    import asyncio

    ok_client = MagicMock()
    ok_client.aclose = AsyncMock()
    err_client = MagicMock()
    err_client.aclose = AsyncMock(side_effect=OSError("socket closed"))

    loop = asyncio.get_running_loop()
    search_cache._clients[loop] = ok_client
    await search_cache.close_search_cache()
    ok_client.aclose.assert_awaited_once()
    assert len(search_cache._clients) == 0

    search_cache._clients[loop] = err_client
    await search_cache.close_search_cache()
    err_client.aclose.assert_awaited_once()
    assert len(search_cache._clients) == 0


def test_search_cache_records_prometheus_outcomes(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cache lookups increment camply_search_cache_requests_total by outcome."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)
    monkeypatch.setattr(Search, "algorithm", AsyncMock(return_value=[]))

    metric = search_cache.SEARCH_CACHE_REQUESTS_TOTAL
    miss_before = metric.labels(result="miss")._value.get()
    hit_before = metric.labels(result="hit")._value.get()

    assert (
        test_client.get("/api/search", params={"q": "metrics-test"}).status_code == 200
    )
    assert (
        test_client.get("/api/search", params={"q": "metrics-test"}).status_code == 200
    )

    assert metric.labels(result="miss")._value.get() == miss_before + 1
    assert metric.labels(result="hit")._value.get() == hit_before + 1
