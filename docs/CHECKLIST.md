# Feature Implementation Checklist

This checklist tracks the granular progress of `camply`. Agents **MUST** update this file by marking tasks as completed (`[x]`) before finalizing any PR. Open backlog and deferred items are consolidated in [the roadmap](PLAN.md).

## Early access

- [x] Move the homepage development notice and GitHub link to the Request Access screens.

## Abuse prevention and resilience

- [x] Supersede draft PR #383 with layered protections compatible with `Cloudflare Tunnel -> Envoy Gateway`, Cloudflare Pages previews, native mobile apps, the hosted push bridge, and self-hosted Compose/standalone: unified trusted client IP resolution, resilient Valkey rate limits with halved LRU memory fallback, dual IP/account quotas, 128 KiB streaming body caps, async PBKDF2 offloading, bounded Prometheus route labels, API docs gating, search token/offset caps, Valkey cache hardening and public `Cache-Control` headers, PostgreSQL `statement_timeout` and pool bounds, access-request alert cooldown, scan/target/subscription caps, DNS-pinned `ntfy` SSRF blocking, frontend `4xx` retry guards and `robots.txt`, hardened Nginx config, Envoy Gateway policy example, and operator documentation. [Spec](specs/20261227-231500-abuse-prevention-resilience/spec.md) | [Plan](specs/20261227-231500-abuse-prevention-resilience/plan.md) | [Tasks](specs/20261227-231500-abuse-prevention-resilience/tasks.md).

## Server-hosted mobile frontend

