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
import { App as NativeApp, type URLOpenListenerEvent } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { Capacitor } from "@capacitor/core";
import { AxiosError } from "axios";
import App from "./App";
import {
  fetchAuthConfig,
  getMe,
  submitAccessRequest,
  loginSession,
  approveNativeLogin,
  exchangeNativeLoginCode,
  logoutSession,
  listMySessions,
  revokeMySession,
  listScans,
  getScan,
  getCampground,
  getRecreationArea,
  getCampgrounds,
  searchExplore,
  searchMapSummary,
  searchMap,
  getProvider,
  listProviders,
  changePassword,
} from "@/lib/api";
import type { AuthConfig } from "@/lib/api";
import type { GeoBounds, MapCamera, MapPin } from "@/lib/maps";
import { useScans, useScanDetail } from "@/hooks/useScans";
import { auth0BrowserOptions, mobileAuthCallback } from "@/lib/mobile-auth";
import { loadMobileServer, saveMobileServer } from "@/lib/mobile-server";

const auth0 = vi.hoisted(() => ({
  isAuthenticated: false,
  isLoading: false,
  user: undefined as { sub?: string } | undefined,
  error: undefined as Error | undefined,
  getAccessTokenSilently: vi.fn().mockResolvedValue("token"),
  loginWithRedirect: vi.fn(),
  logout: vi.fn(),
  handleRedirectCallback: vi.fn(),
}));

