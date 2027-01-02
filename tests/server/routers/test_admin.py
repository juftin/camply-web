"""
Tests for Admin Router endpoints (user, scan, target, overview, and audit).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from camply.db.models import (
    AccessRequest,
    AdminAuditEvent,
    ScanResult,
    UniqueTarget,
    User,
    UserScan,
)
from camply.db.models.access_request import AccessRequestStatus
from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from tests.server.conftest import maker


@pytest.fixture
def admin_user_data() -> dict:
    u_id = uuid.uuid4()
    return {
        "id": u_id,
        "email": f"admin_test_{u_id.hex[:6]}@camply.local",
        "is_admin": True,
        "scanning_enabled": True,
        "is_invited": True,
    }


@pytest.fixture
def regular_user_data() -> dict:
    u_id = uuid.uuid4()
    return {
        "id": u_id,
        "email": f"regular_test_{u_id.hex[:6]}@camply.local",
        "is_admin": False,
        "scanning_enabled": True,
        "is_invited": True,
    }


@pytest.fixture
def override_admin(admin_user_data: dict) -> Generator[CurrentUser, None, None]:
    curr = CurrentUser(
        id=admin_user_data["id"],
        email=admin_user_data["email"],
        is_invited=True,
        is_admin=True,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: curr
    yield curr
    app.dependency_overrides.pop(resolve_current_user, None)


@pytest.fixture
def override_non_admin(regular_user_data: dict) -> Generator[CurrentUser, None, None]:
    curr = CurrentUser(
        id=regular_user_data["id"],
        email=regular_user_data["email"],
        is_invited=True,
        is_admin=False,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: curr
    yield curr
    app.dependency_overrides.pop(resolve_current_user, None)


class TestAdminAuthorization:
    """Test that all admin endpoints reject non-admin access with 403."""

    endpoints = [
        ("GET", "/api/admin/overview", None),
        ("GET", "/api/admin/users", None),
        (
            "POST",
            "/api/admin/users",
            {"email": "new@example.test", "password": "password123"},
        ),
        ("GET", f"/api/admin/users/{uuid.uuid4()}", None),
        ("PATCH", f"/api/admin/users/{uuid.uuid4()}", {"scanning_enabled": False}),
        ("GET", "/api/admin/scans", None),
        ("GET", f"/api/admin/scans/{uuid.uuid4()}", None),
        ("PATCH", f"/api/admin/scans/{uuid.uuid4()}", {"is_active": False}),
        ("GET", f"/api/admin/targets/{uuid.uuid4()}", None),
        ("GET", "/api/admin/audit", None),
        ("GET", "/api/admin/trends", None),
        ("GET", "/api/admin/operations/tasks", None),
    ]

    def test_non_admin_forbidden_on_all_endpoints(
        self, test_client: TestClient, override_non_admin: CurrentUser
    ) -> None:
        for method, path, json_data in self.endpoints:
            if method == "GET":
                resp = test_client.get(path)
            elif method == "POST":
                resp = test_client.post(path, json=json_data)
            elif method == "PATCH":
                resp = test_client.patch(path, json=json_data)
            assert resp.status_code == 403, f"{method} {path} did not return 403"
            assert resp.json()["detail"]["error"] == "ERR_ADMIN_REQUIRED"


class TestAdminEndpoints:
    """Test functionality of all admin endpoints."""

    @pytest.mark.asyncio
    async def test_admin_overview_and_staleness(
        self, test_client: TestClient, override_admin: CurrentUser
    ) -> None:
        # Seed test data for overview
        async with maker() as session:
            admin_u = User(
                id=override_admin.id,
                email=override_admin.email,
                is_admin=True,
                scanning_enabled=True,
            )
            suspended_u = User(
                id=uuid.uuid4(),
                email="over_susp@example.com",
                is_admin=False,
                scanning_enabled=False,
            )
            active_u = User(
                id=uuid.uuid4(),
                email="over_act@example.com",
                is_admin=False,
                scanning_enabled=True,
            )
            session.add_all([admin_u, suspended_u, active_u])

            today = dt.datetime.now(tz=dt.timezone.utc).date()
            # Target 1: active and recently checked
            t1 = UniqueTarget(
                provider_id=1,
                campground_id="cg_1",
                start_date=today + dt.timedelta(days=10),
                end_date=today + dt.timedelta(days=12),
                last_checked_at=dt.datetime.now(tz=dt.timezone.utc),
            )
            # Target 2: active subscriber but never checked and old -> overdue
            t2 = UniqueTarget(
                provider_id=1,
                campground_id="cg_1",
                start_date=today + dt.timedelta(days=14),
                end_date=today + dt.timedelta(days=16),
                created_at=dt.datetime.now(tz=dt.timezone.utc)
                - dt.timedelta(seconds=1000),
            )
            # Target 3: only suspended subscriber -> dormant
            t3 = UniqueTarget(
                provider_id=1,
                campground_id="cg_1",
                start_date=today + dt.timedelta(days=18),
                end_date=today + dt.timedelta(days=20),
                created_at=dt.datetime.now(tz=dt.timezone.utc)
                - dt.timedelta(seconds=1000),
            )
            session.add_all([t1, t2, t3])
            await session.flush()

            # Scans
            s1 = UserScan(user_id=active_u.id, target_id=t1.id, is_active=True)
            s2 = UserScan(user_id=active_u.id, target_id=t2.id, is_active=True)
            s3 = UserScan(user_id=suspended_u.id, target_id=t3.id, is_active=True)
            session.add_all([s1, s2, s3])
            await session.commit()

        resp = test_client.get("/api/admin/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_users"] >= 3
        assert data["scanning_enabled_users"] >= 2
        assert data["total_scans"] >= 3
        assert data["saved_active_scans"] >= 3
        assert data["eligible_scans"] >= 2
        assert data["eligible_targets"] >= 2
        assert data["overdue_targets"] >= 1

    @pytest.mark.asyncio
    async def test_admin_users_search_filter_redaction_and_patch(
        self, test_client: TestClient, override_admin: CurrentUser
    ) -> None:
        user_id = uuid.uuid4()
        user_email = f"searchable_{user_id.hex[:6]}@example.com"

        async with maker() as session:
            u = User(
                id=user_id,
                email=user_email,
                pushover_token="secret_token_123",
                scanning_enabled=True,
                is_invited=True,
            )
            session.add(u)
            await session.commit()

        # 1. Search by email
        resp = test_client.get(f"/api/admin/users?search={user_email[:12]}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        matched = [x for x in data["users"] if x["id"] == str(user_id)]
        assert len(matched) == 1
        assert matched[0]["has_pushover_token"] is True
        assert "secret_token_123" not in str(resp.json())  # redaction check

        # 2. Get user detail
        detail_resp = test_client.get(f"/api/admin/users/{user_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["has_pushover_token"] is True
        assert "secret_token_123" not in str(detail_resp.json())

        # 3. Patch scanning_enabled and verify audit
        patch_resp = test_client.patch(
            f"/api/admin/users/{user_id}",
            json={"scanning_enabled": False},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["scanning_enabled"] is False

        # Verify DB and audit event
        async with maker() as session:
            u_check = (
                await session.execute(select(User).where(User.id == user_id))
            ).scalar_one()
            assert u_check.scanning_enabled is False

            audit_res = await session.execute(
                select(AdminAuditEvent).where(
                    AdminAuditEvent.subject_id == user_id,
                    AdminAuditEvent.action == "user.scanning_enabled",
                )
            )
            audit = audit_res.scalar_one()
            assert audit.actor_id == override_admin.id
            assert audit.prev_value is True
            assert audit.new_value is False

    @pytest.mark.asyncio
    async def test_admin_scans_management_and_target_detail(
        self, test_client: TestClient, override_admin: CurrentUser
    ) -> None:
        user_id = uuid.uuid4()
        target_id = uuid.uuid4()
        scan_id = uuid.uuid4()

        async with maker() as session:
            admin_u = User(
                id=override_admin.id,
                email=override_admin.email,
                is_admin=True,
                scanning_enabled=True,
            )
            u = User(
                id=user_id,
                email=f"scan_admin_{user_id.hex[:6]}@example.com",
                scanning_enabled=True,
            )
            # Stay dates are relative to today: scan results in the past are
            # filtered out, and a fixed date eventually expires.
            stay_start = dt.date.today() + dt.timedelta(days=7)
            t = UniqueTarget(
                id=target_id,
                provider_id=1,
                campground_id="cg_1",
                start_date=stay_start,
                end_date=stay_start + dt.timedelta(days=2),
            )
            s = UserScan(
                id=scan_id,
                user_id=u.id,
                target_id=t.id,
                is_active=True,
            )
            res = ScanResult(
                target_id=t.id,
                campsite_id="site_admin_1",
                available_dates=[stay_start.isoformat()],
            )
            session.add_all([admin_u, u, t, s, res])
            await session.commit()

        # 1. List admin scans
        list_resp = test_client.get(f"/api/admin/scans?owner_id={user_id}")
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 1
        item = list_resp.json()["scans"][0]
        assert item["id"] == str(scan_id)
        assert item["is_active"] is True
        assert item["is_eligible"] is True

        # 2. Get scan detail
        detail_resp = test_client.get(f"/api/admin/scans/{scan_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["id"] == str(scan_id)
        assert len(detail_resp.json()["results"]) == 1
        assert detail_resp.json()["results"][0]["campsite_id"] == "site_admin_1"

        # 3. Patch scan is_active=False
        pause_resp = test_client.patch(
            f"/api/admin/scans/{scan_id}",
            json={"is_active": False},
        )
        assert pause_resp.status_code == 200
        assert pause_resp.json()["is_active"] is False
        assert pause_resp.json()["is_eligible"] is False

        # 4. Suspend user then attempt to resume scan -> expect 403
        async with maker() as session:
            user_row = (
                await session.execute(select(User).where(User.id == user_id))
            ).scalar_one()
            user_row.scanning_enabled = False
            await session.commit()

        resume_forbidden = test_client.patch(
            f"/api/admin/scans/{scan_id}",
            json={"is_active": True},
        )
        assert resume_forbidden.status_code == 403
        assert resume_forbidden.json()["detail"]["error"] == "ERR_SCANNING_DISABLED"

        # 5. Target detail
        t_resp = test_client.get(f"/api/admin/targets/{target_id}")
        assert t_resp.status_code == 200
        t_data = t_resp.json()
        assert t_data["id"] == str(target_id)
        assert t_data["total_subscribers"] == 1
        assert t_data["eligible_subscribers"] == 0
        assert t_data["status"] == "dormant"
        assert len(t_data["subscribers"]) == 1

        # 6. Audit list endpoint
        audit_resp = test_client.get("/api/admin/audit")
        assert audit_resp.status_code == 200
        assert audit_resp.json()["total"] >= 1
        latest = audit_resp.json()["events"][0]
        assert latest["actor_email"] == override_admin.email


def test_overview_frontend_contract(
    test_client: TestClient, override_admin: CurrentUser
) -> None:
    """Overview includes every displayed count and the actual overdue threshold."""
    from camply.server.__about__ import __version__
    from camply.server.config import backend_config

    data = test_client.get("/api/admin/overview").json()
    assert data["version"] == __version__
    assert (
        data["suspended_users"] == data["total_users"] - data["scanning_enabled_users"]
    )
    assert data["dormant_targets"] == data["total_targets"] - data["eligible_targets"]
    assert data["heartbeat_interval_seconds"] == backend_config.heartbeat_interval
    assert data["heartbeat_interval_seconds"] == 300
    assert data["target_cooldown_seconds"] == backend_config.target_cooldown
    assert (
        data["overdue_threshold_seconds"]
        == backend_config.target_cooldown + 2 * backend_config.heartbeat_interval
    )


@pytest.mark.asyncio
async def test_target_status_filter_and_subscriber_pagination(
    test_client: TestClient, override_admin: CurrentUser
) -> None:
    """Overdue links select overdue targets, retaining paginated subscribers."""
    now = dt.datetime.now(tz=dt.timezone.utc)
    async with maker() as session:
        user = User(email=f"filter-{uuid.uuid4()}@example.test", scanning_enabled=True)
        session.add(user)
        targets = [
            UniqueTarget(
                provider_id=1,
                campground_id="cg_1",
                start_date=now.date() + dt.timedelta(days=days_ahead),
                end_date=now.date() + dt.timedelta(days=days_ahead + 1),
                created_at=now - dt.timedelta(seconds=1000),
                last_checked_at=checked,
            )
            for days_ahead, checked in [(7, None), (9, now)]
        ]
        session.add_all(targets)
        await session.flush()
        session.add_all(
            [
                UserScan(user_id=user.id, target_id=target.id, is_active=True)
                for target in targets
            ]
        )
        await session.commit()
        overdue_id, active_id = [str(target.id) for target in targets]
        user_id = str(user.id)
    overdue = test_client.get(
        f"/api/admin/scans?owner_id={user_id}&target_status=overdue"
    ).json()
    assert {scan["target_id"] for scan in overdue["scans"]} == {overdue_id}
    active = test_client.get(
        f"/api/admin/scans?owner_id={user_id}&target_status=active"
    ).json()
    assert {scan["target_id"] for scan in active["scans"]} == {active_id}
    target = test_client.get(f"/api/admin/targets/{active_id}?limit=1&offset=1").json()
    assert target["status"] == "active"
    assert target["subscribers_total"] == 1
    assert target["subscribers"] == []


async def _seed_admin_area_fixture() -> tuple[str, str, str, str]:
    """Seed a synthetic area scan with overdue and checked targets plus one result."""
    from camply.db.coverage import definition_hash, reconcile_coverage
    from camply.db.models import Campground, RecreationArea, ScanResult

    now = dt.datetime.now(tz=dt.timezone.utc)
    area_id = f"admin-area-{uuid.uuid4().hex[:8]}"
    cg1_id = f"admin-cg1-{uuid.uuid4().hex[:8]}"
    cg2_id = f"admin-cg2-{uuid.uuid4().hex[:8]}"
    async with maker() as session:
        user = User(
            email=f"area-admin-{uuid.uuid4()}@example.test",
            scanning_enabled=True,
        )
        area = RecreationArea(
            id=area_id, provider_id=1, name="Admin Park", enabled=True
        )
        cg1 = Campground(
            id=cg1_id,
            provider_id=1,
            recreation_area_id=area_id,
            name="Admin Camp 1",
            enabled=True,
            reservable=True,
        )
        cg2 = Campground(
            id=cg2_id,
            provider_id=1,
            recreation_area_id=area_id,
            name="Admin Camp 2",
            enabled=True,
            reservable=True,
        )
        session.add_all([user, area, cg1, cg2])
        await session.flush()
        area_scan = UserScan(
            user_id=user.id,
            provider_id=1,
            destination_type="recreation_area",
            recreation_area_id=area_id,
            destination_name="Admin Park",
            coverage_mode="selected",
            selected_campgrounds=[
                {"id": cg1_id, "name": "Admin Camp 1"},
                {"id": cg2_id, "name": "Admin Camp 2"},
            ],
            start_date=dt.date(2027, 7, 1),
            end_date=dt.date(2027, 7, 4),
            min_stay_length=1,
            is_active=True,
            coverage=[],
            definition_hash=definition_hash(
                provider_id=1,
                destination_type="recreation_area",
                destination_id=area_id,
                start_date=dt.date(2027, 7, 1),
                end_date=dt.date(2027, 7, 4),
                coverage_mode="selected",
                selected_ids=[cg1_id, cg2_id],
            ),
        )
        session.add(area_scan)
        await session.flush()
        await session.refresh(area_scan, ["coverage"])
        await reconcile_coverage(session, area_scan)
        await session.flush()
        target_by_cg = {
            link.target.campground_id: link.target for link in area_scan.coverage
        }
        target_by_cg[cg1_id].created_at = now - dt.timedelta(seconds=1000)
        target_by_cg[cg1_id].last_checked_at = None
        target_by_cg[cg2_id].last_checked_at = now
        session.add(
            ScanResult(
                target_id=target_by_cg[cg1_id].id,
                campsite_id="site-a",
                campsite_name="Site A",
                available_dates=["2027-07-01"],
            )
        )
        await session.commit()
        return str(user.id), str(area_scan.id), cg2_id, str(target_by_cg[cg2_id].id)


@pytest.mark.asyncio
async def test_admin_area_scans_disabled_subscribers_and_prometheus_gauge(
    test_client: TestClient,
    override_admin: CurrentUser,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admin endpoints & Prometheus gauges accurately reflect area scans and disabled members."""
    from types import SimpleNamespace

    from camply.db.models import Campground
    from camply.server._prometheus import ELIGIBLE_TARGETS, refresh_db_gauges

    monkeypatch.setattr("camply.db.config.db", SimpleNamespace(get_session=maker))
    user_id, scan_id, cg2_id, cg2_target_id = await _seed_admin_area_fixture()

    listed = test_client.get(
        f"/api/admin/scans?owner_id={user_id}&target_status=overdue"
    ).json()
    assert len(listed["scans"]) == 1
    row = listed["scans"][0]
    assert row["id"] == scan_id
    assert row["destination_type"] == "recreation_area"
    assert row["destination_name"] == "Admin Park"
    assert row["coverage_mode"] == "selected"
    assert row["eligible_campground_count"] == 2
    assert row["found_count"] == 1

    detail = test_client.get(f"/api/admin/scans/{scan_id}").json()
    assert len(detail["campgrounds"]) == 2
    assert len(detail["results"]) == 1
    assert detail["results"][0]["campground_name"] == "Admin Camp 1"

    await refresh_db_gauges()
    before_gauge = ELIGIBLE_TARGETS._value.get()

    # Disable cg2 in catalog: target detail retains total subscriber link while eligible=0
    # and Prometheus gauge excludes the disabled member target.
    async with maker() as session:
        cg2_row = await session.get(Campground, (cg2_id, 1))
        assert cg2_row is not None
        cg2_row.enabled = False
        await session.commit()

    target_detail = test_client.get(f"/api/admin/targets/{cg2_target_id}").json()
    assert target_detail["subscribers_total"] == 1
    assert len(target_detail["subscribers"]) == 1

    await refresh_db_gauges()
    after_gauge = ELIGIBLE_TARGETS._value.get()
    assert after_gauge == before_gauge - 1


