import { render, screen } from "@testing-library/react";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { AuthState } from "@/hooks/useAuth";
import { ProtectedRoute } from "./ProtectedRoute";

let mockAuthState: Partial<AuthState>;

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuthState,
}));

function OnboardingDestination() {
  const location = useLocation();
  return (
    <div data-testid="onboarding">{`${location.pathname}${location.search}`}</div>
  );
}

function renderProtectedRoute(
  requireInvite = false,
  {
    skipOnboarding = false,
    initialEntry = "/dashboard",
  }: { skipOnboarding?: boolean; initialEntry?: string } = {},
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute
                requireInvite={requireInvite}
                skipOnboarding={skipOnboarding}
              >
                <div data-testid="protected-content">Protected Content</div>
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/scans/:scanId"
            element={
              <ProtectedRoute
                requireInvite={requireInvite}
                skipOnboarding={skipOnboarding}
              >
                <div data-testid="protected-content">Scan Content</div>
              </ProtectedRoute>
            }
          />
          <Route
            path="/onboarding/notifications"
            element={<OnboardingDestination />}
          />
          <Route path="/auth" element={<div>Auth Page</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("ProtectedRoute", () => {
  it("renders loading state when auth is not ready", () => {
    mockAuthState = {
      isLoading: true,
      isReady: false,
      user: null,
      error: null,
    };
    renderProtectedRoute();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Loading your account…",
    );
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();
  });

  it("renders error state when auth has an error", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      user: null,
      error: "Authentication failed",
    };
    renderProtectedRoute();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Authentication failed",
    );
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();
  });

  it("redirects to /auth when user is not authenticated", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      user: null,
      error: null,
    };
    renderProtectedRoute();
    expect(screen.getByText("Auth Page")).toBeInTheDocument();
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();
  });

  it("renders change password required when must_change_password is true", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      user: {
        id: "user-1",
        email: "user@example.com",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        must_change_password: true,
      },
      error: null,
    };
    renderProtectedRoute();
    expect(screen.getByText("Password Change Required")).toBeInTheDocument();
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();
  });

  it("renders children when authenticated and no password change is required", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      user: {
        id: "user-1",
        email: "user@example.com",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        must_change_password: false,
      },
      error: null,
    };
    renderProtectedRoute();
    expect(screen.getByTestId("protected-content")).toBeInTheDocument();
  });

  it("redirects eligible new accounts to onboarding while preserving returnTo", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      autoLogin: false,
      inviteOnly: false,
      isInvited: true,
      user: {
        id: "user-new",
        email: "new@example.com",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notification_onboarding_completed: false,
        notifications_configured: false,
      },
      error: null,
    };
    renderProtectedRoute(true, {
      initialEntry: "/dashboard/scans/abc?tab=grid",
    });
    expect(screen.getByTestId("onboarding")).toHaveTextContent(
      "/onboarding/notifications?returnTo=%2Fdashboard%2Fscans%2Fabc%3Ftab%3Dgrid",
    );
  });

  it("skips onboarding redirect in autoLogin, skipOnboarding, or completed/configured states", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      autoLogin: true,
      inviteOnly: false,
      isInvited: true,
      user: {
        id: "user-local",
        email: "local@example.com",
        is_invited: true,
        is_admin: true,
        scanning_enabled: true,
        pushover_token: null,
        notification_onboarding_completed: false,
        notifications_configured: false,
      },
      error: null,
    };
    renderProtectedRoute(true);
    expect(screen.getByTestId("protected-content")).toBeInTheDocument();

    mockAuthState.autoLogin = false;
    renderProtectedRoute(true, { skipOnboarding: true });
    expect(screen.getAllByTestId("protected-content")).toHaveLength(2);
  });

  it("runs forced password change and invite-only gate before notification onboarding", () => {
    mockAuthState = {
      isLoading: false,
      isReady: true,
      autoLogin: false,
      inviteOnly: true,
      isInvited: false,
      user: {
        id: "user-gated",
        email: "gated@example.com",
        is_invited: false,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        must_change_password: true,
        notification_onboarding_completed: false,
        notifications_configured: false,
      },
      error: null,
    };
    renderProtectedRoute(true);
    expect(screen.getByText("Password Change Required")).toBeInTheDocument();
    expect(screen.queryByTestId("onboarding")).not.toBeInTheDocument();

    mockAuthState.user = {
      ...mockAuthState.user!,
      must_change_password: false,
    };
    renderProtectedRoute(true);
    expect(screen.getByText("Invitation Required")).toBeInTheDocument();
    expect(screen.queryByTestId("onboarding")).not.toBeInTheDocument();
  });
});
