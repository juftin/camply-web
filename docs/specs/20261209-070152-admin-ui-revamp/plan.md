# Implementation Plan: Admin UI Revamp

**Branch**: `t3/8aa06bb5` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `docs/specs/20261209-070152-admin-ui-revamp/spec.md`

## Summary

Revamp Camply's Admin UI into an informative, easy-to-interpret, and easy-to-navigate Operate-mode workspace across metrics instrumentation, backend APIs, and the React frontend:

- **Worker & Prometheus Metrics**: Add `camply_notification_outcomes_total{channel, outcome}` alongside `camply_notifications_sent_total` to surface notification failures, and upgrade sparse per-second trend queries to human-scale per-minute rates and per-provider error breakdowns.
- **Backend Admin APIs**: Enrich `GET /api/admin/overview` (pending invitation count, shared-target deduplication ratio, live health summary, 24h activity highlights), `GET /api/admin/trends` (server-computed series/metric summaries, domain KPI strips, primary/secondary tiers, anomaly flags, database-resolved provider names, and per-provider health rollups), `GET /api/admin/scans` (free-text search + dynamic `provider_name`), `GET /api/admin/targets/{id}` (`provider_name`), `GET /api/admin/operations/tasks` (`available_providers`), and `GET /api/admin/audit` (`action`, `actor`, `subject_type` filters).
- **Frontend Admin Workspace**: Replace the narrow mid-page pill navigation with a full-width `<AdminShell>` featuring a collapsible left sidebar with live attention badges, mobile Radix `Sheet` drawer, and detail-page breadcrumbs; transform Overview into a calm System Pulse; move all 21+ historical metrics into a dedicated `/admin/metrics` workspace with domain KPI strips, spacious Tier 1 Recharts charts (Campfire Tent light/dark palette, theme-aware tooltips, external interactive legend with high-cardinality controls, `syncId` crosshair hover, per-chart Focus modal and accessible Table toggle), and collapsible Tier 2 diagnostics; focus Operations strictly on live runtime & task logs; and unify search/filter toolbars and responsive mobile cards across Users, Invitations, Scans, and Audit Log.

## Technical Context

**Language/Version**: Python `>=3.11` (dev/CI default 3.15) managed via `uv`; TypeScript 7 (native `tsc`) / React 19 / Vite 8 managed via `pnpm`
**Primary Dependencies**: FastAPI, SQLAlchemy (async), Pydantic v2, `prometheus_client`, `httpx2` (backend/worker); React Router 7, TanStack Query 5, Tailwind CSS 4, Shadcn/UI + Radix primitives (`Dialog`, `Sheet`, `Switch`), Lucide icons, Recharts `^3.11.1` (frontend — zero new npm or PyPI dependencies required)
**Storage**: PostgreSQL (distributed) / SQLite (standalone) for users, scans, targets, providers, access requests, audit events; Valkey for bounded 24h / 1,000-record task telemetry; Prometheus for 30-day historical metrics (distributed only)
**Testing**: `pytest` + `pytest-asyncio` (backend/worker), `vitest` + Testing Library (frontend), Playwright visual regression snapshots (`pnpm run snapshot:check`), `import-linter`, `mypy`, `ruff`, `oxlint`, `oxfmt`, native `tsc`
**Target Platform**: Responsive web application (desktop `1280px+`, tablet `768px`, mobile `375px–390px`) in light and dark themes, supporting both distributed and standalone server runtimes
**Project Type**: Monorepo web application (`src/camply/` Python package + `src/frontend/` React SPA)
**Performance Goals**: Cached `/api/admin/overview` and `/api/admin/trends` responses stay bounded and non-blocking during broker/Prometheus outages (reusing 10s ops cache and 30s trends cache); interactive legend toggles, chart hover sync, and focus dialogs remain responsive with up to 20 series per metric
**Constraints**: Zero new database migrations; strict `import-linter` boundaries (`camply.server` must not import `camply.worker` except existing `local_operations`/`app` exemptions, broker access confined to `camply.server.services.operations`); read-only worker inspection preserved; non-admin authorization rejected on every route; existing bookmarkable admin URLs remain compatible
**Scale/Scope**: 10 admin routes, 4 metrics domains (21+ curated metrics + provider health table), 6 enriched backend admin endpoints, 1 additive worker counter, full desktop/mobile light/dark visual snapshot coverage

## Constitution Check

_GATE: Evaluated pre-design and re-checked post-design against `.specify/memory/constitution.md` (v3.0.0)._

