# Implementation Plan: Provider-Specific Booking Rules & Classification

**Branch**: `provider-booking-rules` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

## Summary

Enforce provider per-night `minimum_stays` and `max_stay` rules in the shared availability layer (`camply.db.availability`), persist normalized `booking_rules` JSON on `scan_results`, tag Florida State Parks' residency-dependent advance window without dropping resident openings, improve Florida explicit electrical hookup classification, and verify/harden UseDirect booking URLs for Fairfax County, Oregon Metro, and Northern Territory.

## Technical Context

- **Language / Runtime**: Python >=3.11 (primary dev/CI Python 3.15)
- **Persistence**: SQLAlchemy 2.x + Alembic (`scan_results.booking_rules` nullable JSON/JSONB)
- **Shared Filtering**: `src/camply/db/availability.py` (used by both API and worker alerts)
- **Providers**: `src/camply/providers/usedirect/` and `src/camply/providers/going_to_camp/`
- **Worker Persistence**: `src/camply/worker/engine/scanner.py`
- **Frontend**: **None** (no new residency UI required)
- **Testing**: `pytest` (unit + migration + provider tests with synthetic fixtures)

## Constitution Check

| Principle                              | Status | Notes                                                                                                                                      |
| -------------------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| I. Reliability & Precision             | PASS   | Prevents false-positive alerts for stays violating provider min/max stay rules without hiding valid resident openings.                     |
| II. Type Safety & Static Analysis      | PASS   | Strictly typed with `ty` and linted with `ruff`.                                                                                           |
| III. Modern Workflow & Automation      | PASS   | Verified via `task check`, `task lint`, and `pytest`.                                                                                      |
| IV. Monorepos & Separation of Concerns | PASS   | Normalization/matching lives in `camply.db`; provider rules stay inside `camply.providers.usedirect`; zero new `import-linter` exceptions. |
| V. Automated Verification              | PASS   | Dedicated unit tests for stay rules, FL residency/electric rules, URLs, and migration.                                                     |

## Project Structure (Files to Create / Modify)

### New Files

- `src/camply/db/migrations/versions/<rev>_add_scan_result_booking_rules.py` — reversible SQLite/PG migration adding `scan_results.booking_rules`
- `tests/db/test_availability_booking_rules.py` — `extract_booking_rules`, `minimum_stays`, `max_stay`, and legacy compatibility tests
- `tests/providers/test_usedirect_booking_rules.py` — FL residency window, FL electric classification, and Fairfax/Oregon Metro/NT deep link tests

### Modified Files

- `src/camply/db/models/scan_results.py` — add nullable `booking_rules` column
- `src/camply/db/availability.py` — add `extract_booking_rules`, enforce `minimum_stays` and `max_stay`
- `src/camply/worker/engine/scanner.py` — persist normalized `booking_rules` from `CampsiteDTO.metadata` onto `ScanResult`
- `src/camply/providers/usedirect/provider.py` — add `booking_window_notice()` hook and blank-ID guards in URL builders
- `src/camply/providers/usedirect/variations.py` — override `booking_window_notice()` on `FloridaStateParksProvider`
- `src/camply/providers/usedirect/models/api.py` — improve explicit electric classification (especially Florida) with strict negation precedence
- `tests/db/` migration head tests — update hardcoded Alembic head revision
- `docs/PLAN.md`, `docs/CHECKLIST.md` — mark completed

## Generated Artifacts

- [research.md](research.md)
- [data-model.md](data-model.md)
- [contracts/booking-rules.md](contracts/booking-rules.md)
- [quickstart.md](quickstart.md)

## Next Step

Run `/speckit-tasks` to generate `tasks.md`, or proceed directly to implementing on a clean branch off `origin/main`.
