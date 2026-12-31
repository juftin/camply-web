"""The local runner must coalesce work, stay responsive, and stop cleanly."""

import asyncio
import datetime as dt
import sqlite3
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, call, patch

import pytest
from sqlalchemy.exc import OperationalError

from camply.db.config import DatabaseConfig
from camply.worker.runtime import LocalRunner


@pytest.mark.anyio
async def test_catalog_coalesces_and_http_loop_can_run() -> None:
    """Slow catalog work shares a job identity without blocking other coroutines."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    first = runner.request_sync()
    assert runner.request_sync() == first
    assert runner.catalog_queue.qsize() == 1


@pytest.mark.anyio
async def test_runner_shutdown_cancels_waiters() -> None:
    """Stop every local task without leaving a blocked queue consumer behind."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    with (
        patch(
            "camply.worker.runtime.recover_interrupted_attempts", new_callable=AsyncMock
        ),
        patch("camply.worker.runtime.prune_finished", new_callable=AsyncMock),
        patch("camply.worker.runtime.recover_deliveries", new_callable=AsyncMock),
        patch(
            "camply.worker.runtime.enrich_provider_details",
            new_callable=AsyncMock,
            return_value={"status": "skipped", "has_more": False},
        ) as enrich,
        patch(
            "camply.worker.runtime.due_targets", new_callable=AsyncMock, return_value=[]
        ),
        patch(
            "camply.worker.runtime.deliver_next",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "camply.worker.runtime.next_delivery_due",
            new_callable=AsyncMock,
            return_value=None,
        ),
    ):
        await runner.start()
        await asyncio.sleep(0.01)
        assert runner.healthy
        enrich.assert_not_awaited()
        await runner.close()
        assert all(task.done() for task in runner.tasks)
        assert not runner.healthy


def test_history_is_bounded() -> None:
    """A long-running local process cannot accumulate unbounded operational history."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    for _ in range(1010):
        runner.record("synthetic", outcome="success")
    assert len(runner.recent()) == 1000


@pytest.mark.anyio
async def test_discovery_deduplicates_in_flight_targets() -> None:
    """Repeated discovery cannot enqueue a target whose provider call is running."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    entered, release = asyncio.Event(), asyncio.Event()

    async def check(*args: object, **kwargs: object) -> dict[str, str]:
        """Hold synthetic provider work across a second discovery pass."""
        entered.set()
        await release.wait()
        return {"status": "success"}

    with (
        patch(
            "camply.worker.runtime.due_targets",
            new_callable=AsyncMock,
            return_value=[SimpleNamespace(id="target")],
        ),
        patch("camply.worker.runtime.check_target", side_effect=check) as provider,
    ):
        discovery = asyncio.create_task(runner._discover())
        scan = asyncio.create_task(runner._scan())
        try:
            await asyncio.wait_for(entered.wait(), timeout=1)
            runner.wake.set()
            await asyncio.sleep(0.01)
            assert provider.await_count == 1
            assert runner.scan_queue.empty()
            release.set()
            await asyncio.wait_for(runner.scan_queue.join(), timeout=1)
        finally:
            discovery.cancel()
            scan.cancel()
            await asyncio.gather(discovery, scan, return_exceptions=True)


