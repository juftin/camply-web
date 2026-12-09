# Feature Specification: Admin UI Revamp

**Feature Branch**: `t3/8aa06bb5`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "$impeccable write a spec to revamp the admin UI. It needs to be more informative, easy to interpret, and generally easy to navigate. It's a lot of information backed into tiny charts right now." Clarified scope: dedicated full-width admin shell with collapsible left sidebar and live attention badges, separate Metrics & Trends workspace split from Live Operations, tiered observability (headline KPI strips, spacious primary interactive charts, and collapsible secondary diagnostics), and full-stack enhancements across metrics, backend data endpoints, and frontend views to deliver a genuinely informative and pleasant administrative panel.

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Navigate the Admin Workspace with Persistent Sidebar, Attention Badges, and Breadcrumbs (Priority: P1)

As a Camply administrator, I want a dedicated, full-width administrative workspace with a persistent, collapsible left navigation sidebar, live attention indicators, and clear breadcrumbs on detail pages, so I can move quickly between monitoring, user/scan management, and audit review without hunting through jumping tab bars or losing context on wide tables.

**Why this priority**: Navigation and layout framing affect every administrative task. Today, a mid-page horizontal pill strip shifts below headers on detail pages, clips on mobile screens, offers no indication of items needing attention, and constrains dense tables and charts into a narrow page width.

**Independent Test**: Sign in as an administrator across desktop, tablet, and mobile viewports (both light and dark themes). Verify that the sidebar organizes all administrative sections into clear domains, collapses and expands cleanly on desktop, switches to an accessible slide-over drawer on smaller screens, displays live counts/indicators for overdue targets, pending invitations, and degraded operational health, preserves a consistent header with clickable breadcrumbs on user, scan, and target detail pages, and provides a clear return link to the main camper application.

**Acceptance Scenarios**:

1. **Given** an authenticated administrator on a desktop viewport, **When** they open any administrative route, **Then** a dedicated full-width workspace renders with a persistent left sidebar grouped into clear functional sections (**Monitor**: Overview, Operations, Metrics & Trends; **Manage**: Users, Invitations, Scans; **Governance**: Audit Log), a collapse/expand toggle that preserves state across navigation, and a direct link back to the main application.
2. **Given** there are pending invitation requests, overdue shared targets, or a degraded operational state (such as a disconnected task queue or offline workers), **When** the administrator views any admin page, **Then** the sidebar displays live attention badges on the corresponding navigation items (exact count for pending invitations and overdue targets; status indicator for degraded operations) and omits badges when counts are zero and systems are healthy.
3. **Given** an administrator navigates from Users to a User Detail page, or from Scans to a Scan Detail or Shared Target Detail page, **When** the detail page loads, **Then** the primary navigation remains stationary in the sidebar and the content header displays clickable breadcrumbs (for example, `Users › camper@example.com` or `Scans › Upper Pines › Shared Target`) alongside page-level actions.
4. **Given** an administrator on a mobile or tablet viewport, **When** they open the admin navigation drawer, **Then** focus moves into the drawer, all sections and attention badges are reachable without horizontal clipping, and pressing Escape, clicking outside, or choosing a route closes the drawer cleanly.
5. **Given** Camply is running in standalone mode without historical time-series monitoring, **When** the administrator opens the admin workspace, **Then** navigation clearly indicates standalone capabilities (adapting Metrics & Trends gracefully rather than presenting broken charts or dead ends) while keeping Overview, Operations, Users, Invitations, Scans, and Audit Log fully usable.

---

### User Story 2 - Assess System Health and Triage Action Items on Overview (Priority: P1)

As an administrator checking in on Camply, I want the Overview page to act as a calm, high-signal system pulse that immediately tells me whether the service is healthy, surfaces everything needing my attention with exact counts, summarizes users, scans, and shared-target deduplication efficiency, and links straight into deeper views—without burying key signals under a wall of tiny charts.

**Why this priority**: Today's Overview hides live queue/worker health, omits pending invitation counts, omits shared-target deduplication efficiency, and stacks six cramped trend charts plus a large static timing card vertically. An operator should be able to assess overall health and decide where to act within seconds.

