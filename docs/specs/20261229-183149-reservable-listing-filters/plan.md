# Implementation plan

1. Add API and UI regressions for default filtering, opt-out, seasonal dates,
   pagination reset, and campground list and map parity. Verify they fail
   against the current behavior.
2. Rebuild campground search metadata during provider synchronization and
   backfill existing catalogs in a migration. Apply the filter before counts
   and pagination. Use cached ReserveAmerica season dates and the verified
   Desolation Wilderness season. Keep retired and hidden records out of
   public discovery.
3. Wire both discovery layouts to the URL and generated API contract. Run
   targeted tests, then repository quality checks and test suites.

The change uses cached provider data, keeps both database runtimes supported,
and leaves availability checks and scan validation to the current engine.
