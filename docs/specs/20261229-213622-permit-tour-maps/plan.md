# Implementation plan

1. Add nullable offering coordinates and provider recreation area identifiers.
   Resolve tour parents through their ticket facility and use permit division
   coordinates when supplied. Verify refresh, upgrade, and existing watch identity.
2. Share offering filters across the list and map API. Group identical resolved
   coordinates, and use the same resolution when the visitor selects a pin.
   Verify matching totals, fallback accuracy, and unmappable entries in SQLite
   and PostgreSQL.
3. Reuse the existing map component on both inventory tabs. Keep pin
   selection shareable and preserve the existing list actions. Verify navigation
   and filter changes in frontend tests.
4. Generate the API types and run repository quality and targeted tests.
