import { act, render, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Capacitor } from "@capacitor/core";
import { Browser } from "@capacitor/browser";
import { PushNotifications } from "@capacitor/push-notifications";
import { AuthContext, type AuthState } from "@/hooks/useAuth";
import { registerMyDevice } from "@/lib/api";
import { MobilePushManager } from "./MobilePushManager";

vi.mock("@capacitor/core", () => ({
  Capacitor: {
    isNativePlatform: vi.fn(() => true),
    getPlatform: vi.fn(() => "ios"),
  },
}));

vi.mock("@capacitor/browser", () => ({
  Browser: {
    open: vi.fn().mockResolvedValue(undefined),
  },
}));

vi.mock("@capacitor/push-notifications", () => ({
  PushNotifications: {
    checkPermissions: vi.fn(),
    requestPermissions: vi.fn(),
    register: vi.fn(),
    addListener: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  registerMyDevice: vi.fn().mockResolvedValue({
    id: "dev-1",
    platform: "ios",
    device_name: "iOS device",
    created_at: "2026-12-01T00:00:00Z",
    last_seen_at: "2026-12-01T00:00:00Z",
  }),
  unregisterMyDevice: vi.fn().mockResolvedValue(undefined),
}));

const SCAN_ID = "12345678-1234-4234-8234-123456789abc";

function LocationProbe() {
  const location = useLocation();
  return (
    <div data-testid="location">
      {location.pathname}
      {location.hash}
    </div>
  );
}

function makeAuthState(overrides: Partial<AuthState> = {}): AuthState {
  return {
    user: null,
    isLoading: false,
    error: null,
    isInvited: true,
    isAdmin: false,
    isScanningEnabled: true,
    isReady: true,
    refresh: vi.fn().mockResolvedValue(undefined),
    updatePushoverToken: vi.fn().mockResolvedValue(undefined),
    signOut: vi.fn().mockResolvedValue(undefined),
    login: vi.fn(),
    authMode: "session",
    inviteOnly: false,
    autoLogin: false,
    signupEnabled: false,
    accountPath: "/dashboard",
    ...overrides,
  };
}

describe("MobilePushManager", () => {
  afterEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });

  it("navigates immediately to the matching scan when tapped while authenticated", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("ios");
    vi.mocked(PushNotifications.checkPermissions).mockResolvedValue({
      receive: "denied",
    });

    let tapHandler:
      | ((event: { notification: { data?: unknown } }) => void)
      | undefined;
    vi.mocked(PushNotifications.addListener).mockImplementation((async (
      event: string,
      cb: (payload: unknown) => void,
    ) => {
      if (event === "pushNotificationActionPerformed") {
        tapHandler = cb as typeof tapHandler;
      }
      return { remove: vi.fn().mockResolvedValue(undefined) };
    }) as unknown as typeof PushNotifications.addListener);

    const auth = makeAuthState({
      user: {
        id: "user-1",
        email: "camper@example.test",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notification_provider: "mobile",
      },
    });

    const { getByTestId } = render(
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <MobilePushManager />
          <Routes>
            <Route path="*" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    );

    await waitFor(() => expect(tapHandler).toBeDefined());
    act(() => {
      tapHandler?.({ notification: { data: { scan_id: SCAN_ID } } });
    });

    await waitFor(() =>
      expect(getByTestId("location").textContent).toBe(
        `/dashboard/scans/${SCAN_ID}#results`,
      ),
    );
  });

  it("preserves tapped scan destination across cold-start sign-in", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("android");
    vi.mocked(PushNotifications.checkPermissions).mockResolvedValue({
      receive: "denied",
    });

    let tapHandler:
      | ((event: { notification: { data?: unknown } }) => void)
      | undefined;
    vi.mocked(PushNotifications.addListener).mockImplementation((async (
      event: string,
      cb: (payload: unknown) => void,
    ) => {
      if (event === "pushNotificationActionPerformed") {
        tapHandler = cb as typeof tapHandler;
      }
      return { remove: vi.fn().mockResolvedValue(undefined) };
    }) as unknown as typeof PushNotifications.addListener);

    const signedOutAuth = makeAuthState({ user: null });
    const { getByTestId, rerender } = render(
      <AuthContext.Provider value={signedOutAuth}>
        <MemoryRouter initialEntries={["/auth"]}>
          <MobilePushManager />
          <Routes>
            <Route path="*" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    );

    await waitFor(() => expect(tapHandler).toBeDefined());
    act(() => {
      tapHandler?.({ notification: { data: { scan_id: SCAN_ID } } });
    });
    expect(getByTestId("location").textContent).toBe("/auth");

    const signedInAuth = makeAuthState({
      user: {
        id: "user-1",
        email: "camper@example.test",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notification_provider: "pushover",
      },
    });

    rerender(
      <AuthContext.Provider value={signedInAuth}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <MobilePushManager />
          <Routes>
            <Route path="*" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    );

    await waitFor(() =>
      expect(getByTestId("location").textContent).toBe(
        `/dashboard/scans/${SCAN_ID}#results`,
      ),
    );
  });

  it("opens external HTTPS booking URLs in the system browser when no scan ID is present", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("ios");

    let tapHandler:
      | ((event: { notification: { data?: unknown } }) => void)
      | undefined;
    vi.mocked(PushNotifications.addListener).mockImplementation((async (
      event: string,
      cb: (payload: unknown) => void,
    ) => {
      if (event === "pushNotificationActionPerformed") {
        tapHandler = cb as typeof tapHandler;
      }
      return { remove: vi.fn().mockResolvedValue(undefined) };
    }) as unknown as typeof PushNotifications.addListener);

    render(
      <AuthContext.Provider value={makeAuthState()}>
        <MemoryRouter initialEntries={["/"]}>
          <MobilePushManager />
        </MemoryRouter>
      </AuthContext.Provider>,
    );

    await waitFor(() => expect(tapHandler).toBeDefined());
    act(() => {
      tapHandler?.({
        notification: {
          data: {
            booking_url: "https://www.recreation.gov/camping/campgrounds/1",
          },
        },
      });
    });

    await waitFor(() =>
      expect(Browser.open).toHaveBeenCalledWith({
        url: "https://www.recreation.gov/camping/campgrounds/1",
      }),
    );
  });

  it("silently refreshes push token when mobile provider is active and permission granted", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("android");
    vi.mocked(PushNotifications.checkPermissions).mockResolvedValue({
      receive: "granted",
    });

    const listeners = new Map<string, (arg: unknown) => void>();
    vi.mocked(PushNotifications.addListener).mockImplementation((async (
      event: string,
      cb: (payload: unknown) => void,
    ) => {
      listeners.set(event, cb);
      return { remove: vi.fn().mockResolvedValue(undefined) };
    }) as unknown as typeof PushNotifications.addListener);
    vi.mocked(PushNotifications.register).mockImplementation(async () => {
      listeners.get("registration")?.({ value: "fcm-fresh-token" });
    });

    const auth = makeAuthState({
      user: {
        id: "user-42",
        email: "camper@example.test",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
        notification_provider: "mobile",
      },
    });

    render(
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <MobilePushManager />
        </MemoryRouter>
      </AuthContext.Provider>,
    );

    await waitFor(() =>
      expect(registerMyDevice).toHaveBeenCalledWith({
        platform: "android",
        push_token: "fcm-fresh-token",
        device_name: "Android device",
      }),
    );
  });
});