| Principle                                  | Pre-Design Status | Post-Design Status | Verification Notes                                                                                                                                                                                                                                                                                              |
| ------------------------------------------ | ----------------- | ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **I. Reliability & Precision**             | PASS              | PASS               | Missing Prometheus samples remain `null` (rendered as gaps), zero-denominator ratios serialize as `null` (`Unavailable`), partial worker replies report `Unknown` (never `0`), and `camply_notifications_sent_total` is retained alongside `camply_notification_outcomes_total` so 30-day history never breaks. |
| **II. Type Safety & Static Analysis**      | PASS              | PASS               | All new backend DTOs are strictly typed Pydantic v2 models exported to TypeScript via `task api:generate`. Verified with `task check` (`mypy` + native `tsc`) and `task lint` (`ruff` + `oxlint` + `oxfmt`).                                                                                                    |
| **III. Modern Workflow & Automation**      | PASS              | PASS               | All build, codegen, lint, check, and test steps execute through `task` (`task api:generate`, `task backend:imports`, `task lint`, `task check`, `task test`).                                                                                                                                                   |
| **IV. Monorepos & Separation of Concerns** | PASS              | PASS               | Worker counter stays in `src/camply/worker/metrics.py`; server reads Prometheus over HTTP in `src/camply/server/services/trends.py` and DB tables in `src/camply/server/routers/admin.py`; standalone runtime remains free of optional broker/Prometheus imports (`task backend:imports`).                      |
| **V. Automated Verification**              | PASS              | PASS               | Plan covers unit/router tests for every enriched endpoint & standalone mode, Vitest component/page tests for shell, charts, focus mode, filters, and accessibility, plus updated Playwright light/dark desktop & mobile visual snapshots.                                                                       |

No Constitution violations exist.

## Project Structure

### Documentation (this feature)

```text
docs/specs/20261209-070152-admin-ui-revamp/
├── spec.md                  # Feature specification (validated)
├── checklists/
│   └── requirements.md      # Spec quality checklist (16/16 passing)
├── research.md              # Phase 0 design decisions
├── data-model.md            # Phase 1 metrics, DTOs, tiering & state model
├── contracts/
│   ├── admin-api.md         # Phase 1 HTTP API contracts
│   └── admin-ui.md          # Phase 1 frontend shell, routing & chart contracts
├── quickstart.md            # Phase 1 end-to-end validation guide
├── plan.md                  # This implementation plan
└── tasks.md                 # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/
├── camply/
│   ├── worker/
│   │   ├── metrics.py                         # Add NOTIFICATIONS_OUTCOMES_TOTAL counter
│   │   └── tasks/
│   │       └── notifications.py               # Record success/error/skipped outcomes per channel
│   └── server/
│       ├── schemas.py                         # Additive AdminOverview, Trends, ProviderHealth, Scan/Target/Tasks DTOs
│       ├── routers/
│       │   └── admin.py                       # Enrich /overview, /trends, /scans (search + provider_name), /targets, /operations/tasks, /audit (filters)
│       └── services/
│           ├── trends.py                      # Summary stats, domain KPIs, tiers, anomaly flags, human-scale rates, provider rollups, notification failure series
│           ├── operations.py                  # Include dynamic available_providers on task telemetry responses
│           └── local_operations.py            # Mirror dynamic available_providers for standalone recent tasks
└── frontend/
    ├── App.tsx                                # Mount /admin/* inside dedicated <AdminShell>, add /admin/metrics route
    ├── theme.css                              # Add light/dark --chart-1..8 and semantic chart color tokens
    ├── index.css                              # Expose chart color utilities in @theme inline
    ├── lib/
    │   ├── api/                               # Regenerated OpenAPI types (task api:generate) + updated admin query helpers
    │   └── structs.ts                         # Re-export updated admin & trend TypeScript types
    ├── hooks/
    │   └── useAdmin.ts                        # Support new scan search, audit filters, and trend/overview types
    ├── components/
    │   ├── AdminNav.tsx                       # Refactor or replace with AdminShell sidebar nav items + attention badges
    │   └── admin/
    │       ├── AdminShell.tsx                 # Dedicated collapsible sidebar + mobile Sheet drawer + breadcrumb header
    │       ├── AdminFilterBar.tsx             # Unified search + structured selects + removable active filter chips
    │       ├── AdminKpiStrip.tsx              # Scannable KPI cards with headline figures, deltas, and sparklines
    │       ├── AdminProviderHealthTable.tsx   # Per-provider health rollup table with click-to-filter
    │       ├── AdminSecondaryDiagnostics.tsx  # Collapsible Tier 2 diagnostic container with anomaly badge
    │       ├── charts/
    │       │   ├── chartPalette.ts            # Theme-token chart color & semantic series mapping + unit formatters
    │       │   ├── AdminChartTooltip.tsx      # Dark/light theme-aware formatted tooltip
    │       │   ├── AdminChartLegend.tsx       # External interactive legend (toggle, isolate, top-6 + expand for high cardinality)
    │       │   ├── AdminChartCard.tsx         # Spacious chart card with inline headline stats, syncId, per-chart Table toggle & Focus button
    │       │   └── AdminChartFocusDialog.tsx  # Full-width focus inspection modal with per-series stats table
    │       └── AdminTrendsPanel.tsx           # Deprecated/replaced by modular AdminMetrics + charts/* (keep clean exports if needed)
    ├── pages/
    │   └── admin/
    │       ├── AdminOverview.tsx              # System Pulse, Attention Queue, KPIs + deduplication ratio, activity highlights, compact timing strip
    │       ├── AdminMetrics.tsx               # Dedicated 4-domain tiered Metrics & Trends workspace (standalone-aware)
    │       ├── AdminOperations.tsx            # Focused live runtime & Recent Task Results (dynamic providers, legacy ?tab redirect to /admin/metrics)
    │       ├── AdminUsers.tsx                 # Unified AdminFilterBar + AdminShell integration
    │       ├── AdminUserDetail.tsx            # Breadcrumb header + real provider names in scans table
    │       ├── AdminInvites.tsx               # Unified AdminFilterBar + AdminShell integration
    │       ├── AdminScans.tsx                 # Unified search + structured filter bar + real provider names
    │       ├── AdminScanDetail.tsx            # Breadcrumb header + real provider names
    │       ├── AdminTargetDetail.tsx          # Breadcrumb header + real provider names
    │       └── AdminAudit.tsx                 # Action/actor/subject filters + responsive mobile cards
    └── tooling/
        ├── admin-snapshot-mocks.ts            # Update synthetic admin mocks to match enriched overview/trends/provider schemas
        └── run-snapshots.ts                   # Add/update visual baselines for AdminMetrics, focus modal, mobile Audit, etc.
tests/
├── server/
│   ├── test_standalone_admin.py               # Verify enriched standalone overview, operations providers, and trends behavior
│   └── routers/
│       ├── test_admin.py                      # Verify overview pulse/health, scan search, provider_name, audit filters, authz
│       ├── test_trends.py                     # Verify summaries, KPIs, tiers, anomaly flags, human-scale units, provider rollups, notification outcomes
│       └── test_operations.py                 # Verify dynamic available_providers on tasks endpoint
└── worker/
    └── test_notification_metrics.py           # Verify camply_notification_outcomes_total increments across channels/outcomes
```

