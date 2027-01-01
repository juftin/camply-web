import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { AuthState } from "@/hooks/useAuth";
import { Notifications } from "./Notifications";

let mockAuthState: Partial<AuthState>;

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuthState,
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    listWebPushSubscriptions: vi.fn().mockResolvedValue({ items: [] }),
  };
});

function renderNotifications(overrides: Partial<AuthState> = {}) {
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
      active_web_push_count: 0,
      notification_onboarding_completed: true,
      pushover_configured: true,
    },
    isLoading: false,
    inviteOnly: false,
    isInvited: true,
    refresh: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };

  return render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter initialEntries={["/notifications"]}>
        <Routes>
          <Route path="/notifications" element={<Notifications />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Notifications page", () => {
  it("renders the standalone Notification Settings workspace with navigation links", () => {
    renderNotifications();
    expect(
      screen.getByRole("heading", { level: 1, name: "Notification Settings" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "My Scans" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(screen.getByRole("link", { name: "Profile" })).toHaveAttribute(
      "href",
      "/profile",
    );
    expect(
      screen.getByRole("region", { name: "Mobile App notifications" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Browser & PWA notifications" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "ntfy notifications" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Pushover notifications" }),
    ).toBeInTheDocument();
  });

  it("shows paused banner and disables test delivery when scanning is suspended", () => {
    renderNotifications({
      user: {
        id: "user-1",
        email: "camper@example.test",
        is_invited: true,
        is_admin: false,
        scanning_enabled: false,
        pushover_token: "saved-key",
        notification_providers: ["pushover"],
        notifications_configured: true,
        active_web_push_count: 0,
        notification_onboarding_completed: true,
        pushover_configured: true,
      },
    });
    expect(screen.getByText("Notifications paused")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    expect(
      screen.getByRole("button", { name: "Send test notification" }),
    ).toBeDisabled();
    expect(
      screen.getByText(
        /Test notifications are paused while automated scanning/i,
      ),
    ).toBeInTheDocument();
  });

  it("links back to Home and disables test alerts for uninvited users in invite-only mode", () => {
    renderNotifications({
      inviteOnly: true,
      isInvited: false,
      user: {
        id: "user-2",
        email: "waiting@example.test",
        is_invited: false,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: "saved-key",
        notification_providers: ["pushover"],
        notifications_configured: true,
        pushover_configured: true,
      },
    });
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute(
      "href",
      "/",
    );
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    expect(
      screen.getByRole("button", { name: "Send test notification" }),
    ).toBeDisabled();
  });
});
