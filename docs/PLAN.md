# Roadmap and Plan

Roadmap for **camply v2**, evolving `camply` from its original CLI tool into a full-stack campsite availability web application with a redesigned CLI.

## Vision

A **free, open-source, and self-hostable** campsite availability scanner. Users can create accounts, set up high-frequency scans for specific parks and dates, and receive real-time alerts via **Pushover** or **ntfy** when a spot opens up.

## Release direction

Camply v2 is being developed in `github.com/juftin/camply-web` and will eventually move back to `github.com/juftin/camply` as the next major release. Renaming `camply-web` to `camply` across package metadata, install commands, container images, and links is intentionally saved for last, right before the stable v2 release.

Because v2 is a major version, we are not aiming for strict backwards compatibility with v1. Where old CLI flags, configuration formats, or unmaintained features get in the way, we drop or redesign them in favor of a simpler, better experience.

## Core architecture and standards

- **Backend**: FastAPI (Python >=3.11, Python 3.15 runtime defaults, one `camply` distribution managed by `uv`) using **Pydantic v2**.
- **Frontend**: React (TypeScript, Vite, Tailwind CSS + **Shadcn/UI**).
- **Database**: SQLite in the base package; PostgreSQL through the `postgres` extra for distributed deployment (SQLAlchemy + Alembic).
- **Worker**: Shared async de-duplicated poller with Celery + Valkey adapters in distributed mode or bounded local loops in standalone.
- **Auth**: Multi-user **Auth0** integration with optional **invite-only access** (`CAMPLY_INVITE_ONLY`). The owner selects `none` (automatic shared-account login), `session` (in-app password login), or `auth0`, independently of the environment. HTTP Basic authentication is unsupported.
- **Licensing**: Licensed under the **GNU Affero General Public License v3.0 (AGPLv3)** to ensure camply and all derivative works stay open-source.
- **Notifications**: Initial support for **Pushover** (extensible to Email/Discord).

- **Monitoring**: **Sentry** integration enabled for error tracking and performance.
- **Infrastructure**: **Docker Compose** + **Kubernetes** manifests.
- **API Strategy**: OpenAPI/Swagger with automated TypeScript client generation for the frontend.
- **Standards**:
  - **Testing**: `pytest` (Backend) and `vitest` (Frontend) with VCR recordings for external APIs.
  - **Typing**: Strict static analysis with `ty` and `tsc`.
  - **Local Dev**: Unified orchestration via `Docker Compose` and `Taskfile.yaml`.

---

## Python distribution boundary

