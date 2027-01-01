import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthState } from "@/hooks/useAuth";
import { sendTestNotification, updateMe } from "@/lib/api";
import { NotificationOnboarding } from "./NotificationOnboarding";

let mockAuthState: Partial<AuthState>;

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuthState,
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    listWebPushSubscriptions: vi.fn().mockResolvedValue({ items: [] }),
    updateMe: vi.fn(),
    sendTestNotification: vi.fn(),
  };
});

function renderOnboarding(
  initialEntry = "/onboarding/notifications",
  overrides: Partial<AuthState> = {},
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  mockAuthState = {
    user: {
      id: "new-user-1234",
      email: "new@example.test",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: null,
      notification_providers: [],
      ntfy_topic: "camply-newuser",
      notifications_configured: false,
      active_web_push_count: 0,
      notification_onboarding_completed: false,
      pushover_configured: true,
    },
    isLoading: false,
    inviteOnly: false,
    isInvited: true,
    refresh: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };

  return {
    ...render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route
              path="/onboarding/notifications"
              element={<NotificationOnboarding />}
            />
            <Route path="/dashboard" element={<div>Dashboard Page</div>} />
            <Route path="/search" element={<div>Search Page</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    ),
    queryClient,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("NotificationOnboarding", () => {
  it("passes configured returning users straight through when arriving from signup", () => {
    renderOnboarding(
      "/onboarding/notifications?from=signup&returnTo=%2Fsearch",
      {
        user: {
          id: "existing-1",
          email: "ready@example.test",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: "saved-key",
          notification_providers: ["pushover"],
          notifications_configured: true,
          notification_onboarding_completed: true,
          active_web_push_count: 0,
        },
      },
    );
    expect(screen.getByText("Search Page")).toBeInTheDocument();
  });

  it("persists skip and navigates to safe returnTo destination", async () => {
    const user = userEvent.setup();
    vi.mocked(updateMe).mockResolvedValueOnce({
      ...mockAuthState.user,
      notification_onboarding_completed: true,
      notifications_configured: false,
    } as never);
    renderOnboarding("/onboarding/notifications?returnTo=%2Fsearch");

    expect(
      screen.getByRole("heading", { level: 1, name: "Set up campsite alerts" }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Skip for now" }));
    await waitFor(() => {
      expect(updateMe).toHaveBeenCalledWith({
        notification_onboarding_completed: true,
      });
      expect(screen.getByText("Search Page")).toBeInTheDocument();
    });
  });

  it("sanitizes unsafe returnTo URLs back to /dashboard", async () => {
    const user = userEvent.setup();
    vi.mocked(updateMe).mockResolvedValueOnce({
      ...mockAuthState.user,
      notification_onboarding_completed: true,
    } as never);
    renderOnboarding(
      "/onboarding/notifications?returnTo=%2Fonboarding%2Fnotifications",
    );

    await user.click(screen.getByRole("button", { name: "Skip for now" }));
    await waitFor(() =>
      expect(screen.getByText("Dashboard Page")).toBeInTheDocument(),
    );
  });

  it("transitions to confirmation state after saving ntfy, allows test send, edit, and continue", async () => {
    const user = userEvent.setup();
    vi.mocked(updateMe).mockResolvedValue({
      id: "new-user-1234",
      email: "new@example.test",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: null,
      notification_providers: ["ntfy"],
      ntfy_topic: "camply-newuser",
      notifications_configured: true,
      active_web_push_count: 0,
      notification_onboarding_completed: true,
    } as never);
    vi.mocked(sendTestNotification).mockResolvedValueOnce({
      status: "sent",
      provider: "ntfy",
    });

    const refresh = vi.fn().mockImplementation(async () => {
      mockAuthState.user = {
        ...mockAuthState.user!,
        notification_providers: ["ntfy"],
        ntfy_topic: "camply-newuser",
        notifications_configured: true,
        notification_onboarding_completed: true,
      };
    });

    renderOnboarding("/onboarding/notifications", { refresh });

    await user.click(screen.getByRole("button", { name: "Configure ntfy" }));
    await user.click(
      screen.getByRole("button", { name: "Save ntfy settings" }),
    );

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Your alerts are ready",
      }),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Send test notification" }),
    );
    expect(
      await screen.findByText("Test notification sent. Check your device."),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Edit or add notification methods" }),
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Set up campsite alerts" }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Configure ntfy" }));
    await user.click(
      screen.getByRole("button", { name: "Save ntfy settings" }),
    );
    await screen.findByRole("heading", {
      level: 1,
      name: "Your alerts are ready",
    });
    await user.click(
      screen.getByRole("button", { name: "Continue to My Scans" }),
    );
    expect(screen.getByText("Dashboard Page")).toBeInTheDocument();
  });
});
