---
description: "Dependency-ordered task list for Admin UI Revamp"
---

# Tasks: Admin UI Revamp

**Input**: Design documents from `/docs/specs/20261209-070152-admin-ui-revamp/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/admin-api.md`, `contracts/admin-ui.md`, `quickstart.md`

**Tests**: Included across worker, backend, frontend, and Playwright visual snapshots per Camply Constitution Principle V (Automated Verification) and Spec Success Criterion `SC-007`.

**Organization**: Tasks are grouped by user story (in priority order P1 → P2 → P3) so each story is an independently testable increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`US1`–`US6`)
- Exact file paths are included in every task description.

## Path Conventions

- **Python backend & worker**: `src/camply/server/`, `src/camply/worker/`, `tests/server/`, `tests/worker/`
- **React/TypeScript frontend**: `src/frontend/`, `tests/frontend/`
- **Feature docs**: `docs/specs/20261209-070152-admin-ui-revamp/`

---

## Phase 1: Setup (Impeccable Direction Contract, Chart Theme Tokens & Formatting)

**Purpose**: Lock the Impeccable Operate-mode direction contract and craft floor before editing UI code, and establish light/dark Campfire Tent chart color tokens and shared formatting utilities.

- [x] T001 Record the development-only `## Direction contract` for the Admin UI workspace via `impeccable surface-brief write` (persisted under `.impeccable/surfaces/`, never copied into application source or browser-delivered artifacts), verify all six contract blocks are present, and read `$impeccable`'s `reference/craft-floor.md` immediately before the first UI edit (`src/frontend/theme.css`)
- [x] T002 Add light (`:root`) and dark (`.dark`) Campfire Tent chart color tokens (`--chart-1` through `--chart-8`, `--chart-success`, `--chart-warning`, `--chart-danger`, `--chart-grid`) tuned for WCAG contrast against `--card` in `src/frontend/theme.css`
- [x] T003 Expose `--color-chart-*` theme mappings in `@theme inline` inside `src/frontend/index.css`
- [x] T004 [P] Create chart palette resolver, semantic status color helper (mapping `2xx`/`success`/`acquired`, `4xx`/`retrying`/`skipped`, `5xx`/`error`/`failed`), and human-scale value/unit/duration (`ms` → `s`, compact counts, percentages, `Unavailable` for `null`) formatters in `src/frontend/components/admin/charts/chartPalette.ts`

---

## Phase 2: Foundational (Shared Backend Schemas, Worker Metrics & OpenAPI Sync)

**Purpose**: Additive Pydantic DTOs, provider lookup helper, worker notification outcome counter, and generated TypeScript API client required before user story phases proceed.

**⚠️ CRITICAL**: Complete this phase before implementing user story tasks that depend on enriched schemas or generated frontend types.

- [x] T005 Add additive Pydantic v2 DTOs in `src/camply/server/schemas.py` per `data-model.md`: `AdminOverviewHealthSummary` (`runtime_mode: Literal["standalone", "distributed"]`, `queue_status: Literal["connected", "disconnected", "standalone", "unknown"]`, `scheduler_status: Literal["running", "stopping", "failed"] | None`, `responding_workers: int | None`, `operations_stale: bool`, `historical_trends_enabled: bool`, `monitoring_available: bool | None`, `degraded_providers: int`, `overall_status: Literal["healthy", "degraded", "offline"]`, `error_message: str | None`), `AdminActivityHighlights` (`window: Literal["24h"]`, nullable float fields), `AdminProviderOption` (`id: int | None`, `key: str`, `name: str`, `enabled: bool`), `ProviderHealthItem` (`status: Literal["healthy", "degraded", "idle", "unavailable"]`, nullable `checks_total`/`errors_total`/`error_rate_pct`), `TrendSeriesSummary` (nullable `latest`/`average`/`min`/`max`/`total`/`delta`/`delta_pct`, `sample_count: int`), `TrendMetricSummary`, `TrendDomainKpi` (`status: Literal["neutral", "good", "warning", "danger", "unavailable"]`, `sparkline: list[float | None]`), plus additive fields on `AdminOverviewResponse`, `AdminScanItem`, `AdminScanDetailResponse`, `AdminTargetDetailResponse`, `AdminOperationsTasksResponse`, `TrendSeries`, `TrendMetric` (`tier: Literal["primary", "secondary"] = "primary"`, `layout: Literal["wide", "standard"] = "standard"`, `has_anomaly: bool = False`), and `AdminTrendsResponse`
- [x] T006 [P] Add batched provider resolution helper (`_lookup_providers_map` returning `{provider_id: Provider}` and canonical `list[AdminProviderOption]`) and declare the new optional `Query(default=None)` signatures (`search` on `list_admin_scans`; `action`, `actor`, `subject_type` on `list_admin_audit`) in `src/camply/server/routers/admin.py` so OpenAPI codegen in `T009` exports all query parameters upfront
- [x] T007 [P] Add `NOTIFICATIONS_OUTCOMES_TOTAL` counter (`camply_notification_outcomes_total`, `labelnames=["channel", "outcome"]`) in `src/camply/worker/metrics.py` while retaining `NOTIFICATIONS_SENT_TOTAL`, and record `success`, `error`, and `skipped` outcomes across channels (`pushover`, `ntfy`, `web_push`, `area_outbox`) in `src/camply/worker/tasks/notifications.py`
- [x] T008 [P] Add unit tests verifying `camply_notification_outcomes_total` increments for `success`, `error`, and `skipped` outcomes across all notification channels while keeping `camply_notifications_sent_total` intact in `tests/worker/test_notification_metrics.py`
- [x] T009 Regenerate OpenAPI TypeScript types (`task api:generate`), update admin request helpers (`listAdminScans` with `search`, `listAdminAudit` with `action`/`actor`/`subject_type`, `getAdminTrends`, `getAdminOverview`) in `src/frontend/lib/api.ts`, re-export new admin/trend DTO types in `src/frontend/lib/structs.ts`, and update TanStack Query hooks in `src/frontend/hooks/useAdmin.ts`
- [x] T010 Run `task backend:imports` and `task check` to confirm zero import-linter boundary violations and clean static typing across foundational Python and TypeScript changes

