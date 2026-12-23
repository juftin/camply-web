import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationBanner } from "./NotificationBanner";
import type { AuthState } from "@/hooks/useAuth";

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
  mockAuthState = {
    user: {
      id: "user-1",
      email: "camper@example.test",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: null,
      notification_provider: "pushover",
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
