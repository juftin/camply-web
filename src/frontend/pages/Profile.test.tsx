import {
  render,
  screen,
  fireEvent,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi, beforeEach } from "vitest";
import type { ReactNode } from "react";
import type { AuthState } from "@/hooks/useAuth";
import { Profile } from "./Profile";
import { listMySessions, revokeMySession } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    listMySessions: vi.fn().mockResolvedValue({ items: [] }),
    revokeMySession: vi.fn().mockResolvedValue(undefined),
  };
});

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

let mockAuthState: AuthState;

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuthState,
  AuthProvider: ({ children }: { children: ReactNode }) => children,
  AuthConfigContext: {
    Provider: ({ children }: { children: ReactNode }) => children,
  },
}));

function renderProfile(
  overrides: Partial<AuthState> = {},
  initialEntry = "/profile",
) {
  mockAuthState = {
    user: {
      id: "test-user-id",
      email: "test@example.com",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: "existing-token",
      notification_providers: ["pushover"],
      notifications_configured: true,
      active_web_push_count: 0,
      notification_onboarding_completed: true,
      pushover_configured: true,
    },
    isLoading: false,
    error: null,
    isInvited: true,
    isAdmin: false,
    isScanningEnabled: true,
    isReady: true,
    refresh: vi.fn(),
    updatePushoverToken: vi.fn().mockResolvedValue(undefined),
    signOut: vi.fn(),
    deleteAccount: vi
      .fn()
      .mockResolvedValue({ status: "deleted", auth0_identity_deleted: false }),
    login: vi.fn(),
    authMode: "session",
    inviteOnly: false,
    autoLogin: false,
    signupEnabled: false,
    accountDeletionEnabled: true,
    auth0IdentityDeletionEnabled: false,
    accountPath: "/dashboard",
    ...overrides,
  };

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/" element={<div>Home Page</div>} />
          <Route path="/profile" element={<Profile />} />
          <Route
            path="/notifications"
            element={<div>Notifications Page</div>}
          />
          <Route path="/auth" element={<div>Sign In Page</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  queryClient.clear();
  vi.clearAllMocks();
  vi.mocked(listMySessions).mockResolvedValue({ items: [] });
  vi.mocked(revokeMySession).mockResolvedValue(undefined);
});