**Independent Test**: Load Overview under multiple states: (a) healthy system with zero alerts, (b) degraded state with overdue targets, pending invitations, an elevated provider error rate, and a disconnected queue/worker warning, and (c) standalone runtime mode. Verify that live health status, actionable triage items with direct pre-filtered links, user/scan/target KPI summaries (including deduplication ratio), high-level activity highlights linking to Metrics & Trends, and compact runtime timing metadata render accurately without requiring navigation to Operations first.

**Acceptance Scenarios**:

1. **Given** a healthy distributed instance with no overdue targets and no pending invitations, **When** an administrator opens Overview, **Then** a top System Pulse bar confirms operational health across the task queue, workers, booking providers, and historical monitoring, and displays a concise "No pending actions" triage state.
2. **Given** an instance with 2 overdue shared targets, 4 pending invitation requests, and an elevated error rate on a booking provider, **When** an administrator opens Overview, **Then** an Attention Queue highlights each issue with its exact count and severity, and each item links directly to the pre-filtered view needed to investigate or resolve it (overdue scans, pending invitations, or provider analytics).
3. **Given** an instance with 18 eligible scans sharing 6 eligible targets, **When** an administrator inspects the Overview KPI summary cards, **Then** Users (total, scanning enabled, suspended), Saved Scans (total, set to active, eligible for checks), and Shared Targets (unique, eligible, dormant, overdue) appear as scannable headline figures with proportional context and a visible shared-polling deduplication indicator (showing how many eligible scans are served per shared target).
4. **Given** historical metrics are available, **When** an administrator views Overview, **Then** a concise At-a-Glance Activity summary surfaces key recent performance figures (such as recent checks performed, notification deliveries, and API/provider health) with direct links to explore full charts in Metrics & Trends, rather than rendering a large multi-chart grid on Overview itself.
5. **Given** availability check timing configuration (scheduler interval, minimum cooldown between checks, overdue grace period, and runtime mode), **When** an administrator views Overview, **Then** those reference parameters appear in a compact, unobtrusive metadata footer or strip rather than a full-width primary card.

---

### User Story 3 - Interpret Historical Metrics with Tiered Observability and Interactive Charts (Priority: P1)

As an administrator diagnosing trends or verifying capacity, I want a dedicated Metrics & Trends workspace that groups metrics into clear domains, leads each domain with scannable headline KPIs, displays primary charts at generous, legible sizes with human-scale units and interactive series controls, supports expanding any chart for deep inspection, and tucks secondary diagnostics into collapsible sections, so I can interpret system behavior accurately in seconds.

**Why this priority**: Directly addresses the core user pain point: packing 21 metrics across tiny two-column charts with no headline values, unreadable micro-decimals (such as `0.0003 errors/s`), dark-mode-breaking tooltips, and cluttered legends makes the current observability experience exhausting to read.

**Independent Test**: Navigate to Metrics & Trends across all four domains (**Usage & Growth**, **Workers & Polling**, **API Health**, **Booking Providers**) across all time ranges (`Last 24 hours`, `Last 7 days`, `Last 30 days`) in both light and dark themes. Verify that each domain displays a unified control bar, computed period KPI summary cards, spacious Tier 1 primary charts with inline summary stats, interactive series toggling/isolation, synchronized hover timestamps across charts in the same domain, per-chart Focus/Expand mode with individual Chart/Table switching, collapsible Tier 2 secondary diagnostics preserving full coverage of all curated metrics, and honest handling of missing samples, zero denominators, and monitoring outages.

**Acceptance Scenarios**:

1. **Given** an administrator opens Metrics & Trends, **When** they switch between domains (**Usage & Growth**, **Workers & Polling**, **API Health**, **Booking Providers**) or change the time range (`Last 24 hours`, `Last 7 days`, `Last 30 days`), **Then** a single clean toolbar controls the active domain, shared time range (persisted in the URL), manual refresh, and concise metadata showing local timezone, sampling interval, and last-updated freshness—with no double-stacked toolbars.
2. **Given** an administrator views any metrics domain, **When** the domain loads, **Then** a top KPI Summary Strip displays 3 to 4 pre-computed period headline cards (latest or period aggregate value, period delta or peak/average context, and semantic status where applicable), and any ratio whose denominator has zero observations displays as `Unavailable` rather than fabricating `0%` or `100%`.
3. **Given** a Tier 1 primary chart (such as Task Outcomes, Availability Checks & Notification Delivery, Task Execution Latency, API Traffic & Response Time, Provider Check Volume, or Provider Error Rate), **When** it renders on desktop, **Then** it spans a generous full-width or wide asymmetric canvas with legible axes, human-scale units (avoiding unreadable tiny per-second decimals for sparse events), inline headline values in the chart header, theme-coherent accessible colors, and readable hover tooltips in both light and dark modes.
4. **Given** a chart containing multiple series (including high-cardinality metrics such as API Requests by Route or Booking Provider Checks by provider and status), **When** the administrator interacts with the legend or series selector, **Then** they can toggle individual series on/off or isolate a single series, and the legend layout never crushes or collapses the chart plotting area.
5. **Given** an administrator hovers over a timestamp on one chart in a domain, **When** moving the pointer across the timeline, **Then** sibling charts in the same domain display a synchronized vertical crosshair/indicator at the matching timestamp so spikes across volume, errors, and latency can be correlated immediately.
6. **Given** an administrator wants to examine a single chart in detail or read exact values, **When** they activate the chart's **Expand / Focus** control or per-chart **Table** toggle, **Then** that individual chart opens in a spacious full-width focus view (with per-series summary statistics such as latest, average, min, max, and period total) or switches to an accessible data table without forcing all other charts on the page into table mode.
7. **Given** secondary diagnostic metrics (such as Duplicate Check Lock Contention, Server Errors by Route, Scheduler Targets Ready vs. Queued, or granular interval creation breakdowns), **When** the administrator views a domain, **Then** those charts are organized in a clearly labeled collapsible **Secondary Diagnostics** section (automatically surfacing an attention indicator if a diagnostic metric shows active anomalies such as 5xx server errors) so every curated metric remains one click away while primary charts stay uncluttered.
8. **Given** the Booking Providers domain is open, **When** the administrator views the top of the domain, **Then** a **Provider Health Summary** lists every configured/observed booking provider by human-readable name with its check volume, error count, error percentage, active shared targets, and health badge, and selecting a provider filters the provider charts to that provider.
9. **Given** notification delivery metrics are recorded, **When** the administrator views Workers & Polling trends, **Then** notification outcomes distinguish successful deliveries from failed deliveries alongside saved campsite openings so alert pipeline issues are immediately visible.
10. **Given** the historical monitoring service is unreachable or returns gaps, **When** Metrics & Trends loads, **Then** missing buckets appear as explicit gaps (never filled as zero), previously cached snapshots remain visible with a clear stale-data banner and retry action, and complete unavailability shows an informative degraded state.

---

### User Story 4 - Monitor Live Operations and Investigate Recent Tasks Without Chart Clutter (Priority: P2)

As an administrator responding to a live issue or verifying worker behavior, I want the Operations page to focus strictly on real-time runtime visibility—queue/scheduler state, active workers, latest scheduling run, provider catalog sync, and a searchable Recent Task Results log—so I can diagnose live execution immediately without scrolling past fifteen historical charts.

**Why this priority**: Mixing live runtime inspection with deep historical trend charts forces operators to scroll past massive chart stacks just to reach the Recent Task Results table. Splitting historical analytics into Metrics & Trends makes Operations fast, focused, and actionable.

**Independent Test**: Open Operations in both distributed and standalone modes (including partial worker response and broker outage states). Verify live status banner, auto-refresh indicator and manual refresh, Sync Providers action with feedback, workload summary strip, Latest Scheduling Run and Workers table, a direct link to historical Worker trends, and the Recent Task Results log with search, dynamic provider filter (populated from real providers, not hardcoded), outcome filter, pagination, and full task detail inspection.

**Acceptance Scenarios**:

