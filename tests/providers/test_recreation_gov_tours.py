"""Regression cases for Recreation.gov Mammoth Cave tour responses."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from camply.providers.recreation_gov.tours import parse_tour_catalog, parse_tour_day

DAY = date(2027, 1, 2)
NOW = datetime(2026, 12, 27, 18, tzinfo=UTC)


@pytest.fixture
def payloads() -> dict[str, Any]:
    path = Path(__file__).parent / "cassettes/recreation-gov-mammoth-tours.yaml"
    return yaml.safe_load(path.read_text())


def test_catalog_and_public_capacity(payloads: dict[str, Any]) -> None:
    offering = parse_tour_catalog(payloads["facility"], payloads["tour"])
    assert offering.timezone == "America/Chicago"
    (opening,) = parse_tour_day(payloads["availability"], DAY, NOW)
    assert opening.native_key == "synthetic-afternoon"
    assert opening.remaining == 5
    assert opening.starts_at is not None
    assert opening.starts_at.isoformat() == "2027-01-02T14:00:00-06:00"


def test_missing_public_bucket_is_incomplete(payloads: dict[str, Any]) -> None:
    payloads["availability"][1]["reservation_count"] = {}
    with pytest.raises(ValueError):
        parse_tour_day(payloads["availability"], DAY, NOW)


def test_complete_empty_day() -> None:
    assert not parse_tour_day([], DAY, NOW)


@pytest.mark.asyncio
async def test_tour_adapter_reads_a_single_facility_day(
    payloads: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import AsyncMock

    from camply.providers.recreation_gov.provider import RecreationGovProvider

    provider = RecreationGovProvider()
    request = AsyncMock(return_value=payloads["availability"])
    monkeypatch.setattr(provider, "_offering_json", request)
    result = await provider.fetch_tour_dates({DAY: {"92"}}, NOW)
    assert len(result[DAY, "92"]) == 1
    request.assert_awaited_once_with(
        "api/ticket/availability/facility/234640", {"date": DAY.isoformat()}
    )


def test_direct_detail_retirement_requires_verifiable_identity(
    payloads: dict[str, Any],
) -> None:
    payloads["tour"]["is_reservable"] = False
    assert not parse_tour_catalog(payloads["facility"], payloads["tour"]).monitorable
    payloads["tour"]["facility_id"] = "different-facility"
    with pytest.raises(ValueError):
        parse_tour_catalog(payloads["facility"], payloads["tour"])


@pytest.mark.parametrize("case", ["open", "sold_out", "empty", "missing_capacity"])
def test_verify_public_capacity_for_enrollment(
    payloads: dict[str, Any], case: str
) -> None:
    """Distinguish demonstrated sold-out capacity from unverified availability."""
    departures = payloads["availability"]
    if case == "sold_out":
        departures[1]["reservation_count"] = departures[1]["inventory_count"]
    if case == "empty":
        departures = []
    if case == "missing_capacity":
        departures[1]["reservation_count"] = {}
    if case in ("empty", "missing_capacity"):
        with pytest.raises(ValueError):
            parse_tour_day(departures, DAY, NOW, require_public=True)
    else:
        openings = parse_tour_day(departures, DAY, NOW, require_public=True)
        assert bool(openings) == (case == "open")


def test_tour_identity_survives_invalid_booking_details(
    payloads: dict[str, Any],
) -> None:
    """Resolve a direct booking link without unrelated eligibility metadata."""
    from camply.providers.recreation_gov.tours import tour_facility_id

    payloads["tour"]["max_guests_per_reservation"] = None
    assert tour_facility_id(payloads["tour"], "92") == "234640"
