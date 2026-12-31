"""Tests for Recreation.gov provider-agnostic CLI offering methods."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx2
import pytest
import yaml

from camply.providers.recreation_gov.provider import RecreationGovProvider

NOW = datetime(2026, 12, 27, 18, tzinfo=UTC)


def _response(payload: dict[str, Any]) -> httpx2.Response:
    """Build a synthetic HTTP 200 JSON response."""
    return httpx2.Response(
        200,
        json=payload,
        request=httpx2.Request("GET", "https://example.test/api/search"),
    )


def _desolation_payloads() -> dict[str, Any]:
    """Load the sanitized Desolation Wilderness permit fixture."""
    path = Path(__file__).parent / "cassettes/recreation-gov-desolation-permits.yaml"
    return yaml.safe_load(path.read_text())


def _mammoth_payloads() -> dict[str, Any]:
    """Load the sanitized Mammoth Cave tour fixture."""
    path = Path(__file__).parent / "cassettes/recreation-gov-mammoth-tours.yaml"
    return yaml.safe_load(path.read_text())


@pytest.mark.asyncio
async def test_search_permits_paginates_filters_state_and_skips_malformed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``search_permits`` follows pages, keeps parent names separate, and filters state."""
    provider = RecreationGovProvider()
    try:
        page_1 = _response(
            {
                "start": 0,
                "total": 4,
                "results": [
                    {"entity_id": "invalid-no-type"},
                    {
                        "entity_id": "233261",
                        "entity_type": "permit",
                        "name": "Desolation Wilderness",
                        "parent_id": "1075",
                        "parent_name": "Eldorado National Forest",
                        "state_code": "CA",
                        "reservable": True,
                    },
                ],
            }
        )
        page_2 = _response(
            {
                "start": 2,
                "total": 4,
                "results": [
                    {
                        "entity_id": "999001",
                        "entity_type": "permit",
                        "name": "Colorado Permit",
                        "state_code": "CO",
                    },
                    {
                        "entity_id": "233262",
                        "entity_type": "permit",
                        "name": "Inyo National Forest",
                        "addresses": [{"state_code": "CA"}],
                    },
                ],
            }
        )
        client = AsyncMock(side_effect=[page_1, page_2])
        monkeypatch.setattr(provider.async_client, "get", client)

        results = await provider.search_permits("wilderness", state="ca", limit=5)

        assert [item.offering_id for item in results] == ["233261", "233262"]
        assert results[0].kind == "wilderness_permit"
        assert results[0].facility_id == "233261"
        assert results[0].facility_name == "Desolation Wilderness"
        assert results[0].recreation_area_id == "1075"
        assert results[0].recreation_area_name == "Eldorado National Forest"
        assert results[0].booking_url == "https://www.recreation.gov/permits/233261"
        assert results[1].state == "CA"
        assert client.await_args_list[0].kwargs["params"]["fq"] == [
            "entity_type:permit"
        ]
    finally:
        await provider.async_client.aclose()