@pytest.mark.anyio
async def test_target_backoff_and_catalog_failure_isolation() -> None:
    """Failed targets back off finitely while a failed catalog does not stop others."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    with patch(
        "camply.worker.runtime.check_target",
        new_callable=AsyncMock,
        side_effect=ValueError("synthetic"),
    ):
        scan = asyncio.create_task(runner._scan())
        try:
            for attempt, delay in enumerate([60, 120, 240, 300], start=1):
                started = time.monotonic()
                runner.in_flight.add("target")
                runner.scan_queue.put_nowait("target")
                await asyncio.wait_for(runner.scan_queue.join(), timeout=1)
                count, deadline, _ = runner.retries["target"]
                assert count == (attempt if attempt < 4 else 0)
                assert delay - 1 < deadline - started < delay + 1
                assert "target" not in runner.in_flight
            assert len({row["task_id"] for row in runner.recent()}) == 1
        finally:
            scan.cancel()
            await asyncio.gather(scan, return_exceptions=True)
    with (
        patch("camply.worker.runtime.PROVIDERS", {1: object, 2: object}),
        patch(
            "camply.worker.runtime.populate_provider",
            new_callable=AsyncMock,
            side_effect=[ValueError("synthetic"), None],
        ) as populate,
        patch(
            "camply.worker.runtime.ingest_provider_campsites_batch",
            new_callable=AsyncMock,
            return_value={"status": "success", "has_more": False},
        ),
        patch(
            "camply.worker.runtime.has_due_campsite_catalog_work",
            new=AsyncMock(return_value=True),
        ),
    ):
        catalog = asyncio.create_task(runner._catalog())
        try:
            runner.request_sync()
            await asyncio.wait_for(runner.catalog_queue.join(), timeout=1)
            assert populate.await_count == 2
            assert runner.catalog_job is None
            assert [
                row["outcome"]
                for row in runner.recent()
                if row["task_name"] == "catalog.sync_provider"
            ][:2] == [
                "success",
                "error",
            ]
        finally:
            catalog.cancel()
            await asyncio.gather(catalog, return_exceptions=True)


@pytest.mark.anyio
async def test_catalog_can_sync_again_while_reused_client_enriches() -> None:
    """A running detail backlog cannot coalesce a new catalog sync into the last one."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    entered, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()
    first_client, second_client = object(), object()
    clients = iter((first_client, second_client))

    async def populate(
        provider_id: int, provider_cls: type, *, defer_enrichment
    ) -> None:
        """Hand a client to enrichment after catalog publication."""
        assert defer_enrichment(provider_id, next(clients))

    async def enrich(
        provider_id: int, provider_cls: type, *, provider: object | None
    ) -> dict[str, str | bool]:
        """Hold the first batch until a second catalog sync has completed."""
        if provider is first_client:
            entered.set()
            await release.wait()
        if provider is None:
            finished.set()
        return {"status": "success", "has_more": provider is not None}

    with (
        patch("camply.worker.runtime.PROVIDERS", {1: object}),
        patch("camply.worker.runtime.populate_provider", side_effect=populate),
        patch(
            "camply.worker.runtime.has_due_campsite_catalog_work",
            new=AsyncMock(return_value=False),
        ),
        patch(
            "camply.worker.runtime.enrich_provider_details", side_effect=enrich
        ) as refresh,
    ):
        tasks = [
            asyncio.create_task(runner._catalog()),
            asyncio.create_task(runner._enrich()),
        ]
        try:
            first_job = runner.request_sync()
            await asyncio.wait_for(entered.wait(), timeout=1)
            await asyncio.wait_for(runner.catalog_queue.join(), timeout=1)
            assert runner.request_sync() != first_job
            await asyncio.wait_for(runner.catalog_queue.join(), timeout=1)
            release.set()
            await asyncio.wait_for(finished.wait(), timeout=4)
            assert refresh.await_args_list == [
                call(1, object, provider=first_client),
                call(1, object, provider=second_client),
                call(1, object, provider=None),
            ]
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


def test_history_expires_after_one_day() -> None:
    """Retained attempts expire even if the process has very little recent work."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    runner.record("synthetic", outcome="success")
    runner.history[0]["finished_at"] -= dt.timedelta(hours=25)
    assert runner.recent() == []


@pytest.mark.anyio
async def test_repeated_target_checks_have_distinct_jobs() -> None:
    """A new polling cycle has its own identity while retaining the target context."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    with patch(
        "camply.worker.runtime.check_target",
        new_callable=AsyncMock,
        return_value={"status": "success"},
    ):
        scan = asyncio.create_task(runner._scan())
        try:
            for _ in range(2):
                runner.scan_queue.put_nowait("target")
                await asyncio.wait_for(runner.scan_queue.join(), timeout=1)
            assert len({row["task_id"] for row in runner.recent()}) == 2
            assert {row["entity_id"] for row in runner.recent()} == {"target"}
        finally:
            scan.cancel()
            await asyncio.gather(scan, return_exceptions=True)


