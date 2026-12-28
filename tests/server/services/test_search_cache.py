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


def test_cache_key_normalizes_text_and_quantizes_coordinates() -> None:
    """Case/whitespace differences and tiny float shifts share one cache key."""
    k1 = search_cache.build_search_cache_key(
        "map",
        {
            "filters": {
                "term": "  Yosemite   Valley ",
                "lat": 37.73711,
                "lng": -119.56519,
            },
            "bounds": {
                "west": -120.1231,
                "south": 37.1112,
                "east": -119.2221,
                "north": 38.3334,
            },
        },
    )
    k2 = search_cache.build_search_cache_key(
        "map",
        {
            "filters": {
                "term": "yosemite valley",
                "lat": 37.73749,
                "lng": -119.56549,
            },
            "bounds": {
                "west": -120.1234,
                "south": 37.1114,
                "east": -119.2224,
                "north": 38.3331,
            },
        },
    )
    assert k1 == k2


def test_explore_deep_page_and_oversized_payload_skip_cache_writes(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deep Explore pages and oversized responses do not populate Valkey."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)
    monkeypatch.setattr(Search, "search", AsyncMock(return_value=([], 200, {})))

    fake_redis.getex = AsyncMock(return_value=None)
    assert (
        test_client.get(
            "/api/search/explore", params={"page": 6, "page_size": 20}
        ).status_code
        == 200
    )
    fake_redis.getex.assert_not_awaited()
    assert fake_redis.set_calls == []

    monkeypatch.setattr(search_cache, "MAX_CACHED_PAYLOAD_BYTES", 5)
    assert (
        test_client.get(
            "/api/search/explore", params={"page": 1, "page_size": 20}
        ).status_code
        == 200
    )
    assert fake_redis.set_calls == []


def test_cache_valkey_url_override_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    """CAMPLY_CACHE_VALKEY_URL overrides CAMPLY_VALKEY_URL for search caching."""
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(backend_config, "cache_valkey_url", "redis://cache-only:6379/0")
    factory = MagicMock(return_value=MagicMock())
    assert search_cache.aioredis is not None
    monkeypatch.setattr(search_cache.aioredis.Redis, "from_url", factory)

    import asyncio

    async def _run() -> None:
        search_cache._get_client()

    asyncio.run(_run())
    assert factory.call_args.args[0] == "redis://cache-only:6379/0"


def test_worker_bump_search_cache_epoch_uses_cache_valkey_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catalog sync epoch bumps target CAMPLY_CACHE_VALKEY_URL when configured."""
    from camply.core.search import SEARCH_CACHE_EPOCH_KEY
    from camply.worker.config import worker_config
    from camply.worker.tasks import ingestion

    client = MagicMock()
    factory = MagicMock(return_value=client)
    monkeypatch.setattr(ingestion.redis.Redis, "from_url", factory)
    monkeypatch.setattr(worker_config, "valkey_url", "redis://broker:6379/0")
    monkeypatch.setattr(worker_config, "cache_valkey_url", "redis://cache:6379/0")
    ingestion._bump_search_cache_epoch()
    assert factory.call_args.args[0] == "redis://cache:6379/0"
    client.incr.assert_called_once_with(SEARCH_CACHE_EPOCH_KEY)

    factory.reset_mock()
    monkeypatch.setattr(worker_config, "cache_valkey_url", None)
    ingestion._bump_search_cache_epoch()
    assert factory.call_args.args[0] == "redis://broker:6379/0"


def test_public_catalog_endpoints_round_trip_and_normalize_whitespace(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All 5 newly cached catalog routes round-trip via Valkey without whitespace poisoning."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    endpoints = (
        "/api/providers",
        "/api/offerings?kind=wilderness_permit",
        "/api/campground/1/cg_1",
        "/api/rec-area/1/rec_area_1",
        "/api/rec-area/1/rec_area_1/campgrounds",
        "/api/rec-area/1/rec_area_1/monitoring-campgrounds",
    )
    for path in endpoints:
        before_sets = len(fake_redis.set_calls)
        first = test_client.get(path)
        assert first.status_code == 200
        assert first.headers["cache-control"].startswith("public,")
        assert len(fake_redis.set_calls) == before_sets + 1

        second = test_client.get(path)
        assert second.status_code == 200
        assert second.json() == first.json()
        assert len(fake_redis.set_calls) == before_sets + 1

    # Double-space queries must produce the same match as single-space queries
    # so they cannot poison the shared normalized "term" cache entry with [].
    double_space = test_client.get(
        "/api/rec-area/1/rec_area_1/monitoring-campgrounds",
        params={"query": "Test  Campground"},
    )
    single_space = test_client.get(
        "/api/rec-area/1/rec_area_1/monitoring-campgrounds",
        params={"query": "Test Campground"},
    )
    assert double_space.status_code == 200
    assert single_space.status_code == 200
    assert len(double_space.json()["items"]) == 1
    assert double_space.json() == single_space.json()


def test_offerings_skips_deep_offsets_and_normalizes_whitespace(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/api/offerings caches through offset 150, bypasses deeper offsets, and collapses whitespace."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED)
    monkeypatch.setattr(search_cache, "_get_client", lambda: fake_redis)

    at_boundary = test_client.get(
        "/api/offerings",
        params={"kind": "wilderness_permit", "offset": 150},
    )
    assert at_boundary.status_code == 200
    assert len(fake_redis.set_calls) == 1

    past_boundary = test_client.get(
        "/api/offerings",
        params={"kind": "wilderness_permit", "offset": 151},
    )
    assert past_boundary.status_code == 200
    assert len(fake_redis.set_calls) == 1

    double_space = test_client.get(
        "/api/offerings",
        params={"kind": "wilderness_permit", "q": "Test  Permit"},
    )
    single_space = test_client.get(
        "/api/offerings",
        params={"kind": "wilderness_permit", "q": "Test Permit"},
    )
    assert double_space.status_code == 200
    assert single_space.status_code == 200
    assert double_space.json() == single_space.json()
    assert len(fake_redis.set_calls) == 2
