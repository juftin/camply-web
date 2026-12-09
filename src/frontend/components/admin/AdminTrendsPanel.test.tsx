import { MemoryRouter } from "react-router-dom";
import type { ReactNode } from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminTrendsPanel } from "./AdminTrendsPanel";
import * as api from "@/lib/api";

vi.mock("recharts", async (importOriginal) => {
  const actual = await importOriginal<typeof import("recharts")>();
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <div style={{ width: 500, height: 300 }}>{children}</div>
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
    getAdminTrends: vi.fn(),
  };
});

let queryClient: QueryClient;

beforeEach(() => {
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
  vi.clearAllMocks();
});

describe("AdminTrendsPanel", () => {
  it("disambiguates multi-instance series and preserves zero vs missing measurements in per-chart table", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getAdminTrends).mockResolvedValue({
      group: "api",
      range: "24h",
      step_seconds: 900,
      start_time: "2026-10-09T00:00:00Z",
      end_time: "2026-10-09T01:00:00Z",
      timezone: "UTC",
      available: true,
      kpis: [],
      provider_health: [],
      available_providers: [],
      metrics: [
        {
          metric_id: "requests",
          title: "API Requests",
          description: "Requests per minute.",
          unit: "req/min",
          chart_type: "bar",
          tier: "primary",
          layout: "standard",
          has_anomaly: false,
          series: [
            {
              name: "Requests (job=backend, instance=api-1:8000)",
              labels: { job: "backend", instance: "api-1:8000" },
              points: [{ timestamp: "2026-10-09T00:00:00Z", value: 0 }],
            },
            {
              name: "Requests (job=backend, instance=api-2:8000)",
              labels: { job: "backend", instance: "api-2:8000" },
              points: [{ timestamp: "2026-10-09T00:15:00Z", value: 1.25 }],
            },
          ],
        },
      ],
    });

    render(
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <AdminTrendsPanel group="api" />
        </QueryClientProvider>
      </MemoryRouter>,
    );

    const card = await screen.findByRole("article", { name: "API Requests" });
    await user.click(within(card).getByRole("button", { name: "Table" }));

    expect(
      within(card).getByRole("columnheader", {
        name: "Requests · api-1:8000",
      }),
    ).toBeInTheDocument();
    expect(
      within(card).getByRole("columnheader", {
        name: "Requests · api-2:8000",
      }),
    ).toBeInTheDocument();
    expect(within(card).getByText("0")).toBeInTheDocument();
    expect(within(card).getByText("1.25")).toBeInTheDocument();
    expect(within(card).getAllByText("No measurement")).toHaveLength(2);
  });

  it("explains an entirely unmeasured chart and keeps timestamps in table view", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getAdminTrends).mockResolvedValue({
      group: "api",
      range: "24h",
      step_seconds: 900,
      start_time: "2026-10-09T00:00:00Z",
      end_time: "2026-10-09T01:00:00Z",
      timezone: "UTC",
      available: true,
      kpis: [],
      provider_health: [],
      available_providers: [],
      metrics: [
        {
          metric_id: "ratio",
          title: "Error percentage",
          description: "Errors divided by attempts.",
          unit: "%",
          chart_type: "line",
          tier: "primary",
          layout: "standard",
          has_anomaly: false,
          series: [
            {
              name: "Errors",
              labels: {},
              points: [{ timestamp: "2026-10-09T00:00:00Z", value: null }],
            },
          ],
        },
      ],
    });

    render(
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <AdminTrendsPanel group="api" />
        </QueryClientProvider>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText("No measurements recorded in this period."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.getByText("No measurement")).toBeInTheDocument();
  });

  it("renders trend metrics, range controls, and stale outage notice", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getAdminTrends).mockResolvedValue({
      group: "usage",
      range: "24h",
      step_seconds: 900,
      start_time: "2026-10-09T00:00:00Z",
      end_time: "2026-10-09T01:00:00Z",
      timezone: "UTC",
      available: false,
      error_message: "Prometheus service unreachable",
      kpis: [],
      provider_health: [],
      available_providers: [],
      metrics: [
        {
          metric_id: "registered_users",
          title: "Total Registered Users",
          description: "Cumulative registered users in the database.",
          unit: "users",
          chart_type: "line",
          tier: "primary",
          layout: "wide",
          has_anomaly: false,
          summary: { headline_label: "Latest", headline_value: 15 },
          series: [
            {
              name: "Registered Users",
              labels: {},
              points: [
                { timestamp: "2026-10-09T00:00:00Z", value: 12 },
                { timestamp: "2026-10-09T00:15:00Z", value: 15 },
              ],
            },
          ],
        },
      ],
    });

    render(
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <AdminTrendsPanel group="usage" title="Usage Trends" />
        </QueryClientProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Usage Trends")).toBeInTheDocument();
      expect(screen.getByText("Total Registered Users")).toBeInTheDocument();
      expect(
        screen.getByText(
          "Showing cached trends while monitoring is unavailable",
        ),
      ).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "7d" }));
    await waitFor(() => {
      expect(api.getAdminTrends).toHaveBeenCalledWith(
        expect.objectContaining({ group: "usage", range: "7d" }),
      );
    });
  });
});
