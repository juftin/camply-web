import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminMetrics } from "./AdminMetrics";
import * as api from "@/lib/api";
import type { AdminOverviewResponse, AdminTrendsResponse } from "@/lib/structs";

vi.mock("recharts", async (importOriginal) => {
  const actual = await importOriginal<typeof import("recharts")>();
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <div style={{ width: 640, height: 320 }}>{children}</div>
    ),
  };
});

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    isReady: true,
    user: { id: "admin-1", email: "admin@example.test", is_admin: true },
    authMode: "session",
  }),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getAdminOverview: vi.fn(),
    getAdminTrends: vi.fn(),
  };
});

function LocationDisplay() {
  const loc = useLocation();
  return <div data-testid="location">{`${loc.pathname}${loc.search}`}</div>;
}

const DISTRIBUTED_OVERVIEW: AdminOverviewResponse = {
  total_users: 42,
  scanning_enabled_users: 30,
  suspended_users: 2,
  total_scans: 20,
  saved_active_scans: 15,
  eligible_scans: 14,
  total_targets: 7,
  eligible_targets: 7,
  overdue_targets: 0,
  dormant_targets: 0,
  pending_access_requests: 0,
  deduplication_ratio: 2.0,
  heartbeat_interval_seconds: 60,
  target_cooldown_seconds: 300,
  overdue_threshold_seconds: 900,
  version: "2.0.0",
  health: {
    overall_status: "healthy",
    runtime_mode: "distributed",
    queue_status: "connected",
    scheduler_status: "running",
    monitoring_available: true,
    responding_workers: 2,
    degraded_providers: 0,
    operations_stale: false,
    historical_trends_enabled: true,
  },
};

function makeUsageTrends(): AdminTrendsResponse {
  return {
    group: "usage",
    range: "24h",
    step_seconds: 900,
    start_time: "2026-10-09T00:00:00Z",
    end_time: "2026-10-09T01:00:00Z",
    timezone: "UTC",
    last_successful_at: "2026-10-09T01:00:00Z",
    available: true,
    error_message: null,
    kpis: [
      {
        id: "registered_users",
        label: "Registered Users",
        value: 42,
        unit: "users",
        context: "+3 in last 24h",
        status: "neutral",
        sparkline: [39, 40, 42],
      },
      {
        id: "eligible_scans",
        label: "Scans Eligible for Checks",
        value: null,
        unit: "scans",
        context: "No recent observations",
        status: "unavailable",
        sparkline: [],
      },
    ],
    provider_health: [],
    available_providers: [],
    metrics: [
      {
        metric_id: "registered_users",
        title: "Total Registered Users",
        description: "Number of registered users at each point in time.",
        unit: "users",
        chart_type: "line",
        tier: "primary",
        layout: "wide",
        has_anomaly: false,
        summary: {
          headline_label: "Latest",
          headline_value: 42,
          secondary_label: "Change (24h)",
          secondary_value: 3,
        },
        series: [
          {
            name: "Registered Users",
            labels: {},
            summary: {
              latest: 42,
              average: 40.5,
              min: 39,
              max: 42,
              delta: 3,
              delta_pct: 7.69,
              sample_count: 2,
            },
            points: [
              { timestamp: "2026-10-09T00:00:00Z", value: 39 },
              { timestamp: "2026-10-09T00:15:00Z", value: null },
              { timestamp: "2026-10-09T00:30:00Z", value: 42 },
            ],
          },
        ],
      },
      {
        metric_id: "scan_activity",
        title: "Active Settings and Check Eligibility",
        description: "Active vs eligible scans.",
        unit: "scans",
        chart_type: "line",
        tier: "primary",
        layout: "standard",
        has_anomaly: false,
        summary: {
          headline_label: "Scans Eligible for Checks",
          headline_value: 14,
        },
        series: [
          {
            name: "Scans Set to Active",
            labels: {},
            summary: {
              latest: 15,
              average: 15,
              min: 15,
              max: 15,
              sample_count: 1,
            },
            points: [{ timestamp: "2026-10-09T00:00:00Z", value: 15 }],
          },
          {
            name: "Scans Eligible for Checks",
            labels: {},
            summary: {
              latest: 14,
              average: 14,
              min: 14,
              max: 14,
              sample_count: 1,
            },
            points: [{ timestamp: "2026-10-09T00:00:00Z", value: 14 }],
          },
        ],
      },
      {
        metric_id: "new_users",
        title: "New User Registrations",
        description: "Estimated registrations per interval.",
        unit: "users",
        chart_type: "bar",
        tier: "secondary",
        layout: "standard",
        has_anomaly: true,
        summary: {
          headline_label: "Latest",
          headline_value: 2,
          secondary_label: "Total (24h)",
          secondary_value: 3,
        },
        series: [
          {
            name: "New Users",
            labels: {},
            summary: {
              latest: 2,
              average: 1.5,
              min: 1,
              max: 2,
              total: 3,
              sample_count: 2,
            },
            points: [{ timestamp: "2026-10-09T00:00:00Z", value: 2 }],
          },
        ],
      },
    ],
  };
}

