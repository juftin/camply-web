"""Normalize permit and tour requests and monitor live offering availability."""

import asyncio
import inspect
from collections import defaultdict
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from camply.core.search import POLL_INTERVAL_SECONDS, allowed_weekdays
from camply.providers.base import BaseProvider
from camply.providers.dto import (
    OfferingDescriptor,
    OfferingKind,
    OfferingOpeningDTO,
    OpeningUnit,
)

# Maximum distinct inclusive dates allowed in a single permit or tour watch.
MAX_OFFERING_ELIGIBLE_DATES = 31

_SATURDAY = 5
_SUNDAY = 6


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp for offering checks."""
    return datetime.now(tz=UTC)


class OfferingAvailabilityError(ValueError):
    """Raised when a provider returns incomplete or unverified offering availability."""


class OfferingValidationError(ValueError):
    """Raised when offering targets or party limits permanently reject a watch."""


class OfferingSearchRequest(BaseModel):
    """Validated inclusive dates and party-size rules for non-camping watches."""

    model_config = ConfigDict(frozen=True)

    kind: OfferingKind
    eligible_dates: frozenset[date]
    party_size: int = Field(default=1, ge=1)
    warnings: tuple[str, ...] = ()


class OfferingAvailability(BaseModel):
    """One verified bookable permit entry date or scheduled tour departure."""

    model_config = ConfigDict(frozen=True)

    offering: OfferingDescriptor
    opening_id: str
    local_date: date
    remaining: int
    unit: OpeningUnit
    starts_at: datetime | None = None
    closes_at: datetime | None = None
    booking_url: str


def is_monitorable_permit(item: OfferingDescriptor) -> bool:
    """Return ``True`` when a permit division supports availability monitoring."""
    return item.active and (item.monitorable is True or item.check_dates)


def is_monitorable_tour(item: OfferingDescriptor) -> bool:
    """Return ``True`` when a scheduled tour supports availability monitoring."""
    return (
        item.active
        and item.reservable is not False
        and (
            item.monitorable is True or (item.monitorable is None and item.check_dates)
        )
    )


def allowed_offering_weekdays(days: Sequence[str], *, weekends: bool) -> set[int]:
    """Resolve English weekday names and map ``weekends`` to Saturday and Sunday.

    Parameters
    ----------
    days : Sequence[str]
        Weekday names or abbreviations (case-insensitive).
    weekends : bool
        When ``True``, add Saturday and Sunday calendar dates to the allowed set.

    Returns
    -------
    set[int]
        Allowed Python weekday integers (0 = Monday, 6 = Sunday). An empty set
        means every date in the window is eligible.
    """
    selected = allowed_weekdays(days, weekends=False)
    if weekends:
        selected.update((_SATURDAY, _SUNDAY))
    return selected


def _resolve_end_dates(
    start_dates: Sequence[date], end_dates: Sequence[date] | None
) -> Sequence[date]:
    """Default omitted end dates to single-day windows and enforce pairing."""
    if not start_dates:
        raise ValueError("Provide at least one --start-date.")
    if end_dates is None or len(end_dates) == 0:
        return tuple(start_dates)
    if len(start_dates) != len(end_dates):
        raise ValueError(
            "Provide equal counts of paired --start-date and --end-date values, "
            "or omit --end-date for single-day windows."
        )
    return end_dates


def _collect_offering_dates(
    start_dates: Sequence[date],
    end_dates: Sequence[date],
    window_weekdays: Sequence[set[int]],
    current_day: date,
) -> tuple[set[date], list[str]]:
    """Expand inclusive windows using a UTC-1-day floor prior to timezone checks."""
    floor_day = current_day - timedelta(days=1)
    eligible: set[date] = set()
    warnings: list[str] = []
    for start, end, weekdays in zip(
        start_dates, end_dates, window_weekdays, strict=True
    ):
        if end < start:
            raise ValueError(
                "Each --end-date must be on or after its paired --start-date "
                "(dates are inclusive)."
            )
        if end < floor_day:
            raise ValueError(
                "A selected date window has already passed in all time zones."
            )
        if start < floor_day:
            warning = (
                f"Clamped past start date {start.isoformat()} to "
                f"{floor_day.isoformat()} pending offering time-zone check."
            )
            if warning not in warnings:
                warnings.append(warning)
            start = floor_day
        for offset in range((end - start).days + 1):
            day = start + timedelta(days=offset)
            if not weekdays or day.weekday() in weekdays:
                eligible.add(day)
    return eligible, warnings


def normalize_offering_request(
    *,
    kind: OfferingKind,
    start_dates: Sequence[date],
    end_dates: Sequence[date] | None = None,
    days: Sequence[str] = (),
    weekends: bool = False,
    window_weekdays: Sequence[set[int]] | None = None,
    party_size: int = 1,
    today: date | None = None,
) -> OfferingSearchRequest:
    """Validate inclusive offering windows, weekday filters, and party size.

    Parameters
    ----------
    kind : OfferingKind
        Inventory kind (``"wilderness_permit"`` or ``"scheduled_tour"``).
    start_dates : Sequence[date]
        Inclusive start dates.
    end_dates : Sequence[date] | None, optional
        Optional paired inclusive end dates; defaults to single-day windows.
    days : Sequence[str], optional
        Allowed English weekday names or abbreviations.
    weekends : bool, optional
        Include Saturday and Sunday calendar dates.
    window_weekdays : Sequence[set[int]] | None, optional
        Per-window weekday sets overriding ``days`` and ``weekends``.
    party_size : int, optional
        Minimum required permit quota or ticket count (default 1).
    today : date | None, optional
        Reference UTC date for past-window validation.

    Returns
    -------
    OfferingSearchRequest
        Validated request with inclusive eligible dates and party size.

    Raises
    ------
    ValueError
        If dates, party size, or weekday selections are invalid or exceed
        ``MAX_OFFERING_ELIGIBLE_DATES``.
    """
    resolved_ends = _resolve_end_dates(start_dates, end_dates)
    if (
        isinstance(party_size, bool)
        or not isinstance(party_size, int)
        or party_size < 1
    ):
        raise ValueError("--party-size must be a positive integer.")
    resolved_weekdays = (
        window_weekdays
        if window_weekdays is not None
        else [allowed_offering_weekdays(days, weekends=weekends)] * len(start_dates)
    )
    current_day = today if today is not None else utc_now().date()
    eligible, warnings = _collect_offering_dates(
        start_dates, resolved_ends, resolved_weekdays, current_day
    )
    if not eligible:
        raise ValueError(
            "No eligible dates remain after applying weekday and date filters."
        )
    if len(eligible) > MAX_OFFERING_ELIGIBLE_DATES:
        raise ValueError(
            f"Too many eligible dates ({len(eligible)}); select at most "
            f"{MAX_OFFERING_ELIGIBLE_DATES} dates per watch by narrowing the "
            "window or adding --day / --weekends."
        )
    return OfferingSearchRequest(
        kind=kind,
        eligible_dates=frozenset(eligible),
        party_size=party_size,
        warnings=tuple(warnings),
    )


def _match_permit_divisions(
    selector: str, catalog: Sequence[OfferingDescriptor]
) -> list[OfferingDescriptor]:
    """Match a selector by exact ID or case-insensitive name, preferring monitorable items."""
    for item in catalog:
        if item.offering_id.strip() == selector:
            return [item]
    folded = selector.casefold()
    by_name = [item for item in catalog if item.name.strip().casefold() == folded]
    monitorable = [item for item in by_name if is_monitorable_permit(item)]
    return monitorable or by_name


def _validate_party_limit(
    target: OfferingDescriptor, party_size: int, *, label: str
) -> None:
    """Reject party sizes exceeding a provider-published maximum."""
    if target.party_limit is not None and party_size > target.party_limit:
        raise OfferingValidationError(
            f"{label} {target.name} (#{target.offering_id}) supports up to "
            f"{target.party_limit} people."
        )


def _select_permit_divisions(
    catalog: Sequence[OfferingDescriptor],
    facility: str,
    selectors: tuple[str, ...],
) -> dict[tuple[str, str], OfferingDescriptor]:
    """Select explicitly requested divisions or all monitorable active divisions."""
    selected: dict[tuple[str, str], OfferingDescriptor] = {}
    if not selectors:
        for item in catalog:
            if is_monitorable_permit(item):
                selected[(item.facility_id, item.offering_id)] = item
        if not selected:
            raise OfferingValidationError(
                f"No monitorable permit divisions found for permit #{facility}."
            )
        return selected
    for selector in selectors:
        matches = _match_permit_divisions(selector, catalog)
        if not matches:
            raise OfferingValidationError(
                f"Unknown permit division {selector!r} for permit #{facility}."
            )
        for match in matches:
            if not is_monitorable_permit(match):
                raise OfferingValidationError(
                    f"Permit division {match.name} (#{match.offering_id}) does not "
                    "support availability monitoring."
                )
            selected[(match.facility_id, match.offering_id)] = match
    return selected


async def resolve_permit_targets(
    provider: BaseProvider,
    permit_id: str,
    *,
    divisions: Sequence[str] = (),
    party_size: int = 1,
) -> list[OfferingDescriptor]:
    """Resolve and validate monitorable divisions for one permit facility.

    Raises
    ------
    OfferingValidationError
        If a requested division is missing, non-monitorable, inactive, or
        cannot accommodate ``party_size``.
    """
    facility = permit_id.strip()
    if not facility:
        raise OfferingValidationError("Permit ID must not be blank.")
    cleaned_selectors = tuple(dict.fromkeys(val.strip() for val in divisions))
    if any(not val for val in cleaned_selectors):
        raise OfferingValidationError("--division values must not be blank.")
    catalog = await provider.list_permit_divisions(facility)
    selected = _select_permit_divisions(catalog, facility, cleaned_selectors)
    ordered = sorted(
        selected.values(),
        key=lambda item: (item.facility_id, item.name.casefold(), item.offering_id),
    )
    for target in ordered:
        _validate_party_limit(target, party_size, label="Permit division")
    return ordered


async def resolve_tour_targets(
    provider: BaseProvider,
    tour_ids: Sequence[str],
    *,
    party_size: int = 1,
) -> list[OfferingDescriptor]:
    """Resolve and validate scheduled tour targets by native tour ID.

    Raises
    ------
    OfferingValidationError
        If a tour is inactive, non-reservable, uses an unsupported booking
        method, or cannot accommodate ``party_size``.
    """
    cleaned_ids = tuple(dict.fromkeys(val.strip() for val in tour_ids))
    if not cleaned_ids:
        raise OfferingValidationError("Select at least one --tour ID.")
    if any(not val for val in cleaned_ids):
        raise OfferingValidationError("--tour IDs must not be blank.")
    selected: dict[tuple[str, str], OfferingDescriptor] = {}
    for tour_id in cleaned_ids:
        descriptor = await provider.get_tour(tour_id)
        if not is_monitorable_tour(descriptor):
            raise OfferingValidationError(
                f"Tour {descriptor.name} (#{descriptor.offering_id}) is not "
                "reservable or uses an unsupported booking method."
            )
        _validate_party_limit(descriptor, party_size, label="Tour")
        selected[(descriptor.facility_id, descriptor.offering_id)] = descriptor
    return sorted(
        selected.values(),
        key=lambda item: (item.facility_id, item.name.casefold(), item.offering_id),
    )


def has_remaining_offering_dates(
    targets: Sequence[OfferingDescriptor],
    request: OfferingSearchRequest,
    *,
    now: datetime | None = None,
) -> bool:
    """Return ``True`` when any target still has a current or future local date."""
    current_now = now if now is not None else utc_now()
    for target in targets:
        local_today = current_now.astimezone(ZoneInfo(target.timezone)).date()
        if any(day >= local_today for day in request.eligible_dates):
            return True
    return False


def has_any_unexpired_utc_date(
    request: OfferingSearchRequest,
    *,
    now: datetime | None = None,
) -> bool:
    """Return ``True`` when at least one requested date has not passed everywhere."""
    current_now = now if now is not None else utc_now()
    return max(request.eligible_dates) >= current_now.date() - timedelta(days=1)


def _opening_qualifies(
    opening: OfferingOpeningDTO,
    target: OfferingDescriptor,
    request: OfferingSearchRequest,
    *,
    expected_day: date,
    local_today: date,
    now: datetime,
) -> bool:
    """Check whether one verified opening satisfies bucket, party, and time rules."""
    return (
        target.active
        and opening.offering_id == target.offering_id
        and opening.local_date == expected_day
        and opening.remaining >= request.party_size
        and (target.party_limit is None or request.party_size <= target.party_limit)
        and opening.local_date >= local_today
        and opening.local_date in request.eligible_dates
        and (opening.starts_at is None or opening.starts_at > now)
        and (opening.closes_at is None or opening.closes_at > now)
    )


def _still_open_at_delivery(item: OfferingAvailability, delivery_now: datetime) -> bool:
    """Re-verify date and departure cutoffs after potentially slow multi-facility polls."""
    local_today = delivery_now.astimezone(ZoneInfo(item.offering.timezone)).date()
    return (
        item.local_date >= local_today
        and (item.starts_at is None or item.starts_at > delivery_now)
        and (item.closes_at is None or item.closes_at > delivery_now)
    )


async def _fetch_group_openings(
    provider: BaseProvider,
    kind: OfferingKind,
    facility_id: str,
    timezone_name: str,
    dates_map: dict[date, set[str]],
    now: datetime,
) -> dict[tuple[date, str], list[OfferingOpeningDTO] | None]:
    """Dispatch one shared facility request for permits or scheduled tours."""
    if kind == "wilderness_permit":
        return await provider.find_permit_openings(facility_id, dates_map, now)
    return await provider.find_tour_openings(
        facility_id, dates_map, now, timezone=timezone_name
    )


def _sort_key(item: OfferingAvailability) -> tuple[object, ...]:
    """Sort openings deterministically by date, start time, location, and ID."""
    return (
        item.local_date,
        item.starts_at or datetime.min.replace(tzinfo=UTC),
        item.offering.facility_name.casefold(),
        item.offering.name.casefold(),
        item.offering.offering_id,
        item.opening_id,
    )


def _collect_group_openings(
    group_targets: Sequence[OfferingDescriptor],
    active_dates: Sequence[date],
    raw: dict[tuple[date, str], list[OfferingOpeningDTO] | None],
    request: OfferingSearchRequest,
    *,
    local_today: date,
    current_now: datetime,
) -> list[OfferingAvailability]:
    """Validate completeness and collect qualifying openings for one facility group."""
    matches: list[OfferingAvailability] = []
    for target in group_targets:
        for day in active_dates:
            openings = raw.get((day, target.offering_id))
            if openings is None:
                raise OfferingAvailabilityError(
                    f"Incomplete or unverified availability for {target.name} "
                    f"(#{target.offering_id}) on {day.isoformat()}."
                )
            for opening in openings:
                if _opening_qualifies(
                    opening,
                    target,
                    request,
                    expected_day=day,
                    local_today=local_today,
                    now=current_now,
                ):
                    matches.append(
                        OfferingAvailability(
                            offering=target,
                            opening_id=opening.native_key,
                            local_date=opening.local_date,
                            remaining=opening.remaining,
                            unit=opening.unit,
                            starts_at=opening.starts_at,
                            closes_at=opening.closes_at,
                            booking_url=target.booking_url,
                        )
                    )
    return matches


async def check_offering_availability(
    provider: BaseProvider,
    targets: Sequence[OfferingDescriptor],
    request: OfferingSearchRequest,
    *,
    now: datetime | None = None,
) -> list[OfferingAvailability]:
    """Check targets grouped by facility and fail closed on incomplete data.

    Raises
    ------
    ValueError
        If a target's inventory kind does not match ``request.kind``.
    OfferingAvailabilityError
        If the provider marks any requested ``(date, offering_id)`` as ``None``.
    """
    current_now = now if now is not None else utc_now()
    for target in targets:
        if target.kind != request.kind:
            raise ValueError(
                f"Target {target.name} (#{target.offering_id}) has kind "
                f"{target.kind!r}, expected {request.kind!r}."
            )
    unique = {(item.facility_id, item.offering_id): item for item in targets}
    groups: dict[tuple[str, str], list[OfferingDescriptor]] = defaultdict(list)
    for target in unique.values():
        groups[(target.facility_id, target.timezone)].append(target)

    matches: list[OfferingAvailability] = []
    for (facility_id, timezone_name), group_targets in sorted(groups.items()):
        local_today = current_now.astimezone(ZoneInfo(timezone_name)).date()
        active_dates = sorted(
            day for day in request.eligible_dates if day >= local_today
        )
        if not active_dates:
            continue
        target_ids = {target.offering_id for target in group_targets}
        dates_map = {day: set(target_ids) for day in active_dates}
        raw = await _fetch_group_openings(
            provider,
            request.kind,
            facility_id,
            timezone_name,
            dates_map,
            current_now,
        )
        matches.extend(
            _collect_group_openings(
                group_targets,
                active_dates,
                raw,
                request,
                local_today=local_today,
                current_now=current_now,
            )
        )
    delivery_now = now if now is not None else utc_now()
    return sorted(
        (item for item in matches if _still_open_at_delivery(item, delivery_now)),
        key=_sort_key,
    )


async def _invoke(
    callback: Callable[..., Awaitable[None] | None] | None, *args: object
) -> None:
    """Invoke an optional sync or async callback."""
    if callback is None:
        return
    result = callback(*args)
    if inspect.isawaitable(result):
        await result


async def monitor_offerings(
    provider: BaseProvider,
    targets: Sequence[OfferingDescriptor],
    request: OfferingSearchRequest,
    on_results: Callable[[list[OfferingAvailability]], Awaitable[None] | None],
    *,
    wait: Callable[[float], Awaitable[None]] = asyncio.sleep,
    interval: float | None = None,
    once: bool = False,
    stop_on_match: bool = False,
    on_error: Callable[[Exception], Awaitable[None] | None] | None = None,
    on_expired: Callable[[], Awaitable[None] | None] | None = None,
) -> None:
    """Check immediately and continue monitoring until stopped, expired, or cancelled."""
    if not targets:
        return
    delay = POLL_INTERVAL_SECONDS if interval is None else interval
    if delay <= 0:
        raise ValueError("Internal polling interval must be positive.")
    while True:
        if not once and not has_remaining_offering_dates(targets, request):
            await _invoke(on_expired)
            return
        try:
            openings = await check_offering_availability(provider, targets, request)
        except Exception as exc:
            if once or on_error is None:
                raise
            await _invoke(on_error, exc)
        else:
            await _invoke(on_results, openings)
            if once or (stop_on_match and openings):
                return
        if not has_remaining_offering_dates(targets, request):
            await _invoke(on_expired)
            return
        await wait(delay)
