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

## UseDirect photo follow-up

1. Store the vetted UseDirect grid map candidate on the matching campground through the worker's existing successful scan transaction. Verify no extra upstream request, catalog merge preservation, and existing databases.
2. Publish the vetted map as a link and use the existing photo URL independently. Store URL-specific misses privately alongside successful details and preserve the ordinary visitor-details cadence.
3. Verify same-origin path restrictions, candidate changes, and distinct handling of missing, forbidden, and invalid images. Keep the availability response and public detail schema stable.

## API-only provider coverage

1. Retain GoingToCamp photos, directions, and website links from the park and campground catalog responses already fetched by all deployments.
2. Expose the verified UseDirect grid assets as campground map links and keep the independent photo lookup and miss cache.
3. Show a labeled, provider-scoped parent park gallery if a campground has no photos. Verify source validation, catalog updates, and API responses.