vi.mock("@capacitor/app", () => ({
  App: { addListener: vi.fn(), getLaunchUrl: vi.fn() },
}));
vi.mock("@capacitor/browser", () => ({
  Browser: { open: vi.fn(), close: vi.fn() },
}));
vi.mock("@capacitor/core", () => ({
  Capacitor: { isNativePlatform: vi.fn(() => false) },
}));
vi.mock("@capacitor/preferences", () => ({
  Preferences: {
    get: async ({ key }: { key: string }) => ({
      value: localStorage.getItem(`test-preference:${key}`),
    }),
    set: async ({ key, value }: { key: string; value: string }) =>
      localStorage.setItem(`test-preference:${key}`, value),
  },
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
    approveNativeLogin: vi.fn(),
    exchangeNativeLoginCode: vi.fn(),
    logoutSession: vi.fn(),
    listMySessions: vi.fn().mockResolvedValue({ items: [] }),
    revokeMySession: vi.fn().mockResolvedValue(undefined),
    listScans: vi.fn(),
    getScan: vi.fn(),
    getCampground: vi.fn(),
    getRecreationArea: vi.fn(),
    getCampgrounds: vi.fn(),
    searchExplore: vi.fn(),
    searchMapSummary: vi.fn(),
    searchMap: vi.fn(),
    getProvider: vi.fn(),
    listProviders: vi.fn(),
    changePassword: vi.fn(),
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
vi.mock("@/components/MapComponent", () => ({
  MapComponent: ({
    pins = [],
    onMove,
  }: {
    pins?: MapPin[];
    onMove?: (bounds: GeoBounds, camera: MapCamera, initial?: boolean) => void;
  }) => (
    <>
      <button
        onClick={() =>
          onMove?.(
            { west: -106, east: -104, south: 34, north: 36 },
            { lat: 35, lng: -105, zoom: 9 },
            true,
          )
        }
      >
        Load map pins
      </button>
      {pins.map((pin) => (
        <button key={pin.id} onClick={pin.onSelect}>
          Pin for {pin.label}
        </button>
      ))}
    </>
  ),
}));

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

beforeEach(async () => {
  vi.clearAllMocks();
  localStorage.clear();
  sessionStorage.clear();
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
  await loadMobileServer();
  vi.mocked(NativeApp.addListener).mockResolvedValue({
    remove: vi.fn().mockResolvedValue(undefined),
  });
  vi.mocked(NativeApp.getLaunchUrl).mockResolvedValue(undefined);
  vi.mocked(Browser.open).mockResolvedValue(undefined);
  vi.mocked(Browser.close).mockResolvedValue(undefined);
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
    vi.mocked(getMe).mockResolvedValue(user);
    renderApp(localConfig, "/contact");
    await screen.findByRole("heading", { name: "Get in Touch" });
    const main = within(screen.getByRole("main"));
    expect(
      await main.findByRole("button", { name: "Send message" }),
    ).toBeVisible();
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

  it("uses the deployment base for the web Auth0 callback and app links", async () => {
    renderApp(auth0Config, "/how-it-works");

    expect(
      await screen.findByRole("heading", { name: "How camply works" }),
    ).toBeVisible();
    expect(vi.mocked(Auth0Provider).mock.lastCall?.[0]).toEqual(
      expect.objectContaining({
        authorizationParams: expect.objectContaining({
          redirect_uri: new URL(
            import.meta.env.BASE_URL,
            window.location.origin,
          ).href,
        }),
      }),
    );
    expect(
      within(screen.getByRole("main")).getByRole("link", { name: "Explore" }),
    ).toHaveAttribute("href", appPath("/search"));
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
    expect(
      guide.getByRole("link", { name: "Notification Settings" }),
    ).toHaveAttribute("href", appPath("/notifications"));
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
  it.each([
    ["the mobile client is missing", {}],
    [
      "the configured callback cannot return to the app",
      {
        auth0_mobile_client_id: "hosted-mobile-client",
        auth0_mobile_callback_url: "https://unsupported.example/auth/callback",
      },
    ],
  ])(
    "offers browser sign-in in the hosted shell when %s",
    async (_, config) => {
      const channel = new EventTarget();
      const postMessage = vi.fn((message: string) => {
        const { requestId } = JSON.parse(message);
        channel.dispatchEvent(
          new MessageEvent("message", {
            data: JSON.stringify({ requestId, result: { opened: true } }),
          }),
        );
      });
      vi.stubGlobal("camplyNativeDocument", "active-document");
      vi.stubGlobal("camplyAuth0", Object.assign(channel, { postMessage }));
      try {
        renderApp({ ...auth0Config, ...config }, "/auth");
        fireEvent.click(
          await screen.findByRole("button", {
            name: "Open browser to sign in",
          }),
        );
        await waitFor(() => expect(postMessage).toHaveBeenCalledOnce());
        expect(JSON.parse(postMessage.mock.calls[0][0])).toMatchObject({
          operation: "openBrowserSignIn",
          documentId: "active-document",
          payload: {},
        });
        expect(Auth0Provider).not.toHaveBeenCalled();
      } finally {
        vi.unstubAllGlobals();
      }
    },
  );

  it.each([
    [null, mobileAuthCallback],
    [
      "https://camply.rocks/auth/callback",
      "https://camply.rocks/auth/callback",
    ],
  ])(
    "completes a hosted-shell Auth0 callback once with deployment callback %s",
    async (configured, redirect) => {
      const channel = new EventTarget();
      const postMessage = vi.fn((message: string) => {
        const { requestId } = JSON.parse(message);
        channel.dispatchEvent(
          new MessageEvent("message", {
            data: JSON.stringify({ requestId, result: { opened: true } }),
          }),
        );
      });
      vi.stubGlobal("camplyNativeDocument", "active-document");
      vi.stubGlobal("camplyAuth0", Object.assign(channel, { postMessage }));
      auth0.handleRedirectCallback.mockResolvedValue({});

      try {
        const { unmount } = renderApp(
          {
            ...auth0Config,
            auth0_mobile_client_id: "hosted-mobile-client",
            auth0_mobile_callback_url: configured,
          },
          "/auth",
        );
        await screen.findByText(
          "Continue in your browser, then return to the app.",
        );
        expect(Auth0Provider).toHaveBeenLastCalledWith(
          expect.objectContaining({
            clientId: "hosted-mobile-client",
            skipRedirectCallback: true,
            authorizationParams: expect.objectContaining({
              redirect_uri: redirect,
            }),
          }),
          undefined,
        );
        expect(auth0.loginWithRedirect).not.toHaveBeenCalled();
        await auth0BrowserOptions().openUrl?.(
          "https://test.example.com/authorize?state=active-sign-in-state",
        );
        expect(postMessage).toHaveBeenCalledOnce();
        expect(Browser.open).not.toHaveBeenCalled();

        const callback = `${redirect}?code=synthetic-code&state=active-sign-in-state`;
        await act(async () => {
          for (const detail of [
            callback.replace("active-sign-in-state", "old-state"),
            callback.replace("/callback?", "/other?"),
            callback,
            callback,
          ]) {
            window.dispatchEvent(
              new CustomEvent("camply-auth0-callback", { detail }),
            );
          }
        });
        expect(auth0.handleRedirectCallback).toHaveBeenCalledExactlyOnceWith(
          callback,
        );
        expect(Browser.close).not.toHaveBeenCalled();
        unmount();
      } finally {
        vi.unstubAllGlobals();
      }
    },
  );

  it("uses the native Auth0 client and accepts only the current sign-in callback", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await loadMobileServer();
    vi.stubEnv("VITE_MOBILE_AUTH0_CLIENT_ID", "native-client");
    const redirectUri = mobileAuthCallback;
    const nativeCallback = `${redirectUri}?code=synthetic-code&state=synthetic-state`;
    const remove = vi.fn().mockResolvedValue(undefined);
    vi.mocked(NativeApp.addListener).mockResolvedValue({ remove });
    auth0.handleRedirectCallback.mockResolvedValue({});

    try {
      const { unmount } = renderApp(auth0Config, "/auth");
      await screen.findByText(
        "Continue in your browser, then return to the app.",
      );
      expect(auth0.loginWithRedirect).not.toHaveBeenCalled();
      expect(vi.mocked(Auth0Provider).mock.lastCall?.[0]).toEqual(
        expect.objectContaining({
          clientId: "native-client",
          cacheLocation: "memory",
          useRefreshTokensFallback: false,
          authorizationParams: expect.objectContaining({
            redirect_uri: redirectUri,
          }),
        }),
      );
      fireEvent.click(
        screen.getByRole("button", { name: "Continue in browser" }),
      );
      const options = auth0.loginWithRedirect.mock.lastCall?.[0];
      expect(options.authorizationParams).toEqual({
        screen_hint: "login",
      });
      const authorizeUrl =
        "https://test.example.com/authorize?state=synthetic-state";
      await options.openUrl(
        authorizeUrl.replace("synthetic-state", "older-state"),
      );
      await options.openUrl(authorizeUrl);
      expect(Browser.open).toHaveBeenCalledWith({ url: authorizeUrl });

      expect(NativeApp.addListener).toHaveBeenCalledWith(
        "appUrlOpen",
        expect.any(Function),
      );
      const onAppUrlOpen = vi.mocked(NativeApp.addListener).mock
        .lastCall![1] as unknown as (event: URLOpenListenerEvent) => void;
      await act(async () => {
        onAppUrlOpen({
          url: nativeCallback.replace("synthetic-state", "older-state"),
        });
        onAppUrlOpen({ url: `${redirectUri}?error=access_denied` });
        onAppUrlOpen({ url: `${nativeCallback}&state=older-state` });
        onAppUrlOpen({ url: redirectUri });
        onAppUrlOpen({ url: nativeCallback.replace("//auth/", "//other/") });
      });
      expect(auth0.handleRedirectCallback).not.toHaveBeenCalled();
      expect(Browser.close).not.toHaveBeenCalled();

      await act(async () => {
        onAppUrlOpen({ url: nativeCallback });
        onAppUrlOpen({ url: nativeCallback });
      });
      expect(auth0.handleRedirectCallback).toHaveBeenCalledExactlyOnceWith(
        nativeCallback,
      );
      expect(Browser.close).toHaveBeenCalledTimes(1);
      unmount();
      await waitFor(() => expect(remove).toHaveBeenCalledOnce());
    } finally {
      vi.unstubAllEnvs();
      vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    }
  });

  it("handles a launch callback for a sign-in already pending in the WebView session", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example", "native-client");
    await loadMobileServer();
    const callback = `${mobileAuthCallback}?code=synthetic-code&state=synthetic-state`;
    await auth0BrowserOptions().openUrl?.(
      "https://test.example.com/authorize?state=synthetic-state",
    );
    vi.mocked(NativeApp.getLaunchUrl).mockResolvedValue({ url: callback });
    auth0.handleRedirectCallback.mockResolvedValue({});

    renderApp(auth0Config, "/auth");

    await waitFor(() => {
      expect(auth0.handleRedirectCallback).toHaveBeenCalledExactlyOnceWith(
        callback,
      );
      expect(Browser.close).toHaveBeenCalledOnce();
    });
  });

  it("explains cookie-session availability in native builds", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example/camply", "");
    await loadMobileServer();
    try {
      renderApp(sessionConfig);
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Open Camply in your browser to use this deployment’s password sign-in.",
      );
      expect(
        screen.getByRole("link", { name: "Open Camply in browser" }),
      ).toHaveAttribute("href", "https://camply.example/camply/");
      expect(Auth0Provider).not.toHaveBeenCalled();
    } finally {
      vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    }
  });

  it("signs in natively when the server advertises password-session support", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await loadMobileServer();
    const profile = { ...user, is_invited: true };
    vi.mocked(loginSession).mockImplementationOnce(async () => {
      vi.mocked(getMe).mockResolvedValue(profile);
      return profile;
    });
    renderApp({ ...sessionConfig, native_password_sessions: true }, "/auth");
    fireEvent.change(await screen.findByLabelText("Username"), {
      target: { value: "test-user" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "synthetic-password" },
    });
    fireEvent.click(
      screen
        .getAllByRole("button", { name: "Sign In" })
        .find((button) => button.getAttribute("type") === "submit")!,
    );
    await waitFor(() => {
      expect(window.location.pathname).toBe(appPath("/dashboard"));
      expect(screen.getByText("Scan dashboard")).toBeVisible();
    });
    expect(loginSession).toHaveBeenCalledWith(
      "test-user",
      "synthetic-password",
    );
  });

  it("waits for confirmation before opening session sign-in in the browser", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example", "");
    await loadMobileServer();
    renderApp(
      {
        ...sessionConfig,
        native_password_sessions: true,
        native_browser_login: true,
      },
      "/auth",
    );
    const proceed = await screen.findByRole("button", {
      name: "Continue in browser",
    });
    expect(Browser.open).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Enter password in the app" }),
    ).toBeVisible();
    fireEvent.click(proceed);
    await waitFor(() => {
      expect(Browser.open).toHaveBeenCalledOnce();
    });
    const openedUrl = new URL(
      vi.mocked(Browser.open).mock.calls[0][0].url as string,
    );
    expect(openedUrl.origin).toBe("https://camply.example");
    expect(openedUrl.pathname).toBe("/auth");
    expect(openedUrl.searchParams.get("native_login")).toBe("1");

    fireEvent.click(
      screen.getByRole("button", { name: "Enter password in the app" }),
    );
    expect(screen.getByLabelText("Password")).toBeVisible();
    const listener = vi.mocked(NativeApp.addListener).mock
      .lastCall![1] as unknown as (event: URLOpenListenerEvent) => void;
    await act(async () =>
      listener({
        url: `${mobileAuthCallback}?code=old-browser-code&state=${openedUrl.searchParams.get("state")}`,
      }),
    );
    expect(exchangeNativeLoginCode).not.toHaveBeenCalled();
  });

  it("requests fresh Auth0 authentication when a mobile user chooses a different account", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example", "native-client");
    await loadMobileServer();
    renderApp(auth0Config, "/auth");
    fireEvent.click(
      await screen.findByRole("button", { name: "Use a different account" }),
    );
    expect(auth0.loginWithRedirect).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        authorizationParams: { screen_hint: "login", prompt: "login" },
      }),
    );
  });

  it("exchanges only the matching hosted session callback", async () => {
    const channel = new EventTarget();
    const postMessage = vi.fn((message: string) => {
      const { requestId } = JSON.parse(message);
      channel.dispatchEvent(
        new MessageEvent("message", {
          data: JSON.stringify({ requestId, result: { opened: true } }),
        }),
      );
    });
    vi.stubGlobal("camplyNativeDocument", "active-document");
    vi.stubGlobal("camplyAuth0", Object.assign(channel, { postMessage }));
    vi.mocked(exchangeNativeLoginCode).mockResolvedValue(user);
    try {
      renderApp({ ...sessionConfig, native_browser_login: true }, "/auth");
      const proceed = await screen.findByRole("button", {
        name: "Continue in browser",
      });
      expect(postMessage).not.toHaveBeenCalled();
      fireEvent.click(proceed);
      await waitFor(() => expect(postMessage).toHaveBeenCalledOnce());
      const request = JSON.parse(postMessage.mock.calls[0][0]);
      expect(request.operation).toBe("openSessionSignIn");
      const send = (state: string) =>
        window.dispatchEvent(
          new CustomEvent("camply-session-callback", {
            detail: `${mobileAuthCallback}?code=synthetic-code&state=${state}`,
          }),
        );
      send("wrong-state");
      expect(exchangeNativeLoginCode).not.toHaveBeenCalled();
      await act(async () => {
        send(request.payload.state);
        send(request.payload.state);
      });
      expect(exchangeNativeLoginCode).toHaveBeenCalledExactlyOnceWith(
        "synthetic-code",
        expect.any(String),
        true,
      );
      expect(Browser.open).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("offers a direct return to the app after browser approval", async () => {
    vi.mocked(getMe).mockResolvedValue(user);
    vi.mocked(approveNativeLogin).mockResolvedValueOnce("fixture-code");
    const state = "S".repeat(32);
    renderApp(
      sessionConfig,
      `/auth?native_login=1&state=${state}&code_challenge=${"C".repeat(43)}`,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Continue" }));
    expect(
      await screen.findByRole("link", { name: "Return to the Camply app" }),
    ).toHaveAttribute(
      "href",
      `${mobileAuthCallback}?code=fixture-code&state=${state}`,
    );
  });

  it("keeps an incomplete handoff out of the signed-in browser navigation", async () => {
    vi.mocked(getMe).mockResolvedValue(user);
    renderApp(sessionConfig, "/auth?native_login=1");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Return to the Camply app",
    );
    expect(screen.queryByRole("banner")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });

  it("offers the browser account before requesting an app sign-in code", async () => {
    vi.mocked(getMe).mockResolvedValue(user);
    vi.mocked(approveNativeLogin).mockRejectedValueOnce(
      new Error("Approval failed"),
    );
    renderApp(
      sessionConfig,
      `/auth?native_login=1&state=${"S".repeat(32)}&code_challenge=${"C".repeat(43)}`,
    );
    expect(
      await screen.findByText(`Continue to Camply as ${user.email}?`),
    ).toBeVisible();
    expect(screen.queryByRole("banner")).not.toBeInTheDocument();
    expect(approveNativeLogin).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() =>
      expect(approveNativeLogin).toHaveBeenCalledExactlyOnceWith(
        "C".repeat(43),
        user.id,
      ),
    );
    await screen.findByRole("alert");
    fireEvent.click(
      screen.getByRole("button", { name: "Use a different account" }),
    );
    expect(screen.getByLabelText("Password")).toBeVisible();
    expect(logoutSession).not.toHaveBeenCalled();
  });

  it.each([false, true])(
    "allows retry when the Auth0 browser fails to open (signup=%s)",
    async (signup) => {
      vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
      await saveMobileServer("https://camply.example", "native-client");
      await loadMobileServer();
      const authorizeUrl =
        "https://test.example.com/authorize?state=synthetic-state";
      auth0.loginWithRedirect.mockImplementationOnce(
        async ({ openUrl }) => await openUrl(authorizeUrl),
      );
      vi.mocked(Browser.open).mockRejectedValueOnce(
        new Error("Unable to display URL"),
      );
      renderApp(auth0Config, signup ? "/auth?mode=signup" : "/auth");
      const name = signup ? "Create Account" : "Continue in browser";
      await screen.findByText(
        signup
          ? "Create a camply account to save scans."
          : "Continue in your browser, then return to the app.",
      );
      const button = screen
        .getAllByRole("button", { name })
        .find((candidate) => candidate.classList.contains("w-full"))!;
      fireEvent.click(button);
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Could not open the sign-in page",
      );
      expect(button).toBeEnabled();
      auth0.loginWithRedirect.mockImplementationOnce(
        async ({ openUrl }) => await openUrl(authorizeUrl),
      );
      fireEvent.click(button);
      await waitFor(() => expect(Browser.open).toHaveBeenCalledTimes(2));
      expect(screen.queryByRole("alert")).toBeNull();
    },
  );

  it("waits for the logout browser and lets the user retry after local sign-out", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example", "native-client");
    await loadMobileServer();
    auth0.isAuthenticated = true;
    auth0.user = { sub: "test-user" };
    vi.mocked(getMe).mockResolvedValue(user);
    const logoutUrl = "https://test.example.com/v2/logout";
    auth0.logout.mockImplementationOnce(
      async ({ openUrl }) => await openUrl(logoutUrl),
    );
    let rejectBrowser!: (error: Error) => void;
    vi.mocked(Browser.open).mockImplementationOnce(
      () =>
        new Promise((_resolve, reject) => {
          rejectBrowser = reject;
        }),
    );
    const { client } = renderApp(auth0Config, "/profile");
    fireEvent.click(await screen.findByRole("button", { name: "Sign Out" }));
    await waitFor(() =>
      expect(Browser.open).toHaveBeenCalledWith({ url: logoutUrl }),
    );
    expect(window.location.pathname).toBe(appPath("/profile"));
    await act(async () => rejectBrowser(new Error("Unable to display URL")));
    expect(
      await screen.findByText(
        /Could not open the browser to finish signing out/,
      ),
    ).toBeVisible();
    expect(client.getQueryData(["me"])).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(Browser.open).toHaveBeenCalledTimes(2));
    await waitFor(() =>
      expect(
        screen.queryByText(/Could not open the browser to finish signing out/),
      ).toBeNull(),
    );
    const onAppUrlOpen = vi.mocked(NativeApp.addListener).mock
      .lastCall![1] as unknown as (event: URLOpenListenerEvent) => void;
    await act(async () => onAppUrlOpen({ url: mobileAuthCallback }));
    expect(Browser.close).toHaveBeenCalledOnce();
    expect(auth0.handleRedirectCallback).not.toHaveBeenCalled();
  });

  it("does not abort Auth0 web logout by redirecting from /profile to /auth", async () => {
    auth0.isAuthenticated = true;
    auth0.user = { sub: "test-user" };
    vi.mocked(getMe).mockResolvedValue(user);
    auth0.logout.mockImplementationOnce(async () => {
      auth0.isAuthenticated = false;
      auth0.user = undefined;
    });

    renderApp(auth0Config, "/profile");
    fireEvent.click(await screen.findByRole("button", { name: "Sign Out" }));

    await waitFor(() =>
      expect(auth0.logout).toHaveBeenCalledWith({
        logoutParams: { returnTo: window.location.origin },
      }),
    );
    expect(auth0.loginWithRedirect).not.toHaveBeenCalled();
  });

  it.each(["header", "auth route"])(
    "requests fresh web authentication after logout via the %s",
    async (entry) => {
      auth0.isAuthenticated = true;
      auth0.user = { sub: "test-user" };
      vi.mocked(getMe).mockResolvedValueOnce(user);
      auth0.logout.mockImplementationOnce(async () => {
        auth0.isAuthenticated = false;
        auth0.user = undefined;
      });
      const previous = renderApp(auth0Config, "/profile");
      fireEvent.click(await screen.findByRole("button", { name: "Sign Out" }));
      await waitFor(() => expect(auth0.logout).toHaveBeenCalledOnce());
      previous.unmount();

      const next = renderApp(auth0Config, entry === "header" ? "/" : "/auth");
      if (entry === "header") {
        fireEvent.click(await screen.findByRole("button", { name: "Sign In" }));
      }
      await waitFor(() =>
        expect(auth0.loginWithRedirect).toHaveBeenCalledWith(
          expect.objectContaining({
            authorizationParams: { screen_hint: "login", prompt: "login" },
          }),
        ),
      );

      const callback =
        vi.mocked(Auth0Provider).mock.lastCall![0].onRedirectCallback!;
      act(() => callback({ returnTo: appPath("/") }));
      next.unmount();
      auth0.loginWithRedirect.mockClear();
      renderApp(auth0Config, "/auth");
      await waitFor(() =>
        expect(auth0.loginWithRedirect).toHaveBeenCalledWith(
          expect.objectContaining({
            authorizationParams: { screen_hint: "login" },
          }),
        ),
      );
    },
  );

  it("requests fresh Auth0 authentication from the mobile Sign In button after logout", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example", "native-client");
    await loadMobileServer();
    auth0.isAuthenticated = true;
    auth0.user = { sub: "test-user" };
    vi.mocked(getMe).mockResolvedValueOnce(user);
    auth0.logout.mockImplementationOnce(async () => {
      auth0.isAuthenticated = false;
      auth0.user = undefined;
    });
    const previous = renderApp(auth0Config, "/profile");
    fireEvent.click(await screen.findByRole("button", { name: "Sign Out" }));
    await waitFor(() =>
      expect(previous.client.getQueryData(["me"])).toBeNull(),
    );
    previous.unmount();

    renderApp(auth0Config, "/auth");
    await screen.findByText(
      "Continue in your browser, then return to the app.",
    );
    const signIn = screen.getByRole("button", { name: "Continue in browser" });
    fireEvent.click(signIn);
    expect(auth0.loginWithRedirect).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        authorizationParams: { screen_hint: "login", prompt: "login" },
      }),
    );
  });

  it("retries the selected deployment after a connection failure", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example", "");
    await loadMobileServer();
    vi.mocked(fetchAuthConfig).mockRejectedValueOnce(new Error("Offline"));

    renderApp({ ...sessionConfig, native_password_sessions: true }, "/auth");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not connect to camply.example",
    );
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByLabelText("Username")).toBeVisible();
    expect(fetchAuthConfig).toHaveBeenCalledTimes(2);
  });

  it("allows server recovery when the selected deployment is unavailable", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://unavailable.example/camply", "old-client");
    await loadMobileServer();
    const replace = vi.fn();
    vi.stubGlobal("location", { replace });
    sessionStorage.setItem("previous-auth-transaction", "synthetic-state");
    try {
      vi.mocked(fetchAuthConfig).mockRejectedValueOnce(new Error("Offline"));
      render(
        <QueryClientProvider client={new QueryClient()}>
          <App />
        </QueryClientProvider>,
      );
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "unavailable.example",
      );
      fireEvent.click(screen.getByRole("button", { name: "Server settings" }));
      const serverUrl = screen.getByLabelText("Server URL");
      expect(serverUrl).toHaveValue("https://unavailable.example/camply/");
      fireEvent.change(serverUrl, {
        target: { value: "http://camply.example" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Connect" }));
      expect(
        await screen.findByText(/Enter an HTTPS server URL/),
      ).toBeVisible();
      fireEvent.click(screen.getByRole("button", { name: "Use camply.rocks" }));
      expect(serverUrl).toHaveValue("https://camply.rocks/");
      fireEvent.click(screen.getByRole("button", { name: "Connect" }));
      await waitFor(() =>
        expect(replace).toHaveBeenCalledWith(import.meta.env.BASE_URL),
      );
      expect(await loadMobileServer()).toEqual({
        url: "https://camply.rocks/",
        auth0ClientId: "",
      });
      expect(sessionStorage.getItem("previous-auth-transaction")).toBeNull();
      expect(replace).toHaveBeenCalledWith(import.meta.env.BASE_URL);
    } finally {
      vi.unstubAllGlobals();
      vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    }
  });

  it("does not reuse the hosted Auth0 client ID on a different server", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.stubEnv("VITE_MOBILE_AUTH0_CLIENT_ID", "hosted-client");
    await saveMobileServer("https://camply.example/trips", "");
    await loadMobileServer();
    try {
      renderApp(auth0Config, "/auth");
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "native Auth0 client ID",
      );
      expect(Auth0Provider).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllEnvs();
      vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    }
  });

  it("uses server-advertised auth0_mobile_client_id automatically on native", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    await saveMobileServer("https://camply.example/trips", "");
    await loadMobileServer();
    try {
      renderApp(
        {
          ...auth0Config,
          auth0_mobile_client_id: "server-native-client",
          auth0_mobile_callback_url: "https://camply.rocks/auth/callback",
        },
        "/auth",
      );
      await screen.findByText(
        "Continue in your browser, then return to the app.",
      );
      expect(vi.mocked(Auth0Provider).mock.lastCall?.[0]).toEqual(
        expect.objectContaining({
          clientId: "server-native-client",
          authorizationParams: expect.objectContaining({
            redirect_uri: "https://camply.rocks/auth/callback",
          }),
        }),
      );
    } finally {
      vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    }
  });

  it("opens the notified scan when Auth0 completes while the router is mounted", async () => {
    const { client } = renderApp(auth0Config, "/auth");
    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledTimes(1),
    );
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
    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
        appState: { returnTo: appPath(destination) },
        authorizationParams: { screen_hint: "login" },
      }),
    );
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

  it("redirects directly to Auth0 login without a Basic credential form", async () => {
    renderApp(auth0Config, "/auth");
    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
        appState: { returnTo: appPath("/dashboard") },
        authorizationParams: { screen_hint: "login" },
      }),
    );
    expect(screen.queryByLabelText("Username")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });

  it("redirects directly to Auth0 signup and passes the API audience to the SDK", async () => {
    renderApp(auth0Config, "/auth?mode=signup");
    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
        appState: {
          returnTo: appPath("/onboarding/notifications?from=signup"),
        },
        authorizationParams: { screen_hint: "signup" },
      }),
    );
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
    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
        appState: { returnTo: appPath("/dashboard") },
        authorizationParams: { screen_hint: "login" },
      }),
    );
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

