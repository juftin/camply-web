"""Unit tests for core offering request normalization, resolution, and monitoring."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest

from camply.core import offerings as core
from camply.core.offerings import (
    MAX_OFFERING_ELIGIBLE_DATES,
    OfferingAvailability,
    OfferingAvailabilityError,
    OfferingValidationError,
    allowed_offering_weekdays,
    check_offering_availability,
    has_any_unexpired_utc_date,
    has_remaining_offering_dates,
    monitor_offerings,
    normalize_offering_request,
    resolve_permit_targets,
    resolve_tour_targets,
)
from camply.providers.base import BaseProvider
from camply.providers.dto import OfferingDescriptor, OfferingOpeningDTO


def _permit_descriptor(
    offering_id: str = "291",
    *,
    name: str = "03 Genevieve",
    active: bool = True,
    monitorable: bool | None = True,
    check_dates: bool = False,
    party_limit: int | None = 12,
    timezone: str = "America/Los_Angeles",
) -> OfferingDescriptor:
    """Create a synthetic permit division descriptor."""
    return OfferingDescriptor(
        kind="wilderness_permit",
        provider_id=1,
        provider_name="Recreation.gov",
        facility_id="233261",
        facility_name="Desolation Wilderness Permit",
        offering_id=offering_id,
        name=name,
        timezone=timezone,
        booking_url="https://www.recreation.gov/permits/233261/registration/detailed-availability",
        party_limit=party_limit,
        active=active,
        monitorable=monitorable,
        check_dates=check_dates,
    )


def _tour_descriptor(
    offering_id: str = "92",
    *,
    name: str = "Broadway Tour",
    active: bool = True,
    reservable: bool | None = True,
    monitorable: bool | None = None,
    check_dates: bool = True,
    party_limit: int | None = 8,
    timezone: str = "America/Chicago",
) -> OfferingDescriptor:
    """Create a synthetic scheduled tour descriptor."""
    return OfferingDescriptor(
        kind="scheduled_tour",
        provider_id=1,
        provider_name="Recreation.gov",
        facility_id="234640",
        facility_name="Mammoth Cave Tours",
        offering_id=offering_id,
        name=name,
        timezone=timezone,
        booking_url=f"https://www.recreation.gov/ticket/234640/ticket/{offering_id}",
        party_limit=party_limit,
        active=active,
        reservable=reservable,
        monitorable=monitorable,
        check_dates=check_dates,
    )


def _fake_provider(**attrs: object) -> BaseProvider:
    """Create a lightweight fake provider exposing stubbed async methods."""
    return cast(BaseProvider, SimpleNamespace(**attrs))


def test_allowed_offering_weekdays_uses_saturday_and_sunday() -> None:
    """``weekends=True`` maps to Saturday (5) and Sunday (6), not Friday."""
    assert allowed_offering_weekdays([], weekends=True) == {5, 6}
    assert allowed_offering_weekdays(["Fri"], weekends=True) == {4, 5, 6}
    assert allowed_offering_weekdays(["wed"], weekends=False) == {2}


def test_normalize_offering_request_single_day_inclusive_and_grace_window() -> None:
    """Omitted end dates default to single days and respect UTC-1-day grace."""
    today = date(2027, 6, 10)
    single = normalize_offering_request(
        kind="scheduled_tour",
        start_dates=[date(2027, 6, 9)],
        today=today,
    )
    assert single.eligible_dates == frozenset({date(2027, 6, 9)})
    assert has_any_unexpired_utc_date(single, now=datetime(2027, 6, 10, 12, tzinfo=UTC))
    assert not has_any_unexpired_utc_date(
        single, now=datetime(2027, 6, 11, 12, tzinfo=UTC)
    )

    ranged = normalize_offering_request(
        kind="wilderness_permit",
        start_dates=[date(2027, 6, 10)],
        end_dates=[date(2027, 6, 13)],
        weekends=True,
        party_size=3,
        today=today,
    )
    assert ranged.eligible_dates == frozenset({date(2027, 6, 12), date(2027, 6, 13)})
    assert ranged.party_size == 3


def test_normalize_offering_request_validation_and_date_cap() -> None:
    """Reject reversed, past, mismatched, and >31-day offering requests."""
    today = date(2027, 6, 10)
    with pytest.raises(ValueError, match="on or after"):
        normalize_offering_request(
            kind="wilderness_permit",
            start_dates=[date(2027, 6, 12)],
            end_dates=[date(2027, 6, 11)],
            today=today,
        )
    with pytest.raises(ValueError, match="already passed"):
        normalize_offering_request(
            kind="wilderness_permit",
            start_dates=[date(2027, 6, 8)],
            today=today,
        )
    with pytest.raises(ValueError, match="equal counts"):
        normalize_offering_request(
            kind="wilderness_permit",
            start_dates=[date(2027, 6, 10), date(2027, 6, 11)],
            end_dates=[date(2027, 6, 12)],
            today=today,
        )

    exact_cap = normalize_offering_request(
        kind="wilderness_permit",
        start_dates=[today],
        end_dates=[today + timedelta(days=MAX_OFFERING_ELIGIBLE_DATES - 1)],
        today=today,
    )
    assert len(exact_cap.eligible_dates) == MAX_OFFERING_ELIGIBLE_DATES

    with pytest.raises(ValueError, match="Too many eligible dates"):
        normalize_offering_request(
            kind="wilderness_permit",
            start_dates=[today],
            end_dates=[today + timedelta(days=MAX_OFFERING_ELIGIBLE_DATES)],
            today=today,
        )


@pytest.mark.asyncio
async def test_resolve_permit_targets_handles_duplicates_and_monitorability() -> None:
    """Permit resolution prefers active monitorable matches and excludes unknown types."""
    catalog = [
        _permit_descriptor("290", name="03 Genevieve", active=False),
        _permit_descriptor("291", name="03 Genevieve"),
        _permit_descriptor("292", name="04 Dicks Lake"),
        _permit_descriptor("293", name="Lottery Zone", monitorable=False),
        _permit_descriptor(
            "294", name="Unknown Type", monitorable=None, check_dates=False
        ),
        _permit_descriptor(
            "295", name="Check Dates Zone", monitorable=None, check_dates=True
        ),
    ]
    provider = _fake_provider(list_permit_divisions=AsyncMock(return_value=catalog))

    all_monitorable = await resolve_permit_targets(provider, "233261", party_size=2)
    assert [item.offering_id for item in all_monitorable] == ["291", "292", "295"]

    # Case-insensitive name prefers active "291" over earlier inactive "290".
    by_name = await resolve_permit_targets(
        provider, "233261", divisions=["03 genevieve", "292"], party_size=12
    )
    assert [item.offering_id for item in by_name] == ["291", "292"]

    with pytest.raises(OfferingValidationError, match="Unknown permit division"):
        await resolve_permit_targets(provider, "233261", divisions=["999"])
    with pytest.raises(
        OfferingValidationError, match="does not support availability monitoring"
    ):
        await resolve_permit_targets(provider, "233261", divisions=["293"])
    with pytest.raises(
        OfferingValidationError, match="does not support availability monitoring"
    ):
        await resolve_permit_targets(provider, "233261", divisions=["294"])
    with pytest.raises(OfferingValidationError, match="supports up to 12 people"):
        await resolve_permit_targets(
            provider, "233261", divisions=["291"], party_size=13
        )


@pytest.mark.asyncio
async def test_resolve_tour_targets_rejects_unsupported_and_oversized_party() -> None:
    """Tour resolution enforces active, reservable, booking-model, and party limits."""
    provider = _fake_provider(get_tour=AsyncMock(return_value=_tour_descriptor()))
    resolved = await resolve_tour_targets(provider, ["92"], party_size=4)
    assert [item.offering_id for item in resolved] == ["92"]

    with pytest.raises(OfferingValidationError, match="supports up to 8 people"):
        await resolve_tour_targets(provider, ["92"], party_size=9)

    for bad_tour in (
        _tour_descriptor(monitorable=False, check_dates=False),
        _tour_descriptor(reservable=False),
        _tour_descriptor(monitorable=None, check_dates=False),
    ):
        bad_provider = _fake_provider(get_tour=AsyncMock(return_value=bad_tour))
        with pytest.raises(OfferingValidationError, match="unsupported booking method"):
            await resolve_tour_targets(bad_provider, ["92"])


@pytest.mark.asyncio
async def test_check_offering_availability_batches_filters_and_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Group requests, verify bucket dates, re-check at delivery, and fail on ``None``."""
    now = datetime(2027, 6, 1, 15, 0, tzinfo=UTC)
    day = date(2027, 6, 1)
    t1 = _tour_descriptor("92", name="Broadway")
    t2 = _tour_descriptor("93", name="Historic")
    request = normalize_offering_request(
        kind="scheduled_tour",
        start_dates=[day],
        party_size=3,
        today=day,
    )
    open_departure = OfferingOpeningDTO(
        offering_id="92",
        native_key="open-dep",
        local_date=day,
        remaining=5,
        unit="tickets",
        starts_at=now + timedelta(hours=3),
        closes_at=now + timedelta(hours=2),
    )
    cross_day_departure = OfferingOpeningDTO(
        offering_id="92",
        native_key="wrong-day",
        local_date=day + timedelta(days=1),
        remaining=5,
        unit="tickets",
        starts_at=now + timedelta(days=1),
        closes_at=now + timedelta(hours=23),
    )
    closing_mid_cycle = OfferingOpeningDTO(
        offering_id="92",
        native_key="closing-soon",
        local_date=day,
        remaining=5,
        unit="tickets",
        starts_at=now + timedelta(hours=2),
        closes_at=now + timedelta(minutes=1),
    )
    small_departure = OfferingOpeningDTO(
        offering_id="93",
        native_key="small-dep",
        local_date=day,
        remaining=2,
        unit="tickets",
        starts_at=now + timedelta(hours=4),
        closes_at=now + timedelta(hours=3),
    )

    clock_ticks = iter([now, now + timedelta(minutes=2)])
    monkeypatch.setattr(core, "utc_now", lambda: next(clock_ticks))

    find_tours = AsyncMock(
        return_value={
            (day, "92"): [open_departure, cross_day_departure, closing_mid_cycle],
            (day, "93"): [small_departure],
        }
    )
    provider = _fake_provider(find_tour_openings=find_tours)

    results = await check_offering_availability(provider, [t1, t2], request)
    find_tours.assert_awaited_once()
    assert [item.opening_id for item in results] == ["open-dep"]

    with pytest.raises(ValueError, match="has kind"):
        await check_offering_availability(
            provider, [_permit_descriptor()], request, now=now
        )

    # Local-timezone expiration check: 2027-06-01 is past at 2027-06-02 06:00 UTC in Chicago.
    assert not has_remaining_offering_dates(
        [t1], request, now=datetime(2027, 6, 2, 6, 0, tzinfo=UTC)
    )

    failing_provider = _fake_provider(
        find_tour_openings=AsyncMock(return_value={(day, "92"): None, (day, "93"): []})
    )
    with pytest.raises(OfferingAvailabilityError, match="Incomplete or unverified"):
        await check_offering_availability(failing_provider, [t1, t2], request, now=now)


