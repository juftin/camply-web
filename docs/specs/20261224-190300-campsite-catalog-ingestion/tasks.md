# Tasks: Campsite Catalog & Metadata Ingestion

**Input**: Design documents from `docs/specs/20261224-190300-campsite-catalog-ingestion/`
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/cli-and-tasks.md](contracts/cli-and-tasks.md)

**Note**: Per the user's explicit requirement, **no frontend/UI campsite selection tasks** are included.

## Phase 1: Setup

- [x] T001 Fetch `origin/main` and create a clean feature branch `campsite-catalog-ingestion` for implementation

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database model, `campgrounds` tracking columns, and SQLite/PostgreSQL Alembic migration required by all user stories.

- [x] T002 [P] Create `Campsite` SQLAlchemy model in `src/camply/db/models/campsites.py` with PK `(provider_id, campground_id, campsite_id)`, `ForeignKeyConstraint(["campground_id", "provider_id"], ["campgrounds.id", "campgrounds.provider_id"], ondelete="CASCADE")`, `name` (`String(255)`, `default=""`, `server_default=""`), `campsite_type` (`String(32)`, nullable), `capacity` (`Integer`, nullable, `ck_campsite_capacity: capacity IS NULL OR capacity >= 0`), `is_electric` (`Boolean`, `default=False`, `server_default=false()`), `is_accessible` (`Boolean`, `default=False`, `server_default=false()`), `permitted_equipment` (`JSONB().with_variant(JSON(), "sqlite")`, nullable), `max_vehicle_length` (`Integer`, nullable, `ck_campsite_max_vehicle_length: max_vehicle_length IS NULL OR max_vehicle_length > 0`), `enabled` (`Boolean`, `default=True`, `server_default=true()`), `site_metadata` (`JSONB().with_variant(JSON(), "sqlite")`, `none_as_null=True`, nullable), `created_at`/`updated_at` UTC timestamps, and index `ix_campsites_campground_enabled` on `(provider_id, campground_id, enabled)`
- [x] T003 [P] Add nullable UTC timestamp columns `campsites_attempted_at` and `campsites_synced_at` and index `ix_campgrounds_campsites_due` on `(provider_id, enabled, reservable, campsites_attempted_at)` to `src/camply/db/models/campgrounds.py`
- [x] T004 Export `Campsite` in `src/camply/db/models/__init__.py`
- [x] T005 Create reversible SQLite + PostgreSQL Alembic migration in `src/camply/db/migrations/versions/<rev>_add_campsites_catalog.py` using `op.batch_alter_table("campgrounds")` for the new columns/index and creating/dropping `campsites`
- [x] T006 Update hardcoded Alembic head assertions in `tests/db/test_ntfy_migration.py`, `tests/db/test_standalone_database.py`, and `tests/db/test_user_session_migration.py` to match the new head revision
- [x] T007 [P] Add migration upgrade/downgrade/FK/constraint verification tests in `tests/db/test_campsite_catalog_migration.py`

**Checkpoint**: Database schema migrates cleanly up and down on SQLite (and is PostgreSQL-compatible).

---

## Phase 3: User Story 1 - Persist Individual Campsite Catalog Records (Priority: P1) 🎯 MVP

**Goal**: Persist individual campsite records from `BaseProvider.list_campsites()` idempotently, soft-deactivate sites omitted from complete responses, and preserve existing data on failure.

**Independent Test**: Run `ingest_campground_campsites()` with synthetic provider data and confirm upsert, idempotency, soft deactivation, constraint normalization, and failure preservation.

- [x] T008 [US1] Implement `CampgroundIngestionResult` and `ingest_campground_campsites(provider, campground_id, *, now=None)` in `src/camply/providers/campsite_catalog.py` reusing `BaseProvider.list_campsites()`, normalizing empty names to `""`, non-positive `max_vehicle_length` and negative `capacity` to `None`, upserting by `(provider_id, campground_id, campsite_id)`, soft-deactivating omitted active rows (`enabled = False`), advancing `campsites_attempted_at` on both success and failure, and advancing `campsites_synced_at` only on success while keeping existing rows intact on error
- [x] T009 [P] [US1] Add unit tests in `tests/providers/test_campsite_catalog.py` covering initial ingestion across representative providers, idempotent re-ingestion, metadata updates, soft deactivation on complete responses, unnamed/missing optional fields, invalid numeric normalization, and failure preservation

---

## Phase 4: User Story 2 - Bounded, Polite Background Ingestion Across All 26 Providers (Priority: P2)

**Goal**: Process campgrounds incrementally in bounded batches respecting provider pacing/cooldowns across distributed and standalone runtimes.

**Independent Test**: Seed more campgrounds than one batch limit (never-attempted, stale, failed, fresh, disabled) and verify candidate ordering, batch cap, failure backoff, and Celery continuation dispatch.

