# Feature Specification: Campsite Catalog & Metadata Ingestion

**Feature Branch**: `campsite-catalog-ingestion`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Spec out Campsite Catalog & Metadata Ingestion. Don't add campsite selection in the UI though."

## Scope & Non-Goals

This feature persists individual campsite records and their site-level amenity/equipment metadata from all 26 supported providers, runs bounded catalog ingestion alongside existing provider metadata synchronization, and provides an explicit/startup initial-ingestion bootstrap so fresh deployments do not remain empty until the daily midnight schedule.

**Explicit Non-Goals (Out of Scope)**

- **No campsite selection UI**: Do not add campsite pickers, checkboxes, or site-number selection controls to the web scan-creation form, campground pages, or recreation-area pages.
- **No changes to availability polling or alert matching behavior**: Existing availability scanning and saved-scan filter semantics remain unchanged in this phase.
- **No new CLI `camply scans` CRUD commands**: Database-backed CLI scan management remains separate roadmap work.
- **No permit/tour catalog ingestion**: Wilderness permits and tours remain separate roadmap work.

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Persist Individual Campsite Catalog Records (Priority: P1)

As a Camply operator or downstream feature developer, I want individual campsite metadata and site-level attributes from every supported provider persisted in the database, so campsite facts (name, type, hookups, accessibility, capacity, equipment, and vehicle length) are available locally without calling upstream booking APIs.

**Why this priority**: Persisting the catalog is the foundational requirement that unlocks future site-level discovery, amenity rollups, and fast offline lookups across all 26 providers.

**Independent Test**: Run campsite catalog ingestion for a campground with synthetic provider data and confirm campsite records are persisted with accurate attributes, re-running ingestion updates changed fields idempotently without duplicating rows, and removing a site from a complete provider response marks it inactive rather than deleting unrelated data.

**Acceptance Scenarios**:

1. **Given** a campground exists for any supported provider, **When** campsite catalog ingestion runs for that campground, **Then** each returned campsite is persisted with its provider-qualified identity, parent campground reference, display name, standardized site type, capacity, electric hookup indicator, accessibility indicator, permitted equipment list, maximum vehicle length, and refresh timestamps.
2. **Given** a campsite was previously ingested and its upstream metadata changes (for example, name or maximum vehicle length), **When** ingestion runs again for that campground, **Then** the existing record is updated in place without creating duplicates.
3. **Given** a campground previously had 10 ingested campsites and a subsequent **complete** upstream response returns 9 of them, **When** ingestion commits, **Then** the omitted campsite is marked inactive/disabled while the 9 present campsites remain active.
4. **Given** an upstream provider request fails or returns an error for a campground, **When** ingestion handles the failure, **Then** previously stored campsite records for that campground are preserved intact and the failure is recorded as an attempted refresh so later batches continue progressing through other campgrounds.

---

### User Story 2 - Bounded, Polite Background Ingestion Across All 26 Providers (Priority: P2)

As a Camply operator, I want campsite catalog ingestion to run incrementally in bounded batches respecting provider pacing and cooldowns, so ingesting thousands of campgrounds does not overload upstream booking services or starve availability polling.

**Why this priority**: Camply covers 26 providers with thousands of campgrounds; unbounded eager ingestion would risk rate-limiting or delaying time-sensitive availability alerts.

**Independent Test**: Seed more campgrounds than one batch limit (including stale, never-attempted, and recently attempted records) and verify one ingestion cycle processes only the bounded batch, prioritizes never-attempted and oldest-attempted records, yields past recently failed campgrounds, and resumes cleanly on subsequent cycles until full coverage is reached.

**Acceptance Scenarios**:

1. **Given** more eligible campgrounds than the configured batch size, **When** a single ingestion pass executes, **Then** at most the configured batch size of campgrounds is queried upstream.
2. **Given** a mix of never-ingested, stale, failed, and freshly ingested campgrounds, **When** the scheduler selects the next batch, **Then** never-ingested and stalest campgrounds are chosen first, and freshly ingested campgrounds are skipped until their refresh interval expires.
3. **Given** a campground fails during ingestion, **When** the next batch runs shortly afterward, **Then** the failed campground yields to other unattempted campgrounds until its retry cooldown elapses.
4. **Given** an operator disables a provider or a campground is marked non-reservable/disabled, **When** the scheduler selects candidates, **Then** disabled/non-reservable campgrounds are excluded from ingestion.
5. **Given** ingestion runs in either distributed or standalone mode, **When** batches complete, **Then** both runtimes behave consistently and honor shared provider cooldown/pacing limits.

