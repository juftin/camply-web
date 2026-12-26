# Feature Specification: Provider-Specific Booking Rules & Classification

**Feature Branch**: `provider-booking-rules`

**Created**: 2026-12-25

**Status**: Draft

**Input**: User description: "Provider-Specific Booking Rules & Classification"

## Scope & Context

Camply already collects several provider-specific booking constraints inside `CampsiteDTO.metadata` (such as GoingToCamp `max_stay` and UseDirect per-night `minimum_stays`), but the shared worker poller currently evaluates only user-configured filters (`min_consecutive_nights`, `allowed_weekdays`, equipment/ADA/electric). This feature enforces verified provider booking restrictions in shared stay matching and alert generation, improves Florida electrical hookup classification where explicit upstream signals exist, and verifies/updates facility deep links for Fairfax County, Oregon Metro, and Northern Territory.

**Out of Scope**

- **New residency user-profile setting UI**: No new frontend account preference or signup question is required in this phase; Florida's advance window is handled cleanly via documented metadata/restriction rules without silently dropping potentially bookable dates for eligible residents.
- **Permit/tour booking rules**: Wilderness permits and tours remain separate roadmap work.
- **Heuristic guessing of unknown amenities**: When upstream APIs omit explicit electrical hookup data, `is_electric` MUST remain `False` (unknown) rather than inferred from site name or park name.

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Enforce Provider Minimum & Maximum Stay Rules (Priority: P1)

As a camper monitoring GoingToCamp or UseDirect campgrounds, I want availability matches and alerts to exclude consecutive date windows that violate the provider's per-night minimum stay or maximum stay length, so I don't receive alerts for stays I cannot actually book online.

**Why this priority**: Receiving false-positive alerts for unbookable 1-night gaps on a 2-night-minimum weekend (or stays exceeding `maxStay`) directly hurts alert trust and wastes user time.

**Independent Test**: Run shared stay-matching/alert filtering on synthetic campsites carrying `minimum_stays` (per check-in date) and `max_stay` metadata, and confirm violating stays are excluded while valid stays pass through unchanged (and sites without restrictions remain unaffected).

**Acceptance Scenarios**:

