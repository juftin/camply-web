# Research: Campsite Catalog & Metadata Ingestion

**Feature**: [spec.md](spec.md)
**Date**: 2026-12-24

## Decisions

### 1. Schema Design & Primary Key

- **Decision**: Add a `campsites` table keyed by composite primary key `(provider_id, campground_id, campsite_id)` with a composite foreign key `(campground_id, provider_id) -> campgrounds(id, provider_id)` (`ON DELETE CASCADE`) and a boolean `enabled` flag for soft deactivation.
- **Rationale**: Matches `campgrounds(id, provider_id)` and `recreation_areas(id, provider_id)` conventions already used across `src/camply/db/models/`. Avoids surrogate UUIDs for naturally keyed provider catalog records and makes idempotent upserts straightforward on both SQLite and PostgreSQL.
- **Alternatives considered**:
  - UUID primary key with unique constraint: adds an extra index and indirection with no benefit for catalog records not referenced by external user URLs.
  - Hard-deleting missing sites: risks losing metadata during transient upstream omissions or partial responses.

### 2. Ingestion Tracking on `campgrounds`

- **Decision**: Add two nullable UTC timestamp columns on `campgrounds`: `campsites_attempted_at` and `campsites_synced_at` (mirroring `details_attempted_at` used by destination enrichment).
- **Rationale**: Keeps candidate selection queries simple and indexed without scanning `campsites`:
  - Never-attempted campgrounds (`campsites_attempted_at IS NULL`) are selected first.
  - Oldest-attempted campgrounds (`ORDER BY campsites_attempted_at ASC`) follow once their cooldown/refresh interval has elapsed.
  - Failed attempts advance `campsites_attempted_at` only (preserving `campsites_synced_at` and existing `campsites` rows), so failing campgrounds yield to remaining unattempted campgrounds.
- **Alternatives considered**:
  - Computing staleness via `MAX(campsites.updated_at)`: cannot represent campgrounds with 0 sites or distinguish failed attempts from never-attempted campgrounds.

### 3. Reusing Existing Provider Site-Catalog API

- **Decision**: Reuse `BaseProvider.list_campsites(park_id)` across all 26 registered providers without introducing provider-specific ingestion adapters.
- **Rationale**: All 4 provider families (`RecreationGovProvider`, `UseDirectProvider` × 10, `GoingToCampProvider` × 14, `ReserveAmericaProvider`) already implement date-independent `list_campsites(park_id)` returning standardized `CampsiteDTO` entries.
- **Alternatives considered**:
  - Re-parsing bulk ZIPs/catalogs per provider family: duplicates parsing logic already tested by metadata cassettes and leaves non-bulk providers uncovered.

### 4. Bounded Batching, Cooldowns, and Dual-Runtime Execution

- **Decision**: Put shared async ingestion logic in `src/camply/providers/campsite_catalog.py` (base dependencies only, respecting `import-linter` boundaries), expose a thin Celery task `catalog.ingest_campsites` in `src/camply/worker/tasks/ingestion.py`, and integrate the same helper into `camply.worker.engine.catalog` / standalone scheduler and `camply db campsites`.
- **Rationale**: Matches the existing `src/camply/providers/enrichment.py` pattern and keeps `camply.providers` free of optional server/distributed/PostgreSQL/Sentry dependencies (Constitution Principle IV).
- **Defaults**:
  - Batch size: `CAMPLY_CAMPSITE_CATALOG_BATCH_SIZE` = `25` campgrounds per pass
  - Refresh interval: `CAMPLY_CAMPSITE_CATALOG_REFRESH_DAYS` = `28` days (matches destination details cache)
  - Failure retry backoff: `CAMPLY_CAMPSITE_CATALOG_RETRY_HOURS` = `24` hours

### 5. Initial-Ingestion Bootstrap

- **Decision**:
  1. Provide explicit CLI command `camply db campsites` (supporting `--provider-id` / `--provider`, `--limit`, `--force`, and `--json`).
  2. Add optional non-blocking startup bootstrap controlled by `CAMPLY_BOOTSTRAP_CATALOG_ON_START` (default `false`): when enabled on worker/standalone startup and `campgrounds` has 0 rows (or no provider has been synced yet), dispatch a single initial catalog sync + bounded campsite ingestion pass without blocking server readiness or availability polling.
- **Rationale**: Defaulting startup bootstrap to `false` avoids surprising existing deployments or test suites while giving fresh self-hosted deployments a single opt-in flag (alongside the explicit CLI command).

### 6. No Frontend / UI Changes

- **Decision**: Zero changes under `src/frontend/`. Campground summary rollups (`campsite_types`, `has_electric`, `ada_accessible`, `max_rv_length`) remain server-side data updates compatible with existing Explore filters.
- **Rationale**: Explicitly required by the user ("Don't add campsite selection in the UI though.") and guarantees zero visual snapshot churn.
