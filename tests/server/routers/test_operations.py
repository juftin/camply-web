"""
Tests for read-only Operations inspection endpoints and services.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from camply.server.schemas import (
    AdminDiscoveryMetadata,
    AdminOperationsResponse,
    AdminOperationsTaskDetail,
    AdminOperationsTasksResponse,
    AdminTaskTelemetryItem,
    AdminWorkerItem,
)


@pytest.fixture
def admin_user() -> Generator[CurrentUser, None, None]:
    curr = CurrentUser(
        id=uuid.uuid4(),
        email="ops_admin@camply.local",
        is_invited=True,
        is_admin=True,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: curr
    yield curr
    app.dependency_overrides.pop(resolve_current_user, None)


@pytest.fixture
def non_admin_user() -> Generator[CurrentUser, None, None]:
    curr = CurrentUser(
        id=uuid.uuid4(),
        email="regular@camply.local",
        is_invited=True,
        is_admin=False,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: curr
    yield curr
    app.dependency_overrides.pop(resolve_current_user, None)


class TestOperationsAuthorization:
    """Verify operations endpoints require administrator permissions."""

    def test_non_admin_forbidden(
        self, test_client: TestClient, non_admin_user: CurrentUser
    ) -> None:
        r1 = test_client.get("/api/admin/operations")
        assert r1.status_code == 403
        assert r1.json()["detail"]["error"] == "ERR_ADMIN_REQUIRED"

        r2 = test_client.get("/api/admin/operations/tasks")
        assert r2.status_code == 403

        r3 = test_client.get("/api/admin/operations/tasks/any-id")
        assert r3.status_code == 403

        r4 = test_client.post("/api/admin/operations/sync-providers")
        assert r4.status_code == 403
        assert r4.json()["detail"]["error"] == "ERR_ADMIN_REQUIRED"

    def test_absence_of_mutation_routes(
        self, test_client: TestClient, admin_user: CurrentUser
    ) -> None:
        """Operations endpoints must be strictly read-only."""
        assert test_client.post("/api/admin/operations").status_code == 405
        assert test_client.put("/api/admin/operations").status_code == 405
        assert test_client.delete("/api/admin/operations").status_code == 405
        assert test_client.post("/api/admin/operations/tasks").status_code == 405


class TestOperationsEndpoints:
    """Verify operations inspection data and resilience."""

    def test_get_operations_overview(
        self, test_client: TestClient, admin_user: CurrentUser
    ) -> None:
        mock_overview = AdminOperationsResponse(
            workers=[
                AdminWorkerItem(
                    name="celery@worker-1",
                    status="online",
                    active_tasks=2,
                    reserved_tasks=1,
                    scheduled_tasks=0,
                )
            ],
            queue_depth=3,
            active_tasks_total=2,
            reserved_tasks_total=1,
            scheduled_tasks_total=0,
            last_discovery=AdminDiscoveryMetadata(
                timestamp=dt.datetime.now(tz=dt.timezone.utc),
                targets_discovered=5,
                targets_enqueued=5,
                status="success",
            ),
            broker_connected=True,
            snapshot_at=dt.datetime.now(tz=dt.timezone.utc),
        )

        with patch(
            "camply.server.routers.admin.get_operations_overview",
            return_value=mock_overview,
        ):
            resp = test_client.get("/api/admin/operations")
            assert resp.status_code == 200
            data = resp.json()
            assert data["broker_connected"] is True
            assert data["queue_depth"] == 3
            assert len(data["workers"]) == 1
            assert data["workers"][0]["name"] == "celery@worker-1"
            assert data["last_discovery"]["targets_discovered"] == 5

    def test_get_operations_tasks(
        self, test_client: TestClient, admin_user: CurrentUser
    ) -> None:
        mock_tasks = AdminOperationsTasksResponse(
            tasks=[
                AdminTaskTelemetryItem(
                    task_id="task-1",
                    task_name="search.check_availability",
                    worker="celery@worker-1",
                    finished_at=dt.datetime.now(tz=dt.timezone.utc),
                    duration_ms=150.0,
                    entity_type="target",
                    entity_id=str(uuid.uuid4()),
                    outcome="success",
                    reason=None,
                    provider_id=1,
                    provider_name="Recreation.gov",
                    search_name="Lower Pines",
                    search_dates="2026-07-01 → 2026-07-03",
                )
            ],
            total=1,
        )

        with patch(
            "camply.server.routers.admin.get_recent_tasks",
            return_value=mock_tasks,
        ) as mock_get_recent:
            resp = test_client.get(
                "/api/admin/operations/tasks?limit=10&provider=recreation_gov&search=pines"
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 1
            assert data["tasks"][0]["task_id"] == "task-1"
            assert data["tasks"][0]["outcome"] == "success"
            assert data["tasks"][0]["provider_id"] == 1
            assert data["tasks"][0]["provider_name"] == "Recreation.gov"
            assert data["tasks"][0]["search_name"] == "Lower Pines"
            assert data["tasks"][0]["search_dates"] == "2026-07-01 → 2026-07-03"
            mock_get_recent.assert_called_once()
            call_kwargs = mock_get_recent.call_args.kwargs
            assert call_kwargs["limit"] == 10
            assert call_kwargs["offset"] == 0
            assert call_kwargs["outcome"] is None
            assert call_kwargs["task_name"] is None
            assert call_kwargs["provider"] == "recreation_gov"
            assert call_kwargs["search"] == "pines"
            assert isinstance(call_kwargs["db_providers"], list)

    def test_get_task_detail_found_and_not_found(
        self, test_client: TestClient, admin_user: CurrentUser
    ) -> None:
        mock_detail = AdminOperationsTaskDetail(
            task_id="task-found",
            task_name="notifications.send_pushover",
            worker="celery@worker-1",
            finished_at=dt.datetime.now(tz=dt.timezone.utc),
            duration_ms=85.0,
            entity_type="scan",
            entity_id=str(uuid.uuid4()),
            outcome="success",
            reason=None,
        )

        with patch(
            "camply.server.routers.admin.get_task_detail",
            side_effect=lambda tid: mock_detail if tid == "task-found" else None,
        ):
            resp_found = test_client.get("/api/admin/operations/tasks/task-found")
            assert resp_found.status_code == 200
            assert resp_found.json()["task_id"] == "task-found"

            resp_missing = test_client.get("/api/admin/operations/tasks/task-missing")
            assert resp_missing.status_code == 404


class TestOperationsServiceResilience:
    """Test operations service resilience when broker or workers fail."""

    @pytest.mark.asyncio
    async def test_inspect_celery_broker_failure(self) -> None:
        from camply.server.services.operations import _inspect_celery_sync

        with patch("camply.server.services.operations.Celery") as mock_celery:
            mock_app = MagicMock()
            mock_app.control.inspect.side_effect = ConnectionError("Broker unreachable")
            mock_celery.return_value = mock_app

            connected, workers, act_tot, res_tot, sch_tot = _inspect_celery_sync()
            assert connected is False
            assert workers == []
            assert act_tot is None

    @pytest.mark.asyncio
    async def test_inspect_celery_accepts_msgpack_replies(self) -> None:
        """Workers reply in msgpack, so the inspect client must accept it."""
        from camply.server.services.operations import _inspect_celery_sync

        with patch("camply.server.services.operations.Celery") as mock_celery:
            mock_app = MagicMock()
            mock_celery.return_value = mock_app

            _inspect_celery_sync()

            assert "msgpack" in mock_app.conf.accept_content

    @pytest.mark.asyncio
    async def test_query_valkey_overview_failure(self) -> None:
        from camply.server.services.operations import _query_valkey_overview_sync

        with patch("camply.server.services.operations._get_redis_client") as mock_r:
            mock_r.side_effect = ConnectionError("Valkey unreachable")

            with pytest.raises(ConnectionError):
                _query_valkey_overview_sync()


@pytest.mark.asyncio
async def test_overview_outage_preserves_last_successful_snapshot() -> None:
    """Unavailable telemetry is marked stale without replacing known depth by zero."""
    from camply.server.services import operations

    with (
        patch.object(operations, "_cached_overview", None),
        patch.object(operations, "_cached_overview_time", 0),
    ):
        with (
            patch.object(
                operations, "_inspect_celery_sync", return_value=(True, [], 0, 0, 0)
            ),
            patch.object(
                operations, "_query_valkey_overview_sync", return_value=(7, None)
            ),
        ):
            healthy = await operations.get_operations_overview()
        operations._cached_overview_time = 0
        with (
            patch.object(
                operations, "_inspect_celery_sync", return_value=(False, [], 0, 0, 0)
            ),
            patch.object(
                operations,
                "_query_valkey_overview_sync",
                side_effect=ConnectionError("synthetic outage"),
            ),
        ):
            unavailable = await operations.get_operations_overview()
        assert unavailable.stale
        assert not unavailable.telemetry_available
        assert not unavailable.inspection_available
        assert not unavailable.broker_connected
        assert unavailable.queue_depth == 7
        assert unavailable.last_successful_at == healthy.last_successful_at


def test_partial_worker_inspection_retains_successful_replies() -> None:
    """A failed inspection call does not erase successful worker workload replies."""
    from camply.server.services.operations import _inspect_celery_sync

    with patch("camply.server.services.operations.Celery") as factory:
        inspector = factory.return_value.control.inspect.return_value
        inspector.ping.return_value = {"worker-1": {"ok": "pong"}}
        inspector.active.return_value = {"worker-1": [{"id": "synthetic-task"}]}
        inspector.reserved.side_effect = ConnectionError("synthetic outage")
        inspector.scheduled.return_value = {}
        available, workers, active, _, _ = _inspect_celery_sync()
    assert not available
    assert workers[0].name == "worker-1"
    assert active == 1


@pytest.mark.parametrize(
    "missing_reply", [None, {}, {"worker-1": {"error": "Unavailable"}}]
)
def test_unanswered_workload_is_unknown(missing_reply: dict | None) -> None:
    """Ping alone cannot establish that a worker has no running tasks."""
    from camply.server.services.operations import _inspect_celery_sync

    with patch("camply.server.services.operations.Celery") as factory:
        inspector = factory.return_value.control.inspect.return_value
        inspector.ping.return_value = {"worker-1": {"ok": "pong"}}
        inspector.active.return_value = missing_reply
        inspector.reserved.return_value = {"worker-1": []}
        inspector.scheduled.return_value = {"worker-1": []}
        available, workers, active, reserved, scheduled = _inspect_celery_sync()
    assert not available
    assert workers[0].active_tasks is None
    assert active is None
    assert reserved == scheduled == 0


def test_task_telemetry_outage_is_not_an_empty_success() -> None:
    """An unreadable telemetry stream exposes an outage rather than an idle queue."""
    from camply.server.services.operations import _get_recent_tasks_sync

    with patch(
        "camply.server.services.operations._get_redis_client",
        side_effect=ConnectionError("synthetic outage"),
    ):
        response = _get_recent_tasks_sync()
    assert not response.available
    assert response.error_message


def test_task_history_excludes_expired_records_and_identifies_attempts() -> None:
    """Legacy retry records have distinct event IDs and obey the visible 24-hour window."""
    from camply.server.services.operations import _get_recent_tasks_sync

    now = dt.datetime.now(tz=dt.timezone.utc)

    def record(finished_at: dt.datetime, outcome: str) -> dict[str, str]:
        """Build a synthetic telemetry record from a previous producer version."""
        return {
            "task_id": "same-task",
            "task_name": "synthetic.task",
            "finished_at": finished_at.isoformat(),
            "outcome": outcome,
        }

    with patch("camply.server.services.operations._get_redis_client") as client:
        client.return_value.xrevrange.return_value = [
            ("3-0", record(now, "success")),
            ("2-0", record(now - dt.timedelta(minutes=1), "retrying")),
            ("1-0", record(now - dt.timedelta(hours=25), "error")),
        ]
        response = _get_recent_tasks_sync()
    assert response.total == 2
    assert [task.event_id for task in response.tasks] == ["3-0", "2-0"]
    assert response.tasks[0].attempt is None


def test_idle_worker_reports_measured_zero() -> None:
    """Empty task lists from a responding worker are measured zeros."""
    from camply.server.services.operations import _inspect_celery_sync

    with patch("camply.server.services.operations.Celery") as factory:
        inspector = factory.return_value.control.inspect.return_value
        inspector.ping.return_value = {"worker-1": {"ok": "pong"}}
        for method in ("active", "reserved", "scheduled"):
            getattr(inspector, method).return_value = {"worker-1": []}
        available, _, active, reserved, scheduled = _inspect_celery_sync()
    assert available
    assert active == reserved == scheduled == 0


class TestSyncProviders:
    """Tests for the POST /api/admin/operations/sync-providers endpoint."""

    def test_sync_providers_non_admin_forbidden(
        self, test_client: TestClient, non_admin_user: CurrentUser
    ) -> None:
        """Non-admin user cannot trigger provider sync."""
        response = test_client.post("/api/admin/operations/sync-providers")
        assert response.status_code == 403
        assert response.json()["detail"]["error"] == "ERR_ADMIN_REQUIRED"

    def test_sync_providers_success(
        self, test_client: TestClient, admin_user: CurrentUser
    ) -> None:
        """Admin user can trigger provider catalog sync successfully."""
        with patch(
            "camply.server.routers.admin.trigger_provider_sync",
            return_value="mock-task-id-12345",
        ) as mock_sync:
            response = test_client.post("/api/admin/operations/sync-providers")
            assert response.status_code == 200
            data = response.json()
            assert data["task_id"] == "mock-task-id-12345"
            assert data["status"] == "queued"
            assert "initiated" in data["message"].lower()
            mock_sync.assert_awaited_once()

    def test_sync_providers_broker_failure(
        self, test_client: TestClient, admin_user: CurrentUser
    ) -> None:
        """Broker unreachable returns 503."""
        with patch(
            "camply.server.routers.admin.trigger_provider_sync",
            side_effect=Exception("Connection refused to Valkey"),
        ):
            response = test_client.post("/api/admin/operations/sync-providers")
            assert response.status_code == 503
            assert "unreachable" in response.json()["detail"].lower()


def test_dispatch_sync_all_providers() -> None:
    """Verify dispatch_sync_all_providers calls send_task on Celery app."""
    from camply.server.services.operations import dispatch_sync_all_providers

    with patch("camply.server.services.operations.Celery") as mock_celery_cls:
        mock_app = MagicMock()
        mock_task = MagicMock()
        mock_task.id = "task-sync-999"
        mock_app.send_task.return_value = mock_task
        mock_celery_cls.return_value = mock_app

        task_id = dispatch_sync_all_providers()
        assert task_id == "task-sync-999"
        mock_app.send_task.assert_called_once_with("catalog.sync_all", queue="celery")


class TestOperationsServiceDetails:
    """Behavioral tests for Valkey parsing, caching, task filtering, and local operations."""

    def test_query_valkey_overview_parses_discovery_and_handles_corrupt_json(
        self,
    ) -> None:
        """Valid discovery JSON is parsed; corrupt JSON falls back to None while keeping queue depth."""
        from camply.server.services.operations import _query_valkey_overview_sync

        ts = "2026-10-15T12:30:00+00:00"
        valid_payload = (
            f'{{"timestamp": "{ts}", "targets_discovered": 12, '
            f'"targets_enqueued": 9, "status": "success"}}'
        )
        fake_pipe = MagicMock()
        fake_pipe.execute.return_value = (4, valid_payload.encode("utf-8"))
        fake_redis = MagicMock()
        fake_redis.pipeline.return_value = fake_pipe

        with patch(
            "camply.server.services.operations._get_redis_client",
            return_value=fake_redis,
        ):
            depth, meta = _query_valkey_overview_sync()

        assert depth == 4
        assert meta is not None
        assert meta.targets_discovered == 12
        assert meta.targets_enqueued == 9
        assert meta.status == "success"

        # Malformed JSON must not discard queue depth
        fake_pipe.execute.return_value = (6, "{not-valid-json")
        with patch(
            "camply.server.services.operations._get_redis_client",
            return_value=fake_redis,
        ):
            depth2, meta2 = _query_valkey_overview_sync()

        assert depth2 == 6
        assert meta2 is None

    @pytest.mark.asyncio
    async def test_overview_uses_in_memory_cache_and_handles_celery_exception(
        self,
    ) -> None:
        """Within 10s cached snapshot is reused; Celery thread exceptions mark inspection unavailable."""
        from camply.server.services import operations

        with (
            patch.object(operations, "_cached_overview", None),
            patch.object(operations, "_cached_overview_time", 0.0),
        ):
            with (
                patch.object(
                    operations,
                    "_inspect_celery_sync",
                    side_effect=RuntimeError("celery thread crashed"),
                ) as mock_inspect,
                patch.object(
                    operations,
                    "_query_valkey_overview_sync",
                    return_value=(3, None),
                ) as mock_valkey,
            ):
                first = await operations.get_operations_overview()
                second = await operations.get_operations_overview()

            assert first is second
            assert mock_inspect.call_count == 1
            assert mock_valkey.call_count == 1
            assert first.broker_connected is True
            assert first.telemetry_available is True
            assert first.inspection_available is False
            assert first.stale is True
            assert first.queue_depth == 3
            assert first.workers == []
            assert first.error_message == "Worker inspection unavailable or incomplete"

    def test_recent_tasks_filters_and_normalizes_naive_timestamps(self) -> None:
        """Task stream filters by task_name, outcome, provider id/name, search, and skips invalid entries."""
        from camply.server.services.operations import _get_recent_tasks_sync

        now_naive = dt.datetime.now(tz=dt.timezone.utc).replace(tzinfo=None)
        records = [
            (
                "4-0",
                {
                    "task_id": "t-match",
                    "task_name": "search.check_availability",
                    "worker": "celery@w1",
                    "finished_at": now_naive.isoformat(),
                    "duration_ms": "123.5",
                    "entity_type": "target",
                    "entity_id": "ent-42",
                    "outcome": "success",
                    "provider_id": "1",
                    "provider_name": "Recreation.gov",
                    "search_name": "Upper Pines",
                    "search_dates": "2026-08-01 -> 2026-08-03",
                },
            ),
            (
                "3-0",
                {
                    "task_id": "t-other-outcome",
                    "task_name": "search.check_availability",
                    "finished_at": now_naive.isoformat(),
                    "outcome": "error",
                    "provider_id": "2",
                    "provider_name": "ReserveCalifornia",
                    "search_name": "Big Basin",
                },
            ),
            ("2-0", {"task_id": "t-missing-ts", "outcome": "success"}),
            (
                "1-0",
                {
                    "task_id": "t-bad-ts",
                    "finished_at": "not-a-date",
                    "outcome": "success",
                },
            ),
        ]

        with patch("camply.server.services.operations._get_redis_client") as mock_r:
            mock_r.return_value.xrevrange.return_value = records

            by_name = _get_recent_tasks_sync(
                task_name="check_availability",
                outcome="success",
                provider="recreation_gov",
                search="upper pines",
            )
            by_id = _get_recent_tasks_sync(provider="1")
            no_match_provider = _get_recent_tasks_sync(provider="unknown_prov")
            no_match_task = _get_recent_tasks_sync(task_name="nonexistent")
            no_match_search = _get_recent_tasks_sync(search="yosemite-missing")

        assert by_name.total == 1
        assert by_name.tasks[0].task_id == "t-match"
        assert by_name.tasks[0].finished_at.tzinfo == dt.timezone.utc
        assert by_id.total == 1
        assert no_match_provider.total == 0
        assert no_match_task.total == 0
        assert no_match_search.total == 0

    @pytest.mark.asyncio
    async def test_get_task_detail_reads_valkey_and_handles_missing_or_errors(
        self,
    ) -> None:
        """Task detail resolves valid JSON payloads and returns None on missing or broken entries."""
        from camply.server.services import operations

        payload = (
            '{"task_id": "abc-1", "task_name": "search.check_availability", '
            '"worker": "celery@w1", "finished_at": "2026-10-15T00:00:00+00:00", '
            '"duration_ms": 42.0, "outcome": "success", "provider_id": 1}'
        )
        fake_redis = MagicMock()
        fake_redis.get.return_value = payload

        with patch(
            "camply.server.services.operations._get_redis_client",
            return_value=fake_redis,
        ):
            detail = await operations.get_task_detail("abc-1")
        assert detail is not None
        assert detail.task_id == "abc-1"
        assert detail.provider_id == 1

        fake_redis.get.return_value = None
        with patch(
            "camply.server.services.operations._get_redis_client",
            return_value=fake_redis,
        ):
            assert await operations.get_task_detail("missing") is None

        fake_redis.get.side_effect = ConnectionError("valkey down")
        with patch(
            "camply.server.services.operations._get_redis_client",
            return_value=fake_redis,
        ):
            assert await operations.get_task_detail("abc-1") is None

    @pytest.mark.asyncio
    async def test_local_operations_filtering_detail_and_uninitialized_errors(
        self,
    ) -> None:
        """Local operations enforce runner presence/health and filter retained attempts accurately."""
        from fastapi import HTTPException

        from camply.server.config import RuntimeMode
        from camply.server.services import local_operations, operations

        with patch.object(local_operations, "runner", None):
            with pytest.raises(HTTPException) as exc_info:
                local_operations.get_runner()
            assert exc_info.value.status_code == 503

        now = dt.datetime.now(tz=dt.timezone.utc)
        fake_runner = MagicMock()
        fake_runner.healthy = False
        fake_runner.recent.return_value = [
            {
                "task_id": "local-1",
                "task_name": "search.check_availability",
                "worker": "local",
                "finished_at": now,
                "duration_ms": 20.0,
                "entity_type": "target",
                "entity_id": "cg-9",
                "outcome": "success",
                "provider_id": 1,
                "provider_name": "Recreation.gov",
                "search_name": "North Pines",
                "search_dates": "2026-07-01 -> 2026-07-02",
            },
            {
                "task_id": "local-2",
                "task_name": "catalog.sync_all",
                "worker": "local",
                "finished_at": now,
                "duration_ms": 50.0,
                "entity_type": None,
                "entity_id": None,
                "outcome": "error",
                "provider_id": 2,
                "provider_name": "ReserveCalifornia",
                "search_name": None,
                "search_dates": None,
            },
        ]

        with (
            patch.object(local_operations, "runner", fake_runner),
            patch.object(
                operations.backend_config, "runtime_mode", RuntimeMode.STANDALONE
            ),
        ):
            filtered = await local_operations.get_recent_tasks(
                task_name="check_availability",
                outcome="success",
                provider="recreation",
                search="north pines",
            )
            assert filtered.total == 1
            assert filtered.tasks[0].task_id == "local-1"
            assert {p.name for p in filtered.available_providers} == {
                "Recreation.gov",
                "ReserveCalifornia",
            }

            detail = await operations.get_task_detail("local-2")
            assert detail is not None
            assert detail.task_name == "catalog.sync_all"
            assert await operations.get_task_detail("unknown-local") is None

            with pytest.raises(HTTPException) as unhealthy_exc:
                await local_operations.trigger_provider_sync()
            assert unhealthy_exc.value.status_code == 503


def test_operations_tasks_merges_db_and_observed_providers(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """GET /api/admin/operations/tasks merges DB catalog providers with observed task providers."""
    from camply.server.schemas import AdminProviderOption
    from camply.server.services.operations import _get_recent_tasks_sync

    now = dt.datetime.now(tz=dt.timezone.utc)
    db_opts = [
        AdminProviderOption(id=1, key="1", name="Recreation.gov", enabled=True),
        AdminProviderOption(id=2, key="2", name="ReserveCalifornia", enabled=True),
    ]
    with patch("camply.server.services.operations._get_redis_client") as client:
        client.return_value.xrevrange.return_value = [
            (
                "2-0",
                {
                    "task_id": "t-1",
                    "task_name": "search.check_availability",
                    "finished_at": now.isoformat(),
                    "outcome": "success",
                    "provider_id": "99",
                    "provider_name": "GoingToCamp",
                },
            ),
            (
                "1-0",
                {
                    "task_id": "t-2",
                    "task_name": "search.check_availability",
                    "finished_at": now.isoformat(),
                    "outcome": "success",
                    "provider_id": "1",
                    "provider_name": "Recreation.gov",
                },
            ),
        ]
        # Filtering by provider=1 still returns all available_providers
        resp = _get_recent_tasks_sync(provider="1", db_providers=db_opts)

    assert resp.total == 1
    assert [p.name for p in resp.available_providers] == [
        "GoingToCamp",
        "Recreation.gov",
        "ReserveCalifornia",
    ]


def test_operations_tasks_non_admin_forbidden(
    test_client: TestClient, non_admin_user: CurrentUser
) -> None:
    """Non-admin users receive 403 on /api/admin/operations/tasks."""
    resp = test_client.get("/api/admin/operations/tasks")
    assert resp.status_code == 403
