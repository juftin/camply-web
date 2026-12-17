# Implementation plan

1. Remove independent heartbeat discovery in Celery and standalone. Verify the beat schedule only triggers catalog sync and the existing independent jobs.
2. Dispatch the existing enrichment task after a successful Celery catalog sync. Run the same enrichment batches for successful providers after standalone catalog imports, yielding between rounds. Verify failed imports never start enrichment and successful batches reach the backlog.
3. Extend snapshot freshness from seven to 28 days to reduce repeat requests to destination-level sources. Verify three-week-old snapshots are reused and first-time destinations stay eligible.
4. Update runtime guidance and verify worker, provider, and packaging regressions with Taskfile commands.

The existing shared engine retains the cache and claim rules. Catalog publication and optional enrichment continue in separate operations. Availability, dependency boundaries, and persistence schema are unaffected.

## Review fixes

- Complete standalone catalog jobs at publication. A supervised consumer owns queued enrichment and reuses the catalog client for its first batch.
- Reuse the distributed catalog client for its first detail batch and enqueue only pending continuations. Report broker dispatch errors separately from the published catalog.
- Apply cached UseDirect park vehicle limits to newly imported campgrounds without fetching the parent again.