let queryClient: QueryClient;

beforeEach(() => {
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
  vi.clearAllMocks();
  vi.mocked(api.getAdminOverview).mockResolvedValue(DISTRIBUTED_OVERVIEW);
  vi.mocked(api.getAdminTrends).mockResolvedValue(makeUsageTrends());
});

function renderMetrics(initialEntry = "/admin/metrics") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <QueryClientProvider client={queryClient}>
        <AdminMetrics />
        <LocationDisplay />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("AdminMetrics", () => {
  it("defaults to Worker & Notifications instead of Usage & Growth while keeping Usage accessible", async () => {
    const user = userEvent.setup();
    renderMetrics("/admin/metrics");

    await waitFor(() => {
      expect(api.getAdminTrends).toHaveBeenCalledWith(
        expect.objectContaining({ group: "worker", range: "24h" }),
      );
    });

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      "Worker & Notifications",
      "Booking Providers",
      "API Performance",
      "Usage & Growth",
    ]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");

    await user.click(screen.getByRole("tab", { name: "Usage & Growth" }));
    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/admin/metrics?domain=usage",
      );
    });
  });

  it("renders KPI strip, primary charts, collapsed secondary diagnostics with attention badge, and supports per-chart table and focus modal", async () => {
    const user = userEvent.setup();
    renderMetrics("/admin/metrics?domain=usage");

    // KPI strip renders real value + honest Unavailable state
    const kpiRegion = await screen.findByRole("region", {
      name: "Key metrics summary",
    });
    expect(within(kpiRegion).getByText("42")).toBeInTheDocument();
    expect(within(kpiRegion).getByText("users")).toBeInTheDocument();
    expect(within(kpiRegion).getByText("Unavailable")).toBeInTheDocument();

    // Tier 1 charts visible; Tier 2 collapsed with Attention badge
    const regCard = screen.getByRole("article", {
      name: "Total Registered Users",
    });
    expect(regCard).toBeInTheDocument();
    expect(
      screen.queryByText("New User Registrations"),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Attention (1)")).toBeInTheDocument();

    // Expand secondary diagnostics
    await user.click(
      screen.getByRole("button", { name: /Secondary diagnostics/i }),
    );
    expect(screen.getByText("New User Registrations")).toBeInTheDocument();

    // Per-chart Table toggle only affects that single chart card
    await user.click(within(regCard).getByRole("button", { name: "Table" }));
    expect(within(regCard).getByText("No measurement")).toBeInTheDocument();
    const scanCard = screen.getByRole("article", {
      name: "Active Settings and Check Eligibility",
    });
    expect(
      within(scanCard).getByRole("button", { name: "Chart" }),
    ).toHaveAttribute("aria-pressed", "true");

    // Open Focus modal and verify per-series summary statistics table
    await user.click(
      within(regCard).getByRole("button", {
        name: "Expand Total Registered Users",
      }),
    );
    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByText("Per-series summary (24h)"),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("+3")).toBeInTheDocument();
  });

  it("caps external legends above 6 series with +N more and supports isolate/show-all", async () => {
    const user = userEvent.setup();
    const eightSeries = Array.from({ length: 8 }, (_, idx) => ({
      name: `/api/route-${idx + 1}`,
      labels: { endpoint: `/api/route-${idx + 1}` },
      summary: {
        latest: (8 - idx) * 2,
        average: (8 - idx) * 2,
        min: 1,
        max: (8 - idx) * 3,
        sample_count: 2,
      },
      points: [{ timestamp: "2026-10-09T00:00:00Z", value: (8 - idx) * 2 }],
    }));

    vi.mocked(api.getAdminTrends).mockResolvedValue({
      ...makeUsageTrends(),
      group: "api",
      kpis: [],
      metrics: [
        {
          metric_id: "api_requests_by_endpoint",
          title: "API Requests by Route",
          description: "Requests per minute by route.",
          unit: "req/min",
          chart_type: "line",
          tier: "primary",
          layout: "wide",
          has_anomaly: false,
          summary: { headline_label: "Latest", headline_value: 72 },
          series: eightSeries,
        },
      ],
    });

    renderMetrics("/admin/metrics?domain=api");

    const card = await screen.findByRole("article", {
      name: "API Requests by Route",
    });
    expect(
      within(card).getByRole("button", { name: /\+2 more/i }),
    ).toBeInTheDocument();

    // Reveal remaining 2 series
    await user.click(within(card).getByRole("button", { name: /\+2 more/i }));
    expect(within(card).getByText("/api/route-8")).toBeInTheDocument();

    // Isolate a single series and reset via Show all
    await user.click(
      within(card).getByRole("button", { name: "Isolate /api/route-1" }),
    );
    expect(
      within(card).getByRole("button", { name: "Show all (8)" }),
    ).toBeInTheDocument();
    await user.click(
      within(card).getByRole("button", { name: "Show all (8)" }),
    );
    expect(
      within(card).queryByRole("button", { name: "Show all (8)" }),
    ).not.toBeInTheDocument();
  });

  it("switches domains and preserves shared range in URL, plus filters provider charts via Provider Health Table", async () => {
    const user = userEvent.setup();
    const noFailures: Record<string, number> = {};
    vi.mocked(api.getAdminTrends).mockImplementation(async (params) => ({
      ...makeUsageTrends(),
      group: params?.group ?? "usage",
      range: params?.range ?? "24h",
      provider_health:
        params?.group === "provider"
          ? [
              {
                provider_id: 1,
                provider_key: "1",
                provider_name: "Recreation.gov",
                enabled: true,
                active_targets: 10,
                overdue_targets: 0,
                checks_total: 400,
                errors_total: 2,
                error_rate_pct: 0.5,
                failure_counts: { timeout: 2, rate_limited: 1 },
                status: "healthy",
              },
              {
                provider_id: 2,
                provider_key: "2",
                provider_name: "ReserveCalifornia",
                enabled: true,
                active_targets: 4,
                overdue_targets: 1,
                checks_total: 100,
                errors_total: 10,
                error_rate_pct: 10.0,
                failure_counts: noFailures,
                status: "degraded",
              },
            ]
          : [],
    }));

    renderMetrics("/admin/metrics");
    await screen.findByText("Total Registered Users");

    // Change shared range to 7d
    await user.click(screen.getByRole("button", { name: "7d" }));
    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/admin/metrics?range=7d",
      );
    });

    // Switch to Booking Providers domain — range=7d is preserved!
    await user.click(screen.getByRole("tab", { name: "Booking Providers" }));
    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/admin/metrics?range=7d&domain=provider",
      );
    });

    // Provider health table renders both providers
    expect(await screen.findByText("ReserveCalifornia")).toBeInTheDocument();
    expect(screen.getByText("Degraded")).toBeInTheDocument();
    expect(screen.getByText("Failure causes")).toBeInTheDocument();
    expect(screen.getByText("Timed out")).toBeInTheDocument();
    expect(screen.getByText("Rate limited by provider")).toBeInTheDocument();
    expect(screen.getByText("None recorded")).toBeInTheDocument();

    // Clicking a provider filters via ?provider=2
    await user.click(screen.getByRole("button", { name: "ReserveCalifornia" }));
    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent("provider=2");
    });

    // Clear filter chip returns to all providers
    await user.click(
      screen.getByRole("button", { name: /Filtered: ReserveCalifornia/i }),
    );
    await waitFor(() => {
      expect(screen.getByTestId("location")).not.toHaveTextContent(
        "provider=2",
      );
    });
  });

  it("redirects cleanly to /admin/operations in standalone mode without surfacing distributed-only notices", async () => {
    vi.mocked(api.getAdminOverview).mockResolvedValue({
      ...DISTRIBUTED_OVERVIEW,
      health: {
        ...DISTRIBUTED_OVERVIEW.health!,
        runtime_mode: "standalone",
        historical_trends_enabled: false,
        monitoring_available: null,
      },
    });
    vi.mocked(api.getAdminTrends).mockResolvedValue({
      group: "provider",
      range: "24h",
      step_seconds: 900,
      start_time: "2026-10-09T00:00:00Z",
      end_time: "2026-10-09T01:00:00Z",
      timezone: "UTC",
      available: false,
      error_message: "Historical trends are disabled in standalone mode",
      kpis: [],
      metrics: [],
      available_providers: [],
      provider_health: [],
    });

    renderMetrics("/admin/metrics?domain=provider");

    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/admin/operations",
      );
    });
    expect(
      screen.queryByText(/Historical charts require distributed monitoring/i),
    ).not.toBeInTheDocument();
  });
});
