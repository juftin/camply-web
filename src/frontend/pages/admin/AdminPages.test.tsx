import type { ReactNode } from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi, beforeEach } from "vitest";
import { AdminOverview } from "./AdminOverview";
import { AdminUsers } from "./AdminUsers";
import { AdminScans } from "./AdminScans";
import { AdminScanDetail } from "./AdminScanDetail";
import { AdminTargetDetail } from "./AdminTargetDetail";
import { AdminAudit } from "./AdminAudit";
import * as api from "@/lib/api";

afterEach(() => vi.unstubAllGlobals());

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
    getAdminOverview: vi.fn(),
    getAdminOperations: vi.fn(),
    listAdminUsers: vi.fn(),
    listAdminScans: vi.fn(),
    getAdminScan: vi.fn(),
    getAdminTarget: vi.fn(),
    updateAdminScan: vi.fn(),
    listAdminAudit: vi.fn(),
    getAdminTrends: vi.fn(),
  };
});

it("describes audit changes as scanning access and scan settings rather than raw booleans", async () => {
  vi.mocked(api.listAdminAudit).mockResolvedValue({
    events: [
      {
        id: "audit-1",
        actor_id: "admin-1",
        actor_email: "admin@example.test",
        action: "user.scanning_enabled",
        subject_type: "user",
        subject_id: "user-1",
        prev_value: true,
        new_value: false,
        created_at: "2026-10-09T00:00:00Z",
      },
      {
        id: "audit-2",
        actor_id: "admin-1",
        actor_email: "admin@example.test",
        action: "scan.is_active",
        subject_type: "scan",
        subject_id: "scan-1",
        prev_value: null,
        new_value: false,
        created_at: "2026-10-09T00:00:00Z",
      },
      {
        id: "audit-3",
        actor_id: "admin-1",
        actor_email: "admin@example.test",
        action: "user.is_invited",
        subject_type: "user",
        subject_id: "user-1",
        prev_value: false,
        new_value: true,
        created_at: "2026-10-09T00:00:00Z",
      },
    ],
    total: 3,
  });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AdminAudit />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const table = await screen.findByRole("table");
  expect(within(table).getByText("Scanning access")).toBeInTheDocument();
  expect(within(table).getByText("Enabled")).toBeInTheDocument();
  expect(within(table).getByText("Suspended")).toBeInTheDocument();
  expect(within(table).getByText("Scan setting")).toBeInTheDocument();
  expect(within(table).getByText("Paused")).toBeInTheDocument();
  expect(within(table).getByText("Not recorded")).toBeInTheDocument();
  expect(within(table).getByText("Invitation access")).toBeInTheDocument();
  expect(within(table).getByText("Invited")).toBeInTheDocument();
  expect(within(table).getByText("Not invited")).toBeInTheDocument();
  expect(within(table).queryByText("false")).not.toBeInTheDocument();
});

let queryClient: QueryClient;

beforeEach(() => {
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
  vi.clearAllMocks();
  vi.mocked(api.getAdminOperations).mockResolvedValue({
    runtime_mode: "distributed",
    inspection_available: true,
    telemetry_available: true,
    stale: false,
    workers: [],
    queue_depth: 0,
    active_tasks_total: 0,
    reserved_tasks_total: 0,
    scheduled_tasks_total: 0,
    broker_connected: true,
    snapshot_at: "2026-10-14T00:00:00Z",
  });
  vi.mocked(api.getAdminTrends).mockResolvedValue({
    group: "usage",
    range: "24h",
    step_seconds: 900,
    start_time: "2026-10-09T00:00:00Z",
    end_time: "2026-10-09T01:00:00Z",
    timezone: "UTC",
    available: true,
    error_message: null,
    metrics: [],
  });
});

