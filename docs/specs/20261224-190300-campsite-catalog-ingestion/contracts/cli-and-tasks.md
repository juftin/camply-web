# Interface Contracts: Campsite Catalog & Metadata Ingestion

**Feature**: [spec.md](../spec.md)
**Date**: 2026-12-24

## 1. CLI Contract: `camply db campsites`

Added to `src/camply/cli/db.py` (base dependencies only).

```text
camply db campsites [--provider-id ID|NAME|all] [--provider NAME|ID|all] [--limit N] [--force] [--json]
```

| Option          | Default | Behavior                                                           |
| --------------- | ------- | ------------------------------------------------------------------ |
| `--provider-id` | `"all"` | Numeric provider ID, canonical name, class name, or `"all"`        |
| `--provider`    | `None`  | Alias matching `camply db metadata`                                |
| `--limit`       | `25`    | Maximum number of campgrounds to ingest in this run (`>= 1`)       |
| `--force`       | `False` | Ignore refresh/retry timestamps and re-ingest eligible campgrounds |
| `--json`        | `False` | Emit machine-readable JSON summary to stdout                       |

**JSON Output Shape**:

```json
{
  "status": "success",
  "providers_processed": 1,
  "campgrounds_processed": 25,
  "campgrounds_succeeded": 24,
  "campgrounds_failed": 1,
  "campsites_upserted": 812,
  "campsites_deactivated": 3,
  "has_more": true
}
```

## 2. Shared Async Service Contract

Module: `src/camply/providers/campsite_catalog.py`

- `due_campgrounds(provider_id: int | None, *, limit: int, refresh_days: int, retry_hours: int, force: bool = False) -> list[Campground]`
- `ingest_campground_campsites(provider: BaseProvider, campground_id: str, *, now: datetime | None = None) -> CampgroundIngestionResult`
- `ingest_provider_campsites(provider: BaseProvider, *, limit: int = 25, refresh_days: int = 28, retry_hours: int = 24, force: bool = False) -> CatalogIngestionSummary`
- `catalog_is_empty() -> bool` — returns `True` when `campgrounds` has zero rows (used by optional startup bootstrap).

## 3. Worker Task Contract (Distributed Mode)

Module: `src/camply/worker/tasks/ingestion.py`

- Task name: `catalog.ingest_campsites`
- Args/kwargs: `provider_id: int`, `limit: int | None = None`
- `ignore_result=True`, honors shared provider cooldown/pacing.
- On `status == "success"` and `has_more == True`, schedules a continuation with `countdown=1` (matching `catalog.enrich_provider`).
- After a successful `catalog.sync_provider`, check for due campgrounds before dispatching the first batch. Standalone checks the same eligibility before starting its local batch loop.

## 4. Configuration Environment Variables

| Variable                               | Default | Purpose                                                                                          |
| -------------------------------------- | ------- | ------------------------------------------------------------------------------------------------ |
| `CAMPLY_CAMPSITE_CATALOG_BATCH_SIZE`   | `25`    | Campgrounds ingested per bounded pass                                                            |
| `CAMPLY_CAMPSITE_CATALOG_REFRESH_DAYS` | `28`    | Days before a successfully synced campground is due again                                        |
| `CAMPLY_CAMPSITE_CATALOG_RETRY_HOURS`  | `24`    | Hours before a failed campground is retried                                                      |
| `CAMPLY_BOOTSTRAP_CATALOG_ON_START`    | `false` | When `true`, worker/standalone triggers non-blocking initial ingestion if `campgrounds` is empty |

## 5. Frontend Contract

- **No changes** to any frontend routes, API endpoints, OpenAPI schema, or UI components.
