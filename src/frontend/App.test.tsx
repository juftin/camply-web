import {
  render,
  screen,
  fireEvent,
  waitFor,
  act,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode } from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { Auth0Provider } from "@auth0/auth0-react";
import { AxiosError } from "axios";
import App from "./App";
import {
  fetchAuthConfig,
  getMe,
  submitAccessRequest,
  loginSession,
  logoutSession,
  listMySessions,
  revokeMySession,
  listScans,
  getScan,
} from "@/lib/api";
import type { AuthConfig } from "@/lib/api";
import { useScans, useScanDetail } from "@/hooks/useScans";

const auth0 = vi.hoisted(() => ({
  isAuthenticated: false,
  isLoading: false,
  user: undefined as { sub?: string } | undefined,
  error: undefined as Error | undefined,
  getAccessTokenSilently: vi.fn().mockResolvedValue("token"),
  loginWithRedirect: vi.fn(),
  logout: vi.fn(),
}));

vi.mock("@auth0/auth0-react", () => ({
  Auth0Provider: vi.fn(({ children }: { children: ReactNode }) => children),
  useAuth0: () => auth0,
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    fetchAuthConfig: vi.fn(),
    getMe: vi.fn(),
    updateMe: vi.fn(),
    sendTestNotification: vi.fn(),
    loginSession: vi.fn(),
    logoutSession: vi.fn(),
    listMySessions: vi.fn().mockResolvedValue({ items: [] }),
    revokeMySession: vi.fn().mockResolvedValue(undefined),
    listScans: vi.fn(),
    getScan: vi.fn(),
    submitAccessRequest: vi.fn(),
    setAccessTokenProvider: vi.fn(),
  };
});

// Keep authentication and scan queries real while mocking network requests.
vi.mock("@/pages/Dashboard", () => ({
  Dashboard: () => {
    useScans();
    return <div>Scan dashboard</div>;
  },
}));
vi.mock("@/pages/ScanDetail", () => ({
  ScanDetail: () => {
    useScanDetail("test");
    return <div>Scan detail</div>;
  },
}));
vi.mock("@/components/SearchBar", () => ({ SearchBar: () => null }));

const localConfig: AuthConfig = {
  auth_mode: "none",
  auth0_domain: null,
  auth0_client_id: null,
  auth0_audience: null,
  invite_only: false,
  auto_login: true,
  signup_enabled: false,
};
const auth0Config: AuthConfig = {
  ...localConfig,
  auto_login: false,
  auth_mode: "auth0",
  auth0_domain: "test.example.com",
  auth0_client_id: "test-client",
  auth0_audience: "https://api.example.com",
  signup_enabled: true,
};
const sessionConfig: AuthConfig = {
  ...localConfig,
  auth_mode: "session",
  auto_login: false,
};
const user = {
  id: "user",
  email: "user@example.com",
  is_invited: false,
  is_admin: false,
  scanning_enabled: true,
  pushover_token: null,
};

function appPath(path: string): string {
  return `${import.meta.env.BASE_URL.replace(/\/$/, "")}${path}`;
}

function renderApp(config: AuthConfig = localConfig, path = "/") {
  window.history.replaceState({}, "", appPath(path));
  vi.mocked(fetchAuthConfig).mockResolvedValue(config);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });

  return {
    ...render(
      <QueryClientProvider client={client}>
        <App />
      </QueryClientProvider>,
    ),
    client,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  sessionStorage.clear();
  auth0.isAuthenticated = false;
  auth0.isLoading = false;
  auth0.user = undefined;
  auth0.error = undefined;
  auth0.getAccessTokenSilently.mockResolvedValue("token");
  vi.mocked(getMe).mockRejectedValue(
    new AxiosError("Not signed in", "401", undefined, undefined, {
      status: 401,
      data: {},
      statusText: "Unauthorized",
      headers: {},
      config: {} as never,
    }),
  );
  vi.mocked(submitAccessRequest).mockResolvedValue({ message: "Received" });
  vi.mocked(loginSession).mockResolvedValue({ ...user, is_invited: true });
  vi.mocked(logoutSession).mockResolvedValue();
  vi.mocked(listScans).mockResolvedValue({ scans: [], total: 0 });
  vi.mocked(getScan).mockResolvedValue({ id: "test" } as never);
  window.scrollTo = vi.fn();
  window.HTMLElement.prototype.scrollIntoView = vi.fn();
});

