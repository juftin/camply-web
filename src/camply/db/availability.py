"""Apply saved scan preferences consistently to availability snapshots and alerts."""

import datetime
from collections.abc import Mapping, Sequence
from typing import Any

from camply.db import eligibility
from camply.db.coverage import live_targets
from camply.db.eligibility import local_today
from camply.db.models import ScanResult, UserScan


def extract_booking_rules(
    metadata: Mapping[str, Any] | None,
    *,
    residency_window: str | None = None,
) -> dict[str, Any] | None:
    """Normalize provider booking rules into a compact JSON-serializable dict.

    Returns ``None`` when no valid restrictions are present so legacy rows and
    unrestricted providers stay clean.
    """
    source = metadata or {}
    rules: dict[str, Any] = {}

    raw_min_stays = source.get("minimum_stays")
    if isinstance(raw_min_stays, Mapping):
        min_stays: dict[str, int] = {}
        for key, value in raw_min_stays.items():
            if (
                isinstance(key, str)
                and isinstance(value, int)
                and not isinstance(value, bool)
                and value > 0
            ):
                try:
                    datetime.date.fromisoformat(key)
                except ValueError:
                    continue
                min_stays[key] = value
        if min_stays:
            rules["minimum_stays"] = min_stays

    raw_max_stay = source.get("max_stay")
    if (
        isinstance(raw_max_stay, int)
        and not isinstance(raw_max_stay, bool)
        and raw_max_stay > 0
    ):
        rules["max_stay"] = raw_max_stay

    raw_residency = (
        residency_window
        if residency_window is not None
        else source.get("residency_window")
    )
    if isinstance(raw_residency, str) and raw_residency.strip():
        rules["residency_window"] = raw_residency.strip()

    return rules or None


def _block_satisfies_stay_rules(
    block: list[datetime.date],
    *,
    min_stay_length: int,
    minimum_stays: Mapping[str, int] | None,
    max_stay: int | None,
) -> bool:
    """Return True if at least one check-in night in ``block`` starts a valid stay."""
    block_len = len(block)
    if block_len < min_stay_length:
        return False
    if not minimum_stays:
        return True
    for idx, start_night in enumerate(block):
        raw_min = minimum_stays.get(start_night.isoformat())
        provider_min = (
            raw_min
            if isinstance(raw_min, int)
            and not isinstance(raw_min, bool)
            and raw_min > 0
            else 1
        )
        required_min = max(min_stay_length, provider_min)
        if max_stay is not None and required_min > max_stay:
            continue
        if block_len - idx >= required_min:
            return True
    return False


def matching_available_dates(
    dates: list[str],
    *,
    min_stay_length: int,
    allowed_weekdays: Sequence[int] | None = None,
    minimum_stays: Mapping[str, int] | None = None,
    max_stay: int | None = None,
) -> list[str]:
    """Filter booking weekdays and enforce optional provider min/max stay rules."""
    valid_max_stay = (
        max_stay
        if isinstance(max_stay, int) and not isinstance(max_stay, bool) and max_stay > 0
        else None
    )
    if valid_max_stay is not None and min_stay_length > valid_max_stay:
        return []

    ordered = sorted(
        night
        for night in {datetime.date.fromisoformat(value) for value in dates}
        if allowed_weekdays is None or night.weekday() in allowed_weekdays
    )
    blocks: list[list[datetime.date]] = []
    for night in ordered:
        if not blocks or night != blocks[-1][-1] + datetime.timedelta(days=1):
            blocks.append([])
        blocks[-1].append(night)

    return [
        night.isoformat()
        for block in blocks
        if _block_satisfies_stay_rules(
            block,
            min_stay_length=min_stay_length,
            minimum_stays=minimum_stays,
            max_stay=valid_max_stay,
        )
        for night in block
    ]


