# Quickstart Validation Guide: Provider-Specific Booking Rules & Classification

**Feature**: [spec.md](spec.md)
**Data Model**: [data-model.md](data-model.md)
**Contracts**: [contracts/booking-rules.md](contracts/booking-rules.md)

## Validation Scenarios

### 1. Stay Rules (`minimum_stays` and `max_stay`)

```bash
uv run --all-extras pytest tests/db/test_availability_booking_rules.py -q
```

Expected: Per-night minimums reject short blocks starting on constrained check-in dates, accept blocks meeting the minimum, enforce `max_stay` against longer `min_stay_length` requests, and leave legacy `None` rules unchanged.

### 2. Florida Residency Advance Window & Electrical Classification

```bash
uv run --all-extras pytest tests/providers/test_usedirect_booking_rules.py -q
```

Expected:

- Florida returns `"fl_resident_only"` only inside the 10–11 month window; other UseDirect providers return `None`.
- Florida classifies explicit electric indicators as `True`, negations as `False`, and unknown/water-only sites as `False`.
- Fairfax County, Oregon Metro, and Northern Territory return clean `booking_url` values with no malformed slashes or empty fragments.

### 3. Migration & Quality Gates

```bash
task check && task lint && uv run --all-extras pytest tests/db/test_migration.py tests/worker/test_engine.py -q
```

Expected: Clean Alembic upgrade/downgrade, `ty`/`ruff`/`lint-imports` pass, and worker persistence stores normalized `booking_rules`.
