import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "@/components/theme-provider";
import {
  ADMIN_SIDEBAR_STORAGE_KEY,
  AdminPageHeader,
  AdminShell,
} from "./AdminShell";
import * as api from "@/lib/api";
import type { AdminOverviewResponse } from "@/lib/structs";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getAdminOverview: vi.fn(),
  };
});

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    isReady: true,
    user: {
      id: "admin-1",
      email: "admin@example.test",
      is_admin: true,
      is_invited: true,
      scanning_enabled: true,
      pushover_token: null,
    },
  }),
}));

const sampleOverview: AdminOverviewResponse = {
  total_users: 12,
  scanning_enabled_users: 10,
  suspended_users: 2,
  total_scans: 24,
  saved_active_scans: 20,
  eligible_scans: 18,
  total_targets: 8,
  eligible_targets: 6,
  dormant_targets: 2,
  overdue_targets: 2,
  pending_access_requests: 4,
  deduplication_ratio: 3,
  heartbeat_interval_seconds: 300,
  target_cooldown_seconds: 55,
  overdue_threshold_seconds: 655,
  version: "2.0.0",
  health: {
    runtime_mode: "distributed",
    queue_status: "disconnected",
    scheduler_status: null,
    responding_workers: 0,
    operations_stale: true,
    historical_trends_enabled: true,
    monitoring_available: true,
    degraded_providers: 0,
    overall_status: "offline",
    error_message: "Broker disconnected",
  },
  activity_highlights: null,
};

function renderShell(initialEntry = "/admin") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route path="/search" element={<h1>Search page</h1>} />
            <Route path="/admin" element={<AdminShell />}>
              <Route
                index
                element={
                  <AdminPageHeader
                    title="Overview"
                    description="System pulse"
                  />
                }
              />
              <Route
                path="users/:userId"
                element={
                  <AdminPageHeader
                    title="camper@example.test"
                    breadcrumbs={[
                      { label: "Users", to: "/admin/users" },
                      { label: "camper@example.test" },
                    ]}
                  />
                }
              />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe("AdminShell", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.removeItem(ADMIN_SIDEBAR_STORAGE_KEY);
    vi.stubGlobal("matchMedia", () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    vi.mocked(api.getAdminOverview).mockResolvedValue(sampleOverview);
  });

  it("provides the shared application navigation alongside the admin sidebar", async () => {
    const user = userEvent.setup();
    renderShell("/admin/users/user-42");

    expect(screen.getByRole("link", { name: "Explore" })).toHaveAttribute(
      "href",
      "/search",
    );
    expect(screen.getByRole("link", { name: "Providers" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "My Scans" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Profile" })).toBeInTheDocument();
    expect(
      screen.getByRole("complementary", { name: "Admin sidebar" }),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    const menu = await screen.findByRole("dialog", { name: "Navigation" });
    await user.click(within(menu).getByRole("link", { name: "Explore" }));

    expect(
      screen.getByRole("heading", { name: "Search page" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("renders grouped navigation, live attention badges, Back to Camply link, and persists sidebar collapse", async () => {
    const user = userEvent.setup();
    renderShell("/admin");

    await waitFor(() => {
      expect(screen.getByLabelText("4 pending invitations")).toHaveTextContent(
        "4",
      );
      expect(screen.getByLabelText("2 overdue targets")).toHaveTextContent("2");
      expect(screen.getByLabelText("Operations degraded")).toBeInTheDocument();
      expect(screen.getByText("camply v2.0.0")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("link", { name: /Back to Camply/i }),
    ).toHaveAttribute("href", "/dashboard");

    const collapseBtn = screen.getByRole("button", {
      name: "Collapse sidebar",
    });
    expect(collapseBtn).toHaveAttribute("aria-expanded", "true");
    await user.click(collapseBtn);

    expect(window.localStorage.getItem(ADMIN_SIDEBAR_STORAGE_KEY)).toBe("true");
    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toHaveAttribute("aria-expanded", "false");
  });

  it("renders clickable breadcrumbs on detail views", async () => {
    renderShell("/admin/users/user-42");

    const nav = await screen.findByRole("navigation", { name: "Breadcrumb" });
    expect(nav).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Users" })).toHaveAttribute(
      "href",
      "/admin/users",
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "camper@example.test" }),
    ).toBeInTheDocument();
  });

  it("opens and closes the mobile navigation drawer with Escape", async () => {
    const user = userEvent.setup();
    renderShell("/admin");

    const trigger = screen.getByRole("button", {
      name: "Open admin navigation",
    });
    const appMenu = screen.getByRole("button", { name: "Toggle mobile menu" });
    expect(trigger.closest("header")).toContainElement(appMenu);

    await user.click(trigger);
    expect(
      await screen.findByRole("dialog", { name: /Admin/ }),
    ).toBeInTheDocument();

    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(trigger).toHaveFocus();
    });
  });
});
