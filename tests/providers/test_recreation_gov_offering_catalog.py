"""Representative full-catalog discovery and booking-model coverage."""

from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import httpx2
import pytest

from camply.providers.recreation_gov.offerings import RecreationOffering
from camply.providers.recreation_gov.provider import RecreationGovProvider


@pytest.mark.asyncio
@pytest.mark.parametrize("parent", [None, "499"])
async def test_full_catalog_follows_pages_and_keeps_unmonitorable_results(
    monkeypatch: pytest.MonkeyPatch, parent: str | None
) -> None:
    """Keep public listings despite unsupported or unavailable booking details."""
    provider = RecreationGovProvider()
    rows = [
        {"entity_id": "400", "entity_type": "permit", "name": "Example Forest Permit"},
        {"entity_id": "invalid-without-type"},
        {
            "entity_id": "401",
            "entity_type": "ticketfacility",
            "name": "Cave Tours",
            "reservable": True,
        },
        {
            "entity_id": "402",
            "entity_type": "tour",
            "name": "Evening Tour",
            "parent_id": parent,
        },
    ]
    client = AsyncMock(
        side_effect=[
            httpx2.Response(
                200,
                json={"start": "0", "total": 4, "results": rows[:2]},
                request=httpx2.Request("GET", "https://example.test"),
            ),
            httpx2.Response(
                200,
                json={"start": "2", "total": 4, "results": rows[2:]},
                request=httpx2.Request("GET", "https://example.test"),
            ),
        ]
    )
    monkeypatch.setattr(provider.async_client, "get", client)
    detail = AsyncMock(
        side_effect=[
            ValueError("Unusable permit detail"),
            {
                "facility_id": "401",
                "tour_id": "402",
                "tour_name": "Evening Tour",
                "booking_method": "STANDARD",
                "is_active": True,
                "is_reservable": True,
                "max_guests_per_reservation": 8,
            },
            {
                "facility_id": "401",
                "facility_name": "Cave Tours",
                "facility_timezone": "America/Denver",
            },
        ]
    )
    monkeypatch.setattr(provider, "_offering_json", detail)
    permit, facility, tour = await provider.fetch_offering_catalog()
    assert [call.kwargs["params"]["start"] for call in client.await_args_list] == [0, 2]
    assert not permit.monitorable and permit.booking_url.endswith("/permits/400")
    assert not facility.monitorable and facility.booking_url.endswith("/facility/401")
    assert facility.reservable and tour.reservable
    assert tour.monitorable is None and tour.check_dates and tour.party_limit == 8
    assert tour.facility_id == "401"
    assert detail.await_args.args[0] == "api/ticket/facility/401"
    assert tour.booking_url.endswith("/ticket/401/ticket/402")


@pytest.mark.asyncio
async def test_shared_tour_day_does_not_hide_other_tours_when_one_is_malformed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use one facility-day response and isolate an incomplete tour."""
    provider = RecreationGovProvider()
    day = date(2027, 3, 2)
    now = datetime(2027, 3, 1, tzinfo=UTC)
    public_departure = {
        "facility_id": "401",
        "tour_id": "402",
        "schedule_id": "synthetic-1",
        "status": "OPEN",
        "tour_date": "2027-03-02",
        "tour_start_timestamp": "2027-03-02T21:30:00Z",
        "booking_windows": {
            "PRIMARY": {
                "open_timestamp": "2027-02-01T00:00:00Z",
                "close_timestamp": "2027-03-02T21:29:00Z",
            }
        },
        "inventory_count": {"ANY": 8},
        "reservation_count": {"ANY": 5},
    }
    request = AsyncMock(return_value=[public_departure, {"tour_id": "403"}])
    monkeypatch.setattr(provider, "_offering_json", request)
    result = await provider.fetch_tour_dates(
        {day: {"402", "403"}},
        now,
        facility_id="401",
        timezone="America/Denver",
    )
    assert result[day, "403"] is None
    assert result[day, "402"][0].remaining == 3
    request.assert_awaited_once_with(
        "api/ticket/availability/facility/401", {"date": day.isoformat()}
    )


@pytest.mark.asyncio
async def test_non_desolation_permit_uses_public_member_quota_outside_desolation_season(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use the facility identity and exact finite member quota rather than Desolation's calendar."""
    provider = RecreationGovProvider()
    day = date(2027, 3, 2)
    request = AsyncMock(
        return_value={
            "payload": {
                "permit_id": "400",
                "availability": {
                    "410": {
                        "division_id": "410",
                        "quota_type_maps": {
                            "QuotaUsageByMember": {
                                "2027-03-02T00:00:00Z": {
                                    "remaining": 3,
                                    "total": 4,
                                    "show_walkup": False,
                                    "is_secret_quota": False,
                                }
                            }
                        },
                    }
                },
            }
        }
    )
    monkeypatch.setattr(provider, "_offering_json", request)
    result = await provider.fetch_permit_dates(
        {day: {"410"}},
        datetime(2027, 3, 1, tzinfo=UTC),
        facility_id="400",
    )
    assert result[day, "410"][0].remaining == 3
    assert request.await_args.args[0] == "api/permits/400/availability"


