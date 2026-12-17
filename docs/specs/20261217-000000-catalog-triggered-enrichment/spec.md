# Catalog-triggered provider enrichment

As a camper, I want destination photos and practical details to refresh after the provider catalog is updated. These details can age longer than campsite availability.

- Scheduled and manual worker catalog syncs start enrichment only for providers whose catalog refresh succeeded.
- Successful batches continue until no due destinations remain. Failed or interrupted enrichment can resume on the next successful catalog sync.
- Reuse successful detail snapshots for 28 days to reduce repeat upstream requests. Preserve the one-hour attempt cooldown, 100-destination batch size, and last successful cached details. Newly discovered destinations are eligible immediately.
- Preserve the CLI's existing post-catalog enrichment batch and the availability polling cadence.

- Standalone catalog jobs finish independently of detail batches. Both runtimes reuse the catalog client for the first batch. A failed continuation dispatch preserves the published catalog and its success outcome.
- Newly imported UseDirect campgrounds can use a cached parent park vehicle limit without fetching park details again.
