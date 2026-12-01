import { afterEach, describe, expect, it, vi } from "vitest";
import { Capacitor } from "@capacitor/core";
import { PushNotifications } from "@capacitor/push-notifications";
import { unregisterMyDevice } from "@/lib/api";
import {
  consumePendingNotificationRoute,
  ensureMobilePushRegisteredIfGranted,
  getCurrentPushToken,
  getMobilePushPlatform,
  requestAndRegisterMobilePush,
  resolveNotificationTapTarget,
  setCurrentPushToken,
  storePendingNotificationRoute,
  unregisterCurrentMobileDevice,
} from "./mobile-push";

vi.mock("@capacitor/core", () => ({
  Capacitor: {
    isNativePlatform: vi.fn(() => false),
    getPlatform: vi.fn(() => "web"),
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

vi.mock("@capacitor/browser", () => ({
  Browser: {
    open: vi.fn().mockResolvedValue(undefined),
  },
}));

vi.mock("@/lib/api", () => ({
  unregisterMyDevice: vi.fn().mockResolvedValue(undefined),
}));

const SCAN_ID = "12345678-1234-4234-8234-123456789abc";

describe("mobile-push", () => {
  afterEach(() => {
    vi.clearAllMocks();
    setCurrentPushToken(null);
    sessionStorage.clear();
  });

  it("returns null platform on web and ios/android on native builds", () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false);
    expect(getMobilePushPlatform()).toBeNull();

    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("ios");
    expect(getMobilePushPlatform()).toBe("ios");

    vi.mocked(Capacitor.getPlatform).mockReturnValue("android");
    expect(getMobilePushPlatform()).toBe("android");
  });

  it("resolves safe scan routes and rejects unsafe tap payloads", () => {
    expect(resolveNotificationTapTarget({ scan_id: SCAN_ID })).toEqual({
      kind: "route",
      path: `/dashboard/scans/${SCAN_ID}#results`,
    });

    expect(
      resolveNotificationTapTarget({
        route: `/dashboard/scans/${SCAN_ID}#results`,
      }),
    ).toEqual({
      kind: "route",
      path: `/dashboard/scans/${SCAN_ID}#results`,
    });

    expect(
      resolveNotificationTapTarget({
        booking_url: `https://camply.rocks/dashboard/scans/${SCAN_ID}#results`,
      }),
    ).toEqual({
      kind: "route",
      path: `/dashboard/scans/${SCAN_ID}#results`,
    });

    expect(
      resolveNotificationTapTarget({
        booking_url: "https://www.recreation.gov/camping/campgrounds/232447",
      }),
    ).toEqual({
      kind: "external",
      url: "https://www.recreation.gov/camping/campgrounds/232447",
    });

    expect(resolveNotificationTapTarget({ route: "/admin/users" })).toBeNull();
    expect(
      resolveNotificationTapTarget({ booking_url: "javascript:alert(1)" }),
    ).toBeNull();
    expect(
      resolveNotificationTapTarget({
        booking_url: "http://insecure.example.test/camp",
      }),
    ).toBeNull();
    expect(
      resolveNotificationTapTarget({
        booking_url: "https://user:pass@example.test/camp",
      }),
    ).toBeNull();
  });

  it("stores and consumes pending notification routes safely", () => {
    storePendingNotificationRoute("/admin/users");
    expect(consumePendingNotificationRoute()).toBeNull();

    storePendingNotificationRoute(`/dashboard/scans/${SCAN_ID}#results`);
    expect(consumePendingNotificationRoute()).toBe(
      `/dashboard/scans/${SCAN_ID}#results`,
    );
    expect(consumePendingNotificationRoute()).toBeNull();
  });

  it("requests permission and resolves native registration token", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("ios");
    vi.mocked(PushNotifications.checkPermissions).mockResolvedValue({
      receive: "prompt",
    });
    vi.mocked(PushNotifications.requestPermissions).mockResolvedValue({
      receive: "granted",
    });

    const listeners = new Map<string, (arg: unknown) => void>();
    vi.mocked(PushNotifications.addListener).mockImplementation((async (
      event: string,
      cb: (arg: unknown) => void,
    ) => {
      listeners.set(event, cb);
      return { remove: vi.fn().mockResolvedValue(undefined) };
    }) as unknown as typeof PushNotifications.addListener);
    vi.mocked(PushNotifications.register).mockImplementation(async () => {
      listeners.get("registration")?.({ value: "apns-device-token-123" });
    });

    const result = await requestAndRegisterMobilePush();
    expect(result).toEqual({
      platform: "ios",
      pushToken: "apns-device-token-123",
      deviceName: "iOS device",
    });
    expect(getCurrentPushToken()).toBe("apns-device-token-123");
  });

  it("fails cleanly when OS push permission is denied", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("android");
    vi.mocked(PushNotifications.checkPermissions).mockResolvedValue({
      receive: "denied",
    });

    await expect(requestAndRegisterMobilePush()).rejects.toThrow(
      "Push notification permission was denied",
    );
    expect(PushNotifications.register).not.toHaveBeenCalled();
  });

  it("skips silent refresh unless permission is already granted", async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
    vi.mocked(Capacitor.getPlatform).mockReturnValue("android");
    vi.mocked(PushNotifications.checkPermissions).mockResolvedValue({
      receive: "prompt",
    });

    expect(await ensureMobilePushRegisteredIfGranted()).toBeNull();
    expect(PushNotifications.requestPermissions).not.toHaveBeenCalled();
  });

  it("unregisters the active push token best-effort on sign-out", async () => {
    setCurrentPushToken("active-token-1");
    await unregisterCurrentMobileDevice();
    expect(unregisterMyDevice).toHaveBeenCalledExactlyOnceWith(
      "active-token-1",
    );
    expect(getCurrentPushToken()).toBeNull();

    // Swallows errors so sign-out never blocks.
    setCurrentPushToken("active-token-2");
    vi.mocked(unregisterMyDevice).mockRejectedValueOnce(new Error("offline"));
    await expect(unregisterCurrentMobileDevice()).resolves.toBeUndefined();
    expect(getCurrentPushToken()).toBeNull();
  });
});
