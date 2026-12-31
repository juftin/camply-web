import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { WebPushSettings } from "@/components/WebPushSettings";
import * as api from "@/lib/api";
import * as webPush from "@/lib/web-push";
import type { WebPushSubscriptionItem } from "@/lib/structs";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  getWebPushConfig: vi.fn(),
  registerWebPushSubscription: vi.fn(),
  deleteWebPushSubscription: vi.fn(),
}));

vi.mock("@/lib/web-push", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/web-push")>()),
  detectWebPushEnvironment: vi.fn(),
  getWebPushSupportState: vi.fn(),
  getNotificationPermissionState: vi.fn(),
  hasPwaInstallPrompt: vi.fn(),
  initPwaInstallCapture: vi.fn(),
  subscribePwaInstallPrompt: vi.fn(),
  watchNotificationPermission: vi.fn(),
  getCurrentPushSubscription: vi.fn(),
  subscribeCurrentBrowser: vi.fn(),
  unsubscribeCurrentBrowser: vi.fn(),
  triggerPwaInstallPrompt: vi.fn(),
}));

const sampleSub: WebPushSubscriptionItem = {
  id: "sub-1",
  endpoint: "https://push.example/device-1",
  device_label: "Chrome on macOS",
  client_type: "browser",
  created_at: "not-a-valid-date",
  last_used_at: "2026-10-10T12:00:00Z",
};

function renderPanel(
  props: {
    subscriptions?: WebPushSubscriptionItem[];
    nativeAccount?: string;
    isLoading?: boolean;
    loadError?: unknown;
    isEnabled?: boolean;
  } = {},
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <WebPushSettings
        subscriptions={props.subscriptions ?? []}
        nativeAccount={props.nativeAccount}
        isLoading={props.isLoading ?? false}
        loadError={props.loadError ?? null}
        isEnabled={props.isEnabled ?? true}
      />
    </QueryClientProvider>,
  );
}