The backend builds one `camply` distribution with internal `server`, `db`,
`providers`, and `worker` subpackages. Base supplies provider APIs, SQLite,
and the population utility; optional extras supply `server`, `distributed`,
`postgres`, and `sentry` dependencies. Server and worker bootstraps remain
independent. API-only installs do not execute scheduled scans unless standalone mode is selected.
Standalone provides bounded local scheduling and serves the bundled frontend from one
Python process. Root source builds produce complete wheels and sdists; prepared
sdists rebuild without JavaScript tooling. The base CLI provides current-provider
discovery and foreground campground availability monitoring; see the
[command-line guide](cli.md). Remaining CLI work is tracked in
[the legacy CLI parity deferred TODOs](specs/20261110-005958-cli-parity/tasks.md#deferred-todo-registry),
focusing on the redesigned v2 interface rather than strict v1 parity.
PyPI publication remains separate work.

## Strategic feature requirements

### 1. High-Frequency Scanning

- **Sub-Minute Polling**: Architect the worker to support scan intervals as low as 30-45 seconds for highly competitive parks.
- **Provider-Specific Intervals**: Allow different default intervals based on provider "politeness" policies.

### 2. Granular Filtering

- **Equipment Specifics**: Filter by RV/Trailer length and type.
- **Site Attributes**: Filter by "Electric Only", "Full Hookups", "Pull-through", or "Pets Allowed".
- **Specific Site Monitoring**: Allow users to watch specific campsite numbers within a facility.
- **Minimum Stay Logic**: Only alert if a consecutive block of `X` nights is found.

### 3. Discovery & UX

- **Global Search**: Unified search across all providers (Recreation.gov, State Parks, etc.).
- **Map-Based Discovery**: Explore offers MapLibre GL JS mapping across all filtered results, with bounded geographic groups and campground monitoring actions; Explore and detail maps default to keyless OpenFreeMap vector styles (`VITE_MAP_STYLE_URL`) with backwards-compatible custom raster overrides (`VITE_MAP_TILE_URL`). See the [mapping plan](specs/20261014-223122-open-source-explore-maps/plan.md) and [OpenFreeMap production tiles plan](specs/20261127-143403-openfreemap-production-tiles/plan.md).
- **Permit Monitoring**: Extend scanning logic to support Wilderness/Backcountry permits and Tours.

---

## Roadmap phases

### Phase 1: Smart Poller & Single-Scan MVP

**Goal**: Build the "Smart" engine that de-duplicates requests and proves the end-to-end flow.

- [x] **DB Schema**: Design `Users` (with invitation flag), `UniqueTargets` (unique definitions), and `UserScans` (user subscriptions).
- [x] **Sentry**: Initialize Sentry SDK for Celery worker; backend Sentry remaining.
- [x] **Provider Engine**: Define the new `BaseProvider` ABC and migrate `recreation_dot_gov` logic.
- [x] **Celery Worker**: Implement de-duplicated polling logic in Celery.
- [x] **Infrastructure**: Update `docker-compose.yaml` to include Valkey and Celery worker/beat services.
- [x] **Tooling**: Add Celery/Worker management tasks to the `taskfiles/python.yaml`.
- [x] **OpenAPI**: Expose initial search/scan endpoints and configure client generation.
- [x] **Pushover**: Integrate basic notification delivery.

### Phase 2: User Dashboard & Auth

**Goal**: Enable secure, multi-user management of scans.

- [x] **Auth0**: Implement login/signup, API audience configuration, and optional invite-only enforcement.
- [x] **Invitations**: Implement approval/revocation (`/admin/invitations` and user `is_invited` toggle), verified Auth0 identity matching, admin ntfy/Pushover alerts, and in-app `/invite-only` status updates (zero-email delivery).
- [x] **Scan Management**: Build a dashboard to create, pause, and delete user-specific scans.
- [x] **Frontend Refactor**: Update `package.json` scripts and dependency management with pnpm, Oxlint, Oxfmt, Vite 8, Vitest 5, and native TypeScript 7.
- [x] **Dockerization**: Update `docker-compose.yaml` and `Dockerfile` for optimized frontend builds.
- [x] **User Config**: Secure storage for user-specific Pushover keys and notification preferences.
- [x] **Encrypt User Notification Tokens**: Encrypt stored `pushover_token` and `ntfy_access_token` at rest and mask them in `GET /me` responses.
- [x] **Notification Onboarding UX**: Clean up notification setup and guide new users toward the mobile apps and through enabling Camply notifications.
- [x] **Account and Data Deletion**: Define and implement a process for users to delete their accounts and associated data.
- [x] **Validation**: Ensure strict schema validation for all user-provided scan parameters.
- [x] **Login Notice & Redirect on Scan Creation**: Give users advance notice that they need to log in to create a scan, and redirect them back to their intended destination after logging in.
- [x] **Simplify User-Facing Auth0 Messaging**: Reduce the amount of internal Auth0 context exposed to users (especially when M2M is enabled), keeping behind-the-scenes authentication details out of user-facing copy.
- [x] **User-to-Admin Messaging**: Implement a user messaging feature allowing users to send messages to admins (`#542`).

### Phase 3: Provider Coverage & Advanced Filtering

**Goal**: Broad live provider coverage, a modern v2 CLI, and advanced scanning features.

- [x] **Providers**: Port verified `usedirect` and `going_to_camp` deployments (plus `ReserveAmerica`); skip `xanterra` as its campsites are moving to Recreation.gov.
- [x] **ReserveCalifornia**: Port California State Parks availability and metadata to the current Tyler RDR API; preserve modern booking routes on the shared UseDirect ABC.
- [x] **Shared UseDirect providers**: Implement independent metadata sync and availability for Florida, Virginia, Minnesota, Ohio, Arizona, Missouri, Fairfax County, Oregon Metro, and Northern Territory (all 10 UseDirect providers verified live). Alabama State Parks (`reserve.alapark.com`, Itinio) and Maricopa County Parks (`exploremaricopacountyparks.org`, Cedar) moved off UseDirect; see [provider TODOs](specs/20261013-133646-usedirect-providers/TODO.md).
- [x] **GoingToCamp**: Re-engineer `GoingToCampProvider` on async catalog/map endpoints and register all 14 live GoingToCamp deployments (Washington, Wisconsin, Michigan, Tacoma Power, Parks Canada, BC Parks, Ontario Parks, Nova Scotia, Manitoba, Newfoundland & Labrador, Gatineau Park, Long Point, Maitland Valley, and St. Clair). Maryland DNR (ReserveAmerica/Aspira), New Brunswick (custom), Algonquin Highlands (`algonquinhighlands.ca`), and Saugeen Valley (`saugeenconservation.ca`) no longer use GoingToCamp; see [GoingToCamp TODOs](specs/20261106-035753-going-to-camp/TODO.md).
- [x] **Provider Metadata Enrichment**: Refresh stale destination details after successful provider catalog syncs and continue in bounded batches. See the [catalog-triggered enrichment plan](specs/20261217-000000-catalog-triggered-enrichment/plan.md).
- [x] **Campsite Catalog & Metadata Ingestion**: Persist individual campsite metadata and site-level amenity/RV facets in a `campsites` schema, plus a worker-startup or explicit initial-ingestion bootstrap (currently relies on daily Celery Beat).
- [x] **Provider-Specific Booking Rules & Classification**: Enforce provider booking restrictions in the shared worker (GoingToCamp `maxStay`/per-night minimums, Florida residency advance window), improve Florida electrical hookup classification, and verify UseDirect deep links for Fairfax County, Oregon Metro, and Northern Territory.
- [x] **Direct Recreation.gov Campsite Links**: Link Recreation.gov campsites directly to their campsite pages, including the selected start and end dates.
- [x] **Advanced Filters**: Implement RV length, electric hookup, and ADA accessibility filters across discovery, saved scans, poller, alerts, and UI.
- [x] **Stale Availability Notifications**: When a user opens a campsite from a notification and the availability is gone, show a brief message such as “Dang, that site isn’t available anymore.”
- [ ] **CLI Saved-Scan & Catalog Management**: Add optional database/server-backed CLI commands for persistent saved scan CRUD (`camply scans`) and catalog-backed cross-provider amenity/geographic search once stateless CLI parity ([CLI full-stack parity spec](specs/20261117-193928-cli-fullstack-parity/spec.md)) is complete.
- [x] **CLI YAML Configuration (Multi-Search & Multi-Provider)**: Support a declarative YAML configuration file in the CLI for running multiple concurrent searches, spanning multiple providers, target definitions, equipment/site filters, and notification channels in a single command. [CLI YAML configuration spec](specs/20261121-153915-cli-yaml-config/spec.md).
- [x] **Recreation.gov permit and tour pilot**: Desolation Wilderness seasonal overnight zones and the Broadway Tour at Mammoth Cave passed release validation. [Implementation plan](specs/20261227-032101-permit-monitoring/plan.md) · [Provider research](specs/20261227-032101-permit-monitoring/research.md)
- [x] **Recreation.gov permit and tour catalog expansion**: Browse public listings and enable monitoring by supported booking model. [Expansion spec](specs/20261227-203947-recreation-catalog-expansion/spec.md)
- [ ] **GoingToCamp backcountry permits**: Add `BookingModel = 5` coverage after verifying read-only quota availability.
- [ ] **Seasonal Provider Availability Cassettes**: Record the 12 remaining searches across the 6 deferred GoingToCamp providers (Maitland Valley, St. Clair, Long Point, Manitoba, Newfoundland & Labrador, Nova Scotia) once bookable inventory opens, and enable strict coverage for all 26 providers. See [seasonal recording TODOs](specs/20261125-220553-provider-availability-cassettes/tasks.md#seasonal-recording-todos).
- [ ] **Recreation.gov Model Cleanup**: Switch the recreation-area importer in `src/camply/providers/recreation_gov/models/recreation_area.py` from `PostalCode` to `AddressStateCode` once a fresh [RIDB JSON bulk export](https://ridb.recreation.gov/downloads/RIDBFullExport_V1_JSON.zip) confirms the state and ZIP fields are corrected in `RecAreaAddresses_API_v1.json`. To recheck, select `Default` addresses and keep the last row per `RecAreaID`, as the importer does.

  The export last modified December 29, 2026 at 18:47 UTC still had the swap. Of 2,857 selected rows, 2,854 had a state or territory code in `PostalCode`. Of those, 2,389 also had a five-digit or ZIP+4 code in `AddressStateCode`. For example, recreation area `10000410` had `PostalCode: "OR"` and `AddressStateCode: "97754"`.

### Phase 4: Production & Scale

**Goal**: Finalize for deployment and community use.

- [ ] **Rate Limiting & Distributed Pacing**: Implement proxy rotation (`T4.1.1`), cross-worker distributed pacing, and cached catalog filter lookups across distributed worker processes (in-process shared cooldown and pacing completed in #523).
- [x] **Observability**: Native Admin UI monitoring backed by Prometheus for usage trends, API/worker performance, scan outcomes, and queue visibility; replaced legacy Grafana deployment as part of the [Admin UI plan](specs/20261013-032156-admin-ui/plan.md).
- [x] **Polish**: Full mobile-responsive UI/UX with Shadcn/UI refinements. [Audit report](specs/20261126-182156-mobile-responsive-audit/audit-report.md).
- [ ] **Playwright Visual Snapshot Baselines**: Refresh `scan-detail-*` baselines in `tests/frontend/snapshots/baselines/` on an environment with Chromium system libraries.
- [ ] **Documentation Review and Improvement**: Ruthlessly review and improve user documentation so it covers what users need, is easy to navigate and understand, and is free of filler and AI-generated slop.
- [x] **Custom Error Pages**: Add fun, cute custom pages for 404s and other common errors.
- [x] **Browser translation compatibility**: Keep the scan editor usable when browser translation rewrites the submit label. Revisit built-in localization if campers report a language need that browser translation cannot meet.
- [ ] **Security Sweep**: Perform an extensive security review of the application, dependencies, and deployment configuration, and address findings. Account for the increased risk of exposing the source code publicly.
- [x] **Abuse Prevention and Resilience**: Review and plan anti-spam, anti-DDoS, and sensible rate-limiting protections across the application and deployment stack to help keep the service online.
- [ ] **iOS Hosted App Setup & Device Verification**: Configure iOS signing, the Auth0 callback, and native push for `camply.rocks`. Verify native sign-in, push enrollment and background delivery, and notification taps on a physical iPhone.
- [ ] **Mobile Releases with Fastlane**: Integrate Fastlane into the mobile app release workflow.
- [ ] **Official iOS App**: Set up the official Camply iOS app and publish it through the App Store.
- [ ] **Official Android App**: Finalize the Camply Android app and publish it through Google Play.
- [x] **Switch Backend Type Checker to ty**: Replace mypy with ty in the backend type-checking workflow.
- [x] **Switch to Release Drafter**: Replace semantic-release with the official Release Drafter actions for release drafting.
- [x] **Capacitor Mobile Badge**: Add a Capacitor mobile badge to the project.
- [ ] **Relink Capacitor Badge to GitHub**: Update the Capacitor mobile badge to link to GitHub.
- [ ] **Auth0 Deployment Integration**: Integrate Camply with Auth0 in the upstream `juftin/home-ops` deployment configuration.
- [ ] **Delete Roadmap Before Repository Move**: Delete `docs/PLAN.md` before moving the project to `juftin/camply`.
- [ ] **Migration to `juftin/camply` & PyPI Cutover**: Before the final stable v2 move back to `github.com/juftin/camply`, rename `camply-web` to `camply`, re-enable PyPI Trusted Publishing in `.github/workflows/publish.yaml`, and switch installation instructions from `git+https://github.com/juftin/camply-web` back to PyPI (`camply` / `camply[server]`).
- [ ] **Rewrite Git History Before Cutover**: Before moving to `juftin/camply`, rewrite every commit that references a PR number or links to activity in `juftin/camply-web`, and ensure every commit author is `@juftin`.

---

## Interactive discussion points

1. **Notification Costs**: SMS sending costs money. Should we prioritize free channels (Email, Push, Discord/Telegram) first before implementing SMS?
2. **Provider API Limits**: Competitive services use extensive proxying to avoid getting banned. How sophisticated do we want to make our request engine initially?
3. **Scan Limits**: Should we limit the number of active scans a user can have at once to manage server load?
4. **Data Retention**: How long should we keep history of campsite availability data?

---

## Next immediate steps

1. [x] **Database Design**: Create SQLAlchemy models for the Multi-User / De-duplicated architecture in `src/camply/db`.
2. [x] **Provider Migration**: Extract search logic from `cli/` to `src/camply/providers/`.
3. [x] **API Scaffolding**: Setup OpenAPI client generation in the frontend.
4. [x] **API Endpoints**: FastAPI scan/search/me CRUD endpoints.
5. [x] **Dashboard UI**: Scan management dashboard with creation, toggling, and deletion.
6. [x] **Auth0 Integration**: Wire up JWT validation, API audience, and profile pages.
7. [x] **Invitation Workflow**: Implement approval/revocation, verified identity matching, admin alerts, and in-app status UI.
8. [x] **Provider Parity**: Port verified `usedirect` and `going_to_camp` deployments; skip `xanterra` (moving to Recreation.gov).

## Standalone runtime delivery

Optional standalone now serves built React assets and the API from one Python process with SQLite, local polling/catalog refresh, and durable notification recovery. The distributed runtime remains the default. See the [implementation tasks](specs/20261029-220541-standalone-runtime/tasks.md), [developer workflow](development/DEVELOPER_GUIDE.md#local-setup), and [runtime constraints](operations/CONFIGURATION.md#runtime-selection).