describe("Community pages feature flag", () => {
  const enabled = import.meta.env.VITE_ENABLE_COMMUNITY_PAGES === "true";

  it(`${enabled ? "shows" : "hides"} Contribute and always shows Ethos in navigation`, async () => {
    renderApp();
    await screen.findByRole("link", { name: "Explore" });
    expect(screen.getByRole("link", { name: "Ethos" })).toHaveAttribute(
      "href",
      appPath("/ethos"),
    );
    const footer = within(screen.getByRole("navigation", { name: "Footer" }));
    expect(footer.getByRole("link", { name: "FAQ" })).toHaveAttribute(
      "href",
      appPath("/faq"),
    );
    expect(
      within(screen.getByRole("banner")).queryByRole("link", { name: "FAQ" }),
    ).not.toBeInTheDocument();
    expect(screen.queryAllByRole("link", { name: "Contribute" })).toHaveLength(
      enabled ? 1 : 0,
    );
    fireEvent.click(screen.getByRole("button", { name: "Toggle mobile menu" }));
    const drawer = within(
      screen.getByRole("navigation", { name: "Mobile navigation" }),
    );
    expect(drawer.getByRole("link", { name: "Ethos" })).toHaveAttribute(
      "href",
      appPath("/ethos"),
    );
    expect(drawer.queryByRole("link", { name: "FAQ" })).not.toBeInTheDocument();
    expect(drawer.queryAllByRole("link", { name: "Contribute" })).toHaveLength(
      enabled ? 1 : 0,
    );
  });

  it(`${enabled ? "serves" : "redirects"} direct visits to /contribute`, async () => {
    renderApp(localConfig, "/contribute");
    await screen.findByRole("link", { name: "Explore" });
    const heading = "Contribute to camply";
    if (enabled) {
      expect(
        await screen.findByRole("heading", { name: heading }),
      ).toBeVisible();
      expect(window.location.pathname).toBe(appPath("/contribute"));
    } else {
      await waitFor(() => expect(window.location.pathname).toBe(appPath("/")));
      expect(
        screen.queryByRole("heading", { name: heading }),
      ).not.toBeInTheDocument();
    }
  });

  it("keeps the Contact page focused on the form and contact methods", async () => {
    renderApp(localConfig, "/contact");
    await screen.findByRole("heading", { name: "Get in Touch" });
    const main = within(screen.getByRole("main"));
    expect(main.getByRole("button", { name: "Send message" })).toBeVisible();
    expect(main.getByRole("link", { name: "Send email" })).toBeVisible();
    expect(
      main.queryByRole("heading", { name: "Quick Links" }),
    ).not.toBeInTheDocument();
  });

  it(`${enabled ? "shows" : "hides"} the FAQ contribution link`, async () => {
    renderApp(localConfig, "/faq");
    fireEvent.click(
      await screen.findByRole("button", {
        name: "How can I contribute to camply?",
      }),
    );
    expect(
      screen.queryAllByRole("link", { name: "Contribute page" }),
    ).toHaveLength(enabled ? 1 : 0);
    expect(
      screen.getAllByRole("link", { name: "GitHub repository" }).length,
    ).toBeGreaterThan(0);
  });

  it.each([
    ["/ethos", "#ethos", "Making the Great Outdoors Accessible to All"],
    ["/faq", "#faq", "Frequently Asked Questions"],
  ])("opens %s from the prior guide link", async (path, hash, heading) => {
    renderApp(localConfig, `/how-it-works${hash}`);
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
      heading,
    );
    expect(window.location.pathname).toBe(appPath(path));
  });

  it("opens FAQ from the footer and Ethos from the header", async () => {
    renderApp(localConfig, "/how-it-works");
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "How camply works",
      }),
    ).toBeVisible();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const commonQuestions = within(
      screen.getByRole("region", { name: "Common Questions" }),
    );
    expect(
      commonQuestions.getByText("Do I book through camply?"),
    ).toBeVisible();
    expect(
      commonQuestions.getByRole("link", { name: "Providers" }),
    ).toHaveAttribute("href", appPath("/providers"));
    expect(
      screen.queryByRole("heading", { name: "Frequently Asked Questions" }),
    ).not.toBeInTheDocument();
    expect(
      within(screen.getByRole("main")).queryByRole("link", {
        name: "FAQ",
      }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      within(screen.getByRole("navigation", { name: "Footer" })).getByRole(
        "link",
        { name: "FAQ" },
      ),
    );
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Frequently Asked Questions",
      }),
    ).toBeVisible();
    expect(
      screen.getByText("Yes. Camply is free and open source."),
    ).not.toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect(
      screen.getByText("Yes. Camply is free and open source."),
    ).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Collapse all" }));
    expect(
      screen.getByText("Yes. Camply is free and open source."),
    ).not.toBeVisible();
    expect(window.location.pathname).toBe(appPath("/faq"));
    fireEvent.click(screen.getByRole("link", { name: "Ethos" }));
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
      "Making the Great Outdoors Accessible to All",
    );
    expect(screen.getByText("Always Free, Always Open")).toBeVisible();
    expect(screen.getByText("Continuous Improvement")).toBeVisible();
    expect(window.location.pathname).toBe(appPath("/ethos"));
  });

  it("opens the read-only Many Glacier example from How It Works while signed out", async () => {
    renderApp(auth0Config, "/how-it-works");
    expect(
      await screen.findByRole("heading", { name: "How camply works" }),
    ).toBeVisible();
    expect(screen.getByText(/this instance's schedule/)).toBeVisible();
    expect(
      screen.getByRole("heading", { name: "Set up alerts" }),
    ).toBeVisible();
    const guide = within(screen.getByRole("main"));
    expect(guide.getByRole("link", { name: "Explore" })).toHaveAttribute(
      "href",
      appPath("/search"),
    );
    expect(guide.getByRole("link", { name: "your profile" })).toHaveAttribute(
      "href",
      appPath("/profile"),
    );
    expect(
      screen.getByRole("link", { name: "Built in Public" }),
    ).toHaveAttribute("href", "https://github.com/juftin/camply-web");

    fireEvent.click(
      screen.getByRole("link", { name: /Many Glacier Campground/i }),
    );
    expect(
      await screen.findByRole("heading", { name: "Many Glacier Campground" }),
    ).toBeVisible();
    const results = within(
      screen.getByRole("region", { name: "Found campsites" }),
    );
    expect(
      results.getByRole("region", { name: "Availability calendar" }),
    ).toBeVisible();
    expect(results.getByText("Site 012")).toBeVisible();
    expect(
      results.queryByRole("link", { name: /provider/i }),
    ).not.toBeInTheDocument();
    const cardProvider = results.getByRole("button", {
      name: /view site 012 on provider website/i,
    });
    fireEvent.click(cardProvider);
    const preview = within(
      await screen.findByRole("dialog", { name: "Book with the provider" }),
    );
    expect(
      preview.getByText(/site 012 and its dates are sample data/i),
    ).toBeVisible();
    expect(
      preview.getByRole("link", { name: "Open Recreation.gov" }),
    ).toHaveAttribute(
      "href",
      "https://www.recreation.gov/camping/campgrounds/251869",
    );
    fireEvent.click(preview.getByRole("button", { name: "Close" }));
    expect(
      screen.queryByRole("dialog", { name: "Book with the provider" }),
    ).not.toBeInTheDocument();
    fireEvent.click(results.getByRole("button", { name: "Grid" }));
    fireEvent.click(
      results.getByRole("button", { name: /^Site 012, Fri, Aug 13/i }),
    );
    expect(
      results.getByRole("region", { name: "Selected stay details" }),
    ).toBeVisible();
    expect(
      results.queryByRole("link", { name: /provider/i }),
    ).not.toBeInTheDocument();
    const stay = within(
      results.getByRole("region", { name: "Selected stay details" }),
    );
    fireEvent.click(
      stay.getByRole("button", { name: /view site 012 on provider website/i }),
    );
    const gridPreview = within(
      await screen.findByRole("dialog", { name: "Book with the provider" }),
    );
    expect(
      gridPreview.getByRole("link", { name: "Open Recreation.gov" }),
    ).toHaveAttribute("target", "_blank");
    fireEvent.click(gridPreview.getByRole("button", { name: "Close" }));
    expect(
      screen.queryByRole("button", { name: /edit scan/i }),
    ).not.toBeInTheDocument();
    expect(getScan).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("link", { name: "Back to How It Works" }));
    expect(
      await screen.findByRole("heading", { name: "How camply works" }),
    ).toBeVisible();
    expect(window.location.hash).toBe("#example-scan");
    await waitFor(() =>
      expect(window.HTMLElement.prototype.scrollIntoView).toHaveBeenCalled(),
    );
  });
});