**Checkpoint**: Foundation ready — user stories can now proceed sequentially by priority or in parallel where files do not overlap.

---

## Phase 3: User Story 1 - Navigate the Admin Workspace with Persistent Sidebar, Attention Badges, and Breadcrumbs (Priority: P1) 🎯 MVP

**Goal**: Deliver a dedicated, full-width `<AdminShell>` with a persistent collapsible desktop left sidebar, accessible mobile drawer, grouped Monitor/Manage/Governance navigation with live attention badges, standalone capability indicator, and clickable detail-page breadcrumbs.

**Independent Test**: Render `/admin`, `/admin/users/:userId`, `/admin/scans/:scanId`, `/admin/targets/:targetId`, and `/admin/metrics` across desktop and mobile viewports in light/dark themes and standalone/distributed modes. Verify sidebar grouping, collapse persistence (`localStorage["camply.admin.sidebarCollapsed"]`), live badges (hidden when zero/healthy), mobile Radix `Sheet` focus trap and Escape close, stationary sidebar with clickable breadcrumbs on detail views, and "Back to Camply" `/dashboard` link.

### Tests for User Story 1 ⚠️

- [x] T011 [P] [US1] Write component and accessibility tests for `<AdminShell>` (grouped Monitor/Manage/Governance links, desktop collapse toggle persisting to `localStorage["camply.admin.sidebarCollapsed"]`, live attention badges for `pending_access_requests`, `overdue_targets`, and degraded `health.overall_status`, zero-badge omission, mobile Radix `Sheet` open/Escape close, standalone mode hint, and detail breadcrumbs) in `src/frontend/components/admin/AdminShell.test.tsx`
- [x] T012 [P] [US1] Update navigation unit tests for the refactored grouped nav items and attention badge helpers in `src/frontend/components/AdminNav.test.tsx`

### Implementation for User Story 1