1. **Given** an administrator opens Operations in distributed mode, **When** the page loads, **Then** the top area presents connection status, freshness timestamp, auto-refresh cadence, manual refresh, and the **Sync Providers** action, followed immediately by live workload cards (Queued, Running, Reserved, Responding Workers), the Latest Scheduling Run card, the Workers table, and the Recent Task Results table—with no embedded historical trend chart stack.
2. **Given** multiple booking providers are configured or observed in recent tasks (such as Recreation.gov, ReserveCalifornia, GoingToCamp, ReserveAmerica), **When** the administrator filters Recent Task Results by provider, **Then** the provider filter lists all configured/observed providers by their human-readable display names rather than hardcoding a single provider.
3. **Given** an administrator filters Recent Task Results by search query, provider, and application outcome (`All`, `Success`, `Error`, `Skipped`, `Retrying`), **When** matching rows render, **Then** each row displays human-readable task name, attempt number, real provider name, destination/target context with safe deep-links, worker, timestamp, duration, and clear outcome badge distinguishing application failures and skipped work from worker-level completion.
4. **Given** an administrator selects a task row to inspect details, **When** the task detail view opens, **Then** it presents full task metadata (task ID, task type, worker, timestamps, duration, retry count, application outcome vs. worker state, error summary when failed, and clickable links to the related Target, Scan, or User) while continuing to hide sensitive task arguments.
5. **Given** a broker failure or partial worker inspection response, **When** Operations refreshes, **Then** missing worker counts display as `Unknown` or `Unavailable` rather than `0`, stale cached snapshots display a clear warning banner with last-successful timestamp and retry action, and background inspection remains strictly read-only.
6. **Given** an administrator notices an operational anomaly on Operations and wants historical context, **When** they click the contextual link to Worker performance trends, **Then** they navigate directly to the **Workers & Polling** view in Metrics & Trends.

---

### User Story 5 - Search, Filter, and Manage Users, Invitations, Scans, and Shared Targets Effortlessly (Priority: P2)

As an administrator managing accounts, access requests, and active scans, I want consistent, uncluttered search and filter toolbars, real human-readable provider names everywhere, and clean detail pages across Users, Invitations, Scans, and Shared Targets, so routine moderation and troubleshooting take seconds.

**Why this priority**: Today, Scan Management stacks three separate rows of pill buttons with no text search and hardcodes Recreation.gov while showing `"Provider 2"` for newer providers. Standardizing management toolbars and surfacing real provider names removes friction across every day-to-day admin workflow.

**Independent Test**: Exercise Users, User Detail, Invitations, Scans, Scan Detail, and Target Detail across desktop and mobile viewports. Verify text search and structured filter controls on Scans (owner email, destination name, provider, target health status, scan setting, check eligibility), active filter chips with one-click reset, human-readable provider names across all tables and detail pages, preserved moderation controls and guardrails (creating users, password resets in session mode, toggling admin/invite/scanning access without self-lockout, approving/rejecting/revoking invitations, pausing/resuming scans without resuming under a suspended owner), and responsive stacked cards on mobile.

**Acceptance Scenarios**:

