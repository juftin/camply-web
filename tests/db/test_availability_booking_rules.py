"""Unit tests for provider booking-rule normalization and stay-length matching."""

from __future__ import annotations

import datetime
from types import SimpleNamespace

from camply.db.availability import (
    extract_booking_rules,
    matches_scan_filters,
    matching_available_dates,
    matching_scan_results,
)


def _scan(**overrides: object) -> SimpleNamespace:
    """Build a minimal UserScan-like object for filter testing."""
    defaults: dict[str, object] = {
        "preferred_types": None,
        "require_electric": False,
        "require_accessible": False,
        "min_rv_length": None,
        "min_stay_length": 2,
        "allowed_weekdays": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_extract_booking_rules_normalizes_and_drops_invalid_values() -> None:
    """Only valid positive rules and ISO date keys survive normalization."""
    assert extract_booking_rules(None) is None
    assert extract_booking_rules({}) is None
    assert extract_booking_rules(
        {
            "minimum_stays": {
                "2026-07-03": 3,
                "2026-07-04": 0,
                "2026-07-05": True,
                "not-a-date": 2,
            },
            "max_stay": -1,
            "residency_window": "  ",
        }
    ) == {"minimum_stays": {"2026-07-03": 3}}
    assert extract_booking_rules(
        {"max_stay": 14}, residency_window="fl_resident_only"
    ) == {
        "max_stay": 14,
        "residency_window": "fl_resident_only",
    }


def test_matching_available_dates_enforces_per_night_minimum_stays() -> None:
    """Stays shorter than check-in date's minimum_stays are rejected."""
    dates = ["2026-07-03", "2026-07-04"]
    assert (
        matching_available_dates(
            dates, min_stay_length=2, minimum_stays={"2026-07-03": 3}
        )
        == []
    )
    # 3 consecutive nights satisfies the 3-night minimum starting 2026-07-03
    assert matching_available_dates(
        ["2026-07-03", "2026-07-04", "2026-07-05"],
        min_stay_length=2,
        minimum_stays={"2026-07-03": 3},
    ) == ["2026-07-03", "2026-07-04", "2026-07-05"]


def test_matching_available_dates_enforces_max_stay() -> None:
    """User min_stay_length exceeding provider max_stay yields no match."""
    dates = ["2026-07-01", "2026-07-02", "2026-07-03", "2026-07-04", "2026-07-05"]
    assert matching_available_dates(dates, min_stay_length=5, max_stay=4) == []
    assert len(matching_available_dates(dates, min_stay_length=3, max_stay=4)) == 5


def test_matches_scan_filters_respects_booking_rules_and_legacy_none() -> None:
    """Legacy None booking_rules match unchanged; present rules are enforced."""
    dates = ["2026-07-03", "2026-07-04"]
    scan = _scan(min_stay_length=2)
    assert matches_scan_filters(
        dates,
        campsite_type="RV",
        is_electric=True,
        booking_rules=None,
        scan=scan,  # type: ignore[arg-type]
    )
    assert not matches_scan_filters(
        dates,
        campsite_type="RV",
        is_electric=True,
        booking_rules={"minimum_stays": {"2026-07-03": 3}},
        scan=scan,  # type: ignore[arg-type]
    )
    assert not matches_scan_filters(
        dates,
        campsite_type="RV",
        is_electric=True,
        booking_rules={"max_stay": 1},
        scan=scan,  # type: ignore[arg-type]
    )


def test_matching_scan_results_forwards_booking_rules() -> None:
    """``matching_scan_results`` enforces ``ScanResult.booking_rules`` consistently."""
    blocked = SimpleNamespace(
        campsite_id="s-blocked",
        campsite_type="RV",
        is_electric=True,
        is_accessible=False,
        max_vehicle_length=30,
        booking_rules={"minimum_stays": {"2026-07-03": 3}},
        available_dates=["2026-07-03", "2026-07-04"],
    )
    allowed = SimpleNamespace(
        campsite_id="s-allowed",
        campsite_type="RV",
        is_electric=True,
        is_accessible=False,
        max_vehicle_length=30,
        booking_rules=None,
        available_dates=["2026-07-03", "2026-07-04"],
    )
    target = SimpleNamespace(
        provider_id=1,
        campground_id="cg-1",
        start_date=datetime.date(2026, 7, 1),
        end_date=datetime.date(2026, 7, 10),
        scan_results=[blocked, allowed],
    )
    scan = _scan(
        destination_type="campground",
        start_date=datetime.date(2026, 7, 1),
        end_date=datetime.date(2026, 7, 10),
        target=target,
        coverage=[],
        is_recreation_area=False,
    )
    results = matching_scan_results(
        scan,  # type: ignore[arg-type]
        tz=datetime.timezone.utc,
        now=datetime.datetime(2026, 7, 1, 12, 0, tzinfo=datetime.timezone.utc),
    )
    assert [res.campsite_id for res, _ in results] == ["s-allowed"]
