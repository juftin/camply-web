# Phase 0 Research & Design Decisions: Admin UI Revamp

**Feature**: [spec.md](spec.md)
**Date**: 2026-12-09

This document resolves technical and UX architecture choices across worker instrumentation, backend admin endpoints, Prometheus trend aggregation, and the React/TypeScript admin frontend.

---

## 1. Admin Shell & Route Architecture

- **Decision**: Render all `/admin/*` routes inside a dedicated `<AdminRoute><AdminShell /></AdminRoute>` layout mounted directly under `<Routes>` in `src/frontend/App.tsx` (separate from the public camper `<Layout>`), with a collapsible desktop left sidebar (persisted in `localStorage`), an accessible Radix `Sheet` drawer on viewports `< 1024px`, a sticky workspace top bar with dynamic breadcrumbs and page actions, and a persistent "Back to Camply" link plus theme toggle in the sidebar footer. Introduce `/admin/metrics` as the dedicated Metrics & Trends route while redirecting legacy `/admin/operations?tab=worker|api|provider` links cleanly to `/admin/metrics?domain=<tab>`.
- **Rationale**:
  - Eliminates double-stacked navigation bars (public header + mid-page `AdminNav` pill bar) and frees full desktop viewport width (up to `max-w-[1600px]` or fluid workspace width instead of `max-w-6xl`) for wide charts and multi-column management tables.
  - Keeps navigation stationary on detail pages (`AdminUserDetail`, `AdminScanDetail`, `AdminTargetDetail`) where `AdminNav` previously jumped below `<h1>` headings and back buttons.
  - Reuses the existing Radix `Sheet` component (`src/frontend/components/ui/sheet.tsx`) that already passes focus-trap, Escape-close, and mobile responsive checks.
- **Alternatives considered**:
  - _Keep `<Layout>` and add a sidebar inside `<main>`_: Wastes vertical space with the public camper header and footer on every admin screen and creates awkward dual mobile drawers (public hamburger menu + admin sidebar drawer).
  - _Widen existing horizontal pill tabs_: Fails to solve mobile clipping, detail-page header jumping, or attention-badge visibility across grouped sections.

---

## 2. Live Attention Badges & Overview Pulse Data Strategy

- **Decision**: Enrich `GET /api/admin/overview` (`AdminOverviewResponse`) with:
  - `pending_access_requests: int` (single indexed count query on `access_requests` where `status = 'pending'`),
  - `deduplication_ratio: float | None` (`round(eligible_scans / eligible_targets, 2)` when `eligible_targets > 0`, else `None`),
  - `health: AdminOverviewHealthSummary` (non-blocking rollup including `runtime_mode`, reusing the existing 10s cached `get_operations_overview()` plus a lightweight cached provider-health check with a strict timeout budget so Overview never hangs during broker or Prometheus outages), and
  - `activity_highlights: AdminActivityHighlights | None` (cached 24h headline counters — availability checks, notifications sent/failed, API error rate, provider error rate — populated in distributed mode when Prometheus is reachable, `None` otherwise).
    The `AdminShell` sidebar consumes the shared `useAdminOverview()` TanStack Query cache (`refetchInterval: 15_000`) to render live badges (`pending_access_requests` on Invitations, `overdue_targets` on Scans, degraded indicator on Operations) with zero extra network polling.
- **Rationale**:
  - One cached query powers both the sidebar attention badges across all admin pages and the Overview System Pulse bar.
  - Reusing `get_operations_overview()`'s existing 10-second in-memory cache and `trends.py`'s 30-second cache keeps `/api/admin/overview` fast and resilient even when Valkey or Prometheus is degraded.
  - Honors `pyproject.toml` import-linter contracts because `admin.py` already calls `camply.server.services.operations` and `camply.server.services.trends` without directly importing `celery`, `redis`, or `camply.worker`.
- **Alternatives considered**:
  - _Fetch `/overview`, `/operations`, `/access-requests?status=pending&limit=1`, and `/trends` separately in the sidebar_: Multiplies per-navigation requests and spreads health-status aggregation logic across frontend components.

---

## 3. Notification Outcome Instrumentation & Metric Evolution

- **Decision**:
  1. Add a labeled Prometheus counter `camply_notification_outcomes_total{channel, outcome}` in `src/camply/worker/metrics.py` (channels: `pushover`, `ntfy`, `web_push`, `area_outbox`; outcomes: `success`, `error`, `skipped`), incremented alongside the existing `camply_notifications_sent_total` counter in `src/camply/worker/tasks/notifications.py`.
  2. Keep `camply_notifications_sent_total` intact for backwards compatibility with existing 30-day Prometheus history; in `trends.py`, query `camply_notification_outcomes_total` for delivered (`outcome="success"`) and failed (`outcome="error"`) series, falling back seamlessly to `camply_notifications_sent_total` for delivered counts when the new counter has no samples yet.
  3. Upgrade sparse per-second PromQL rates to human-scale per-minute rates (`* 60`) across `search_throughput` (`req/min`), `api_requests_by_endpoint` (`req/min`), `server_errors_by_endpoint` (`errors/min`), and `provider_errors` (`errors/min`), while also upgrading `provider_error_rate` to group `by (provider)` so operators see per-provider error percentages instead of a single blended line.
