# Backend API Contract: Admin UI Revamp

**Feature**: [spec.md](../spec.md)
**Data Model**: [data-model.md](../data-model.md)
**Date**: 2026-12-09

All endpoints live under `/api/admin`, require `AdminUserDep` (`401` unauthenticated, `403` non-admin), remain strictly additive/backwards-compatible for existing fields, and regenerate frontend TypeScript types via `task api:generate`.

---

## 1. `GET /api/admin/overview`

Returns aggregate counts, shared-target deduplication ratio, pending invitation count, live runtime health rollup, and optional 24h activity highlights.

### Response `200 OK` (`AdminOverviewResponse`)

```json
{
  "total_users": 42,
  "scanning_enabled_users": 39,
  "suspended_users": 3,
  "total_scans": 84,
  "saved_active_scans": 68,
  "eligible_scans": 60,
  "total_targets": 25,
  "eligible_targets": 20,
  "dormant_targets": 5,
  "overdue_targets": 1,
  "pending_access_requests": 4,
  "deduplication_ratio": 3.0,
  "heartbeat_interval_seconds": 300,
  "target_cooldown_seconds": 55,
  "overdue_threshold_seconds": 655,
  "health": {
    "runtime_mode": "distributed",
    "queue_status": "connected",
    "scheduler_status": null,
    "responding_workers": 2,
    "operations_stale": false,
    "historical_trends_enabled": true,
    "monitoring_available": true,
    "degraded_providers": 0,
    "overall_status": "degraded",
    "error_message": null
  },
  "activity_highlights": {
    "window": "24h",
    "checks_performed_24h": 1420.0,
    "notifications_sent_24h": 38.0,
    "notifications_failed_24h": 1.0,
    "api_error_rate_pct": 0.12,
    "provider_error_rate_pct": 0.45
  }
}
```

### Degraded & Standalone Semantics

- **Standalone mode**: `health.runtime_mode = "standalone"`, `health.queue_status = "standalone"`, `health.scheduler_status = "running" | "stopping" | "failed"`, `health.historical_trends_enabled = false`, `health.monitoring_available = null`, `activity_highlights = null`.
- **Broker/Monitoring outage**: Never raises `500`; `health.operations_stale = true`, `health.responding_workers = null` if inspection failed, `health.monitoring_available = false`, and `activity_highlights = null` (or cached values if available).
- **Zero eligible targets**: `deduplication_ratio = null`.

---

## 2. `GET /api/admin/trends`

Proxies allowlisted PromQL queries from Prometheus, attaches real human-readable provider names from the database, computes per-series & per-metric summaries, builds domain KPI strips, and (for `group=provider`) merges DB target counts into per-provider health rollups.

### Query Parameters

| Param       | Type             | Default   | Constraints                                          |
| ----------- | ---------------- | --------- | ---------------------------------------------------- |
| `group`     | `string`         | `"usage"` | `"usage" \| "api" \| "worker" \| "provider"`         |
| `range`     | `string`         | `"24h"`   | `"24h" \| "7d" \| "30d"`                             |
| `endpoint`  | `string \| null` | `null`    | Exact PromQL-escaped route filter (`group=api`)      |
| `task_name` | `string \| null` | `null`    | Exact PromQL-escaped task filter (`group=worker`)    |
| `provider`  | `string \| null` | `null`    | Exact PromQL-escaped provider key (`group=provider`) |

### Response `200 OK` (`AdminTrendsResponse`)

