/** Synthetic admin responses for deterministic screenshot capture. */
import type { Page } from "@playwright/test";
import type {
  AdminScanItem,
  AdminUserDetailResponse,
  TrendMetric,
} from "../lib/structs";

const NOW = "2026-10-10T12:00:00Z";
const USERS: AdminUserDetailResponse[] = [
  {
    id: "user-snap-1",
    email: "admin@example.test",
    auth0_id: null,
    is_admin: true,
    is_invited: true,
    scanning_enabled: true,
    has_pushover_token: true,
    must_change_password: false,
    total_scans: 2,
    active_scans: 1,
    created_at: "2026-10-01T12:00:00Z",
    updated_at: NOW,
  },
  {
    id: "user-snap-2",
    email: "camper@example.test",
    auth0_id: "synthetic|camper",
    is_admin: false,
    is_invited: true,
    scanning_enabled: false,
    has_pushover_token: true,
    must_change_password: false,
    total_scans: 1,
    active_scans: 1,
    created_at: "2026-10-05T12:00:00Z",
    updated_at: NOW,
  },
];
const AVAILABLE_PROVIDERS = [
  { id: 1, key: "1", name: "Recreation.gov", enabled: true },
  { id: 2, key: "2", name: "ReserveCalifornia", enabled: true },
];
const SCANS: AdminScanItem[] = USERS.map((user, index) => ({
  id: `scan-mock-${index + 1}`,
  user_id: user.id,
  user_email: user.email,
  target_id: "target-mock-1",
  provider_id: index === 0 ? 1 : 2,
  provider_name: index === 0 ? "Recreation.gov" : "ReserveCalifornia",
  campground_id: index === 0 ? "232447" : "714",
  campground_name:
    index === 0 ? "Upper Pines Campground" : "Pfeiffer Big Sur State Park",
  start_date: "2026-11-15",
  end_date: "2026-11-19",
  status: "active",
  is_active: true,
  is_eligible: user.scanning_enabled,
  user_scanning_enabled: user.scanning_enabled,
  last_checked_at: NOW,
  found_count: 2,
  created_at: user.created_at,
}));
const TASKS = [
  {
    task_id: "task-mock-1",
    event_id: "event-mock-1",
    attempt: 1,
    task_name: "search.check_availability",
    worker: "celery@worker-1",
    finished_at: NOW,
    duration_ms: 1250,
    entity_type: "target",
    entity_id: "target-mock-1",
    outcome: "success",
    reason: null,
    provider_id: 1,
    provider_name: "Recreation.gov",
    search_name: "Upper Pines",
    search_dates: "2026-11-15 → 2026-11-17",
  },
  {
    task_id: "task-mock-2",
    event_id: "event-mock-2",
    attempt: 1,
    task_name: "notifications.send_pushover",
    worker: "celery@worker-1",
    finished_at: NOW,
    duration_ms: 30,
    entity_type: "scan",
    entity_id: "scan-mock-2",
    outcome: "skipped",
    reason: "scanning_disabled",
    provider_id: 2,
    provider_name: "ReserveCalifornia",
    search_name: "Pfeiffer Big Sur State Park",
    search_dates: "2026-11-15 → 2026-11-17",
  },
];
const RESULTS = [
  {
    campsite_id: "site-042",
    campsite_name: "Site 042",
    available_dates: ["2026-11-15", "2026-11-16"],
  },
];

