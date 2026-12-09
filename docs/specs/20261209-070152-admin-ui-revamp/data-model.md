# Data Model & Observability Schemas: Admin UI Revamp

**Feature**: [spec.md](spec.md)
**Research**: [research.md](research.md)
**Date**: 2026-12-09

No database schema migrations are required. All enhancements build on existing SQLAlchemy models (`User`, `UserScan`, `UniqueTarget`, `Provider`, `AccessRequest`, `AdminAuditEvent`, `Campground`, `RecreationArea`), additive Prometheus worker instrumentation, and enriched Pydantic response DTOs in `src/camply/server/schemas.py` (automatically mirrored to TypeScript via `task api:generate`).

---

## 1. Worker Prometheus Metric Addition

Defined in `src/camply/worker/metrics.py` and recorded in `src/camply/worker/tasks/notifications.py`:

| Metric Name                          | Type      | Labels               | Semantics                                                                                                                                                                                                                                                                           |
| ------------------------------------ | --------- | -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `camply_notification_outcomes_total` | `Counter` | `channel`, `outcome` | Counts every notification delivery attempt by channel (`pushover`, `ntfy`, `web_push`, `area_outbox`) and normalized outcome (`success`, `error`, `skipped`). Emitted alongside the existing `camply_notifications_sent_total` counter (retained for 30-day historical continuity). |

### Recording Rules

- `notifications.send_pushover`: increments `outcome="success"` when `result["status"] == "success"`, `outcome="skipped"` when `result["status"] == "skipped"`, and `outcome="error"` on terminal failure or exception.
- `notifications.send_ntfy`: increments `outcome="success"`, `outcome="skipped"`, or `outcome="error"` by delivery result/exception.
- `notifications.send_web_push`: increments `outcome="success"`, `outcome="skipped"`, or `outcome="error"` (on both permanent and transient failures).
- `notifications.send_area_alerts`: increments `channel="area_outbox"` with `outcome="success"`, `outcome="skipped"`, or `outcome="error"` per processed outbox delivery.

---

## 2. Backend Response Entities (`src/camply/server/schemas.py`)

### 2.1 `AdminOverviewHealthSummary`

High-level runtime health attached to `AdminOverviewResponse`.

| Field                       | Type                                                         | Constraints / Semantics                                                                                                                                                                                                      |
| --------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `runtime_mode`              | `"standalone" \| "distributed"`                              | Active backend execution mode.                                                                                                                                                                                               |
| `queue_status`              | `"connected" \| "disconnected" \| "standalone" \| "unknown"` | Broker connectivity in distributed mode; `"standalone"` in standalone mode; `"unknown"` if inspection unavailable.                                                                                                           |
| `scheduler_status`          | `"running" \| "stopping" \| "failed" \| None`                | Populated in standalone mode; `None` in distributed mode.                                                                                                                                                                    |
| `responding_workers`        | `int \| None`                                                | Count of online/responding workers; `None` when inspection is unavailable (never `0` when unknown).                                                                                                                          |
| `operations_stale`          | `bool`                                                       | `True` if operations inspection fell back to a cached snapshot or encountered an error.                                                                                                                                      |
| `historical_trends_enabled` | `bool`                                                       | `False` in standalone mode, `True` in distributed mode.                                                                                                                                                                      |
| `monitoring_available`      | `bool \| None`                                               | `True` when Prometheus responded recently, `False` when unreachable, `None` in standalone mode.                                                                                                                              |
| `degraded_providers`        | `int`                                                        | Count of providers currently exceeding the error-rate degradation threshold in the 24h window (`0` when healthy or unavailable).                                                                                             |
| `overall_status`            | `"healthy" \| "degraded" \| "offline"`                       | Derived state: `"offline"` if broker disconnected or standalone scheduler failed; `"degraded"` if stale, zero workers responding in distributed mode, overdue targets > 0, or degraded providers > 0; otherwise `"healthy"`. |
| `error_message`             | `str \| None`                                                | Optional concise operator-facing explanation when degraded or offline.                                                                                                                                                       |

### 2.2 `AdminActivityHighlights`

Optional compact 24h activity rollup embedded in `AdminOverviewResponse` (present in distributed mode when Prometheus responds; `None` in standalone mode or when monitoring is offline).

| Field                      | Type             | Semantics                                                              |
| -------------------------- | ---------------- | ---------------------------------------------------------------------- |
| `window`                   | `Literal["24h"]` | Always `"24h"`.                                                        |
| `checks_performed_24h`     | `float \| None`  | Estimated total availability checks in last 24h (`None` if no series). |
| `notifications_sent_24h`   | `float \| None`  | Estimated successful notifications in last 24h.                        |
| `notifications_failed_24h` | `float \| None`  | Estimated failed notifications in last 24h.                            |
| `api_error_rate_pct`       | `float \| None`  | Overall HTTP 5xx share in last 24h (`None` when zero requests).        |
| `provider_error_rate_pct`  | `float \| None`  | Overall provider error share in last 24h (`None` when zero checks).    |

### 2.3 `AdminOverviewResponse` (Extended — Additive)