- **Rationale**:
  - Self-hosted Camply instances typically run tens to hundreds of requests/checks per hour; `errors/s` and `req/s` produce unreadable `0.0003` decimals. Per-minute rates plus pre-computed period totals (e.g., `142 checks in 24h`, `3 errors in 24h`) make charts immediately interpretable at both small self-hosted and larger hosted scales.
  - Tracking notification failures directly closes a major blind spot: an operator can now distinguish "no campsites opened" from "campsites opened, but Pushover/ntfy/Web Push failed to deliver."
  - Preserving `camply_notifications_sent_total` ensures zero cliff in existing 30-day Prometheus graphs on upgrade.
- **Alternatives considered**:
  - _Replace `camply_notifications_sent_total` outright_: Would break historical continuity for up to 30 days on upgraded deployments.
  - _Compute notification failure metrics only from Valkey's 24h task stream_: Loses 7-day and 30-day Prometheus trend history and fails to cover area-outbox batch failures cleanly.

---

## 4. Trend Payload Enrichment, Tiering & Provider Health Rollups

- **Decision**: Extend `AdminTrendsResponse` and `TrendMetric` / `TrendSeries` in `src/camply/server/schemas.py` and `src/camply/server/services/trends.py`:
  - Pass `session: AsyncSession` into `get_admin_trends()` (or resolve a lightweight provider map `{provider_id: provider_name}` and active/overdue target counts per provider in the admin router before calling `get_admin_trends`) so every provider series carries its real human-readable provider name (`labels["provider_name"]` and friendly series `name`) from the `providers` table—completely eliminating hardcoded `provider == "1" -> Recreation.gov` logic.
  - Classify every metric with `tier: Literal["primary", "secondary"]`, `summary: TrendMetricSummary` (headline value, unit, comparison/delta, period total where applicable), and `has_anomaly: bool` (e.g., `True` when `server_errors_by_endpoint` or `provider_errors` has non-zero samples in range so the collapsible Secondary Diagnostics section displays an attention badge).
  - Compute `TrendSeriesSummary` server-side for every series (`latest`, `average`, `min`, `max`, `total`, `delta`, `delta_pct`, `sample_count`) using only finite non-null points (never treating missing gaps as zero). For rate metrics (`*/min`), compute `total` via accurate PromQL `increase(...)` or bucket integration where meaningful; for gauges/percentiles, leave `total = None` and compute `delta` (`latest - first`).
  - Return domain-level `kpis: list[TrendDomainKpi]` (3–4 pre-computed cards per domain, with explicit `available: bool` so zero-denominator ratios serialize as `value=None, available=False`) and, for the `provider` group, `provider_health: list[ProviderHealthItem]` merging database active/overdue target counts with Prometheus period check/error counts for every enabled or observed provider.
- **Rationale**:
  - Server-side summary calculation guarantees consistent rounding, honest zero-vs-missing semantics, and unit-tested math across charts, KPI cards, and Overview highlights.
  - Organizing all 21+ curated metrics into `primary` (3–4 spacious charts per domain) and `secondary` (collapsible diagnostics) preserves 100% observability parity without overwhelming first-glance readability.
  - Resolving provider names from the `providers` table stays within `camply.server` → `camply.db` layer boundaries and automatically supports every current and future Camply provider.
- **Alternatives considered**:
  - _Compute all KPIs and totals client-side from downsampled chart points_: Downsampled rate points lose accuracy for period totals and cannot accurately compute true ratio denominators (such as overall error % across the full 24h/7d/30d window).

---

## 5. Charting Library, Palette & High-Cardinality Interaction Design

