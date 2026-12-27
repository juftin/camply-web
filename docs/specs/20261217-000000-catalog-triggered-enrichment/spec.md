# Catalog-triggered provider enrichment

As a camper, I want destination photos and practical details to refresh after the provider catalog is updated. These details can age longer than campsite availability.

- Scheduled and manual worker catalog syncs start enrichment only for providers whose catalog refresh succeeded.
- Successful batches continue until no due destinations remain. Failed or interrupted enrichment can resume on the next successful catalog sync.
- Reuse successful detail snapshots for 28 days to reduce repeat upstream requests. Preserve the one-hour attempt cooldown, 100-destination batch size, and last successful cached details. Newly discovered destinations are eligible immediately.
- Preserve the CLI's existing post-catalog enrichment batch and the availability polling cadence.

- Standalone catalog jobs finish independently of detail batches. Both runtimes reuse the catalog client for the first batch. A failed continuation dispatch preserves the published catalog and its success outcome.
- Newly imported UseDirect campgrounds can use a cached parent park vehicle limit without fetching park details again.

## UseDirect photo follow-up

- Verified UseDirect deployments retain facility map paths from existing grid responses. Catalog-triggered enrichment publishes the matching campground map link. The scanner makes no additional requests.
- Reuse confirmed UseDirect image misses for at least 90 days. A different source path can be checked immediately on the next eligible catalog-triggered batch. Access errors and invalid image responses retain prior details and keep the existing retry behavior.

- Expand coverage through existing JSON APIs. GoingToCamp catalogs supply photos and localized visitor details. Verified UseDirect grid images are maps and appear as links.
- A campground without photos may display its own provider's parent park photos with an explicit park label.