- [x] T013 [P] [US1] Refactor `src/frontend/components/AdminNav.tsx` into reusable grouped navigation definitions (**Monitor**: Overview `/admin`, Operations `/admin/operations`, Metrics & Trends `/admin/metrics`; **Manage**: Users `/admin/users`, Invitations `/admin/invitations`, Scans `/admin/scans`; **Governance**: Audit Log `/admin/audit`) and attention-badge selectors (Operations warning dot strictly when `health.queue_status === "disconnected" || health.scheduler_status === "failed" || health.operations_stale || (health.runtime_mode === "distributed" && health.responding_workers === 0)`)
- [x] T014 [US1] Implement `<AdminShell>` (full-height flex shell with `w-60`/`w-16` collapsible desktop sidebar `bg-muted/30 border-r`, mobile `< 1024px` focus-trapped Radix `Sheet` drawer, live badges from `useAdminOverview()`, sidebar footer with theme toggle, `"Back to Camply"` `/dashboard` link and signed-in admin badge, sticky breadcrumb + page-action header bar, and `max-w-[1520px]` workspace container) in `src/frontend/components/admin/AdminShell.tsx`
- [x] T015 [US1] Mount `/admin/*` nested routes inside `<AdminRoute><AdminShell /></AdminRoute>` directly under `<Routes>` (outside public `<Layout>`) and register `/admin/metrics` in `src/frontend/App.tsx`
- [x] T016 [US1] Update all existing admin pages (`src/frontend/pages/admin/AdminOverview.tsx`, `AdminOperations.tsx`, `AdminUsers.tsx`, `AdminUserDetail.tsx`, `AdminInvites.tsx`, `AdminScans.tsx`, `AdminScanDetail.tsx`, `AdminTargetDetail.tsx`, `AdminAudit.tsx`) to remove legacy mid-page `<AdminNav />` and narrow `max-w-6xl` wrappers and pass consistent titles, actions, and detail breadcrumbs into `<AdminShell>`
- [x] T017 [US1] Update route-protection and admin shell integration assertions in `src/frontend/components/AdminRoute.test.tsx` and `src/frontend/App.test.tsx`, then verify US1 independently with Vitest

**Checkpoint**: User Story 1 (MVP Admin Shell & Navigation) is complete and independently verifiable.

---

## Phase 4: User Story 2 - Assess System Health and Triage Action Items on Overview (Priority: P1)

**Goal**: Transform `/admin` Overview into a calm, high-signal System Pulse showing live queue/worker/provider/monitoring health, an actionable Attention Queue with exact counts and pre-filtered links, scannable Users/Scans/Shared Targets KPIs with deduplication multiplier, 24h activity highlights linking to Metrics & Trends, and compact check-timing metadata.

**Independent Test**: Call `GET /api/admin/overview` and render `AdminOverview` across (a) healthy distributed state, (b) degraded state with overdue targets + pending invitations + degraded provider/broker outage, and (c) standalone mode. Verify non-blocking responses, accurate `deduplication_ratio` (`None` when zero eligible targets), accurate attention links, and absence of the old cramped 6-chart grid.

### Tests for User Story 2 ⚠️

- [x] T018 [P] [US2] Add backend tests for enriched `GET /api/admin/overview` (`pending_access_requests`, `deduplication_ratio` with positive and zero `eligible_targets`, `health.overall_status` transitions for `healthy`/`degraded`/`offline`, bounded outage resilience, standalone response shape, and non-admin `403` rejection) in `tests/server/routers/test_admin.py` and `tests/server/test_standalone_admin.py`

### Implementation for User Story 2

- [x] T019 [P] [US2] Add bounded cached 24h pulse helper (`get_overview_activity_highlights` returning `(AdminActivityHighlights | None, monitoring_available: bool | None, degraded_providers: int)`) in `src/camply/server/services/trends.py` reusing the 30s trends cache and returning `(None, None, 0)` in standalone mode
- [x] T020 [US2] Enrich `get_overview` in `src/camply/server/routers/admin.py` to query `pending_access_requests`, compute `deduplication_ratio`, build `AdminOverviewHealthSummary` from cached `get_operations_overview()` and `get_overview_activity_highlights()`, and never fail with `500` when broker or Prometheus is unreachable
- [x] T021 [P] [US2] Create reusable `<AdminKpiStrip>` component rendering responsive 2–4 column KPI cards with `tabular-nums`, semantic status accents (`neutral`/`good`/`warning`/`danger`/`unavailable`), `"Unavailable"` null state, concise context line, and optional compact Recharts `<AreaChart>` sparkline in `src/frontend/components/admin/AdminKpiStrip.tsx`
- [x] T022 [US2] Revamp `src/frontend/pages/admin/AdminOverview.tsx` into System Pulse: top health bar across Queue/Scheduler, Workers, Providers, and Monitoring; Attention Queue listing overdue targets (`/admin/scans?target_status=overdue`), pending invitations (`/admin/invitations?status=pending`), and provider/runtime anomalies (or calm `"All systems healthy — no pending actions"` state); Users, Saved Scans, and Shared Targets KPI cards with visible deduplication ratio; compact 24h Activity Highlights strip linking to `/admin/metrics`; and unobtrusive check-timing/runtime metadata footer
- [x] T023 [US2] Update Overview tests in `src/frontend/pages/admin/AdminPages.test.tsx` covering healthy, degraded, overdue + pending invitations, activity highlights, and standalone mode, then verify US2 independently with `pytest` and `vitest`

