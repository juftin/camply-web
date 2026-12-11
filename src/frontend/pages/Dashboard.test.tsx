import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useScans } from "@/hooks/useScans";
import type { ScanResponse } from "@/lib/structs";
import { Dashboard } from "./Dashboard";

const mockAuth = {
  user: {
    email: "camper@example.test",
    scanning_enabled: true,
    pushover_token: "",
  } as {
    email: string;
    scanning_enabled: boolean;
    pushover_token: string | null;
  } | null,
  isReady: true,
  isLoading: false,
  autoLogin: true,
  updatePushoverToken: vi.fn(),
  signOut: vi.fn(),
};
const mockUpdateMutateAsync = vi.fn();
const mockDeleteMutateAsync = vi.fn();
const mockRefetch = vi.fn();

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuth,
}));
vi.mock("@/hooks/useScans", () => ({
  useScans: vi.fn(),
  useUpdateScan: () => ({
    mutateAsync: mockUpdateMutateAsync,
    isPending: false,
    variables: undefined,
  }),
  useDeleteScan: () => ({
    mutateAsync: mockDeleteMutateAsync,
  }),
  getApiErrorMessage: (err: unknown) =>
    err instanceof Error ? err.message : "Unknown error",
}));
vi.mock("@/components/ScanForm", () => ({ ScanForm: () => null }));
vi.mock("@/components/ScanCard", () => ({
  ScanCard: ({
    scan,
    onToggleActive,
    onDelete,
  }: {
    scan: ScanResponse;
    onToggleActive?: (scanId: string, isActive: boolean) => void;
    onDelete?: (scanId: string) => void;
  }) => (
    <div>
      <a href={`/dashboard/scans/${scan.id}`}>Scan {scan.id}</a>
      <button
        type="button"
        onClick={() => onToggleActive?.(scan.id, !scan.is_active)}
      >
        Toggle {scan.id}
      </button>
      <button type="button" onClick={() => onDelete?.(scan.id)}>
        Delete {scan.id}
      </button>
    </div>
  ),
}));

const baseScan: ScanResponse = {
  id: "one",
  provider_id: 1,
  campground_id: "camp",
  campground_name: "Synthetic Pines",
  recreation_area_name: "Synthetic Park",
  start_date: "2027-07-01",
  end_date: "2027-07-05",
  status: "active",
  is_active: true,
  min_stay_length: 1,
  preferred_types: [],
  require_electric: false,
  last_checked_at: null,
  found_count: 10,
  created_at: "2027-01-01T00:00:00Z",
};

