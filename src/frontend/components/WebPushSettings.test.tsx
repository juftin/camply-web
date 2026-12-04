import { act, render, screen, waitFor } from "@testing-library/react";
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
  created_at: "not-a-valid-date",
  last_used_at: "2026-10-10T12:00:00Z",
};

function renderPanel(
  props: {
    subscriptions?: WebPushSubscriptionItem[];
    isLoading?: boolean;
    loadError?: unknown;
    savedProvider?: "pushover" | "ntfy" | "web_push";
  } = {},
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <WebPushSettings
        subscriptions={props.subscriptions ?? []}
        isLoading={props.isLoading ?? false}
        loadError={props.loadError ?? null}
        savedProvider={props.savedProvider ?? "web_push"}
      />
    </QueryClientProvider>,
  );
}

describe("WebPushSettings", () => {
  let installListener: (() => void) | null = null;

  beforeEach(() => {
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
      savedProvider: "pushover",
    });

    // Subscribe error surfaces alert
    await user.click(
      screen.getByRole("button", {
        name: /Enable notifications on this device/i,
      }),
    );
    expect(await screen.findByText("Permission dismissed")).toBeInTheDocument();

    // Subscribe success when savedProvider !== web_push reminds user to save settings
    await user.click(
      screen.getByRole("button", {
        name: /Enable notifications on this device/i,
      }),
    );
    expect(
      await screen.findByText(/Click Save notification settings below/i),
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
          savedProvider="web_push"
        />
      </QueryClientProvider>,
    );
    expect(screen.getByText(/Loading registered devices/i)).toBeInTheDocument();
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
});