---

### User Story 3 - Explicit & Startup Initial-Ingestion Bootstrap (Priority: P2)

As a self-hoster deploying a fresh Camply instance, I want an explicit command and optional startup bootstrap to populate empty catalogs immediately rather than waiting until the daily midnight UTC schedule, so a new deployment becomes useful right away.

**Why this priority**: Today fresh deployments rely on the daily midnight UTC schedule unless manually triggered; an explicit bootstrap eliminates cold-start emptiness for operators and automated setups.

**Independent Test**: Start with an empty database and trigger the explicit bootstrap (or startup bootstrap with the option enabled) and confirm metadata/catalog ingestion runs promptly, while restarting against an already-populated database does not re-trigger an unnecessary full bootstrap.

**Acceptance Scenarios**:

1. **Given** a fresh deployment with no ingested catalog data, **When** an operator runs the explicit catalog ingestion command (optionally scoped to a specific provider or batch limit), **Then** eligible campgrounds are ingested and a summary of processed, updated, and failed records is reported.
2. **Given** a deployment configured to bootstrap on startup, **When** the worker/standalone runtime starts against an empty catalog, **Then** an initial bounded ingestion run is triggered automatically without blocking availability polling or server readiness.
3. **Given** a deployment whose catalog is already populated, **When** it restarts with startup bootstrap enabled, **Then** it skips full initial bootstrap and relies on normal incremental refresh cycles.

---

### User Story 4 - Roll Up Verified Site-Level Facets to Campgrounds (Priority: P3)

As a camper searching Explore, I want campground-level amenity and RV length summaries (electric hookups, accessibility, site types, maximum RV length) to stay accurate as individual campsite catalogs are ingested, so Explore filters reflect verified site data without requiring any UI campsite picker.

**Why this priority**: Campground summaries already power Explore filters; keeping them derived from verified ingested campsites improves accuracy over time while staying strictly out of scan-creation UI.

**Independent Test**: Ingest a campground's campsites where at least one site has electric hookups and a 35-foot max RV length, and verify campground-level summary facets reflect those verified capabilities without downgrading verified data when a campground's ingestion fails.

**Acceptance Scenarios**:

1. **Given** a campground has active ingested campsites with verified electric, accessibility, site-type, and max vehicle length attributes, **When** ingestion succeeds for that campground, **Then** campground summary metadata can be enriched with those verified aggregates without breaking existing search indexing.
2. **Given** ingestion returns an empty or failed result for a campground, **When** the failure is handled, **Then** previously verified campground summary metadata is preserved.

---

### Edge Cases

