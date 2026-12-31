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
async def test_ingestion_uses_metadata_and_closes_clients(
    monkeypatch: pytest.MonkeyPatch, failure: bool
) -> None:
    """The worker ingests catalogs independently and releases clients after failures."""
    monkeypatch.setattr(
        "camply.worker.engine.catalog.stale_destinations",
        AsyncMock(side_effect=[[object()], [object()]]),
    )
    provider = MagicMock()
    provider.populate_database = AsyncMock(
        side_effect=RuntimeError("Synthetic ingestion failure") if failure else None,
    )
    provider.find_availabilities = AsyncMock()
    provider.enrich_metadata = AsyncMock()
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
            "enrichment_pending": True,
            "provider_id": 11,
            "provider_name": "SyntheticProvider",
            "search_name": "Sync SyntheticProvider Catalog",
        }
    provider.populate_database.assert_awaited_once()
    provider.find_availabilities.assert_not_called()
    if failure:
        provider.enrich_metadata.assert_not_awaited()
    else:
        provider.enrich_metadata.assert_awaited_once()
        assert [entry[0] for entry in provider.mock_calls] == [
            "populate_database",
            "enrich_metadata",
            "async_client.aclose",
        ]
    factory.assert_called_once_with()
    provider.async_client.aclose.assert_awaited_once()


@pytest.mark.parametrize("broker_failure", [False, True])
def test_successful_catalog_sync_dispatches_enrichment(
    monkeypatch: pytest.MonkeyPatch,
    broker_failure: bool,
) -> None:
    """Enrichment is queued after catalog publication and outside catalog retries."""
    send = MagicMock(
        side_effect=RuntimeError("Synthetic broker failure") if broker_failure else None
    )

    async def populate(provider_id: int, provider_cls: type) -> dict:
        """Verify no detail job is issued during the catalog import."""
        send.assert_not_called()
        return {
            "status": "success",
            "provider_id": provider_id,
            "enrichment_pending": True,
        }

    monkeypatch.setattr(ingestion, "_populate_provider_async", populate)
    monkeypatch.setattr(
        ingestion, "has_due_campsite_catalog_work", AsyncMock(return_value=True)
    )
    monkeypatch.setattr(ingestion.celery_app, "send_task", send)
    assert ingestion.populate_provider_database.run(1) == {
        "status": "success",
        "provider_id": 1,
    }
    assert send.call_args_list == [
        call(name="catalog.enrich_provider", kwargs={"provider_id": 1}, countdown=1),
        call(name="catalog.ingest_campsites", kwargs={"provider_id": 1}, countdown=1),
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


def test_populate_provider_database_unknown_and_retry() -> None:
    """Unknown IDs and failed imports cannot start enrichment."""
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

    # Failure invokes Celery self.retry(exc=exc)
    class _RetryCalled(Exception):
        pass

    with (
        patch.object(ingestion.celery_app, "send_task") as send,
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
    send.assert_not_called()


def test_populate_provider_bumps_search_cache_epoch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Successful catalog syncs increment the Valkey search cache epoch."""
    fake_client = MagicMock()
    monkeypatch.setattr(ingestion.redis.Redis, "from_url", lambda *a, **kw: fake_client)
    monkeypatch.setattr(ingestion.celery_app, "send_task", MagicMock())
    monkeypatch.setattr(
        ingestion, "has_due_campsite_catalog_work", AsyncMock(return_value=False)
    )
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


def test_metadata_maintenance_dispatches_only_due_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Daily maintenance dispatches due metadata without syncing provider catalogs."""
    monkeypatch.setattr(ingestion, "PROVIDERS", {1: object(), 2: object(), 3: object()})
    send = MagicMock()
    monkeypatch.setattr(ingestion.celery_app, "send_task", send)
    monkeypatch.setattr(
        ingestion,
        "has_due_provider_details",
        AsyncMock(side_effect=[True, False, False]),
    )
    monkeypatch.setattr(
        ingestion,
        "has_due_campsite_catalog_work",
        AsyncMock(side_effect=[False, True, False]),
    )
    ingestion.refresh_due_metadata.run()
    assert send.call_args_list == [
        call(name="catalog.enrich_provider", kwargs={"provider_id": 1}),
        call(name="catalog.ingest_campsites", kwargs={"provider_id": 2}),
    ]