**Checkpoint**: User Stories 1 and 2 deliver an immediately actionable Admin Shell + System Pulse.

---

## Phase 5: User Story 3 - Interpret Historical Metrics with Tiered Observability and Interactive Charts (Priority: P1)

**Goal**: Deliver a dedicated `/admin/metrics` workspace organizing all 21+ curated metrics into four clear domains (**Usage & Growth**, **Workers & Polling**, **API Health**, **Booking Providers**) with unified single-row controls, computed domain KPI strips, spacious Tier 1 interactive charts (human-scale units, theme-aware tooltips, external high-cardinality legend, `syncId` synchronized hover, per-chart Table toggle and Focus modal), collapsible Tier 2 diagnostics with anomaly indicators, a Provider Health Summary table, and notification delivery failure visibility.

**Independent Test**: Query `GET /api/admin/trends` for all four groups across `24h`, `7d`, and `30d` (plus outage and standalone states) and exercise `/admin/metrics` in Vitest. Verify all 21+ metrics remain accessible, zero-denominator ratios return `value=null` / `Unavailable`, high-cardinality (>6 series) legends stay outside the plot canvas with toggle/isolate controls, hovering syncs sibling charts via `syncId`, Focus modal shows full-width plot + per-series summary table, per-chart Table mode does not flip sibling charts, Provider Health Table filters charts on click, and standalone mode displays an informative capability message.

### Tests for User Story 3 ⚠️

- [x] T024 [P] [US3] Expand backend trend tests in `tests/server/routers/test_trends.py` verifying `TrendSeriesSummary` (null-gap preservation, `sample_count`, `total` vs `delta`), `TrendMetricSummary`, `TrendDomainKpi` (zero-denominator `value=None, status="unavailable"`), Tier 1 / Tier 2 assignment across all 21+ metrics, `has_anomaly` flagging, human-scale per-minute rates (`req/min`, `errors/min`), per-provider `provider_error_rate`, DB-resolved provider names, `provider_health` status rules (`error_rate_pct >= 5.0` or `overdue_targets > 0` → `"degraded"`), notification outcome failure series with legacy `camply_notifications_sent_total` fallback, standalone behavior (DB `provider_health` with `status="unavailable"` for `group="provider"`, `[]` for other groups), and non-admin `403` rejection

### Implementation for User Story 3