describe("Application authentication", () => {
  it("opens the notified scan when Auth0 completes while the router is mounted", async () => {
    const { client } = renderApp(auth0Config, "/auth");
    await screen.findByText("Sign in to your camply account");
    const calls = vi.mocked(Auth0Provider).mock.calls;
    const onRedirect = calls[calls.length - 1][0].onRedirectCallback!;
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    act(() => {
      auth0.isAuthenticated = true;
      client.setQueryData(["me"], { ...user, is_invited: true });
      onRedirect({ returnTo: appPath("/dashboard/scans/test#results") });
    });
    expect(
      await screen.findByText("Scan detail", {}, { timeout: 10000 }),
    ).toBeInTheDocument();
    expect(window.location.pathname + window.location.hash).toBe(
      appPath("/dashboard/scans/test#results"),
    );
  }, 15000);

  it("passes the notification destination through Auth0 login", async () => {
    const destination = "/dashboard/scans/test#results";
    renderApp(auth0Config, destination);
    await screen.findByText("Sign in to your camply account");
    fireEvent.click(
      screen
        .getAllByRole("button", { name: "Sign In" })
        .find((button) => button.classList.contains("w-full"))!,
    );
    expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
      appState: { returnTo: appPath(destination) },
      authorizationParams: { screen_hint: "login" },
    });
  });

  it("hides login and signup on desktop and mobile during local auto-login", async () => {
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    renderApp();
    await screen.findByRole("button", { name: "My Scans" });
    fireEvent.click(screen.getByRole("button", { name: "Toggle mobile menu" }));
    expect(
      screen.queryByRole("button", { name: "Sign In" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Sign Up" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    fireEvent.click(screen.getByRole("button", { name: "My Scans" }));
    await screen.findByText("Scan dashboard");
    expect(window.location.pathname).toBe(appPath("/dashboard"));
  });

  it("uses the application sign-in page without a Basic credential form", async () => {
    renderApp(auth0Config, "/auth");
    await screen.findByText("Sign in to your camply account");
    const button = screen
      .getAllByRole("button", { name: "Sign In" })
      .find((button) => button.classList.contains("w-full"))!;
    fireEvent.click(button);
    expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
      appState: { returnTo: appPath("/dashboard") },
      authorizationParams: { screen_hint: "login" },
    });
    expect(screen.queryByLabelText("Username")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });

  it("offers Auth0 signup and passes the API audience to the SDK", async () => {
    renderApp(auth0Config, "/auth?mode=signup");
    const button = await screen.findByRole("button", {
      name: "Create Account",
    });
    fireEvent.click(button);
    expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
      appState: { returnTo: appPath("/dashboard") },
      authorizationParams: { screen_hint: "signup" },
    });
    const calls = vi.mocked(Auth0Provider).mock.calls;
    const props = calls[calls.length - 1][0];
    expect(props).toMatchObject({
      cacheLocation: "memory",
      useRefreshTokens: true,
      useRefreshTokensFallback: true,
      authorizationParams: {
        audience: auth0Config.auth0_audience,
        redirect_uri: new URL(import.meta.env.BASE_URL, window.location.origin)
          .href,
      },
    });
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("surfaces Auth0 SDK errors cleanly without redirecting in a loop", async () => {
    auth0.error = Object.assign(new Error("Missing refresh token"), {
      error: "missing_refresh_token",
    });
    renderApp(auth0Config, "/dashboard");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      /session has expired\. please sign in again/i,
    );
    expect(window.location.pathname).toBe(appPath("/dashboard"));
    expect(screen.getByRole("link", { name: "Sign In" })).toHaveAttribute(
      "href",
      expect.stringContaining("/auth?returnTo="),
    );
    expect(auth0.loginWithRedirect).not.toHaveBeenCalled();
  });

  it("auto-login redirects away from signup and hides login controls", async () => {
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    renderApp({ ...localConfig, auto_login: true }, "/auth?mode=signup");
    await screen.findByText("Scan dashboard");
    expect(window.location.pathname).toBe(appPath("/dashboard"));
    expect(
      screen.queryByRole("button", { name: "Sign In" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Sign Up" }),
    ).not.toBeInTheDocument();
  });

  it("keeps the homepage copy and leaves account and help navigation in the header", async () => {
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    renderApp({ ...localConfig, auto_login: true });
    expect(
      await screen.findByRole("heading", {
        name: "Find Campsites at Sold-Out Campgrounds",
      }),
    ).toBeVisible();
    expect(
      screen.getByText(
        "Never miss out on your dream camping spot again. camply monitors availability and alerts you when cancellations open up at popular campgrounds.",
      ),
    ).toBeVisible();
    expect(screen.queryByText("Example opening alert")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How It Works" })).toHaveAttribute(
      "href",
      appPath("/how-it-works"),
    );
    expect(
      await screen.findByRole("button", { name: "My Scans" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "How camply works" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Open My Scans" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/Christopher Michel/)).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "National parks" }),
    ).toHaveAttribute("href", appPath("/search?q=National+Park"));
    expect(screen.getByRole("link", { name: "State parks" })).toHaveAttribute(
      "href",
      appPath("/search?q=State+Park"),
    );
    expect(
      screen.getByRole("link", { name: "All campgrounds" }),
    ).toHaveAttribute("href", appPath("/search"));
    expect(
      screen.getByRole("heading", { name: "Why Choose camply?" }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", {
        name: "Ready to Find Your Perfect Campsite?",
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Search campgrounds" }),
    ).toHaveAttribute("href", appPath("/search"));
  });

  it.each(["/dashboard", "/dashboard/scans/test"])(
    "gates uninvited users at %s",
    async (path) => {
      auth0.isAuthenticated = true;
      vi.mocked(getMe).mockResolvedValue(user);
      renderApp({ ...auth0Config, invite_only: true }, path);
      await screen.findByText("Invitation Required");
      expect(screen.queryByText("Scan dashboard")).not.toBeInTheDocument();
      expect(screen.queryByText("Scan detail")).not.toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Request Access" }));
      await waitFor(() =>
        expect(submitAccessRequest).toHaveBeenCalledWith({
          email: user.email,
          name: null,
        }),
      );
    },
  );

  it("allows uninvited users when invite-only access is off", async () => {
    auth0.isAuthenticated = true;
    vi.mocked(getMe).mockResolvedValue(user);
    renderApp(auth0Config, "/dashboard");
    await screen.findByText("Scan dashboard");
    expect(screen.queryByText("Invitation Required")).not.toBeInTheDocument();
  });

  it("allows invited users when invite-only access is on", async () => {
    auth0.isAuthenticated = true;
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    renderApp({ ...auth0Config, invite_only: true }, "/dashboard");
    await screen.findByText("Scan dashboard");
  });

  it("redirects signed-out protected-route visitors to sign-in", async () => {
    renderApp(auth0Config, "/dashboard");
    await screen.findByText("Sign in to your camply account");
    expect(window.location.pathname).toBe(appPath("/auth"));
  });

  it("does not fall back to Basic login when config loading fails", async () => {
    vi.mocked(fetchAuthConfig).mockRejectedValueOnce(new Error("Offline"));
    renderApp();
    await screen.findByRole("alert");
    expect(
      screen.queryByRole("button", { name: "Sign In" }),
    ).not.toBeInTheDocument();
  });

  it("rejects incomplete Auth0 config instead of showing Basic login", async () => {
    renderApp({ ...auth0Config, auth0_audience: null });
    await screen.findByRole("alert");
    expect(Auth0Provider).not.toHaveBeenCalled();
    expect(
      screen.queryByRole("button", { name: "Sign In" }),
    ).not.toBeInTheDocument();
  });
});

it("rejects legacy Basic config instead of enabling a credential form", async () => {
  renderApp({ ...localConfig, auth_mode: "basic" as never });
  await screen.findByRole("alert");
  expect(screen.queryByLabelText("Username")).not.toBeInTheDocument();
  expect(Auth0Provider).not.toHaveBeenCalled();
});

it("logs in through the password form without showing signup", async () => {
  renderApp(sessionConfig, "/auth?mode=signup");
  fireEvent.change(await screen.findByLabelText("Username"), {
    target: { value: "test-admin" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "synthetic-test-password" },
  });
  expect(
    screen.queryByRole("button", { name: "Sign Up" }),
  ).not.toBeInTheDocument();
  fireEvent.click(
    screen
      .getAllByRole("button", { name: "Sign In" })
      .find((button) => button.getAttribute("type") === "submit")!,
  );
  await screen.findByText("Scan dashboard");
  expect(loginSession).toHaveBeenCalledWith(
    "test-admin",
    "synthetic-test-password",
  );
  expect(Auth0Provider).not.toHaveBeenCalled();
});

it("preserves a cookie session on refresh without retained credentials", async () => {
  vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
  renderApp(sessionConfig, "/dashboard");
  await screen.findByText("Scan dashboard");
  expect(loginSession).not.toHaveBeenCalled();
});

it.each(["/dashboard", "/dashboard/scans/test#results"])(
  "returns to sign-in and clears scan data when the session fails at %s",
  async (path) => {
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    const fetchScan = path === "/dashboard" ? listScans : getScan;
    vi.mocked(fetchScan).mockRejectedValue(
      new AxiosError("Session expired", "401", undefined, undefined, {
        status: 401,
        data: {},
        statusText: "Unauthorized",
        headers: {},
        config: {} as never,
      }),
    );
    const { client } = renderApp(sessionConfig, path);
    client.setQueryData(["scans", "detail", "cached-scan"], {
      id: "cached-scan",
    });

    await screen.findByLabelText("Username");
    expect(window.location.pathname).toBe(appPath("/auth"));
    expect(client.getQueryData(["me"])).toBeNull();
    expect(client.getQueryCache().findAll({ queryKey: ["scans"] })).toEqual([]);
    expect(fetchScan).toHaveBeenCalledTimes(1);
    expect(logoutSession).not.toHaveBeenCalled();

    vi.mocked(listScans).mockResolvedValue({ scans: [], total: 0 });
    vi.mocked(getScan).mockResolvedValue({ id: "test" } as never);
    fireEvent.change(screen.getByLabelText("Username"), {
      target: { value: "test-admin" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "synthetic-test-password" },
    });
    fireEvent.click(
      screen
        .getAllByRole("button", { name: "Sign In" })
        .find((button) => button.getAttribute("type") === "submit")!,
    );
    await screen.findByText(
      path === "/dashboard" ? "Scan dashboard" : "Scan detail",
    );
    await waitFor(() =>
      expect(window.location.pathname + window.location.hash).toBe(
        appPath(path),
      ),
    );
    await waitFor(() =>
      expect(
        client.getQueryData(
          path === "/dashboard"
            ? ["scans", "list", undefined]
            : ["scans", "detail", "test"],
        ),
      ).toEqual(
        path === "/dashboard" ? { scans: [], total: 0 } : { id: "test" },
      ),
    );
    expect(
      client.getQueryData(["scans", "detail", "cached-scan"]),
    ).toBeUndefined();
  },
);

it.each([403, 500])(
  "keeps the session after a scan HTTP %s",
  async (status) => {
    vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
    vi.mocked(listScans).mockRejectedValue(
      new AxiosError("Scan failed", "ERR_BAD_REQUEST", undefined, undefined, {
        status,
        data: {},
        statusText: "Scan failed",
        headers: {},
        config: {} as never,
      }),
    );
    const { client } = renderApp(sessionConfig, "/dashboard");

    await screen.findByText("Scan dashboard");
    await waitFor(() =>
      expect(client.getQueryState(["scans", "list", undefined])?.status).toBe(
        "error",
      ),
    );
    expect(client.getQueryData(["me"])).toMatchObject({ id: user.id });
    expect(window.location.pathname).toBe(appPath("/dashboard"));
  },
);

it("routes password-session visitors to sign-in and hides mobile signup", async () => {
  renderApp(sessionConfig, "/dashboard");
  await screen.findByLabelText("Username");
  fireEvent.click(screen.getByRole("button", { name: "Toggle mobile menu" }));
  expect(
    screen.queryByRole("button", { name: "Sign Up" }),
  ).not.toBeInTheDocument();
});

it("clears a password session when signing out from the profile", async () => {
  vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
  renderApp(sessionConfig, "/profile");
  const button = await screen.findByRole("button", { name: "Sign Out" });
  vi.mocked(getMe).mockRejectedValue(
    new AxiosError("Signed out", "401", undefined, undefined, {
      status: 401,
      data: {},
      statusText: "Unauthorized",
      headers: {},
      config: {} as never,
    }),
  );
  fireEvent.click(button);
  await waitFor(() => expect(logoutSession).toHaveBeenCalled());
  await screen.findByRole("button", { name: "Sign In" });
});

it("transitions cleanly to /auth when revoking the current session from the profile", async () => {
  vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
  vi.mocked(listMySessions).mockResolvedValue({
    items: [
      {
        id: "sess-current",
        user_agent: "Mozilla/5.0 (Macintosh; Intel Mac OS X) Chrome/130.0.0.0",
        ip_address: "198.51.100.1",
        created_at: "2026-11-15T10:00:00Z",
        expires_at: "2026-11-22T10:00:00Z",
        is_current: true,
      },
    ],
  });
  vi.mocked(revokeMySession).mockResolvedValue(undefined);

  renderApp(sessionConfig, "/profile");

  const revokeButton = await screen.findByRole("button", { name: "Revoke" });
  vi.mocked(getMe).mockRejectedValue(
    new AxiosError("Session revoked", "401", undefined, undefined, {
      status: 401,
      data: {},
      statusText: "Unauthorized",
      headers: {},
      config: {} as never,
    }),
  );
  fireEvent.click(revokeButton);

  await waitFor(() =>
    expect(revokeMySession).toHaveBeenCalledWith("sess-current"),
  );
  await screen.findByLabelText("Username");
  expect(logoutSession).not.toHaveBeenCalled();
  await waitFor(() => expect(window.location.pathname).toBe(appPath("/auth")));
});