Retains all 13 existing fields and adds:

| New Field                 | Type                              | Default / Semantics                                                                     |
| ------------------------- | --------------------------------- | --------------------------------------------------------------------------------------- |
| `pending_access_requests` | `int`                             | Count of `AccessRequest` rows with `status == "pending"`.                               |
| `deduplication_ratio`     | `float \| None`                   | `round(eligible_scans / eligible_targets, 2)` when `eligible_targets > 0`, else `None`. |
| `health`                  | `AdminOverviewHealthSummary`      | Live operational health rollup.                                                         |
| `activity_highlights`     | `AdminActivityHighlights \| None` | Compact 24h metrics pulse when distributed monitoring is available.                     |

### 2.4 `AdminProviderOption`

Canonical provider selector option used across Trends, Operations Tasks, and Scans.

| Field     | Type          | Semantics                                                                                             |
| --------- | ------------- | ----------------------------------------------------------------------------------------------------- |
| `id`      | `int \| None` | Database `providers.id` (`None` only for legacy/unknown string-labeled tasks).                        |
| `key`     | `str`         | Query parameter value (canonical stringified provider ID, e.g., `"1"`).                               |
| `name`    | `str`         | Human-readable provider name from `providers.name` (e.g., `"Recreation.gov"`, `"ReserveCalifornia"`). |
| `enabled` | `bool`        | Whether the provider is currently enabled in the catalog.                                             |

### 2.5 `ProviderHealthItem`

Per-provider operational rollup returned in `AdminTrendsResponse` (when `group == "provider"`).

| Field             | Type                                                 | Semantics                                                                                                                                                                             |
| ----------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `provider_id`     | `int \| None`                                        | Provider ID when matched to `providers` table.                                                                                                                                        |
| `provider_key`    | `str`                                                | Label key used for filtering provider trend queries.                                                                                                                                  |
| `provider_name`   | `str`                                                | Human-readable display name.                                                                                                                                                          |
| `enabled`         | `bool`                                               | Catalog enabled flag.                                                                                                                                                                 |
| `active_targets`  | `int`                                                | Count of eligible shared targets for this provider.                                                                                                                                   |
| `overdue_targets` | `int`                                                | Count of overdue eligible shared targets for this provider.                                                                                                                           |
| `checks_total`    | `float \| None`                                      | Estimated availability checks performed in the selected range (`None` when unavailable).                                                                                              |
| `errors_total`    | `float \| None`                                      | Estimated provider API errors in the selected range (`None` when unavailable).                                                                                                        |
| `error_rate_pct`  | `float \| None`                                      | `round((errors_total / checks_total) * 100, 2)` when `checks_total > 0`, else `None` (never fabricated `0%` or `100%`).                                                               |
| `status`          | `"healthy" \| "degraded" \| "idle" \| "unavailable"` | `"unavailable"` if monitoring offline; `"degraded"` if `error_rate_pct >= 5.0` or `overdue_targets > 0`; `"idle"` if `checks_total == 0` and `active_targets == 0`; else `"healthy"`. |

### 2.6 Trend Summaries & Tiered Metric DTOs

#### `TrendSeriesSummary`

Computed server-side over all finite non-null points in `TrendSeries.points`:

| Field          | Type            | Semantics                                                                                                                     |
| -------------- | --------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `latest`       | `float \| None` | Most recent non-null sample value.                                                                                            |
| `average`      | `float \| None` | Arithmetic mean of non-null samples.                                                                                          |
| `min`          | `float \| None` | Minimum non-null sample.                                                                                                      |
| `max`          | `float \| None` | Maximum non-null sample.                                                                                                      |
| `total`        | `float \| None` | Estimated cumulative total across the selected range for rate/volume counters; `None` for gauges, percentages, and quantiles. |
| `delta`        | `float \| None` | `latest - first_non_null` for gauge/level metrics; `None` if fewer than 2 non-null points or not applicable.                  |
| `delta_pct`    | `float \| None` | Percentage change relative to `first_non_null` when `first_non_null > 0`.                                                     |
| `sample_count` | `int`           | Count of non-null observations (`0` indicates no data in range).                                                              |

#### `TrendMetricSummary`

Headline rollup displayed inline inside `<AdminChartCard>` headers:

| Field             | Type            | Semantics                                                                                                  |
| ----------------- | --------------- | ---------------------------------------------------------------------------------------------------------- |
| `headline_label`  | `str`           | Short label describing the headline figure (e.g., `"Latest"`, `"Total (24h)"`, `"Average"`, `"Peak p95"`). |
| `headline_value`  | `float \| None` | Primary numeric figure (`None` when unavailable).                                                          |
| `secondary_label` | `str \| None`   | Optional secondary comparison label (e.g., `"Change"`, `"Peak"`, `"Avg"`).                                 |
| `secondary_value` | `float \| None` | Optional secondary figure.                                                                                 |

#### `TrendDomainKpi`

Scannable KPI card rendered in the top strip of each Metrics & Trends domain:

| Field       | Type                                                            | Semantics                                                                                                          |
| ----------- | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `id`        | `str`                                                           | Stable identifier (e.g., `"registered_users"`, `"provider_error_rate"`).                                           |
| `label`     | `str`                                                           | Human-readable KPI title.                                                                                          |
| `value`     | `float \| None`                                                 | Headline number; `None` when unavailable or zero-denominator.                                                      |
| `unit`      | `str`                                                           | Unit token (`"users"`, `"scans"`, `"targets"`, `"checks/min"`, `"req/min"`, `"ms"`, `"%"`, `"count"`, `"ratio"`).  |
| `context`   | `str \| None`                                                   | Concise human-readable context line (e.g., `"+3 in last 24h"`, `"1,240 checks total"`, `"17 active · 6 targets"`). |
| `status`    | `"neutral" \| "good" \| "warning" \| "danger" \| "unavailable"` | Semantic accent token.                                                                                             |
| `sparkline` | `list[float \| None]`                                           | Optional compact series (up to 24 points) for inline sparkline rendering.                                          |

#### `TrendSeries`, `TrendMetric`, `AdminTrendsResponse` (Extended — Additive)

- `TrendSeries`: adds `summary: TrendSeriesSummary | None = None`.
- `TrendMetric`: adds `tier: Literal["primary", "secondary"] = "primary"`, `layout: Literal["wide", "standard"] = "standard"`, `summary: TrendMetricSummary | None = None`, and `has_anomaly: bool = False`.
- `AdminTrendsResponse`: adds `kpis: list[TrendDomainKpi] = []`, `provider_health: list[ProviderHealthItem] = []`, and `available_providers: list[AdminProviderOption] = []`.

### 2.7 Provider Name Enrichment on Existing DTOs (Additive)

- `AdminScanItem`: adds `provider_name: str = ""` (populated from `providers.name`).
- `AdminScanDetailResponse`: adds `provider_name: str = ""`.
- `AdminTargetDetailResponse`: adds `provider_name: str = ""`.
- `AdminOperationsTasksResponse`: adds `available_providers: list[AdminProviderOption] = []`.

---

## 3. Curated Metrics Domain & Tier Mapping (All 21+ Metrics Preserved)

| Domain (`group`) | Tier 1 (Primary — Spacious Canvas)                                                                                                                                                                                                                                       | Tier 2 (Secondary — Collapsible Diagnostics)                                                                                                        |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| `usage`          | `registered_users` (wide), `scan_activity` (Active vs. Eligible), `polling_demand` (Total vs. Eligible Targets), `search_throughput` (`req/min`)                                                                                                                         | `new_users` (interval bars), `scans_created` (interval bars)                                                                                        |
| `worker`         | `application_outcomes` (wide — Success/Error/Skipped/Retrying, `outcomes/min`), `results_and_notifications` (wide — Openings Saved, Notifications Delivered, Notification Failures, `events/min`), `task_duration` (p50/p95/p99, `ms`), `targets_checked` (`checks/min`) | `tasks_executed_per_min` (`tasks/min` by task), `task_success_failure_rate` (`%`), `discovery_vs_enqueued` (`targets/min`), `lock_contention` (`%`) |
| `api`            | `api_requests_by_endpoint` (wide — `req/min` by route, high-cardinality selector), `request_latency` (p50/p95/p99, `ms`), `http_status_rates` (2xx/4xx/5xx `%`)                                                                                                          | `server_errors_by_endpoint` (`errors/min` by route — sets `has_anomaly=True` when any value > 0)                                                    |
| `provider`       | **Provider Health Summary Table** + `provider_checks_volume` (wide — `checks/min` by provider & status), `provider_error_rate` (`%` by provider — sets `has_anomaly=True` when >= 5%)                                                                                    | `provider_errors` (`errors/min` by provider — sets `has_anomaly=True` when any value > 0)                                                           |

---

## 4. State Transitions & Frontend Client State

### Sidebar Collapse State

- Persisted in `localStorage` under `camply.admin.sidebarCollapsed` (`"true" | "false"`, defaults to `"false"` on viewports `>= 1024px`).
- Mobile/tablet drawer (`< 1024px`) is always ephemeral local state, auto-closing on route change or Escape.

### Metrics & Trends URL State (`/admin/metrics`)

- `?domain=usage|worker|api|provider` (default `"usage"`)
- `?range=24h|7d|30d` (default `"24h"`, shared across all 4 domains!)
- `?provider=<provider_key>` (optional filter active on `provider` domain)
- Per-chart local view states (`chart | table`, visible/isolated series set, focused metric modal ID, secondary diagnostics expanded state) stay responsive and preserve selections across background refetches; secondary diagnostics auto-expands or highlights an anomaly pill when `metrics.some(m => m.tier === "secondary" && m.has_anomaly)`.

### Scans & Audit URL State

- `/admin/scans`: `?search=...&provider_id=...&target_status=all|overdue|active|dormant&status=all|active|paused&eligibility=all|eligible|ineligible&page=...`
- `/admin/audit`: `?action=...&actor=...&subject_type=all|user|scan|access_request&page=...`
- Any filter mutation resets `page` to `0` (omitted from URL when `0`).