- [x] T025 [US3] Upgrade `get_admin_trends` and metric builders in `src/camply/server/services/trends.py` to: (a) switch `search_throughput`, `api_requests_by_endpoint`, `server_errors_by_endpoint`, and `provider_errors` to per-minute rates (`* 60`); (b) group `provider_error_rate` `by (provider)`; (c) query `camply_notification_outcomes_total` for delivered (`outcome="success"`) and failed (`outcome="error"`) series in `results_and_notifications` with seamless fallback to `camply_notifications_sent_total`; (d) enrich provider series labels/names from DB provider map; (e) compute `TrendSeriesSummary`, `TrendMetricSummary`, `TrendDomainKpi`, `tier`, `layout`, and `has_anomaly` for all 4 groups per `data-model.md`; and (f) build `provider_health: list[ProviderHealthItem]` (in standalone mode, populate DB `active_targets`/`overdue_targets` with `checks_total=None`, `errors_total=None`, `error_rate_pct=None`, `status="unavailable"` when `group == "provider"`, and `[]` for other groups) and `available_providers`
- [x] T026 [US3] Update `get_trends` in `src/camply/server/routers/admin.py` to inject `session: SessionDep`, load provider metadata and per-provider active/overdue target counts, and pass them into `get_admin_trends`
- [x] T027 [P] [US3] Build theme-aware `<AdminChartTooltip>` (`bg-popover text-popover-foreground border border-border rounded-md shadow-md`, localized timestamp + timezone, series color swatch, `tabular-nums` formatted value + unit, `"No measurement"` for `null`) in `src/frontend/components/admin/charts/AdminChartTooltip.tsx`
- [x] T028 [P] [US3] Build external interactive `<AdminChartLegend>` rendered outside `<ResponsiveContainer>` supporting click-to-toggle, isolate single series (`"Only"` / double-click + `"Show all"` reset), and top-6 ranking (`summary.max ?? summary.average ?? 0`) with `"+N more"` picker when `series.length > 6` in `src/frontend/components/admin/charts/AdminChartLegend.tsx`
- [x] T029 [P] [US3] Build `<AdminChartFocusDialog>` (Radix `Dialog` with full-width `h-[420px]` chart canvas, external `<AdminChartLegend>`, `Chart | Table` toggle, and sortable per-series summary table showing Latest, Average, Min, Max, and Total/Delta) in `src/frontend/components/admin/charts/AdminChartFocusDialog.tsx`
- [x] T030 [US3] Build `<AdminChartCard>` (inline header headline + secondary summary values, unit badge, per-chart `Chart | Table` toggle, Focus expand button, `h-72` standard / `h-80` wide `lg:col-span-2` canvas, `syncId={`admin-trends-${domain}`}`, `connectNulls={false}`, theme-aware axes/grid/tooltip, external `<AdminChartLegend>`, and per-chart accessible `<table>` mode) in `src/frontend/components/admin/charts/AdminChartCard.tsx`
- [x] T031 [P] [US3] Build collapsible `<AdminSecondaryDiagnostics>` disclosure container displaying hidden diagnostic metric count, amber/red `"Attention"` badge when any child metric has `has_anomaly === true`, and expandable grid of Tier 2 `<AdminChartCard>` items in `src/frontend/components/admin/AdminSecondaryDiagnostics.tsx`
- [x] T032 [P] [US3] Build `<AdminProviderHealthTable>` rendering every configured/observed provider's name, health badge (`Healthy`, `Degraded`, `Idle`, `Unavailable`), active/overdue targets, period checks, period errors, and error %, with click-to-filter `?provider=<key>` and active filter clear chip in `src/frontend/components/admin/AdminProviderHealthTable.tsx`
- [x] T033 [US3] Implement `src/frontend/pages/admin/AdminMetrics.tsx` with single-row unified toolbar (domain tabs `usage | worker | api | provider`, shared URL-persisted `range` `24h | 7d | 30d`, refresh trigger, local TZ / interval / freshness metadata), `<AdminKpiStrip>`, `<AdminProviderHealthTable>` on `provider` domain, Tier 1 `<AdminChartCard>` grid, `<AdminSecondaryDiagnostics>`, stale/outage banners, and standalone-mode explanation card linking to Live Operations
- [x] T034 [US3] Clean up or thin-wrap `src/frontend/components/admin/AdminTrendsPanel.tsx` if any callers remain, and write thorough Vitest tests covering all 4 domains, URL state (`domain`, `range`, `provider`), KPI unavailable ratios, series toggle/isolate, >6 series legend behavior, per-chart Table mode, Focus modal, secondary anomaly badge, null gaps, outage fallback, and standalone mode in `src/frontend/pages/admin/AdminMetrics.test.tsx` and `src/frontend/components/admin/AdminTrendsPanel.test.tsx`
- [x] T035 [US3] Verify US3 independently with `uv run pytest tests/server/routers/test_trends.py` and Vitest (`AdminMetrics.test.tsx`, `AdminTrendsPanel.test.tsx`)

**Checkpoint**: All P1 user stories (Shell, Overview Pulse, Metrics & Trends) are complete and independently verified.

---

## Phase 6: User Story 4 - Monitor Live Operations and Investigate Recent Tasks Without Chart Clutter (Priority: P2)

**Goal**: Streamline `/admin/operations` into a focused real-time runtime & task log page with dynamic multi-provider filtering, immediate visibility of Recent Task Results, clean redirects for legacy `?tab=...` trend links, and contextual navigation to Worker trends.

**Independent Test**: Call `GET /api/admin/operations/tasks` in distributed and standalone modes verifying dynamic `available_providers`, and render `AdminOperations` verifying live connection bar, workload cards, Latest Scheduling Run, Workers table, immediate Recent Task Results with dynamic provider selector (no hardcoded `Recreation.gov`), legacy `?tab=api` redirect to `/admin/metrics?domain=api`, partial/stale warning states, and read-only task detail inspection.

### Tests for User Story 4 ⚠️

- [x] T036 [P] [US4] Add backend tests verifying dynamic `available_providers` on `GET /api/admin/operations/tasks` (combining enabled catalog providers and observed task providers, plus non-admin `403` rejection) in `tests/server/routers/test_operations.py` and `tests/server/test_standalone_admin.py`

### Implementation for User Story 4

