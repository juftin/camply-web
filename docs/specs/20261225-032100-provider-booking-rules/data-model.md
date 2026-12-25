# Data Model: Provider-Specific Booking Rules & Classification

**Feature**: [spec.md](spec.md)
**Date**: 2026-12-25

## Altered Table: `scan_results`

Add one nullable column in `src/camply/db/models/scan_results.py`:

| Column          | Type (PG / SQLite) | Nullable | Default | Notes                                                                                                      |
| --------------- | ------------------ | -------- | ------- | ---------------------------------------------------------------------------------------------------------- |
| `booking_rules` | `JSONB` / `JSON`   | Yes      | `None`  | Normalized provider restrictions (`minimum_stays`, `max_stay`, `residency_window`); `NULL` for legacy rows |

### Expected JSON Shape (all keys optional)

```json
{
  "minimum_stays": {
    "2026-07-03": 3,
    "2026-07-04": 2
  },
  "max_stay": 14,
  "residency_window": "fl_resident_only"
}
```

### Normalization Rules

- `minimum_stays`: keep only ISO date string keys mapping to strictly positive integers (`> 0`, excluding `bool`). Empty dict is omitted.
- `max_stay`: strictly positive integer (`> 0`, excluding `bool`), otherwise omitted (`None`).
- `residency_window`: non-empty string tag (e.g. `"fl_resident_only"`), otherwise omitted.
- If all keys are omitted after normalization, store `NULL` (`None`).

## Migration Strategy

- Single reversible Alembic revision chained off the current head (`e5a1c2d3f4b5` on `origin/main` or latest head if `#601` merges first).
- Uses `op.add_column("scan_results", ...)` and `op.drop_column("scan_results", "booking_rules")` (SQLite and PostgreSQL compatible).
- Legacy rows remain `NULL` and match identically to prior behavior.
