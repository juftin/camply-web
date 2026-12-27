import { Capacitor } from "@capacitor/core";
import type { WebPushSubscriptionCreateRequest } from "@/lib/structs";

export type WebPushSupportState =
  | "supported"
  | "denied"
  | "ios_needs_install"
  | "native_app"
  | "unsupported";

export type DetectedBrowser =
  | "safari"
  | "chrome"
  | "edge"
  | "firefox"
  | "other";

export type DetectedPlatform =
  | "ios"
  | "android"
  | "macos"
  | "windows"
  | "linux"
  | "other";

export interface WebPushEnvironment {
  browser: DetectedBrowser;
  platform: DetectedPlatform;
  deviceLabel: string;
  isStandalone: boolean;
}

export interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let deferredInstallPrompt: BeforeInstallPromptEvent | null = null;
let installCaptureInitialized = false;
const installListeners = new Set<() => void>();

function notifyInstallListeners(): void {
  for (const listener of installListeners) {
    listener();
  }
}

export function isCapacitorNative(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

export function isIosBrowser(
  userAgent: string = typeof navigator !== "undefined"
    ? navigator.userAgent
    : "",
  maxTouchPoints: number = typeof navigator !== "undefined"
    ? navigator.maxTouchPoints || 0
    : 0,
): boolean {
  if (/iPhone|iPad|iPod/i.test(userAgent)) {
    return true;
  }
  // iPadOS Safari reports a desktop Macintosh UA with touch support.
  return /Macintosh/i.test(userAgent) && maxTouchPoints > 1;
}

export function isStandaloneDisplayMode(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  const nav = navigator as Navigator & { standalone?: boolean };
  if (nav.standalone === true) {
    return true;
  }
  return Boolean(
    window.matchMedia?.("(display-mode: standalone)")?.matches ?? false,
  );
}

export function detectWebPushEnvironment(
  userAgent: string = typeof navigator !== "undefined"
    ? navigator.userAgent
    : "",
  maxTouchPoints: number = typeof navigator !== "undefined"
    ? navigator.maxTouchPoints || 0
    : 0,
  standalone: boolean = isStandaloneDisplayMode(),
): WebPushEnvironment {
  let browser: DetectedBrowser = "other";
  if (/Edg\/|EdgiOS\//.test(userAgent)) {
    browser = "edge";
  } else if (/Firefox\/|FxiOS\//.test(userAgent)) {
    browser = "firefox";
  } else if (/Chrome\/|CriOS\//.test(userAgent)) {
    browser = "chrome";
  } else if (/Safari\//.test(userAgent)) {
    browser = "safari";
  }

  let platform: DetectedPlatform = "other";
  if (isIosBrowser(userAgent, maxTouchPoints)) {
    platform = "ios";
  } else if (/Android/i.test(userAgent)) {
    platform = "android";
  } else if (/Macintosh|Mac OS X/i.test(userAgent)) {
    platform = "macos";
  } else if (/Windows/i.test(userAgent)) {
    platform = "windows";
  } else if (/Linux/i.test(userAgent)) {
    platform = "linux";
  }

  return {
    browser,
    platform,
    deviceLabel: detectDeviceLabel(userAgent),
    isStandalone: standalone,
  };
}

export function getWebPushSupportState(): WebPushSupportState {
  if (isCapacitorNative()) {
    return "native_app";
  }
  if (typeof window === "undefined" || typeof navigator === "undefined") {
    return "unsupported";
  }
  if (isIosBrowser() && !isStandaloneDisplayMode()) {
    return "ios_needs_install";
  }
  if (
    !("serviceWorker" in navigator) ||
    !("PushManager" in window) ||
    typeof Notification === "undefined"
  ) {
    return "unsupported";
  }
  if (window.isSecureContext === false) {
    return "unsupported";
  }
  if (Notification.permission === "denied") {
    return "denied";
  }
  return "supported";
}

export function getNotificationPermissionState(): NotificationPermission | null {
  if (typeof Notification === "undefined") {
    return null;
  }
  return Notification.permission;
}

export function watchNotificationPermission(onChange: () => void): () => void {
  if (
    typeof navigator === "undefined" ||
    !navigator.permissions ||
    typeof navigator.permissions.query !== "function"
  ) {
    return () => {};
  }
  let cancelled = false;
  let status: PermissionStatus | null = null;
  const handleChange = () => {
    if (!cancelled) {
      onChange();
    }
  };
  void navigator.permissions
    .query({ name: "notifications" as PermissionName })
    .then((result) => {
      if (cancelled) {
        return;
      }
      status = result;
      status.addEventListener?.("change", handleChange);
    })
    .catch(() => {
      // Safari and some browsers do not support Permissions API for notifications.
    });
  return () => {
    cancelled = true;
    status?.removeEventListener?.("change", handleChange);
  };
}

export function initPwaInstallCapture(): void {
  if (
    installCaptureInitialized ||
    isCapacitorNative() ||
    typeof window === "undefined"
  ) {
    return;
  }
  installCaptureInitialized = true;
  window.addEventListener("beforeinstallprompt", (event: Event) => {
    event.preventDefault();
    deferredInstallPrompt = event as BeforeInstallPromptEvent;
    notifyInstallListeners();
  });
  window.addEventListener("appinstalled", () => {
    deferredInstallPrompt = null;
    notifyInstallListeners();
  });
}

export function hasPwaInstallPrompt(): boolean {
  return deferredInstallPrompt !== null && !isStandaloneDisplayMode();
}

export function subscribePwaInstallPrompt(listener: () => void): () => void {
  installListeners.add(listener);
  return () => {
    installListeners.delete(listener);
  };
}

export async function triggerPwaInstallPrompt(): Promise<
  "accepted" | "dismissed" | "unavailable"
> {
  if (!deferredInstallPrompt) {
    return "unavailable";
  }
  const promptEvent = deferredInstallPrompt;
  deferredInstallPrompt = null;
  notifyInstallListeners();
  await promptEvent.prompt();
  const choice = await promptEvent.userChoice;
  return choice.outcome;
}

export function resetPwaInstallPromptForTests(): void {
  deferredInstallPrompt = null;
  installCaptureInitialized = false;
  installListeners.clear();
}

export function urlBase64ToUint8Array(
  base64String: string,
): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  const buffer = new ArrayBuffer(rawData.length);
  const output = new Uint8Array(buffer);
  for (let i = 0; i < rawData.length; i += 1) {
    output[i] = rawData.charCodeAt(i);
  }
  return output;
}