describe("Profile", () => {
  it("renders the user's email", () => {
    renderProfile();
    expect(screen.getByDisplayValue("test@example.com")).toHaveClass(
      "min-w-0",
      "text-base",
      "sm:text-sm",
    );
  });

  it("shows a compact Notifications summary linking to /notifications without embedding the form", () => {
    renderProfile();
    expect(
      screen.queryByPlaceholderText("Enter your Pushover user key"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("radiogroup", { name: "Notification channel" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Pushover · User key saved")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Manage notifications" }),
    ).toHaveAttribute("href", "/notifications");
  });

  it("shows unconfigured status and Set up notifications link when alerts are not set up", () => {
    renderProfile({
      user: {
        id: "test-user-id",
        email: "test@example.com",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notification_providers: [],
        notifications_configured: false,
        active_web_push_count: 0,
      },
    });
    expect(screen.getByText("Not set up")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Set up notifications" }),
    ).toHaveAttribute("href", "/notifications");
  });

  it.each([
    [
      "Mobile App only",
      {
        notification_providers: ["mobile_app"] as const,
        active_web_push_count: 1,
        active_mobile_app_push_count: 1,
        active_pwa_push_count: 0,
        active_browser_push_count: 0,
      },
      "Active",
      "Mobile App · 1 device enrolled",
    ],
    [
      "PWA only",
      {
        notification_providers: ["web_push"] as const,
        active_web_push_count: 1,
        active_mobile_app_push_count: 0,
        active_pwa_push_count: 1,
        active_browser_push_count: 0,
      },
      "Active",
      "PWA (Home Screen app) · 1 device enrolled",
    ],
    [
      "Mobile App and PWA",
      {
        notification_providers: ["mobile_app", "web_push"] as const,
        active_web_push_count: 2,
        active_mobile_app_push_count: 1,
        active_pwa_push_count: 1,
        active_browser_push_count: 0,
      },
      "2 methods active",
      "Mobile App (1) · PWA (1)",
    ],
  ])(
    "shows %s enrollment breakdown on Profile",
    (_label, overrides, expectedBadge, expected) => {
      renderProfile({
        user: {
          id: "test-user-id",
          email: "test@example.com",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: null,
          notifications_configured: true,
          ...overrides,
          notification_providers: [...overrides.notification_providers],
        },
      });
      expect(screen.getByText(expectedBadge)).toBeInTheDocument();
      expect(screen.getByText(expected)).toBeInTheDocument();
    },
  );

  it("shows multi-method summary when Mobile App, Web Push, and ntfy are enabled", () => {
    renderProfile({
      user: {
        id: "test-user-id",
        email: "test@example.com",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notification_providers: ["mobile_app", "web_push", "ntfy"],
        ntfy_topic: "camply-multi",
        ntfy_server_url: "https://ntfy.sh",
        notifications_configured: true,
        active_web_push_count: 2,
        active_mobile_app_push_count: 1,
        active_pwa_push_count: 1,
        active_browser_push_count: 0,
      },
    });
    expect(screen.getByText("3 methods active")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Mobile App (1) · PWA (1) · ntfy (camply-multi · ntfy.sh)",
      ),
    ).toBeInTheDocument();
  });

  it("redirects legacy /profile#notifications links to /notifications", () => {
    renderProfile({}, "/profile#notifications");
    expect(screen.getByText("Notifications Page")).toBeInTheDocument();
  });

  it("shows dashboard link when user is invited", () => {
    renderProfile();
    expect(screen.getByText("Go to Dashboard")).toBeInTheDocument();
  });

  it("shows dashboard link even when user is not invited", () => {
    renderProfile({
      user: {
        id: "test-user-id",
        email: "test@example.com",
        is_invited: false,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
      },
      isInvited: false,
    });
    expect(screen.getByText("Go to Dashboard")).toBeInTheDocument();
  });

  it("calls signOut when sign out button is clicked", () => {
    const signOut = vi.fn();
    renderProfile({ signOut });
    fireEvent.click(screen.getByText("Sign Out"));
    expect(signOut).toHaveBeenCalledOnce();
  });

  it("shows loading state when isLoading is true", () => {
    renderProfile({ isLoading: true });
    expect(document.querySelector(".animate-spin")).toBeInTheDocument();
  });

  it("shows not signed in message when user is null", () => {
    renderProfile({ user: null, isLoading: false });
    expect(screen.getByText("Not signed in")).toBeInTheDocument();
  });

  it("hides active sessions in auth0 and autoLogin modes", () => {
    renderProfile({ authMode: "auth0" });
    expect(screen.queryByText("Active Sessions")).not.toBeInTheDocument();

    renderProfile({ authMode: "session", autoLogin: true });
    expect(screen.queryByText("Active Sessions")).not.toBeInTheDocument();
    expect(listMySessions).not.toHaveBeenCalled();
  });

  it("renders active sessions and revokes non-current and current sessions", async () => {
    const current = {
      id: "sess-current",
      user_agent:
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/130.0.0.0 Safari/537.36",
      ip_address: "198.51.100.1",
      created_at: "2026-11-15T10:00:00Z",
      expires_at: "2026-11-22T10:00:00Z",
      is_current: true,
    };
    const other = {
      id: "sess-other",
      user_agent:
        "Mozilla/5.0 (X11; Linux x86_64; rv:131.0) Gecko/20100101 Firefox/131.0",
      ip_address: "203.0.113.5",
      created_at: "2026-11-14T09:00:00Z",
      expires_at: "2026-11-21T09:00:00Z",
      is_current: false,
    };
    vi.mocked(listMySessions)
      .mockResolvedValueOnce({ items: [current, other] })
      .mockResolvedValueOnce({ items: [current] });

    renderProfile();

    expect(await screen.findByText("Active Sessions")).toBeInTheDocument();
    expect(await screen.findByText("Chrome on macOS")).toBeInTheDocument();
    expect(screen.getByText("Firefox on Linux")).toBeInTheDocument();
    expect(screen.getByText("Current")).toBeInTheDocument();
    expect(screen.getByText("IP 198.51.100.1")).toBeInTheDocument();

    const otherItem = screen.getByText("Firefox on Linux").closest("li")!;
    fireEvent.click(within(otherItem).getByRole("button", { name: "Revoke" }));

    await waitFor(() => {
      expect(revokeMySession).toHaveBeenCalledWith("sess-other");
      expect(screen.queryByText("Firefox on Linux")).not.toBeInTheDocument();
    });

    const currentItem = screen.getByText("Chrome on macOS").closest("li")!;
    fireEvent.click(
      within(currentItem).getByRole("button", { name: "Revoke" }),
    );

    await waitFor(() => {
      expect(revokeMySession).toHaveBeenCalledWith("sess-current");
      expect(screen.getByText("Sign In Page")).toBeInTheDocument();
    });
    expect(queryClient.getQueryData(["me"])).toBeNull();
  });
});