**Structure Decision**: Keep Camply's established monorepo layout (`src/camply/` + `src/frontend/` + `tests/`), adding modular frontend components under `src/frontend/components/admin/` and `src/frontend/components/admin/charts/` while confining backend changes to existing worker metrics, server schemas, `admin.py`, `trends.py`, `operations.py`, and `local_operations.py`.

## Phased Delivery Strategy

1. **Phase A — Worker Metric Instrumentation**: Add `camply_notification_outcomes_total{channel, outcome}` in `worker/metrics.py`, record outcomes in `worker/tasks/notifications.py`, and add unit tests verifying success/error/skipped increments while preserving `camply_notifications_sent_total`.
2. **Phase B — Backend Admin & Trends Enhancements**: Update Pydantic DTOs in `server/schemas.py`, upgrade `server/services/trends.py` (summaries, KPIs, tiers, anomaly flags, human-scale units, notification failure series, DB-resolved provider names, provider health rollups), enrich `server/routers/admin.py` (`/overview` pulse + health + highlights, `/scans` search + `provider_name`, `/targets/{id}` `provider_name`, `/audit` filters), and add `available_providers` to `operations.py` / `local_operations.py`. Verify with `pytest` and `task backend:imports`.
3. **Phase C — OpenAPI Type Sync & Frontend Theme Tokens**: Run `task api:generate`, update `src/frontend/lib/api/` & `src/frontend/hooks/useAdmin.ts`, and add light/dark Campfire Tent chart tokens to `src/frontend/theme.css` and `src/frontend/index.css`.
4. **Phase D — Admin Shell, Navigation & Breadcrumbs**: Build `AdminShell.tsx` (collapsible left sidebar, live attention badges from `useAdminOverview()`, mobile Radix `Sheet`, sticky breadcrumb/action header), wire `/admin/*` routes and `/admin/metrics` in `App.tsx`, and preserve backwards compatibility for `/admin/operations?tab=...`.
5. **Phase E — Modular Charting & Metrics Workspace (`AdminMetrics`)**: Build `chartPalette.ts`, `AdminChartTooltip`, `AdminChartLegend`, `AdminChartCard`, `AdminChartFocusDialog`, `AdminKpiStrip`, `AdminProviderHealthTable`, `AdminSecondaryDiagnostics`, and `AdminMetrics.tsx` with `syncId` hover correlation, per-chart table view, focus modal, high-cardinality series controls, and standalone degradation.
6. **Phase F — Overview Pulse, Focused Operations & Management/Audit Views**: Revamp `AdminOverview.tsx`, streamline `AdminOperations.tsx` (remove embedded trend tabs, use dynamic `available_providers`), build `AdminFilterBar.tsx`, revamp `AdminScans.tsx`, `AdminAudit.tsx` (filters + mobile cards), `AdminUsers.tsx`, `AdminInvites.tsx`, and detail pages (`AdminUserDetail`, `AdminScanDetail`, `AdminTargetDetail`) with real provider names and breadcrumbs.
7. **Phase G — Automated Verification, Snapshots & Docs**: Update frontend Vitest tests, Playwright snapshot mocks (`admin-snapshot-mocks.ts`) and baselines (`pnpm run snapshot:update`), verify zero horizontal overflow and dark/light contrast, run `task lint`, `task check`, `task test`, and update `docs/CHECKLIST.md` & `docs/architecture/DESIGN_FRONTEND.md` as appropriate.

## Complexity Tracking

No Constitution violations requiring justification.