- [x] Offer browser sign-in or fresh Auth0 authentication on mobile, and confirm browser account handoffs for session authentication.
- [x] Request fresh Auth0 authentication after explicit sign-out on web and mobile.
- [x] Open mobile sign-in automatically and keep recovery actions available.
- [x] Sign out linked browser and app sessions together while preserving independent sessions.
- [x] Keep the current screen open and offer a retry when sign-out fails.
- [x] Offer a phone notification setup modal after mobile sign-in and preserve phone registrations on browser logout.
- [x] Capture the phone notification modal after sign-in in a mobile visual regression test.
- [x] Enable notifications directly from the phone setup modal.
- [x] Add native sign-in callback coverage and document hosted cookie redemption.
- [x] Present Auth0 and Camply session sign-in in the system authentication sheet on iOS and Custom Tabs on Android.
- [x] Document paired release staging, the one-time app migration, and separate verification criteria for core web access and native push. See the [release guide](operations/RELEASES.md#hosted-mobile-compatibility-and-migration).
- [ ] Record the verified iOS and Android support combinations and complete the hosted rollout and store release gates. See the [implementation tasks](specs/20261224-175134-mobile-backend-compatibility/tasks.md).

## Wilderness permit and tour monitoring

- [x] Draft the [feature specification](specs/20261227-032101-permit-monitoring/spec.md) and review its [requirements checklist](specs/20261227-032101-permit-monitoring/checklists/requirements.md).
- [x] Verify initial Recreation.gov coverage and document the GoingToCamp verification gap in [provider research](specs/20261227-032101-permit-monitoring/research.md). Complete the [implementation plan](specs/20261227-032101-permit-monitoring/plan.md).
- [x] Break down the pilot in the [implementation tasks](specs/20261227-032101-permit-monitoring/tasks.md).
- [x] Implement the Recreation.gov permit and tour pilot and verify both runtime paths with a test sender, including a populated PostgreSQL upgrade. [Validation](specs/20261227-032101-permit-monitoring/quickstart.md#local-verification)
- [x] Verify the populated PostgreSQL upgrade with the [Docker smoke in PR CI](https://github.com/juftin/camply-web/actions/runs/52119818646/job/161161834042).
- [x] Review and refresh the 14 [Explore snapshots](https://github.com/juftin/camply-web/actions/runs/52119818646/artifacts/17980491256) affected by the inventory selector.

- [x] Expand Explore to the full public Recreation.gov permit and tour catalog and enable watches for supported booking models. Verify partial refreshes, date-specific permit eligibility, tour parent correction, and mixed-validity search pages. See the [implementation tasks](specs/20261227-203947-recreation-catalog-expansion/tasks.md).

- [x] Verify public departure capacity before enrolling new tour listings and exercise installed standalone sync with a synthetic offering catalog.

- [x] Address permit and tour review findings for alert draining, bounded polling, watch enrollment, scan list queries, and malformed provider data.
- [x] Preserve scroll position when opening permit and tour monitoring setup.
- [x] Add Recreation.gov wilderness permit and scheduled tour support to the foreground CLI (`list-permits`, `permits`, `list-tours`, `tours`) with `version: 2` YAML configuration (`type: campsite | permit | tour`, `party_size`), shared client pooling, notifications, and JSON state-file deduplication. [Spec](specs/20261230-234000-cli-permits-tours/spec.md) | [Plan](specs/20261230-234000-cli-permits-tours/plan.md) | [Tasks](specs/20261230-234000-cli-permits-tours/tasks.md).

## Provider-specific booking rules & classification

- [x] Specify, plan, task out, and implement provider booking rules and classification: add nullable `scan_results.booking_rules` JSON/JSONB column (migration `a8b9c0d1e2f3`), enforce per-night `minimum_stays` and `max_stay` in `camply.db.availability` and real-time scanner fan-out, tag Florida State Parks' 10–11 month residency advance window (`"fl_resident_only"`) without dropping resident openings, improve Florida explicit electrical hookup classification with strict negation precedence, harden UseDirect facility URL builders (keeping verified booking-root fallback for Fairfax County, Oregon Metro, and Northern Territory), and add deterministic unit tests. [Spec](specs/20261225-032100-provider-booking-rules/spec.md) | [Plan](specs/20261225-032100-provider-booking-rules/plan.md) | [Tasks](specs/20261225-032100-provider-booking-rules/tasks.md).

## Campsite catalog & metadata ingestion

- [x] Specify, plan, task out, and implement the `campsites` database schema and bounded incremental ingestion across all 26 providers (reusing `list_campsites()`), soft deactivation on complete responses, failure preservation, verified campground facet rollups, `camply db campsites` CLI command, and opt-in non-blocking startup bootstrap (`CAMPLY_BOOTSTRAP_CATALOG_ON_START`). Explicitly excludes any campsite selection UI. [Spec](specs/20261224-190300-campsite-catalog-ingestion/spec.md) | [Plan](specs/20261224-190300-campsite-catalog-ingestion/plan.md) | [Tasks](specs/20261224-190300-campsite-catalog-ingestion/tasks.md).

## Notification onboarding & standalone configuration

- [x] Start all notification panels collapsed in Settings and onboarding. Add independent Configure and Hide controls for Mobile App and Browser & PWA, and keep delivery switches and enrollment status visible.
- [x] Let users choose a personal or deployment-provided Pushover application token in Notifications. Keep saved tokens private and apply the selected source to regular alerts and test sends. [Spec](specs/20261230-120000-pushover-app-token/spec.md) | [Plan](specs/20261230-120000-pushover-app-token/plan.md) | [Tasks](specs/20261230-120000-pushover-app-token/tasks.md).
- [x] Specify, plan, task out, and implement post-signup notification onboarding (`/onboarding/notifications`), standalone notification configuration (`/notifications`), slimmed Profile summary card (redirecting `/profile#notifications`), top header Notifications icon with amber dot, per-account session-dismissible `NotificationBanner`, `users.notification_onboarding_completed_at` migration with existing-account backfill, derived `MeResponse` readiness metadata (`notifications_configured`, `active_web_push_count`, `notification_onboarding_completed`, `pushover_configured`), `/notifications` test push route, updated OpenAPI types, tests, snapshots, and documentation. [Spec](specs/20261223-200623-notification-onboarding/spec.md) | [Plan](specs/20261223-200623-notification-onboarding/plan.md) | [Tasks](specs/20261223-200623-notification-onboarding/tasks.md).
- [x] Distinguish enrolled **Mobile App**, **PWA**, and **Browser** Web Push subscriptions with nullable `web_push_subscriptions.client_type` (server-authoritative classification, migration `b4d8e2c6a910`), per-type active counts on `MeResponse`, prominent enrolled status callouts, typed device rows and badges, context-aware extra-device CTAs, collapsed iOS install guidance when already enrolled, and updated visual baselines.
- [x] Support multiple devices and multiple simultaneous notification methods (`users.notification_providers` JSON array, migration `c9e3a5b7d102` widening `notification_outbox` uniqueness to `(detection_id, scan_id, channel, delivery_key)`): independent worker/outbox/area/Celery/admin-access fan-out, `NotificationTestRequest`, independent stacked method panels with per-method switches/save/test on `/notifications`, auto-enabling `web_push` on fresh device enrollment without clearing other methods while respecting paused channels on renewal, multi-method status summaries, tests, docs, and snapshots.
- [x] Encrypt stored user notification tokens (`pushover_token` and `ntfy_access_token`) at rest when `CAMPLY_ENCRYPTION_KEY` is set (authenticated Fernet encryption with `enc:v1:` prefix in `camply.notifications.token_crypto`, plaintext passthrough when unset with no warnings, migration `e5a1c2d3f4b5` widening token columns for ciphertext), legacy plaintext compatibility, masking in `GET /api/me` and `PATCH /api/me` with `pushover_token_configured` / `ntfy_access_token_configured` flags, preserve/replace/clear semantics across API and `NotificationSettings.tsx`, decryption in all sender paths (test notifications, admin access alerts, worker engine, outbox), regenerated OpenAPI schema, and updated tests and configuration docs.

## Custom error pages

- [x] Add Trailhead Field Guide custom error pages (`ErrorPage`, `ErrorBoundary`, `NotFound`) for 404, 403, 500, 503/offline, and missing-destination states across app routes, `AdminRoute`, `Campground`, `RecreationArea`, and `ScanDetail`, with full unit test coverage.

## Account and data deletion

- [x] Specify, plan, task out, and implement immediate self-service and administrator account and personal-data deletion across the full stack: non-PII `deleted_identities` tombstone table with 24h worker pruning, nullable `admin_audit_events.actor_id` (`ON DELETE SET NULL`) and cascading user-owned relations with Alembic SQLite/PostgreSQL migrations, optional Auth0 Management API v2 M2M identity deletion (`CAMPLY_AUTH0_MANAGEMENT_*`), `POST /api/me/delete` (including uninvited users in invite-only mode), `DELETE /api/admin/users/{user_id}` with self/bootstrap/last-admin guardrails and `user.delete` audit events, `<DeleteAccountSection>` confirmation flow, one-shot `Layout` notice, `/invite-only` profile link, Admin User Detail deletion & Audit Log `"Deleted administrator"` rendering, updated Privacy Policy / FAQ / user & configuration guides, and full backend/migration/frontend verification. [Spec](specs/20261215-044335-account-data-deletion/spec.md) | [Plan](specs/20261215-044335-account-data-deletion/plan.md) | [Tasks](specs/20261215-044335-account-data-deletion/tasks.md).
- [x] Refresh Playwright visual snapshot baselines (`admin-user-detail-*`, `early-access-*`, `faq-*`, `privacy-mobile-light`, `profile-*`) in `tests/frontend/snapshots/baselines/` using the pinned CI-rendered captures.
- [x] Simplify user-facing Auth0 messaging across account deletion copy (`DeleteAccountSection`, `Layout` deletion notice, `POST /api/me/delete` / `DELETE /api/admin/users/{user_id}` upstream deletion error), sign-out browser error (`useAuth`), FAQ, and Privacy Policy so behind-the-scenes Auth0 details stay out of camper-facing copy while preserving factual login-retention disclosures and operator/admin guidance.

## Admin UI revamp

- [x] Show the shared application header across admin pages with a labeled Admin drawer button in the same row on phones and tablets and the collapsible sidebar on desktop. Cover navigation with a regression test and refresh the affected admin snapshots.

- [x] Specify, plan, task out, and implement the full-stack Admin UI revamp: dedicated full-width `<AdminShell>` with collapsible grouped sidebar and live attention badges, **System Pulse** `/admin` overview (non-blocking health rollup, deduplication ratio, pending invites, 24h activity highlights), dedicated `/admin/metrics` workspace with tiered Recharts observability (`<AdminKpiStrip>`, `<AdminChartCard>`, theme-aware `<AdminChartTooltip>`, external `<AdminChartLegend>` with toggle/isolate/top-6 cap, `<AdminChartFocusDialog>`, per-chart accessible Table toggle, `<AdminSecondaryDiagnostics>` anomaly badges, and `<AdminProviderHealthTable>`), `camply_notification_outcomes_total` delivery failure tracking, focused Live Operations with dynamic multi-provider task filtering and legacy `?tab=` redirects, unified `<AdminFilterBar>` across Users/Invitations/Scans/Audit with scan free-text search, audit log filtering, DB-resolved provider display names everywhere, out-of-range pagination clamping, mobile Audit Log cards, updated visual baselines, and full quality gates. [Spec](specs/20261209-070152-admin-ui-revamp/spec.md) | [Plan](specs/20261209-070152-admin-ui-revamp/plan.md) | [Tasks](specs/20261209-070152-admin-ui-revamp/tasks.md).

## Scan expiration

- [x] Stop polling on the UTC checkout date and show expired scans in My Scans and scan detail. See the [specification](specs/20261208-153948-expire-scans/spec.md).

## Camply UI polish

- [x] Bring search forward on the homepage, reflow the live Explore map and results, surface openings in My Scans, and put actionable links first in Admin Overview. See the [specification](specs/20261205-184115-ui-polish/spec.md).
- [x] Center the homepage hero, restore campground browse shortcuts and practical feature copy, and serve a high-resolution Swiftcurrent Lake, Glacier National Park photograph.
- [x] Lighten the homepage photo overlay in both themes while retaining shade behind the headline and search controls.
- [x] Expand How It Works with a public Many Glacier example using the My Scans card and detail view. Demonstrate the provider handoff from sample results. Use the logo’s tent gold for the hero controls and “Sold-Out” text. Label the footer’s GitHub link “Built in Public.”
- [x] Show How It Works and Ethos in the desktop and mobile menus. Link to the collapsible FAQ from the compact footer. Bring the Ethos page from PR #412 in line with the other public pages and explain how reservation timing affects campers.
- [x] Hide Contact messaging from signed-out visitors while retaining public contact options.
- [x] Deliver signed-in Contact submissions to a private, paginated admin inbox. See the [messaging spec](specs/20261216-000000-user-admin-messaging/spec.md).
- [x] Support private threaded conversations between users and administrators. See the [conversation spec](specs/20261216-063000-message-threads/spec.md).
- [x] Let admins initiate private conversations and add searchable, sortable, filterable Profile and admin inboxes. See the [inbox spec](specs/20261216-073000-admin-started-conversations/spec.md).
- [x] Tighten the Contact page copy while keeping its form and contact options. Remove the extra link sections beneath the main content on public pages.
- [x] Share the app's light and dark palette and fonts with the documentation site.
- [x] Center the Providers introduction and restore Common Questions to How It Works.

## Encrypted native mobile push

- [x] Reuse Web Push subscriptions and the shared sender for native delivery through an attested Firebase relay in the hosted API. [Spec](specs/20261201-231200-mobile-native-notifications/spec.md) | [Plan](specs/20261201-231200-mobile-native-notifications/plan.md) | [Tasks](specs/20261201-231200-mobile-native-notifications/tasks.md).
- [x] Preserve device removal through renewal, keep relay identifiers out of request telemetry, and make Firebase Admin opt-in for the hosted image.
- [x] Require Firebase Android client configuration and the hosted push bridge origin when building signed Android releases.
- [x] Support Android-only relay deployments and publish a Firebase-enabled image with backend-only credential mounting.
- [x] Bound native device and delivery retention and document how hosted mobile push handles user data.
- [x] Lead alert setup with browser notifications and phone installation guidance from My Scans.
- [x] Wait for the hosted mobile bridge before checking native push support and distinguish a failed check from a build with push disabled.
- [ ] Configure iOS native push and verify enrollment, background delivery, and notification taps against the hosted relay on a physical iPhone.

## PWA Web Push notifications

- [x] Specify, plan, task out, and implement end-to-end PWA Web Push notifications with zero-config auto-generated VAPID keys: installable `manifest.webmanifest` with generated Camply PWA/Apple icons, non-intrusive `sw.js` Service Worker (no `fetch` interception, same-origin click navigation, Capacitor WebView skip), `web_push_vapid_keys` & `web_push_subscriptions` models + SQLite/PostgreSQL Alembic migration, optional `CAMPLY_VAPID_*` overrides, RFC 8291 (`aes128gcm`) + RFC 8292 (VAPID ES256) `WebPushProvider` with multi-device fan-out and `404`/`410` auto-pruning, full standalone/outbox/Celery/test/admin integration, `/api/me/web-push/*` endpoints, updated `NotificationSettings` UI with iOS Safari 2-step Add to Home Screen instructions, regenerated OpenAPI TypeScript schema, and full backend/frontend/packaging/docs verification. [Spec](specs/20261202-024400-pwa-web-push/spec.md) | [Plan](specs/20261202-024400-pwa-web-push/plan.md) | [Tasks](specs/20261202-024400-pwa-web-push/tasks.md).

## Found campsites UI rework

- [x] Specify, plan, task out, and implement the Found Campsites & Scan Detail UI rework: interactive availability calendar with single-night and check-in/check-out range filtering, deduplicated campsite cards with capability badges and inline stay expansion, Cards ↔ Sites × Dates Availability Grid view switcher with inline stay inspection, cohesive Scan Detail header consolidation, structured recreation-area coverage summary with relative timestamps, updated snapshot scenarios, and full Vitest/typecheck/lint coverage. [Spec](specs/20261122-140251-found-campsites-ui/spec.md) | [Plan](specs/20261122-140251-found-campsites-ui/plan.md) | [Tasks](specs/20261122-140251-found-campsites-ui/tasks.md).
- [x] Verify the Playwright baselines for scan detail, grid, pagination, and area scan detail. All 12 user-facing views matched in the CI-pinned Playwright image, so no baseline refresh was needed (T019/T023).
- [x] Accept the two reviewed mobile grid renderings observed in pinned CI while retaining normal regression thresholds.

## CLI YAML configuration

- [x] Specify, plan, and implement `camply campsites --yaml-config` with strict validation, shared defaults, concurrent provider searches, per-search alert history, and single-pass JSON results. Verify the CLI on Python 3.11 and 3.14 and exercise the installed base wheel against synthetic providers and notification delivery. [Spec](specs/20261121-153915-cli-yaml-config/spec.md) | [Tasks](specs/20261121-153915-cli-yaml-config/tasks.md) | [CLI guide](cli.md#run-multiple-searches-from-a-yaml-file).

## CLI full-stack parity

- [x] Specify, clarify, plan, and task out stateless CLI full-stack parity in [spec](specs/20261117-193928-cli-fullstack-parity/spec.md), [plan](specs/20261117-193928-cli-fullstack-parity/plan.md), and [tasks](specs/20261117-193928-cli-fullstack-parity/tasks.md); add deferred database saved-scan CRUD and multi-provider YAML configuration to [docs/PLAN.md](PLAN.md).
- [x] Implement site/equipment/campsite-ID filtering (`--campsite-type`, `--electric`, `--accessible`, `--rv-length`, `--campsite`) and provider filter capability reporting, stateless Pushover/ntfy notifications (`--notifications`, `camply test-notifications`, and `PUSHOVER_*` / `NTFY_*` environment variables) with in-memory and `--state-file` deduplication, live discovery `--limit` pagination (`1`–`500`), canonical provider names in `camply db metadata`, and `--search-once`, `--interval`, and `--json` stdout formatting with unit, CLI, and installed base-wheel regression tests.

## Documentation rework

- [x] Capture additional roadmap work for notification onboarding, account/data deletion, provider enrichment and direct Recreation.gov links, stale availability messaging, documentation quality, app error pages, security and abuse protection, mobile releases, tooling, deployment integrations, and pre-cutover cleanup.
- [x] Specify, clarify, plan, and task out the four-perspective documentation rework (`User Documentation`, `Self-Hosting`, `Technical and Architectural Documentation`, `Technical Reference`) with a collapsible sidebar (User and Self-Hosting expanded by default) and human-readable editorial standard in [the documentation rework spec](specs/20261116-171913-docs-rework/spec.md).
- [x] Reorganize `docs/.vitepress/config.ts` with a 4-item navbar, unified collapsible sidebar, client-side Mermaid diagram rendering, dedicated [license](license.md) page, and search exclusion/ranking for internal specs/checklists/agent docs; consolidate and rewrite User Documentation, Self-Hosting, Technical & Architectural Documentation, Technical Reference, and `README.md`; verify link/editorial/search hygiene and bundled `/docs/` packaging checks.
- [x] Overhaul user and self-hosting documentation: add dedicated [Supported providers](providers.md) and [CLI YAML configuration](cli-yaml.md) guides, rewrite web/CLI/self-hosting docs with verified desktop UI screenshots and copy-pasteable recipes, sync VictoriaMetrics/SemVer Helm/configuration references, tighten operations and architecture prose, enable VitePress `outline` and `editLink`, and add automated drift and paragraph-length guards in `tests/docs/test_docs.py`.

## Recreation-area monitoring

- [x] Specify one saved scan for all eligible campgrounds or a selected subset within one recreation area, including membership changes, attributed results, notifications, shared polling, lifecycle, and compatibility; validate the [specification](specs/20261115-200611-recreation-area-monitoring/spec.md) against its [requirements checklist](specs/20261115-200611-recreation-area-monitoring/checklists/requirements.md).
- [x] Complete clarification review, [technical planning](specs/20261115-200611-recreation-area-monitoring/plan.md), research/data/contracts, the reviewer-owned [monitoring checklist](specs/20261115-200611-recreation-area-monitoring/checklists/monitoring.md), and dependency-ordered [implementation tasks](specs/20261115-200611-recreation-area-monitoring/tasks.md).
- [x] Implement recreation-area monitoring and selected-campground coverage, verify local unit/router/worker/frontend/packaging/standalone/snapshot acceptance suites, update architecture docs, and complete convergence (Docker-only PostgreSQL/admin container smokes remain for CI where Docker is available).

## Legacy CLI parity

- [x] Restore `camply tui` as an optional Trogon interface for the v2 CLI, including lazy search and nested commands. [CLI guide](cli.md#interactive-terminal-ui).
- [x] Audit legacy `juftin/camply` v0.34.4 CLI commands, options, YAML/configuration, providers, deployment IDs and notifications; map replacements and gaps in the [baseline inventory](specs/20261110-005958-cli-parity/legacy-audit.md).
- [x] Write the [parity specification](specs/20261110-005958-cli-parity/spec.md), [design outline](specs/20261110-005958-cli-parity/plan.md), [delivery backlog](specs/20261110-005958-cli-parity/tasks.md) and [readiness checklist](specs/20261110-005958-cli-parity/checklists/requirements.md).
- [x] Narrow initial CLI scope and track D01–D13 as [deferred TODOs](specs/20261110-005958-cli-parity/tasks.md#deferred-todo-registry), including site listing/selection, full notification/campground parity, YAML, permits, equipment, TUI, Rich-click, configure, notification caps and offline history.
- [x] Address command-contract and test-coverage review gaps: specify option precedence/repeatability, exact campground lookup and real installed-command monitoring/cancellation acceptance gates. Keep initial CLI output console-only; defer Pushover and all external notification setup/delivery.
- [x] Restore current-provider discovery and campground-based availability through shared base-only capabilities: exact metadata lookup, complete area expansion, paired date/day matching, continuous console output and cancellation cleanup.
- [x] Verify initial CLI acceptance with full test/lint/type/docs gates and installed wheel/sdist checks on Python 3.11/3.14; keep all D01–D13 deferred.
- [x] Separate CLI commands/groups into dedicated modules, centralize reusable options and share discovery/output/execution helpers while preserving lazy imports and command behavior.
- [x] Add `camply` v1-style Rich CLI logging (`CAMPLY` log level, welcome/exit banners, debug diagnostics, `CAMPLY_LOG_HANDLER=python` fallback, and stdout/stderr stream separation), log provider/discovery/availability results in classic `camply` emoji hierarchy (`⛰`, `🏕`, `📅`, `🔗`) without truncation, and verify CLI terminal screenshots in Chromium and `pytest`.
- [x] Stabilize snapshot capture by waiting for visible image/font readiness, cover delayed lazy-image loading without network-idle waits, and refresh the complete desktop light profile baseline from macOS CI.
- [x] Finalize CLI parity and modern ergonomics: add `camply list-campsites` and provider site-catalog APIs across all 26 providers (`D01`), refine watch lifecycle (`--search-once`, `--stop-on-match`, transient-error retry resilience, and automatic date-expiry stop; drop legacy `--continuous` / `--search-forever`, `D11`), replace `--notify-first-try` with `--max-notifications` and overflow summary alerts (`D12`), add zero-dependency `webhook`, `discord`, `slack`, and `telegram` CLI notification channels (with YAML schema support), and explicitly drop legacy `tui` (`D08`), `rich-click` (`D09`), and `configure`/`.camply` (`D10`).

## Destination enrichment research

- [x] Start bounded enrichment after successful provider catalog syncs in both runtimes and use a 28-day details cache to reduce repeat upstream requests. See the [catalog-triggered enrichment plan](specs/20261217-000000-catalog-triggered-enrichment/plan.md).
- [x] Run weekly full catalog imports, check daily for due metadata, and gate startup sync on an empty catalog. Page due campsite discovery and coalesce notification wake-ups. See the [worker efficiency plan](specs/20261231-060000-worker-efficiency/plan.md).
- [x] Retain verified UseDirect grid maps and cache confirmed photo misses for at least 90 days. Publish GoingToCamp catalog galleries and visitor details for all 14 deployments.

- [x] Exclude placeholder `0/0` coordinates from campground and recreation-area detail maps; let campgrounds and related pins inherit their recreation area's complete coordinate pair when their own location is unusable, preserving valid equator/prime-meridian locations and detail content with regression tests.
- [x] Align the opt-in map browser smoke fixtures with coordinate validation; verify real browser fallback for placeholder, missing, and invalid campground coordinates and omitted maps when neither location is usable.
- [x] Replace destination photo grids with an Embla carousel supporting overlaid controls, keyboard, swipe/drag, reduced motion, captions without credit/source lines, and a photo count shown only in the opened viewer; move the renamed “Know before you go” section below the overview/map on both pages. See the [UI/UX plan](specs/20261114-141003-campground-enrichment/ui-ux.md).
- [x] Review the ten carousel captures from macOS PR CI and align their visual baselines with the CI platform while retaining the 78 other views and existing comparison thresholds. See the [validation report](specs/20261114-141003-campground-enrichment/validation.md#carousel-pr-ci-follow-up).
- [x] Fix enrichment rollout beyond the initial 100 destinations with independent periodic discovery and bounded continuations in both runtimes; add backlog, recovery, and client-lifecycle regressions. See the [rollout plan](specs/20261114-164211-enrichment-rollout/plan.md).

- [x] Audit retained metadata and verify upstream enrichment sources; document Recreation.gov export/media and California park-information evidence, access limitations, and a [phased implementation proposal](specs/20261114-141003-campground-enrichment/plan.md).
- [x] Expand the [provider research matrix](specs/20261114-141003-campground-enrichment/provider-matrix.md) across all ten UseDirect deployments, verified ReserveAmerica galleries/details, and Washington's official operator-site gallery; identify placeholder URLs, missing assets, photo scope, and remaining native GoingToCamp access limits.
- [x] Implement cached destination photos and practical details for Recreation.gov, all ten UseDirect deployments, and ReserveAmerica; add portable JSON persistence/migration, bounded seven-day refreshes with failure retention and retry continuation, detail-only API responses, accessible galleries, provenance, synthetic regressions, and enriched visual baselines. See the [feature plan](specs/20261114-141003-campground-enrichment/plan.md).
- [x] Review the 12 affected macOS visual captures and align their baselines with the CI platform; verify live PostgreSQL upgrade/downgrade/re-upgrade in PR CI. See the [validation report](specs/20261114-141003-campground-enrichment/validation.md).

---

## 🛠️ Phase 1: Smart Poller & Single-Scan MVP (Current Focus)

### 1.1 Data Layer (`backend/src/camply/db`)

- [x] T1.1.1 Implement `User` model with invitation eligibility (API/model `is_invited`, existing column `is_early_access_user`).
- [x] T1.1.2 Implement `UniqueTarget` model with unique hashing and composite keys.
- [x] T1.1.3 Implement `UserScan` model with user-specific filters.
- [x] T1.1.4 Implement `ScanResult` model for availability caching.
- [x] T1.1.5 Create and run the initial Alembic migration.
- [x] T1.1.6 **Testing**: Write unit tests for models and unique constraint validations.

### 1.2 Provider Engine (`backend/src/camply/providers`)

- [x] T1.2.1 Define the `BaseProvider` ABC with standardized `find_availabilities` and `sync_metadata`.
- [x] T1.2.2 Implement `CampsiteDTO` (Pydantic v2) for unified data transfer.
- [x] T1.2.3 Migrate `recreation_dot_gov` logic from legacy CLI to new structure.
- [x] T1.2.4 Implement the first `sync_metadata` for `recreation_dot_gov` (Facilities/Rec Areas).
- [x] T1.2.5 **Testing**: Write integration tests using `pytest-vcr` for `recreation_dot_gov`.

### 1.3 Celery Worker & Infrastructure

- [x] T1.3.1 Update `docker-compose.yaml` with Valkey and Celery services.
- [x] T1.3.2 Add worker management tasks (`worker:dev`, `worker:beat`) to `backend/Taskfile.yaml`.
- [x] T1.3.3 Setup Celery/Valkey connection in `backend` app.
- [x] T1.3.4 Implement the `heartbeat` (beat) scheduler logic for `unique_targets`.
- [x] T1.3.5 Implement the `camply.search.check_campsite_availability` task in Celery.
- [x] T1.3.6 Implement the `camply.notifications.send_pushover_notification` task.
- [x] T1.3.7 Integrate `Sentry` for background task error tracking.
- [x] T1.3.8 **Testing**: Write integration tests for the Celery task lifecycle and de-duplication logic.
- [x] T1.3.9 Configure heartbeat search polling interval to default to 5 minutes (300s) and support customization via `CAMPLY_HEARTBEAT_INTERVAL`.
- [x] T1.3.10 Default to one new-opening summary per saved scan/check linking to Camply results; support configurable individual booking-link alerts for local deployments and preserve unchanged-opening suppression. See [campsite alerts plan](specs/20261025-142556-campsite-alerts/plan.md).

### 1.4 API & Frontend Foundation

- [x] T1.4.1 Create FastAPI search endpoints (`/api/v1/search`) using existing logic.
- [x] T1.4.2 Create scan management endpoints (`POST /api/v1/scans`, `GET /api/v1/scans`).
- [x] T1.4.3 Refactor existing React frontend to support toggleable Auth0 authentication.
- [x] T1.4.4 Offer owner-selected `none`, in-app `session`, and `auth0` modes independently of the environment; never use HTTP Basic authentication.
- [x] T1.4.5 Setup automated OpenAPI TypeScript client generation and TanStack Query.
- [x] T1.4.6 Implement the `Dashboard` page (`/dashboard`) for scan management.
- [x] T1.4.7 Build the `ScanForm` component using Shadcn/UI and React Hook Form.
- [x] T1.4.8 Connect the existing `SearchBar` to the `ScanForm` flow.
- [x] T1.4.9 Implement the optional invite-only gate UI.
- [x] Show the invitation requirement before Auth0 sign-up and automatically create a linked early-access request on the first verified sign-in.
- [x] T1.4.10 **Testing**: Write backend API tests (`pytest`) and frontend component tests (`vitest`). _(✅ 16 backend + 13 frontend tests passing)_
- [x] T1.4.11 **UI Snapshots & Feedback Loop**: Implement automated UI snapshot capture across 40 viewports/routes/themes, visual diffing, and Markdown/HTML reporting (`task snapshot`, `task snapshot:update`, `task snapshot:check`). Automate visual snapshot CI gate with Playwright artifact reporting, enforce deterministic test clocks, and provide comprehensive Vitest component DOM snapshot coverage (31 component test variants).
- [x] T1.4.11a Provide a local HTML comparison gallery linked to before/after PNG files, side-by-side, reveal-slider and diff views, search/status filters, pre-update baseline preservation, report-only regeneration and offline browser verification. See [snapshot gallery plan](specs/20261025-162334-snapshot-gallery/plan.md).
- [x] T1.4.11b Prevent map snapshot navigation from waiting on background network traffic; wait for search results, rendered maps and loaded markers, with a browser regression covering an indefinitely pending request.
- [x] T1.4.11c Improve visual regression and DOM snapshot determinism: enforce UTC timezone in test setup, and pin US English locale and device scale factor in browser context.
- [x] T1.4.11d Accelerate UI snapshot execution with parallel worker concurrency, scenario filtering (`--filter`), DOM-mount navigation without `networkidle` pauses, isolated default port (`5197`), and clean process-group shutdown.
- [x] T1.4.12 Migrate frontend dependency management to pinned pnpm with an imported lockfile; update Task workflows, CI caching, Docker builds, scripts, formatting hooks, and setup documentation.
- [x] T1.4.13 Migrate frontend tooling to Oxlint, Oxfmt, Vite 8, Vitest 5, and native TypeScript 7; align Node 24 across environments and preserve eager page imports.
- [x] T1.4.14 Make plain `task` list available workflows without installing dependencies.
- [x] T1.4.15 Refine DatePicker component and date range synchronization (anchor check-out to check-in, popover calendar, quick duration presets).
- [x] T1.4.16 Add scan editing from dashboard cards and detail pages, safely relink de-duplicated targets, and fix delete navigation, pending state, and failure feedback. Cover form lifecycle, ownership, duplicate validation, and shared-target isolation; see [scan editing plan](specs/20261014-005019-scan-editing/plan.md).
- [x] T1.4.17 Gate Ethos and Contribute behind `VITE_ENABLE_COMMUNITY_PAGES`, disabled by default; hide related navigation and links, redirect disabled routes home, and document frontend/Docker configuration with regression coverage.
- [x] T1.4.18 Replace placeholder branding with the original camply artwork: horizontal and stacked logos with the title, tent-and-trees artwork without the title, light/dark variants, branded favicons, and the Recreation.gov provider logo. Add the supplied portrait to Meet Justin and preview all logo variations in the design system catalog; see the [branding plan](specs/20261016-052850-branding/plan.md).
- [x] Add a day-to-night camply logo animation to the branding assets in standalone HTML and looping GIF formats.
- [x] Roll out the new tent and evergreen artwork across the app, README, docs, browser favicons, install icons, and push notifications.
- [x] T1.4.19 Show searchable matching campsite details, consecutive available stays and booking actions; align API/dashboard counts with notification filters, persist provider site attributes, preserve notification destinations through login, and cover desktop/mobile themes. See [campsite alerts plan](specs/20261025-142556-campsite-alerts/plan.md).
- [x] Explain sign-in before scan setup and reopen the selected campground or recreation area after session or Auth0 login, preserving the return URL.
- [x] T1.4.19a Group identical stay dates into collapsible sections with compact campsite rows, unique-site counts, search and date/stay-length sorting; surface scan context and a separate full-campground provider link. Verify grouping and navigation regressions plus desktop/mobile themes.
- [x] T1.4.20 Collapse dashboard scans into campground groups, paginate each stay-date group at five campsites per page, and expire past/out-of-range nights before matching saved stays in the API and alerts. Cover successful availability removal and preservation on provider errors; see [compact results plan](specs/20261028-054322-compact-results/plan.md).
- [x] T1.4.21 Apply the Campfire Tent light and dark palettes and Explore map pin colors. Serve Bitter and Source Sans 3 locally and refresh the Playwright visual baselines.

### 1.5 Governance & Licensing

- [x] T1.5.1 Research and select an open-source copyleft license (GNU AGPLv3).
- [x] T1.5.2 Update `LICENSE` file and repository headers to reflect new terms.

---

## 🛠️ Phase 2: Auth0 & Optional Invite-Only Access

### 2.1 Authentication & Profile

- [x] T2.1.1 Configure Auth0 backend integration (JWT validation).
- [x] T2.1.2 Enforce optional invitation eligibility on every scan endpoint.
- [x] T2.1.3 Configure Auth0 frontend integration with the backend API audience and mode-aware signup.
- [x] T2.1.4 Build the User Profile page for Pushover key management.
- [x] T2.1.7 Add in-app shared-account login/logout with signed, expiring HTTP-only cookies and CSRF protection; remove Basic credentials, challenges, and configuration.
- [x] T2.1.8 Verify auth navigation and Auth0 callback URLs with both root and repository-subpath base URLs, including the GitHub CI environment.
- [x] T2.1.9 Confirm the browser session after password login before opening the dashboard; avoid retrying scan requests denied with 401/403 and clear cached session/scan data on a scan query's 401 to return to sign-in.
- [x] T2.1.10 Verify scan session authentication over secure HTTPS; add a Cloudflare Pages `/api` proxy preserving session/CSRF cookies, with transport regressions and deployment instructions for cross-site backends.
- [x] T2.1.11 Trust HTTPS deployment-hash and branch-alias origins for the camply Cloudflare Pages project in CORS and password login; test rejection of unrelated projects and lookalike domains.
- [x] T2.1.12 Rebuild images on Compose startup and provide local Docker defaults for password sessions, including HTTP cookie settings.
- [x] T2.1.13 Support administrator creation of users and initial passwords in session auth mode, with optional forced password change on first sign-in (`must_change_password`).
- [x] T2.1.14 Enforce forced password change on sign-in across backend APIs and frontend protected/admin routes, allowing users to update their password via `POST /api/change-password`.
- [x] T2.1.15 Allow administrators to promote/demote administrator privileges and reset user passwords with forced rotation on subsequent sign-in via the UI.
- [x] T2.1.16 Revoke previous sessions on password reset/change, refresh the changing browser's cookies, honor stored bootstrap credentials and roles, and restrict password-change flags to session mode; cover these transitions with regression tests.
- [x] T2.1.17 Review and refresh user-management visual baselines for the create/reset actions, password-change status, and administrator role controls; verify all 40 snapshot scenarios.
- [x] T2.1.18 Generate secure random passwords in all admin create/reset dialogs, reveal them while the dialog is open with a copy action, and discard them on close or success; verify lifecycle, clipboard failures, and desktop/mobile/dark visual coverage.

### 2.2 Access Control

- [x] T2.1.5 Gate dashboard and scan-detail routes for uninvited users when invite-only access is enabled.
- [x] T2.1.6 Collect pending invitation requests (email collection only).
- [x] Add invitation approval/revocation and safe matching to verified identities via `/admin/invitations` review, user `is_invited` toggles, and verified Auth0 sign-in/email-change matching.
- [x] Deliver invitation notifications without email via best-effort admin ntfy/Pushover alerts on new access requests and in-app `/invite-only` requester status updates.

### 2.3 Email & Account Linking

- [x] T2.3.1 Define trusted email provisioning (verified Auth0 claims or server-side profile retrieval); keep the identity subject separate from the email address.
- [x] T2.3.2 Synchronize verified email changes without losing invitation eligibility, scans, or notification preferences.
- [x] T2.3.3 Define explicit account-linking rules that require proof of ownership; do not automatically merge identities solely because their emails match.
- [x] T2.3.4 Handle duplicate-email conflicts and concurrent provisioning without server errors; test missing/unverified emails, email changes, and multiple identities sharing an email.

### 2.4 Token Expiry & Session Recovery

- [x] T2.4.1 Surface token acquisition failures and distinguish expired sessions, authentication failures, and temporary identity-provider outages.
- [x] T2.4.2 Define bounded renewal/retry behavior for expired tokens and require sign-in when renewal is unavailable; prevent redirect/retry loops and automatic replay of unsafe mutations.
- [x] T2.4.3 Test Auth0 expiry during an active session, renewal success/failure, revoked sessions, and account switching; verify protected queries wait for authentication and user caches clear on logout.

### 2.5 Token Storage

- [x] T2.5.0 Use HTTP-only signed cookies for in-app password sessions; test expiry, tampering, CSRF, cookie flags, and invalidation after credential changes.
- [x] T2.5.1 Review Auth0 browser token storage and choose between SDK memory storage and server-managed sessions; document refresh persistence and browser compatibility tradeoffs.
- [x] T2.5.2 Implement the chosen storage strategy, including token lifetime/renewal settings and, if cookies are used, secure cookie attributes and CSRF protection.
- [x] T2.5.3 Test page reloads, multiple tabs, logout, and session expiry; verify credentials/tokens do not appear in application logs or unintended persistent storage.

- [x] T2.5.4 Add individual server-side revocation for password sessions (`UserSession` persistence, `GET/DELETE /api/me/sessions`, and the profile Active Sessions UI).

### 2.6 Signed JWT Verification Tests

- [x] T2.6.1 Generate synthetic RSA keys and signed JWTs in tests; exercise the real verifier while mocking only JWKS transport, without live Auth0 credentials.
- [x] T2.6.2 Explicitly require expiration and a nonempty subject; test valid tokens, expired tokens, missing claims, incorrect issuer/audience, tampered signatures, and disallowed algorithms.
- [x] T2.6.3 Test JWKS caching, key rotation, unknown key IDs, and JWKS outages; distinguish invalid credentials from temporary verification-service failures.
- [x] T2.6.4 Exercise signed-token API requests to verify user provisioning, scan ownership isolation, and optional invitation enforcement.

---

## 🛠️ Phase 3: Provider Parity & Advanced Features

### Admin UI ✅

Implementation specification and tasks: [Admin UI plan](specs/20261013-032156-admin-ui/plan.md).

- [x] Add administrator authorization and scanning suspension while preserving login and saved scan state.
- [x] Build user, scan, and shared-target administration with audited changes.
- [x] Add backend-only, read-only Celery/Valkey visibility and bounded recent task outcomes.
- [x] Add user, scan, lookup-request, and operational trend graphs through backend Prometheus aggregates.
- [x] Replace all relevant Grafana dashboard capabilities with native admin monitoring and remove Grafana deployment/provisioning.
- [x] Build admin frontend routes and verify authorization, suspension, shared targets, and operations outages.
- [x] Integrate current session/invitation authentication and capture deterministic admin screenshots across desktop/mobile and light/dark views.
- [x] Integrate pnpm tooling and local Docker session fixes while preserving scan suspension controls.
- [x] Repair admin contracts, active-target labels, distinct trend series, outage/stale states, mutation feedback/cache refresh, pagination, and shareable investigation filters.
- [x] Generate admin types from OpenAPI and enforce contract drift checks in CI.
- [x] Preserve unknown monitoring values, distinct task attempts and retry outcomes; enforce history retention and add live admin smoke verification in CI.
- [x] Clarify admin scan settings and eligibility, shared-target scan counts, chart units/time zones/legends, and percentile explanations; verify readable charts and tables.
- [x] Update architecture documentation and pass implementation quality gates.
- [x] Add provider metadata synchronization trigger to the Admin Operations UI and CLI (`--provider-id all`).

### Recreation.gov permit and tour monitoring

- [x] Implement Desolation Wilderness overnight-zone and Mammoth Cave Broadway Tour discovery, monitoring, and alerts.
- [x] Verify shared permit snapshot coverage, typed scan responses, runtime recovery, and populated database upgrades.
- [x] Complete the [pilot release gates](specs/20261227-032101-permit-monitoring/tasks.md#phase-8-convergence).

### 3.1 Migration

- [x] Remove the deprecated `cli/` application after migrating provider functionality to `backend/packages/providers`.
- [x] T3.1.1 Migrate `usedirect` (all 10 verified live deployments: California, Florida, Virginia, Minnesota, Ohio, Arizona, Missouri, Fairfax County, Oregon Metro, Northern Territory).
- [x] T3.1.1a Implement ReserveCalifornia on the current Tyler RDR API: async scans, metadata/search ingestion, seed migration, modern booking links, and synthetic HTTP/database regressions. Source models now share the UseDirect package.
- [x] T3.1.1b Extract the async UseDirect ABC and implement verified Florida, Virginia, Minnesota, Ohio, Arizona, Missouri, Fairfax County, Oregon Metro, and Northern Territory variations with independent metadata sync, stable seeds, booking routes, and provider-isolation regressions.
- [x] Update Oregon Metro to its current Tyler RDR host and verify its live catalog endpoints.
- [x] T3.1.1c Verify Alabama State Parks (`https://reserve.alapark.com`); migrated off UseDirect/RDR to **Itinio** (closed out of UseDirect scope). See [provider TODOs](specs/20261013-133646-usedirect-providers/TODO.md).
- [x] T3.1.1d Verify Maricopa County Parks (`https://www.exploremaricopacountyparks.org/`); migrated off UseDirect/RDR to **Cedar** (closed out of UseDirect scope). See [provider TODOs](specs/20261013-133646-usedirect-providers/TODO.md).
- [x] T3.1.2 Migrate `going_to_camp` (all 14 verified live deployments registered).
- [x] T3.1.2a Re-engineer the async `GoingToCampProvider` ABC (dynamic nightly booking/resource categories, bulk resource metadata, 60-night map availability BFS traversal, multi-category equipment and filterable attribute decoding) and implement `WashingtonStateParksProvider` (`https://washington.goingtocamp.com`, ID 12) with seed migration, deep links, and synthetic HTTP/VCR/database regressions. See [GoingToCamp plan](specs/20261106-035753-going-to-camp/plan.md) and [deployment verification](specs/20261106-035753-going-to-camp/TODO.md).
- [x] T3.1.2b Verify all remaining GoingToCamp candidates and register the 13 live deployments (Wisconsin, Michigan, Tacoma Power, Parks Canada, BC Parks, Ontario Parks, Nova Scotia, Manitoba, Newfoundland & Labrador, Gatineau Park, Long Point, Maitland Valley, St. Clair; IDs 14–26) with seed migration and registry/state regressions; close out Maryland DNR (ReserveAmerica/Aspira), New Brunswick (custom), Algonquin Highlands (`algonquinhighlands.ca`), and Saugeen Valley (`saugeenconservation.ca`) as non-GoingToCamp.
- [x] T3.1.3 Skip `xanterra` (Yellowstone, etc.) as its campsites are moving to Recreation.gov.

### 3.2 Advanced Search

- [x] T3.2.1 Implement electric hookup and ADA accessibility filters, multi-criteria search, facets, and pagination (`/api/search/explore`, `SearchPage`).
- [x] Default Campgrounds, Wilderness Permits, and Tickets and Tours to **Reservable** with an opt-out. Apply the campground filter to list, facets, and map queries, and use published season information where available. See the [specification](specs/20261229-183149-reservable-listing-filters/spec.md).
- [x] Add a filtered map for Wilderness Permits and Tickets and Tours with grouped pins, recreation-area fallback coordinates, and pin-specific listings. See the [specification](specs/20261229-213622-permit-tour-maps/spec.md).
- [x] T3.2.1a Keep discovery in PostgreSQL with indexed weighted full-text and per-token typo matching, exact-name ranking, deterministic pagination, lightweight autocomplete, and live Explore typing/filtering with URL navigation and cancellation. Verify migrations and real PostgreSQL query plans in CI; see [search plan](specs/20261014-044613-live-search/plan.md).
- [x] T3.2.1b Populate discovery amenity and RV metadata from provider catalogs (`campgrounds` -> `search`, including Explore ADA filter parity); see [equipment filtering spec](specs/20261116-052724-equipment-metadata-filtering/spec.md) and [plan](specs/20261116-052724-equipment-metadata-filtering/plan.md).
- [x] T3.2.2 Implement equipment length (RV/Trailer) and ADA accessibility validation across providers, saved scans, worker/alerts, API, and UI; see [equipment filtering tasks](specs/20261116-052724-equipment-metadata-filtering/tasks.md).
- [x] T3.2.3 Implement minimum stay requirement (X nights) in poller logic (provider-specific booking rules tracked in [the roadmap](PLAN.md)).
- [x] T3.2.4 Specify recurring nights-of-the-week selection for saved web scans with existing CLI day/weekend parity, stay-length semantics, validation, and consistent results/alerts; see the [night-selection specification](specs/20261115-104517-weekday-night-filter/spec.md).
- [x] T3.2.5 Plan, implement and verify saved night preferences, accessible web selection/editing, consistent results and notification delivery in both runtimes, and CLI parity; see the [night-selection plan](specs/20261115-104517-weekday-night-filter/plan.md) and [completed tasks](specs/20261115-104517-weekday-night-filter/tasks.md).
- [x] T3.2.5a Review and align affected scan and design-preview visual baselines with CI captures, including the scan-card night preference badge.

### 3.3 Open-Source Maps & Explore Discovery

Feature specification: [Open-Source Maps & Explore Map View](specs/20261014-223122-open-source-explore-maps/spec.md).

- [x] T3.3.1 Specify replacement of proprietary maps and Explore discovery across all filtered results, including acceptance scenarios and a specification quality checklist.
- [x] T3.3.2 Complete the [technical plan](specs/20261014-223122-open-source-explore-maps/plan.md), selecting MapLibre GL JS, a keyless OpenStreetMap default, configurable raster sources, and bounded map/group-member contracts.
- [x] T3.3.2a Generate dependency-ordered [implementation tasks](specs/20261014-223122-open-source-explore-maps/tasks.md) for the mapping plan, including story acceptance checks and live database/browser validation.
- [x] T3.3.3 Replace existing detail maps and add responsive Explore mapping with a collapsible map stacked above the list, filter parity, pagination-independent discovery, and detail/monitor actions.
- [x] T3.3.4 Verify coordinate handling, overlapping/provider-qualified identities, loading and failure recovery, navigation, accessibility, performance, and visual coverage; update mapping setup documentation.
- [x] T3.3.5 Remove the redundant matching-locations/in-view count above Explore's map and refresh visual coverage.
- [x] T3.3.7 Link Explore map zoom/pan to paginated list bounds, initialize unfiltered visits from approximate IP location with fallback, and show hover/focus marker information; see [interaction plan](specs/20261016-001650-map-list-interaction/plan.md).
- [x] T3.3.8 Refresh Explore list results during continuous map movement, including camera events without DOM metadata; verify with an unreleased browser drag.
- [x] T3.3.9 Wait for a narrowed Explore response when verifying animated zooms, allowing intermediate camera responses while still requiring fewer matching results.
- [x] T3.3.6 Replace OpenStreetMap's public raster tile server as the default basemap with OpenFreeMap vector styles (`VITE_MAP_STYLE_URL` defaulting to `https://tiles.openfreemap.org/styles/liberty`) at $0/month with zero additional infrastructure, while preserving backwards-compatible custom raster overrides (`VITE_MAP_TILE_URL` + `VITE_MAP_ATTRIBUTION_*`) and offline-safe automated verification; see [OpenFreeMap tiles spec](specs/20261127-143403-openfreemap-production-tiles/spec.md) and [plan](specs/20261127-143403-openfreemap-production-tiles/plan.md).

---

## 🛠️ Phase 4: Scale, Polish, & Infrastructure

### 4.1 Stability

- [x] Keep the scan editor usable when browser translation rewrites the submit label.
- [ ] T4.1.1 Implement proxy rotation logic for provider requests.
- [x] Add [shared provider cooldown and pacing](specs/20261214-034800-provider-cooldown/spec.md).
- [x] T4.1.2 Implement backoff/retry strategy for provider API failures.
- [x] T4.1.3 Setup Prometheus-backed native Admin UI monitoring for scan success metrics (Grafana replaced).

### 4.2 Deployment

- [x] Specify and plan the root project layout, complete frontend-bearing wheel/sdist builds, consolidated Docker/Compose, packaged Gunicorn, nested Pages/Wrangler tooling, and Spec-Kit documentation migration; see [root layout specification](specs/20261030-231534-root-project-layout/spec.md) and [implementation plan](specs/20261030-231534-root-project-layout/plan.md).
- [x] Implement and verify [the root project layout plan](specs/20261030-231534-root-project-layout/plan.md), including the constitution directory amendment and all packaging/deployment/Spec-Kit acceptance checks.

- [x] T4.2.1 Add separate release/publish workflows with CI-gated Gitmoji semantic releases using the shared cookiecutter infrastructure and the existing App through `APP_ID`/`APP_PRIVATE_KEY`, synchronized application build versions, full-version/major-alias GHCR images, latest images for successful main builds, Git major aliases via semantic-release-major-tag, workspace sdists attached to releases, publication regression checks, and [release operations documentation](operations/RELEASES.md); see the [release plan](specs/20261027-223723-release-ci/plan.md).
- [x] Run CI Taskfile jobs and Pages deployments through repository-local composite actions.
- [x] Use ty for the backend type check and the official Release Drafter actions with vendored Gitmoji rules for PR labeling, PR validation, and manually published GitHub releases.
- [x] Add a Capacitor badge to the README.
- [x] Publish CI JUnit test summaries, frontend Vitest coverage, and downloadable test artifacts in Actions. Exercise the Pages integration check in CI.
- [x] T4.2.2 Specify and plan consolidation into one `camply` Python distribution with internal subpackages and optional runtime extras; see the [package migration plan](specs/20261029-024929-python-package/plan.md). CLI implementation, local scheduling, UI bundling, and PyPI publication are excluded.
- [x] T4.2.2a Resolve the migration's Python policy (`>=3.11` support; 3.14 development/primary CI/Docker/release defaults), align extras/tooling task order, and add a [requirements and acceptance checklist](specs/20261029-024929-python-package/checklists/requirements.md).
- [x] T4.2.3 Consolidate workspace members into `backend/src/camply/`, package runtime resources, and update imports, governance, development tooling, containers, and release artifacts.
- [x] T4.2.4 Isolate `server`, `distributed`, `postgres`, and `sentry` extras while keeping providers/SQLite in base and preserving the existing metadata utility.
- [x] T4.2.5 Verify base/server/worker installations and sdist-rebuilt wheels outside the checkout; integrate packaging checks into Task/CI and document migration/deployment limitations.
- [x] T4.2.6 Enforce internal layers, runtime independence, lightweight root imports, and optional dependency boundaries using Import Linter; integrate lint/pre-commit and verify intentional violations fail.
- [x] T4.2.7 Add the `camply.cli` package and base `camply` console script (`--version`/`--help`, `python -m camply.cli`), constrained by Import Linter to base dependencies as a sibling of `server`/`worker`; verify unit, boundary, and isolated-install coverage. Subcommands are future work.
- [x] T4.2.8 Locate installed static assets internally without server dependencies, and serve them with Nginx in one shared `camply-web` image for API, frontend, worker, and beat; unify Compose, release publishing, and CI builds. See the [shared container plan](specs/20261031-173810-unified-container/plan.md).
- [x] T4.2.9 Tag each shared-image release with `vMAJOR`, `vMAJOR.MINOR.PATCH`, the seven-character release commit SHA, and `latest`.
- [x] T4.2.10 Add `camply serve frontend`, `camply serve backend`, `camply serve worker`, and `camply serve beat`, package Nginx templates with the CLI, and preserve migrations, process signals, and Compose scheduler initialization.
- [x] T4.2.11 Make bare `camply serve` launch the standalone UI/API/SQLite/local scheduler, preserving explicit role subcommands and verifying installed-package HTTP behavior.
- [x] T4.2.12 Check each serving role's dependencies before side effects and launch Python runtimes in the CLI environment; verify missing/partial extras and unrelated `PATH` executables.
- [x] T4.2.13 Preserve required backend/frontend Docker check names with a single shared image build, keeping current branch protection effective.
- [x] T4.2.14 Preserve native serving signals; use graceful Nginx/Python stop signals and a one-minute Compose grace period, with installed HTTP shutdown and forced-termination regression tests.
- [x] T4.2.15 Allow downstream Nginx API upstream overrides through `CAMPLY_BACKEND_URL`, including Compose propagation, installed-package coverage, and proxy routing verification.
- [x] T4.2.16 Gate Compose workers and beat on the migrated API health check; expose opt-in `camply serve beat --sync-providers` with expiring dispatch, startup failure propagation, and CLI/installed-artifact regressions. A fresh PostgreSQL/Valkey smoke verifies post-migration startup ordering and one queued sync.
- [x] T4.2.17 Add `camply serve healthcheck` and backend/frontend/worker/beat probes, with bounded local-worker inspection, scheduler-loop heartbeat freshness/PID checks, Compose adoption, base/installed-package regressions, and live Valkey/worker/beat lifecycle verification in Task/CI.
- [x] T4.2.18 Enable SNI for HTTPS API upstreams; verify real HTTP/TLS proxying with a server that rejects missing SNI, preserve forwarding and frontend health, and run the regression through Task/CI with installed-template coverage.
- [x] T4.2.19 Publish this repository's shared image as `ghcr.io/juftin/camply-web`, retaining release tags/version history and reserving `ghcr.io/juftin/camply` for the future migration; align Compose, publication plans, tests, and documentation.
- [x] T4.2.20 Modularize Taskfile into domain-specific taskfiles (`tasks/{compose,helm,release,standalone}.yaml`), curate default `task` listing down to primary developer workflows using `summary:` and `internal: true` for CI/niche tasks, add granular `check:format`, `check:lint`, and `check:types` tasks, and re-work GitHub Actions CI, release, and publish workflows and composite setup actions with standardized `<domain> - <action>` job/step conventions, idempotent task installations, and validated task dependencies.
- [x] T4.2.21 Publish the standalone Python package distribution as `camply-web` on PyPI upon release, configuring PyPI Trusted Publishing and aligning build scripts, package metadata, Taskfile targets, and CI publish workflows.
- [x] T4.2.22 Pin Python application and optional dependencies to exact versions and configure uv wheel-only binary resolution (`environments`, `required-environments`, and `no-build`) for Python 3.11–3.15 across Linux, macOS, and Windows.

- [x] T4.2.2 Complete the pre-implementation Spec-Kit specification, clarification review, research, design/contracts, tasking, and consistency analysis for optional Python-served frontend assets, SQLite, and background work without Celery, Redis/Valkey, or Prometheus; see [standalone runtime plan](specs/20261029-220541-standalone-runtime/plan.md).
- [x] T4.2.3 Implement and verify the standalone runtime, minimal dependency installation, notification recovery, Python-served frontend, and service-free browser smoke tests while preserving the distributed stack; rebase onto current search/maps/results/release behavior and preserve both migration paths. Explicit regressions protect default API startup, Prometheus instrumentation, and Celery scan/alert dispatch from standalone behavior.
- [x] T4.1.4 Finalize Docker Compose deployment flavors: retain root `docker-compose.yaml` for local builds (adding backend Sentry forwarding and consistent restart policies), and add self-contained GHCR-pulling Compose files under `deploy/compose/`: `docker-compose.yaml` (distributed quick start), `docker-compose.standalone.yaml` (single-container SQLite), and `docker-compose.production.yaml` (hardened production with required secrets, network isolation, named volumes, inline Prometheus config, and JSON log rotation) with `deploy/compose/production.env.example`, documentation, and regression tests.
- [x] T4.1.5 Add the [Camply Helm chart](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md) with scalable API/workers, singleton beat, migration Job startup gates, optional PostgreSQL/Valkey/Prometheus, Ingress/Gateway API routing, configurable/existing PVCs, secret references, stable-release OCI publication as `ghcr.io/juftin/charts/camply-web` with matching image versions, and Task/CI verification; add schema validation, configurable probes with database readiness, ServiceMonitor integration, install notes, Helm connection tests, and source-image lifecycle CI with initialized Task/Python tooling and documented local disk requirements, verified locally through successful/failed upgrades and rollback, with database-backed migration checkpoints and Prometheus configuration rollouts; see the [implementation plan](specs/20261101-023611-helm-chart/plan.md).
- [x] Document private Tailscale access and PWA notifications, including a standalone Compose example and Helm ingress guidance.
- [x] T4.1.5a Render explicit HTTPRoute backend reference defaults (`group`, `kind`, and `weight`) to prevent ArgoCD drift, with Gateway and home-ops rendering regressions.
- [x] T4.1.5b Publish Helm OCI chart tags `vMAJOR`, `vMAJOR.MINOR.PATCH`, seven-character SHA, and `latest`, each selecting the matching upstream image tag; include SHA/latest images and charts on successful main builds, retain unprefixed release compatibility, and verify Helm 3/4 OCI installs by digest.
- [x] Initialize private, pod-local Helm data directories for Recreation.gov catalog sync and verify their permissions in the rendered chart tests.
- [x] T4.1.6 Complete a full mobile-responsive audit of the UI. [Audit report](specs/20261126-182156-mobile-responsive-audit/audit-report.md).
- [x] Build and verify Cloudflare Pages in GitHub Actions, update a dedicated PR comment with deployment status and preview links, and deploy the verified main bundle after CI. [Cutover instructions](operations/CONFIGURATION.md#switch-the-existing-project-to-github-actions).
- [x] Route the main Cloudflare Pages site and PR previews to Camply Dev. [Pages API origin](operations/CONFIGURATION.md#cloudflare-pages-frontend).

### Documentation

- [x] Simplify the README around camply, the hosted app, local setup, and links to further documentation; preserve the runtime and packaging reference in [Running camply](operations/RUNNING.md).
- [x] Add a VitePress site under `docs/site`, with usage, standalone, container hosting, configuration, development, and reference guides; provide `task docs:install`, `task docs:serve`, `task docs:build`, and `task docs:check`. Verify the build, generated links/assets, and local HTTP preview; see the [documentation plan](specs/20261102-233121-documentation-site/plan.md).
- [x] Follow cookiecutter-python's shared GitHub Pages action to publish `build/docs` after successful main CI, validate docs on PRs, configure the canonical site URL, and document one-time Pages enablement; add publishing-boundary/link regressions and retain the new Task include in release fixtures.
- [x] Use `uvx --from "camply-web[server]" camply serve` for user setup, remove the standalone `populate-database` script in favor of `camply db metadata`, add `camply db info`, `camply db migrate`, and `camply db delete`, and align PyPI package and GitHub repository references.
- [x] Build documentation into every frontend bundle at `/docs/`, link it from the app footer, manage VitePress via `package.json`, and preserve docs sources/assets in wheel/sdist integrity checks. Serve documentation pages and real documentation 404s in Python, Nginx, and Cloudflare Pages previews; verify installed artifacts without the generator.
- [x] Eliminate Python documentation build dependencies from frontend builds, Dockerfile frontend stage, and Cloudflare Pages, ensure unprivileged Nginx smoke environments run with proper file permissions, and maintain baseline visual snapshots for the footer docs link.
- [x] Re-organize documentation site directly under `docs/`, natively representing all operations, architecture, development, roadmap, checklist, and feature specification documents without duplicate files or copy scripts.

- [x] GoingToCamp review follow-up: decode scalar enum attributes, verify PostgreSQL provider seed upgrade expectations, and disclose provider booking restrictions in results.

### ntfy notifications

- [x] Assign each account an editable ntfy topic defaulting to `camply-` plus the first seven user-ID characters, including migration of existing users.
- [x] Add per-user provider selection and Profile settings for custom HTTP(S) servers and optional access tokens.
- [x] Deliver through the selected Pushover or ntfy provider in standalone and distributed runtimes.
- [x] Test publishing, settings validation, delivery eligibility, provider switching and retries. See [ntfy plan](specs/20261113-041645-ntfy/plan.md).

- [x] Configure default ntfy publish/subscription URLs server-side, expose only public subscriptions, and support per-user custom servers and publish URL fallback.

- [x] Offer a Profile dropdown for the configured ntfy server (when set), ntfy.sh or a user-provided server URL.

- [x] Switch provider settings immediately and generate editable ntfy topics using `camply-` plus the first seven user-ID characters, with topic validation and migration coverage.

- [x] Default editable ntfy topics to `camply-<first seven user-ID characters>` and migrate earlier generated defaults.

- [x] Copy current ntfy server and topic from Profile, with accessible clipboard feedback and disabled empty-value copying.

- [x] Send a test notification from Profile using unsaved provider settings, with explicit acceptance, API-only delivery, eligibility/CSRF checks and safe failure feedback.

- [x] Remove the redundant Subscription URL section from Profile while retaining server/topic controls and copying.

- [x] Resolve notification review findings: clear tokens when switching servers, preserve private publishing defaults with ntfy.sh subscriptions, recover generated-topic collisions in every account-creation flow, tie save feedback to submitted values, and explain subscribing before testing.
- [x] Integrate current provider/CLI changes, join deployed ntfy and provider migration histories, and cover ntfy settings in desktop/mobile visual checks.

### ReserveAmerica provider

- [x] Register ReserveAmerica (ID 13), guarded seed migration, and contract-scoped campground/site IDs; update installed-artifact and PostgreSQL smoke provider expectations.
- [x] Discover native US overnight campgrounds from bulk brand metadata and paginated state searches; refresh metadata/search atomically.
- [x] Scan paginated site grids in 14-night windows, map explicit campsite attributes, and preserve failures for worker retry.
- [x] Keep auth headers aligned with rotated, deleted and expired cookies; recover after unsuccessful refreshes and serialize concurrent callers.
- [x] Cover synthetic HTTP, persistence, migration and registry regressions; verify live CO metadata and site scanning. See [endpoint research](specs/20261107-211141-reserve-america/validation.md).

- [x] Replace Yellowstone Lodges with ReserveAmerica in popular/all provider cards.
- [x] Update provider-page visual baselines from inspected macOS CI captures.

- [x] Use `www.reserveamerica.com` for public links, retain the separate `a1` API/session URLs, and migrate existing seeded provider URLs with custom-URL preservation.

### Direct provider search

- [x] Add validated database-independent upstream campground and recreation-area search with typed results.
- [x] Implement Recreation.gov, shared UseDirect regional providers, GoingToCamp, and ReserveAmerica search.
- [x] Cover all registered providers with synthetic HTTP eligibility, entity selection, filter, validation, and failure tests.
- [x] Use `SearchEntityType` string enums or plain strings; default to `None` for all types and reject `"both"`.
- [x] Preserve entities with coinciding park/campground IDs and avoid facility requests for area-only discovery.
- [x] Resolve independent review findings for Recreation.gov parent-scoped requests and District of Columbia state normalization.
- [x] Document future CLI consumption; keep web search and CLI commands unchanged.
- [x] Pass full test and quality workflows, including a final backend rerun after independent-review fixes.
- [x] Keep provider extension methods public: `search_upstream` is the abstract discovery contract.

### Provider availability cassettes

- [x] Add strict offline replay for 40 confirmed searches across 20 providers, with provider-specific equipment cases and a [single-scenario refresh guide](development/PROVIDER_CASSETTES.md).
- [ ] Record the 12 remaining searches once the six deferred providers have bookable inventory and enable strict coverage for all 26 providers. See the [seasonal recording TODOs](specs/20261125-220553-provider-availability-cassettes/tasks.md#seasonal-recording-todos).

### Provider metadata cassettes

- [x] Add recorded discovery, enrichment, catalog sync, and campsite listing coverage for the supported provider families. Document [metadata fixture refresh](development/PROVIDER_CASSETTES.md#metadata-recordings).
- [x] Verify recreation-area expansion excludes recorded facilities without online booking, and replay staged RIDB archives through both enrichment and catalog sync before replacement.

### Hosted mobile shell

- [x] Use the hosted shell for every Android and iOS build and retire the bundled mobile client. [Spec](specs/20261228-000000-hosted-mobile-only/spec.md)
- [x] Enable hosted native push from relay and Firebase configuration.
- [x] Renew retained native push registrations when the signed-in app returns to the foreground. [Spec](specs/20261230-184347-auto-renew-native-push/spec.md)
- [x] Route distributed campsite alerts to the selected push channel and retry device recognition on foreground. [Spec](specs/20261231-000000-mobile-alert-routing/spec.md)
- [x] Warn users with active scans during the final week before a phone registration expires. [Spec](specs/20261230-190616-native-push-expiry-reminder/spec.md)

### Capacitor mobile client (20261127-061825)

- [x] Bundle the existing React app for Android and iOS, wire native Auth0 sign-in, and document the [mobile build dependencies, commands, and signing steps](development/MOBILE.md).
- [x] Let users switch HTTPS backends on the device and restore the default `camply.rocks` deployment.
- [x] Remove the redundant Android title bar, prevent duplicate Android keyboard IME inset shrinking, and add launch/inset regression tests.
- [x] Make Android system Back follow deployment history, return to the home page from Server settings, and close the app from the home page.
- [x] Use the lowercase `camply` display name and fit the Android artwork inside the adaptive icon mask.
- [x] Implement native password sessions, durable server settings, and retries for server connections and Auth0 browser launches.
- [x] Automate Android debug and iOS Simulator builds and attach them to GitHub Releases without distribution signing credentials.
- [x] Include the Android and iOS build results in the final PR CI status comment.
- [x] Preserve completed release assets on retry, verify the release tag against the build, and match native Auth0 callbacks to the pending browser flow.
- [x] Deploy the mobile-compatible API for `camply.rocks` and confirm Android native sign-in and push.
- [ ] Configure iOS signing and the hosted Auth0 callback, then verify native sign-in on a physical iPhone.
- [x] Add server-sent push.

### Dependency Maintenance

- [x] Consolidate verified Renovate dependency upgrades into a single release PR, excluding risky or incompatible upgrades (Python 3.15, Postgres 18, React 19, Tailwind CSS v4, TypeScript 7, Lucide React 1.x, @types/node 26, and major Redis/Hookform bumps).

### Pre-Migration to `juftin/camply`

- [ ] Re-enable PyPI Trusted Publishing for the renamed `camply` package (restoring the `pypi` job in `.github/workflows/publish.yaml` and `publish:python` tasks) and cut installation instructions across `README.md`, `docs/cli.md`, `docs/self-hosting/standalone.md`, `docs/self-hosting/configuration.md`, `docs/operations/RELEASES.md`, and `src/hatchling/plugin.py` back from `git+https://github.com/juftin/camply-web` to PyPI (`camply` / `camply[server]`).

### Roadmap quick wins

- [x] Preserve encoded native notification links, refresh linked availability, use calendar-selected card booking dates, and keep saved scan selections editable.

- [x] Check off completed roadmap items for scan management, Dockerization, user notification config, and scan schema validation in [docs/PLAN.md](PLAN.md). See the [Roadmap Quick Wins spec](specs/20261217-000000-roadmap-quick-wins/spec.md).
- [x] Reject unknown scan request fields and bound scan filter lists in the API schema.
- [x] Link Recreation.gov campsite actions and CLI stay links directly to campsite pages with selected start and end dates, upgrading campground URLs to campsite pages.
- [x] Show a dismissible stale-availability notice on active, complete scans when a notification-linked campsite (matched by campground when known) is no longer available, including single-opening summary notifications.
- [x] Point the README Capacitor mobile badge at its upstream GitHub repository, place it after the backend and frontend badges, and label the container badge `ghcr`.