describe("AdminOverview", () => {
  it("renders the System Pulse layout skeleton immediately while overview data is pending", () => {
    vi.mocked(api.getAdminOverview).mockImplementation(
      () => new Promise(() => {}),
    );

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOverview />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: "System Pulse" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Loading system overview")).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(
      screen.getByRole("heading", { level: 2, name: "User Scans" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "Shared Targets" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "Users" }),
    ).toBeInTheDocument();
  });

  it("renders system pulse, attention queue, fleet KPIs with deduplication ratio, and activity highlights", async () => {
    vi.mocked(api.getAdminOverview).mockResolvedValue({
      total_users: 15,
      scanning_enabled_users: 12,
      suspended_users: 3,
      total_scans: 40,
      saved_active_scans: 35,
      eligible_scans: 28,
      total_targets: 10,
      eligible_targets: 8,
      dormant_targets: 2,
      overdue_targets: 1,
      pending_access_requests: 4,
      deduplication_ratio: 3.5,
      heartbeat_interval_seconds: 30,
      target_cooldown_seconds: 120,
      overdue_threshold_seconds: 180,
      version: "2.0.0",
      health: {
        runtime_mode: "distributed",
        queue_status: "connected",
        scheduler_status: null,
        responding_workers: 2,
        operations_stale: false,
        historical_trends_enabled: true,
        monitoring_available: true,
        degraded_providers: 1,
        overall_status: "degraded",
        error_message: null,
      },
      activity_highlights: {
        window: "24h",
        checks_performed_24h: 1240,
        notifications_sent_24h: 42,
        notifications_failed_24h: 2,
        api_error_rate_pct: 0.15,
        provider_error_rate_pct: 6.2,
      },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOverview />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("15")).toBeInTheDocument();
      expect(screen.getByText("40")).toBeInTheDocument();
      expect(screen.getByText("3.5× sharing")).toBeInTheDocument();
      expect(
        screen.getByText(/1 Target Overdue for Checking/i),
      ).toBeInTheDocument();
      expect(
        screen.getByText(/4 Pending Invitation Requests/i),
      ).toBeInTheDocument();
      expect(screen.getByText("1,240")).toBeInTheDocument();
      expect(screen.getByText("2 failed deliveries")).toBeInTheDocument();
      expect(screen.getByText("v2.0.0")).toBeInTheDocument();
    });
    expect(
      screen.getByRole("link", { name: "View overdue scans" }),
    ).toHaveAttribute("href", "/admin/scans?target_status=overdue");
    expect(
      screen.getByRole("link", { name: "Review pending access requests" }),
    ).toHaveAttribute("href", "/admin/invitations?status=pending");
    expect(
      screen.getByRole("link", { name: "Inspect provider metrics" }),
    ).toHaveAttribute("href", "/admin/metrics?domain=provider");
  });

  it("renders calm healthy state and standalone capability message when in standalone mode", async () => {
    vi.mocked(api.getAdminOverview).mockResolvedValue({
      total_users: 2,
      scanning_enabled_users: 2,
      suspended_users: 0,
      total_scans: 3,
      saved_active_scans: 3,
      eligible_scans: 3,
      total_targets: 1,
      eligible_targets: 1,
      dormant_targets: 0,
      overdue_targets: 0,
      pending_access_requests: 0,
      deduplication_ratio: 3,
      heartbeat_interval_seconds: 300,
      target_cooldown_seconds: 55,
      overdue_threshold_seconds: 655,
      version: "2.0.0",
      health: {
        runtime_mode: "standalone",
        queue_status: "standalone",
        scheduler_status: "running",
        responding_workers: 1,
        operations_stale: false,
        historical_trends_enabled: false,
        monitoring_available: null,
        degraded_providers: 0,
        overall_status: "healthy",
        error_message: null,
      },
      activity_highlights: null,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOverview />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByText(/All systems healthy — no pending actions/i),
      ).toBeInTheDocument();
      expect(
        screen.queryByText(/24-Hour Activity Highlights/i),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("link", { name: /Explore Metrics/i }),
      ).not.toBeInTheDocument();
      expect(screen.queryByText(/distributed mode/i)).not.toBeInTheDocument();
    });
  });
});