- [x] T037 [US4] Populate `available_providers: list[AdminProviderOption]` on `GET /api/admin/operations/tasks` across `src/camply/server/routers/admin.py`, `src/camply/server/services/operations.py`, and `src/camply/server/services/local_operations.py` (merging DB providers with observed task provider metadata)
- [x] T038 [US4] Streamline `src/frontend/pages/admin/AdminOperations.tsx` to remove embedded `<AdminTrendsPanel>` tabs, redirect legacy `?tab=worker|api|provider` query links cleanly to `/admin/metrics?domain=<tab>` (mapping legacy `<tab>_range` → `range`), add a header/section link to `/admin/metrics?domain=worker`, and replace hardcoded `All Providers | Recreation.gov` buttons with dynamic `available_providers` filter controls
- [x] T039 [US4] Update `src/frontend/pages/admin/AdminOperations.test.tsx` for dynamic provider filters, legacy `?tab` redirect, live degraded/partial worker states, task detail dialog, and standalone mode
- [x] T040 [US4] Verify US4 independently with `pytest` (`test_operations.py`, `test_standalone_admin.py`) and Vitest (`AdminOperations.test.tsx`)

**Checkpoint**: Live Operations is focused, multi-provider accurate, and cleanly separated from Metrics & Trends.

---

## Phase 7: User Story 5 - Search, Filter, and Manage Users, Invitations, Scans, and Shared Targets Effortlessly (Priority: P2)

**Goal**: Standardize management search and filter toolbars across Users, Invitations, and Scans (adding scan text search and dynamic provider filter), surface real human-readable provider names everywhere, and polish detail views with breadcrumbs and preserved safety guardrails.

**Independent Test**: Call `GET /api/admin/scans?search=...` and detail endpoints verifying search matching and real `provider_name`, then test `AdminScans`, `AdminUsers`, `AdminInvites`, `AdminUserDetail`, `AdminScanDetail`, and `AdminTargetDetail` on desktop and mobile verifying unified `<AdminFilterBar>`, active filter chips + one-click reset, real provider display names, and all preserved user/invitation/scan moderation guardrails.

### Tests for User Story 5 ⚠️

- [x] T041 [P] [US5] Add backend tests for `GET /api/admin/scans?search=...` (matching `User.email`, `Campground.name`, `RecreationArea.name`, `UserScan.destination_name`, `UserScan.id`), non-empty resolved `provider_name` on `/api/admin/scans` (both campground and recreation-area scans), `/api/admin/scans/{id}`, and `/api/admin/targets/{id}`, and non-admin `403` rejection in `tests/server/routers/test_admin.py`

### Implementation for User Story 5

- [x] T042 [US5] Implement case-insensitive `search` filtering and batched `provider_name` population on `list_admin_scans` (both `recreation_area` and `campground` serialization branches), `_build_admin_scan_detail` (both branches), and `get_admin_target` in `src/camply/server/routers/admin.py`
- [x] T043 [P] [US5] Create shared `<AdminFilterBar>` component (search input, structured `<select>` / segmented controls, active removable filter chips, and one-click `"Clear filters"` button) in `src/frontend/components/admin/AdminFilterBar.tsx` and add automatic out-of-range page clamping (`Math.max(0, Math.ceil(total / pageSize) - 1)` when `total` shrinks below `page * pageSize`) in `src/frontend/components/admin/AdminPagination.tsx`
- [x] T044 [US5] Revamp `src/frontend/pages/admin/AdminScans.tsx` to replace the three stacked pill rows with `<AdminFilterBar>` (free-text `search`, dynamic `provider_id` selector from `useProviders()`, `target_status`, `status`, and `eligibility` filters, active chips, and reset) and render `s.provider_name` instead of hardcoded `provider_id === 1` checks
- [x] T045 [P] [US5] Adopt `<AdminFilterBar>` and consistent wide-workspace table/mobile-card styling in `src/frontend/pages/admin/AdminUsers.tsx` and `src/frontend/pages/admin/AdminInvites.tsx`, preserving user creation, password resets, scanning/admin/invite toggles, and self-lockout guardrails
- [x] T046 [P] [US5] Update `src/frontend/pages/admin/AdminUserDetail.tsx`, `src/frontend/pages/admin/AdminScanDetail.tsx`, and `src/frontend/pages/admin/AdminTargetDetail.tsx` with breadcrumb headers, structured metadata grids, and dynamic `provider_name` display (eliminating hardcoded `Recreation.gov` / `Provider ${id}` fallbacks)
- [x] T047 [US5] Update management & detail tests (including out-of-range pagination clamping when filtered totals shrink) in `src/frontend/pages/admin/AdminInteractions.test.tsx`, `src/frontend/pages/admin/AdminInvites.test.tsx`, `src/frontend/pages/admin/AdminUserDetail.test.tsx`, `src/frontend/pages/admin/AdminUsersCreate.test.tsx`, and `src/frontend/pages/admin/AdminPages.test.tsx`
- [x] T048 [US5] Verify US5 independently with `uv run pytest tests/server/routers/test_admin.py` and frontend admin management Vitest suites

