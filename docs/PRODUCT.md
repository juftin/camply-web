# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Campers on hosted `camply.rocks`:** People trying to reserve campsites at popular, sold-out public campgrounds who cannot sit online when booking windows open and rely on cancellation monitoring to catch openings and book quickly on the provider's website.
- **Self-hosters and instance admins:** Technically comfortable campers or community maintainers running their own `camply` instance (`camply serve`, Docker Compose, or Kubernetes) for themselves or a group—syncing provider catalogs, choosing an auth mode (`none`, `session`, or `auth0` with optional invite-only gating), and managing users, invitations, scans, and worker health.

Hosted `camply.rocks` campers and self-hosters are equal primary audiences for the web product.

## Product Purpose

`camply` searches public campground booking APIs and continuously monitors sold-out campgrounds for cancellations and new availability. When a matching consecutive stay opens up, it alerts the user so they can follow the link and book directly on the reservation provider's site.

Success means campers spend less time manually refreshing booking websites and actually catch openings that fit their dates, stay length, and equipment—whether they use `camply.rocks` or run their own instance.

## Positioning

- **Always free, open source (AGPL-3.0-or-later), and self-hostable:** Unlike commercial campsite-alert services with paid tiers or priority alerts, `camply` will never be sold, never charge users, and never advantage one user over another.
- **De-duplicated multi-provider monitoring:** One shared polling engine deduplicates overlapping user scans across Recreation.gov, ReserveAmerica, UseDirect (10 live state/county/territory deployments), and GoingToCamp (14 live US/Canadian deployments), with both a full-stack web app and a redesigned v2 CLI.
- **Alert-and-handoff, never auto-booking:** `camply` monitors availability and hands the user off to the official booking provider to complete the reservation.

## Operating Context

- **Discovery to scan to booking handoff:** Users discover destinations via global search or the interactive Explore map (with viewport bounds, amenity, ADA, and RV-length filters), inspect cached destination details and photos, save a scan (single campground or recreation area, date window, minimum stay, `Any night` / `Weekends` / specific weekday nights, and site filters), receive alerts on their phone or browser, and jump directly to the provider's booking page because cancellations disappear quickly.
- **Public preview before sign-in:** Unauthenticated visitors can search campgrounds, browse destination details, and inspect the public Many Glacier example scan on `/how-it-works` before creating an account.
- **Multi-mode deployment & administration:** Runs as a single-process standalone web app with SQLite (`camply serve`), a distributed stack (FastAPI, PostgreSQL, Celery + Valkey), or a stateless CLI. Fresh self-hosted instances require running **Sync Providers** in Admin Operations before campgrounds appear in Explore.
- **Notification channels:** Pushover, ntfy (instance default, `ntfy.sh`, or custom server), and Web Push, plus in-app inspection in **My Scans**.
- **Embedded documentation:** User and self-hosting docs are built with VitePress and served at `/docs/` on both `camply.rocks` and self-hosted instances.

## Capabilities and Constraints

- **Confirmed capabilities:** Cross-provider campground/recreation-area search; MapLibre GL JS Explore map with keyless OpenFreeMap vector defaults; saved scan CRUD with equipment/site filters (site type, electric hookups, ADA accessibility, minimum RV length `1–200` ft) and weekday/weekend matching; availability calendar, deduplicated campsite cards, and Sites × Dates grid; Pushover, ntfy, and Web Push alerts; Admin dashboard (KPIs, users, invitations, scans, worker operations, audit log, Prometheus-backed trends).
- **No auto-booking:** `camply` never creates reservations on a user's behalf; it links to the provider's booking listing.
- **No paid tiers or unequal access:** Never introduce paywalls, subscriptions, or priority queues.
- **Naming & repo transition:** Use lowercase `camply` in product copy. While v2 is developed in `github.com/juftin/camply-web`, keep `camply-web` in package names, git install commands, and repository links until the final cutover back to `github.com/juftin/camply` and PyPI.
- **v2-first design:** v2 is a major release and does not preserve legacy v1 behavior or flags out of habit.
- **Open decisions:**
  - Whether `camply.rocks` launches with open signup or invite-only access (currently in development, with invite-only and community-pages feature flags in place).
  - Future expansion into wilderness/backcountry permits and tours, and additional notification channels (e.g., Email/Discord are noted as possible future extensions in `docs/PLAN.md`, while current invitation/alert flows are zero-email).

## Brand Commitments

- **Name:** `camply` (lowercase), "the campsite finder".
- **Voice:** Straightforward, welcoming, outdoors-oriented, transparent, and community-minded—no corporate hype or artificial urgency.
- **Binding assets:**
  - Outlined SVG brand marks in `src/frontend/public/branding/` (`camply-horizontal.svg`, `camply-horizontal-dark.svg`, `camply-icon.svg`, `camply-icon-dark.svg`, `camply-stacked.svg`, `camply-stacked-dark.svg`).
  - Homepage hero photograph (`src/frontend/public/images/swiftcurrent-lake-{960,1920,3840}.webp`), derived from Christopher Michel's _Swiftcurrent Lake, Glacier National Park_ photo under CC BY-SA 4.0 (attribution/license requirement applies to derived files).
  - Bundled font licenses in `src/frontend/public/fonts/` (`bitter-OFL.txt`, `source-sans-3-OFL.txt`).

## Evidence on Hand

- **Live interactive example:** The public Many Glacier sample scan (`src/frontend/lib/exampleScan.ts`, surfaced on `/how-it-works` and `/example-scan`) demonstrates the real scan card, availability calendar, campsite cards, availability grid, and provider handoff dialog.
- **Real catalog & provider coverage:** Verified live integrations across Recreation.gov, ReserveAmerica, 10 UseDirect providers, and 14 GoingToCamp deployments (documented in `docs/PLAN.md` and `/providers`).
- **Open-source codebase & docs:** Public repository at `github.com/juftin/camply-web` and documentation under `docs/`.
- **Absences not to fabricate:** No user testimonials, press quotes, customer logos, or claimed booking/user counts exist on hand—future work must not invent them.

## Product Principles

1. **Equal access for every camper:** Never gate features, speed, or visibility behind payment or privilege; keep the product free, open source, and fair.
2. **Respect both hosted and self-hosted realities:** Every workflow should work cleanly on `camply.rocks` and on a self-hosted instance—never assume Auth0, cloud-only services, or pre-populated data when a local or standalone configuration applies.
3. **Speed from alert to provider booking:** Cancellations vanish in minutes; surface the exact matching dates, sites, equipment fit, and direct provider booking link with minimal friction.
4. **Honesty over hype:** Show real catalog data, real examples, and accurate development/availability status—never fabricate metrics, reviews, or live upstream data that was not fetched.
5. **Useful on the trail and at a desk:** Campers search, inspect alerts, and manage scans on phones as often as on desktop browsers; keep core discovery, scan editing, and result inspection effortless at every viewport size.

## Accessibility & Inclusion

Follow standard web accessibility best practices (semantic structure, keyboard navigation, focus management, readable contrast, and mobile-friendly touch/input ergonomics). No formal WCAG compliance target has been established yet.