it("keeps the profile open when session logout fails and lets the user retry", async () => {
  vi.mocked(getMe).mockResolvedValue({ ...user, is_invited: true });
  vi.mocked(logoutSession)
    .mockRejectedValueOnce(new Error("Logout server unavailable"))
    .mockResolvedValueOnce(undefined);
  const { client } = renderApp(sessionConfig, "/profile");
  fireEvent.click(await screen.findByRole("button", { name: "Sign Out" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Couldn’t sign out. Try again.",
  );
  expect(window.location.pathname).toBe(appPath("/profile"));
  expect(client.getQueryData(["me"])).toMatchObject({ id: user.id });

  fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
  await waitFor(() => expect(window.location.pathname).toBe(appPath("/")));
  expect(logoutSession).toHaveBeenCalledTimes(2);
  expect(client.getQueryData(["me"])).toBeNull();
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

it("returns visitors to the Contact form after signing in", async () => {
  renderApp(sessionConfig, "/auth?returnTo=%2Fcontact");

  const username = await screen.findByLabelText<HTMLInputElement>("Username");
  const form = username.form;
  if (!form) throw new Error("Expected a sign-in form");
  fireEvent.change(username, { target: { value: "camper" } });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "test-password" },
  });
  fireEvent.click(within(form).getByRole("button", { name: "Sign In" }));

  expect(
    await screen.findByRole("combobox", { name: "Subject" }),
  ).toBeVisible();
  expect(window.location.pathname).toBe(appPath("/contact"));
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
  const username = await screen.findByLabelText<HTMLInputElement>("Username");
  const form = username.form;
  if (!form) throw new Error("Expected a sign-in form");
  expect(within(form).getByRole("button", { name: "Sign In" })).toBeVisible();
  expect(window.location.pathname).toBe(appPath("/auth"));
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

it("renders the custom 404 page for unknown routes", async () => {
  renderApp(localConfig, "/unknown-trail");
  expect(
    await screen.findByRole("heading", { name: /Off the beaten trail/i }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: /Back to Trailhead/i }),
  ).toBeInTheDocument();
});

describe("scan creation sign-in", () => {
  const source = "/campground/1/test-campground?view=sites#details";
  const destination =
    "/campground/1/test-campground?view=sites&newScan=campground%2F1%2Ftest-campground#details";

  beforeEach(() => {
    vi.mocked(getCampground).mockResolvedValue({
      id: "test-campground",
      name: "Test Campground",
      provider_id: 1,
      recreation_area_id: null,
      description: null,
      country: null,
      state: null,
      latitude: null,
      longitude: null,
      reservable: true,
      enabled: true,
      url: "https://example.com/campground",
    });
    const provider = {
      id: 1,
      name: "Test Provider",
      description: null,
      enabled: true,
      url: "https://example.com",
    };
    vi.mocked(getProvider).mockResolvedValue(provider);
    vi.mocked(listProviders).mockResolvedValue([provider]);
  });

  async function openNotice() {
    fireEvent.click(await screen.findByRole("button", { name: "Monitor" }));
    const dialog = await screen.findByRole("dialog", {
      name: "Sign in to create a scan",
    });
    expect(dialog).toHaveAccessibleDescription(
      "After signing in, you’ll come right back to finish setting up your scan.",
    );
    expect(
      window.location.pathname + window.location.search + window.location.hash,
    ).toBe(appPath(source));
    return dialog;
  }

  it("explains sign-in before monitoring a recreation area and restores focus on cancel", async () => {
    vi.mocked(getRecreationArea).mockResolvedValue({
      ...(await getCampground(1, "test-campground")),
      id: "test-area",
      name: "Test Area",
    });
    vi.mocked(getCampgrounds).mockResolvedValue([]);
    renderApp(sessionConfig, "/rec-area/1/test-area?view=sites#details");
    const monitor = await screen.findByRole("button", {
      name: "Monitor recreation area",
    });
    fireEvent.click(monitor);
    const notice = await screen.findByRole("dialog", {
      name: "Sign in to create a scan",
    });
    expect(
      within(notice).getByRole("link", { name: "Sign in" }),
    ).toHaveAttribute(
      "href",
      appPath(
        `/auth?returnTo=${encodeURIComponent("/rec-area/1/test-area?view=sites&newScan=recreation_area%2F1%2Ftest-area#details")}`,
      ),
    );
    fireEvent.click(within(notice).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(monitor).toHaveFocus());
  });

  it("preserves Explore filters and resumes a map pick after the picker closes", async () => {
    const place = {
      id: "Camp/1/area/test-campground",
      provider_id: 1,
      provider_name: "Test Provider",
      entity_type: "Campground",
      campground_id: "test-campground",
      campground_name: "Test Campground",
      recreation_area_id: null,
      recreation_area_name: null,
      country: "USA",
      state: "CO",
      city: null,
      latitude: 35,
      longitude: -105,
      reservable: true,
      has_electric: false,
      has_water: false,
      has_sewer: false,
      pets_allowed: false,
      ada_accessible: false,
    };
    const bounds = { west: -106, east: -104, south: 34, north: 36 };
    vi.mocked(searchExplore).mockResolvedValue({
      items: [place],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
      facets: { providers: {}, states: {}, entity_types: {} },
    });
    vi.mocked(searchMapSummary).mockResolvedValue({
      total: 1,
      mappable_total: 1,
      unmappable_total: 0,
      bounds,
    });
    vi.mocked(searchMap).mockResolvedValue({
      viewport: bounds,
      grid_level: 1,
      represented_total: 1,
      features: [{ kind: "location", cell_id: "1:1:0", item: place }],
    });
    const explorePath = "/search?q=Test&state=CO#map";
    renderApp(sessionConfig, explorePath);

    // List and map buttons share the notice, including the same return destination.
    fireEvent.click(await screen.findByRole("button", { name: /^Monitor$/ }));
    const listNotice = await screen.findByRole("dialog", {
      name: "Sign in to create a scan",
    });
    expect(listNotice).toHaveAccessibleDescription(
      "After signing in, you’ll come right back to finish setting up your scan.",
    );
    const listReturn = within(listNotice)
      .getByRole("link", { name: "Sign in" })
      .getAttribute("href");
    fireEvent.click(within(listNotice).getByRole("button", { name: "Cancel" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Load map pins" }),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Pin for Test Campground" }),
    );
    const panel = screen.getByLabelText("Selected map location");
    fireEvent.click(within(panel).getByRole("button", { name: /^Monitor$/ }));
    const mapNotice = await screen.findByRole("dialog", {
      name: "Sign in to create a scan",
    });
    expect(
      within(mapNotice).getByRole("link", { name: "Sign in" }),
    ).toHaveAttribute("href", listReturn);
    fireEvent.click(within(mapNotice).getByRole("link", { name: "Sign in" }));

    const username = await screen.findByLabelText<HTMLInputElement>("Username");
    fireEvent.change(username, { target: { value: "camper" } });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "test-password" },
    });
    fireEvent.click(
      within(username.form!).getByRole("button", { name: "Sign In" }),
    );

    const scan = await screen.findByRole("dialog", {
      name: "Create a New Scan",
    });
    expect(within(scan).getByText("Test Campground")).toBeVisible();
    expect(
      screen.queryByLabelText("Selected map location"),
    ).not.toBeInTheDocument();
    expect(
      window.location.pathname + window.location.search + window.location.hash,
    ).toBe(
      appPath(
        "/search?q=Test&state=CO&newScan=campground%2F1%2Ftest-campground#map",
      ),
    );
  });

  it("rejects an unsafe session return destination", async () => {
    renderApp(
      sessionConfig,
      `/auth?returnTo=${encodeURIComponent("/.//outside.example/scan")}`,
    );
    const username = await screen.findByLabelText<HTMLInputElement>("Username");
    fireEvent.change(username, { target: { value: "camper" } });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "test-password" },
    });
    fireEvent.click(
      within(username.form!).getByRole("button", { name: "Sign In" }),
    );
    await screen.findByText("Scan dashboard");
    expect(window.location.pathname).toBe(appPath("/dashboard"));
  });

  it("resumes a campground scan after session login and a required password change", async () => {
    vi.mocked(loginSession).mockResolvedValue({
      ...user,
      must_change_password: true,
    });
    vi.mocked(changePassword).mockResolvedValue({
      ...user,
      must_change_password: false,
    });
    renderApp(sessionConfig, source);
    const notice = await openNotice();
    fireEvent.click(within(notice).getByRole("link", { name: "Sign in" }));

    const username = await screen.findByLabelText<HTMLInputElement>("Username");
    fireEvent.change(username, { target: { value: "camper" } });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "temporary-password" },
    });
    fireEvent.click(
      within(username.form!).getByRole("button", { name: "Sign In" }),
    );

    await screen.findByText("Password Change Required");
    expect(
      window.location.pathname + window.location.search + window.location.hash,
    ).toBe(appPath(destination));
    for (const [label, value] of [
      ["Current / Temporary Password", "temporary-password"],
      ["New Password", "updated-password"],
      ["Confirm New Password", "updated-password"],
    ]) {
      fireEvent.change(screen.getByLabelText(label, { exact: true }), {
        target: { value },
      });
    }
    fireEvent.click(screen.getByRole("button", { name: "Update Password" }));
    const scan = await screen.findByRole("dialog", {
      name: "Create a New Scan",
    });
    expect(within(scan).getByText("Test Campground")).toBeVisible();
    fireEvent.click(within(scan).getByRole("button", { name: "Cancel" }));
    expect(
      window.location.pathname + window.location.search + window.location.hash,
    ).toBe(appPath(source));
  });

  it("passes scan intent through Auth0 and resumes it on callback", async () => {
    const { client } = renderApp(auth0Config, source);
    const notice = await openNotice();
    expect(auth0.loginWithRedirect).not.toHaveBeenCalled();
    fireEvent.click(within(notice).getByRole("link", { name: "Sign in" }));

    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
        appState: { returnTo: appPath(destination) },
        authorizationParams: { screen_hint: "login" },
      }),
    );
    const callback =
      vi.mocked(Auth0Provider).mock.lastCall?.[0].onRedirectCallback;
    vi.mocked(getMe).mockResolvedValue(user);
    act(() => {
      auth0.isAuthenticated = true;
      client.setQueryData(["me"], user);
      callback?.({ returnTo: appPath(destination) });
    });
    const scan = await screen.findByRole("dialog", {
      name: "Create a New Scan",
    });
    expect(within(scan).getByText("Test Campground")).toBeVisible();
  });

  it.each([sessionConfig, auth0Config, localConfig])(
    "opens the form directly for an available account in $auth_mode mode",
    async (config) => {
      vi.mocked(getMe).mockResolvedValue(user);
      auth0.isAuthenticated = config.auth_mode === "auth0";
      renderApp(config, source);
      fireEvent.click(await screen.findByRole("button", { name: "Monitor" }));
      await screen.findByRole("dialog", { name: "Create a New Scan" });
    },
  );

  it.each([
    "//outside.example/scan",
    "/.//outside.example/scan",
    "/\\outside.example/scan",
  ])("rejects unsafe Auth0 return destinations (%s)", async (target) => {
    renderApp(auth0Config, `/auth?returnTo=${encodeURIComponent(target)}`);
    await waitFor(() =>
      expect(auth0.loginWithRedirect).toHaveBeenCalledWith({
        appState: { returnTo: appPath("/dashboard") },
        authorizationParams: { screen_hint: "login" },
      }),
    );
  });
});