- [x] T010 [P] [US2] Add `campsite_catalog_batch_size` (`default=25`), `campsite_catalog_refresh_days` (`default=28`), `campsite_catalog_retry_hours` (`default=24`), and `bootstrap_catalog_on_start` (`default=False`) settings to `src/camply/worker/config.py`
- [x] T011 [US2] Implement `due_campgrounds(...)` and `ingest_provider_campsites(...)` in `src/camply/providers/campsite_catalog.py` selecting enabled/reservable campgrounds ordered by never-attempted first then oldest `campsites_attempted_at`, honoring `refresh_days`, `retry_hours`, `force`, and returning `CatalogIngestionSummary` with `has_more`
- [x] T012 [US2] Add `catalog.ingest_campsites` Celery task (with `ignore_result=True` and `countdown=1` continuation when `has_more=True`) in `src/camply/worker/tasks/ingestion.py` and integrate optional bounded campsite ingestion handoff in `src/camply/worker/engine/catalog.py`
- [x] T013 [P] [US2] Add bounded batching, ordering, retry backoff, disabled-campground exclusion, and `force` tests to `tests/providers/test_campsite_catalog.py`
- [x] T014 [P] [US2] Add Celery task and continuation dispatch tests in `tests/worker/test_campsite_catalog_task.py`

---

## Phase 5: User Story 3 - Explicit & Startup Initial-Ingestion Bootstrap (Priority: P2)

**Goal**: Provide `camply db campsites` CLI command and optional non-blocking startup bootstrap for empty catalogs.

**Independent Test**: Execute `camply db campsites --provider-id <id> --limit N --json` and verify bounded execution + JSON output; verify startup bootstrap fires only when enabled and `campgrounds` is empty.

- [x] T015 [US3] Implement `catalog_is_empty()` helper in `src/camply/providers/campsite_catalog.py`
- [x] T016 [US3] Add `camply db campsites` subcommand (`--provider-id`, `--provider`, `--limit`, `--force`, `--json`) to `src/camply/cli/db.py` reusing `_resolve_metadata_provider_ids` and emitting the documented JSON summary
- [x] T017 [US3] Wire optional non-blocking startup bootstrap (guarded by `worker_config.bootstrap_catalog_on_start` and `catalog_is_empty()`) in `src/camply/worker/celery_app.py` (without blocking readiness or availability polling)
- [x] T018 [P] [US3] Add CLI tests for `camply db campsites` (provider resolution, `--limit`, `--force`, `--json`) in `tests/cli/test_db_campsites.py`
- [x] T019 [P] [US3] Add startup bootstrap tests (enabled + empty triggers once, enabled + populated skips, disabled skips) in `tests/worker/test_campsite_catalog_task.py`

---

## Phase 6: User Story 4 - Roll Up Verified Site-Level Facets to Campgrounds (Priority: P3)

**Goal**: Update campground summary facets (`campsite_types`, `has_electric`, `ada_accessible`, `max_rv_length`) from verified active ingested campsites without downgrading on empty/failed runs.

**Independent Test**: Ingest sites with verified electric, accessibility, site types, and vehicle lengths and confirm campground summary fields reflect them while failures leave existing values untouched.

- [x] T020 [US4] Add verified-facet rollup update inside `ingest_campground_campsites()` in `src/camply/providers/campsite_catalog.py` (union `campsite_types`, OR `has_electric` and `ada_accessible`, max `max_rv_length`, never downgrading on empty/failed responses)
- [x] T021 [P] [US4] Add facet rollup and non-downgrade regression tests in `tests/providers/test_campsite_catalog.py`

---

## Phase 7: Polish & Verification

- [x] T022 [P] Document `CAMPLY_CAMPSITE_CATALOG_BATCH_SIZE`, `CAMPLY_CAMPSITE_CATALOG_REFRESH_DAYS`, `CAMPLY_CAMPSITE_CATALOG_RETRY_HOURS`, and `CAMPLY_BOOTSTRAP_CATALOG_ON_START` in `docs/operations/CONFIGURATION.md`
- [x] T023 [P] Check off **Campsite Catalog & Metadata Ingestion** in `docs/PLAN.md` and add a completed entry in `docs/CHECKLIST.md`
- [x] T024 Run `task fix && task check && task lint && task backend:test` and confirm zero `src/frontend/` modifications and all `lint-imports` contracts kept

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phase 3 (US1 / MVP)**
- After **US1**: **US2**, **US3** (uses `due_campgrounds`/`ingest_provider_campsites` from US2), and **US4** (extends `ingest_campground_campsites` from US1) can proceed in sequence or parallel across independent files.
- **Phase 7 (Polish)** runs last after all desired stories pass.

## Implementation Strategy

- **MVP First**: Complete Phases 1–3 (`T001`–`T009`) first for a working, tested `campsites` schema and idempotent per-campground ingestion.
- **Full Feature**: Continue through Phases 4–7 (`T010`–`T024`) to ship bounded background ingestion, CLI command, opt-in startup bootstrap, facet rollups, docs, and full CI-parity verification.

## Phase 8: Convergence

- [x] T025 Dispatch bounded `catalog.ingest_campsites` automatically after successful `catalog.sync_provider` in `src/camply/worker/tasks/ingestion.py` (and integrate the same bounded pass in `src/camply/worker/runtime.py` standalone loop) with regression tests in `tests/worker/test_campsite_catalog_task.py` per FR-007, FR-008, US2/AC5, plan: dual-runtime scheduling (partial)
- [x] T026 Wire optional non-blocking `bootstrap_catalog_on_start` check into the standalone runtime startup path in `src/camply/worker/runtime.py` (matching Celery `worker_ready` behavior in `src/camply/worker/celery_app.py`) with a regression test per FR-010, US3/AC2, US3/AC3 (partial)
- [x] T027 Add a registry coverage test in `tests/providers/test_campsite_catalog.py` verifying all 26 registered providers in `PROVIDERS` override `BaseProvider.list_campsites` cleanly per FR-003, SC-001 (partial)