describe("WebPushSettings", () => {
  let installListener: (() => void) | null = null;

  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    installListener = null;
    vi.mocked(webPush.detectWebPushEnvironment).mockReturnValue({
      browser: "chrome",
      platform: "macos",
      deviceLabel: "Chrome on macOS",
      isStandalone: false,
    });
    vi.mocked(webPush.getWebPushSupportState).mockReturnValue("supported");
    vi.mocked(webPush.getNotificationPermissionState).mockReturnValue(
      "default",
    );
    vi.mocked(webPush.hasPwaInstallPrompt).mockReturnValue(false);
    vi.mocked(webPush.subscribePwaInstallPrompt).mockImplementation((fn) => {
      installListener = fn;
      return vi.fn();
    });
    vi.mocked(webPush.watchNotificationPermission).mockReturnValue(vi.fn());
    vi.mocked(webPush.getCurrentPushSubscription).mockResolvedValue(null);
  });

  it("enables browser notifications, surfaces subscribe errors, and handles device removal + errors", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getWebPushConfig).mockResolvedValue({
      vapid_public_key: "vapid-key",
    });
    vi.mocked(webPush.subscribeCurrentBrowser)
      .mockRejectedValueOnce(new Error("Permission dismissed"))
      .mockResolvedValueOnce({
        endpoint: "https://push.example/device-1",
        p256dh: "k",
        auth: "a",
        device_label: "Chrome on macOS",
      });
    vi.mocked(api.registerWebPushSubscription).mockResolvedValue(sampleSub);
    vi.mocked(webPush.getCurrentPushSubscription).mockResolvedValue(null);

    const { rerender } = renderPanel({
      subscriptions: [sampleSub],
      isEnabled: false,
    });

    // Paused state explains how to resume enrolled devices
    expect(screen.getByText("Devices enrolled (paused)")).toBeInTheDocument();

    // Subscribe error surfaces alert
    await user.click(
      screen.getByRole("button", {
        name: /enable notifications on this device/i,
      }),
    );
    expect(await screen.findByText("Permission dismissed")).toBeInTheDocument();

    // Subscribe success reports immediate enrollment without needing a second save button
    await user.click(
      screen.getByRole("button", {
        name: /enable notifications on this device/i,
      }),
    );
    expect(
      await screen.findByText("Notifications enabled on this device."),
    ).toBeInTheDocument();

    // Remove device: first fails with error, then succeeds and unsubscribes browser
    vi.mocked(api.deleteWebPushSubscription)
      .mockRejectedValueOnce(new Error("Delete failed"))
      .mockResolvedValueOnce(undefined);
    const removeBtn = screen.getByRole("button", { name: /Remove/i });
    await user.click(removeBtn);
    expect(await screen.findByText("Delete failed")).toBeInTheDocument();

    await user.click(removeBtn);
    await waitFor(() => {
      expect(webPush.unsubscribeCurrentBrowser).toHaveBeenCalledOnce();
      expect(screen.getByText("Device removed.")).toBeInTheDocument();
    });

    // Re-render in loading and loadError states
    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <WebPushSettings
          subscriptions={[]}
          isLoading={true}
          loadError={null}
          isEnabled={true}
        />
      </QueryClientProvider>,
    );
    expect(
      screen.getAllByText(/Loading registered devices/i).length,
    ).toBeGreaterThanOrEqual(1);
  });

  it.each([
    [
      "macOS Safari denied",
      {
        browser: "safari" as const,
        platform: "macos" as const,
        deviceLabel: "Safari on macOS",
        isStandalone: false,
      },
      /Safari → Settings → Websites → Notifications/i,
    ],
    [
      "desktop Chrome denied",
      {
        browser: "chrome" as const,
        platform: "linux" as const,
        deviceLabel: "Chrome on Linux",
        isStandalone: false,
      },
      /Click the site settings icon next to your address bar/i,
    ],
  ])(
    "renders platform-specific denied guidance for %s",
    (_name, env, pattern) => {
      vi.mocked(webPush.detectWebPushEnvironment).mockReturnValue(env);
      vi.mocked(webPush.getWebPushSupportState).mockReturnValue("denied");
      vi.mocked(webPush.getNotificationPermissionState).mockReturnValue(
        "denied",
      );

      renderPanel();
      expect(screen.getByRole("alert")).toHaveTextContent(pattern);
    },
  );

  it("handles PWA install prompt activation, accepted feedback, and install errors", async () => {
    const user = userEvent.setup();
    vi.mocked(webPush.detectWebPushEnvironment).mockReturnValue({
      browser: "chrome",
      platform: "android",
      deviceLabel: "Chrome on Android",
      isStandalone: false,
    });
    vi.mocked(webPush.triggerPwaInstallPrompt)
      .mockResolvedValueOnce("accepted")
      .mockRejectedValueOnce(new Error("Install failed"));

    vi.mocked(webPush.getCurrentPushSubscription).mockResolvedValue({
      endpoint: sampleSub.endpoint,
    } as PushSubscription);
    renderPanel({ subscriptions: [sampleSub] });
    expect(
      await screen.findByText(/even when Camply is closed/i),
    ).toBeInTheDocument();

    // Dynamic beforeinstallprompt notification shows the Install button
    vi.mocked(webPush.hasPwaInstallPrompt).mockReturnValue(true);
    act(() => {
      installListener?.();
    });

    const installBtn = await screen.findByRole("button", {
      name: /Install Camply app/i,
    });
    await user.click(installBtn);
    expect(
      await screen.findByText("Camply app installed on this device."),
    ).toBeInTheDocument();

    await user.click(installBtn);
    expect(await screen.findByText("Install failed")).toBeInTheDocument();
  });

  it.each([false, true])(
    "offers hosted native enrollment only with a shared capability (%s)",
    async (nativePush) => {
      const endpoint =
        "https://relay.example.test/api/push/v1/push/" + "a".repeat(32);
      const replies: Record<string, unknown> = {
        capabilities: { version: 1, nativePush },
        reconcilePush: { subscriptionId: null },
        preparePush: {
          enrollmentId: "test-enrollment",
          endpoint,
          p256dh: "k",
          auth: "a",
          deviceLabel: "Camply",
        },
        commitPush: { ok: true },
      };
      const postMessage = vi.fn(async (message: string) => {
        const { requestId, operation } = JSON.parse(message);
        return JSON.stringify({ requestId, result: replies[operation] });
      });
      vi.stubGlobal("webkit", {
        messageHandlers: { camplyNative: { postMessage } },
      });
      vi.mocked(api.getWebPushConfig).mockResolvedValue({
        vapid_public_key: "vapid",
      });
      vi.mocked(api.registerWebPushSubscription).mockResolvedValue({
        ...sampleSub,
        endpoint,
        client_type: "mobile_app",
      });
      try {
        renderPanel({ nativeAccount: "user-1" });
        const name = "Enable notifications on this device";
        const mobile = within(
          screen.getByRole("region", { name: "Mobile App notifications" }),
        );
        expect(mobile.queryByText(/unavailable in this build/)).toBeNull();
        vi.stubGlobal("camplyNativeDocument", "current-document");
        window.dispatchEvent(new Event("camply-native-ready"));
        const browser = within(
          screen.getByRole("region", { name: "Browser & PWA notifications" }),
        );
        expect(browser.getByRole("button", { name })).toBeVisible();
        if (nativePush) {
          await userEvent.click(await mobile.findByRole("button", { name }));
          await waitFor(() =>
            expect(api.registerWebPushSubscription).toHaveBeenCalledWith(
              expect.objectContaining({ endpoint, client_type: "mobile_app" }),
              "user-1",
            ),
          );
        } else {
          expect(
            await mobile.findByText(/unavailable in this build/),
          ).toBeVisible();
          expect(
            mobile.queryByRole("button", { name }),
          ).not.toBeInTheDocument();
          expect(api.registerWebPushSubscription).not.toHaveBeenCalled();
        }
      } finally {
        vi.unstubAllGlobals();
      }
    },
  );

  it("shows prominent Mobile App enrolled status and Refresh button in native app mode", async () => {
    vi.stubGlobal("camplyNativeDocument", "current-document");
    vi.stubGlobal("webkit", {
      messageHandlers: {
        camplyNative: {
          postMessage: async (message: string) => {
            const { requestId, operation } = JSON.parse(message);
            const result =
              operation === "capabilities"
                ? { version: 1, nativePush: true }
                : { subscriptionId: "sub-native" };
            return JSON.stringify({ requestId, result });
          },
        },
      },
    });

    const nativeSub: WebPushSubscriptionItem = {
      id: "sub-native",
      endpoint:
        "https://relay.example.test/api/push/v1/push/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      device_label: "Camply on iOS",
      client_type: "mobile_app",
      created_at: "2026-12-01T12:00:00Z",
      last_used_at: null,
    };
    const pwaSub: WebPushSubscriptionItem = {
      id: "sub-pwa",
      endpoint: "https://push.example.test/pwa-1",
      device_label: "Safari on iPhone",
      client_type: "pwa",
      created_at: "2026-12-02T12:00:00Z",
      last_used_at: null,
    };

    renderPanel({
      nativeAccount: "user-1",
      subscriptions: [nativeSub, pwaSub],
    });

    expect(
      await screen.findByText("Enrolled in Mobile App notifications"),
    ).toBeInTheDocument();
    expect(screen.getByText("Also enrolled in PWA (1).")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Refresh device registration/i }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Mobile App").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("This device").length).toBeGreaterThanOrEqual(2);
  });

  it.each(["capabilities", "reconcilePush"])(
    "identifies the current phone when the app foregrounds during a failing %s lookup",
    async (failingOperation) => {
      let rejectLookup!: (error: Error) => void;
      const pending = new Promise<never>((_resolve, reject) => {
        rejectLookup = reject;
      });
      const failLookup = vi.fn().mockReturnValueOnce(pending);
      vi.stubGlobal("camplyNativeDocument", "current-document");
      vi.stubGlobal("webkit", {
        messageHandlers: {
          camplyNative: {
            postMessage: async (message: string) => {
              const { requestId, operation } = JSON.parse(message);
              const result =
                operation === "capabilities"
                  ? { version: 1, nativePush: true }
                  : { subscriptionId: "sub-native" };
              if (operation === failingOperation) await failLookup();
              return JSON.stringify({ requestId, result });
            },
          },
        },
      });

      renderPanel({
        nativeAccount: "user-1",
        subscriptions: [
          {
            ...sampleSub,
            id: "sub-native",
            device_label: "Camply on iOS",
            client_type: "mobile_app",
          },
        ],
      });
      await waitFor(() => expect(failLookup).toHaveBeenCalledOnce());
      const devices = screen.getByRole("region", {
        name: "Mobile App notifications",
      });
      expect(
        within(devices).queryByText("This device"),
      ).not.toBeInTheDocument();

      await act(async () => {
        document.dispatchEvent(new Event("visibilitychange"));
        rejectLookup(new Error("Lookup timed out"));
      });

      expect(
        await within(devices).findByText("This device"),
      ).toBeInTheDocument();
    },
  );

  it("distinguishes Mobile App, PWA, and expired enrollments on desktop browser and demotes extra CTA", () => {
    const mobileSub: WebPushSubscriptionItem = {
      id: "sub-mobile",
      endpoint:
        "https://relay.example.test/api/push/v1/push/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      device_label: "Camply on iOS",
      client_type: "mobile_app",
      created_at: "2026-12-01T12:00:00Z",
      last_used_at: null,
    };
    const pwaSub: WebPushSubscriptionItem = {
      id: "sub-pwa",
      endpoint: "https://push.example.test/pwa-2",
      device_label: "Safari on iPhone",
      client_type: "pwa",
      created_at: "2026-12-02T12:00:00Z",
      last_used_at: null,
    };
    const expiredSub: WebPushSubscriptionItem = {
      id: "sub-expired",
      endpoint: "https://push.example.test/old",
      device_label: "Firefox on Linux",
      client_type: "browser",
      created_at: "2026-11-01T12:00:00Z",
      last_used_at: null,
      expired_at: "2026-12-10T12:00:00Z",
    };

    renderPanel({ subscriptions: [mobileSub, pwaSub, expiredSub] });

    expect(
      screen.getByText("Already enrolled in Mobile App & PWA notifications"),
    ).toBeInTheDocument();
    expect(screen.getByText("1 Mobile App · 1 PWA")).toBeInTheDocument();
    expect(screen.getByText("Expired")).toBeInTheDocument();
    expect(
      screen.getByText(/Registration expired — re-enable notifications/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: /Also enable notifications on this device/i,
      }),
    ).toBeInTheDocument();
  });

  it("collapses iOS PWA install instructions when already enrolled in Mobile App notifications", () => {
    vi.mocked(webPush.getWebPushSupportState).mockReturnValue(
      "ios_needs_install",
    );
    vi.mocked(webPush.detectWebPushEnvironment).mockReturnValue({
      browser: "safari",
      platform: "ios",
      deviceLabel: "Safari on iPhone",
      isStandalone: false,
    });

    const mobileSub: WebPushSubscriptionItem = {
      id: "sub-mobile",
      endpoint:
        "https://relay.example.test/api/push/v1/push/cccccccccccccccccccccccccccccccc",
      device_label: "Camply on iOS",
      client_type: "mobile_app",
      created_at: "2026-12-01T12:00:00Z",
      last_used_at: null,
    };

    renderPanel({ subscriptions: [mobileSub] });

    expect(
      screen.getByText("Already enrolled in Mobile App notifications"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/You don’t need to install the Home Screen PWA/i),
    ).toBeInTheDocument();
    const disclosure = screen
      .getByText("Also want Home Screen PWA notifications on this device?")
      .closest("details");
    expect(disclosure).not.toBeNull();
    expect(disclosure).not.toHaveAttribute("open");
  });
});
