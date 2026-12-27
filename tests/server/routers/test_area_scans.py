"""Area subscriptions resolve complete catalog coverage and retain fixed choices."""

import asyncio
import datetime as dt
import uuid

import pytest
from fastapi.testclient import TestClient

from camply.db import eligibility
from camply.db.models import Campground, RecreationArea, UserScan
from tests.server.conftest import maker, seed_data


def test_expired_area_scan_stops_showing_active_coverage(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A scan with an unfinished round expires in the list and detail APIs."""
    area = RecreationArea(
        id="expire-coverage", provider_id=1, name="Synthetic Expiring Area"
    )
    seed_data(
        [
            area,
            Campground(
                id="expire-coverage-park",
                provider_id=1,
                recreation_area_id=area.id,
                name="Synthetic Expiring Campground",
            ),
        ]
    )
    today = dt.datetime.now(dt.timezone.utc).date()
    checkout = today + dt.timedelta(days=3)
    created = test_client.post(
        "/api/scans",
        json={
            "provider_id": 1,
            "destination_type": "recreation_area",
            "recreation_area_id": area.id,
            "coverage_mode": "all",
            "start_date": today.isoformat(),
            "end_date": checkout.isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    scan_id = uuid.UUID(created.json()["id"])

    async def start_round() -> None:
        """Leave coverage pending as it would be after starting a round."""
        async with maker() as session:
            scan = await session.get(UserScan, scan_id)
            assert scan is not None
            scan.current_round_id = uuid.uuid4()
            await session.commit()

    asyncio.run(start_round())
    path = f"/api/scans/{scan_id}"
    assert test_client.get(path).json()["coverage_status"] == "checking"
    monkeypatch.setattr(
        eligibility,
        "utc_now",
        lambda: dt.datetime.combine(checkout, dt.time(12, 0), tzinfo=dt.timezone.utc),
    )

    detail = test_client.get(path).json()
    assert detail["status"] == detail["coverage_status"] == "expired"
    assert detail["pending_campground_count"] == 0
    assert detail["campgrounds"][0]["outcome"] == "unchecked"
    listed = test_client.get("/api/scans").json()["scans"]
    assert (
        next(scan for scan in listed if scan["id"] == str(scan_id))["status"]
        == "expired"
    )


def test_area_all_and_fixed_selection(
    test_client: TestClient, area_catalog: tuple
) -> None:
    """All mode includes 125 members while selected mode isolates a fixed subset."""
    area, members = area_catalog
    seed_data([area, *members])
    common = {
        "provider_id": 1,
        "destination_type": "recreation_area",
        "recreation_area_id": area.id,
        "start_date": "2027-07-01",
        "end_date": "2027-07-04",
    }
    response = test_client.post("/api/scans", json={**common, "coverage_mode": "all"})
    assert response.status_code == 201, response.text
    all_scan = response.json()
    assert all_scan["eligible_campground_count"] == 125
    assert all_scan["campground_id"] is None
    detail = test_client.get(f"/api/scans/{all_scan['id']}").json()
    assert len(detail["campgrounds"]) == 125
    selected = test_client.post(
        "/api/scans",
        json={
            **common,
            "coverage_mode": "selected",
            "campground_ids": [members[2].id, members[0].id, members[0].id],
        },
    )
    assert selected.status_code == 201, selected.text
    selected_id = selected.json()["id"]
    assert selected.json()["eligible_campground_count"] == 2
    duplicate = test_client.post(
        "/api/scans",
        json={
            **common,
            "coverage_mode": "selected",
            "campground_ids": [members[0].id, members[2].id],
        },
    )
    assert duplicate.status_code == 409
    assert (
        test_client.post(
            "/api/scans",
            json={**common, "coverage_mode": "selected", "campground_ids": ["cg_1"]},
        ).status_code
        == 422
    )
    choices = test_client.get(
        f"/api/rec-area/1/{area.id}/monitoring-campgrounds?limit=100&offset=100"
    ).json()
    assert choices["eligible_total"] == 125
    assert len(choices["items"]) == 25

    async def disable() -> None:
        """Simulate a complete catalog publication disabling a selected member."""
        async with maker() as session:
            member = await session.get(Campground, (members[2].id, 1))
            member.enabled = False
            await session.commit()

    asyncio.run(disable())
    detail = test_client.get(f"/api/scans/{selected_id}").json()
    assert detail["eligible_campground_count"] == 1
    assert detail["unavailable_selection_count"] == 1
    edited = test_client.patch(
        f"/api/scans/{selected_id}", json={"require_electric": True}
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["campground_ids"] == [members[0].id, members[2].id]
    assert test_client.delete(f"/api/scans/{selected_id}").status_code == 204
    assert test_client.delete(f"/api/scans/{all_scan['id']}").status_code == 204


def test_area_invalid_shapes(test_client: TestClient) -> None:
    """Conflicting destination fields and empty subsets fail before any writes."""
    common = {
        "provider_id": 1,
        "destination_type": "recreation_area",
        "recreation_area_id": "rec_area_1",
        "start_date": "2027-07-01",
        "end_date": "2027-07-04",
    }
    for extra in [
        {"coverage_mode": "selected", "campground_ids": []},
        {"coverage_mode": "selected", "campground_ids": ["does-not-exist"]},
        {"coverage_mode": "all", "campground_id": "cg_1"},
        {"coverage_mode": "all", "campground_ids": ["cg_1"]},
    ]:
        assert (
            test_client.post("/api/scans", json={**common, **extra}).status_code == 422
        )


def test_area_scan_editing_conflicts_outbox_invalidation_and_suspension(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mode switches, optimistic locking, outbox invalidation, and suspension work for areas."""
    import datetime as dt
    import uuid

    from camply.db.models import NotificationOutbox, RecreationArea, UserScan

    uid = uuid.uuid4().hex[:8]
    area = RecreationArea(id=f"area-edit-{uid}", provider_id=1, name="Editable Area")
    members = [
        Campground(
            id=f"edit-{uid}-{index:03}",
            provider_id=1,
            recreation_area_id=area.id,
            name=f"Edit Campground {index:03}",
            enabled=True,
            reservable=True,
        )
        for index in range(4)
    ]
    seed_data([area, *members])
    created = test_client.post(
        "/api/scans",
        json={
            "provider_id": 1,
            "destination_type": "recreation_area",
            "recreation_area_id": area.id,
            "coverage_mode": "all",
            "start_date": "2027-07-01",
            "end_date": "2027-07-05",
        },
    )
    assert created.status_code == 201, created.text
    scan = created.json()
    scan_id = scan["id"]

    # Switching from 'all' to 'selected' requires explicit campground_ids.
    assert (
        test_client.patch(
            f"/api/scans/{scan_id}", json={"coverage_mode": "selected"}
        ).status_code
        == 422
    )

    to_selected = test_client.patch(
        f"/api/scans/{scan_id}",
        json={
            "coverage_mode": "selected",
            "campground_ids": [members[0].id, members[1].id],
            "row_version": scan["row_version"],
        },
    )
    assert to_selected.status_code == 200, to_selected.text
    selected_scan = to_selected.json()
    assert selected_scan["coverage_mode"] == "selected"
    assert selected_scan["eligible_campground_count"] == 2
    assert selected_scan["row_version"] > scan["row_version"]

    # Stale row_version triggers 409 conflict.
    stale = test_client.patch(
        f"/api/scans/{scan_id}",
        json={"min_stay_length": 2, "row_version": scan["row_version"]},
    )
    assert stale.status_code == 409

    # Pending notification outbox entries are invalidated when scan definition changes.
    outbox_id = uuid.uuid4()

    async def seed_outbox() -> None:
        async with maker() as session:
            db_scan = await session.get(UserScan, uuid.UUID(scan_id))
            assert db_scan is not None
            session.add(
                NotificationOutbox(
                    id=outbox_id,
                    detection_id=uuid.uuid4(),
                    delivery_key=f"summary:{scan_id}",
                    channel="ntfy",
                    payload_kind="area",
                    scan_id=db_scan.id,
                    user_id=db_scan.user_id,
                    scan_revision=db_scan.definition_revision,
                    payload={"title": "Old", "message": "Stale"},
                    status="pending",
                    attempt_count=0,
                    next_attempt_at=dt.datetime.now(dt.timezone.utc),
                    created_at=dt.datetime.now(dt.timezone.utc),
                )
            )
            await session.commit()

    asyncio.run(seed_outbox())
    back_to_all = test_client.patch(
        f"/api/scans/{scan_id}",
        json={"coverage_mode": "all", "row_version": selected_scan["row_version"]},
    )
    assert back_to_all.status_code == 200, back_to_all.text
    assert back_to_all.json()["eligible_campground_count"] == 4

    async def read_outbox() -> NotificationOutbox | None:
        async with maker() as session:
            return await session.get(NotificationOutbox, outbox_id)

    row = asyncio.run(read_outbox())
    assert row is not None
    assert row.status == "skipped"
    assert row.error_category == "scan_edited"

    # Destination replacement requires complete destination fields.
    assert (
        test_client.patch(
            f"/api/scans/{scan_id}",
            json={"destination_type": "campground", "campground_id": "cg_1"},
        ).status_code
        == 422
    )
    replaced = test_client.patch(
        f"/api/scans/{scan_id}",
        json={
            "provider_id": 1,
            "destination_type": "campground",
            "campground_id": "cg_1",
        },
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["destination_type"] == "campground"
    assert test_client.delete(f"/api/scans/{scan_id}").status_code == 204


def test_suspended_owner_area_scan_editing(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Suspended owners can edit paused area scan dates, but cannot reactivate."""
    import uuid

    from camply.db.models import RecreationArea, User, UserScan
    from camply.server.app import app
    from camply.server.auth import CurrentUser, resolve_current_user

    uid = uuid.uuid4().hex[:8]
    area = RecreationArea(id=f"area-susp-{uid}", provider_id=1, name="Suspended Area")
    cg = Campground(
        id=f"susp-{uid}",
        provider_id=1,
        recreation_area_id=area.id,
        name="Suspended Campground",
        enabled=True,
        reservable=True,
    )
    seed_data([area, cg])
    area_res = test_client.post(
        "/api/scans",
        json={
            "provider_id": 1,
            "destination_type": "recreation_area",
            "recreation_area_id": area.id,
            "coverage_mode": "selected",
            "campground_ids": [cg.id],
            "start_date": "2027-08-01",
            "end_date": "2027-08-05",
        },
    )
    assert area_res.status_code == 201
    susp_id = area_res.json()["id"]

    async def make_suspended_owner() -> User:
        async with maker() as session:
            owner = User(
                email=f"susp-area-{uuid.uuid4().hex}@example.test",
                is_invited=True,
                scanning_enabled=False,
            )
            session.add(owner)
            await session.flush()
            db_scan = await session.get(UserScan, uuid.UUID(susp_id))
            assert db_scan is not None
            db_scan.user_id = owner.id
            db_scan.is_active = False
            await session.commit()
            return owner

    owner = asyncio.run(make_suspended_owner())
    overrides = app.dependency_overrides.copy()
    overrides[resolve_current_user] = lambda: CurrentUser(
        id=owner.id,
        email=owner.email,
        is_invited=True,
        is_admin=False,
        scanning_enabled=False,
    )
    monkeypatch.setattr(app, "dependency_overrides", overrides)
    edit_susp = test_client.patch(
        f"/api/scans/{susp_id}", json={"end_date": "2027-08-07"}
    )
    assert edit_susp.status_code == 200
    assert edit_susp.json()["end_date"] == "2027-08-07"
    assert edit_susp.json()["is_active"] is False
    assert (
        test_client.patch(f"/api/scans/{susp_id}", json={"is_active": True}).status_code
        == 403
    )


def test_area_scan_weekday_filtering_and_single_row_version_increment(
    test_client: TestClient,
) -> None:
    """Area scans honor allowed_weekdays and increment row_version once per edit."""
    import uuid

    from camply.db.models import RecreationArea

    uid = uuid.uuid4().hex[:8]
    area = RecreationArea(id=f"area-wk-{uid}", provider_id=1, name="Weekday Park")
    members = [
        Campground(
            id=f"wk-cg1-{uid}",
            provider_id=1,
            recreation_area_id=area.id,
            name="Campground One",
            enabled=True,
            reservable=True,
        ),
        Campground(
            id=f"wk-cg2-{uid}",
            provider_id=1,
            recreation_area_id=area.id,
            name="Campground Two",
            enabled=True,
            reservable=True,
        ),
    ]
    seed_data([area, *members])
    first_member = members[0]
    created = test_client.post(
        "/api/scans",
        json={
            "provider_id": 1,
            "destination_type": "recreation_area",
            "recreation_area_id": area.id,
            "coverage_mode": "selected",
            "campground_ids": [first_member.id],
            "start_date": "2099-07-01",
            "end_date": "2099-07-08",
            "allowed_weekdays": [4, 5],
            "min_stay_length": 2,
        },
    )
    assert created.status_code == 201, created.text
    scan = created.json()
    assert scan["row_version"] == 1
    assert scan["allowed_weekdays"] == [4, 5]
    assert scan["selected_campgrounds"] == [
        {"id": first_member.id, "name": first_member.name}
    ]

    edited = test_client.patch(
        f"/api/scans/{scan['id']}",
        json={
            "coverage_mode": "all",
            "allowed_weekdays": [4, 5, 6],
            "row_version": scan["row_version"],
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["row_version"] == 2
    assert edited.json()["allowed_weekdays"] == [4, 5, 6]
    assert edited.json()["eligible_campground_count"] == len(members)
    assert test_client.delete(f"/api/scans/{scan['id']}").status_code == 204


def test_area_scan_supports_require_accessible_and_min_rv_length(
    test_client: TestClient,
) -> None:
    """Area scans persist and edit require_accessible + min_rv_length independently."""
    import uuid

    from camply.db.models import RecreationArea

    uid = uuid.uuid4().hex[:8]
    area = RecreationArea(id=f"area-ada-{uid}", provider_id=1, name="Accessible Park")
    member = Campground(
        id=f"ada-cg-{uid}",
        provider_id=1,
        recreation_area_id=area.id,
        name="Accessible Loop",
        enabled=True,
        reservable=True,
    )
    seed_data([area, member])
    created = test_client.post(
        "/api/scans",
        json={
            "provider_id": 1,
            "destination_type": "recreation_area",
            "recreation_area_id": area.id,
            "coverage_mode": "all",
            "start_date": "2099-07-01",
            "end_date": "2099-07-05",
            "min_rv_length": 26,
            "require_accessible": True,
        },
    )
    assert created.status_code == 201, created.text
    scan = created.json()
    assert scan["min_rv_length"] == 26
    assert scan["require_accessible"] is True
    updated = test_client.patch(
        f"/api/scans/{scan['id']}", json={"require_accessible": False}
    )
    assert updated.status_code == 200
    assert updated.json()["require_accessible"] is False
    assert updated.json()["min_rv_length"] == 26
    assert test_client.delete(f"/api/scans/{scan['id']}").status_code == 204


def test_dates_edit_preserves_saved_selected_coverage_above_limit(
    test_client: TestClient,
) -> None:
    """Date edits preserve saved coverage while new oversized selections fail."""
    area_id = "legacy-large-area"
    campground_id = "legacy-large-area-park"
    seed_data(
        [
            RecreationArea(id=area_id, provider_id=1, name="Synthetic Area"),
            Campground(
                id=campground_id,
                provider_id=1,
                recreation_area_id=area_id,
                name="Synthetic Campground",
            ),
        ]
    )
    created = test_client.post(
        "/api/scans",
        json={
            "provider_id": 1,
            "destination_type": "recreation_area",
            "recreation_area_id": area_id,
            "coverage_mode": "selected",
            "campground_ids": [campground_id],
            "start_date": "2027-07-01",
            "end_date": "2027-07-05",
        },
    )
    assert created.status_code == 201
    scan_id = created.json()["id"]
    campground_ids = [campground_id, *[f"retired-{i:03d}" for i in range(500)]]

    async def save_legacy_coverage() -> None:
        """Store a saved selection that predates the request limit."""
        async with maker() as session:
            scan = await session.get(UserScan, uuid.UUID(scan_id))
            assert scan is not None
            scan.selected_campgrounds = [
                {"id": value, "name": value} for value in campground_ids
            ]
            await session.commit()

    asyncio.run(save_legacy_coverage())
    route = f"/api/scans/{scan_id}"
    edited = test_client.patch(route, json={"end_date": "2027-07-06"})
    assert edited.status_code == 200
    assert edited.json()["campground_ids"] == campground_ids
    rejected = test_client.patch(route, json={"campground_ids": campground_ids})
    assert rejected.status_code == 422
