# Research: Provider-Specific Booking Rules & Classification

**Feature**: [spec.md](spec.md)
**Date**: 2026-12-25

## Decisions

### 1. Centralized Booking-Rule Evaluation in `camply.db.availability`

- **Decision**: Add optional keyword arguments `minimum_stays: dict[str, int] | None = None` and `max_stay: int | None = None` to `matching_available_dates()` and `matches_scan_filters()` in `src/camply/db/availability.py`, backed by a small `normalize_booking_rules()` helper (also reusable when persisting/reading `scan_results`).
- **Rationale**: Both the API results view and worker alert evaluation already share `camply.db.availability`. Keeping rule enforcement here guarantees zero drift between UI results and delivered notifications, and default `None` arguments keep every existing caller and legacy snapshot 100% backwards compatible.
- **Semantics**:
  - For each contiguous qualifying block `block` of dates, a valid stay starting on check-in date `d` of length `L` must satisfy:
    - `L >= max(min_stay_length, minimum_stays.get(d.isoformat(), 1))`
    - `max_stay is None or L <= max_stay`
  - For block filtering (returning qualifying nights), a block is retained if it contains at least one night `d` from which a qualifying stay exists within the block (when `max_stay` is set and the user's `min_stay_length > max_stay`, no stay can qualify; otherwise a block of length `>= required_min` always contains a valid stay of length `<= max_stay`).

### 2. Persisting Booking Rules on `ScanResult`

- **Decision**: Add a single nullable JSON column `booking_rules` (`JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite")`) on `scan_results` storing normalized keys only when present: `minimum_stays`, `max_stay`, and `residency_window`.
- **Rationale**: Keeps the schema small (one column instead of three), mirrors `site_metadata` / `permitted_equipment` JSON patterns, requires zero backfill for legacy rows (`NULL` = no provider restriction), and works identically on SQLite and PostgreSQL.

### 3. Florida Residency Advance Window

- **Decision**: Implement a provider-level hook `booking_window_notice(check_in: date, *, today: date | None = None) -> str | None` on `UseDirectProvider` (default `None`), overridden on `FloridaStateParksProvider`.
  - General public (non-resident) advance booking window for Florida State Parks: **10 months** (approx. 304 days).
  - Florida resident advance booking window: **11 months** (approx. 335 days).
  - When a Florida campsite has availability beyond the non-resident cutoff (10 months out) and within the resident window (11 months out), tag `booking_rules["residency_window"] = "fl_resident_only"` without dropping the availability so eligible residents keep receiving alerts.
- **Rationale**: Keeps other UseDirect deployments untouched (`None`), never drops valid resident openings, and avoids inventing an unrequested residency profile UI.

### 4. Florida Electrical Hookup Classification

- **Decision**: Add a small, pure helper `_is_electric_from_unit(group_lower, compact_group, *, extra_labels)` in `src/camply/providers/usedirect/models/api.py` (with an optional provider-scoped hook / field inspection for explicit `AllowWebBooking` / `UnitTypeGroupName` / `ShortName` / `Name` / `Attributes` electrical keywords when `group` omits hookups on Florida).
- **Guardrails**:
  - Explicit negation tokens (`nonelectric`, `noelectric`, `unelectrified`, `unpowered`, `nohookups`, `no electric`, `non-electric`) ALWAYS yield `False`.
  - Water/sewer alone never imply electricity.
  - Unknown sites remain `False`.
- **Rationale**: Eliminates false negatives where Florida places `"Electric"` / `"30A"` / `"50A"` / `"E/W"` in explicit attributes or slice/unit labels rather than `UnitTypesGroupName`, without heuristic guessing.

### 5. UseDirect Facility Deep Links (Fairfax, Oregon Metro, Northern Territory)

- **Decision**: Keep `booking_path_params = False` (verified booking-root fallback) for `FairfaxCountyParksProvider`, `OregonMetroProvider`, and `NorthernTerritoryProvider` unless recorded fixtures confirm hash-route support, and tighten `UseDirectProvider.get_rec_area_url()` / `get_campground_url()` to guard blank/whitespace IDs so no malformed trailing slashes or `#!park/` fragments are ever produced.
- **Rationale**: No live network calls are run in CI/offline specs; returning the verified `booking_url` root cleanly when hash-route support isn't verified matches the spec's explicit fallback rule (`US4/AC1`, `US4/AC2`).