@pytest.mark.asyncio
async def test_admin_scans_expose_criteria_and_filter_results_by_weekdays(
    test_client: TestClient,
    override_admin: CurrentUser,
) -> None:
    """Admin scan list & detail serialize allowed_weekdays/preferred_types/row_version and filter results."""
    user_id, scan_id, _, _ = await _seed_admin_area_fixture()
    async with maker() as session:
        scan = await session.get(UserScan, uuid.UUID(scan_id))
        assert scan is not None
        # 2027-07-01 is a Thursday (weekday=3); restrict to Friday (weekday=4) to filter out Site A.
        scan.allowed_weekdays = [4]
        scan.preferred_types = ["Standard Electric"]
        await session.commit()

    listed = test_client.get(f"/api/admin/scans?owner_id={user_id}").json()
    assert len(listed["scans"]) == 1
    row = listed["scans"][0]
    assert row["allowed_weekdays"] == [4]
    assert row["preferred_types"] == ["Standard Electric"]
    assert row["row_version"] == scan.row_version
    assert row["found_count"] == 0

    detail = test_client.get(f"/api/admin/scans/{scan_id}").json()
    assert detail["allowed_weekdays"] == [4]
    assert detail["preferred_types"] == ["Standard Electric"]
    assert detail["found_count"] == 0
    assert detail["results"] == []


