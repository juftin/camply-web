# Tasks: Provider-Specific Booking Rules & Classification

**Input**: Design documents from `docs/specs/20261225-032100-provider-booking-rules/`
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/booking-rules.md](contracts/booking-rules.md)

## Phase 1: Setup

- [x] T001 Fetch `origin/main` and create a clean feature branch `provider-booking-rules` for implementation

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Persist normalized `booking_rules` JSON on `scan_results` so both API results and worker alerts share provider restrictions.

- [x] T002 Add nullable `booking_rules` column (`JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite")`) to `ScanResult` in `src/camply/db/models/scan_results.py`
- [x] T003 Create reversible SQLite + PostgreSQL Alembic migration adding/dropping `scan_results.booking_rules` in `src/camply/db/migrations/versions/<rev>_add_scan_result_booking_rules.py`
- [x] T004 Update hardcoded Alembic head/count assertions in `tests/db/test_migration.py`, `tests/db/test_ntfy_migration.py`, `tests/db/test_standalone_database.py`, and `tests/db/test_user_session_migration.py`

**Checkpoint**: Database schema migrates cleanly up and down on SQLite and PostgreSQL.

---

## Phase 3: User Story 1 - Enforce Provider Minimum & Maximum Stay Rules (Priority: P1) 🎯 MVP

**Goal**: Enforce per-night `minimum_stays` and `max_stay` in shared stay matching and alert evaluation while keeping legacy `NULL` rows backwards compatible.

**Independent Test**: Run `tests/db/test_availability_booking_rules.py` confirming violating stays are excluded, valid stays pass, and `None`/invalid rules behave identically to today.

- [x] T005 [US1] Add `extract_booking_rules(metadata, *, residency_window=None)` and optional `minimum_stays` / `max_stay` enforcement to `matching_available_dates()`, `matches_scan_filters()`, and `matching_scan_results()` in `src/camply/db/availability.py`
- [x] T006 [US1] Persist normalized `booking_rules` from `CampsiteDTO.metadata` onto `ScanResult` in `src/camply/worker/engine/scanner.py`
- [x] T007 [P] [US1] Add unit tests for `extract_booking_rules`, per-night `minimum_stays`, `max_stay`, invalid/non-positive values, and legacy `None` compatibility in `tests/db/test_availability_booking_rules.py`

---

## Phase 4: User Story 2 - Florida Residency Advance-Window Restrictions (Priority: P2)

**Goal**: Tag Florida State Parks availability inside the 10–11 month resident-only advance window with `"fl_resident_only"` without dropping valid resident openings or affecting other providers.

**Independent Test**: Verify `FloridaStateParksProvider.booking_window_notice()` tags only dates inside the 10–11 month window and other UseDirect providers return `None`.

- [x] T008 [US2] Add `booking_window_notice(cls, check_in, *, today=None) -> str | None` hook (default `None`) on `UseDirectProvider` in `src/camply/providers/usedirect/provider.py`
- [x] T009 [US2] Override `booking_window_notice()` on `FloridaStateParksProvider` in `src/camply/providers/usedirect/variations.py` returning `"fl_resident_only"` for dates beyond 10 months and within 11 months
- [x] T010 [US2] Attach `residency_window` metadata in `src/camply/providers/usedirect/provider.py` when `booking_window_notice()` returns a tag for any available date

---

## Phase 5: User Story 3 - Florida Electrical Hookup Classification (Priority: P2)

**Goal**: Accurately classify Florida sites as `is_electric=True` from explicit upstream attributes/labels while preserving strict negation precedence and keeping unknown sites `False`.

**Independent Test**: Translate synthetic Florida payloads with explicit electric indicators, negations, and water/sewer-only attributes and assert exact `is_electric` results.

- [x] T011 [US3] Extract `_is_electric_from_unit()` helper in `src/camply/providers/usedirect/models/api.py` checking explicit electrical indicators (`electric`, `(e`, `20/30/50 amp`, `e/w`, `w/e`, `w/e/s`, `full hookup`) with strict negation override (`nonelectric`, `noelectric`, `unelectrified`, `unpowered`, `nohookups`, `tentonly`)
- [x] T012 [P] [US3] Add Florida residency window and electric classification tests in `tests/providers/test_usedirect_booking_rules.py`

---

## Phase 6: User Story 4 - Verify & Harden UseDirect Facility Deep Links (Priority: P3)

**Goal**: Ensure Fairfax County, Oregon Metro, and Northern Territory return clean verified `booking_url` values with no malformed slashes or empty `#!park/` fragments.

**Independent Test**: Assert `get_rec_area_url()` and `get_campground_url()` handle valid, empty, and whitespace-only IDs across Fairfax County, Oregon Metro, and Northern Territory.

- [x] T013 [US4] Harden `UseDirectProvider.get_rec_area_url()` and `get_campground_url()` in `src/camply/providers/usedirect/provider.py` to strip/reject blank IDs and return `cls.booking_url` cleanly
- [x] T014 [P] [US4] Add deep-link regression tests for Fairfax County, Oregon Metro, and Northern Territory (valid, missing, and whitespace IDs) in `tests/providers/test_usedirect_booking_rules.py`

---

## Phase 7: Polish & Verification

- [x] T015 [P] Check off **Provider-Specific Booking Rules & Classification** in `docs/PLAN.md` and add a completed entry in `docs/CHECKLIST.md`
- [x] T016 Run `task fix && task check && task lint` and targeted `pytest` suites (`test_availability_booking_rules.py`, `test_usedirect_booking_rules.py`, `test_migration.py`, `test_engine.py`, and existing UseDirect tests)

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phase 3 (US1 / MVP)**
- After **Phase 2**: **US2**, **US3**, and **US4** can be implemented cleanly in parallel across `usedirect/`.
- **Phase 7 (Polish)** runs last.

## Phase 8: Convergence

- [x] T017 Pass `extra_labels=(self.Name or "", self.ShortName or "")` when calling `_is_electric_from_unit()` in `src/camply/providers/usedirect/models/api.py` (scoped to explicit electrical tokens with strict negation precedence) and add a `to_dto()` regression test in `tests/providers/test_usedirect_booking_rules.py` per FR-006, US3/AC1 (partial)
- [x] T018 Add a regression test verifying `ScanResult.booking_rules` persistence/forwarding through `matching_scan_results()` in `tests/db/test_availability_booking_rules.py` per FR-004, SC-001 (partial)
