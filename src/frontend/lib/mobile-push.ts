import { Browser } from "@capacitor/browser";
import { Capacitor } from "@capacitor/core";
import { PushNotifications } from "@capacitor/push-notifications";
import { unregisterMyDevice } from "@/lib/api";

export type MobilePushPlatform = "ios" | "android";

export type NotificationTapTarget =
  | { kind: "route"; path: string }
  | { kind: "external"; url: string };

const PENDING_ROUTE_KEY = "camply.mobile.pending-notification-route";
const REGISTRATION_TIMEOUT_MS = 15000;
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const SCAN_ROUTE_PATTERN =
  /^\/dashboard\/scans\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?:#results)?$/i;

let activePushToken: string | null = null;

/** Return the active native mobile push platform, or null on web builds. */
export function getMobilePushPlatform(): MobilePushPlatform | null {
  if (!Capacitor.isNativePlatform?.()) return null;
  const platform =
    typeof Capacitor.getPlatform === "function"
      ? Capacitor.getPlatform()
      : null;
  if (platform === "ios" || platform === "android") {
    return platform;
  }
  return null;
}

/** Return a default human-readable label for a registered mobile device. */
export function defaultMobileDeviceName(platform: MobilePushPlatform): string {
  return platform === "ios" ? "iOS device" : "Android device";
}

/** Return the push token currently held in memory for this app session. */
export function getCurrentPushToken(): string | null {
  return activePushToken;
}

/** Update the push token held in memory (also used by tests). */
export function setCurrentPushToken(token: string | null): void {
  activePushToken = token;
}

/** Perform native Capacitor push registration and wait for the platform token. */
async function registerForNativeToken(platform: MobilePushPlatform): Promise<{
  platform: MobilePushPlatform;
  pushToken: string;
  deviceName: string;
}> {
  return new Promise((resolve, reject) => {
    let settled = false;
    let regHandle: { remove: () => Promise<void> } | null = null;
    let errHandle: { remove: () => Promise<void> } | null = null;

    const cleanup = () => {
      clearTimeout(timer);
      void regHandle?.remove().catch(() => {});
      void errHandle?.remove().catch(() => {});
    };

    const finish = (fn: () => void) => {
      if (settled) return;
      settled = true;
      cleanup();
      fn();
    };

    const timer = setTimeout(() => {
      finish(() =>
        reject(
          new Error(
            "Timed out waiting for the device push token. Please try again.",
          ),
        ),
      );
    }, REGISTRATION_TIMEOUT_MS);

    void Promise.all([
      PushNotifications.addListener("registration", (token) => {
        const value = token.value?.trim();
        if (!value) {
          finish(() =>
            reject(new Error("The device returned an empty push token.")),
          );
          return;
        }
        activePushToken = value;
        finish(() =>
          resolve({
            platform,
            pushToken: value,
            deviceName: defaultMobileDeviceName(platform),
          }),
        );
      }),
      PushNotifications.addListener("registrationError", () => {
        finish(() =>
          reject(
            new Error(
              "Could not register this device for push notifications. Verify device notification settings and build configuration.",
            ),
          ),
        );
      }),
    ])
      .then(([registrationListener, errorListener]) => {
        if (settled) {
          void registrationListener.remove().catch(() => {});
          void errorListener.remove().catch(() => {});
          return;
        }
        regHandle = registrationListener;
        errHandle = errorListener;
        return PushNotifications.register();
      })
      .catch((error: unknown) => {
        finish(() =>
          reject(
            error instanceof Error
              ? error
              : new Error("Could not register for push notifications."),
          ),
        );
      });
  });
}

/** Request OS notification permission if needed and obtain a native push token. */
export async function requestAndRegisterMobilePush(): Promise<{
  platform: MobilePushPlatform;
  pushToken: string;
  deviceName: string;
}> {
  const platform = getMobilePushPlatform();
  if (!platform) {
    throw new Error(
      "Native push notifications are only available in the Camply mobile app.",
    );
  }
  let status = await PushNotifications.checkPermissions();
  if (
    status.receive === "prompt" ||
    status.receive === "prompt-with-rationale"
  ) {
    status = await PushNotifications.requestPermissions();
  }
  if (status.receive !== "granted") {
    throw new Error(
      "Push notification permission was denied. Enable notifications for Camply in your device settings.",
    );
  }
  return registerForNativeToken(platform);
}

/** Refresh the native push token silently only when permission is already granted. */
export async function ensureMobilePushRegisteredIfGranted(): Promise<{
  platform: MobilePushPlatform;
  pushToken: string;
  deviceName: string;
} | null> {
  const platform = getMobilePushPlatform();
  if (!platform) return null;
  const status = await PushNotifications.checkPermissions();
  if (status.receive !== "granted") return null;
  return registerForNativeToken(platform);
}

/** Best-effort unregister the current session's push token before clearing auth. */
export async function unregisterCurrentMobileDevice(): Promise<void> {
  const token = activePushToken;
  activePushToken = null;
  if (!token) return;
  try {
    await unregisterMyDevice(token);
  } catch {
    // Sign-out must succeed even when the server is unreachable or already revoked.
  }
}

/** Strictly resolve a notification tap payload into a safe app route or HTTPS URL. */
export function resolveNotificationTapTarget(
  data: Record<string, unknown> | undefined,
): NotificationTapTarget | null {
  if (!data) return null;

  const rawScanId = data.scan_id;
  if (typeof rawScanId === "string" && UUID_PATTERN.test(rawScanId.trim())) {
    return {
      kind: "route",
      path: `/dashboard/scans/${rawScanId.trim()}#results`,
    };
  }

  const rawRoute = data.route;
  if (
    typeof rawRoute === "string" &&
    SCAN_ROUTE_PATTERN.test(rawRoute.trim())
  ) {
    return {
      kind: "route",
      path: rawRoute.trim(),
    };
  }

  const rawBookingUrl = data.booking_url;
  if (typeof rawBookingUrl === "string" && rawBookingUrl.trim()) {
    try {
      const parsed = new URL(rawBookingUrl.trim());
      if (
        parsed.protocol === "https:" &&
        !parsed.username &&
        !parsed.password
      ) {
        const scanMatch = parsed.pathname.match(
          /\/dashboard\/scans\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i,
        );
        if (scanMatch) {
          return {
            kind: "route",
            path: `/dashboard/scans/${scanMatch[1]}#results`,
          };
        }
        return { kind: "external", url: parsed.href };
      }
    } catch {
      return null;
    }
  }

  return null;
}

/** Persist an internal scan route across login when tapped from a cold start. */
export function storePendingNotificationRoute(path: string): void {
  if (!SCAN_ROUTE_PATTERN.test(path)) return;
  try {
    sessionStorage.setItem(PENDING_ROUTE_KEY, path);
  } catch {
    // Ignore storage failures in restricted WebViews.
  }
}

/** Consume and return any pending post-login notification scan route. */
export function consumePendingNotificationRoute(): string | null {
  try {
    const value = sessionStorage.getItem(PENDING_ROUTE_KEY);
    if (!value) return null;
    sessionStorage.removeItem(PENDING_ROUTE_KEY);
    return SCAN_ROUTE_PATTERN.test(value) ? value : null;
  } catch {
    return null;
  }
}

/** Open a validated external booking URL in the system browser. */
export async function openExternalNotificationUrl(url: string): Promise<void> {
  await Browser.open({ url });
}