- **Decision**: Keep the existing `recharts@^3.11.1` dependency (zero new charting libraries) and replace the monolithic `AdminTrendsPanel.tsx` with modular chart components under `src/frontend/components/admin/charts/`:
  - **Campfire Tent Chart Palette**: Define `--chart-1` through `--chart-8` plus semantic `--chart-success`, `--chart-warning`, `--chart-danger`, `--chart-muted` CSS custom properties in `src/frontend/theme.css` for both light (warm parchment card) and dark (warm espresso card) modes, achieving strong contrast and harmonious visual alignment with Camply's brand identity.
  - **Theme-Aware Tooltips**: Build `<AdminChartTooltip />` styled with semantic theme tokens (`bg-popover text-popover-foreground border-border shadow-md`) and `tabular-nums`, fixing the hardcoded white `#ffffff` tooltip box in dark mode.
  - **External Interactive Legend**: Render `<AdminChartLegend />` outside `<ResponsiveContainer>` so plot height (`288px` standard primary, `320px` full-width lead, `420px` focus modal) is NEVER compressed regardless of series count. Clicking a pill toggles series visibility; an inline isolate action ("Only") or Shift/double-click isolates a single series. When a metric has `> 6` series, display the top 6 by peak/average initially with a clean `+N more` expandable selector so high-cardinality charts (such as API Requests by Route) stay clean and readable.
  - **Synchronized Crosshair Hover**: Pass `syncId={`admin-trends-${domain}`}` to Recharts charts within the same domain so hovering a timestamp aligns tooltips and reference cursors across volume, latency, and error charts simultaneously.
  - **Per-Chart Focus Mode & Table View**: Each `<AdminChartCard>` includes its own inline headline metric value(s), a per-chart `Chart | Table` toggle, and an `Expand` button launching `<AdminChartFocusDialog>` (Radix `Dialog`) with a full-width plot + sortable per-series summary table (Latest, Average, Min, Max, Total/Delta).
- **Rationale**:
  - Zero bundle bloat or new library risk; Recharts 3.11 already supports `syncId`, custom tooltip components, `AreaChart`/`LineChart`/`BarChart`, `connectNulls={false}` for explicit null gaps, and responsive resizing.
  - Moving legends outside the SVG container structurally guarantees Success Criterion SC-004 (≥ 60% plot area height even at 10–20 series).
- **Alternatives considered**:
  - _Adopt ECharts / Apache Superset / Chart.js_: Adds significant bundle size, new test-mocking complexity in jsdom/Vitest, and duplicate charting abstractions without solving any capability Recharts 3 lacks.

---

## 6. Dynamic Provider Resolution & Management Filter Enhancements

- **Decision**:
  1. Add `provider_name: str` to `AdminScanItem`, `AdminScanDetailResponse`, and `AdminTargetDetailResponse` (resolved via a single batched `SELECT id, name FROM providers` query in `admin.py`).
  2. Add `search: str | None` query parameter to `GET /api/admin/scans` matching `User.email`, `Campground.name`, `RecreationArea.name`, `UserScan.destination_name`, or `cast(UserScan.id, String)` case-insensitively (`ilike`). Keep existing `provider_id`, `is_active`, `is_eligible`, `target_status`, and `owner_id` filters intact.
  3. Include `available_providers: list[AdminProviderOption]` in `AdminOperationsTasksResponse` (union of enabled DB providers + any provider IDs/names seen in the recent task buffer, resolved cleanly) and fetch `/api/providers` (already cached by existing `useProviders()` hook) for `AdminScans` provider filter dropdowns.
  4. Add optional query filters `action: str | None`, `actor: str | None` (case-insensitive substring match on `actor.email`), and `subject_type: Literal["user", "scan", "access_request"] | None` to `GET /api/admin/audit`, and render compact mobile cards (`useCompactAdminList()`) in `AdminAudit.tsx`.
  5. Upgrade `AdminScans.tsx` to replace three stacked filter pill rows with a single cohesive `<AdminFilterBar>` (search input + structured `<select>` / segmented controls for Target Health, Scan Setting, Eligibility, and Provider + active removable filter chips + one-click "Clear filters").
- **Rationale**:
  - Completely eliminates hardcoded `provider_id === 1 ? "Recreation.gov" : ...` and hardcoded `Recreation.gov`-only filter buttons across the admin UI.
  - All backend additions are strictly additive and backwards-compatible with existing query parameters, OpenAPI codegen (`task api:generate`), and existing bookmarkable URLs (`/admin/scans?target_status=overdue`, `/admin/invitations?status=pending`).
- **Alternatives considered**:
  - _Client-side scan/audit filtering_: Only filters the current 50-row page instead of searching across all scans or audit events in the database.

---

## 7. Standalone Mode & Visual Regression Strategy

- **Decision**:
  - Keep standalone mode (`RuntimeMode.STANDALONE`) a first-class tested path: `/api/admin/overview` returns `runtime_mode="standalone"` with local scheduler health from `local_operations.get_operations_overview()` and `activity_highlights=None`; `/admin/metrics` renders an informative standalone capability card (explaining that multi-day historical monitoring requires distributed mode, with a direct link to Live Operations' 24-hour / 1,000-task recent history) rather than an outage error banner; `/admin/operations` hides distributed-only `Reserved Tasks` metrics while supporting dynamic provider filtering on local recent task history.
  - Update `src/frontend/tooling/admin-snapshot-mocks.ts` and Playwright visual snapshot routes to cover the revamped Admin Shell, Overview Pulse, Operations, Metrics & Trends (including expanded Focus modal and dark-mode tooltips), Users, Scans, Invitations, Audit Log (desktop + mobile), and standalone mode.
- **Rationale**:
  - Matches Camply's Constitution Principles IV (optional dependency boundaries) and V (automated verification) and prevents regressions across both runtime modes and light/dark themes.