@pytest.mark.asyncio
async def test_search_permits_truncates_and_validates_args(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``search_permits`` stops at ``limit`` and rejects invalid ``limit`` or ``state``."""
    provider = RecreationGovProvider()
    try:
        with pytest.raises(ValueError, match="positive integer"):
            await provider.search_permits("", limit=0)
        with pytest.raises(ValueError, match="two-letter ASCII"):
            await provider.search_permits("", state="California")

        client = AsyncMock(
            return_value=_response(
                {
                    "start": 0,
                    "total": 2,
                    "results": [
                        {
                            "entity_id": "100",
                            "entity_type": "permit",
                            "name": "Permit A",
                            "state_code": "CA",
                        },
                        {
                            "entity_id": "101",
                            "entity_type": "permit",
                            "name": "Permit B",
                            "state_code": "CA",
                        },
                    ],
                }
            )
        )
        monkeypatch.setattr(provider.async_client, "get", client)

        results = await provider.search_permits("", limit=1)
        assert [item.offering_id for item in results] == ["100"]
    finally:
        await provider.async_client.aclose()


@pytest.mark.asyncio
async def test_offering_methods_reject_non_numeric_and_injection_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid IDs fail before issuing any HTTP request."""
    provider = RecreationGovProvider()
    try:
        http = AsyncMock(side_effect=AssertionError("Unexpected HTTP call"))
        monkeypatch.setattr(provider, "_offering_json", http)
        monkeypatch.setattr(provider.async_client, "get", http)

        with pytest.raises(ValueError, match="numeric ID"):
            await provider.list_permit_divisions("233261/../campgrounds")
        with pytest.raises(ValueError, match="numeric ID"):
            await provider.get_tour("92?foo=1")
        with pytest.raises(ValueError, match="numeric ID"):
            await provider.search_tours(facility_id="234640 OR entity_type:campground")
        with pytest.raises(ValueError, match="numeric ID"):
            await provider.find_permit_openings("abc", {}, NOW)
        with pytest.raises(ValueError, match="numeric ID"):
            await provider.find_tour_openings("92/bad", {}, NOW, timezone="UTC")
    finally:
        await provider.async_client.aclose()


@pytest.mark.asyncio
async def test_list_permit_divisions_maps_flags_and_unverified_facilities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Desolation keeps verified flags; other facilities require date verification."""
    payloads = _desolation_payloads()
    divisions = payloads["metadata"]["payload"]["divisions"]
    divisions["292"] = {
        **divisions["291"],
        "id": "292",
        "name": "Lottery Zone",
        "is_lottery_option": True,
    }
    divisions["293"] = {
        **divisions["291"],
        "id": "293",
        "name": "Inactive Zone",
        "is_active": False,
    }
    provider = RecreationGovProvider()
    try:
        monkeypatch.setattr(
            provider, "_offering_json", AsyncMock(return_value=payloads["metadata"])
        )
        descriptors = await provider.list_permit_divisions("233261")
        by_id = {item.offering_id: item for item in descriptors}

        assert by_id["291"].active is True
        assert by_id["291"].monitorable is True
        assert by_id["291"].party_limit == 12
        assert by_id["292"].monitorable is False
        assert by_id["293"].active is False

        inyo_meta = {
            "payload": {
                "id": "233262",
                "name": "Inyo National Forest",
                "time_zone": "America/Los_Angeles",
                "divisions": {
                    "500": {
                        **divisions["291"],
                        "id": "500",
                        "permit_id": "233262",
                        "name": "Mt Whitney",
                    }
                },
            }
        }
        monkeypatch.setattr(
            provider, "_offering_json", AsyncMock(return_value=inyo_meta)
        )
        (inyo_div,) = await provider.list_permit_divisions("233262")
        assert inyo_div.monitorable is None
        assert inyo_div.check_dates is True
    finally:
        await provider.async_client.aclose()


@pytest.mark.asyncio
async def test_search_tours_enforces_facility_filter_and_fallback_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``search_tours`` enforces ``facility_id`` client-side and falls back otherwise."""
    provider = RecreationGovProvider()
    try:
        rows = [
            {
                "entity_id": "92",
                "entity_type": "tour",
                "name": "Broadway Tour",
                "parent_id": "234640",
                "parent_name": "Mammoth Cave Tours",
                "state_code": "KY",
            },
            {
                "entity_id": "93",
                "entity_type": "tour",
                "name": "Mystery Tour",
                "parent_id": None,
                "state_code": "KY",
            },
        ]
        client = AsyncMock(
            side_effect=[
                _response({"start": 0, "total": 2, "results": rows}),
                _response({"start": 0, "total": 2, "results": rows}),
            ]
        )
        monkeypatch.setattr(provider.async_client, "get", client)

        filtered = await provider.search_tours(
            "tour", state="KY", facility_id="234640", limit=10
        )
        assert client.await_args_list[0].kwargs["params"]["fq"] == [
            "entity_type:tour",
            "parent_asset_id:234640",
        ]
        assert [item.offering_id for item in filtered] == ["92"]
        assert (
            filtered[0].booking_url
            == "https://www.recreation.gov/ticket/234640/ticket/92"
        )

        unfiltered = await provider.search_tours("tour", state="KY", limit=10)
        assert [item.offering_id for item in unfiltered] == ["92", "93"]
        assert unfiltered[1].facility_id == ""
        assert unfiltered[1].booking_url.startswith(
            "https://www.recreation.gov/search?"
        )
    finally:
        await provider.async_client.aclose()


@pytest.mark.asyncio
async def test_get_tour_resolves_facility_timezone_and_booking_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``get_tour`` fetches tour detail then facility metadata and maps to DTO."""
    payloads = _mammoth_payloads()
    provider = RecreationGovProvider()
    try:
        request = AsyncMock(side_effect=[payloads["tour"], payloads["facility"]])
        monkeypatch.setattr(provider, "_offering_json", request)

        descriptor = await provider.get_tour("92")

        assert descriptor.facility_id == "234640"
        assert descriptor.timezone == "America/Chicago"
        assert descriptor.check_dates is True
        assert descriptor.monitorable is None
        assert descriptor.active is True

        non_standard = {**payloads["tour"], "booking_method": "LOTTERY"}
        request_2 = AsyncMock(side_effect=[non_standard, payloads["facility"]])
        monkeypatch.setattr(provider, "_offering_json", request_2)
        rejected = await provider.get_tour("92")
        assert rejected.monitorable is False
        assert rejected.check_dates is False
    finally:
        await provider.async_client.aclose()


@pytest.mark.asyncio
async def test_find_permit_and_tour_openings_fail_fast_on_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI adapters return DTOs on success, ``None`` on bad data, and raise on HTTP."""
    permit_payloads = _desolation_payloads()
    tour_payloads = _mammoth_payloads()
    provider = RecreationGovProvider()
    try:
        permit_day = date(2027, 6, 1)
        monkeypatch.setattr(
            provider,
            "_offering_json",
            AsyncMock(return_value=permit_payloads["availability"]),
        )
        permit_result = await provider.find_permit_openings(
            "233261", {permit_day: {"291", "missing"}}, NOW
        )
        assert permit_result[permit_day, "missing"] is None
        openings = permit_result[permit_day, "291"]
        assert openings is not None and len(openings) == 1
        assert openings[0].remaining == 2
        assert openings[0].unit == "people"

        tour_day = date(2027, 1, 2)
        monkeypatch.setattr(
            provider,
            "_offering_json",
            AsyncMock(return_value=tour_payloads["availability"]),
        )
        tour_result = await provider.find_tour_openings(
            "234640", {tour_day: {"92"}}, NOW, timezone="America/Chicago"
        )
        tour_openings = tour_result[tour_day, "92"]
        assert tour_openings is not None and len(tour_openings) == 1
        assert tour_openings[0].native_key == "synthetic-afternoon"
        assert tour_openings[0].remaining == 5
        assert tour_openings[0].unit == "tickets"

        failing = AsyncMock(side_effect=httpx2.HTTPError("503"))
        monkeypatch.setattr(provider, "_offering_json", failing)
        with pytest.raises(httpx2.HTTPError):
            await provider.find_tour_openings(
                "234640",
                {
                    date(2027, 1, 2): {"92"},
                    date(2027, 1, 3): {"92"},
                    date(2027, 1, 4): {"92"},
                },
                NOW,
                timezone="America/Chicago",
            )
        # Fail-fast stops after the first failed day rather than issuing all 3.
        assert failing.await_count == 1
    finally:
        await provider.async_client.aclose()
