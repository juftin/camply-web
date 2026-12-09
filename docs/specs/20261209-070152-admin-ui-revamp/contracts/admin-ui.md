# Frontend UI & Interaction Contract: Admin UI Revamp

**Feature**: [spec.md](../spec.md)
**Research**: [research.md](../research.md)
**Date**: 2026-12-09

---

## 1. Route Map & Backwards Compatibility

All routes are protected by `<AdminRoute>` and render inside `<AdminShell>` (outside the public camper `<Layout>`):

| Route                      | Page Component      | Breadcrumb Trail                                                                                                                    |
| -------------------------- | ------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `/admin`                   | `AdminOverview`     | `Overview`                                                                                                                          |
| `/admin/operations`        | `AdminOperations`   | `Operations` _(if `?tab=worker\|api\|provider` is present, redirects to `/admin/metrics?domain=<tab>` preserving `*_range` params)_ |
| `/admin/metrics`           | `AdminMetrics`      | `Metrics & Trends`                                                                                                                  |
| `/admin/users`             | `AdminUsers`        | `Users`                                                                                                                             |
| `/admin/users/:userId`     | `AdminUserDetail`   | `Users › <email>`                                                                                                                   |
| `/admin/invitations`       | `AdminInvites`      | `Invitations`                                                                                                                       |
| `/admin/scans`             | `AdminScans`        | `Scans`                                                                                                                             |
| `/admin/scans/:scanId`     | `AdminScanDetail`   | `Scans › <destination_name>`                                                                                                        |
| `/admin/targets/:targetId` | `AdminTargetDetail` | `Scans › Shared Target (<campground_name>)`                                                                                         |
| `/admin/audit`             | `AdminAudit`        | `Audit Log`                                                                                                                         |

---

## 2. `<AdminShell>` Layout & Sidebar Contract

- **Desktop (`>= 1024px`)**: Full-height flex layout (`min-h-screen bg-background`) with:
  - Collapsible left sidebar (`w-60` expanded / `w-16` collapsed, persisted in `localStorage["camply.admin.sidebarCollapsed"]`), subtle neutral separation (`bg-muted/30 border-r`), Camply brand mark + `"Admin"` label at top, collapse toggle button with `aria-expanded`.
  - Grouped navigation landmarks:
    - **Monitor**: `Overview` (`/admin`), `Operations` (`/admin/operations`, warning dot when `health.queue_status === "disconnected" || health.scheduler_status === "failed" || health.operations_stale || (health.runtime_mode === "distributed" && health.responding_workers === 0)`), `Metrics & Trends` (`/admin/metrics`, muted `"Standalone"` hint in standalone mode).
    - **Manage**: `Users` (`/admin/users`), `Invitations` (`/admin/invitations`, count badge when `pending_access_requests > 0`), `Scans` (`/admin/scans`, amber count badge when `overdue_targets > 0`).
    - **Governance**: `Audit Log` (`/admin/audit`).
  - Sidebar footer: Theme switcher (Light/Dark), `"Back to Camply"` link (`/dashboard`), and signed-in admin email badge.
- **Mobile & Tablet (`< 1024px`)**:
  - Sticky top bar with hamburger trigger opening a focus-trapped Radix `Sheet` drawer containing the same grouped navigation + attention badges + footer utilities.
  - Clicking any link, clicking the backdrop, or pressing `Escape` closes the drawer and restores focus.
- **Content Workspace**:
  - Sticky workspace header bar showing clickable breadcrumbs (on detail views) or section title + optional page-level action slot (`Create User`, `Sync Providers`, `Refresh`).
  - Generous content container (`w-full max-w-[1520px] mx-auto px-4 sm:px-6 lg:px-8 py-6`) — breaking out of the cramped `max-w-6xl` ceiling.

---

## 3. Charting, Palette & Focus Mode Contract (`src/frontend/components/admin/charts/`)

### Theme-Aware Chart Palette (`src/frontend/theme.css`)

Define accessible, Campfire-Tent-harmonized chart tokens for `:root` and `.dark`:

| Token                      | Role                                                                                                                                                                                                                   |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--chart-1` .. `--chart-8` | Categorical series colors tuned for WCAG contrast against `--card` in both light (parchment) and dark (espresso) themes (lead campfire amber, deep pine teal, sage green, slate blue, plum, rust/coral, ochre, steel). |
| `--chart-success`          | Semantic positive / `2xx` / `success` / `acquired` series.                                                                                                                                                             |
| `--chart-warning`          | Semantic caution / `4xx` / `retrying` / `skipped` series.                                                                                                                                                              |
| `--chart-danger`           | Semantic error / `5xx` / `failed` / `provider_error` series.                                                                                                                                                           |
| `--chart-grid`             | Low-contrast gridline stroke derived from `--border`.                                                                                                                                                                  |

### `<AdminChartCard>` Behavioral Contract

1. **Header**: Metric title, concise description, unit badge, inline headline summary (`summary.headline_label` + formatted `summary.headline_value` in `tabular-nums`, plus optional secondary stat), per-chart `Chart | Table` segmented toggle, and `Expand` focus button.
2. **Plot Canvas**:
   - Standard Tier 1 card: `h-72` (`288px`).
   - Wide/lead Tier 1 card (`layout="wide"`): spans full 12-column row (`lg:col-span-2`), `h-80` (`320px`).
   - Focus modal (`<AdminChartFocusDialog>`): `h-[420px]` full-width canvas + per-series summary table (Series, Latest, Average, Min, Max, Total/Delta).
   - Every chart connects to sibling charts in the same domain via `syncId={`admin-trends-${domain}`}`.
   - Null points render with `connectNulls={false}` (explicit visual gaps, never bridged as zero).
3. **Tooltip (`<AdminChartTooltip>`)**:
   - Styled via `bg-popover text-popover-foreground border border-border rounded-md shadow-md` (fully legible in dark & light themes).
   - Displays localized full timestamp + timezone, series swatch, label, and formatted value + unit (`"No measurement"` for null).
4. **External Interactive Legend (`<AdminChartLegend>`)**:
   - Rendered OUTSIDE `<ResponsiveContainer>` so it NEVER compresses plot height.
   - Click a series pill to toggle visibility; click its isolate button (or double-click) to isolate that single series (with one-click `"Show all"` reset).
   - When `series.length > 6`, defaults to showing the top 6 series ranked by `summary.max ?? summary.average ?? 0`, with a `"+N more"` toggle to reveal/select remaining series.
5. **Per-Chart Accessible Table**:
   - Toggling a single card to `Table` replaces only that card's canvas with a scrollable `<table>` (sticky header, localized timestamps, `tabular-nums`, `"No measurement"` for nulls) without affecting sibling charts.

---

## 4. Component & Filter Bar Contracts

- **`<AdminKpiStrip>`**: Responsive 2–4 column grid of scannable KPI cards (`tabular-nums`, semantic status dot/badge, concise context line, optional compact sparkline, `"Unavailable"` styling when `value === null`).
- **`<AdminSecondaryDiagnostics>`**: Collapsible disclosure panel at the bottom of each Metrics & Trends domain showing the count of hidden diagnostic charts and an amber/red `"Attention"` badge whenever any child metric has `has_anomaly === true`.
- **`<AdminProviderHealthTable>`**: Top panel on the `Booking Providers` domain listing every provider's name, status badge, active/overdue targets, period checks, period errors, and error %, with clicking a provider row setting `?provider=<key>` to filter the charts below (and a clear chip to return to All Providers).
- **`<AdminFilterBar>`**: Unified single-row (wrapping cleanly on mobile) filter toolbar reused across `AdminScans`, `AdminUsers`, `AdminInvites`, `AdminOperations` (Recent Tasks), and `AdminAudit`: search input, structured `<select>` / segmented controls, active removable filter chips, and one-click `"Clear filters"` button whenever any filter is active.
- **Responsive List/Card Parity**: `AdminUsers`, `AdminInvites`, `AdminScans`, AND `AdminAudit` all switch via `useCompactAdminList()` (`< 768px`) to accessible stacked cards with `min-h-11` (`44px`) touch targets.