- **Unnamed campsites**: Campsites without a provider display name store an empty label (or trimmed fallback consistent with existing availability snapshots) rather than failing validation.
- **Large catalogs**: Campgrounds with hundreds of sites must ingest cleanly without exceeding statement or parameter limits on either SQLite or PostgreSQL.
- **Unknown/missing optional attributes**: Missing `max_vehicle_length`, `permitted_equipment`, or unknown site types are stored as null/empty without fabricating defaults.
- **Invalid numeric constraints**: Non-positive `max_vehicle_length` or negative `capacity` values are normalized to null or rejected safely before persistence.
- **Concurrent runs**: Overlapping ingestion runs (for example, a manual trigger running alongside a scheduled batch) must not duplicate campsite rows or corrupt refresh timestamps.
- **Deleted/disabled parent campground**: Deleting a campground cascades cleanly to its associated campsite rows; disabling a campground prevents future ingestion without losing history.
- **Zero-downtime upgrades**: Database schema changes apply cleanly on both SQLite and PostgreSQL with full downgrade support.
- **No UI regressions**: Scan-creation dialogs, campground pages, recreation-area pages, and Explore cards remain visually and functionally unchanged with respect to site selection.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: The system MUST persist individual campsite records uniquely keyed by `(provider_id, campground_id, campsite_id)` with a foreign-key relationship to their parent campground.
- **FR-002**: Each persisted campsite record MUST store: display name, standardized site type, capacity, electric hookup flag, accessibility flag, permitted equipment labels, maximum vehicle length in whole feet (nullable, strictly positive when present), active/enabled flag, provider metadata payload, and creation/update/last-attempted timestamps.
- **FR-003**: The system MUST reuse the existing date-independent provider site-catalog capability across all 26 registered providers (Recreation.gov, 10 UseDirect deployments, 14 GoingToCamp deployments, and ReserveAmerica).
- **FR-004**: Campground ingestion MUST be idempotent: re-ingesting unchanged sites does not create duplicates or spurious errors, and updating changed sites modifies them in place.
- **FR-005**: When a provider returns a **complete** site list for a campground, campsites previously active in the database for that campground that are absent from the response MUST be marked inactive (not hard-deleted).
- **FR-006**: When a provider call fails, times out, or hits a cooldown/rate limit, existing campsite records for that campground MUST remain intact, and the attempt timestamp MUST advance so subsequent batches continue progressing.
- **FR-007**: Scheduled ingestion MUST process campgrounds in bounded, configurable batches, prioritizing never-attempted campgrounds first and oldest-attempted campgrounds next, while skipping freshly refreshed campgrounds until their refresh interval expires.
- **FR-008**: Ingestion MUST honor existing shared provider pacing and cooldown rules and MUST work consistently in both distributed and standalone runtimes.
- **FR-009**: The system MUST expose an explicit CLI/operator action to run campsite catalog ingestion (supporting optional provider filtering and batch-size limits) and report counts of campgrounds processed, campsites upserted, campsites deactivated, and failures.
- **FR-010**: The system MUST support an optional, non-blocking startup bootstrap that triggers an initial bounded ingestion run only when the catalog is empty (leaving already-populated instances unaffected).
- **FR-011**: The system MUST NOT add any campsite selection UI controls to the frontend application.
- **FR-012**: Database migrations for the new schema MUST be compatible with both SQLite and PostgreSQL and support clean upgrade and downgrade.
- **FR-013**: Successful campground campsite ingestion SHOULD update derived campground-level summary facets (`campsite_types`, `has_electric`, `ada_accessible`, `max_rv_length`) when verified site data is present, without erasing verified values on failed or partial runs.

### Key Entities

- **Campsite**: Represents a single bookable site belonging to a campground on a specific provider, uniquely identified by `(provider_id, campground_id, campsite_id)`. Holds site-level attributes (name, standardized type, capacity, electric hookup, accessibility, permitted equipment, max vehicle length, active status, optional provider metadata) and freshness timestamps.
- **Campground**: Existing parent entity owning zero or more campsites; tracks whether it is enabled/reservable and holds aggregated amenity/RV facets and its last campsite-catalog attempt/sync timestamp.
- **Provider**: Existing booking provider record (26 registered providers across 4 provider families) governing whether ingestion is eligible for its campgrounds.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: All 26 registered providers can ingest synthetic/recorded site catalogs into the `campsites` schema without provider-specific schema forks.
- **SC-002**: Re-running ingestion for an unchanged campground produces 0 duplicate records and leaves record counts unchanged.
- **SC-003**: A failed upstream request for a campground preserves 100% of previously persisted campsite rows for that campground.
- **SC-004**: A single scheduled ingestion pass queries no more than the configured batch limit of campgrounds upstream.
- **SC-005**: Running the explicit bootstrap against an empty database populates eligible campgrounds immediately without waiting for the midnight UTC schedule; restarting against an already-populated database triggers 0 extra full-bootstrap runs.
- **SC-006**: 0 campsite selection UI elements are added to the web frontend.

## Assumptions

- **Existing provider adapter contract**: All 26 registered providers already implement date-independent `list_campsites(park_id)` returning standardized `CampsiteDTO` entries.
- **Refresh cadence**: A conservative default refresh interval (e.g., 28 days, matching existing destination details caching) balances data freshness with polite upstream request volume; operators can override it via configuration.
- **No frontend changes**: Because campsite selection UI is explicitly excluded, existing web pages and visual snapshots should remain completely unaffected.
- **Soft deactivation over deletion**: Marking vanished campsites inactive preserves referential integrity and avoids losing metadata during transient upstream anomalies.
- **Single-feature boundary**: Optional read-only API endpoints for querying persisted campsites and any future UI picker will be specified separately when needed.