```json
{
  "group": "provider",
  "range": "24h",
  "step_seconds": 900,
  "start_time": "2026-12-08T07:00:00Z",
  "end_time": "2026-12-09T07:00:00Z",
  "timezone": "UTC",
  "last_successful_at": "2026-12-09T07:00:00Z",
  "available": true,
  "error_message": null,
  "kpis": [
    {
      "id": "provider_checks_rate",
      "label": "Checks per Minute",
      "value": 14.2,
      "unit": "checks/min",
      "context": "20,448 checks in last 24h",
      "status": "neutral",
      "sparkline": [12.1, 13.4, 14.2]
    },
    {
      "id": "provider_error_rate",
      "label": "Provider Error Rate",
      "value": 0.45,
      "unit": "%",
      "context": "92 errors in last 24h",
      "status": "good",
      "sparkline": [0.2, 0.5, 0.45]
    }
  ],
  "provider_health": [
    {
      "provider_id": 1,
      "provider_key": "1",
      "provider_name": "Recreation.gov",
      "enabled": true,
      "active_targets": 14,
      "overdue_targets": 0,
      "checks_total": 18200.0,
      "errors_total": 42.0,
      "error_rate_pct": 0.23,
      "status": "healthy"
    }
  ],
  "available_providers": [
    { "id": 1, "key": "1", "name": "Recreation.gov", "enabled": true }
  ],
  "metrics": [
    {
      "metric_id": "provider_checks_volume",
      "title": "Booking Provider Checks",
      "description": "Availability checks per minute, grouped by booking provider and result.",
      "unit": "checks/min",
      "chart_type": "line",
      "tier": "primary",
      "layout": "wide",
      "has_anomaly": false,
      "summary": {
        "headline_label": "Latest",
        "headline_value": 14.2,
        "secondary_label": "24h total",
        "secondary_value": 20448.0
      },
      "series": [
        {
          "name": "Recreation.gov · success",
          "labels": {
            "provider": "1",
            "provider_name": "Recreation.gov",
            "status": "success"
          },
          "summary": {
            "latest": 12.6,
            "average": 11.8,
            "min": 4.2,
            "max": 19.4,
            "total": 18158.0,
            "delta": null,
            "delta_pct": null,
            "sample_count": 96
          },
          "points": [
            { "timestamp": "2026-12-09T06:45:00Z", "value": 12.4 },
            { "timestamp": "2026-12-09T07:00:00Z", "value": 12.6 }
          ]
        }
      ]
    }
  ]
}
```

### Degraded & Standalone Semantics

- **Standalone mode**: `available = false`, `metrics = []`, `kpis = []`, `provider_health` populated with database `active_targets`/`overdue_targets` and `checks_total = null, errors_total = null, error_rate_pct = null, status = "unavailable"` when `group == "provider"` (and `[]` for other groups), `error_message = "Historical trends are disabled in standalone mode"`.
- **Prometheus unreachable**: `available = false`, returns last cached `metrics` / `kpis` / `provider_health` with `last_successful_at` preserved (or empty lists when no cache exists).
- **Zero-denominator ratios**: `value = null` and KPI `status = "unavailable"` (never `0` or `100`).

---

## 3. `GET /api/admin/scans` (Extended Filters & Provider Names)

### Added Query Parameters

| Param    | Type             | Default | Semantics                                                                                                                                                    |
| -------- | ---------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `search` | `string \| null` | `null`  | Case-insensitive substring match across `User.email`, `Campground.name`, `RecreationArea.name`, `UserScan.destination_name`, or `cast(UserScan.id, String)`. |

_(Existing parameters `owner_id`, `provider_id`, `is_active`, `is_eligible`, `target_status`, `limit`, `offset` remain unchanged.)_

### Response Changes (`AdminScanItem`, `AdminScanDetailResponse`, `AdminTargetDetailResponse`)

- Each item now includes `provider_name: str` resolved from `providers.name` (falling back to `f"Provider {provider_id}"` only if a row is unexpectedly absent from `providers`).

---

## 4. `GET /api/admin/operations/tasks` (Dynamic Providers)

### Response Changes (`AdminOperationsTasksResponse`)

- Adds `available_providers: list[AdminProviderOption]` combining enabled catalog providers with any providers observed in recent task records so the Operations task filter dropdown/pills dynamically reflect all configured and observed providers in both distributed and standalone runtimes.
- Existing `provider` filter continues to match by stringified `provider_id` OR case-insensitive provider name.

---

## 5. `GET /api/admin/audit` (Filtering Added)

### Added Query Parameters

| Param          | Type                                           | Default | Semantics                                                                                                                                                                                     |
| -------------- | ---------------------------------------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `action`       | `string \| null`                               | `null`  | Exact match on `AdminAuditEvent.action` (e.g., `"user.scanning_enabled"`, `"scan.is_active"`, `"user.is_admin"`, `"user.is_invited"`, `"access_request.approve"`, `"access_request.reject"`). |
| `actor`        | `string \| null`                               | `null`  | Case-insensitive substring match on acting administrator email (`User.email`).                                                                                                                |
| `subject_type` | `"user" \| "scan" \| "access_request" \| null` | `null`  | Exact match on `AdminAuditEvent.subject_type`.                                                                                                                                                |

_(Existing `limit`, `offset`, and `AdminAuditListResponse` response shape remain unchanged.)_