export function arrayBufferToBase64Url(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

export function detectDeviceLabel(
  userAgent: string = typeof navigator !== "undefined"
    ? navigator.userAgent
    : "",
): string {
  if (!userAgent) {
    return "Browser";
  }
  let browser = "Browser";
  if (/Edg\/|EdgiOS\//.test(userAgent)) {
    browser = "Edge";
  } else if (/Firefox\/|FxiOS\//.test(userAgent)) {
    browser = "Firefox";
  } else if (/Chrome\/|CriOS\//.test(userAgent)) {
    browser = "Chrome";
  } else if (/Safari\//.test(userAgent)) {
    browser = "Safari";
  }

  let platform: string | null = null;
  if (/iPhone/i.test(userAgent)) {
    platform = "iPhone";
  } else if (/iPad/i.test(userAgent)) {
    platform = "iPad";
  } else if (/Android/i.test(userAgent)) {
    platform = "Android";
  } else if (/Macintosh|Mac OS X/i.test(userAgent)) {
    platform = "macOS";
  } else if (/Windows/i.test(userAgent)) {
    platform = "Windows";
  } else if (/Linux/i.test(userAgent)) {
    platform = "Linux";
  }

  return platform ? `${browser} on ${platform}` : browser;
}

function serviceWorkerUrl(): string {
  const base = import.meta.env.BASE_URL || "/";
  return `${base.endsWith("/") ? base : `${base}/`}sw.js`;
}

export async function registerWebPushServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (
    isCapacitorNative() ||
    typeof window === "undefined" ||
    typeof navigator === "undefined" ||
    !("serviceWorker" in navigator) ||
    window.isSecureContext === false
  ) {
    return null;
  }
  try {
    return await navigator.serviceWorker.register(serviceWorkerUrl(), {
      scope: import.meta.env.BASE_URL || "/",
    });
  } catch {
    return null;
  }
}

export async function getCurrentPushSubscription(): Promise<PushSubscription | null> {
  if (
    isCapacitorNative() ||
    typeof navigator === "undefined" ||
    !("serviceWorker" in navigator)
  ) {
    return null;
  }
  try {
    const registration = await navigator.serviceWorker.getRegistration(
      import.meta.env.BASE_URL || "/",
    );
    if (!registration?.pushManager) {
      return null;
    }
    return await registration.pushManager.getSubscription();
  } catch {
    return null;
  }
}

function sameApplicationServerKey(
  existing: PushSubscription,
  expected: Uint8Array,
): boolean {
  const current = existing.options?.applicationServerKey;
  if (!current) {
    return false;
  }
  const currentBytes = new Uint8Array(current);
  if (currentBytes.length !== expected.length) {
    return false;
  }
  for (let i = 0; i < expected.length; i += 1) {
    if (currentBytes[i] !== expected[i]) {
      return false;
    }
  }
  return true;
}

export async function subscribeCurrentBrowser(
  vapidPublicKey: string,
): Promise<WebPushSubscriptionCreateRequest> {
  if (getWebPushSupportState() === "native_app") {
    throw new Error(
      "Browser notifications are unavailable inside the native mobile app.",
    );
  }
  if (
    typeof Notification === "undefined" ||
    !("serviceWorker" in navigator) ||
    !("PushManager" in window)
  ) {
    throw new Error("This browser does not support Web Push notifications.");
  }

  let permission: NotificationPermission = Notification.permission;
  if (permission === "default") {
    permission = await Notification.requestPermission();
  }
  if (permission !== "granted") {
    throw new Error(
      "Notification permission was denied. Allow notifications in your browser settings and try again.",
    );
  }

  const registered = await registerWebPushServiceWorker();
  const registration = registered ?? (await navigator.serviceWorker.ready);
  if (!registration?.pushManager) {
    throw new Error("Could not initialize the notification service worker.");
  }

  const applicationServerKey = urlBase64ToUint8Array(vapidPublicKey);
  let subscription = await registration.pushManager.getSubscription();
  if (
    subscription &&
    !sameApplicationServerKey(subscription, applicationServerKey)
  ) {
    await subscription.unsubscribe();
    subscription = null;
  }
  if (!subscription) {
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey,
    });
  }

  const p256dhBuffer = subscription.getKey("p256dh");
  const authBuffer = subscription.getKey("auth");
  if (!p256dhBuffer || !authBuffer) {
    throw new Error(
      "Browser did not provide encryption keys for this push subscription.",
    );
  }

  return {
    endpoint: subscription.endpoint,
    p256dh: arrayBufferToBase64Url(p256dhBuffer),
    auth: arrayBufferToBase64Url(authBuffer),
    device_label: detectDeviceLabel(),
    client_type: isStandaloneDisplayMode() ? "pwa" : "browser",
  };
}

export async function unsubscribeCurrentBrowser(): Promise<void> {
  const existing = await getCurrentPushSubscription();
  if (existing) {
    try {
      await existing.unsubscribe();
    } catch {
      // Best-effort local unsubscribe; server removal is authoritative.
    }
  }
}