1. **Given** a campsite has a per-night minimum stay of `3` on check-in date `2026-07-03` and only 2 consecutive nights (`2026-07-03`, `2026-07-04`) are open, **When** a user with `min_consecutive_nights = 2` is evaluated, **Then** that 2-night stay is NOT alerted as a bookable match.
2. **Given** the same campsite has 3 consecutive nights (`2026-07-03`–`2026-07-05`) open, **When** the user is evaluated, **Then** the stay IS eligible and included in results/alerts.
3. **Given** a campsite has `max_stay = 4` and a user requests `min_consecutive_nights = 5`, **When** a 5-night window is open, **Then** that site cannot satisfy a single 5-night booking and is excluded (while valid stays of up to 4 nights are preserved when the user's minimum allows them).
4. **Given** a campsite carries no `minimum_stays` or `max_stay` metadata (legacy snapshots or providers without those fields), **When** evaluated, **Then** existing user-filter matching behaves identically to today.

---

### User Story 2 - Surface Florida Residency Advance-Window Restrictions (Priority: P2)

As a camper searching or monitoring Florida State Parks, I want Camply to preserve accurate advance-booking-window restriction awareness (including Florida's residency-dependent window) without silently suppressing legitimate openings for eligible residents or falsely guaranteeing non-resident eligibility.

**Why this priority**: Florida State Parks allows Florida residents to book further in advance than non-residents; hiding those openings would break resident alerts, while ignoring the restriction surprises non-residents.

**Independent Test**: Evaluate Florida State Parks availability results whose check-in falls inside the resident-only advance window versus the general public window, and verify restriction metadata is preserved and surfaced cleanly without silently dropping valid resident openings.

**Acceptance Scenarios**:

1. **Given** a Florida State Parks target has availability inside the general public advance window, **When** processed by the provider and shared worker, **Then** no resident-only restriction warning is attached.
2. **Given** a Florida State Parks target has availability inside the resident-only advance window (beyond the non-resident cutoff), **When** processed by the provider and shared worker, **Then** the availability is preserved and tagged with structured booking-restriction metadata identifying the residency requirement.
3. **Given** another UseDirect provider (such as California or Virginia) is evaluated, **When** processed, **Then** Florida's residency rule is not applied to it.

---

### User Story 3 - Improve Florida Electrical Hookup Classification (Priority: P2)

As a camper filtering Florida State Parks by electric hookups, I want sites with explicit upstream electrical metadata to be classified accurately as `is_electric = True` even when the unit-type group name omits `"Electric"`, while leaving genuinely unknown sites as `False`.

**Why this priority**: Florida unit-type groups frequently omit hookup labels, causing false negatives for campers filtering by electric hookups.

**Independent Test**: Run UseDirect model translation against synthetic/recorded Florida payloads with explicit electrical hookup attributes/unit fields vs. sites with no explicit hookup indicator, and verify only explicitly electric sites become `is_electric = True`.

**Acceptance Scenarios**:

1. **Given** a Florida unit-type group name omits `"electric"` but an explicit upstream unit/slice field or attribute specifies electrical hookups, **When** translated to `CampsiteDTO`, **Then** `is_electric` is `True`.
2. **Given** a unit is explicitly marked non-electric / unpowered / no hookups, **When** translated, **Then** `is_electric` is `False` even if another label mentions electric.
3. **Given** neither the group name nor explicit upstream attributes indicate electricity (e.g., water/sewer only or absent), **When** translated, **Then** `is_electric` remains `False`.

---

### User Story 4 - Verify & Fix UseDirect Facility Deep Links (Priority: P3)

As a camper clicking through from Camply to Fairfax County, Oregon Metro, or Northern Territory parks, I want booking links to open the provider's verified facility/park page whenever hash routes are supported (and fall back cleanly to the verified booking root when not).

**Why this priority**: Direct facility links save campers manual searching on competitive release mornings; broken hash routes create worse UX than the booking root fallback.

**Independent Test**: Assert `get_rec_area_url()` and `get_campground_url()` for Fairfax County, Oregon Metro, and Northern Territory match the verified upstream route format and handle missing IDs gracefully.

**Acceptance Scenarios**:

1. **Given** a valid recreation area ID and campground ID for Fairfax County, Oregon Metro, or Northern Territory, **When** booking URLs are generated, **Then** each URL uses the verified portal route format (or documented booking-root fallback if the portal does not support direct hash routing).
2. **Given** missing or blank IDs, **When** booking URLs are generated, **Then** each provider returns its verified `booking_url` root without trailing malformed slashes or empty fragments.

---

### Edge Cases

- **Conflicting per-night minimums**: When a multi-night stay starts on date `D`, the provider minimum for check-in date `D` governs whether that stay is long enough; missing dates impose no minimum.
- **Invalid/non-positive rule values**: `max_stay <= 0`, `min_stay <= 0`, or non-integer values are treated as unset (`None`) rather than blocking all matches.
- **Legacy `scan_results` rows**: Existing persisted snapshots without booking-rule metadata continue matching under user filters without migration failures or crashes.
- **No false negatives on electric negation**: Strings such as `"Non-Electric"`, `"No Electric"`, `"Unelectrified"`, `"Unpowered"`, or `"No Hookups"` always yield `is_electric = False`.
- **Provider isolation**: Florida-specific residency and electric classification rules apply only to Florida State Parks and never leak into other UseDirect deployments or non-UseDirect providers.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: The shared stay-matching logic MUST enforce per-night `minimum_stays` (keyed by ISO check-in date) when present in campsite/result booking-rule metadata, rejecting stays shorter than the required minimum for their check-in date.
- **FR-002**: The shared stay-matching logic MUST enforce `max_stay` (whole nights, strictly positive) when present, excluding single consecutive stay candidates exceeding `max_stay`.
- **FR-003**: Stay-matching MUST remain backwards compatible when `minimum_stays` or `max_stay` are absent, null, or invalid.
- **FR-004**: Persisted scan results / alert evaluation MUST preserve booking-rule metadata required for consistent filtering between the API results view and worker notifications (SQLite and PostgreSQL compatible if a schema addition is needed).
- **FR-005**: Florida State Parks MUST preserve and tag residency-dependent advance-window metadata when availability falls inside the resident-only window (beyond the public non-resident cutoff), without dropping valid resident openings or affecting other providers.
- **FR-006**: UseDirect electrical classification for Florida MUST inspect verified explicit upstream electrical indicators when the group name omits hookups, keep explicit negations `False`, and leave unknown sites `False`.
- **FR-007**: `get_rec_area_url()` and `get_campground_url()` for Fairfax County, Oregon Metro, and Northern Territory MUST reflect verified portal URL behavior and gracefully return `booking_url` when IDs are empty.
- **FR-008**: All changes MUST be covered by deterministic unit tests using synthetic/recorded fixtures (no live network dependency in CI).

### Key Entities

- **BookingRules**: Normalized per-campsite booking constraints (`minimum_stays: dict[str, int]`, `max_stay: int | None`, `residency_window: str | None`) carried from provider metadata into shared stay matching.
- **Provider Variation (UseDirect)**: Regional variation definitions controlling booking URLs, residency advance-window metadata, and explicit electric classification rules.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: 0% of stays shorter than a site's check-in-date `minimum_stays` or longer than `max_stay` are alerted as qualifying matches when those rules are present.
- **SC-002**: 100% of legacy campsites/snapshots without booking-rule metadata continue matching identically to prior behavior.
- **SC-003**: Florida-specific residency and electric rules have 0 impact on the other 9 UseDirect providers or any non-UseDirect provider.
- **SC-004**: Fairfax County, Oregon Metro, and Northern Territory booking URLs are explicitly verified and locked down with unit tests.

## Assumptions

- GoingToCamp `maxStay` is already parsed into `CampsiteDTO.metadata["max_stay"]` in `src/camply/providers/going_to_camp/models/api.py`.
- UseDirect per-night minimum stays are already parsed into `CampsiteDTO.metadata["minimum_stays"]` in `src/camply/providers/usedirect/models/api.py`.
- No new user-facing residency toggle UI is introduced in this feature; residency windows are handled via structured metadata/annotation so neither resident nor non-resident campers lose visibility.
- Verified deep-link checks for Fairfax County, Oregon Metro, and Northern Territory will inspect existing recorded fixtures/codebase configuration; if live portals cannot be verified offline, the verified booking-root fallback is retained and explicitly documented.
