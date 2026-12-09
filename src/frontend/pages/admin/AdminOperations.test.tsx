import type { ReactNode } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { AdminOperations } from "./AdminOperations";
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
    getAdminOperations: vi.fn(),
    listAdminOperationsTasks: vi.fn(),
    getAdminOperationsTask: vi.fn(),
    getAdminTrends: vi.fn(),
    syncAdminProviders: vi.fn(),
  };
});

let queryClient: QueryClient;

beforeEach(() => {
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
  vi.clearAllMocks();
  vi.mocked(api.getAdminTrends).mockResolvedValue({
    group: "worker",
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

describe("AdminOperations", () => {
  it("explains local monitoring limits without fetching trends or reporting a broker outage", async () => {
    vi.mocked(api.getAdminOperations).mockResolvedValue({
      runtime_mode: "standalone",
      inspection_available: true,
      telemetry_available: true,
      stale: false,
      capabilities: {
        broker: false,
        historical_trends: false,
        persistent_job_history: false,
      },
      scheduler_status: "running",
      workers: [],
      queue_depth: 0,
      active_tasks_total: 0,
      reserved_tasks_total: null,
      scheduled_tasks_total: null,
      broker_connected: null,
      snapshot_at: "2026-10-14T00:00:00Z",
    });
    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [],
      total: 0,
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(
      await screen.findByText(/history clears on restart/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/historical trends are disabled/i),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Disconnected")).not.toBeInTheDocument();
    expect(api.getAdminTrends).not.toHaveBeenCalled();
  });

  it("renders operations metrics, worker nodes, and telemetry", async () => {
    vi.mocked(api.getAdminOperations).mockResolvedValue({
      runtime_mode: "distributed",
      inspection_available: true,
      telemetry_available: true,
      stale: false,
      workers: [
        {
          name: "celery@worker-node-1",
          status: "online",
          active_tasks: 2,
          reserved_tasks: 5,
          scheduled_tasks: 0,
        },
      ],
      queue_depth: 14,
      active_tasks_total: 2,
      reserved_tasks_total: 5,
      scheduled_tasks_total: 0,
      last_discovery: {
        timestamp: "2026-10-09T01:00:00Z",
        targets_discovered: 12,
        targets_enqueued: 4,
        status: "success",
      },
      broker_connected: true,
      snapshot_at: "2026-10-09T01:05:00Z",
    });

    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [
        {
          task_id: "task-abc-123",
          task_name: "search.check_availability",
          worker: "celery@worker-node-1",
          finished_at: "2026-10-09T01:04:30Z",
          duration_ms: 1250,
          entity_type: "target",
          entity_id: "target-uuid-9999",
          outcome: "success",
          reason: null,
          provider_id: 1,
          provider_name: "Recreation.gov",
          search_name: "Upper Pines",
          search_dates: "2026-11-01 → 2026-11-03",
        },
      ],
      total: 1,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Header and connection
    await waitFor(() => {
      expect(screen.getByText("System Operations")).toBeInTheDocument();
      expect(screen.getByText("Connected")).toBeInTheDocument();
    });

    // Metric cards
    expect(screen.getByText("14")).toBeInTheDocument(); // queue depth
    expect(screen.getAllByText("2").length).toBeGreaterThan(0); // active tasks & worker table
    expect(screen.getAllByText("5").length).toBeGreaterThan(0); // reserved tasks & worker table

    // Discovery section
    expect(screen.getByText("Latest Scheduling Run")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument(); // targets discovered
    expect(screen.getByText("4")).toBeInTheDocument(); // targets enqueued

    expect(screen.getByText("online")).toHaveClass("bg-green-100");

    // Worker node table
    expect(screen.getAllByText("celery@worker-node-1").length).toBeGreaterThan(
      0,
    );

    // Telemetry stream
    expect(screen.getByText("Check availability")).toBeInTheDocument();
    expect(screen.getAllByText("Recreation.gov").length).toBeGreaterThanOrEqual(
      1,
    );
    expect(screen.getByText("Upper Pines")).toBeInTheDocument();
    expect(screen.getByText("2026-11-01 → 2026-11-03")).toBeInTheDocument();
    expect(screen.getByText("target: target-u…")).toBeInTheDocument();
    expect(screen.getByText("1.25 s")).toBeInTheDocument();
  });

  it("opens task detail dialog when details button is clicked", async () => {
    const user = userEvent.setup();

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
      last_discovery: null,
      broker_connected: true,
      snapshot_at: "2026-10-09T01:05:00Z",
    });

    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [
        {
          task_id: "task-xyz-789",
          task_name: "search.check_availability",
          worker: "celery@worker-node-2",
          finished_at: "2026-10-09T01:04:30Z",
          duration_ms: 450,
          entity_type: "scan",
          entity_id: "scan-uuid-1111",
          outcome: "error",
          reason: "Rate limited by upstream provider",
          provider_id: 1,
          provider_name: "Recreation.gov",
          search_name: "Lower Pines",
        },
      ],
      total: 1,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("Details")).toBeInTheDocument();
    });

    await user.click(screen.getByText("Details"));

    await waitFor(() => {
      expect(screen.getByText("Task Execution Details")).toBeInTheDocument();
      expect(screen.getByText("task-xyz-789")).toBeInTheDocument();
      expect(
        screen.getByText(
          "Queries the booking provider for open campsites and queues alerts for new matches.",
        ),
      ).toBeInTheDocument();
      expect(screen.getAllByText("Lower Pines").length).toBeGreaterThanOrEqual(
        2,
      );
      expect(
        screen.getByText("Rate limited by upstream provider"),
      ).toBeInTheDocument();
    });
  });

  it("handles broker disconnected or error state", async () => {
    vi.mocked(api.getAdminOperations).mockRejectedValue(
      new Error("Broker connection timeout"),
    );
    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [],
      total: 0,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("Operations inspection unavailable"),
      ).toBeInTheDocument();
      expect(screen.getByText("Broker connection timeout")).toBeInTheDocument();
    });
  });

  it("triggers provider sync and displays success feedback when Sync Providers button is clicked", async () => {
    const user = userEvent.setup();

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
      last_discovery: null,
      broker_connected: true,
      snapshot_at: "2026-10-09T01:05:00Z",
    });

    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [],
      total: 0,
    });

    vi.mocked(api.syncAdminProviders).mockResolvedValue({
      task_id: "task-sync-123",
      status: "queued",
      message: "Metadata sync initiated for all providers.",
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const syncButton = await screen.findByRole("button", {
      name: /Sync Providers/i,
    });
    expect(syncButton).toBeInTheDocument();

    await user.click(syncButton);

    await waitFor(() => {
      expect(api.syncAdminProviders).toHaveBeenCalledTimes(1);
      expect(
        screen.getByText("Metadata sync initiated for all providers."),
      ).toBeInTheDocument();
    });
  });

  it("displays error feedback when provider sync fails", async () => {
    const user = userEvent.setup();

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
      last_discovery: null,
      broker_connected: true,
      snapshot_at: "2026-10-09T01:05:00Z",
    });

    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [],
      total: 0,
    });

    vi.mocked(api.syncAdminProviders).mockRejectedValue(
      new Error("Broker unreachable"),
    );

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const syncButton = await screen.findByRole("button", {
      name: /Sync Providers/i,
    });
    await user.click(syncButton);

    await waitFor(() => {
      expect(screen.getByText("Broker unreachable")).toBeInTheDocument();
    });
  });
});