@pytest.mark.asyncio
@pytest.mark.parametrize("reservable", [None, False])
async def test_catalog_exposes_date_check_for_inconclusive_permit_quota(
    monkeypatch: pytest.MonkeyPatch, reservable: bool | None
) -> None:
    """Retain an explicit provider booking status when the quota probe is inconclusive."""
    provider = RecreationGovProvider()
    row = {
        "entity_id": "400",
        "entity_type": "permit",
        "name": "Example Seasonal Permit",
        "reservable": reservable,
    }
    response = httpx2.Response(
        200,
        json={"start": "0", "total": 1, "results": [row]},
        request=httpx2.Request("GET", "https://example.test"),
    )
    monkeypatch.setattr(provider.async_client, "get", AsyncMock(return_value=response))
    candidate = RecreationOffering(
        kind="wilderness_permit",
        facility_id="400",
        native_id="410",
        name="Entry Point",
        facility_name=row["name"],
        timezone="America/Denver",
        booking_url="https://www.recreation.gov/permits/400/registration/detailed-availability",
        party_limit=None,
    )
    monkeypatch.setattr(
        provider, "fetch_permit_catalog", AsyncMock(return_value=[candidate])
    )
    probe = AsyncMock(return_value={})
    monkeypatch.setattr(provider, "fetch_permit_dates", probe)
    division, facility = await provider.fetch_offering_catalog()
    assert division.monitorable is None and division.check_dates
    assert division.reservable is reservable
    assert division.booking_url == candidate.booking_url
    assert not facility.check_dates
    assert probe.await_args.kwargs == {"facility_id": "400", "require_public": True}


@pytest.mark.asyncio
async def test_catalog_keeps_asset_locations_and_recreation_area_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use actual offering points and keep the area identity for missing locations."""
    provider = RecreationGovProvider()
    rows = [
        {
            "entity_id": "233261",
            "entity_type": "permit",
            "name": "Synthetic Permit",
            "parent_id": "100",
            "latitude": 39,
            "longitude": -120,
        },
        {
            "entity_id": "401",
            "entity_type": "ticketfacility",
            "name": "Synthetic Tours",
            "parent_id": "200",
            "latitude": 40,
            "longitude": -119,
        },
        {
            "entity_id": "402",
            "entity_type": "tour",
            "name": "One Tour",
            "parent_id": "401",
            "latitude": 40,
            "longitude": -119,
        },
        {"entity_id": "403", "entity_type": "tour", "name": "Another Tour"},
        {
            "entity_id": "404",
            "entity_type": "tour",
            "name": "Tour with a venue pin",
            "parent_id": "401",
            "latitude": 40,
            "longitude": -119,
        },
        {
            "entity_id": "405",
            "entity_type": "tour",
            "name": "Tour with missing parent and venue pin",
            "latitude": 40,
            "longitude": -119,
        },
    ]
    monkeypatch.setattr(
        provider.async_client,
        "get",
        AsyncMock(
            return_value=httpx2.Response(
                200,
                json={"start": 0, "total": len(rows), "results": rows},
                request=httpx2.Request("GET", "https://example.test"),
            )
        ),
    )
    divisions = {
        native_id: {
            "id": native_id,
            "permit_id": "233261",
            "name": native_id,
            "type": "Destination Zone",
            "is_active": True,
            "is_hidden": False,
            "is_lottery_option": False,
            "is_accessible_as_child_only": False,
            "latitude": lat,
            "longitude": lon,
        }
        for native_id, lat, lon in [
            ("301", "39.1", "-120.2"),
            ("302", 0, 0),
            ("303", -39.1, -120.2),
            ("304", 12.0, 0.0),
            ("305", 39.1, -12.2),
        ]
    }
    tour = {
        "facility_id": "401",
        "tour_name": "Synthetic Tour",
        "booking_method": "STANDARD",
        "is_active": True,
        "is_reservable": True,
        "max_guests_per_reservation": 8,
    }
    monkeypatch.setattr(
        provider,
        "_offering_json",
        AsyncMock(
            side_effect=[
                {
                    "payload": {
                        "id": "233261",
                        "name": "Synthetic Permit",
                        "time_zone": "UTC",
                        "divisions": divisions,
                    }
                },
                {
                    **tour,
                    "tour_id": "402",
                    "tour_latitude": 40.2,
                    "tour_longitude": -119.1,
                },
                {
                    "facility_id": "401",
                    "facility_name": "Synthetic Tours",
                    "facility_timezone": "UTC",
                },
                {**tour, "tour_id": "403", "tour_latitude": 0, "tour_longitude": 0},
                {**tour, "tour_id": "404", "tour_latitude": 0, "tour_longitude": 0},
                {
                    **tour,
                    "tour_id": "405",
                    "tour_latitude": 40.2,
                    "tour_longitude": 119.1,
                },
            ]
        ),
    )
    try:
        results = await provider.fetch_offering_catalog()
    finally:
        await provider.async_client.aclose()
    assert {
        row.native_id: (row.coordinates, row.recreation_area_id) for row in results
    } == {
        "301": ((39.1, -120.2), "100"),
        "302": (None, "100"),
        "303": (None, "100"),
        "304": (None, "100"),
        "305": (None, "100"),
        "facility:233261": ((39.0, -120.0), "100"),
        "facility:401": ((40.0, -119.0), "200"),
        "402": ((40.2, -119.1), "200"),
        "403": (None, "200"),
        "404": (None, "200"),
        "405": (None, "200"),
    }
