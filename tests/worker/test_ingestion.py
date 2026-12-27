"""Independent metadata ingestion for all registered providers."""

from unittest.mock import AsyncMock, MagicMock, call

import pytest

from camply.providers import PROVIDERS
from camply.worker.tasks import ingestion


@pytest.fixture
def anyio_backend() -> str:
    """Run ingestion coroutines on asyncio."""
    return "asyncio"


def test_ingestion_fans_out_all_registered_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Daily ingestion includes all new IDs without requiring active user scans."""
    send = MagicMock()
    monkeypatch.setattr(ingestion.celery_app, "send_task", send)
    result = ingestion.populate_database.run()
    assert result["provider_ids"] == list(PROVIDERS)
    assert result["providers_fanned_out"] == len(PROVIDERS)
    assert send.call_args_list == [
        call(
            name="catalog.sync_provider",
            kwargs={"provider_id": provider_id},
        )
        for provider_id in PROVIDERS
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("failure", [False, True])
async def test_ingestion_uses_metadata_and_closes_clients(failure: bool) -> None:
    """The worker ingests catalogs independently and releases clients after failures."""
    provider = MagicMock()
    provider.populate_database = AsyncMock(
        side_effect=RuntimeError("Synthetic ingestion failure") if failure else None,
    )
    provider.find_availabilities = AsyncMock()
    provider.async_client.aclose = AsyncMock()
    factory = MagicMock(return_value=provider)
    factory.__name__ = "SyntheticProvider"
    if failure:
        with pytest.raises(RuntimeError, match="Synthetic ingestion failure"):
            await ingestion._populate_provider_async(11, factory)
    else:
        result = await ingestion._populate_provider_async(11, factory)
        assert result == {
            "status": "success",
            "provider_id": 11,
            "provider_name": "SyntheticProvider",
            "search_name": "Sync SyntheticProvider Catalog",
        }
    provider.populate_database.assert_awaited_once()
    provider.find_availabilities.assert_not_called()
    provider.async_client.aclose.assert_awaited_once()


def test_enrichment_discovery_fans_out_without_importing_catalogs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Heartbeat discovery resumes existing details independently of catalog imports."""
    send = MagicMock()
    monkeypatch.setattr(ingestion.celery_app, "send_task", send)
    result = ingestion.enrich_all_provider_details.run()
    assert result["providers_fanned_out"] == len(PROVIDERS)
    assert send.call_args_list == [
        call(
            name="catalog.enrich_provider",
            kwargs={"provider_id": provider_id},
        )
        for provider_id in PROVIDERS
    ]


@pytest.mark.parametrize(
    ("status", "has_more", "continues"),
    [("success", True, True), ("success", False, False), ("error", True, False)],
)
def test_enrichment_continues_only_successful_pending_batches(
    monkeypatch: pytest.MonkeyPatch, status: str, has_more: bool, continues: bool
) -> None:
    """A completed batch yields the queue then reaches records beyond its first 100."""
    outcome = {"status": status, "has_more": has_more}
    refresh = AsyncMock(return_value=outcome)
    send = MagicMock()
    monkeypatch.setattr(ingestion, "_enrich_provider_details_async", refresh)
    monkeypatch.setattr(ingestion.celery_app, "send_task", send)
    assert ingestion.enrich_provider_details.run(1) == outcome
    refresh.assert_awaited_once_with(1, PROVIDERS[1])
    if continues:
        send.assert_called_once_with(
            name="catalog.enrich_provider",
            kwargs={"provider_id": 1},
            countdown=1,
        )
    else:
        send.assert_not_called()


