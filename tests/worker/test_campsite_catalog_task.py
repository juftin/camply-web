"""Tests for Celery campsite catalog ingestion task and startup bootstrap."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from camply.worker import celery_app as celery_module
from camply.worker.tasks import ingestion


def test_ingest_campsites_task_dispatches_continuation() -> None:
    """When has_more is True, catalog.ingest_campsites schedules the next batch."""
    result_payload = {
        "status": "success",
        "provider_id": 1,
        "has_more": True,
        "campgrounds_processed": 25,
    }
    with (
        patch(
            "camply.worker.tasks.ingestion._ingest_provider_campsites_async",
            new=AsyncMock(return_value=result_payload),
        ),
        patch.object(ingestion.celery_app, "send_task") as mock_send,
    ):
        result = ingestion.ingest_provider_campsites(provider_id=1, limit=25)

    assert result == result_payload
    mock_send.assert_called_once_with(
        name="catalog.ingest_campsites",
        kwargs={"provider_id": 1, "limit": 25},
        countdown=1,
    )


def test_startup_bootstrap_only_runs_when_enabled_and_empty() -> None:
    """Startup bootstrap fires once when opted in and empty, skips otherwise."""
    with (
        patch.object(celery_module.worker_config, "bootstrap_catalog_on_start", False),
        patch.object(celery_module.celery_app, "send_task") as mock_send,
    ):
        assert celery_module._maybe_bootstrap_catalog_on_start() is False
        mock_send.assert_not_called()

    with (
        patch.object(celery_module.worker_config, "bootstrap_catalog_on_start", True),
        patch(
            "camply.providers.campsite_catalog.catalog_is_empty",
            new=AsyncMock(return_value=False),
        ),
        patch.object(celery_module.celery_app, "send_task") as mock_send,
    ):
        assert celery_module._maybe_bootstrap_catalog_on_start() is False
        mock_send.assert_not_called()

    with (
        patch.object(celery_module.worker_config, "bootstrap_catalog_on_start", True),
        patch(
            "camply.providers.campsite_catalog.catalog_is_empty",
            new=AsyncMock(return_value=True),
        ),
        patch.object(celery_module.celery_app, "send_task") as mock_send,
    ):
        assert celery_module._maybe_bootstrap_catalog_on_start() is True
        mock_send.assert_called_once_with(name="catalog.sync_all")


@pytest.mark.parametrize("due", [True, False])
def test_sync_provider_dispatches_campsite_ingestion_when_due(due: bool) -> None:
    """Queue the first campsite batch only when a campground is due."""
    due_campgrounds = AsyncMock(return_value=[object()] if due else [])
    with (
        patch(
            "camply.worker.tasks.ingestion._populate_provider_async",
            new=AsyncMock(
                return_value={
                    "status": "success",
                    "provider_id": 1,
                    "enrichment_pending": False,
                }
            ),
        ),
        patch("camply.worker.engine.catalog.due_campgrounds", due_campgrounds),
        patch.object(ingestion.celery_app, "send_task") as mock_send,
    ):
        result = ingestion.populate_provider_database(provider_id=1)

    assert result["status"] == "success"
    due_campgrounds.assert_awaited_once_with(
        1,
        limit=1,
        refresh_days=ingestion.worker_config.campsite_catalog_refresh_days,
        retry_hours=ingestion.worker_config.campsite_catalog_retry_hours,
    )
    if due:
        mock_send.assert_called_once_with(
            name="catalog.ingest_campsites",
            kwargs={"provider_id": 1},
            countdown=1,
        )
    else:
        mock_send.assert_not_called()


def test_sync_provider_skips_campsites_when_eligibility_check_fails() -> None:
    """A failed due-campground check skips ingestion without failing provider sync."""
    with (
        patch(
            "camply.worker.tasks.ingestion._populate_provider_async",
            new=AsyncMock(
                return_value={
                    "status": "success",
                    "provider_id": 1,
                    "enrichment_pending": False,
                }
            ),
        ),
        patch(
            "camply.worker.engine.catalog.due_campgrounds",
            new=AsyncMock(side_effect=RuntimeError("synthetic eligibility failure")),
        ),
        patch.object(ingestion.celery_app, "send_task") as mock_send,
    ):
        result = ingestion.populate_provider_database(provider_id=1)

    assert result["status"] == "success"
    mock_send.assert_not_called()


@pytest.mark.asyncio
async def test_standalone_runner_bootstraps_when_enabled_and_empty() -> None:
    """LocalRunner.start() queues initial sync only when opted in and empty."""
    from unittest.mock import MagicMock

    from camply.worker.runtime import LocalRunner

    database = MagicMock()
    for enabled, empty, expected_queued in (
        (False, True, False),
        (True, False, False),
        (True, True, True),
    ):
        runner = LocalRunner(database, heartbeat=300, cooldown=55)
        with (
            patch(
                "camply.worker.runtime.recover_interrupted_attempts",
                new=AsyncMock(),
            ),
            patch("camply.worker.runtime.recover_deliveries", new=AsyncMock()),
            patch("camply.worker.runtime.prune_finished", new=AsyncMock()),
            patch.object(runner, "_discover", new=AsyncMock()),
            patch.object(runner, "_scan", new=AsyncMock()),
            patch.object(runner, "_catalog", new=AsyncMock()),
            patch.object(runner, "_enrich", new=AsyncMock()),
            patch.object(runner, "_notifications", new=AsyncMock()),
            patch(
                "camply.worker.runtime.worker_config.bootstrap_catalog_on_start",
                enabled,
            ),
            patch(
                "camply.worker.runtime.catalog_is_empty",
                new=AsyncMock(return_value=empty),
            ),
        ):
            await runner.start()
            assert (runner.catalog_job is not None) is expected_queued
            await runner.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("due", [True, False])
async def test_standalone_catalog_drains_due_campsite_batches(due: bool) -> None:
    """Run and record campsite batches only when there is due work."""
    import asyncio
    from unittest.mock import MagicMock

    from camply.worker.runtime import LocalRunner

    database = MagicMock()
    runner = LocalRunner(database, heartbeat=300, cooldown=55)
    mock_batch = AsyncMock(
        side_effect=[
            {"status": "success", "has_more": True},
            {"status": "success", "has_more": False},
        ]
    )
    fake_cls = MagicMock(__name__="FakeProvider")
    due_campgrounds = AsyncMock(return_value=[object()] if due else [])
    with (
        patch.dict("camply.worker.runtime.PROVIDERS", {1: fake_cls}, clear=True),
        patch("camply.worker.runtime.populate_provider", new=AsyncMock()),
        patch("camply.worker.engine.catalog.due_campgrounds", due_campgrounds),
        patch(
            "camply.worker.runtime.ingest_provider_campsites_batch",
            new=mock_batch,
        ),
        patch("camply.worker.runtime.asyncio.sleep", new=AsyncMock()),
    ):
        task = asyncio.create_task(runner._catalog())
        runner.request_sync()
        await asyncio.wait_for(runner.catalog_queue.join(), timeout=5)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    assert due_campgrounds.await_count == 1
    assert mock_batch.await_count == (2 if due else 0)
    records = [
        entry
        for entry in runner.history
        if entry["task_name"] == "catalog.ingest_campsites"
    ]
    assert len(records) == (2 if due else 0)
