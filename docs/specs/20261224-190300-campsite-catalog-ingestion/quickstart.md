# Quickstart Validation Guide: Campsite Catalog & Metadata Ingestion

**Feature**: [spec.md](spec.md)
**Data Model**: [data-model.md](data-model.md)
**Contracts**: [contracts/cli-and-tasks.md](contracts/cli-and-tasks.md)

## Prerequisites

- Python environment synced via `task backend:sync` (or `uv sync --all-extras`).
- Latest database migrations applied (`camply db migrate`).

## Validation Scenarios

### 1. Migration Upgrade / Downgrade Round-Trip

```bash
uv run pytest tests/db/test_campsite_catalog_migration.py -q
```

Expected: Upgrades cleanly from previous head to `campsites` + `campgrounds` columns on SQLite (and PostgreSQL in CI), downgrades cleanly without leftover tables/columns, and passes `PRAGMA foreign_key_check`.

### 2. Idempotent Upsert, Soft Deactivation, Failure Preservation, and Facet Rollup

```bash
uv run pytest tests/providers/test_campsite_catalog.py -q
```

Expected:

- Synthetic responses across all 4 provider families upsert cleanly with zero duplicates on repeat runs.
- Omitted sites in a complete response are marked `enabled = False` (not deleted).
- Upstream failures preserve existing rows and advance `campsites_attempted_at` without touching `campsites_synced_at`.
- Campground summary facets roll up verified site attributes without downgrading on failure.

### 3. Bounded Batching, CLI Command, and Startup Bootstrap

```bash
uv run pytest tests/cli/test_db_campsites.py tests/worker/test_campsite_catalog_task.py -q
```

Expected:

- `camply db campsites --provider-id <id> --limit N --json` processes at most `N` campgrounds and emits the documented summary JSON.
- Startup bootstrap runs only when `CAMPLY_BOOTSTRAP_CATALOG_ON_START=true` and `campgrounds` is empty; already-populated databases skip full bootstrap.

### 4. Repository Quality Gates

```bash
task check && task lint && task backend:test
```

Expected: `ty`, `ruff`, `lint-imports` (6 kept, 0 broken), and `pytest` all pass with zero frontend or visual snapshot changes.
