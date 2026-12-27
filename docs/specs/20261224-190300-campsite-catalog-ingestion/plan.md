# Implementation Plan: Campsite Catalog & Metadata Ingestion

**Branch**: `campsite-catalog-ingestion` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

## Summary

Add a persistent `campsites` database table (SQLite + PostgreSQL), bounded incremental ingestion reusing `BaseProvider.list_campsites()` across all 26 providers, verified campground-level facet rollups, an explicit `camply db campsites` CLI command, and an opt-in non-blocking startup bootstrap for empty databases. **Explicitly excludes any frontend/UI campsite selection changes.**

## Technical Context

- **Language / Runtime**: Python >=3.11 (primary dev/CI Python 3.15, compatibility verified on 3.11)
- **Persistence**: SQLAlchemy 2.x async ORM + Alembic migrations (SQLite base, PostgreSQL `postgres` extra)
- **Providers**: Existing `BaseProvider.list_campsites(park_id) -> list[CampsiteDTO]` across all 26 registered providers
- **Worker / Scheduling**: Shared async service in `src/camply/providers/campsite_catalog.py`, thin Celery task `catalog.ingest_campsites` in distributed mode, local loop integration in standalone mode
- **CLI**: New `camply db campsites` subcommand in `src/camply/cli/db.py` (base dependencies only)
- **Frontend**: **None** (0 files changed under `src/frontend/`)
- **Testing**: `pytest` (unit, migration, CLI, worker, and synthetic/recorded multi-provider tests)

## Constitution Check

| Principle                              | Status | Notes                                                                                                                                                                       |
| -------------------------------------- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| I. Reliability & Precision             | PASS   | Failed upstream requests preserve 100% of existing campsite rows and verified campground facets; startup bootstrap is non-blocking.                                         |
| II. Type Safety & Static Analysis      | PASS   | Strictly typed with `ty` and linted with `ruff`.                                                                                                                            |
| III. Modern Workflow & Automation      | PASS   | All verification runs through `task check`, `task lint`, and `task test`.                                                                                                   |
| IV. Monorepos & Separation of Concerns | PASS   | Ingestion core lives in `camply.providers` (base dependencies only); Celery wrapper stays in `camply.worker`; `lint-imports` boundaries preserved with zero new exceptions. |
| V. Automated Verification              | PASS   | Dedicated unit, migration, CLI, worker, and multi-provider tests using synthetic/recorded data.                                                                             |

## Project Structure (Files to Create / Modify)

### New Files

- `src/camply/db/models/campsites.py` — `Campsite` SQLAlchemy model
- `src/camply/db/migrations/versions/<rev>_add_campsites_catalog.py` — SQLite + PostgreSQL migration + `campgrounds` timestamp columns + indexes
- `src/camply/providers/campsite_catalog.py` — shared bounded async ingestion, candidate selection, soft deactivation, facet rollup, and `catalog_is_empty()`
- `tests/db/test_campsite_catalog_migration.py` — upgrade/downgrade/FK/constraint checks
- `tests/providers/test_campsite_catalog.py` — upsert, soft deactivation, failure preservation, backoff, batch limits, facet rollup, multi-provider tests
- `tests/cli/test_db_campsites.py` — `camply db campsites` CLI & JSON output tests
- `tests/worker/test_campsite_catalog_task.py` — Celery task continuation & startup bootstrap tests

### Modified Files

- `src/camply/db/models/__init__.py` — export `Campsite`
- `src/camply/db/models/campgrounds.py` — add `campsites_attempted_at`, `campsites_synced_at`, and `ix_campgrounds_campsites_due`
- `src/camply/worker/config.py` — add batch size, refresh days, retry hours, and `bootstrap_catalog_on_start` settings
- `src/camply/worker/engine/catalog.py` — integrate shared campsite ingestion call after catalog sync (respecting optional continuation handoff)
- `src/camply/worker/tasks/ingestion.py` — add `catalog.ingest_campsites` Celery task with continuation
- `src/camply/worker/celery_app.py` — optional non-blocking startup bootstrap when `bootstrap_catalog_on_start=True` and catalog is empty
- `src/camply/cli/db.py` — add `camply db campsites` subcommand
- `tests/db/` migration head tests — update hardcoded Alembic head revision
- `docs/PLAN.md`, `docs/CHECKLIST.md`, `docs/operations/CONFIGURATION.md` — document settings and mark completed

## Generated Artifacts

- [research.md](research.md)
- [data-model.md](data-model.md)
- [contracts/cli-and-tasks.md](contracts/cli-and-tasks.md)
- [quickstart.md](quickstart.md)

## Next Step

Run `/speckit-tasks` to generate a dependency-ordered `tasks.md`, or proceed directly to implementing this plan on a clean branch off `origin/main`.