describe("Dashboard campground groups", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockAuth.user = {
      email: "camper@example.test",
      scanning_enabled: true,
      pushover_token: "",
    };
    mockAuth.isReady = true;
    mockAuth.isLoading = false;
    mockAuth.autoLogin = true;
    vi.mocked(useScans).mockReturnValue({
      data: {
        scans: [baseScan, { ...baseScan, id: "two", found_count: 0 }],
        total: 2,
      },
      isLoading: false,
      error: null,
      refetch: mockRefetch,
    } as unknown as ReturnType<typeof useScans>);
  });

  it("counts expired scans separately from active scans", () => {
    vi.mocked(useScans).mockReturnValue({
      data: {
        scans: [
          baseScan,
          { ...baseScan, id: "two", status: "expired", found_count: 0 },
        ],
        total: 2,
      },
      isLoading: false,
      error: null,
      refetch: mockRefetch,
    } as unknown as ReturnType<typeof useScans>);
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    expect(screen.getByText(/1 active · 1 expired/)).toBeInTheDocument();
  });

  it("reaches an older expired scan beyond the first page", async () => {
    const user = userEvent.setup();
    vi.mocked(useScans).mockImplementation(
      (params) =>
        ({
          data: {
            scans:
              params?.offset === 50
                ? [
                    {
                      ...baseScan,
                      id: "old",
                      status: "expired",
                      found_count: 0,
                    },
                  ]
                : Array.from({ length: 50 }, (_, index) => ({
                    ...baseScan,
                    id: String(index),
                  })),
            total: 51,
          },
          isLoading: false,
          error: null,
          refetch: mockRefetch,
        }) as unknown as ReturnType<typeof useScans>,
    );
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("button", { name: /All on page\s*50/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Openings on page\s*50/ }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText(/51–51 of 51/)).toBeInTheDocument();
    expect(screen.getByText(/0 active · 1 expired/)).toBeInTheDocument();
    await user.click(screen.getByText("Synthetic Pines"));
    expect(screen.getByRole("link", { name: "Scan old" })).toHaveAttribute(
      "href",
      "/dashboard/scans/old",
    );
    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(screen.getByText(/1–50 of 51/)).toBeInTheDocument();
  });

  it("collapses scans into one campground summary and expands their links", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    const heading = screen.getByText("Synthetic Pines");
    const group = heading.closest("details");
    expect(group).not.toBeNull();
    expect(heading).toHaveClass("break-words");
    expect(heading.closest("summary")).toHaveClass("min-h-11");
    expect(group).not.toHaveAttribute("open");
    expect(screen.getByText("2 scans")).toBeInTheDocument();
    expect(screen.getByText("1 scan with openings")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Scan one", hidden: true }),
    ).not.toBeVisible();
    await user.click(heading);
    expect(group).toHaveAttribute("open");
    expect(screen.getByRole("link", { name: "Scan one" })).toHaveAttribute(
      "href",
      "/dashboard/scans/one",
    );
    expect(screen.getByRole("link", { name: "Scan two" })).toBeVisible();
    await user.click(heading);
    expect(group).not.toHaveAttribute("open");
  });

  it("keeps distinct campground and provider identities separate even when names match", () => {
    vi.mocked(useScans).mockReturnValue({
      data: {
        scans: [
          baseScan,
          { ...baseScan, id: "two", provider_id: 2 },
          { ...baseScan, id: "three", campground_id: "other" },
        ],
        total: 3,
      },
    } as ReturnType<typeof useScans>);
    const { container } = render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    const groups = container.querySelectorAll("details");
    expect(groups).toHaveLength(3);
    groups.forEach((group) =>
      expect(within(group).getAllByRole("link", { hidden: true })).toHaveLength(
        1,
      ),
    );
  });

  it("filters scans with openings within a destination and restores the original group", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /With openings/ }));
    await user.click(screen.getByText("Synthetic Pines"));
    expect(screen.getByRole("link", { name: "Scan one" })).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "Scan two", hidden: true }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /All scans/ }));
    expect(screen.getByRole("link", { name: "Scan two" })).toBeVisible();
  });

  it("groups recreation area scans separately from campgrounds and across providers", () => {
    vi.mocked(useScans).mockReturnValue({
      data: {
        scans: [
          {
            ...baseScan,
            id: "area-1",
            destination_type: "recreation_area",
            destination_name: "Yosemite Area",
            campground_id: null,
            campground_name: null,
            recreation_area_id: "1001",
            recreation_area_name: "Yosemite Area",
            coverage_mode: "all",
            eligible_campground_count: 8,
          },
          {
            ...baseScan,
            id: "area-2",
            provider_id: 2,
            destination_type: "recreation_area",
            destination_name: "Yosemite Area",
            campground_id: null,
            campground_name: null,
            recreation_area_id: "1001",
            recreation_area_name: "Yosemite Area",
            coverage_mode: "selected",
            campground_ids: ["cg-2"],
          },
        ],
        total: 2,
      },
    } as ReturnType<typeof useScans>);
    const { container } = render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    const groups = container.querySelectorAll("details");
    expect(groups).toHaveLength(2);
    expect(screen.getAllByText("Yosemite Area")).toHaveLength(2);
  });

  it("renders loading, error-with-retry, and empty states accurately", async () => {
    const user = userEvent.setup();

    // Auth not ready shows spinner and hides dashboard content
    mockAuth.isReady = false;
    const { rerender } = render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("heading", { name: "My Scans" }),
    ).not.toBeInTheDocument();

    // Scans error displays message and Retry invokes refetch
    mockAuth.isReady = true;
    vi.mocked(useScans).mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API 503"),
      refetch: mockRefetch,
    } as unknown as ReturnType<typeof useScans>);
    rerender(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    expect(screen.getByText("Failed to load scans")).toBeInTheDocument();
    expect(screen.getByText("API 503")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(mockRefetch).toHaveBeenCalledOnce();

    // Empty scans renders empty-state prompt
    vi.mocked(useScans).mockReturnValue({
      data: { scans: [], total: 0 },
      isLoading: false,
      error: null,
      refetch: mockRefetch,
    } as unknown as ReturnType<typeof useScans>);
    rerender(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    expect(screen.getByText("No scans yet")).toBeInTheDocument();
  });

  it("handles scan toggle, error dismissal, deletion, suspension guard, Pushover settings, and sign out", async () => {
    const user = userEvent.setup();
    mockAuth.autoLogin = false;
    mockUpdateMutateAsync
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(new Error("Cannot pause right now"));
    mockDeleteMutateAsync.mockResolvedValueOnce(undefined);
    mockAuth.updatePushoverToken
      .mockResolvedValueOnce(undefined)
      .mockRejectedValueOnce(new Error("Invalid token"));

    const { rerender } = render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );

    // Sign out button visible when autoLogin is false
    await user.click(screen.getByRole("button", { name: /Sign Out/i }));
    expect(mockAuth.signOut).toHaveBeenCalledOnce();

    // Open Settings panel and save Pushover token (success then error)
    await user.click(screen.getByRole("button", { name: /Settings/i }));
    const tokenInput = screen.getByLabelText("Pushover User Key");
    await user.type(tokenInput, "u-pushover-key");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(mockAuth.updatePushoverToken).toHaveBeenCalledWith("u-pushover-key");
    expect(
      await screen.findByText("Pushover token saved!"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Invalid token")).toBeInTheDocument();

    // Expand group and exercise toggle success, toggle error + dismiss, and delete
    await user.click(screen.getByText("Synthetic Pines"));
    await user.click(screen.getByRole("button", { name: "Toggle one" }));
    expect(mockUpdateMutateAsync).toHaveBeenCalledWith({
      scanId: "one",
      payload: { is_active: false },
    });

    await user.click(screen.getByRole("button", { name: "Toggle one" }));
    expect(
      await screen.findByText("Cannot pause right now"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(
      screen.queryByText("Cannot pause right now"),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete one" }));
    expect(mockDeleteMutateAsync).toHaveBeenCalledWith("one");

    // Suspended user sees warning banner and cannot resume a paused scan
    mockUpdateMutateAsync.mockClear();
    mockAuth.user = {
      email: "camper@example.test",
      scanning_enabled: false,
      pushover_token: null,
    };
    vi.mocked(useScans).mockReturnValue({
      data: {
        scans: [
          { ...baseScan, id: "paused-1", status: "paused", is_active: false },
        ],
        total: 1,
      },
      isLoading: false,
      error: null,
      refetch: mockRefetch,
    } as unknown as ReturnType<typeof useScans>);
    rerender(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    expect(
      screen.getByText("Scanning Privileges Suspended"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Toggle paused-1" }));
    await waitFor(() => {
      expect(
        screen.getByText(
          /Cannot resume scan: automated scanning is suspended/i,
        ),
      ).toBeInTheDocument();
    });
    expect(mockUpdateMutateAsync).not.toHaveBeenCalled();
  });
});
