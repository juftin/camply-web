import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { PNG } from "pngjs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Capacitor } from "@capacitor/core";
import {
  arrayBufferToBase64Url,
  detectDeviceLabel,
  detectWebPushEnvironment,
  getCurrentPushSubscription,
  getNotificationPermissionState,
  getWebPushSupportState,
  hasPwaInstallPrompt,
  initPwaInstallCapture,
  isIosBrowser,
  isStandaloneDisplayMode,
  registerWebPushServiceWorker,
  resetPwaInstallPromptForTests,
  subscribeCurrentBrowser,
  subscribePwaInstallPrompt,
  triggerPwaInstallPrompt,
  unsubscribeCurrentBrowser,
  urlBase64ToUint8Array,
  watchNotificationPermission,
} from "./web-push";

describe("web-push helpers", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("round-trips base64url bytes accurately", () => {
    const original = new Uint8Array([4, 255, 0, 128, 63, 62, 17, 42]);
    const encoded = arrayBufferToBase64Url(original.buffer);
    expect(encoded).not.toContain("+");
    expect(encoded).not.toContain("/");
    expect(encoded).not.toContain("=");
    expect(Array.from(urlBase64ToUint8Array(encoded))).toEqual(
      Array.from(original),
    );
  });

  it("detects iOS browsers including iPadOS desktop Safari", () => {
    expect(
      isIosBrowser(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1",
        5,
      ),
    ).toBe(true);
    expect(
      isIosBrowser(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15",
        5,
      ),
    ).toBe(true);
    expect(
      isIosBrowser(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15",
        0,
      ),
    ).toBe(false);
    expect(
      isIosBrowser("Mozilla/5.0 (Linux; Android 14) Chrome/130.0.0.0", 5),
    ).toBe(false);
  });

  it("derives readable browser and platform labels", () => {
    expect(
      detectDeviceLabel(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1",
      ),
    ).toBe("Safari on iPhone");
    expect(
      detectDeviceLabel(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/131.0.0.0 Safari/537.36",
      ),
    ).toBe("Chrome on macOS");
    expect(
      detectDeviceLabel(
        "Mozilla/5.0 (X11; Linux x86_64; rv:131.0) Gecko/20100101 Firefox/131.0",
      ),
    ).toBe("Firefox on Linux");
    expect(
      detectDeviceLabel(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Edg/131.0",
      ),
    ).toBe("Edge on Windows");
    expect(
      detectDeviceLabel(
        "Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) Safari/604.1",
      ),
    ).toBe("Safari on iPad");
    expect(
      detectWebPushEnvironment(
        "Mozilla/5.0 (Linux; Android 14) Gecko/131.0 Firefox/131.0",
        5,
        true,
      ),
    ).toEqual({
      browser: "firefox",
      platform: "android",
      deviceLabel: "Firefox on Android",
      isStandalone: true,
    });
    expect(
      detectWebPushEnvironment(
        "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Edg/131.0",
        0,
        false,
      ),
    ).toEqual({
      browser: "edge",
      platform: "windows",
      deviceLabel: "Edge on Windows",
      isStandalone: false,
    });
    expect(detectDeviceLabel("")).toBe("Browser");
  });

  it("detects iOS navigator.standalone display mode", () => {
    const nav = navigator as Navigator & { standalone?: boolean };
    const originalStandalone = nav.standalone;
    try {
      nav.standalone = true;
      expect(isStandaloneDisplayMode()).toBe(true);
    } finally {
      nav.standalone = originalStandalone;
    }
  });

  it("skips service worker registration and push inside Capacitor native WebViews", async () => {
    vi.spyOn(Capacitor, "isNativePlatform").mockReturnValue(true);
    expect(getWebPushSupportState()).toBe("native_app");
    expect(await registerWebPushServiceWorker()).toBeNull();
    await expect(subscribeCurrentBrowser("AAAA")).rejects.toThrow(/native/i);
  });

  it("reports ios_needs_install on non-standalone iOS Safari", () => {
    vi.spyOn(Capacitor, "isNativePlatform").mockReturnValue(false);
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue(
      "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1",
    );
    expect(isStandaloneDisplayMode()).toBe(false);
    expect(getWebPushSupportState()).toBe("ios_needs_install");
  });

  it("distinguishes Safari, Chrome, Edge, and in-app browsers on iOS and desktop", () => {
    expect(
      detectWebPushEnvironment(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
        5,
        false,
      ),
    ).toEqual({
      browser: "safari",
      platform: "ios",
      deviceLabel: "Safari on iPhone",
      isStandalone: false,
    });

    expect(
      detectWebPushEnvironment(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.0.0 Mobile/15E148 Safari/604.1",
        5,
        false,
      ),
    ).toEqual({
      browser: "chrome",
      platform: "ios",
      deviceLabel: "Chrome on iPhone",
      isStandalone: false,
    });

    expect(
      detectWebPushEnvironment(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
        5,
        false,
      ),
    ).toEqual({
      browser: "other",
      platform: "ios",
      deviceLabel: "Browser on iPhone",
      isStandalone: false,
    });

    expect(
      detectWebPushEnvironment(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
        0,
        false,
      ),
    ).toEqual({
      browser: "safari",
      platform: "macos",
      deviceLabel: "Safari on macOS",
      isStandalone: false,
    });
  });

  it("captures beforeinstallprompt and invokes the native install prompt", async () => {
    resetPwaInstallPromptForTests();
    vi.spyOn(Capacitor, "isNativePlatform").mockReturnValue(false);
    const onUpdate = vi.fn();
    const unsub = subscribePwaInstallPrompt(onUpdate);
    initPwaInstallCapture();

    expect(hasPwaInstallPrompt()).toBe(false);

    const prompt = vi.fn().mockResolvedValue(undefined);
    const event = new Event("beforeinstallprompt", { cancelable: true });
    Object.assign(event, {
      prompt,
      userChoice: Promise.resolve({ outcome: "accepted" }),
    });
    window.dispatchEvent(event);

    expect(event.defaultPrevented).toBe(true);
    expect(hasPwaInstallPrompt()).toBe(true);
    expect(onUpdate).toHaveBeenCalledTimes(1);

    const outcome = await triggerPwaInstallPrompt();
    expect(outcome).toBe("accepted");
    expect(prompt).toHaveBeenCalledOnce();
    expect(hasPwaInstallPrompt()).toBe(false);

    // appinstalled clears any newly captured deferred prompt
    window.dispatchEvent(
      new Event("beforeinstallprompt", { cancelable: true }),
    );
    expect(hasPwaInstallPrompt()).toBe(true);
    window.dispatchEvent(new Event("appinstalled"));
    expect(hasPwaInstallPrompt()).toBe(false);

    unsub();
    resetPwaInstallPromptForTests();
  });

  it("subscribes to navigator.permissions notification changes when supported", async () => {
    const listeners = new Map<string, () => void>();
    const status = {
      addEventListener: vi.fn((name: string, fn: () => void) => {
        listeners.set(name, fn);
      }),
      removeEventListener: vi.fn((name: string) => {
        listeners.delete(name);
      }),
    };
    const originalPermissions = navigator.permissions;
    Object.defineProperty(navigator, "permissions", {
      configurable: true,
      value: { query: vi.fn().mockResolvedValue(status) },
    });

    try {
      const onChange = vi.fn();
      const cleanup = watchNotificationPermission(onChange);
      await Promise.resolve();
      listeners.get("change")?.();
      expect(onChange).toHaveBeenCalledOnce();
      cleanup();
      expect(status.removeEventListener).toHaveBeenCalledWith(
        "change",
        expect.any(Function),
      );
    } finally {
      Object.defineProperty(navigator, "permissions", {
        configurable: true,
        value: originalPermissions,
      });
    }
  });

  it("returns unavailable when triggering PWA install prompt before capture", async () => {
    resetPwaInstallPromptForTests();
    expect(await triggerPwaInstallPrompt()).toBe("unavailable");
  });

  it("handles service worker registration, lookup, subscription lifecycle, VAPID rotation, and unsubscribe", async () => {
    const originalSW = Object.getOwnPropertyDescriptor(
      navigator,
      "serviceWorker",
    );
    const originalNotification = globalThis.Notification;
    const originalPushManager = (window as { PushManager?: unknown })
      .PushManager;
    const originalSecure = Object.getOwnPropertyDescriptor(
      window,
      "isSecureContext",
    );

    const vapidBytes = new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8]);
    const otherVapidBytes = new Uint8Array([9, 9, 9, 9, 9, 9, 9, 9]);
    const vapidKey = arrayBufferToBase64Url(vapidBytes.buffer);
    const p256dhBytes = new Uint8Array([10, 20, 30, 40]);
    const authBytes = new Uint8Array([50, 60, 70, 80]);

    const makeSub = (
      endpoint: string,
      serverKey: ArrayBuffer | null,
      withKeys = true,
    ) => ({
      endpoint,
      options: { applicationServerKey: serverKey },
      unsubscribe: vi.fn().mockResolvedValue(true),
      getKey: vi.fn((name: string) => {
        if (!withKeys) return null;
        return name === "p256dh" ? p256dhBytes.buffer : authBytes.buffer;
      }),
    });

    try {
      // Insecure context skips service worker registration and reports unsupported
      Object.defineProperty(window, "isSecureContext", {
        configurable: true,
        value: false,
      });
      expect(await registerWebPushServiceWorker()).toBeNull();
      expect(getWebPushSupportState()).toBe("unsupported");

      // Secure context with full Web Push support
      Object.defineProperty(window, "isSecureContext", {
        configurable: true,
        value: true,
      });
      const getSubscription = vi.fn().mockResolvedValue(null);
      const subscribe = vi.fn();
      const registration = {
        pushManager: { getSubscription, subscribe },
      };
      const register = vi.fn().mockResolvedValue(registration);
      const getRegistration = vi.fn().mockResolvedValue(registration);

      Object.defineProperty(navigator, "serviceWorker", {
        configurable: true,
        value: {
          register,
          getRegistration,
          ready: Promise.resolve(registration),
        },
      });
      (window as { PushManager?: unknown }).PushManager = function () {};
      const requestPermission = vi.fn().mockResolvedValue("granted");
      Object.defineProperty(globalThis, "Notification", {
        configurable: true,
        value: { permission: "default", requestPermission },
      });

      expect(getWebPushSupportState()).toBe("supported");
      expect(await registerWebPushServiceWorker()).toBe(registration);
      expect(await getCurrentPushSubscription()).toBeNull();

      // Re-subscribes when existing subscription has a mismatched VAPID key
      const staleSub = makeSub(
        "https://push.example/old",
        otherVapidBytes.buffer,
      );
      const freshSub = makeSub("https://push.example/new", vapidBytes.buffer);
      getSubscription.mockResolvedValueOnce(staleSub);
      subscribe.mockResolvedValueOnce(freshSub);

      const created = await subscribeCurrentBrowser(vapidKey);
      expect(requestPermission).toHaveBeenCalledOnce();
      expect(staleSub.unsubscribe).toHaveBeenCalledOnce();
      expect(subscribe).toHaveBeenCalledWith(
        expect.objectContaining({ userVisibleOnly: true }),
      );
      expect(created).toEqual({
        endpoint: "https://push.example/new",
        p256dh: arrayBufferToBase64Url(p256dhBytes.buffer),
        auth: arrayBufferToBase64Url(authBytes.buffer),
        device_label: expect.any(String),
        client_type: "browser",
      });

      // Marks standalone Home Screen launches as PWA enrollments
      Object.defineProperty(navigator, "standalone", {
        configurable: true,
        value: true,
      });
      getSubscription.mockResolvedValueOnce(freshSub);
      const pwaCreated = await subscribeCurrentBrowser(vapidKey);
      expect(pwaCreated.client_type).toBe("pwa");
      Object.defineProperty(navigator, "standalone", {
        configurable: true,
        value: undefined,
      });

      // Reuses existing subscription when VAPID key matches
      subscribe.mockClear();
      Object.defineProperty(globalThis, "Notification", {
        configurable: true,
        value: { permission: "granted", requestPermission },
      });
      getSubscription.mockResolvedValueOnce(freshSub);
      const reused = await subscribeCurrentBrowser(vapidKey);
      expect(reused.endpoint).toBe("https://push.example/new");
      expect(subscribe).not.toHaveBeenCalled();

      // Throws when browser omits encryption keys
      getSubscription.mockResolvedValueOnce(
        makeSub("https://push.example/nokeys", vapidBytes.buffer, false),
      );
      await expect(subscribeCurrentBrowser(vapidKey)).rejects.toThrow(
        /encryption keys/i,
      );

      // Throws when permission is denied
      Object.defineProperty(globalThis, "Notification", {
        configurable: true,
        value: { permission: "denied", requestPermission },
      });
      await expect(subscribeCurrentBrowser(vapidKey)).rejects.toThrow(
        /permission was denied/i,
      );

      // Unsubscribes current browser and tolerates local unsubscribe failures
      const failingSub = makeSub("https://push.example/err", vapidBytes.buffer);
      failingSub.unsubscribe.mockRejectedValueOnce(new Error("sw error"));
      getSubscription.mockResolvedValueOnce(failingSub);
      await expect(unsubscribeCurrentBrowser()).resolves.toBeUndefined();
      expect(failingSub.unsubscribe).toHaveBeenCalledOnce();

      // Registration errors return null cleanly
      register.mockRejectedValueOnce(new Error("blocked"));
      expect(await registerWebPushServiceWorker()).toBeNull();
      getRegistration.mockRejectedValueOnce(new Error("blocked"));
      expect(await getCurrentPushSubscription()).toBeNull();

      // Denied permission reflects in getWebPushSupportState and getNotificationPermissionState
      expect(getWebPushSupportState()).toBe("denied");
      expect(getNotificationPermissionState()).toBe("denied");

      // Service worker registration without pushManager throws descriptive error
      Object.defineProperty(globalThis, "Notification", {
        configurable: true,
        value: { permission: "granted", requestPermission },
      });
      register.mockResolvedValueOnce({});
      Object.defineProperty(navigator, "serviceWorker", {
        configurable: true,
        value: {
          register,
          getRegistration: vi.fn().mockResolvedValue({}),
          ready: Promise.resolve({}),
        },
      });
      expect(await getCurrentPushSubscription()).toBeNull();
      await expect(subscribeCurrentBrowser(vapidKey)).rejects.toThrow(
        /Could not initialize the notification service worker/i,
      );

      // Missing applicationServerKey or different key length triggers resubscribe
      const shortKeyBytes = new Uint8Array([1, 2]);
      const noKeySub = makeSub("https://push.example/nokey", null);
      const shortKeySub = makeSub(
        "https://push.example/short",
        shortKeyBytes.buffer,
      );
      Object.defineProperty(navigator, "serviceWorker", {
        configurable: true,
        value: {
          register: vi.fn().mockResolvedValue(registration),
          getRegistration,
          ready: Promise.resolve(registration),
        },
      });
      getSubscription.mockResolvedValueOnce(noKeySub);
      subscribe.mockResolvedValueOnce(freshSub);
      await subscribeCurrentBrowser(vapidKey);
      expect(noKeySub.unsubscribe).toHaveBeenCalledOnce();

      getSubscription.mockResolvedValueOnce(shortKeySub);
      subscribe.mockResolvedValueOnce(freshSub);
      await subscribeCurrentBrowser(vapidKey);
      expect(shortKeySub.unsubscribe).toHaveBeenCalledOnce();

      // Missing PushManager throws unsupported error
      delete (window as { PushManager?: unknown }).PushManager;
      await expect(subscribeCurrentBrowser(vapidKey)).rejects.toThrow(
        /does not support Web Push/i,
      );
    } finally {
      if (originalSW) {
        Object.defineProperty(navigator, "serviceWorker", originalSW);
      } else {
        delete (navigator as { serviceWorker?: unknown }).serviceWorker;
      }
      Object.defineProperty(globalThis, "Notification", {
        configurable: true,
        value: originalNotification,
      });
      if (originalPushManager === undefined) {
        delete (window as { PushManager?: unknown }).PushManager;
      } else {
        (window as { PushManager?: unknown }).PushManager = originalPushManager;
      }
      if (originalSecure) {
        Object.defineProperty(window, "isSecureContext", originalSecure);
      }
    }
  });
});