@pytest.mark.asyncio
async def test_monitor_offerings_retries_errors_and_stops_on_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Continuous monitor retries transient errors and stops on first match when asked."""
    now = datetime(2027, 6, 1, 12, 0, tzinfo=UTC)
    day = date(2027, 6, 2)
    monkeypatch.setattr(core, "utc_now", lambda: now)
    target = _permit_descriptor()
    request = normalize_offering_request(
        kind="wilderness_permit", start_dates=[day], today=now.date()
    )
    match = OfferingAvailability(
        offering=target,
        opening_id=day.isoformat(),
        local_date=day,
        remaining=4,
        unit="people",
        booking_url=target.booking_url,
    )
    check = AsyncMock(side_effect=[RuntimeError("boom"), [], [match]])
    monkeypatch.setattr(core, "check_offering_availability", check)
    errors: list[Exception] = []
    seen: list[list[OfferingAvailability]] = []
    waits: list[float] = []

    async def wait(seconds: float) -> None:
        waits.append(seconds)

    await monitor_offerings(
        _fake_provider(),
        [target],
        request,
        seen.append,
        wait=wait,
        interval=1.0,
        stop_on_match=True,
        on_error=errors.append,
    )

    assert len(errors) == 1
    assert [len(batch) for batch in seen] == [0, 1]
    assert waits == [1.0, 1.0]
