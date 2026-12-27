import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Header } from "@/components/Header";
import type { AuthState } from "@/hooks/useAuth";

let mockAuthState: AuthState;

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuthState,
}));

function LocationDisplay() {
  const location = useLocation();
  return (
    <div data-testid="location">{`${location.pathname}${location.search}`}</div>
  );
}

function renderHeader(initialEntry = "/", showLogo = true) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Header showLogo={showLogo} />
      <Routes>
        <Route path="*" element={<LocationDisplay />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Header", () => {
  const scrollToMock = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    window.scrollTo = scrollToMock;
    mockAuthState = {
      user: null,
      isLoading: false,
      error: null,
      isInvited: true,
      isAdmin: false,
      isScanningEnabled: true,
      isReady: true,
      refresh: vi.fn(),
      updatePushoverToken: vi.fn(),
      signOut: vi.fn(),
      deleteAccount: vi.fn(),
      login: vi.fn(),
      authMode: "auth0",
      inviteOnly: false,
      autoLogin: false,
      signupEnabled: true,
      accountDeletionEnabled: true,
      auth0IdentityDeletionEnabled: false,
      accountPath: "/profile",
    };
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("triggers Auth0 login and signup directly without navigating to /auth", async () => {
    const user = userEvent.setup();
    renderHeader("/search");

    await user.click(screen.getByRole("button", { name: "Sign Up" }));
    expect(mockAuthState.login).toHaveBeenCalledWith("signup");
    expect(screen.getByTestId("location")).toHaveTextContent("/search");

    await user.click(screen.getByRole("button", { name: "Sign In" }));
    expect(mockAuthState.login).toHaveBeenCalledWith("login");
    expect(screen.getByTestId("location")).toHaveTextContent("/search");
  });

  it("navigates to /auth in session mode while preserving existing /auth query params", async () => {
    const user = userEvent.setup();
    mockAuthState = {
      ...mockAuthState,
      authMode: "session",
      signupEnabled: false,
    };
    renderHeader("/search");

    await user.click(screen.getByRole("button", { name: "Sign In" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/auth");

    const view2 = renderHeader("/auth?returnTo=%2Fdashboard&mode=signup");
    await user.click(
      within(view2.container).getByRole("button", { name: "Sign In" }),
    );
    expect(within(view2.container).getByTestId("location")).toHaveTextContent(
      "/auth?returnTo=%2Fdashboard",
    );
  });

  it("hides Sign Up when signupEnabled is false and hides all auth buttons under autoLogin", () => {
    mockAuthState = { ...mockAuthState, signupEnabled: false };
    const { rerender } = render(
      <MemoryRouter>
        <Header />
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "Sign In" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Sign Up" }),
    ).not.toBeInTheDocument();

    mockAuthState = { ...mockAuthState, autoLogin: true };
    rerender(
      <MemoryRouter>
        <Header />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("button", { name: "Sign In" }),
    ).not.toBeInTheDocument();
  });

  it("renders Dashboard/Profile for signed-in users and Admin button only for admins", async () => {
    const user = userEvent.setup();
    mockAuthState = {
      ...mockAuthState,
      isAdmin: true,
      user: {
        id: "admin-1",
        email: "admin@example.test",
        is_invited: true,
        is_admin: true,
        scanning_enabled: true,
        pushover_token: null,
      },
    };
    renderHeader("/");

    await user.click(screen.getByRole("button", { name: "Admin" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/admin");

    await user.click(screen.getByRole("button", { name: "My Scans" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/dashboard");

    await user.click(screen.getByRole("button", { name: "Notifications" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/notifications");

    await user.click(screen.getByRole("button", { name: "Profile" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/profile");

    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(mockAuthState.signOut).toHaveBeenCalledOnce();
    expect(screen.getByTestId("location")).toHaveTextContent("/");
  });

  it("hides Sign out in autoLogin mode and keeps the menu open on sign-out failure", async () => {
    const user = userEvent.setup();
    const signedInUser = {
      id: "user-1",
      email: "user@example.test",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: null,
    };
    mockAuthState = { ...mockAuthState, autoLogin: true, user: signedInUser };
    const { rerender } = render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <Header />
        <Routes>
          <Route path="*" element={<LocationDisplay />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("button", { name: "Sign out" }),
    ).not.toBeInTheDocument();

    mockAuthState = {
      ...mockAuthState,
      autoLogin: false,
      user: signedInUser,
      signOut: vi.fn().mockRejectedValueOnce(new Error("boom")),
    };
    rerender(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <Header />
        <Routes>
          <Route path="*" element={<LocationDisplay />} />
        </Routes>
      </MemoryRouter>,
    );
    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    const mobileNav = screen.getByRole("navigation", {
      name: "Mobile navigation",
    });
    await user.click(
      within(mobileNav).getByRole("button", { name: "Sign out" }),
    );
    expect(mockAuthState.signOut).toHaveBeenCalledOnce();
    expect(screen.getByTestId("location")).toHaveTextContent("/dashboard");
    expect(within(mobileNav).getByRole("alert")).toHaveTextContent(
      "Couldn’t sign out. Try again.",
    );
  });

  it("shows an indicator dot on Notifications when an eligible user is unconfigured", () => {
    mockAuthState = {
      ...mockAuthState,
      inviteOnly: false,
      isInvited: true,
      user: {
        id: "unconf-1",
        email: "unconf@example.test",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notifications_configured: false,
      },
    };
    renderHeader("/");
    const bellBtn = screen.getByRole("button", { name: "Notifications" });
    expect(bellBtn.querySelector(".bg-brand")).toBeInTheDocument();
  });

  it("opens mobile sheet navigation, executes mobile actions, and closes on desktop breakpoint change", async () => {
    const user = userEvent.setup();
    let mediaChangeListener: ((e: MediaQueryListEvent) => void) | null = null;
    const originalMatchMedia = window.matchMedia;
    window.matchMedia = vi.fn((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(
        (event: string, fn: (e: MediaQueryListEvent) => void) => {
          if (query.includes("768px") && event === "change") {
            mediaChangeListener = fn;
          }
        },
      ),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia;

    try {
      mockAuthState = {
        ...mockAuthState,
        isAdmin: true,
        user: {
          id: "admin-2",
          email: "admin2@example.test",
          is_invited: true,
          is_admin: true,
          scanning_enabled: true,
          pushover_token: null,
        },
      };
      renderHeader("/", false);

      // Open mobile menu
      await user.click(
        screen.getByRole("button", { name: "Toggle mobile menu" }),
      );
      const mobileNav = screen.getByRole("navigation", {
        name: "Mobile navigation",
      });
      expect(mobileNav).toBeVisible();

      // Clicking mobile Admin navigates and closes menu
      await user.click(
        within(mobileNav).getByRole("button", { name: "Admin" }),
      );
      expect(screen.getByTestId("location")).toHaveTextContent("/admin");

      // Reopen and resize to desktop -> menu closes automatically
      await user.click(
        screen.getByRole("button", { name: "Toggle mobile menu" }),
      );
      expect(
        screen.getByRole("navigation", { name: "Mobile navigation" }),
      ).toBeVisible();
      act(() => {
        mediaChangeListener?.({ matches: true } as MediaQueryListEvent);
      });
      expect(
        screen.queryByRole("navigation", { name: "Mobile navigation" }),
      ).not.toBeInTheDocument();

      // Reopen mobile menu and click My Scans and Profile actions
      await user.click(
        screen.getByRole("button", { name: "Toggle mobile menu" }),
      );
      await user.click(
        within(
          screen.getByRole("navigation", { name: "Mobile navigation" }),
        ).getByRole("button", { name: "My Scans" }),
      );
      expect(screen.getByTestId("location")).toHaveTextContent("/dashboard");

      await user.click(
        screen.getByRole("button", { name: "Toggle mobile menu" }),
      );
      await user.click(
        within(
          screen.getByRole("navigation", { name: "Mobile navigation" }),
        ).getByRole("button", { name: "Notifications" }),
      );
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/notifications",
      );

      await user.click(
        screen.getByRole("button", { name: "Toggle mobile menu" }),
      );
      await user.click(
        within(
          screen.getByRole("navigation", { name: "Mobile navigation" }),
        ).getByRole("button", { name: "Profile" }),
      );
      expect(screen.getByTestId("location")).toHaveTextContent("/profile");
    } finally {
      window.matchMedia = originalMatchMedia;
    }
  });

  it("triggers Auth0 login and signup directly from mobile menu buttons when unauthenticated", async () => {
    const user = userEvent.setup();
    renderHeader("/");

    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    await user.click(
      within(
        screen.getByRole("navigation", { name: "Mobile navigation" }),
      ).getByRole("button", { name: "Sign Up" }),
    );
    expect(mockAuthState.login).toHaveBeenCalledWith("signup");
    expect(screen.getByTestId("location")).toHaveTextContent("/");

    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    await user.click(
      within(
        screen.getByRole("navigation", { name: "Mobile navigation" }),
      ).getByRole("button", { name: "Sign In" }),
    );
    expect(mockAuthState.login).toHaveBeenCalledWith("login");
    expect(screen.getByTestId("location")).toHaveTextContent("/");
  });

  it("opens the in-app session sign-in options from the mobile menu", async () => {
    const user = userEvent.setup();
    const mobileServerModule = await import("@/lib/mobile-server");
    const mobileAuthModule = await import("@/lib/mobile-auth");
    vi.spyOn(mobileServerModule, "getMobileServer").mockReturnValue({
      url: "https://camply.rocks/",
      auth0ClientId: "",
    });
    const startLoginSpy = vi
      .spyOn(mobileAuthModule, "startMobileSessionLogin")
      .mockResolvedValue(undefined);
    mockAuthState.authMode = "session";
    mockAuthState.signupEnabled = false;

    renderHeader("/");

    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    await user.click(
      within(
        screen.getByRole("navigation", { name: "Mobile navigation" }),
      ).getByRole("button", { name: "Sign In" }),
    );

    expect(startLoginSpy).not.toHaveBeenCalled();
    expect(screen.getByTestId("location")).toHaveTextContent("/auth");
  });

  it("opens the Auth0 sign-in choices and launches sign-up directly in the native app", async () => {
    const user = userEvent.setup();
    const mobileServerModule = await import("@/lib/mobile-server");
    vi.spyOn(mobileServerModule, "getMobileServer").mockReturnValue({
      url: "https://camply.rocks/",
      auth0ClientId: "native-client",
    });
    mockAuthState.authMode = "auth0";
    mockAuthState.signupEnabled = true;

    renderHeader("/");

    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    await user.click(
      within(
        screen.getByRole("navigation", { name: "Mobile navigation" }),
      ).getByRole("button", { name: "Sign In" }),
    );
    expect(mockAuthState.login).not.toHaveBeenCalled();
    expect(screen.getByTestId("location")).toHaveTextContent("/auth");

    await user.click(
      screen.getByRole("button", { name: "Toggle mobile menu" }),
    );
    await user.click(
      within(
        screen.getByRole("navigation", { name: "Mobile navigation" }),
      ).getByRole("button", { name: "Sign Up" }),
    );
    expect(mockAuthState.login).toHaveBeenCalledWith("signup");
    expect(screen.getByTestId("location")).toHaveTextContent("/auth");
  });

  it("scrolls to hash targets respecting prefers-reduced-motion", () => {
    vi.useFakeTimers();
    const target = document.createElement("div");
    target.id = "example-scan";
    const scrollIntoView = vi.fn();
    target.scrollIntoView = scrollIntoView;
    document.body.appendChild(target);

    const originalMatchMedia = window.matchMedia;
    window.matchMedia = vi.fn(() => ({
      matches: true,
      media: "(prefers-reduced-motion: reduce)",
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia;

    try {
      renderHeader("/how-it-works#example-scan");
      act(() => {
        vi.advanceTimersByTime(120);
      });
      expect(scrollIntoView).toHaveBeenCalledWith({ behavior: "instant" });
    } finally {
      target.remove();
      window.matchMedia = originalMatchMedia;
      vi.useRealTimers();
    }
  });
});