@pytest.mark.asyncio
async def test_admin_overview_pulse_pending_invites_dedup_and_outage_resilience(
    test_client: TestClient,
    override_admin: CurrentUser,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Overview returns pending invite counts, deduplication ratio, and non-blocking health."""
    from unittest.mock import AsyncMock

    from camply.server.routers import admin as admin_mod

    async with maker() as session:
        session.add(
            AccessRequest(
                id=uuid.uuid4(),
                email=f"pending_{uuid.uuid4().hex[:6]}@camply.local",
                name="Waiting Camper",
                status=AccessRequestStatus.PENDING,
            )
        )
        await session.commit()

    monkeypatch.setattr(
        admin_mod,
        "get_operations_overview",
        AsyncMock(side_effect=RuntimeError("broker unreachable")),
    )
    monkeypatch.setattr(
        admin_mod,
        "get_overview_activity_highlights",
        AsyncMock(return_value=(None, False, 0)),
    )

    resp = test_client.get("/api/admin/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["pending_access_requests"] >= 1
    assert body["health"]["operations_stale"] is True
    assert body["health"]["monitoring_available"] is False
    assert body["health"]["overall_status"] == "degraded"
    assert body["activity_highlights"] is None
    if body["eligible_targets"] > 0:
        assert body["deduplication_ratio"] == round(
            body["eligible_scans"] / body["eligible_targets"], 2
        )
    else:
        assert body["deduplication_ratio"] is None


@pytest.mark.asyncio
async def test_admin_scans_search_and_resolved_provider_name(
    test_client: TestClient,
    override_admin: CurrentUser,
) -> None:
    """Scans list supports case-insensitive search and returns DB provider_name on list, detail, and target."""
    import datetime

    from camply.db.models import Campground, Provider, RecreationArea, UniqueTarget

    unique_tag = uuid.uuid4().hex[:6]
    user_id, area_scan_id, _, cg1_target_id = await _seed_admin_area_fixture()

    async with maker() as session:
        # Ensure provider 1 exists with a distinct readable name & add a second provider
        prov2_id = 77
        prov2 = await session.get(Provider, prov2_id)
        if prov2 is None:
            prov2 = Provider(
                id=prov2_id,
                name="ReserveCalifornia",
                url="https://reservecalifornia.com",
                enabled=True,
            )
            session.add(prov2)
            await session.flush()

        rec_area2 = RecreationArea(
            id=f"ra-{unique_tag}",
            provider_id=prov2_id,
            name=f"BigSurCoast-{unique_tag}",
        )
        cg2 = Campground(
            id=f"cg-{unique_tag}",
            provider_id=prov2_id,
            recreation_area_id=rec_area2.id,
            name=f"PfeifferCamp-{unique_tag}",
        )
        user_row = await session.get(User, uuid.UUID(user_id))
        assert user_row is not None
        owner_email = user_row.email

        target2 = UniqueTarget(
            id=uuid.uuid4(),
            provider_id=prov2_id,
            campground_id=cg2.id,
            start_date=datetime.date(2027, 8, 1),
            end_date=datetime.date(2027, 8, 3),
            hash=f"hash-{unique_tag}",
        )
        cg_scan = UserScan(
            id=uuid.uuid4(),
            user_id=user_row.id,
            target_id=target2.id,
            provider_id=prov2_id,
            destination_type="campground",
            campground_id=cg2.id,
            destination_name=f"DestAlias-{unique_tag}",
            start_date=datetime.date(2027, 8, 1),
            end_date=datetime.date(2027, 8, 3),
            is_active=True,
        )
        session.add_all([rec_area2, cg2, target2, cg_scan])
        await session.commit()
        cg_scan_id = str(cg_scan.id)
        target2_id = str(target2.id)

    # Search by campground name (case-insensitive)
    by_cg = test_client.get(f"/api/admin/scans?search=pfeiffercamp-{unique_tag}").json()
    assert by_cg["total"] == 1
    assert by_cg["scans"][0]["id"] == cg_scan_id
    assert by_cg["scans"][0]["provider_name"] == "ReserveCalifornia"

    # Search by destination_name
    by_dest = test_client.get(f"/api/admin/scans?search=destalias-{unique_tag}").json()
    assert by_dest["total"] == 1
    assert by_dest["scans"][0]["id"] == cg_scan_id

    # Search by scan UUID substring
    by_id = test_client.get(f"/api/admin/scans?search={cg_scan_id[:12]}").json()
    assert any(row["id"] == cg_scan_id for row in by_id["scans"])

    # Search by owner email finds both area_scan and cg_scan
    by_email = test_client.get(f"/api/admin/scans?search={owner_email.upper()}").json()
    found_ids = {row["id"] for row in by_email["scans"]}
    assert area_scan_id in found_ids
    assert cg_scan_id in found_ids
    for row in by_email["scans"]:
        assert row["provider_name"]

    # Search by recreation area name matches the recreation_area scan
    area_detail = test_client.get(f"/api/admin/scans/{area_scan_id}").json()
    assert area_detail["provider_name"]
    by_area = test_client.get(
        f"/api/admin/scans?search={area_detail['recreation_area_name']}"
    ).json()
    assert any(row["id"] == area_scan_id for row in by_area["scans"])

    # Detail and Target endpoints expose resolved provider_name
    cg_detail = test_client.get(f"/api/admin/scans/{cg_scan_id}").json()
    assert cg_detail["provider_name"] == "ReserveCalifornia"

    target_detail = test_client.get(f"/api/admin/targets/{target2_id}").json()
    assert target_detail["provider_name"] == "ReserveCalifornia"

    target1_detail = test_client.get(f"/api/admin/targets/{cg1_target_id}").json()
    assert target1_detail["provider_name"]


def test_admin_scans_search_non_admin_forbidden(
    test_client: TestClient,
    override_non_admin: CurrentUser,
) -> None:
    """Non-admin users receive 403 when searching admin scans."""
    resp = test_client.get("/api/admin/scans?search=yosemite")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_audit_filters_by_action_actor_and_subject_type(
    test_client: TestClient,
    override_admin: CurrentUser,
) -> None:
    """GET /api/admin/audit filters accurately by action, actor substring, and subject_type."""
    tag = uuid.uuid4().hex[:6]
    actor1_id = uuid.uuid4()
    actor2_id = uuid.uuid4()
    actor1_email = f"alpha_admin_{tag}@camply.local"
    actor2_email = f"beta_admin_{tag}@camply.local"

    async with maker() as session:
        session.add_all(
            [
                User(
                    id=actor1_id,
                    email=actor1_email,
                    is_admin=True,
                    is_invited=True,
                    scanning_enabled=True,
                ),
                User(
                    id=actor2_id,
                    email=actor2_email,
                    is_admin=True,
                    is_invited=True,
                    scanning_enabled=True,
                ),
            ]
        )
        await session.flush()
        e1 = AdminAuditEvent(
            id=uuid.uuid4(),
            actor_id=actor1_id,
            action="user.scanning_enabled",
            subject_type="user",
            subject_id=uuid.uuid4(),
            prev_value=True,
            new_value=False,
        )
        e2 = AdminAuditEvent(
            id=uuid.uuid4(),
            actor_id=actor2_id,
            action="scan.is_active",
            subject_type="scan",
            subject_id=uuid.uuid4(),
            prev_value=True,
            new_value=False,
        )
        e3 = AdminAuditEvent(
            id=uuid.uuid4(),
            actor_id=actor1_id,
            action="access_request.approve",
            subject_type="access_request",
            subject_id=uuid.uuid4(),
            prev_value=False,
            new_value=True,
        )
        session.add_all([e1, e2, e3])
        await session.commit()
        e1_id, e2_id, e3_id = str(e1.id), str(e2.id), str(e3.id)

    by_actor = test_client.get(f"/api/admin/audit?actor=ALPHA_ADMIN_{tag}").json()
    assert by_actor["total"] == 2
    assert {e["id"] for e in by_actor["events"]} == {e1_id, e3_id}

    by_action = test_client.get(
        f"/api/admin/audit?actor=alpha_admin_{tag}&action=access_request.approve"
    ).json()
    assert by_action["total"] == 1
    assert by_action["events"][0]["id"] == e3_id

    by_subject = test_client.get(
        f"/api/admin/audit?actor=beta_admin_{tag}&subject_type=scan"
    ).json()
    assert by_subject["total"] == 1
    assert by_subject["events"][0]["id"] == e2_id


def test_admin_audit_filters_non_admin_forbidden(
    test_client: TestClient,
    override_non_admin: CurrentUser,
) -> None:
    """Non-admin users receive 403 when querying filtered admin audit log."""
    resp = test_client.get("/api/admin/audit?action=scan.is_active")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_expired_targets_excluded_from_overdue_and_eligible(
    test_client: TestClient,
    override_admin: CurrentUser,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expired targets are excluded from overdue/eligible counts and show as dormant."""
    import camply.server.routers.admin as admin_router_mod

    now = dt.datetime.now(tz=dt.timezone.utc)
    today = now.date()
    captured_counts: dict[int, tuple[int, int]] = {}

    async def _capture_trends(**kwargs: object) -> object:
        from camply.server.schemas import AdminTrendsResponse

        counts = kwargs.get("provider_target_counts")
        if isinstance(counts, dict):
            captured_counts.update(counts)
        return AdminTrendsResponse(
            group="provider",
            range="24h",
            step_seconds=60,
            start_time=now - dt.timedelta(hours=24),
            end_time=now,
            available=False,
        )

    monkeypatch.setattr(admin_router_mod, "get_admin_trends", _capture_trends)
    assert (
        test_client.get("/api/admin/trends?group=provider&range=24h").status_code == 200
    )
    before_trends_counts = dict(captured_counts)
    before = test_client.get("/api/admin/overview").json()

    async with maker() as session:
        user = User(email=f"expired-{uuid.uuid4()}@example.test", scanning_enabled=True)
        session.add(user)
        expired_target = UniqueTarget(
            provider_id=1,
            campground_id="cg_1",
            start_date=today - dt.timedelta(days=10),
            end_date=today - dt.timedelta(days=7),
            created_at=now - dt.timedelta(days=15),
            last_checked_at=now - dt.timedelta(days=8),
        )
        session.add(expired_target)
        await session.flush()
        session.add(
            UserScan(user_id=user.id, target_id=expired_target.id, is_active=True)
        )
        await session.commit()
        user_id = str(user.id)
        expired_target_id = str(expired_target.id)

    after = test_client.get("/api/admin/overview").json()
    assert after["overdue_targets"] == before["overdue_targets"]
    assert after["eligible_targets"] == before["eligible_targets"]

    overdue = test_client.get(
        f"/api/admin/scans?owner_id={user_id}&target_status=overdue"
    ).json()
    assert overdue["total"] == 0
    active = test_client.get(
        f"/api/admin/scans?owner_id={user_id}&target_status=active"
    ).json()
    assert active["total"] == 0
    dormant = test_client.get(
        f"/api/admin/scans?owner_id={user_id}&target_status=dormant"
    ).json()
    assert {s["target_id"] for s in dormant["scans"]} == {expired_target_id}

    detail = test_client.get(f"/api/admin/targets/{expired_target_id}").json()
    assert detail["status"] == "dormant"
    assert detail["eligible_subscribers"] == 0

    captured_counts.clear()
    assert (
        test_client.get("/api/admin/trends?group=provider&range=24h").status_code == 200
    )
    assert captured_counts.get(1, (0, 0)) == before_trends_counts.get(1, (0, 0))