it("shows telemetry outages as unavailable instead of idle", async () => {
  vi.mocked(api.getAdminOperations).mockResolvedValue({
    runtime_mode: "distributed",
    workers: [],
    queue_depth: 0,
    active_tasks_total: 0,
    reserved_tasks_total: 0,
    scheduled_tasks_total: 0,
    broker_connected: false,
    inspection_available: false,
    telemetry_available: false,
    stale: true,
    snapshot_at: "2026-10-10T12:00:00Z",
    error_message: "Queue telemetry unavailable",
    last_successful_at: null,
  });
  vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
    tasks: [],
    total: 0,
    available: false,
    error_message: "Task stream unavailable",
  });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AdminOperations />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(
    await screen.findByText(/Queue telemetry unavailable/),
  ).toBeInTheDocument();
  expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  expect(
    await screen.findByText("Task stream unavailable"),
  ).toBeInTheDocument();
  expect(
    screen.queryByText("No recent task results match these filters."),
  ).not.toBeInTheDocument();
});

it("preserves known counts and shows unanswered workload as unknown", async () => {
  vi.mocked(api.getAdminOperations).mockResolvedValue({
    runtime_mode: "distributed",
    workers: [
      {
        name: "worker-1",
        status: "online",
        active_tasks: null,
        reserved_tasks: 0,
        scheduled_tasks: 0,
      },
    ],
    queue_depth: 0,
    active_tasks_total: null,
    reserved_tasks_total: 0,
    scheduled_tasks_total: 0,
    broker_connected: true,
    inspection_available: false,
    telemetry_available: true,
    stale: true,
    snapshot_at: "2026-10-10T12:00:00Z",
    error_message: "Worker inspection incomplete",
  });
  vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
    tasks: [],
    total: 0,
    available: true,
  });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AdminOperations />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("worker-1")).toBeInTheDocument();
  expect(screen.getAllByText("Unknown")).toHaveLength(2);
  expect(screen.getByText("Connected")).toBeInTheDocument();
  expect(screen.getAllByText("0").length).toBeGreaterThan(0);
});