def test_unknown_enrichment_provider_is_not_requeued(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Removed provider IDs cannot cause continuation storms after an upgrade."""
    send = MagicMock()
    monkeypatch.setattr(ingestion.celery_app, "send_task", send)
    assert ingestion.enrich_provider_details.run(999)["status"] == "error"
    send.assert_not_called()


@pytest.mark.anyio
async def test_populate_provider_with_missing_optional_enrichment_retains_catalog() -> (
    None
):
    """Unavailable optional detail endpoints during catalog sync still succeed without blocking scans."""
    provider = MagicMock()
    provider.populate_database = AsyncMock(return_value=None)
    provider.enrich_metadata = AsyncMock(
        side_effect=RuntimeError("Optional detail endpoint 404")
    )
    provider.async_client.aclose = AsyncMock()
    factory = MagicMock(return_value=provider)
    factory.__name__ = "SyntheticPartialProvider"

    result = await ingestion._populate_provider_async(12, factory)
    assert result["status"] == "success"
    provider.populate_database.assert_awaited_once()
    provider.enrich_metadata.assert_awaited_once()
    provider.async_client.aclose.assert_awaited_once()


def test_populate_provider_database_unknown_success_and_retry() -> None:
    """populate_provider_database handles unknown IDs, returns async results, and retries on failure."""
    from unittest.mock import AsyncMock, patch

    import pytest

    from camply.worker.tasks import ingestion

    # Unknown provider returns structured error without retry
    unknown = ingestion.populate_provider_database.run(99999)
    assert unknown == {
        "status": "error",
        "provider_id": 99999,
        "reason": "unknown_provider",
    }

    # Known provider delegates to _populate_provider_async
    with patch.object(
        ingestion,
        "_populate_provider_async",
        new=AsyncMock(return_value={"status": "success", "provider_id": 1}),
    ) as mock_pop:
        ok = ingestion.populate_provider_database.run(1)
    assert ok == {"status": "success", "provider_id": 1}
    mock_pop.assert_awaited_once()

    # Failure invokes Celery self.retry(exc=exc)
    class _RetryCalled(Exception):
        pass

    with (
        patch.object(
            ingestion,
            "_populate_provider_async",
            new=AsyncMock(side_effect=RuntimeError("catalog download failed")),
        ),
        patch.object(
            ingestion.populate_provider_database,
            "retry",
            side_effect=_RetryCalled("retrying"),
        ) as mock_retry,
    ):
        with pytest.raises(_RetryCalled):
            ingestion.populate_provider_database.run(1)
    assert mock_retry.call_count == 1
    assert isinstance(mock_retry.call_args.kwargs["exc"], RuntimeError)


def test_populate_provider_bumps_search_cache_epoch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Successful catalog syncs increment the Valkey search cache epoch."""
    fake_client = MagicMock()
    monkeypatch.setattr(ingestion.redis.Redis, "from_url", lambda *a, **kw: fake_client)
    monkeypatch.setattr(
        ingestion,
        "_populate_provider_async",
        AsyncMock(return_value={"status": "success", "provider_id": 1}),
    )

    result = ingestion.populate_provider_database.run(1)
    assert result["status"] == "success"
    fake_client.incr.assert_called_once_with(ingestion.SEARCH_CACHE_EPOCH_KEY)
    fake_client.close.assert_called_once()


def test_bump_search_cache_epoch_ignores_valkey_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valkey errors while bumping the search cache epoch never fail ingestion."""
    monkeypatch.setattr(
        ingestion.redis.Redis,
        "from_url",
        MagicMock(side_effect=OSError("valkey down")),
    )
    ingestion._bump_search_cache_epoch()


def test_bump_search_cache_epoch_skips_empty_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty valkey_url skips Redis client creation."""
    factory = MagicMock()
    monkeypatch.setattr(ingestion.worker_config, "valkey_url", "")
    monkeypatch.setattr(ingestion.redis.Redis, "from_url", factory)
    ingestion._bump_search_cache_epoch()
    factory.assert_not_called()


def test_enrichment_bumps_epoch_only_when_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enrichment bumps search cache epoch only on the final successful batch."""
    bump = MagicMock()
    monkeypatch.setattr(ingestion, "_bump_search_cache_epoch", bump)
    monkeypatch.setattr(ingestion.celery_app, "send_task", MagicMock())

    monkeypatch.setattr(
        ingestion,
        "_enrich_provider_details_async",
        AsyncMock(return_value={"status": "success", "has_more": True}),
    )
    ingestion.enrich_provider_details.run(1)
    bump.assert_not_called()

    monkeypatch.setattr(
        ingestion,
        "_enrich_provider_details_async",
        AsyncMock(return_value={"status": "success", "has_more": False}),
    )
    ingestion.enrich_provider_details.run(1)
    bump.assert_called_once()