1. **Given** an administrator opens Scan Management, **When** they need to find scans for a specific user, campground, recreation area, or booking provider, **Then** a single cohesive filter toolbar provides free-text search (matching owner email, destination/campground name, or scan identifier) alongside structured filters for target health (`All`, `Overdue`, `Eligible`, `Dormant`), scan setting (`All`, `Active`, `Paused`), check eligibility (`All`, `Eligible`, `Ineligible`), and booking provider (dynamically populated from configured providers), plus active filter chips and a one-click reset action.
2. **Given** scans, shared targets, or user scan lists include campgrounds from multiple booking providers (such as ReserveCalifornia, ReserveAmerica, GoingToCamp, or Recreation.gov), **When** rendered in any management table or detail view, **Then** every row and detail header displays the provider's real human-readable name instead of a numeric fallback identifier.
3. **Given** an administrator views Scans, User Detail, Scan Detail, or Target Detail, **When** evaluating why a scan is or is not being checked, **Then** the UI clearly separates the scan's **Saved Setting** (`Active` / `Paused`) from its **Effective Check Eligibility** (`Eligible`, `Scan paused`, or `Owner scanning suspended`) and prevents resuming a scan while its owner's scanning access is suspended.
4. **Given** an administrator manages users or invitations, **When** they create a user, issue a temporary password reset (in session auth mode), toggle scanning access, toggle administrator or invitation access, or approve/reject/revoke an access request, **Then** the action completes with clear inline confirmation feedback, enforces self-lockout guardrails (preventing revoking one's own admin or invitation access), updates sidebar attention badges accordingly, and records an audit event.
5. **Given** an administrator opens a User Detail, Scan Detail, or Shared Target Detail page, **When** the page renders, **Then** identity, status badges, structured metadata, action controls, and linked tables (user's scans, latest cached target availability, or linked target subscribers) are cleanly organized under the shared admin shell and breadcrumb header.

---

### User Story 6 - Filter and Review the Admin Audit Log Across Devices (Priority: P3)

As an administrator reviewing governance history or investigating an access change, I want to filter the Audit Log by action type, administrator, or subject type and read it comfortably on both desktop and mobile screens, so I can pinpoint specific changes quickly without paging through an unfiltered chronological list.

**Why this priority**: Currently the Audit Log has no search or filtering and lacks a compact mobile card layout, making incident review tedious once an instance accumulates administrative history.

**Independent Test**: Perform several distinct administrative changes (such as suspending scanning, pausing a scan, granting admin access, and approving an invitation). Open the Audit Log on desktop and mobile viewports, filter by action category, administrator, and subject type, verify matching rows and human-readable before → after transitions, verify deep links to affected users/scans/invitations, and verify stacked card rendering on narrow viewports.

**Acceptance Scenarios**:

1. **Given** an Audit Log containing multiple types of administrative actions across multiple administrators, **When** an administrator filters by action category (such as scanning access, scan setting, administrator access, invitation access, or invitation decision), administrator email/search, or subject type (`User`, `Scan`, `Access Request`), **Then** the table updates to display only matching events, resets to page one, preserves filter parameters in the URL, and provides a one-click clear-filters action.
2. **Given** an administrator inspects an audit entry, **When** viewing the row or mobile card, **Then** it clearly shows timestamp, administrator identity, human-readable action label, clickable subject link, and clear before → after state transition badges.
3. **Given** an administrator opens the Audit Log on a mobile viewport, **When** the page renders, **Then** audit events display as scannable stacked cards without page-level horizontal overflow.

---

### Edge Cases

- **Standalone runtime behavior**: In standalone mode, historical multi-day time-series monitoring and distributed worker queues are unavailable. Sidebar navigation, Overview Pulse, Operations, and Metrics & Trends adapt cleanly—displaying local process/scheduler health on Operations and a clear, helpful explanation on Metrics & Trends instead of empty error alerts or broken charts.
- **Monitoring service outage & partial telemetry**: If the historical metrics store is unreachable or times out, previously cached trend data remains visible with an explicit stale-data warning and timestamp; if no cache exists, an informative offline banner with retry appears. Missing metric buckets render as visual gaps rather than interpolated zeros. Ratios with zero observations (e.g., error percentage when 0 checks occurred, or 5xx rate with 0 requests) render as `Unavailable` / `—`, never `0%` or `100%`.
- **Partial worker inspection or broker outage**: If the task queue broker is unreachable or a worker fails to respond within the inspection deadline, missing counts render as `Unknown` / `Unavailable` (never `0`), stale operational snapshots are explicitly marked, and recent task history degrades independently from live worker inspection.
- **High-cardinality multi-series metrics**: When a metric contains many series (for example, 10–20 API routes or multiple providers × outcomes), the chart limits visual clutter by highlighting top series or providing a structured scrollable/interactive legend and series filter so the chart plot height never collapses.
- **Sparse or zero-activity time ranges**: On newly deployed or quiet instances, charts and KPI cards distinguish between "Measured 0" (e.g., `0 errors` during active checks) and "No measurements recorded in this time range", showing calm, informative empty states rather than blank axes.
- **Unit readability at low and high volumes**: Metrics that can be very sparse on self-hosted instances (such as provider errors, 5xx errors, or search requests) and high-volume on hosted instances use adaptive or human-readable units (such as per-minute rates, period totals, and cleanly formatted durations in `ms` or `s`) so numbers remain immediately legible at both scales without `0.0002`-style noise.
- **URL state & backwards-compatible deep links**: Existing admin links (including filtered links to overdue targets or pending invitations) continue to resolve cleanly. Active Metrics & Trends domain, selected time range, management search/filters, and pagination stay synchronized with URL parameters so browser back/forward and bookmarking work reliably.
- **Pagination clamping & live refresh stability**: Auto-refreshing Operations data or re-fetching management lists preserves active filters, open detail dialogs, and scroll context; if filtered totals shrink below the current page, pagination clamps cleanly to the last valid page.
- **Theme contrast & accessibility**: Every chart series color, gridline, axis tick, tooltip, badge, focus ring, and sidebar active indicator maintains accessible contrast in both light and dark themes. Visual data never relies on color alone—series use distinct labels, formatted tooltips, and accessible per-chart tabular equivalents.
- **Strict authorization & read-only boundaries**: Non-administrators attempting to access any new or updated admin page or data endpoint are rejected. No administrative control can cancel, retry, revoke, purge, or manually reschedule background tasks, and sensitive task arguments or user credentials are never returned or displayed.

## Requirements _(mandatory)_

### Functional Requirements

#### Shell, Navigation & Layout

- **FR-001**: The Admin UI MUST render inside a dedicated full-width administrative workspace with a persistent, collapsible left navigation sidebar on desktop viewports and an accessible focus-trapped slide-over navigation drawer on smaller viewports, replacing the mid-page horizontal tab strip.
- **FR-002**: Sidebar navigation MUST organize routes into clear functional groups—**Monitor** (`Overview`, `Operations`, `Metrics & Trends`), **Manage** (`Users`, `Invitations`, `Scans`), and **Governance** (`Audit Log`)—with a persistent return link to the main application and persisted desktop collapse state.
- **FR-003**: Sidebar navigation MUST display live attention badges when action or investigation is needed—specifically exact counts for pending invitations and overdue shared targets, and a health warning indicator on Operations when the runtime queue, workers, or scheduler are degraded—and omit badges when zero/healthy.
- **FR-004**: Detail views (`User Detail`, `Scan Detail`, `Shared Target Detail`) MUST keep primary navigation stationary in the sidebar and render clickable breadcrumb trails in the page header reflecting the navigation hierarchy.
- **FR-005**: The Admin UI MUST inherit Camply's established light and dark visual themes with consistent spacing, typography, and component vocabulary across every admin page, avoiding page-level horizontal overflow on desktop, tablet, and mobile viewports.

#### Overview (System Pulse)

- **FR-006**: The Overview summary data MUST provide live pending invitation counts, high-level operational health indicators (runtime mode, queue/scheduler status, responding worker count, and provider error anomaly status), and shared-target deduplication metrics alongside user, scan, and target counts.
- **FR-007**: The Overview page MUST open with a scannable **System Pulse & Attention Queue** summarizing current health and listing actionable triage items (overdue targets, pending invitations, degraded runtime or provider anomalies) with exact counts and one-click links to pre-filtered destinations, or a calm healthy state when none exist.
- **FR-008**: The Overview page MUST present structured KPI summary cards for Users, Saved Scans, and Shared Targets—including the shared-polling deduplication ratio (eligible scans per eligible shared target)—and concise recent activity highlights linking directly to Metrics & Trends, while presenting availability check timing parameters in a compact metadata strip.

#### Metrics & Trends (Tiered Observability)

- **FR-009**: Historical observability MUST live in a dedicated **Metrics & Trends** workspace separate from Overview and Operations, organized into four domains: **Usage & Growth**, **Workers & Polling**, **API Health**, and **Booking Providers**.
- **FR-010**: Metrics & Trends MUST provide a single unified toolbar containing the domain switcher, shared time-range selector (`Last 24 hours`, `Last 7 days`, `Last 30 days`) persisted in the URL, manual refresh trigger, and concise metadata showing the user's local timezone, sampling interval, and last-updated freshness.
- **FR-011**: Historical trend data MUST supply period summary statistics per metric and series (such as latest value, period average, period peak, period total where meaningful for volume metrics, and period change where meaningful for gauge metrics) alongside the time-series points, explicitly distinguishing measured zero from unavailable/missing values.
- **FR-012**: Each Metrics & Trends domain MUST lead with a scannable **KPI Summary Strip** displaying 3 to 4 key period figures derived from the domain's summary data, marking zero-denominator ratios or missing telemetry as `Unavailable` rather than fabricated percentages or zeros.
- **FR-013**: Every curated metric across Usage, Workers, API, and Booking Providers MUST remain accessible in Metrics & Trends (preserving full parity with all existing administrative monitoring signals), organized into **Tier 1 (Primary)** charts displayed prominently on generous full-width or wide asymmetric canvases and **Tier 2 (Secondary Diagnostics)** charts housed in a collapsible section per domain (automatically displaying an attention badge when a secondary diagnostic reports active errors).
- **FR-014**: Metric definitions and visual formatting MUST use human-readable units appropriate for both low-volume self-hosted and higher-volume hosted deployments (preferring per-minute rates, per-interval counts, period totals, percentages, and adaptive `ms`/`s` durations over unreadable tiny per-second decimals).
- **FR-015**: Every interactive chart MUST display inline summary value(s) in its header, use a theme-coherent accessible palette with theme-aware tooltips in both light and dark modes, allow toggling or isolating individual series via its legend without collapsing the plotting area for high-cardinality series, and synchronize hover timestamp inspection across sibling charts in the same domain.
- **FR-016**: Every individual chart MUST support both an **Expand / Focus** view (full-width inspection with per-series summary statistics) and a per-chart **Chart / Table** toggle providing accessible tabular values with localized timestamps and units without forcing other charts on the page to switch modes.
- **FR-017**: Booking Provider observability MUST include a **Provider Health Summary** listing each configured/observed provider by human-readable name with period check volume, error count, error percentage, active shared targets, and health badge, with one-click filtering of provider trend charts by provider.
- **FR-018**: Worker & Polling observability MUST track and display notification delivery outcomes distinguishing successful deliveries from failed deliveries alongside saved campsite openings and availability checks performed.
- **FR-019**: Missing metric samples, stale cached trend snapshots, monitoring service outages, and standalone-mode unavailability MUST each render distinct, accurate visual states without filling gaps as zero.

#### Live Operations

- **FR-020**: The **Operations** page MUST focus exclusively on live operational inspection—connection/scheduler status, freshness and auto-refresh indicator, manual refresh, provider catalog synchronization, live workload summary cards, Latest Scheduling Run, Workers table, and Recent Task Results—and link directly to Metrics & Trends for historical worker analytics.
- **FR-021**: Recent Task Results MUST support dynamic provider filtering populated from all configured or observed booking providers (by human-readable name) alongside free-text search, application outcome filtering, pagination, and detailed task inspection while keeping operations strictly read-only and hiding sensitive task arguments.
- **FR-022**: Operations MUST accurately distinguish worker-level task completion from application-level outcomes (`Success`, `Error`, `Skipped`, `Retrying`) and represent broker outages or partial worker replies as `Unknown` / `Unavailable` rather than `0`.

#### Management & Governance Views

- **FR-023**: Scan Management MUST replace stacked filter pill rows with a cohesive filter toolbar supporting free-text search (by owner email, campground/recreation-area name, or scan identifier), dynamic booking provider filtering, target health status filtering (`All`, `Overdue`, `Eligible`, `Dormant`), scan setting filtering (`All`, `Active`, `Paused`), check eligibility filtering (`All`, `Eligible`, `Ineligible`), active filter indicators, and one-click filter reset.
- **FR-024**: All management tables and detail views (`Users`, `User Detail`, `Invitations`, `Scans`, `Scan Detail`, `Target Detail`, `Operations`, `Metrics & Trends`) MUST display human-readable booking provider names resolved dynamically from provider metadata rather than hardcoded single-provider checks or numeric fallbacks.
- **FR-025**: Administrative user, invitation, and scan management controls MUST preserve all existing capabilities and safety guardrails: user creation and temporary password resets (session mode), non-destructive scanning suspension/restoration, scan pause/resume (blocked when owner scanning is suspended), invitation approval/rejection/revocation, self-lockout prevention for admin/invitation revocation, and transactional audit recording.
- **FR-026**: The **Audit Log** MUST support filtering by action category, administrator search, and subject type (`User`, `Scan`, `Access Request`) with URL-persisted state, one-click reset, clickable subject links, and a responsive stacked card layout on mobile viewports.

#### Access Control, Quality & Accessibility

- **FR-027**: Every new and updated administrative view and supporting data capability MUST enforce strict administrator authorization, rejecting non-admin users consistently.
- **FR-028**: All interactive elements—including sidebar collapse, mobile drawer, breadcrumbs, chart focus view, series toggles, per-chart table views, filter toolbars, switches, and dialogs—MUST support full keyboard navigation, screen-reader labels, light and dark themes, and ergonomic touch targets on mobile viewports.

### Key Entities

- **Admin Pulse Summary**: High-level snapshot combining user counts (total, scanning enabled, suspended), scan counts (total, saved active, eligible), shared target counts (unique, eligible, dormant, overdue, deduplication ratio), pending invitation request count, high-level live runtime health (mode, queue/scheduler status, responding workers, degraded provider indicator), and check timing configuration.
- **Metrics Domain & Curated Metric**: A logical observability grouping (`Usage & Growth`, `Workers & Polling`, `API Health`, `Booking Providers`) containing domain headline KPIs, Tier 1 primary metrics, and Tier 2 secondary diagnostic metrics. Each metric carries human-readable title, description, human-scale unit, display tier, time-series points (preserving nulls for missing samples), and computed period summary statistics (latest, average, min, max, total, or delta as applicable).
- **Provider Health Rollup**: Per-provider operational summary keyed by configured booking provider, carrying human-readable display name, active shared target count, period availability check count, period error count, computed error percentage (or unavailable when zero checks), and health state (`Healthy`, `Degraded`, `Idle`, `Unavailable`).
- **Notification Delivery Outcome**: Categorized alert delivery telemetry distinguishing successful deliveries from failed deliveries so administrators can detect alert pipeline issues alongside availability discovery.
- **Live Operations Snapshot & Recent Task Record**: Real-time read-only snapshot of task queue/scheduler connectivity, worker node workload counts, latest target discovery run, and bounded recent task executions (up to 1,000 records / 24 hours) enriched with human-readable provider names, destination context, application outcome, and safe entity links.
- **Admin Audit Event**: Immutable record of an administrative state change containing timestamp, acting administrator, action category, affected subject type and identifier, and before → after state values, filterable by action, actor, and subject type.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: An administrator opening the Admin UI can determine overall system health (queue/workers/providers), see exact counts of pending invitations and overdue targets, and navigate to the affected view in under 10 seconds and at most 1 click from Overview.
- **SC-002**: Within any Metrics & Trends domain, an administrator can read the domain's top-level performance figures and identify the latest value, trend direction, and anomalies for every primary metric in under 15 seconds without hovering individual data points or switching to a separate tool.
- **SC-003**: 100% of existing curated observability metrics (all 21 baseline operational and usage signals) plus new notification delivery outcome and per-provider health rollups remain accessible in Metrics & Trends, with every chart offering per-chart Focus expansion and an accessible tabular view.
- **SC-004**: High-cardinality charts (with 10 or more series) maintain at least 60% of their card height for the plotting canvas and allow isolating any single series in 1 click without overlapping or clipped labels.
- **SC-005**: An administrator can locate a specific user's scan by owner email, campground/area name, or booking provider—or locate a specific audit event by action type or administrator—in under 15 seconds using unified filter toolbars with zero hardcoded single-provider limitations.
- **SC-006**: 0 administrative pages exhibit page-level horizontal overflow across tested desktop (`1280px+`), tablet (`768px`), and mobile (`375px–390px`) viewports in both light and dark themes, and 100% of chart tooltips and badges maintain readable contrast in both themes.
- **SC-007**: 100% of administrative views and supporting operations reject unauthorized non-admin access, degrade accurately in standalone mode and during monitoring or task-queue outages without fabricating zero values, and pass end-to-end functional, accessibility, and visual verification across desktop and mobile light/dark themes.

## Scope Boundaries & Non-Goals

- **Read-only background operations**: Administrators still cannot cancel, retry, revoke, purge, or manually reschedule individual background tasks from the UI.
- **No ad-hoc query builder**: Metrics remain curated, allowlisted definitions rather than free-form user-authored monitoring queries or custom drag-and-drop dashboard layouts.
- **No credential or user impersonation features**: Notification secrets, provider credentials, and user impersonation remain excluded.
- **Preserved visual identity & public surfaces**: The revamp applies exclusively to the administrative workspace within Camply's existing Campfire Tent light/dark theme; camper-facing public pages and scan dashboards are out of scope.
- **Existing retention boundaries**: Historical metrics continue to follow the monitoring service's existing retention window (30 days), and recent task execution history continues to follow its bounded operational window (up to 1,000 records / 24 hours).

## Assumptions

- Administrators primarily operate the Admin UI on desktop screens for deep chart and table investigation, while needing reliable mobile and tablet access for quick triage (checking system pulse, approving invitations, inspecting overdue scans, or reviewing recent tasks and audit events).
- Camply's established Campfire Tent light and dark color tokens remain the visual authority; chart palettes and status accents will harmonize with those tokens while ensuring clear differentiation across multi-series plots.
- Both distributed deployments (with task queue, multiple workers, and historical time-series monitoring) and standalone single-process deployments remain first-class supported runtimes.
- Existing bookmarkable admin routes (including filtered links to overdue targets or pending invitations) should remain compatible so existing documentation, tests, and workflows continue to work seamlessly.
- Because the user explicitly authorized changes across metrics, backend, and frontend, targeted additions to metric instrumentation (notification delivery failures, per-provider rollups), summary endpoints, and query filters are in scope alongside the complete Admin UI redesign.