it("filters tasks by search, provider, and outcome, switches trends tabs, and paginates", async () => {
  const user = userEvent.setup();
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
    snapshot_at: "2026-10-10T12:00:00Z",
  });
  vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
    available: true,
    total: 45,
    available_providers: [
      { id: 1, key: "1", name: "Recreation.gov", enabled: true },
      { id: 2, key: "2", name: "ReserveCalifornia", enabled: true },
    ],
    tasks: [
      {
        task_id: "task-retrying-1",
        task_name: "notifications.dispatch",
        worker: "celery@worker-1",
        finished_at: "2026-10-10T12:00:00Z",
        duration_ms: 300,
        entity_type: "user",
        entity_id: "user-1234567890",
        outcome: "retrying",
        attempt: 2,
        provider_id: 1,
        provider_name: null,
        search_name: null,
      },
      {
        task_id: "task-skipped-2",
        task_name: "discovery.enqueue",
        worker: "celery@worker-2",
        finished_at: "2026-10-10T11:59:00Z",
        duration_ms: 50,
        entity_type: "batch",
        entity_id: "batch-abcdef12",
        outcome: "skipped",
        provider_id: 42,
        provider_name: null,
        search_name: null,
      },
      {
        task_id: "task-custom-3",
        task_name: "custom.task",
        worker: "celery@worker-3",
        finished_at: "2026-10-10T11:58:00Z",
        duration_ms: 15,
        entity_type: null,
        entity_id: null,
        outcome: "queued",
        provider_id: null,
        provider_name: null,
        search_name: null,
      },
    ],
  });

  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AdminOperations />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(await screen.findByText("Retrying")).toBeInTheDocument();
  expect(screen.getByText("Skipped")).toBeInTheDocument();
  expect(screen.getByText("queued")).toBeInTheDocument();
  expect(screen.getByText("Provider 42")).toBeInTheDocument();
  expect(screen.getByText("batch: batch-ab…")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /user: user-123/i })).toHaveAttribute(
    "href",
    "/admin/users/user-1234567890",
  );
  expect(screen.getByRole("link", { name: /Worker Trends/i })).toHaveAttribute(
    "href",
    "/admin/metrics?domain=worker",
  );

  // Filter by search, dynamic provider dropdown, and outcome
  const searchInput = screen.getByPlaceholderText(
    /Search tasks, campgrounds, IDs/i,
  );
  await user.type(searchInput, "Yosemite");
  await waitFor(() =>
    expect(api.listAdminOperationsTasks).toHaveBeenCalledWith(
      expect.objectContaining({ search: "Yosemite" }),
    ),
  );

  await user.selectOptions(
    screen.getByRole("combobox", { name: "Filter by provider" }),
    "2",
  );
  await waitFor(() =>
    expect(api.listAdminOperationsTasks).toHaveBeenCalledWith(
      expect.objectContaining({ provider: "2" }),
    ),
  );

  await user.click(screen.getByRole("button", { name: "error" }));
  await waitFor(() =>
    expect(api.listAdminOperationsTasks).toHaveBeenCalledWith(
      expect.objectContaining({ outcome: "error" }),
    ),
  );

  // Paginate forward and back
  await user.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() =>
    expect(api.listAdminOperationsTasks).toHaveBeenCalledWith(
      expect.objectContaining({ offset: 20 }),
    ),
  );
  await user.click(screen.getByRole("button", { name: "Previous" }));
  await waitFor(() =>
    expect(api.listAdminOperationsTasks).toHaveBeenCalledWith(
      expect.objectContaining({ offset: 0 }),
    ),
  );

  // Refresh button refetches operations and tasks
  const opsCallsBefore = vi.mocked(api.getAdminOperations).mock.calls.length;
  await user.click(screen.getByRole("button", { name: /Refresh$/i }));
  await waitFor(() =>
    expect(vi.mocked(api.getAdminOperations).mock.calls.length).toBeGreaterThan(
      opsCallsBefore,
    ),
  );

  // Open and close task detail dialog via Close button
  const detailButtons = screen.getAllByRole("button", { name: "Details" });
  await user.click(detailButtons[1]);
  expect(await screen.findByText("Task Execution Details")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Close" }));
  await waitFor(() =>
    expect(
      screen.queryByText("Task Execution Details"),
    ).not.toBeInTheDocument(),
  );
});