describe("public/sw.js service worker", () => {
  function loadServiceWorker(scope = "https://camply.rocks/") {
    const swPath = path.resolve(import.meta.dirname, "../public/sw.js");
    const source = readFileSync(swPath, "utf8");
    const listeners = new Map<string, (event: unknown) => void>();
    const showNotification = vi.fn().mockResolvedValue(undefined);
    const matchAll = vi.fn().mockResolvedValue([]);
    const openWindow = vi.fn().mockResolvedValue(undefined);
    const skipWaiting = vi.fn();
    const claim = vi.fn().mockResolvedValue(undefined);

    const selfMock = {
      location: new URL(scope),
      registration: { scope, showNotification },
      clients: { matchAll, openWindow, claim },
      skipWaiting,
      addEventListener: (name: string, fn: (event: unknown) => void) => {
        listeners.set(name, fn);
      },
    };

    vm.runInNewContext(source, { self: selfMock, URL });
    return {
      listeners,
      showNotification,
      matchAll,
      openWindow,
      skipWaiting,
      claim,
    };
  }

  it("does not register a fetch listener so API/docs/static traffic stays untouched", () => {
    const sw = loadServiceWorker();
    expect(sw.listeners.has("fetch")).toBe(false);
    expect(sw.listeners.has("push")).toBe(true);
    expect(sw.listeners.has("notificationclick")).toBe(true);
  });

  it("displays a native notification from JSON push payloads with safe routing metadata", async () => {
    const sw = loadServiceWorker("https://camply.rocks/");
    const waitPromises: Promise<unknown>[] = [];
    sw.listeners.get("push")?.({
      data: {
        json: () => ({
          title: "1 new campsite: Upper Pines",
          body: "Site 42 is available.",
          data: {
            url: "/dashboard/scans/scan-99#results",
            scan_id: "scan-99",
          },
        }),
      },
      waitUntil: (p: Promise<unknown>) => waitPromises.push(p),
    });
    await Promise.all(waitPromises);
    expect(sw.showNotification).toHaveBeenCalledWith(
      "1 new campsite: Upper Pines",
      expect.objectContaining({
        body: "Site 42 is available.",
        icon: "https://camply.rocks/icons/notification-icon-192.png",
        badge: "https://camply.rocks/icons/badge-96.png",
        tag: "camply-scan-scan-99",
        renotify: true,
        data: {
          url: "https://camply.rocks/dashboard/scans/scan-99#results",
          scan_id: "scan-99",
        },
      }),
    );
  });

  it("ships a transparent 192x192 notification-icon-192.png asset without an opaque white backdrop", () => {
    const iconPath = path.resolve(
      import.meta.dirname,
      "../public/icons/notification-icon-192.png",
    );
    const png = PNG.sync.read(readFileSync(iconPath));
    expect(png.width).toBe(192);
    expect(png.height).toBe(192);
    expect(png.alpha).toBe(true);
    // Corner pixel must be fully transparent so dark-mode notifications don't show a white square.
    expect(png.data[3]).toBe(0);
  });

  it("ships a transparent monochrome badge-96.png asset for Android status-bar masking", () => {
    const badgePath = path.resolve(
      import.meta.dirname,
      "../public/icons/badge-96.png",
    );
    const png = PNG.sync.read(readFileSync(badgePath));
    expect(png.width).toBe(96);
    expect(png.height).toBe(96);
    expect(png.alpha).toBe(true);

    let transparentPixels = 0;
    let opaquePixels = 0;
    for (let i = 0; i < png.data.length; i += 4) {
      const r = png.data[i];
      const g = png.data[i + 1];
      const b = png.data[i + 2];
      const a = png.data[i + 3];
      if (a === 0) {
        transparentPixels += 1;
      } else {
        if (a === 255) {
          opaquePixels += 1;
        }
        expect([r, g, b]).toEqual([255, 255, 255]);
      }
    }
    expect(transparentPixels).toBeGreaterThan(0);
    expect(opaquePixels).toBeGreaterThan(0);

    // Corners must stay transparent so Android does not render a solid square.
    for (const [x, y] of [
      [0, 0],
      [png.width - 1, 0],
      [0, png.height - 1],
      [png.width - 1, png.height - 1],
    ]) {
      const idx = (y * png.width + x) * 4;
      expect(png.data[idx + 3]).toBe(0);
    }
  });

  it("focuses and navigates an existing Camply window on notificationclick", async () => {
    const sw = loadServiceWorker("https://camply.rocks/");
    const focus = vi.fn().mockResolvedValue(undefined);
    const navigate = vi.fn().mockResolvedValue({ focus });
    sw.matchAll.mockResolvedValue([
      { url: "https://camply.rocks/", navigate, focus },
    ]);
    const close = vi.fn();
    const waitPromises: Promise<unknown>[] = [];

    sw.listeners.get("notificationclick")?.({
      notification: {
        close,
        data: { url: "/dashboard/scans/scan-42#results" },
      },
      waitUntil: (p: Promise<unknown>) => waitPromises.push(p),
    });
    await Promise.all(waitPromises);
    expect(close).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledWith(
      "https://camply.rocks/dashboard/scans/scan-42#results",
    );
    expect(focus).toHaveBeenCalledOnce();
    expect(sw.openWindow).not.toHaveBeenCalled();
  });

  it("rejects cross-origin and protocol-relative URLs and falls back to scope", async () => {
    const sw = loadServiceWorker("https://camply.rocks/");
    for (const unsafeUrl of [
      "https://evil.example/phish",
      "//evil.example/phish",
      "javascript:alert(1)",
    ]) {
      sw.openWindow.mockClear();
      const waitPromises: Promise<unknown>[] = [];
      sw.listeners.get("notificationclick")?.({
        notification: {
          close: vi.fn(),
          data: { url: unsafeUrl },
        },
        waitUntil: (p: Promise<unknown>) => waitPromises.push(p),
      });
      await Promise.all(waitPromises);
      expect(sw.openWindow).toHaveBeenCalledWith("https://camply.rocks/");
    }
  });
});