describe("AdminUsers", () => {
  it.each([false, true])(
    "renders user list with privileges and roles (mobile: %s)",
    async (mobile) => {
      vi.stubGlobal("matchMedia", () => ({
        matches: mobile,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }));
      vi.mocked(api.listAdminUsers).mockResolvedValue({
        users: [
          {
            id: "u-1",
            email: "alice@example.com",
            is_admin: true,
            is_invited: true,
            scanning_enabled: true,
            has_pushover_token: true,
            total_scans: 5,
            active_scans: 3,
            created_at: new Date().toISOString(),
            must_change_password: false,
          },
          {
            id: "u-2",
            email: "bob@example.com",
            is_admin: false,
            is_invited: true,
            scanning_enabled: false,
            has_pushover_token: false,
            total_scans: 2,
            active_scans: 0,
            created_at: new Date().toISOString(),
            must_change_password: true,
          },
        ],
        total: 2,
      });

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <AdminUsers />
          </MemoryRouter>
        </QueryClientProvider>,
      );

      await waitFor(() => {
        expect(screen.getByText("alice@example.com")).toBeInTheDocument();
        expect(screen.getByText("bob@example.com")).toBeInTheDocument();
        expect(screen.getByText("Admin")).toBeInTheDocument();
        expect(screen.getAllByText("User").length).toBeGreaterThan(0);
        expect(screen.getAllByText("Enabled").length).toBeGreaterThan(0);
        expect(screen.getAllByText("Suspended").length).toBeGreaterThan(0);
      });
      expect(Boolean(screen.queryByRole("table"))).toBe(!mobile);
      if (mobile) {
        expect(screen.getByRole("list")).toBeInTheDocument();
        expect(
          screen.getByRole("switch", {
            name: "Administrator access for alice@example.com",
          }),
        ).toBeChecked();
      }
    },
  );

  it("displays deleted user confirmation banner passed via router location state", async () => {
    vi.mocked(api.listAdminUsers).mockResolvedValue({ users: [], total: 0 });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter
          initialEntries={[
            {
              pathname: "/admin/users",
              state: {
                deletedMessage:
                  "Deleted camper@example.com and their Camply data.",
              },
            },
          ]}
        >
          <AdminUsers />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText(
        "Deleted camper@example.com and their Camply data.",
      ),
    ).toBeInTheDocument();
  });
});

