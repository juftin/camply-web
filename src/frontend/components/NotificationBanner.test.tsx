import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationBanner } from "./NotificationBanner";
import type { AuthState } from "@/hooks/useAuth";

import {
  discoverNativeCapabilities,
  hasHostedNativeShell,
} from "@/lib/hosted-native";
import { reconcileHostedPush } from "@/lib/hosted-web-push";
import {
  currentNativeSubscription,
  nativePushAvailable,
} from "@/lib/native-web-push";

vi.mock("@/lib/hosted-native", () => ({
  discoverNativeCapabilities: vi.fn(),
  hasHostedNativeShell: vi.fn(),
}));
vi.mock("@/lib/hosted-web-push", () => ({ reconcileHostedPush: vi.fn() }));
vi.mock("@/lib/native-web-push", () => ({
  currentNativeSubscription: vi.fn(),
  nativePushAvailable: vi.fn(),
}));

let mockAuthState: Partial<AuthState>;

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuthState,
}));

function renderBanner(path = "/dashboard") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <NotificationBanner />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  sessionStorage.clear();
  vi.resetAllMocks();
  vi.mocked(hasHostedNativeShell).mockReturnValue(false);
  vi.mocked(nativePushAvailable).mockReturnValue(false);
  mockAuthState = {
    user: {
      id: "user-1",
      email: "camper@example.test",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: null,
      notification_providers: [],
      notifications_configured: false,
      notification_onboarding_completed: true,
      active_web_push_count: 0,
    },
    inviteOnly: false,
    isInvited: true,
  };
});

describe("NotificationBanner", () => {
  it("renders a slim reminder banner linking to /notifications for unconfigured eligible users", () => {
    renderBanner("/dashboard");
    const region = screen.getByRole("region", {
      name: "Notification setup reminder",
    });
    expect(region).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Set up alerts" })).toHaveAttribute(
      "href",
      "/notifications",
    );
  });

  it("offers phone setup after signing in on a bundled app even with alerts on other devices", async () => {
    mockAuthState.user = {
      ...mockAuthState.user!,
      notifications_configured: true,
      active_web_push_count: 2,
    };
    vi.mocked(nativePushAvailable).mockReturnValue(true);
    vi.mocked(currentNativeSubscription).mockResolvedValue(null);

    renderBanner();
    expect(
      await screen.findByRole("link", { name: "Set up phone alerts" }),
    ).toHaveAttribute("href", "/notifications");
    expect(currentNativeSubscription).toHaveBeenCalledWith("user-1");
  });

  it.each([null, "current-phone"])(
    "offers hosted phone setup only if this phone has no registration (%s)",
    async (registration) => {
      mockAuthState.user = {
        ...mockAuthState.user!,
        notifications_configured: true,
      };
      vi.mocked(hasHostedNativeShell).mockReturnValue(true);
      vi.mocked(discoverNativeCapabilities).mockResolvedValue({
        version: 1,
        nativePush: true,
      });
      vi.mocked(reconcileHostedPush).mockResolvedValue(registration);

      await act(async () => {
        renderBanner();
      });
      expect(reconcileHostedPush).toHaveBeenCalledWith("user-1");
      const setup = screen.queryByRole("link", { name: "Set up phone alerts" });
      if (registration) expect(setup).not.toBeInTheDocument();
      else expect(setup).toBeVisible();
    },
  );

  it.each([
    "/notifications",
    "/onboarding/notifications",
    "/auth",
    "/invite-only",
  ])("hides itself on %s", (path) => {
    renderBanner(path);
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();
  });

  it("hides itself when configured, suspended, uninvited, or missing readiness flag", () => {
    mockAuthState.user = {
      ...mockAuthState.user!,
      notifications_configured: true,
    };
    const { rerender } = renderBanner("/dashboard");
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();

    mockAuthState.user = {
      ...mockAuthState.user!,
      notifications_configured: false,
      scanning_enabled: false,
    };
    rerender(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <NotificationBanner />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();

    mockAuthState.user = {
      ...mockAuthState.user!,
      notifications_configured: false,
      scanning_enabled: true,
    };
    mockAuthState.inviteOnly = true;
    mockAuthState.isInvited = false;
    rerender(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <NotificationBanner />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();

    mockAuthState.inviteOnly = false;
    mockAuthState.isInvited = true;
    mockAuthState.user = {
      ...mockAuthState.user!,
      notifications_configured: undefined,
    };
    rerender(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <NotificationBanner />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();
  });

  it("dismisses per account for the session without suppressing another user", async () => {
    const user = userEvent.setup();
    const { rerender } = renderBanner("/dashboard");
    await user.click(
      screen.getByRole("button", { name: "Dismiss notifications reminder" }),
    );
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();

    // Switching to another account shows the banner again.
    mockAuthState.user = { ...mockAuthState.user!, id: "user-2" };
    rerender(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <NotificationBanner />
      </MemoryRouter>,
    );
    expect(
      screen.getByRole("region", { name: "Notification setup reminder" }),
    ).toBeInTheDocument();

    // Switching back keeps user-1 dismissed for this session.
    mockAuthState.user = { ...mockAuthState.user!, id: "user-1" };
    rerender(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <NotificationBanner />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("region", { name: "Notification setup reminder" }),
    ).not.toBeInTheDocument();
  });
});