it("hides sign-out during automatic local login", () => {
  renderProfile({ autoLogin: true });
  expect(
    screen.queryByRole("button", { name: "Sign Out" }),
  ).not.toBeInTheDocument();
});

describe("Profile account deletion", () => {
  it("hides account deletion in auto-login mode or when disabled", () => {
    const { rerender } = renderProfile({
      autoLogin: true,
      accountDeletionEnabled: false,
    });
    expect(
      screen.queryByRole("button", { name: "Delete account" }),
    ).not.toBeInTheDocument();

    mockAuthState = {
      ...mockAuthState,
      autoLogin: false,
      accountDeletionEnabled: false,
    };
    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/profile"]}>
          <Routes>
            <Route path="/profile" element={<Profile />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(
      screen.queryByRole("button", { name: "Delete account" }),
    ).not.toBeInTheDocument();
  });

  it("shows accurate Auth0 identity disclosure based on auth0IdentityDeletionEnabled", async () => {
    const { rerender } = renderProfile({
      authMode: "auth0",
      auth0IdentityDeletionEnabled: false,
    });
    expect(
      screen.getByText(/immediately and permanently purges your Camply data/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Your Auth0 login stays active\./i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByText(
        /Camply signs you out, but it does not delete your Auth0 login\. Signing in with Auth0 again creates a new empty account\./i,
      ),
    ).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    mockAuthState = {
      ...mockAuthState,
      auth0IdentityDeletionEnabled: true,
    };
    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/profile"]}>
          <Routes>
            <Route path="/profile" element={<Profile />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(
      screen.getByText(/This also deletes your Auth0 login/i),
    ).toBeInTheDocument();
  });

  it("validates confirmation email and password, displays API errors inline, and navigates home on session deletion", async () => {
    renderProfile({ authMode: "session" });
    fireEvent.click(screen.getByRole("button", { name: "Delete account" }));

    const dialog = await screen.findByRole("dialog");
    const emailInput = within(dialog).getByLabelText(/Type test@example\.com/i);
    const passwordInput = within(dialog).getByLabelText("Current password");
    const submitBtn = within(dialog).getByRole("button", {
      name: "Permanently delete account",
    });

    // Mismatched email aborted client-side
    fireEvent.change(emailInput, { target: { value: "wrong@example.com" } });
    fireEvent.change(passwordInput, { target: { value: "CampPass123!" } });
    fireEvent.click(submitBtn);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /That email does not match your account email\./i,
    );
    expect(mockAuthState.deleteAccount).not.toHaveBeenCalled();

    // Missing password aborted client-side in session mode
    fireEvent.change(emailInput, { target: { value: " TEST@example.com " } });
    fireEvent.change(passwordInput, { target: { value: "" } });
    fireEvent.click(submitBtn);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /Enter your current password/i,
    );
    expect(mockAuthState.deleteAccount).not.toHaveBeenCalled();

    // API rejection keeps dialog open with inline alert
    vi.mocked(mockAuthState.deleteAccount).mockRejectedValueOnce(
      new Error("Current password is incorrect"),
    );
    fireEvent.change(passwordInput, { target: { value: "WrongPassword!" } });
    fireEvent.click(submitBtn);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Current password is incorrect",
    );

    // Valid submission calls deleteAccount and navigates home
    vi.mocked(mockAuthState.deleteAccount).mockResolvedValueOnce({
      status: "deleted",
      auth0_identity_deleted: false,
    });
    fireEvent.change(passwordInput, { target: { value: "RightPassword!" } });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(mockAuthState.deleteAccount).toHaveBeenLastCalledWith({
        confirm_email: "TEST@example.com",
        current_password: "RightPassword!",
      });
      expect(screen.getByText("Home Page")).toBeInTheDocument();
    });
  });

  it("allows uninvited Auth0 users to confirm deletion without a password input", async () => {
    renderProfile({
      authMode: "auth0",
      inviteOnly: true,
      isInvited: false,
      user: {
        id: "auth0-u1",
        email: "uninvited@example.com",
        is_invited: false,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Delete account" }));

    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).queryByLabelText("Current password"),
    ).not.toBeInTheDocument();

    fireEvent.change(
      within(dialog).getByLabelText(/Type uninvited@example\.com/i),
      { target: { value: "uninvited@example.com" } },
    );
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: "Permanently delete account",
      }),
    );

    await waitFor(() => {
      expect(mockAuthState.deleteAccount).toHaveBeenCalledWith({
        confirm_email: "uninvited@example.com",
      });
    });
  });
});