@pytest.mark.anyio
async def test_storage_fault_stops_notification_readiness() -> None:
    """Unexpected storage failures cannot leave a silently broken consumer healthy."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    failure = OperationalError(
        "synthetic missing table", {}, sqlite3.OperationalError()
    )
    with (
        patch(
            "camply.worker.runtime.recover_interrupted_attempts", new_callable=AsyncMock
        ),
        patch("camply.worker.runtime.recover_deliveries", new_callable=AsyncMock),
        patch("camply.worker.runtime.prune_finished", new_callable=AsyncMock),
        patch(
            "camply.worker.runtime.due_targets", new_callable=AsyncMock, return_value=[]
        ),
        patch(
            "camply.worker.runtime.deliver_next",
            new_callable=AsyncMock,
            side_effect=failure,
        ),
    ):
        await runner.start()
        try:
            await asyncio.sleep(0.01)
            assert not runner.healthy
            assert runner.tasks[-1].exception() is failure
        finally:
            await runner.close()


@pytest.mark.anyio
async def test_local_runner_recovers_attempts_and_passes_heartbeat() -> None:
    """Recover interrupted attempts and pass scheduler settings to the engine."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=180, cooldown=55)
    with (
        patch(
            "camply.worker.runtime.recover_interrupted_attempts", new_callable=AsyncMock
        ) as rec_attempts,
        patch("camply.worker.runtime.recover_deliveries", new_callable=AsyncMock),
        patch("camply.worker.runtime.prune_finished", new_callable=AsyncMock),
        patch(
            "camply.worker.runtime.send_expiry_reminders", new_callable=AsyncMock
        ) as reminders,
        patch(
            "camply.worker.runtime.due_targets", new_callable=AsyncMock, return_value=[]
        ) as due,
        patch(
            "camply.worker.runtime.next_delivery_due", new=AsyncMock(return_value=None)
        ),
        patch(
            "camply.worker.runtime.deliver_next",
            new_callable=AsyncMock,
            side_effect=[
                {"outcome": "success", "entity_type": "scan", "entity_id": "scan-1"},
                None,
            ],
        ),
    ):
        await runner.start()
        try:
            await asyncio.sleep(0.01)
            rec_attempts.assert_awaited_once()
            reminders.assert_awaited_once_with(runner.database, invite_only=False)
            due.assert_awaited()
            assert due.await_args is not None
            assert due.await_args.kwargs.get("heartbeat") == 180
        finally:
            await runner.close()

    assert any(
        row["task_name"] == "notifications.send_pushover"
        and row["entity_id"] == "scan-1"
        for row in runner.recent()
    )