it("shows task list error banner and retries when clicked", async () => {
  const user = userEvent.setup();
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
    snapshot_at: "2026-10-10T12:00:00Z",
  });
  vi.mocked(api.listAdminOperationsTasks)
    .mockRejectedValueOnce(new Error("Telemetry query failed"))
    .mockRejectedValueOnce(new Error("Telemetry query failed"))
    .mockResolvedValueOnce({ available: true, tasks: [], total: 0 });

  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AdminOperations />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(
    await screen.findByText(/Failed to load recent task results/i),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Retry" }));
  expect(
    await screen.findByText("No recent task results match these filters."),
  ).toBeInTheDocument();
});

it("redirects legacy ?tab=api&api_range=7d query links to /admin/metrics", async () => {
  function MetricsTarget() {
    const loc = useLocation();
    return <div data-testid="redirected">{`${loc.pathname}${loc.search}`}</div>;
  }

  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/admin/operations?tab=api&api_range=7d"]}>
        <Routes>
          <Route path="/admin/operations" element={<AdminOperations />} />
          <Route path="/admin/metrics" element={<MetricsTarget />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(await screen.findByTestId("redirected")).toHaveTextContent(
    "/admin/metrics?domain=api&range=7d",
  );
  expect(api.getAdminOperations).not.toHaveBeenCalled();
});

it("renders stacked mobile cards for workers and recent task results on narrow viewports", async () => {
  const user = userEvent.setup();
  const originalMatchMedia = window.matchMedia;
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query.includes("max-width: 767"),
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });

  try {
    vi.mocked(api.getAdminOperations).mockResolvedValue({
      runtime_mode: "distributed",
      broker_connected: true,
      inspection_available: true,
      telemetry_available: true,
      stale: false,
      queue_depth: 2,
      active_tasks_total: 1,
      reserved_tasks_total: 0,
      scheduled_tasks_total: 1,
      workers: [
        {
          name: "celery@mobile-worker",
          status: "online",
          active_tasks: 1,
          reserved_tasks: 0,
          scheduled_tasks: 1,
        },
      ],
      last_discovery: null,
      snapshot_at: "2026-10-10T12:00:00Z",
    });
    vi.mocked(api.listAdminOperationsTasks).mockResolvedValue({
      available: true,
      tasks: [
        {
          task_id: "task-mobile-1234",
          event_id: "ev-mobile-1",
          attempt: 1,
          task_name: "camply.worker.tasks.search.check_target",
          worker: "celery@mobile-worker",
          finished_at: "2026-10-10T12:00:00Z",
          duration_ms: 210,
          entity_type: "target",
          entity_id: "target-1",
          outcome: "success",
          reason: null,
          provider_id: 1,
          provider_name: "Recreation.gov",
          search_name: "Upper Pines Campground",
          search_dates: "2026-11-15 → 2026-11-19",
        },
      ],
      total: 1,
      available_providers: [
        { key: "1", id: 1, name: "Recreation.gov", enabled: true },
      ],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AdminOperations />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const workersList = await screen.findByRole("list", { name: "Workers" });
    expect(workersList).toHaveTextContent("celery@mobile-worker");
    const tasksList = await screen.findByRole("list", {
      name: "Recent task results",
    });
    expect(tasksList).toHaveTextContent("Upper Pines Campground");
    expect(screen.queryAllByRole("table")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Details" }));
    expect(
      await screen.findByRole("dialog", { name: "Task Execution Details" }),
    ).toBeInTheDocument();
  } finally {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: originalMatchMedia,
    });
  }
});