/** Provide populated trend series without querying monitoring infrastructure. */
function trendMetrics(group: string): TrendMetric[] {
  const definitions: Record<
    string,
    [
      string,
      string,
      string,
      "line" | "bar",
      string[],
      "primary" | "secondary",
      "wide" | "standard",
      boolean,
    ][]
  > = {
    usage: [
      [
        "registered_users",
        "Total Registered Users",
        "Number of registered users at each point in time.",
        "line",
        ["Registered Users"],
        "primary",
        "wide",
        false,
      ],
      [
        "scan_activity",
        "Active Settings and Check Eligibility",
        "Active includes suspended owners. Eligible means active with owner scanning access enabled.",
        "line",
        ["Scans Set to Active", "Scans Eligible for Checks"],
        "primary",
        "standard",
        false,
      ],
      [
        "search_throughput",
        "Campground Search Requests",
        "Campground and recreation area search requests per minute.",
        "line",
        ["Search Requests"],
        "primary",
        "standard",
        false,
      ],
      [
        "scans_created",
        "Scans Created",
        "Estimated saved scans created in the preceding hour.",
        "bar",
        ["New Scans"],
        "secondary",
        "standard",
        false,
      ],
    ],
    worker: [
      [
        "application_outcomes",
        "Task Results",
        "Results per minute: success, error, skipped (no work needed), or retrying (another attempt planned).",
        "line",
        ["Success", "Skipped", "Error"],
        "primary",
        "wide",
        false,
      ],
      [
        "results_and_notifications",
        "Campsite Results and Notifications",
        "Availability records saved, notifications delivered, and delivery failures per minute.",
        "line",
        [
          "Campsite Results Saved",
          "Notifications Delivered",
          "Notification Failures",
        ],
        "primary",
        "standard",
        false,
      ],
      [
        "task_duration",
        "Task Execution Time",
        "Estimated execution times: 50%, 95%, and 99% of tasks finish within the corresponding value.",
        "line",
        ["Median (p50)", "95th Percentile (p95)", "99th Percentile (p99)"],
        "primary",
        "standard",
        false,
      ],
      [
        "task_success_failure_rate",
        "Task Completion Status",
        "Share of task attempts that succeed, fail, or retry.",
        "line",
        ["Successful", "Failed"],
        "secondary",
        "standard",
        true,
      ],
    ],
    api: [
      [
        "api_requests_by_endpoint",
        "API Requests by Route",
        "Requests per minute, grouped by API route.",
        "line",
        ["/api/scans", "/api/search", "/api/admin/overview"],
        "primary",
        "wide",
        false,
      ],
      [
        "http_status_rates",
        "API Response Status",
        "Share of responses: 2xx success, 4xx client errors, and 5xx server errors.",
        "line",
        [
          "Successful Responses (2xx)",
          "Client Errors (4xx)",
          "Server Errors (5xx)",
        ],
        "primary",
        "standard",
        false,
      ],
      [
        "request_latency",
        "API Response Time",
        "Estimated response times: 50%, 95%, and 99% of requests finish within the corresponding value.",
        "line",
        ["Median (p50)", "95th Percentile (p95)", "99th Percentile (p99)"],
        "primary",
        "standard",
        false,
      ],
      [
        "server_errors_by_endpoint",
        "Server Errors (5xx) by Endpoint",
        "HTTP 5xx error rate per minute broken down by route.",
        "line",
        ["/api/scans"],
        "secondary",
        "wide",
        true,
      ],
    ],
    provider: [
      [
        "provider_checks_volume",
        "Booking Provider Checks",
        "Availability checks per minute, grouped by booking provider and result.",
        "line",
        ["Recreation.gov · success", "ReserveCalifornia · success"],
        "primary",
        "wide",
        false,
      ],
      [
        "provider_error_rate",
        "Booking Provider Error Percentage",
        "Provider errors divided by provider check attempts, grouped by booking provider.",
        "line",
        ["Recreation.gov", "ReserveCalifornia"],
        "primary",
        "wide",
        true,
      ],
      [
        "provider_errors",
        "Booking Provider Errors",
        "Errors per minute when contacting each booking provider.",
        "line",
        ["Recreation.gov", "ReserveCalifornia"],
        "secondary",
        "wide",
        true,
      ],
    ],
  };
  return (definitions[group] ?? definitions.usage).map(
    ([
      metric_id,
      title,
      description,
      chart_type,
      names,
      tier,
      layout,
      has_anomaly,
    ]) => {
      const unit =
        {
          registered_users: "users",
          scans_created: "scans",
          scan_activity: "scans",
          search_throughput: "req/min",
          application_outcomes: "outcomes/min",
          results_and_notifications: "events/min",
          task_duration: "ms",
          task_success_failure_rate: "%",
          api_requests_by_endpoint: "req/min",
          http_status_rates: "%",
          request_latency: "ms",
          server_errors_by_endpoint: "errors/min",
          provider_checks_volume: "checks/min",
          provider_error_rate: "%",
          provider_errors: "errors/min",
        }[metric_id] ?? "count";

      const series = names.map((name, seriesIndex) => {
        const points = Array.from({ length: 25 }, (_, index) => {
          const val =
            metric_id === "registered_users"
              ? 3 + Math.floor((index * 9) / 24)
              : metric_id === "scan_activity"
                ? 4 + Math.round((index * 2) / 3) + (seriesIndex === 0 ? 3 : 0)
                : metric_id === "provider_error_rate"
                  ? seriesIndex === 0
                    ? 0.4
                    : 6.2
                  : Math.max(
                      0,
                      (seriesIndex + 1) * 3 +
                        index +
                        Math.round(Math.sin(index / 3) * 4),
                    );
          return {
            timestamp: new Date(
              Date.parse(NOW) - (24 - index) * 3600000,
            ).toISOString(),
            value: val as number | null,
          };
        });
        const nums = points
          .map((p) => p.value)
          .filter((v): v is number => v != null);
        const latest = nums[nums.length - 1] ?? 0;
        const average =
          nums.reduce((acc, v) => acc + v, 0) / Math.max(1, nums.length);
        const min = Math.min(...nums);
        const max = Math.max(...nums);
        return {
          name,
          labels: {},
          summary: {
            latest: Math.round(latest * 100) / 100,
            average: Math.round(average * 100) / 100,
            min: Math.round(min * 100) / 100,
            max: Math.round(max * 100) / 100,
            total: Math.round(nums.reduce((acc, v) => acc + v, 0)),
            delta:
              metric_id === "registered_users"
                ? latest - (nums[0] ?? latest)
                : null,
            sample_count: nums.length,
          },
          points,
        };
      });

      const lead = series[0]?.summary;
      return {
        metric_id,
        title,
        description,
        chart_type,
        tier,
        layout,
        has_anomaly,
        unit,
        summary: {
          headline_label: unit === "ms" ? "Latest p95" : "Latest",
          headline_value: lead?.latest ?? null,
          secondary_label:
            metric_id === "registered_users"
              ? "Change (24h)"
              : unit === "%"
                ? "Peak"
                : unit === "ms"
                  ? "Latest p50"
                  : "Total (24h)",
          secondary_value:
            metric_id === "registered_users"
              ? (lead?.delta ?? null)
              : unit === "%"
                ? Math.max(...series.map((s) => s.summary?.max ?? 0))
                : unit === "ms"
                  ? (series[0]?.summary?.latest ?? null)
                  : (lead?.total ?? null),
        },
        series,
      };
    },
  );
}

