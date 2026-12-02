import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Capacitor } from "@capacitor/core";
import {
  arrayBufferToBase64Url,
  detectDeviceLabel,
  detectWebPushEnvironment,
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
    expect(detectDeviceLabel("")).toBe("Browser");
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
        icon: "https://camply.rocks/icons/icon-192.png",
        tag: "camply-scan-scan-99",
        data: {
          url: "https://camply.rocks/dashboard/scans/scan-99#results",
          scan_id: "scan-99",
        },
      }),
    );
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
