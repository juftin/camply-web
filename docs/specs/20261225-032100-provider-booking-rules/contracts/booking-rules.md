# Contracts: Provider-Specific Booking Rules & Classification

**Feature**: [spec.md](../spec.md)
**Date**: 2026-12-25

## 1. Shared Availability Contract (`src/camply/db/availability.py`)

```python
def extract_booking_rules(
    metadata: Mapping[str, Any] | None,
    *,
    residency_window: str | None = None,
) -> dict[str, Any] | None: ...

def matching_available_dates(
    dates: list[str],
    *,
    min_stay_length: int,
    allowed_weekdays: Sequence[int] | None = None,
    minimum_stays: Mapping[str, int] | None = None,
    max_stay: int | None = None,
) -> list[str]: ...

def matches_scan_filters(
    available_dates: list[str],
    *,
    campsite_type: str | None,
    is_electric: bool | None,
    is_accessible: bool | None = None,
    max_vehicle_length: int | None = None,
    booking_rules: Mapping[str, Any] | None = None,
    scan: UserScan,
) -> bool: ...
```

All new parameters default to `None` for backwards compatibility with legacy callers and snapshots.

## 2. UseDirect Provider Hooks (`src/camply/providers/usedirect/`)

- `UseDirectProvider.booking_window_notice(cls, check_in: date, *, today: date | None = None) -> str | None`
  - Default implementation returns `None`.
  - `FloridaStateParksProvider` returns `"fl_resident_only"` when `check_in` is strictly beyond the 10-month public window and within the 11-month Florida resident window; otherwise `None`.
- `UseDirectProvider.get_rec_area_url(cls, rec_area_id: str) -> str`
  - Returns `cls.booking_url` if `not cls.booking_path_params` or `not rec_area_id.strip()`.
- `UseDirectProvider.get_campground_url(cls, campground_id: str, *, rec_area_id: str | None = None) -> str`
  - Returns `cls.booking_url` if `not cls.booking_path_params`, `not rec_area_id`, or either stripped ID is blank.

## 3. Florida Electrical Hookup Classification

- Explicit positive indicators in group name or (for Florida) unit/label metadata: `"electric"`, `"(e"`, `"30 amp"`, `"50 amp"`, `"20 amp"`, `"30amp"`, `"50amp"`, `"e/w"`, `"w/e"`, `"w/e/s"`, `"full hookup"`.
- Explicit negation tokens ALWAYS override and return `False`: `"nonelectric"`, `"noelectric"`, `"unelectrified"`, `"unpowered"`, `"nohookups"`, `"tentonly"`.
- Missing/ambiguous data returns `False`.
