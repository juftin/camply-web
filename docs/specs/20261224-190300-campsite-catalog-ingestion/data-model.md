# Data Model: Campsite Catalog & Metadata Ingestion

**Feature**: [spec.md](spec.md)
**Date**: 2026-12-24

## New Table: `campsites`

Model file: `src/camply/db/models/campsites.py` (exported in `src/camply/db/models/__init__.py`).

| Column                | Type (PG / SQLite) | Nullable | Default | Constraints / Notes                                                           |
| --------------------- | ------------------ | -------- | ------- | ----------------------------------------------------------------------------- |
| `provider_id`         | `Integer`          | No       | —       | PK (part 1), FK via composite key to `campgrounds.provider_id`                |
| `campground_id`       | `String(128)`      | No       | —       | PK (part 2), FK via composite key to `campgrounds.id`                         |
| `campsite_id`         | `String(128)`      | No       | —       | PK (part 3), provider-scoped site identifier                                  |
| `name`                | `String(255)`      | No       | `""`    | Provider-supplied display label (`server_default=""`)                         |
| `campsite_type`       | `String(32)`       | Yes      | `None`  | Standardized `CampsiteType` value (`TENT`, `RV`, `CABIN`, `OTHER`)            |
| `capacity`            | `Integer`          | Yes      | `None`  | Normalized: `>= 0` or `NULL` (`CheckConstraint`)                              |
| `is_electric`         | `Boolean`          | No       | `False` | `server_default=false()`                                                      |
| `is_accessible`       | `Boolean`          | No       | `False` | `server_default=false()`                                                      |
| `permitted_equipment` | `JSONB` / `JSON`   | Yes      | `None`  | Normalized list of equipment strings                                          |
| `max_vehicle_length`  | `Integer`          | Yes      | `None`  | Whole feet; `NULL` or `> 0` (`CheckConstraint`)                               |
| `enabled`             | `Boolean`          | No       | `True`  | `server_default=true()`; soft-deactivation flag                               |
| `site_metadata`       | `JSONB` / `JSON`   | Yes      | `None`  | Raw provider metadata dict (`CampsiteDTO.metadata`, `none_as_null=True`)      |
| `created_at`          | `DateTime`         | No       | UTC now | `server_default=func.CURRENT_TIMESTAMP()` (naive UTC, matching `campgrounds`) |
| `updated_at`          | `DateTime`         | No       | UTC now | `onupdate=func.CURRENT_TIMESTAMP()` (naive UTC, matching `campgrounds`)       |

### Indexes & Constraints

- **Primary Key**: `(provider_id, campground_id, campsite_id)`
- **Foreign Key**: `ForeignKeyConstraint(["campground_id", "provider_id"], ["campgrounds.id", "campgrounds.provider_id"], ondelete="CASCADE")`
- **Check Constraints**:
  - `ck_campsite_max_vehicle_length`: `max_vehicle_length IS NULL OR max_vehicle_length > 0`
  - `ck_campsite_capacity`: `capacity IS NULL OR capacity >= 0`
- **Index**: `ix_campsites_campground_enabled` on `(provider_id, campground_id, enabled)` for fast active-site lookups and rollups.

## Altered Table: `campgrounds`

Add two nullable columns in `src/camply/db/models/campgrounds.py`:

| Column                   | Type       | Nullable | Purpose                                                                 |
| ------------------------ | ---------- | -------- | ----------------------------------------------------------------------- |
| `campsites_attempted_at` | `DateTime` | Yes      | Last ingestion attempt timestamp (advances on both success and failure) |
| `campsites_synced_at`    | `DateTime` | Yes      | Last **successful** complete ingestion timestamp                        |

- **Index**: `ix_campgrounds_campsites_due` on `(provider_id, enabled, reservable, campsites_attempted_at)` to keep bounded candidate selection fast.

## State Transitions

```mermaid
stateDiagram-v2
    [*] --> NeverAttempted: Campground synced
    NeverAttempted --> ActiveSynced: Ingestion succeeds (sites present)
    NeverAttempted --> AttemptFailed: Provider error / cooldown
    AttemptFailed --> ActiveSynced: Retry succeeds after backoff
    AttemptFailed --> AttemptFailed: Retry fails (existing sites kept)
    ActiveSynced --> ActiveSynced: Refresh succeeds (upsert + soft-deactivate omitted sites)
    ActiveSynced --> AttemptFailed: Refresh fails (existing sites kept)
```

## Rollup Rules (Campground Summary Facets)

When a campground's complete site list is successfully ingested with at least one active site:

- `campsite_types`: union of verified `campsite_type` values from active sites (sorted, excluding `None`).
- `has_electric`: `True` if any active site reports `is_electric=True` (never downgrades a previously verified `True` on empty/failed runs).
- `ada_accessible`: `True` if any active site reports `is_accessible=True` (never downgrades on empty/failed runs).
- `max_rv_length`: maximum verified `max_vehicle_length` across active sites when present (never cleared on empty/failed runs).

## Migration Strategy

- Single Alembic revision chained off current head (`e5a1c2d3f4b5` or latest head at implementation time).
- Uses `op.batch_alter_table("campgrounds")` for SQLite compatibility alongside PostgreSQL.
- Full reversible `downgrade()` dropping the index, new `campgrounds` columns, and `campsites` table.
- Update any hardcoded head assertions in `tests/db/` migration tests.