describe("AdminScans", () => {
  it.each([false, true])(
    "renders cross-user scan fleet (mobile: %s)",
    async (mobile) => {
      vi.stubGlobal("matchMedia", () => ({
        matches: mobile,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }));
      vi.mocked(api.listAdminScans).mockResolvedValue({
        scans: [
          {
            id: "s-1",
            user_id: "u-1",
            user_email: "alice@example.com",
            target_id: "t-1",
            provider_id: 1,
            provider_name: "Recreation.gov",
            campground_id: "cg-1",
            campground_name: "Yosemite Pines",
            start_date: "2026-10-10",
            end_date: "2026-10-12",
            status: "active",
            is_active: true,
            is_eligible: true,
            user_scanning_enabled: true,
            last_checked_at: null,
            found_count: 2,
            created_at: new Date().toISOString(),
          },
        ],
        total: 1,
      });

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <AdminScans />
          </MemoryRouter>
        </QueryClientProvider>,
      );

      await waitFor(() => {
        expect(screen.getByText("Yosemite Pines")).toBeInTheDocument();
        expect(screen.getByText("alice@example.com")).toBeInTheDocument();
        expect(screen.getAllByText("Eligible").length).toBeGreaterThan(0);
      });
      expect(Boolean(screen.queryByRole("table"))).toBe(!mobile);
      if (mobile) expect(screen.getByRole("list")).toBeInTheDocument();
    },
  );

  it("shows Expired badge instead of Eligible for expired admin scans", async () => {
    vi.mocked(api.listAdminScans).mockResolvedValue({
      scans: [
        {
          id: "s-expired",
          user_id: "u-1",
          user_email: "alice@example.com",
          target_id: "t-1",
          provider_id: 1,
          provider_name: "Recreation.gov",
          campground_id: "cg-1",
          campground_name: "Canyonlands Needles",
          start_date: "2026-12-18",
          end_date: "2026-12-20",
          status: "expired",
          is_active: true,
          is_eligible: true,
          user_scanning_enabled: true,
          last_checked_at: null,
          found_count: 0,
          created_at: new Date().toISOString(),
        },
      ],
      total: 1,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminScans />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const badge = await screen.findByText("Expired");
    expect(badge).toBeInTheDocument();
    expect(screen.getAllByText("Eligible")).toHaveLength(1);
    expect(screen.getByText("Eligible").tagName).toBe("OPTION");
  });

  it("renders area scan detail with campground member outcomes and attributed results", async () => {
    vi.mocked(api.getAdminScan).mockResolvedValue({
      id: "area-scan-1",
      user_id: "u-1",
      user_email: "alice@example.com",
      target_id: null,
      provider_id: 1,
      provider_name: "Recreation.gov",
      destination_type: "recreation_area",
      destination_name: "Yosemite Area",
      campground_id: null,
      campground_name: null,
      recreation_area_id: "1001",
      recreation_area_name: "Yosemite Area",
      coverage_mode: "selected",
      campground_ids: ["cg-1", "cg-2"],
      destination_available: true,
      eligible_campground_count: 1,
      unavailable_selection_count: 1,
      matching_campground_count: 1,
      checked_campground_count: 1,
      pending_campground_count: 0,
      failed_campground_count: 1,
      coverage_status: "partial",
      row_version: 1,
      start_date: "2027-07-10",
      end_date: "2027-07-12",
      status: "active",
      is_active: true,
      is_eligible: true,
      user_scanning_enabled: true,
      min_stay_length: 1,
      preferred_types: [],
      require_electric: false,
      require_accessible: false,
      last_checked_at: null,
      found_count: 1,
      created_at: new Date().toISOString(),
      campgrounds: [
        {
          provider_id: 1,
          campground_id: "cg-1",
          campground_name: "Upper Pines",
          eligible: true,
          outcome: "success",
          target_id: "target-1",
        },
        {
          provider_id: 1,
          campground_id: "cg-2",
          campground_name: "Closed Pines",
          eligible: false,
          outcome: "failed",
          unavailable_reason: "Campground unavailable",
        },
      ],
      results: [
        {
          provider_id: 1,
          campground_id: "cg-1",
          campground_name: "Upper Pines",
          is_stale: false,
          campsite_id: "001",
          campsite_name: "Site 001",
          campsite_type: "TENT",
          is_electric: false,
          is_accessible: false,
          available_dates: ["2027-07-10", "2027-07-11"],
          booking_url: "https://recreation.gov/cg-1",
        },
      ],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/scans/area-scan-1"]}>
          <Routes>
            <Route path="/admin/scans/:scanId" element={<AdminScanDetail />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getAllByText("Yosemite Area").length).toBeGreaterThan(0);
      expect(screen.getByText("Upper Pines (success)")).toBeInTheDocument();
      expect(screen.getByText("Upper Pines")).toBeInTheDocument();
      expect(
        screen.getByText("Closed Pines (unavailable)"),
      ).toBeInTheDocument();
      expect(screen.getByText("001")).toBeInTheDocument();
    });
  });

  it("toggles scan active state and blocks resuming scans for suspended owners in AdminScans and AdminScanDetail", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    vi.mocked(api.listAdminScans).mockResolvedValue({
      scans: [
        {
          id: "scan-active",
          user_id: "u-1",
          user_email: "active@example.test",
          target_id: "t-1",
          provider_id: 1,
          provider_name: "Recreation.gov",
          campground_id: "cg-1",
          campground_name: "Upper Pines",
          start_date: "2027-07-01",
          end_date: "2027-07-03",
          status: "active",
          is_active: true,
          is_eligible: true,
          user_scanning_enabled: true,
          last_checked_at: null,
          found_count: 0,
          created_at: "2026-10-01T00:00:00Z",
        },
        {
          id: "scan-suspended",
          user_id: "u-2",
          user_email: "suspended@example.test",
          target_id: "t-2",
          provider_id: 1,
          provider_name: "Recreation.gov",
          campground_id: "cg-2",
          campground_name: "Lower Pines",
          start_date: "2027-07-01",
          end_date: "2027-07-03",
          status: "paused",
          is_active: false,
          is_eligible: false,
          user_scanning_enabled: false,
          last_checked_at: null,
          found_count: 0,
          created_at: "2026-10-01T00:00:00Z",
        },
      ],
      total: 2,
    });
    vi.mocked(api.updateAdminScan).mockResolvedValue({} as never);

    const { unmount } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminScans />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const activeSwitch = await screen.findByRole("switch", {
      name: /active@example\.test at Upper Pines/i,
    });
    await user.click(activeSwitch);
    await waitFor(() => {
      expect(api.updateAdminScan).toHaveBeenCalledWith("scan-active", {
        is_active: false,
      });
    });
    expect(await screen.findByText("Scan paused.")).toBeInTheDocument();

    // Suspended owner's paused scan cannot be resumed
    vi.mocked(api.updateAdminScan).mockClear();
    const suspendedSwitch = screen.getByRole("switch", {
      name: /suspended@example\.test at Lower Pines/i,
    });
    await user.click(suspendedSwitch);
    expect(
      await screen.findByText(/owner’s scanning access is suspended/i),
    ).toBeInTheDocument();
    expect(api.updateAdminScan).not.toHaveBeenCalled();
    unmount();

    // AdminScanDetail error fallback when scan fetch fails
    const notFoundClient = new QueryClient({
      defaultOptions: { queries: { retry: false, retryDelay: 0 } },
    });
    vi.mocked(api.getAdminScan).mockRejectedValue(new Error("Not found"));
    const detailView = render(
      <QueryClientProvider client={notFoundClient}>
        <MemoryRouter initialEntries={["/admin/scans/missing-scan"]}>
          <Routes>
            <Route path="/admin/scans/:scanId" element={<AdminScanDetail />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(
      await screen.findByText(/Scan not found or error loading scan/i),
    ).toBeInTheDocument();
    detailView.unmount();

    // AdminScanDetail toggle active and suspended-owner guard
    vi.mocked(api.getAdminScan).mockReset();
    vi.mocked(api.getAdminScan).mockResolvedValue({
      id: "detail-scan-1",
      user_id: "u-2",
      user_email: "suspended@example.test",
      target_id: "t-2",
      provider_id: 1,
      provider_name: "Recreation.gov",
      destination_type: "campground",
      destination_name: "Lower Pines",
      campground_id: "cg-2",
      campground_name: "Lower Pines",
      recreation_area_id: null,
      recreation_area_name: "Yosemite National Park",
      coverage_mode: null,
      destination_available: true,
      eligible_campground_count: 1,
      unavailable_selection_count: 0,
      matching_campground_count: 0,
      checked_campground_count: 0,
      pending_campground_count: 0,
      failed_campground_count: 0,
      coverage_status: "complete",
      row_version: 1,
      start_date: "2027-07-01",
      end_date: "2027-07-03",
      status: "paused",
      is_active: false,
      is_eligible: false,
      user_scanning_enabled: false,
      min_stay_length: 1,
      preferred_types: [],
      require_electric: false,
      require_accessible: false,
      last_checked_at: null,
      found_count: 0,
      created_at: "2026-10-01T00:00:00Z",
      campgrounds: [],
      results: [],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/scans/detail-scan-1"]}>
          <Routes>
            <Route path="/admin/scans/:scanId" element={<AdminScanDetail />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const detailSwitch = await screen.findByRole("switch", {
      name: "Saved active scan",
    });
    await user.click(detailSwitch);
    expect(
      await screen.findByText(/owner’s scanning access is suspended/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(
      screen.queryByText(/owner’s scanning access is suspended/i),
    ).not.toBeInTheDocument();
  });

  it("applies target-status filters in AdminScans and pauses/errors enabled scans in AdminScanDetail", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    vi.mocked(api.listAdminScans).mockResolvedValue({ scans: [], total: 0 });
    const scansView = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/scans"]}>
          <AdminScans />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const targetSelect = await screen.findByRole("combobox", {
      name: "Filter by target status",
    });
    await user.selectOptions(targetSelect, "overdue");
    await waitFor(() => {
      expect(api.listAdminScans).toHaveBeenLastCalledWith(
        expect.objectContaining({ target_status: "overdue" }),
      );
    });
    expect(screen.getByText("Target: Overdue for check")).toBeInTheDocument();

    await user.selectOptions(targetSelect, "dormant");
    await waitFor(() => {
      expect(api.listAdminScans).toHaveBeenLastCalledWith(
        expect.objectContaining({ target_status: "dormant" }),
      );
    });

    // Free-text scan search + one-click Clear filters
    await user.type(
      screen.getByPlaceholderText(/Search by email, campground/i),
      "Yosemite",
    );
    await waitFor(() => {
      expect(api.listAdminScans).toHaveBeenLastCalledWith(
        expect.objectContaining({
          search: "Yosemite",
          target_status: "dormant",
        }),
      );
    });
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      expect(api.listAdminScans).toHaveBeenLastCalledWith(
        expect.objectContaining({
          search: undefined,
          target_status: undefined,
        }),
      );
    });
    scansView.unmount();

    // AdminScanDetail: pause active scan for enabled owner (success then API error)
    vi.mocked(api.getAdminScan).mockResolvedValue({
      id: "detail-enabled-1",
      user_id: "u-1",
      user_email: "active@example.test",
      target_id: "t-1",
      provider_id: 1,
      provider_name: "Recreation.gov",
      destination_type: "campground",
      destination_name: "Upper Pines",
      campground_id: "cg-1",
      campground_name: "Upper Pines",
      recreation_area_id: null,
      recreation_area_name: "Yosemite National Park",
      coverage_mode: null,
      destination_available: true,
      eligible_campground_count: 1,
      unavailable_selection_count: 0,
      matching_campground_count: 0,
      checked_campground_count: 0,
      pending_campground_count: 0,
      failed_campground_count: 0,
      coverage_status: "complete",
      row_version: 1,
      start_date: "2027-07-01",
      end_date: "2027-07-03",
      status: "active",
      is_active: true,
      is_eligible: true,
      user_scanning_enabled: true,
      min_stay_length: 1,
      preferred_types: ["TENT"],
      require_electric: true,
      require_accessible: false,
      last_checked_at: "2027-01-01T12:00:00Z",
      found_count: 0,
      created_at: "2026-10-01T00:00:00Z",
      campgrounds: [],
      results: [],
    });
    vi.mocked(api.updateAdminScan)
      .mockResolvedValueOnce({} as never)
      .mockRejectedValueOnce(new Error("Server busy"));

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/scans/detail-enabled-1"]}>
          <Routes>
            <Route path="/admin/scans/:scanId" element={<AdminScanDetail />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const detailSwitch = await screen.findByRole("switch", {
      name: "Saved active scan",
    });
    await user.click(detailSwitch);
    await waitFor(() => {
      expect(api.updateAdminScan).toHaveBeenCalledWith("detail-enabled-1", {
        is_active: false,
      });
    });
    expect(await screen.findByText("Scan paused.")).toBeInTheDocument();

    await user.click(detailSwitch);
    expect(await screen.findByRole("alert")).toHaveTextContent("Server busy");
  });
});

describe("AdminAudit", () => {
  it("formats admin privilege, access request, and fallback actions, plus empty/error/pagination states", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    vi.mocked(api.listAdminAudit)
      .mockRejectedValueOnce(new Error("Audit store offline"))
      .mockRejectedValueOnce(new Error("Audit store offline"))
      .mockResolvedValueOnce({
        events: [
          {
            id: "audit-admin",
            actor_id: "admin-1",
            actor_email: "admin@example.test",
            action: "user.is_admin",
            subject_type: "user",
            subject_id: "user-2",
            prev_value: false,
            new_value: true,
            created_at: "2026-10-09T00:00:00Z",
          },
          {
            id: "audit-approve",
            actor_id: "admin-1",
            actor_email: "admin@example.test",
            action: "access_request.approve",
            subject_type: "access_request",
            subject_id: "req-1",
            prev_value: false,
            new_value: true,
            created_at: "2026-10-09T01:00:00Z",
          },
          {
            id: "audit-reject",
            actor_id: "admin-1",
            actor_email: "admin@example.test",
            action: "access_request.reject",
            subject_type: "access_request",
            subject_id: "req-2",
            prev_value: true,
            new_value: false,
            created_at: "2026-10-09T02:00:00Z",
          },
          {
            id: "audit-custom",
            actor_id: "admin-1",
            actor_email: "",
            action: "custom.action",
            subject_type: "system",
            subject_id: "sys-1",
            prev_value: false,
            new_value: true,
            created_at: "2026-10-09T03:00:00Z",
          },
        ],
        total: 60,
      })
      .mockResolvedValueOnce({ events: [], total: 60 });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminAudit />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText(/Failed to load audit records/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));

    const table = await screen.findByRole("table");
    expect(within(table).getByText("Administrator access")).toBeInTheDocument();
    expect(within(table).getByText("Admin")).toBeInTheDocument();
    expect(within(table).getByText("User")).toBeInTheDocument();
    expect(within(table).getByText("Invitation approved")).toBeInTheDocument();
    expect(within(table).getByText("Invitation rejected")).toBeInTheDocument();
    expect(within(table).getAllByText("Approved")).toHaveLength(2);
    expect(within(table).getAllByText("Not approved")).toHaveLength(2);
    expect(within(table).getByText("custom.action")).toBeInTheDocument();
    expect(within(table).getByText("true")).toBeInTheDocument();
    expect(within(table).getByText("false")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByText("No audit events recorded yet."),
    ).toBeInTheDocument();
  });

  it("renders user.delete events and Deleted administrator actors without null subtitles", async () => {
    vi.mocked(api.listAdminAudit).mockResolvedValue({
      events: [
        {
          id: "audit-deleted-actor",
          actor_id: null,
          actor_email: "Deleted administrator",
          action: "user.scanning_enabled",
          subject_type: "user",
          subject_id: "user-9",
          prev_value: false,
          new_value: true,
          created_at: "2026-10-10T00:00:00Z",
        },
        {
          id: "audit-user-delete",
          actor_id: "admin-1",
          actor_email: "admin@example.test",
          action: "user.delete",
          subject_type: "user",
          subject_id: "deleted-user-1234",
          prev_value: null,
          new_value: null,
          created_at: "2026-10-10T01:00:00Z",
        },
      ],
      total: 2,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminAudit />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const table = await screen.findByRole("table");
    expect(
      within(table).getByText("Deleted administrator"),
    ).toBeInTheDocument();
    expect(within(table).getByText("Account deleted")).toBeInTheDocument();
    expect(within(table).getByText("Deleted")).toBeInTheDocument();
    const deletedSubject = within(table).getByText("deleted-...");
    expect(deletedSubject.closest("a")).toBeNull();
  });
});

describe("AdminTargetDetail", () => {
  it("renders active, overdue, and dormant targets with subscribers and handles fetch error Retry", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    vi.mocked(api.getAdminTarget)
      .mockRejectedValueOnce(new Error("Target lookup failed"))
      .mockRejectedValueOnce(new Error("Target lookup failed"))
      .mockResolvedValueOnce({
        id: "target-1",
        provider_id: 1,
        provider_name: "Recreation.gov",
        campground_id: "232447",
        campground_name: "Upper Pines",
        start_date: "2027-07-01",
        end_date: "2027-07-04",
        hash: "hash-abc123",
        last_checked_at: "2027-06-01T12:00:00Z",
        created_at: "2027-01-01T00:00:00Z",
        status: "active",
        overdue_threshold_seconds: 180,
        total_subscribers: 2,
        eligible_subscribers: 1,
        subscribers_total: 2,
        subscribers: [
          {
            scan_id: "scan-1",
            user_id: "user-1",
            user_email: "alice@example.test",
            is_active: true,
            user_scanning_enabled: true,
            is_eligible: true,
            created_at: "2027-01-02T00:00:00Z",
          },
          {
            scan_id: "scan-2",
            user_id: "user-2",
            user_email: "bob@example.test",
            is_active: false,
            user_scanning_enabled: false,
            is_eligible: false,
            created_at: "2027-01-03T00:00:00Z",
          },
        ],
      })
      .mockResolvedValueOnce({
        id: "target-2",
        provider_id: 2,
        provider_name: "ReserveCalifornia",
        campground_id: "99",
        campground_name: "Lower Pines",
        start_date: "2027-07-01",
        end_date: "2027-07-04",
        hash: "hash-def456",
        last_checked_at: null,
        created_at: "2027-01-01T00:00:00Z",
        status: "overdue",
        overdue_threshold_seconds: 180,
        total_subscribers: 0,
        eligible_subscribers: 0,
        subscribers_total: 0,
        subscribers: [],
      })
      .mockResolvedValueOnce({
        id: "target-3",
        provider_id: 1,
        provider_name: "Recreation.gov",
        campground_id: "100",
        campground_name: "North Pines",
        start_date: "2027-07-01",
        end_date: "2027-07-04",
        hash: "hash-ghi789",
        last_checked_at: null,
        created_at: "2027-01-01T00:00:00Z",
        status: "dormant",
        overdue_threshold_seconds: 180,
        total_subscribers: 0,
        eligible_subscribers: 0,
        subscribers_total: 0,
        subscribers: [],
      });

    const view1 = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/targets/target-1"]}>
          <Routes>
            <Route
              path="/admin/targets/:targetId"
              element={<AdminTargetDetail />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText(/Target not found or error loading target/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("Upper Pines")).toBeInTheDocument();
    expect(screen.getByText("Eligible for checks")).toBeInTheDocument();
    expect(screen.getByText("Recreation.gov")).toBeInTheDocument();
    expect(screen.getByText("alice@example.test")).toBeInTheDocument();
    expect(screen.getByText("bob@example.test")).toBeInTheDocument();
    expect(screen.getByText("Suspended")).toBeInTheDocument();
    expect(screen.getByText("Ineligible")).toBeInTheDocument();
    view1.unmount();

    const view2 = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/targets/target-2"]}>
          <Routes>
            <Route
              path="/admin/targets/:targetId"
              element={<AdminTargetDetail />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Overdue for check")).toBeInTheDocument();
    expect(screen.getByText("ReserveCalifornia")).toBeInTheDocument();
    expect(screen.getByText("Never")).toBeInTheDocument();
    expect(
      screen.getByText("No scans attached to this target."),
    ).toBeInTheDocument();
    view2.unmount();

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/targets/target-3"]}>
          <Routes>
            <Route
              path="/admin/targets/:targetId"
              element={<AdminTargetDetail />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(
      await screen.findByText("Dormant (no eligible scans)"),
    ).toBeInTheDocument();
  });

  it("clamps out-of-range pagination back to the last valid page when total shrinks", async () => {
    const { AdminPagination } =
      await import("@/components/admin/AdminPagination");
    const onPage = vi.fn();
    const { rerender } = render(
      <AdminPagination page={2} pageSize={50} total={120} onPage={onPage} />,
    );
    expect(onPage).not.toHaveBeenCalled();

    // Filtered total drops to 10 (only page 0 exists)
    rerender(
      <AdminPagination page={2} pageSize={50} total={10} onPage={onPage} />,
    );
    await waitFor(() => {
      expect(onPage).toHaveBeenCalledWith(0);
    });
  });

  it("filters Audit Log by action, actor, and subject_type, supports reset, and renders mobile cards", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.mocked(api.listAdminAudit).mockResolvedValue({
      events: [
        {
          id: "audit-filter-1",
          actor_id: "admin-1",
          actor_email: "ops@example.test",
          action: "scan.is_active",
          subject_type: "scan",
          subject_id: "scan-12345678",
          prev_value: true,
          new_value: false,
          created_at: "2026-10-09T00:00:00Z",
        },
      ],
      total: 1,
    });

    const desktopView = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/audit"]}>
          <AdminAudit />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await screen.findByText("ops@example.test");
    await user.type(
      screen.getByPlaceholderText(/Filter by administrator email/i),
      "ops@",
    );
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter by action" }),
      "scan.is_active",
    );
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter by subject type" }),
      "scan",
    );

    await waitFor(() => {
      expect(api.listAdminAudit).toHaveBeenLastCalledWith(
        expect.objectContaining({
          actor: "ops@",
          action: "scan.is_active",
          subject_type: "scan",
        }),
      );
    });
    expect(screen.getByText("Admin: ops@")).toBeInTheDocument();
    expect(screen.getByText("Action: Scan setting")).toBeInTheDocument();
    expect(screen.getByText("Subject: Scan")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      expect(api.listAdminAudit).toHaveBeenLastCalledWith(
        expect.objectContaining({
          actor: undefined,
          action: undefined,
          subject_type: undefined,
        }),
      );
    });
    desktopView.unmount();

    // Mobile stacked card rendering (< 768px)
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("max-width: 767"),
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/admin/audit"]}>
          <AdminAudit />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const list = await screen.findByRole("list", { name: "Audit events" });
    expect(within(list).getByText("ops@example.test")).toBeInTheDocument();
    expect(
      within(list).getByRole("link", { name: "scan-123..." }),
    ).toHaveAttribute("href", "/admin/scans/scan-12345678");
  });
});