**Checkpoint**: All user, invitation, scan, and target management flows share cohesive filtering and dynamic multi-provider names.

---

## Phase 8: User Story 6 - Filter and Review the Admin Audit Log Across Devices (Priority: P3)

**Goal**: Make `/admin/audit` searchable and filterable by action category, administrator email, and subject type with URL-persisted state and a responsive mobile card layout matching Users, Invitations, and Scans.

**Independent Test**: Call `GET /api/admin/audit` with `action`, `actor`, and `subject_type` filters (verifying admin authorization and accurate totals), and render `AdminAudit` on desktop and mobile viewports verifying filter controls, URL persistence, one-click reset, deep links, and stacked mobile cards without horizontal overflow.

### Tests for User Story 6 ⚠️

- [x] T049 [P] [US6] Add backend tests for `GET /api/admin/audit` filtering by `action`, `actor` (case-insensitive substring on `User.email`), and `subject_type` (`"user" | "scan" | "access_request"`) plus non-admin `403` rejection in `tests/server/routers/test_admin.py`

### Implementation for User Story 6

- [x] T050 [US6] Add `action`, `actor`, and `subject_type` query filters to `list_admin_audit` (joining `AdminAuditEvent.actor` for `actor` filtering and applying conditions consistently to both count and page queries) in `src/camply/server/routers/admin.py`
- [x] T051 [US6] Revamp `src/frontend/pages/admin/AdminAudit.tsx` with `<AdminFilterBar>` (URL-persisted `action`, `actor`, `subject_type` filters + active chips + reset), shared `<AdminPagination>`, and responsive stacked mobile cards via `useCompactAdminList()` with `min-h-11` touch targets
- [x] T052 [US6] Add Audit Log filter, URL persistence, reset, and mobile card rendering tests in `src/frontend/pages/admin/AdminPages.test.tsx`
- [x] T053 [US6] Verify US6 independently with `uv run pytest tests/server/routers/test_admin.py` and Vitest (`AdminPages.test.tsx`)

**Checkpoint**: All 6 user stories are complete and independently verified.

---

## Phase 9: Polish, Visual Baselines, Impeccable Finish Review & Full Quality Gates

**Purpose**: Refresh Playwright visual regression baselines and synthetic mocks, update live smoke tooling and docs, run Impeccable mechanical design detection and fresh finish review against the direction contract, and pass every repository CI gate.

- [x] T054 Update synthetic admin snapshot mocks in `src/frontend/tooling/admin-snapshot-mocks.ts` to populate enriched `AdminOverviewResponse` (health, deduplication ratio, pending invites, 24h highlights), tiered multi-provider `AdminTrendsResponse` (KPIs, summaries, `provider_health`, anomaly flags), and multi-provider scans/tasks
- [x] T055 Update Playwright snapshot matrix in `src/frontend/tooling/run-snapshots.ts` (update legacy `/admin/operations?tab=api&api_view=table` to `/admin/metrics?domain=api`, and cover revamped `/admin`, `/admin/metrics` domains + Focus modal + per-chart Table + dark-mode tooltip, `/admin/operations`, `/admin/scans`, and `/admin/audit` desktop & mobile), regenerate baselines via `pnpm run snapshot:update`, visually inspect captured PNGs for zero overflow and contrast in light/dark themes, and verify `pnpm run snapshot:check` passes
- [x] T056 [P] Update `src/frontend/tooling/admin-live-smoke.ts` to cover the new `/admin/metrics` workspace and sidebar navigation links
- [x] T057 [P] Update `docs/architecture/DESIGN_FRONTEND.md` and `docs/CHECKLIST.md` to document the revamped Admin Shell, Metrics & Trends workspace, notification outcome tracking, and multi-provider admin observability
- [x] T058 Run the Impeccable mechanical design detector (`impeccable detect --json --changed`) across changed frontend UI files and fix any mechanical craft findings
- [x] T059 Run a fresh `$impeccable` finish-review pass (`impeccable-finish-reviewer` or fresh-context equivalent) auditing captured desktop and mobile light/dark renders against the `.impeccable/surfaces/` direction contract (`T001`), `reference/craft-floor.md`, and detector findings; apply any required fix batch, re-capture affected snapshots, and confirm final verdict before closing
- [x] T060 Run full repository quality gates (`task api:generate`, `task backend:imports`, `task lint`, `task check`, `task test`) and confirm all checks pass cleanly
- [x] T061 Walk through end-to-end verification scenarios from `docs/specs/20261209-070152-admin-ui-revamp/quickstart.md` across distributed and standalone modes

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — starts with `T001` (Impeccable direction contract + `craft-floor.md` gate) before `T002`–`T004`.
- **Phase 2 (Foundational)**: Backend tasks (`T005`–`T008`) can run in parallel with Phase 1 before `T009` OpenAPI sync. **BLOCKS all User Story phases.**
- **Phase 3 (US1 — Admin Shell, P1 MVP)**: Depends on Phase 1 (`T001`–`T004`) and Phase 2 (`T009`–`T010`). Establishes `<AdminShell>` wrapper for all admin pages.
- **Phase 4 (US2 — Overview Pulse, P1)**: Depends on Phase 2 and Phase 3 (`T014`, `T016`). Backend tasks (`T018`–`T020`) and `<AdminKpiStrip>` (`T021`) can run in parallel with US1 frontend work.
- **Phase 5 (US3 — Metrics & Trends, P1)**: Depends on Phase 2, Phase 3 (`T014`–`T015`), and `T021` (`<AdminKpiStrip>`). Backend trend upgrades (`T024`–`T026`) and individual chart components (`T027`–`T029`, `T031`–`T032`) are highly parallelizable.
- **Phase 6 (US4 — Live Operations, P2)**: Depends on Phase 2 and Phase 3 (`T015` `/admin/metrics` route for legacy `?tab` redirect). Independent of US2/US5/US6.
- **Phase 7 (US5 — Management & Detail Views, P2)**: Depends on Phase 2 and Phase 3 (`T014`). Independent of US2/US3/US4/US6.
- **Phase 8 (US6 — Audit Log, P3)**: Depends on Phase 2, Phase 3 (`T014`), and `T043` (`<AdminFilterBar>`).
- **Phase 9 (Polish, Impeccable Finish Review & Gates)**: Depends on all desired user stories (Phases 3–8) completing (`T058` detector runs before `T059` finish review, followed by `T060`–`T061`).