function trendKpis(group: string) {
  if (group === "worker") {
    return [
      {
        id: "worker_checks_rate",
        label: "Availability Checks",
        value: 24.5,
        unit: "checks/min",
        context: "1,420 checks in last 24h",
        status: "neutral" as const,
        sparkline: [18, 20, 22, 24, 24.5],
      },
      {
        id: "worker_success_rate",
        label: "Outcome Success Rate",
        value: 98.6,
        unit: "%",
        context: "4 errors across 285 outcomes",
        status: "good" as const,
        sparkline: [97, 98, 98.4, 98.6],
      },
      {
        id: "worker_p95_duration",
        label: "Task Duration (p95)",
        value: 410,
        unit: "ms",
        context: "Median (p50): 145 ms",
        status: "neutral" as const,
        sparkline: [390, 405, 420, 410],
      },
      {
        id: "worker_notifications",
        label: "Notifications Delivered",
        value: 38,
        unit: "count",
        context: "1 failed delivery in last 24h",
        status: "warning" as const,
        sparkline: [2, 4, 3, 5, 4],
      },
    ];
  }
  if (group === "api") {
    return [
      {
        id: "api_throughput",
        label: "API Request Rate",
        value: 48.2,
        unit: "req/min",
        context: "69,408 requests in last 24h",
        status: "neutral" as const,
        sparkline: [35, 42, 46, 48.2],
      },
      {
        id: "api_success_rate",
        label: "2xx Success Share",
        value: 99.4,
        unit: "%",
        context: "Average share of successful responses",
        status: "good" as const,
        sparkline: [99.1, 99.3, 99.4, 99.4],
      },
      {
        id: "api_5xx_rate",
        label: "5xx Server Error Share",
        value: 0.12,
        unit: "%",
        context: "Peak: 0.4%",
        status: "warning" as const,
        sparkline: [0, 0.2, 0.1, 0.12],
      },
      {
        id: "api_p95_latency",
        label: "API Response Time (p95)",
        value: 112,
        unit: "ms",
        context: "Median (p50): 34 ms",
        status: "neutral" as const,
        sparkline: [105, 118, 110, 112],
      },
    ];
  }
  if (group === "provider") {
    return [
      {
        id: "provider_checks_rate",
        label: "Provider Checks",
        value: 24.5,
        unit: "checks/min",
        context: "1,420 checks in last 24h",
        status: "neutral" as const,
        sparkline: [20, 22, 23, 24.5],
      },
      {
        id: "provider_error_rate",
        label: "Overall Provider Error Rate",
        value: 1.9,
        unit: "%",
        context: "27 errors across 1,420 checks",
        status: "warning" as const,
        sparkline: [1.1, 1.5, 1.8, 1.9],
      },
      {
        id: "provider_active_count",
        label: "Active Booking Providers",
        value: 2,
        unit: "count",
        context: "of 2 configured providers",
        status: "neutral" as const,
        sparkline: [],
      },
      {
        id: "provider_degraded_count",
        label: "Providers Needing Attention",
        value: 1,
        unit: "count",
        context: "Elevated error rate or overdue targets",
        status: "warning" as const,
        sparkline: [],
      },
    ];
  }
  return [
    {
      id: "registered_users",
      label: "Registered Users",
      value: 12,
      unit: "users",
      context: "+3 in last 24h",
      status: "neutral" as const,
      sparkline: [9, 10, 11, 12],
    },
    {
      id: "eligible_scans",
      label: "Scans Eligible for Checks",
      value: 17,
      unit: "scans",
      context: "of 20 set to active",
      status: "good" as const,
      sparkline: [14, 15, 16, 17],
    },
    {
      id: "eligible_targets",
      label: "Eligible Shared Targets",
      value: 6,
      unit: "targets",
      context: "2.83× scan-to-target sharing",
      status: "neutral" as const,
      sparkline: [5, 5, 6, 6],
    },
    {
      id: "search_throughput",
      label: "Campground Searches",
      value: 14.2,
      unit: "req/min",
      context: "20,448 requests in last 24h",
      status: "neutral" as const,
      sparkline: [11, 13, 15, 14.2],
    },
  ];
}

