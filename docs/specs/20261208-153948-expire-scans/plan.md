# Implementation plan

1. Reproduce expired-target discovery and execution using SQLite and a mock
   provider. Cover checkout today and a date in the past.
2. Apply the existing standalone checkout cutoff in the shared worker engine.
   Derive API status from checkout and the saved pause preference without a
   schema migration. Regenerate the API types.
3. Render the expired state using the existing badges and hide the dashboard
   switch for expired scans. Verify status precedence and edit/delete access.

The shared engine serves both runtimes. The API owns the status calculation
and publishes it in its typed response. Regression tests cover worker behavior
and the user-facing state.

## Constitution check

- Reliability: Recheck checkout immediately before the provider call and
  finish a registered attempt if checkout passed while preparing it.
- Type safety: Require the generated scan status in frontend responses and use
  it for lifecycle labels and counts.
- Workflow and boundaries: Reuse the paginated scan API and shared worker
  engine. Validate through the repository tasks.
- Verification: Exercise both worker modes, a scan expiring during preparation,
  expired area coverage, and navigation to scans beyond the first page.