def validate_scan_dates(
    *,
    start_date: datetime.date,
    end_date: datetime.date,
    min_stay_length: int,
    allowed_weekdays: Sequence[int] | None,
    today: datetime.date | None = None,
) -> None:
    """Reject date/day/stay combinations that cannot contain a future stay.

    This validates calendar feasibility, independently of provider availability.
    Call before creating or changing criteria, not for reads or status changes.
    """
    if end_date <= start_date:
        raise ValueError("Check-out must be after check-in")
    first = max(
        start_date,
        today or datetime.datetime.now(tz=datetime.timezone.utc).date(),
    )
    consecutive = 0
    night = first
    while night < end_date:
        consecutive = (
            consecutive + 1
            if allowed_weekdays is None or night.weekday() in allowed_weekdays
            else 0
        )
        if consecutive >= min_stay_length:
            return
        night += datetime.timedelta(days=1)
    raise ValueError(
        "The remaining dates and selected nights cannot contain the requested "
        "consecutive stay. Extend the dates, select more nights, or reduce the stay length."
    )


def matches_scan_filters(
    available_dates: list[str],
    *,
    campsite_type: str | None,
    is_electric: bool | None,
    is_accessible: bool | None = None,
    max_vehicle_length: int | None = None,
    booking_rules: Mapping[str, Any] | None = None,
    scan: UserScan,
) -> bool:
    """Check site preferences and optional provider booking rules."""
    normalized_rules = extract_booking_rules(booking_rules) or {}
    return (
        (not scan.preferred_types or campsite_type in scan.preferred_types)
        and (not scan.require_electric or is_electric is True)
        and (not scan.require_accessible or is_accessible is True)
        and (
            scan.min_rv_length is None
            or (
                max_vehicle_length is not None
                and max_vehicle_length >= scan.min_rv_length
            )
        )
        and bool(
            matching_available_dates(
                available_dates,
                min_stay_length=scan.min_stay_length or 1,
                allowed_weekdays=scan.allowed_weekdays,
                minimum_stays=normalized_rules.get("minimum_stays"),
                max_stay=normalized_rules.get("max_stay"),
            )
        )
    )


def matching_scan_results(
    scan: UserScan,
    *,
    tz: datetime.tzinfo | None = None,
    now: datetime.datetime | None = None,
) -> list[tuple[ScanResult, list[str]]]:
    """Return matching sites after expiring past nights and applying target dates."""
    targets = live_targets(scan)
    if not targets:
        return []
    current = eligibility.utc_now() if now is None else now
    checkout = (scan.end_date or targets[0].end_date).isoformat()
    grouped: dict[tuple[int, str, str], tuple[ScanResult, list[str]]] = {}
    for target in targets:
        if tz is not None:
            today_local = local_today(tz=tz, now=current)
        else:
            cg = target.__dict__.get("campground")
            today_local = local_today(
                latitude=cg.latitude if cg is not None else None,
                longitude=cg.longitude if cg is not None else None,
                now=current,
            )
        first_night = max(
            scan.start_date or target.start_date,
            today_local,
        ).isoformat()
        for result in target.scan_results:
            _, nights = grouped.setdefault(
                (target.provider_id, target.campground_id, result.campsite_id),
                (result, []),
            )
            nights.extend(
                night
                for night in result.available_dates
                if first_night <= night < checkout
            )
    matched: list[tuple[ScanResult, list[str]]] = []
    for result, nights in grouped.values():
        rules = extract_booking_rules(result.booking_rules) or {}
        if matches_scan_filters(
            nights,
            campsite_type=result.campsite_type,
            is_electric=result.is_electric,
            is_accessible=result.is_accessible,
            max_vehicle_length=result.max_vehicle_length,
            booking_rules=rules,
            scan=scan,
        ):
            matched.append(
                (
                    result,
                    matching_available_dates(
                        nights,
                        min_stay_length=scan.min_stay_length or 1,
                        allowed_weekdays=scan.allowed_weekdays,
                        minimum_stays=rules.get("minimum_stays"),
                        max_stay=rules.get("max_stay"),
                    ),
                )
            )
    return matched