/** Intercept admin GET endpoints with safe, synthetic data. */
export async function setupAdminSnapshotMocks(
  page: Page,
  options: {
    partialOperations?: boolean;
    missingMeasurements?: boolean;
    longValues?: boolean;
  } = {},
): Promise<void> {
  await page.route("**/api/admin/**", async (route) => {
    const url = new URL(route.request().url());
    const endpoint = url.pathname.replace(/^.*\/api\/admin\//, "");
    let body: unknown;
    if (endpoint === "overview") {
      body = {
        total_users: 12,
        scanning_enabled_users: 10,
        suspended_users: 2,
        total_scans: 24,
        saved_active_scans: 20,
        eligible_scans: 17,
        total_targets: 8,
        eligible_targets: 6,
        dormant_targets: 2,
        overdue_targets: 1,
        pending_access_requests: 1,
        deduplication_ratio: 2.83,
        heartbeat_interval_seconds: 300,
        target_cooldown_seconds: 55,
        overdue_threshold_seconds: 655,
        version: "2.0.0",
        health: {
          overall_status: "degraded",
          runtime_mode: "distributed",
          queue_status: "connected",
          scheduler_status: "running",
          monitoring_available: true,
          responding_workers: 2,
          degraded_providers: 1,
          operations_stale: false,
          historical_trends_enabled: true,
        },
        activity_highlights: {
          window: "24h",
          checks_performed_24h: 1420,
          notifications_sent_24h: 38,
          notifications_failed_24h: 1,
          api_error_rate_pct: 0.12,
          provider_error_rate_pct: 1.9,
        },
      };
    } else if (endpoint === "users") {
      body = { users: USERS, total: USERS.length };
    } else if (endpoint.startsWith("users/")) {
      body = USERS.find((user) => endpoint.endsWith(user.id));
    } else if (endpoint === "access-requests") {
      body = {
        access_requests: [
          {
            id: "req-mock-1",
            email: "hiker@example.test",
            name: "Alex Camper",
            status: "pending",
            created_at: NOW,
            updated_at: NOW,
            reviewed_at: null,
            reviewed_by_id: null,
            user_id: null,
          },
          {
            id: "req-mock-2",
            email: "camper@example.test",
            name: null,
            status: "approved",
            created_at: "2026-10-05T11:50:00Z",
            updated_at: "2026-10-05T12:00:00Z",
            reviewed_at: "2026-10-05T12:00:00Z",
            reviewed_by_id: USERS[0].id,
            user_id: USERS[1].id,
          },
        ],
        total: 2,
      };
    } else if (endpoint.startsWith("access-requests/")) {
      body = {
        id: "req-mock-1",
        email: "hiker@example.test",
        name: "Alex Camper",
        status: "approved",
        created_at: NOW,
        updated_at: NOW,
        reviewed_at: NOW,
        reviewed_by_id: USERS[0].id,
        user_id: null,
      };
    } else if (endpoint === "scans") {
      const owner = url.searchParams.get("owner_id");
      const scans = owner
        ? SCANS.filter((scan) => scan.user_id === owner)
        : SCANS;
      body = { scans, total: scans.length };
    } else if (endpoint === "scans/area-scan-mock-1") {
      body = {
        id: "area-scan-mock-1",
        user_id: USERS[0].id,
        user_email: USERS[0].email,
        target_id: null,
        provider_id: 1,
        destination_type: "recreation_area",
        destination_name: "Yosemite National Park",
        campground_id: null,
        campground_name: null,
        recreation_area_id: "2991",
        recreation_area_name: "Yosemite National Park",
        coverage_mode: "selected",
        campground_ids: ["232447", "232499"],
        destination_available: true,
        eligible_campground_count: 1,
        unavailable_selection_count: 1,
        matching_campground_count: 1,
        checked_campground_count: 1,
        pending_campground_count: 0,
        failed_campground_count: 1,
        coverage_status: "partial",
        row_version: 2,
        start_date: "2026-11-15",
        end_date: "2026-11-19",
        status: "active",
        is_active: true,
        is_eligible: true,
        user_scanning_enabled: true,
        min_stay_length: 2,
        preferred_types: ["TENT ONLY"],
        require_electric: false,
        last_checked_at: NOW,
        found_count: 1,
        created_at: USERS[0].created_at,
        campgrounds: [
          {
            provider_id: 1,
            campground_id: "232447",
            campground_name: "Upper Pines Campground",
            eligible: true,
            outcome: "success",
            target_id: "target-mock-1",
          },
          {
            provider_id: 1,
            campground_id: "232499",
            campground_name: "Closed Basin Campground",
            eligible: false,
            outcome: "failed",
            unavailable_reason:
              "Campground is no longer eligible in this recreation area",
          },
        ],
        results: [
          {
            provider_id: 1,
            campground_id: "232447",
            campground_name: "Upper Pines Campground",
            is_stale: true,
            campsite_id: "site-042",
            campsite_name: "Site 042",
            available_dates: ["2026-11-15", "2026-11-16"],
            campsite_type: "TENT ONLY",
            is_electric: false,
            is_accessible: true,
            booking_url:
              "https://www.recreation.gov/camping/campgrounds/232447",
          },
        ],
      };
    } else if (endpoint.startsWith("scans/")) {
      body = {
        ...SCANS.find((scan) => endpoint.endsWith(scan.id)),
        min_stay_length: 2,
        preferred_types: ["TENT ONLY"],
        require_electric: false,
        recreation_area_name: "Yosemite",
        results: RESULTS,
      };
    } else if (endpoint.startsWith("targets/")) {
      body = {
        id: "target-mock-1",
        provider_id: 1,
        campground_id: "232447",
        campground_name: "Upper Pines Campground",
        start_date: "2026-11-15",
        end_date: "2026-11-19",
        hash: "synthetic-target-hash",
        last_checked_at: NOW,
        created_at: USERS[0].created_at,
        total_subscribers: 2,
        eligible_subscribers: 1,
        status: "active",
        overdue_threshold_seconds: 175,
        subscribers: SCANS.map((scan) => ({
          scan_id: scan.id,
          user_id: scan.user_id,
          user_email: scan.user_email,
          is_active: scan.is_active,
          is_eligible: scan.is_eligible,
          user_scanning_enabled: scan.user_scanning_enabled,
          created_at: scan.created_at,
        })),
        subscribers_total: 2,
      };
    } else if (endpoint === "audit") {
      body = {
        events: [
          {
            id: "audit-mock-1",
            actor_id: USERS[0].id,
            actor_email: USERS[0].email,
            action: "user.scanning_enabled",
            subject_type: "user",
            subject_id: USERS[1].id,
            prev_value: true,
            new_value: false,
            created_at: NOW,
          },
        ],
        total: 1,
      };
    } else if (endpoint === "operations") {
      body = {
        workers: [
          {
            name: "celery@worker-1",
            status: "online",
            active_tasks: options.partialOperations ? null : 2,
            reserved_tasks: 3,
            scheduled_tasks: 1,
          },
        ],
        queue_depth: 7,
        active_tasks_total: options.partialOperations ? null : 2,
        reserved_tasks_total: 3,
        scheduled_tasks_total: 1,
        last_discovery: {
          timestamp: NOW,
          targets_discovered: 6,
          targets_enqueued: 4,
          status: "success",
        },
        broker_connected: true,
        inspection_available: !options.partialOperations,
        telemetry_available: true,
        stale: Boolean(options.partialOperations),
        error_message: options.partialOperations
          ? "Worker inspection incomplete"
          : null,
        last_successful_at: options.partialOperations ? null : NOW,
        snapshot_at: NOW,
      };
    } else if (endpoint === "operations/tasks") {
      const tasks = options.longValues
        ? TASKS.map((task) => ({
            ...task,
            worker: "worker-" + "synthetic".repeat(15),
            search_name: "Destination" + "Long".repeat(25),
            reason: "SyntheticReason".repeat(18),
          }))
        : TASKS;
      body = {
        tasks,
        total: tasks.length,
        available: true,
        available_providers: AVAILABLE_PROVIDERS,
      };
    } else if (endpoint.startsWith("operations/tasks/")) {
      body = TASKS.find((task) => endpoint.endsWith(task.task_id));
    } else if (endpoint === "operations/sync-providers") {
      body = {
        task_id: "task-mock-sync-1",
        status: "queued",
        message: "Metadata sync initiated for all providers.",
      };
    } else if (endpoint === "trends") {
      const group = url.searchParams.get("group") ?? "usage";
      const metrics = trendMetrics(group);
      if (options.missingMeasurements) {
        for (const metric of metrics) {
          for (const series of metric.series ?? []) {
            if (series.points?.[0]) series.points[0].value = null;
            if (series.points?.[1]) series.points[1].value = 0;
          }
        }
      }
      body = {
        group,
        range: url.searchParams.get("range") ?? "24h",
        step_seconds: 3600,
        start_time: "2026-10-09T12:00:00Z",
        end_time: NOW,
        timezone: "UTC",
        available: true,
        last_successful_at: NOW,
        error_message: null,
        kpis: trendKpis(group),
        provider_health:
          group === "provider"
            ? [
                {
                  provider_id: 1,
                  provider_key: "1",
                  provider_name: "Recreation.gov",
                  enabled: true,
                  active_targets: 5,
                  overdue_targets: 0,
                  checks_total: 1020,
                  errors_total: 4,
                  error_rate_pct: 0.39,
                  failure_counts: { timeout: 3, connection_error: 1 },
                  status: "healthy",
                },
                {
                  provider_id: 2,
                  provider_key: "2",
                  provider_name: "ReserveCalifornia",
                  enabled: true,
                  active_targets: 3,
                  overdue_targets: 1,
                  checks_total: 400,
                  errors_total: 23,
                  error_rate_pct: 5.75,
                  failure_counts: { rate_limited: 17, upstream_5xx: 6 },
                  status: "degraded",
                },
              ]
            : [],
        available_providers: AVAILABLE_PROVIDERS,
        metrics,
      };
    }
    await route.fulfill({
      status: body ? 200 : 404,
      contentType: "application/json",
      body: JSON.stringify(body ?? { detail: "Synthetic endpoint not found" }),
    });
  });
}
