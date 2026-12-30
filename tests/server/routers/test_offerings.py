"""API coverage for monitored permit zones and tours."""

import asyncio
import datetime as dt
import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from camply.db.models import Offering, User
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.server.auth import CurrentUser, resolve_current_user
from camply.server.config import backend_config
from tests.server import conftest


@pytest.mark.parametrize("kind", ["wilderness_permit", "scheduled_tour"])
def test_offering_discovery_and_watch_lifecycle(
    test_client: TestClient, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise both pilot variants through discovery, ownership and admin reads."""
    offering_id = uuid.uuid4()
    conftest.seed_data(
        add_rows=[
            Offering(
                id=offering_id,
                kind=kind,
                provider_id=1,
                facility_id="pilot",
                native_id=kind,
                timezone="America/Chicago",
                name="Example offering",
                facility_name="Synthetic park",
                booking_url="https://www.recreation.gov/",
                party_limit=4,
                active=True,
            )
        ]
    )
    offers = test_client.get(
        "/api/offerings", params={"kind": kind, "q": "Synthetic park"}
    )
    assert offers.status_code == 200, offers.text
    assert any(row["offering_id"] == str(offering_id) for row in offers.json())
    day = (dt.date.today() + dt.timedelta(days=2)).isoformat()

    async def verified(
        _provider: RecreationGovProvider,
        dates: dict[dt.date, set[str]],
        *_args: object,
        confirmed_capacity: set[tuple[dt.date, str]],
        **_kwargs: object,
    ) -> dict[tuple[dt.date, str], list]:
        """Return explicitly verified, sold-out capacity for the synthetic tour."""
        keys = {(day, native_id) for day, ids in dates.items() for native_id in ids}
        confirmed_capacity.update(keys)
        return {key: [] for key in keys}

    monkeypatch.setattr(RecreationGovProvider, "fetch_tour_dates", verified)

    body = {
        "destination_type": kind,
        "offering_id": str(offering_id),
        "start_date": day,
        "end_date": day,
        "party_size": 2,
    }
    assert (
        test_client.post("/api/scans", json={**body, "party_size": 5}).status_code
        == 422
    )
    assert (
        test_client.post("/api/scans", json={**body, "min_stay_length": 1}).status_code
        == 422
    )
    created = test_client.post("/api/scans", json=body)
    assert created.status_code == 201, created.text
    scan = created.json()
    assert scan["destination_type"] == kind
    assert scan["check_status"] == "pending"
    path = "/api/scans/" + scan["id"]
    assert test_client.get(path).json()["openings"] == []
    assert (
        test_client.patch(path, json={"is_active": False}).json()["check_status"]
        == "paused"
    )
    assert (
        test_client.patch(path, json={"is_active": True, "party_size": 3}).json()[
            "party_size"
        ]
        == 3
    )
    admin = test_client.get("/api/admin/scans/" + scan["id"])
    assert admin.status_code == 200, admin.text
    assert admin.json()["destination_type"] == kind
    admin_list = test_client.get("/api/admin/scans")
    assert admin_list.status_code == 200, admin_list.text
    assert any(
        row["id"] == scan["id"] and row["destination_type"] == kind
        for row in admin_list.json()["scans"]
    )
    replacement_id = uuid.uuid4()

    async def retire() -> None:
        async with conftest.maker() as session:
            offered = await session.get(Offering, offering_id)
            assert offered is not None
            offered.active = False
            session.add(
                Offering(
                    id=replacement_id,
                    provider_id=1,
                    kind=kind,
                    facility_id="pilot",
                    native_id=f"{kind}-replacement",
                    name="Replacement",
                    facility_name="Synthetic park",
                    timezone="America/Chicago",
                    booking_url="https://www.recreation.gov/",
                )
            )
            await session.commit()

    asyncio.run(retire())
    assert test_client.get(path).json()["check_status"] == "retired"
    replacement = test_client.patch(path, json={"offering_id": str(replacement_id)})
    assert replacement.status_code == 200, replacement.text
    assert replacement.json()["offering_id"] == str(replacement_id)
    assert replacement.json()["check_status"] == "pending"
    assert test_client.delete(path).status_code == 204


def test_pilot_scan_invitation_isolation_and_shared_active_cap(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Apply invitation, seven-day validation and campsite limits to permit writes."""
    owner_id, visitor_id, offering_id = (uuid.uuid4() for _ in range(3))
    owner_email = f"{owner_id}@example.test"
    visitor_email = f"{visitor_id}@example.test"
    conftest.seed_data(
        [
            User(
                id=owner_id, email=owner_email, is_invited=True, scanning_enabled=True
            ),
            User(
                id=visitor_id,
                email=visitor_email,
                is_invited=False,
                scanning_enabled=False,
            ),
            Offering(
                id=offering_id,
                provider_id=1,
                kind="wilderness_permit",
                facility_id="pilot",
                native_id="cap-check",
                name="Zone",
                facility_name="Synthetic park",
                timezone="America/Chicago",
                booking_url="https://www.recreation.gov/",
            ),
        ]
    )
    owner = CurrentUser(
        id=owner_id,
        email=owner_email,
        is_invited=True,
        is_admin=False,
        scanning_enabled=True,
    )
    visitor = CurrentUser(
        id=visitor_id,
        email=visitor_email,
        is_invited=False,
        is_admin=False,
        scanning_enabled=False,
    )
    monkeypatch.setattr(backend_config, "invite_only", True)
    monkeypatch.setattr(backend_config, "max_active_scans_per_user", 1)
    overrides = {
        **test_client.app.dependency_overrides,
        resolve_current_user: lambda: visitor,
    }
    monkeypatch.setattr(test_client.app, "dependency_overrides", overrides)
    start = dt.date.today() + dt.timedelta(days=2)
    dates = {
        "start_date": start.isoformat(),
        "end_date": (start + dt.timedelta(days=6)).isoformat(),
    }
    body = {
        "destination_type": "wilderness_permit",
        "offering_id": str(offering_id),
        "party_size": 2,
        **dates,
    }
    assert test_client.post("/api/scans", json=body).status_code == 403

    overrides[resolve_current_user] = lambda: owner
    invalid = test_client.post(
        "/api/scans",
        json={**body, "end_date": (start + dt.timedelta(days=7)).isoformat()},
    )
    assert invalid.status_code == 422
    assert "one to seven" in invalid.json()["detail"]
    created = test_client.post("/api/scans", json=body)
    assert created.status_code == 201, created.text
    scan_path = f"/api/scans/{created.json()['id']}"
    blocked = test_client.post(
        "/api/scans", json={"provider_id": 1, "campground_id": "cg_1", **dates}
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["error"] == "ERR_ACTIVE_SCAN_LIMIT"

    overrides[resolve_current_user] = lambda: visitor.model_copy(
        update={"is_invited": True}
    )
    assert test_client.get(scan_path).status_code == 404
    assert test_client.delete(scan_path).status_code == 404
    assert test_client.post("/api/scans", json=body).status_code == 403


def test_browse_only_listing_has_booking_link_but_cannot_be_saved(
    test_client: TestClient,
) -> None:
    """Discover an unsupported catalog entry without enrolling it in polling."""
    listing_id = uuid.uuid4()
    conftest.seed_data(
        [
            Offering(
                id=listing_id,
                provider_id=1,
                kind="wilderness_permit",
                facility_id="400",
                native_id="facility:400",
                name="Example Lottery Permit",
                facility_name="Synthetic Forest",
                timezone="America/Denver",
                booking_url="https://www.recreation.gov/permits/400",
                monitorable=False,
            ),
        ]
    )
    params = {"kind": "wilderness_permit", "q": "Example Lottery Permit"}
    assert test_client.get("/api/offerings", params=params).json() == []
    response = test_client.get("/api/offerings", params={**params, "reservable": False})
    (listing,) = response.json()
    assert listing["offering_id"] == str(listing_id)
    assert listing["booking_url"].endswith("/permits/400")
    assert listing["monitorable"] is False
    assert (
        test_client.get("/api/offerings", params={**params, "monitorable": True}).json()
        == []
    )
    day = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    response = test_client.post(
        "/api/scans",
        json={
            "destination_type": "wilderness_permit",
            "offering_id": str(listing_id),
            "start_date": day,
            "end_date": day,
            "party_size": 2,
        },
    )
    assert response.status_code == 422
    assert "supports monitoring" in response.json()["detail"]


@pytest.mark.parametrize("kind", ["wilderness_permit", "scheduled_tour"])
def test_reservable_offerings_filter_before_pagination(
    test_client: TestClient, kind: str
) -> None:
    """Exclude browse-only results by default, while retaining date-check listings."""
    conftest.seed_data(
        [
            Offering(
                provider_id=1,
                kind=kind,
                facility_id="filter-test",
                native_id=name,
                name=name,
                facility_name="Reservable Filter Test",
                timezone="UTC",
                booking_url="https://www.recreation.gov/",
                reservable=reservable,
                monitorable=monitorable,
                check_dates=check_dates,
                active=active,
            )
            for name, reservable, monitorable, check_dates, active in [
                ("A Browse only", False, False, False, True),
                ("B Date check", None, False, True, True),
                ("C Confirmed", None, True, False, True),
                ("D Retired", True, True, False, False),
                ("E Book on provider", True, False, False, True),
            ]
        ]
    )
    params = {"kind": kind, "q": "Reservable Filter Test", "limit": 1}
    for opt_out, expected in (
        ({}, ["B Date check", "C Confirmed", "E Book on provider", None]),
        (
            {"reservable": False},
            [
                "A Browse only",
                "B Date check",
                "C Confirmed",
                "E Book on provider",
                None,
            ],
        ),
    ):
        for offset, name in enumerate(expected):
            rows = test_client.get(
                "/api/offerings", params={**params, **opt_out, "offset": offset}
            ).json()
            assert [row["name"] for row in rows] == ([name] if name else [])


def test_permit_monitoring_can_be_verified_on_requested_dates(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    offering_id = uuid.uuid4()
    conftest.seed_data(
        [
            Offering(
                id=offering_id,
                provider_id=1,
                kind="wilderness_permit",
                facility_id="400",
                native_id="410",
                name="Example Seasonal Permit",
                facility_name="Synthetic Forest",
                timezone="America/Denver",
                booking_url="https://www.recreation.gov/permits/400",
                monitorable=False,
                check_dates=True,
            ),
        ]
    )
    day = dt.date.today() + dt.timedelta(days=120)
    # None is unknown. An empty result confirms public quota with no openings.
    availability = AsyncMock(side_effect=[{(day, "410"): None}, {(day, "410"): []}])
    monkeypatch.setattr(RecreationGovProvider, "fetch_permit_dates", availability)
    body = {
        "destination_type": "wilderness_permit",
        "offering_id": str(offering_id),
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
        "party_size": 2,
    }
    unknown = test_client.post("/api/scans", json=body)
    assert unknown.status_code == 422
    assert "could not be verified for these dates" in unknown.json()["detail"]

    created = test_client.post("/api/scans", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["check_status"] == "pending"
    assert availability.await_count == 2
    for call in availability.await_args_list:
        assert call.args[0] == {day: {"410"}}
        assert call.kwargs == {"facility_id": "400", "require_public": True}
    (listing,) = test_client.get(
        "/api/offerings",
        params={"kind": "wilderness_permit", "q": "Example Seasonal Permit"},
    ).json()
    assert listing["monitorable"] and not listing["check_dates"]


@pytest.mark.parametrize(("month", "in_season"), [(1, False), (7, True)])
def test_desolation_permit_season(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    month: int,
    in_season: bool,
) -> None:
    """Hide closed Desolation permits by default and retain their public links."""
    from camply.server.routers import offerings

    class SeasonDateTime(dt.datetime):
        """Use a date before or during the overnight quota season."""

        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:
            """Return a deterministic provider-local date."""
            return cls(2026, month, 15, tzinfo=tz)

    monkeypatch.setattr(offerings, "datetime", SeasonDateTime)
    name = f"Seasonal Zone {month}"
    conftest.seed_data(
        [
            Offering(
                provider_id=1,
                kind="wilderness_permit",
                facility_id="233261",
                native_id=f"season-{month}",
                name=name,
                facility_name="Synthetic Wilderness",
                timezone="America/Los_Angeles",
                booking_url="https://www.recreation.gov/permits/233261",
            )
        ]
    )
    params = {"kind": "wilderness_permit", "q": name}
    response = test_client.get("/api/offerings", params=params)
    assert [row["name"] for row in response.json()] == ([name] if in_season else [])
    unfiltered = test_client.get(
        "/api/offerings", params={**params, "reservable": False}
    )
    assert [row["name"] for row in unfiltered.json()] == [name]


def test_tour_enrollment_requires_public_capacity_on_requested_dates(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify real tour payloads before enrolling a previously unverified listing."""
    offering_id = uuid.uuid4()
    conftest.seed_data(
        [
            Offering(
                id=offering_id,
                provider_id=1,
                kind="scheduled_tour",
                facility_id="401",
                native_id="402",
                name="Example Seasonal Tour",
                facility_name="Synthetic Cave",
                timezone="America/Denver",
                booking_url="https://www.recreation.gov/ticket/401/ticket/402",
                monitorable=False,
                check_dates=True,
            ),
        ]
    )
    today = dt.datetime.now(dt.UTC).date()
    day = (today + dt.timedelta(days=120)).isoformat()
    departure = {
        "facility_id": "401",
        "tour_id": "402",
        "schedule_id": "synthetic-departure",
        "status": "OPEN",
        "tour_date": day,
        "tour_start_timestamp": f"{day}T20:30:00Z",
        "booking_windows": {
            "PRIMARY": {
                "open_timestamp": f"{today - dt.timedelta(days=1)}T00:00:00Z",
                "close_timestamp": f"{day}T20:00:00Z",
            }
        },
        "inventory_count": {"ANY": 8},
        "reservation_count": {"ANY": 8},
    }
    fetch = AsyncMock(
        side_effect=[[], [{**departure, "reservation_count": {}}], [departure]]
    )
    monkeypatch.setattr(RecreationGovProvider, "_offering_json", fetch)
    body = {
        "destination_type": "scheduled_tour",
        "offering_id": str(offering_id),
        "start_date": day,
        "end_date": day,
        "party_size": 2,
    }
    for _ in range(2):
        response = test_client.post("/api/scans", json=body)
        assert response.status_code == 422
        assert "could not be verified for these dates" in response.json()["detail"]

    created = test_client.post("/api/scans", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["check_status"] == "pending"
    assert fetch.await_count == 3
    for call in fetch.await_args_list:
        assert call.args == ("api/ticket/availability/facility/401", {"date": day})
    (listing,) = test_client.get(
        "/api/offerings",
        params={"kind": "scheduled_tour", "q": "Example Seasonal Tour"},
    ).json()
    assert listing["monitorable"] and not listing["check_dates"]
    later_day = (today + dt.timedelta(days=121)).isoformat()
    fetch.side_effect = None
    fetch.return_value = []
    rejected = test_client.post(
        "/api/scans", json={**body, "start_date": later_day, "end_date": later_day}
    )
    assert rejected.status_code == 422
    assert "could not be verified for these dates" in rejected.json()["detail"]
    edited = test_client.patch(
        f"/api/scans/{created.json()['id']}",
        json={"start_date": later_day, "end_date": later_day},
    )
    assert edited.status_code == 422
    fetch.side_effect = [[departure], []]
    changed = test_client.patch(
        f"/api/scans/{created.json()['id']}", json={"end_date": later_day}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["end_date"] == later_day


@pytest.mark.parametrize("kind", ["wilderness_permit", "scheduled_tour"])
def test_offering_map_uses_matching_recreation_area_as_fallback(
    test_client: TestClient, kind: str
) -> None:
    """Group valid asset and fallback points across pages with the same filters."""
    from camply.db.models import RecreationArea

    area_id = f"map-area-{kind}"
    conftest.seed_data(
        [
            RecreationArea(
                id=area_id,
                provider_id=1,
                name="Synthetic Region",
                latitude=39,
                longitude=-120,
            ),
            RecreationArea(
                id=area_id,
                provider_id=2,
                name="Other Provider",
                latitude=49,
                longitude=-110,
            ),
            RecreationArea(
                id=f"missing-{kind}",
                provider_id=2,
                name="Other Park",
                latitude=50,
                longitude=-109,
            ),
        ]
    )
    conftest.seed_data(
        [
            Offering(
                provider_id=1,
                kind=kind,
                facility_id="map-test",
                native_id=name,
                name=name,
                facility_name="Outside this search"
                if name == "F Excluded by text"
                else f"Map Test {kind}",
                timezone="UTC",
                booking_url="https://www.recreation.gov/",
                recreation_area_id=fallback,
                latitude=lat,
                longitude=lon,
                reservable=reservable,
            )
            for name, fallback, lat, lon, reservable in [
                ("A Asset", area_id, 38, -121, True),
                ("B Area", area_id, 0, 0, True),
                ("C Shared", area_id, 39, -120, True),
                ("D Unknown", f"missing-{kind}", 39, None, True),
                ("E Unreservable", area_id, 39, None, False),
                ("F Excluded by text", area_id, 39, None, True),
            ]
        ]
    )
    params = {"kind": kind, "q": f"Map Test {kind}"}
    response = test_client.get("/api/offerings/map", params=params)
    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "latitude": 38,
            "longitude": -121,
            "count": 1,
            "area_count": 0,
            "name": "A Asset",
        },
        {
            "latitude": 39,
            "longitude": -120,
            "count": 2,
            "area_count": 1,
            "name": "B Area",
        },
    ]
    selected = test_client.get(
        "/api/offerings",
        params={**params, "latitude": 39, "longitude": -120, "limit": 1, "offset": 1},
    )
    assert [item["name"] for item in selected.json()] == ["C Shared"]
    unfiltered = test_client.get(
        "/api/offerings/map", params={**params, "reservable": False}
    ).json()
    assert unfiltered[1]["count"] == 3
    no_match = test_client.get(
        "/api/offerings/map", params={**params, "q": "No place here"}
    )
    assert no_match.json() == []
    assert (
        test_client.get("/api/offerings", params={**params, "latitude": 39}).status_code
        == 422
    )


@pytest.mark.parametrize("kind", ["wilderness_permit", "scheduled_tour"])
def test_offering_map_rejects_outlier_and_zero_coordinates(
    test_client: TestClient, kind: str
) -> None:
    """Fall back to parent area when stored offering coordinates are implausible."""
    from camply.db.models import RecreationArea

    area_id = f"outlier-area-{kind}"
    conftest.seed_data(
        [
            RecreationArea(
                id=area_id,
                provider_id=1,
                name="Synthetic Region",
                latitude=39.95,
                longitude=-105.67,
            ),
            Offering(
                provider_id=1,
                kind=kind,
                facility_id="outlier-test",
                native_id="zero-lon",
                name="Zero Longitude",
                facility_name=f"Outlier {kind}",
                timezone="UTC",
                booking_url="https://www.recreation.gov/",
                recreation_area_id=area_id,
                latitude=12.0,
                longitude=0.0,
                reservable=True,
            ),
            Offering(
                provider_id=1,
                kind=kind,
                facility_id="outlier-test",
                native_id="flipped-lat",
                name="Flipped Latitude",
                facility_name=f"Outlier {kind}",
                timezone="UTC",
                booking_url="https://www.recreation.gov/",
                recreation_area_id=area_id,
                latitude=-39.95,
                longitude=-105.67,
                reservable=True,
            ),
            Offering(
                provider_id=1,
                kind=kind,
                facility_id="outlier-test",
                native_id="flipped-lon",
                name="Flipped Longitude",
                facility_name=f"Outlier {kind}",
                timezone="UTC",
                booking_url="https://www.recreation.gov/",
                recreation_area_id=area_id,
                latitude=39.95,
                longitude=105.67,
                reservable=True,
            ),
            Offering(
                provider_id=1,
                kind=kind,
                facility_id="outlier-test",
                native_id="orphan-zero-lon",
                name="Orphan Zero Longitude",
                facility_name=f"Outlier {kind}",
                timezone="UTC",
                booking_url="https://www.recreation.gov/",
                recreation_area_id=None,
                latitude=12.0,
                longitude=0.0,
                reservable=True,
            ),
        ]
    )
    response = test_client.get(
        "/api/offerings/map", params={"kind": kind, "q": f"Outlier {kind}"}
    )
    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "latitude": 39.95,
            "longitude": -105.67,
            "count": 3,
            "area_count": 3,
            "name": "Flipped Latitude",
        }
    ]