@pytest.mark.anyio
@pytest.mark.parametrize("wake_by_commit", [True, False])
async def test_standalone_delivery_wakes_for_commit_or_deadline(
    wake_by_commit: bool,
) -> None:
    """Wait when idle and resume for a committed alert or a scheduled retry."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=180, cooldown=55)
    waiting = asyncio.Event()
    delivered = asyncio.Event()

    async def next_due(_database: DatabaseConfig) -> dt.datetime | None:
        """Signal that the worker is about to wait for new work."""
        waiting.set()
        if wake_by_commit:
            return None
        return dt.datetime.now(dt.UTC) + dt.timedelta(milliseconds=40)

    async def deliver(*args: Any, **kwargs: Any) -> None:
        """Return no work initially and observe the next delivery query."""
        if waiting.is_set():
            delivered.set()
            raise asyncio.CancelledError

    with (
        patch("camply.worker.runtime.deliver_next", side_effect=deliver),
        patch("camply.worker.runtime.next_delivery_due", side_effect=next_due),
    ):
        worker = asyncio.create_task(runner._notifications())
        try:
            await asyncio.wait_for(waiting.wait(), timeout=1)
            assert not delivered.is_set()
            if wake_by_commit:
                runner.delivery_wake.set()
            await asyncio.wait_for(delivered.wait(), timeout=1)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)


@pytest.mark.anyio
async def test_local_metadata_maintenance_without_full_catalog_import() -> None:
    """Daily local maintenance starts only the provider batches that are due."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=300, cooldown=55)
    provider = object()
    with (
        patch(
            "camply.worker.runtime.PROVIDERS", {1: provider, 2: provider, 3: provider}
        ),
        patch("camply.worker.runtime.populate_provider", new=AsyncMock()) as populate,
        patch(
            "camply.worker.runtime.has_due_provider_details",
            new=AsyncMock(side_effect=[True, False, False]),
        ),
        patch(
            "camply.worker.runtime.has_due_campsite_catalog_work",
            new=AsyncMock(side_effect=[False, True, False]),
        ),
        patch(
            "camply.worker.runtime.ingest_provider_campsites_batch",
            new=AsyncMock(return_value={"status": "success", "has_more": False}),
        ) as ingest,
    ):
        runner.catalog_queue.put_nowait(None)
        worker = asyncio.create_task(runner._catalog())
        try:
            await asyncio.wait_for(runner.catalog_queue.join(), timeout=1)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
    populate.assert_not_awaited()
    ingest.assert_awaited_once_with(2, provider)
    assert runner.enrichment_pending == {1: None}


def test_local_catalog_deadline_is_next_sunday() -> None:
    """Standalone matches the distributed Sunday UTC calendar."""
    from camply.worker.runtime import _next_catalog_date

    assert _next_catalog_date(dt.date(2026, 12, 31)) == dt.date(2027, 1, 3)
    assert _next_catalog_date(dt.date(2027, 1, 3)) == dt.date(2027, 1, 10)


@pytest.mark.anyio
async def test_standalone_delivery_runs_recovery_and_handles_aware_due() -> None:
    """Recovery runs on schedule even with short retries, and non-UTC offsets convert."""
    runner = LocalRunner(DatabaseConfig(HOST=":memory:"), heartbeat=180, cooldown=55)
    recover = AsyncMock()
    non_utc_future = (dt.datetime.now(dt.UTC) + dt.timedelta(seconds=5)).astimezone(
        dt.timezone(dt.timedelta(hours=-7))
    )
    due_past = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)
    sleep_mock = AsyncMock()
    timeouts: list[float] = []

    async def fake_wait_for(coro: Any, *, timeout: float) -> None:
        """Close the awaited coroutine and capture the timeout without blocking."""
        coro.close()
        timeouts.append(timeout)

    with (
        patch("camply.worker.runtime.recover_deliveries", recover),
        patch(
            "camply.worker.runtime.next_delivery_due",
            new=AsyncMock(return_value=non_utc_future),
        ),
        patch("camply.worker.runtime.asyncio.wait_for", side_effect=fake_wait_for),
    ):
        await runner._wait_for_delivery()
        assert len(timeouts) == 1
        assert 0.0 < timeouts[0] <= 6.0

        runner._next_recovery_at = time.monotonic() - 0.1
        await runner._wait_for_delivery()
        recover.assert_awaited_once_with(runner.database)

    with (
        patch(
            "camply.worker.runtime.next_delivery_due",
            new=AsyncMock(return_value=due_past),
        ),
        patch("camply.worker.runtime.asyncio.sleep", sleep_mock),
    ):
        await runner._wait_for_delivery()
        sleep_mock.assert_awaited_once_with(0.05)