### Parallel Execution Examples

#### Phase 2 (Foundational)

```text
T006 (admin.py provider lookup helper)
T007 (worker/metrics.py + notifications.py outcome counter)
T008 (tests/worker/test_notification_metrics.py)
```

#### Phase 5 (User Story 3 — Metrics & Trends)

```text
# Backend trends enrichment and independent chart primitives in parallel:
T024 (tests/server/routers/test_trends.py)
T027 (src/frontend/components/admin/charts/AdminChartTooltip.tsx)
T028 (src/frontend/components/admin/charts/AdminChartLegend.tsx)
T029 (src/frontend/components/admin/charts/AdminChartFocusDialog.tsx)
T031 (src/frontend/components/admin/AdminSecondaryDiagnostics.tsx)
T032 (src/frontend/components/admin/AdminProviderHealthTable.tsx)
```

#### Phase 7 (User Story 5 — Management Views)

```text
# Once T043 (<AdminFilterBar>) and T042 (backend provider_name + search) land:
T044 (AdminScans.tsx)
T045 (AdminUsers.tsx + AdminInvites.tsx)
T046 (AdminUserDetail.tsx + AdminScanDetail.tsx + AdminTargetDetail.tsx)
```

---

## Implementation Strategy

### MVP First (P1 Core Experience)

1. Complete **Phase 1 (Setup)** + **Phase 2 (Foundational)** → Impeccable direction contract locked, theme tokens, worker outcome metrics, Pydantic schemas, and generated TypeScript client ready.
2. Complete **Phase 3 (US1 — Admin Shell)** → validate collapsible sidebar, mobile drawer, live badges, and breadcrumbs independently.
3. Complete **Phase 4 (US2 — Overview Pulse)** → validate live health triage, deduplication ratio, and standalone resilience.
4. Complete **Phase 5 (US3 — Metrics & Trends)** → validate all 4 domains, tiered charts, KPI strips, Focus modal, Provider Health Table, and dark-mode contrast.

### Incremental Delivery (P2 & P3 Polish)

5. Complete **Phase 6 (US4 — Live Operations)** → focused runtime view + dynamic provider task filter.
6. Complete **Phase 7 (US5 — Management Views)** → unified `<AdminFilterBar>`, scan search, dynamic provider names everywhere.
7. Complete **Phase 8 (US6 — Audit Log)** → filterable audit history + responsive mobile cards.
8. Complete **Phase 9 (Polish, Visual Snapshots & Finish Review)** → refresh baselines, run Impeccable detector + fresh finish-review pass, and pass full `task lint` / `task check` / `task test`.
