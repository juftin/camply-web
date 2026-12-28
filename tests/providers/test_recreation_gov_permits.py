"""Regression cases for Recreation.gov Desolation quota responses."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from camply.providers.recreation_gov.permits import (
    parse_permit_catalog,
    parse_permit_day,
)

NOW = datetime(2026, 12, 27, 18, tzinfo=UTC)


@pytest.fixture
def payloads() -> dict[str, Any]:
    path = Path(__file__).parent / "cassettes/recreation-gov-desolation-permits.yaml"
    return yaml.safe_load(path.read_text())


def test_catalog_and_finite_quota(payloads: dict[str, Any]) -> None:
    (offering,) = parse_permit_catalog(payloads["metadata"])
    assert offering.native_id == "291"
    assert offering.party_limit == 12
    days = [date(2027, 6, day) for day in (1, 2, 3)]
    assert [
        tuple(
            opening.remaining
            for opening in parse_permit_day(payloads["availability"], {"291"}, day, NOW)
        )
        for day in days
    ] == [(2,), (3,), ()]


def test_missing_in_season_is_incomplete(payloads: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        parse_permit_day(
            payloads["availability"], {"291", "290"}, date(2027, 6, 1), NOW
        )


def test_off_season_is_empty(payloads: dict[str, Any]) -> None:
    assert not parse_permit_day(payloads["off_season"], {"291"}, date(2027, 5, 1), NOW)


@pytest.mark.asyncio
async def test_permit_adapter_coalesces_contiguous_dates(
    payloads: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import AsyncMock

    from camply.providers.recreation_gov.provider import RecreationGovProvider

    provider = RecreationGovProvider()
    request = AsyncMock(return_value=payloads["availability"])
    monkeypatch.setattr(provider, "_offering_json", request)
    days = {date(2027, 6, day) for day in (1, 2, 3)}
    result = await provider.fetch_permit_dates(
        {day: {"291", "missing"} for day in days}, NOW
    )
    assert {day for day, _ in result} == days
    assert all(result[day, "missing"] is None for day in days)
    assert result[date(2027, 6, 1), "291"]
    request.assert_awaited_once_with(
        "api/permits/233261/availability",
        {
            "start_date": "2027-06-01T00:00:00.000Z",
            "end_date": "2027-06-03T00:00:00.000Z",
            "commercial_acct": "false",
            "is_lottery": "false",
        },
    )


@pytest.mark.parametrize("flag", ["show_walkup", "is_secret_quota"])
def test_explicit_non_public_inventory_is_empty(
    payloads: dict[str, Any], flag: str
) -> None:
    quotas = payloads["availability"]["payload"]["availability"]["291"][
        "quota_type_maps"
    ]["QuotaUsageByMember"]
    quotas["2027-06-01T00:00:00Z"][flag] = True
    assert not parse_permit_day(
        payloads["availability"], {"291"}, date(2027, 6, 1), NOW
    )


@pytest.mark.parametrize("missing", ["map", "day", "member"])
def test_incomplete_public_quota_preserves_failed_check(
    payloads: dict[str, Any], missing: str
) -> None:
    zone = payloads["availability"]["payload"]["availability"]["291"]
    member = zone["quota_type_maps"]["QuotaUsageByMember"]
    if missing == "map":
        member.clear()
    elif missing == "day":
        del member["2027-06-01T00:00:00Z"]
    else:
        del zone["quota_type_maps"]["QuotaUsageByMember"]
    with pytest.raises(ValueError):
        parse_permit_day(payloads["availability"], {"291"}, date(2027, 6, 1), NOW)


def test_unreleased_date_and_lottery_monitoring_are_excluded(
    payloads: dict[str, Any],
) -> None:
    assert not parse_permit_day({}, {"291"}, date(2027, 7, 15), NOW)
    payloads["metadata"]["payload"]["divisions"]["291"]["is_lottery_option"] = True
    (listing,) = parse_permit_catalog(payloads["metadata"])
    assert not listing.monitorable


def test_catalog_preserves_explicitly_withdrawn_identity(
    payloads: dict[str, Any],
) -> None:
    payloads["metadata"]["payload"]["divisions"]["291"]["is_active"] = False
    (listing,) = parse_permit_catalog(payloads["metadata"])
    assert listing.native_id == "291"
    assert not listing.active and not listing.monitorable


def test_malformed_division_does_not_hide_public_siblings(
    payloads: dict[str, Any],
) -> None:
    """Load valid siblings and allow a missing non-Desolation division type."""
    catalog = payloads["metadata"]["payload"]
    catalog["id"] = "400"
    original = catalog["divisions"]["291"]
    catalog["divisions"] = {
        "291": {**original, "permit_id": "400", "type": None},
        "292": {**original, "id": "292", "permit_id": "other"},
        "293": None,
    }
    (division,) = parse_permit_catalog(payloads["metadata"], "400")
    assert division.native_id == "291"
    assert division.monitorable


def test_malformed_quota_for_another_date_is_isolated(payloads: dict[str, Any]) -> None:
    """Validate only the requested day's member quota in a shared response."""
    zone = payloads["availability"]["payload"]["availability"]["291"]
    zone["quota_type_maps"]["QuotaUsageByMember"]["2027-06-02T00:00:00Z"][
        "remaining"
    ] = "invalid"
    zone["quota_type_maps"]["OtherQuota"] = None
    (opening,) = parse_permit_day(
        payloads["availability"], {"291"}, date(2027, 6, 1), NOW
    )
    assert opening.remaining == 2
    with pytest.raises(ValueError):
        parse_permit_day(payloads["availability"], {"291"}, date(2027, 6, 2), NOW)
