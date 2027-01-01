import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationSettings } from "./NotificationSettings";
import {
  deleteWebPushSubscription,
  getWebPushConfig,
  listWebPushSubscriptions,
  registerWebPushSubscription,
  sendTestNotification,
  updateMe,
} from "@/lib/api";
import type { MeResponse, NotificationProvider } from "@/lib/structs";
import * as webPush from "@/lib/web-push";

vi.mock("@/lib/api", () => ({
  updateMe: vi.fn().mockResolvedValue({}),
  sendTestNotification: vi
    .fn()
    .mockResolvedValue({ status: "sent", provider: "ntfy" }),
  getWebPushConfig: vi
    .fn()
    .mockResolvedValue({ vapid_public_key: "BTestVapidPublicKey" }),
  listWebPushSubscriptions: vi.fn().mockResolvedValue({ items: [] }),
  registerWebPushSubscription: vi.fn().mockResolvedValue({
    id: "sub-1",
    endpoint: "https://push.example.test/sub-1",
    device_label: "Chrome on macOS",
    client_type: "browser",
    user_agent: "Chrome",
    created_at: "2026-12-01T12:00:00Z",
    last_used_at: null,
  }),
  deleteWebPushSubscription: vi.fn().mockResolvedValue(undefined),
  getApiErrorMessage: (err: unknown) =>
    err instanceof Error ? err.message : "Error",
  shouldRetryProtectedQuery: () => false,
}));

const renderSettings = (
  overrides: Partial<MeResponse> = {},
  props: {
    canTest?: boolean;
    testDisabledReason?: string;
    onConfigured?: () => void;
    refresh?: () => Promise<void>;
  } = {},
) => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const view = (userUpdates: Partial<MeResponse> = {}) => (
    <QueryClientProvider client={client}>
      <NotificationSettings
        refresh={props.refresh ?? vi.fn().mockResolvedValue(undefined)}
        canTest={props.canTest}
        testDisabledReason={props.testDisabledReason}
        onConfigured={props.onConfigured}
        user={{
          id: "1234567a-abcd-1234-1234-123456789abc",
          email: "review@example.test",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: null,
          notification_providers: ["ntfy"],
          ntfy_topic: "camply-1234567",
          ntfy_server_url: "https://old.example.test",
          ntfy_access_token: "synthetic-old-token",
          ...overrides,
          ...userUpdates,
        }}
      />
    </QueryClientProvider>
  );
  const result = render(view());
  return {
    ...result,
    refreshUser: (userUpdates: Partial<MeResponse>) =>
      result.rerender(view(userUpdates)),
  };
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(listWebPushSubscriptions).mockResolvedValue({ items: [] });
  vi.mocked(updateMe).mockResolvedValue({} as MeResponse);
  vi.mocked(sendTestNotification).mockResolvedValue({
    status: "sent",
    provider: "ntfy",
  });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ntfy independent method panel", () => {
  it.each(["ntfy.sh", "default", "custom"])(
    "clears the saved token when changing to %s and never tests with the old token",
    async (choice) => {
      renderSettings({
        ntfy_default_subscription_url: "https://app.example.test",
      });
      fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
      fireEvent.change(screen.getByLabelText("ntfy server"), {
        target: { value: choice },
      });
      if (choice === "custom") {
        fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
          target: { value: "https://new.example.test" },
        });
      }
      expect(screen.getByLabelText("Access token (optional)")).toHaveValue("");
      const ntfyRegion = screen.getByRole("region", {
        name: "ntfy notifications",
      });
      fireEvent.click(
        within(ntfyRegion).getByRole("button", {
          name: "Send test notification",
        }),
      );
      await waitFor(() =>
        expect(sendTestNotification).toHaveBeenCalledWith(
          expect.objectContaining({
            notification_provider: "ntfy",
            ntfy_access_token: null,
          }),
        ),
      );
    },
  );

  it("keeps a server token when editing only its topic and preserves other enabled methods", async () => {
    renderSettings({
      notification_providers: ["web_push", "ntfy", "pushover"],
      ntfy_access_token: null,
      ntfy_access_token_configured: true,
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
    expect(screen.getByLabelText("Access token (optional)")).toHaveValue("");
    expect(screen.getByLabelText("Access token (optional)")).toHaveAttribute(
      "placeholder",
      "Saved (leave blank to keep)",
    );
    fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
      target: { value: "edited-topic" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save ntfy settings" }));
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_providers: ["web_push", "ntfy", "pushover"],
        ntfy_topic: "edited-topic",
        ntfy_server_url: "https://old.example.test",
      }),
    );
    expect(await screen.findByText("ntfy settings updated.")).toBeVisible();
  });

  it("supports clearing a saved ntfy access token explicitly", async () => {
    renderSettings({
      notification_providers: ["ntfy"],
      ntfy_access_token: null,
      ntfy_access_token_configured: true,
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
    fireEvent.click(screen.getByRole("button", { name: "Clear saved token" }));
    fireEvent.click(screen.getByRole("button", { name: "Save ntfy settings" }));
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_providers: ["ntfy"],
        ntfy_topic: "camply-1234567",
        ntfy_server_url: "https://old.example.test",
        ntfy_access_token: null,
      }),
    );
  });

  it("masks saved Pushover key, preserves it on save, and clears explicitly", async () => {
    renderSettings({
      notification_providers: ["pushover"],
      pushover_token: null,
      pushover_token_configured: true,
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    const input = screen.getByLabelText("Pushover User Key");
    expect(input).toHaveValue("");
    expect(input).toHaveAttribute("placeholder", "Saved (leave blank to keep)");

    // Test button works using the saved key without typing it again
    const poRegion = screen.getByRole("region", {
      name: "Pushover notifications",
    });
    fireEvent.click(
      within(poRegion).getByRole("button", { name: "Send test notification" }),
    );
    await waitFor(() =>
      expect(sendTestNotification).toHaveBeenCalledWith({
        notification_provider: "pushover",
        pushover_app_token_source: "server",
      }),
    );

    // Clear saved key explicitly sends null
    fireEvent.click(screen.getByRole("button", { name: "Clear saved key" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Save Pushover settings" }),
    );
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_providers: [],
        pushover_app_token_source: "server",
        pushover_token: null,
      }),
    );
  });

  it("hides saved feedback after editing the ntfy topic", async () => {
    renderSettings();
    fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
    fireEvent.click(screen.getByRole("button", { name: "Save ntfy settings" }));
    await screen.findByText("ntfy settings updated.");
    fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
      target: { value: "unsaved-topic" },
    });
    expect(
      screen.queryByText("ntfy settings updated."),
    ).not.toBeInTheDocument();
  });

  it("does not confirm ntfy edits made while a save is pending", async () => {
    let finish!: (value: MeResponse) => void;
    vi.mocked(updateMe).mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve;
      }),
    );
    renderSettings();
    fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
    fireEvent.click(screen.getByRole("button", { name: "Save ntfy settings" }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled(),
    );
    fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
      target: { value: "unsaved-during-request" },
    });
    await act(async () =>
      finish({
        id: "user",
        email: "review@example.test",
        is_invited: true,
        is_admin: false,
        scanning_enabled: true,
        pushover_token: null,
      }),
    );
    expect(
      screen.queryByText("ntfy settings updated."),
    ).not.toBeInTheDocument();
  });

  it("retains private default server and explains subscribing before testing", async () => {
    renderSettings({
      ntfy_server_url: null,
      ntfy_default_subscription_url: "https://ntfy.sh",
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
    expect(
      screen.getByText(
        /In the ntfy app, subscribe using this server and topic, then send a test/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("ntfy server")).toHaveValue("default");
    fireEvent.click(screen.getByRole("button", { name: "Save ntfy settings" }));
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith(
        expect.objectContaining({ ntfy_server_url: null }),
      ),
    );
  });

  it("copies server and topic and sends draft ntfy test without saving", async () => {
    const user = userEvent.setup();
    renderSettings({
      notification_providers: ["ntfy"],
      ntfy_topic: "saved-topic",
      ntfy_server_url: null,
      ntfy_access_token: null,
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure ntfy" }));
    expect(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Copy ntfy topic" }),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
      target: { value: "draft-topic" },
    });
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "custom" },
    });
    const ntfyRegion = screen.getByRole("region", {
      name: "ntfy notifications",
    });
    expect(
      within(ntfyRegion).getByRole("button", {
        name: "Send test notification",
      }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
      target: { value: "https://custom.example.test/push" },
    });
    fireEvent.change(screen.getByLabelText("Access token (optional)"), {
      target: { value: "draft-token" },
    });
    await user.click(
      within(ntfyRegion).getByRole("button", {
        name: "Send test notification",
      }),
    );
    expect(sendTestNotification).toHaveBeenCalledExactlyOnceWith({
      notification_provider: "ntfy",
      ntfy_topic: "draft-topic",
      ntfy_server_url: "https://custom.example.test/push",
      ntfy_access_token: "draft-token",
    });
    expect(updateMe).not.toHaveBeenCalled();
  });
});

describe("Multi-method switches and Pushover", () => {
  it("toggles ntfy and Pushover independently without disabling other enabled methods", async () => {
    const user = userEvent.setup();
    renderSettings({
      notification_providers: ["web_push"] as NotificationProvider[],
      pushover_token: "saved-po-key",
      notifications_configured: true,
      active_web_push_count: 1,
      active_mobile_app_push_count: 1,
    });

    await user.click(
      screen.getByRole("switch", { name: "Enable ntfy notifications" }),
    );
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_providers: ["web_push", "ntfy"],
      }),
    );

    await user.click(
      screen.getByRole("switch", { name: "Enable Pushover notifications" }),
    );
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_providers: ["web_push", "pushover"],
      }),
    );
  });

  it("offers personal setup directly when the server has no token", async () => {
    const user = userEvent.setup();
    renderSettings({
      notification_providers: [],
      pushover_token: null,
      pushover_configured: false,
    });

    await user.click(
      screen.getByRole("switch", { name: "Enable Pushover notifications" }),
    );
    expect(updateMe).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Pushover User Key")).toBeVisible();
    expect(screen.getByLabelText("Pushover Application Token")).toBeVisible();
    expect(
      screen.queryByLabelText("Application token source"),
    ).not.toBeInTheDocument();
  });

  it("can test a personal application token and save either source", async () => {
    const user = userEvent.setup();
    let finishSave!: (value: MeResponse) => void;
    vi.mocked(updateMe).mockReturnValueOnce(
      new Promise((resolve) => {
        finishSave = resolve;
      }),
    );
    renderSettings({
      notification_providers: ["pushover"],
      pushover_token_configured: true,
      pushover_configured: true,
      pushover_app_token_source: "server",
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    const panel = within(
      screen.getByRole("region", { name: "Pushover notifications" }),
    );
    const source = panel.getByLabelText("Application token source");
    const send = panel.getByRole("button", { name: "Send test notification" });
    const save = panel.getByRole("button", { name: "Save Pushover settings" });
    expect(source).toHaveValue("server");
    expect(
      panel.queryByLabelText("Pushover Application Token"),
    ).not.toBeInTheDocument();

    await user.selectOptions(source, "personal");
    expect(send).toBeDisabled();
    const token = panel.getByLabelText("Pushover Application Token");
    expect(token).toHaveAttribute("type", "password");
    await user.type(token, "synthetic-app-token");
    await user.click(send);
    expect(sendTestNotification).toHaveBeenCalledWith({
      notification_provider: "pushover",
      pushover_app_token_source: "personal",
      pushover_app_token: "synthetic-app-token",
    });
    expect(updateMe).not.toHaveBeenCalled();

    await user.click(save);
    expect(updateMe).toHaveBeenCalledWith({
      notification_providers: ["pushover"],
      pushover_app_token_source: "personal",
      pushover_app_token: "synthetic-app-token",
    });

    await waitFor(() => expect(source).toBeDisabled());
    expect(token).toBeDisabled();
    expect(save).toBeDisabled();
    expect(updateMe).toHaveBeenCalledTimes(1);
    await act(async () => finishSave({} as MeResponse));
    await waitFor(() => expect(save).toBeEnabled());
    await user.selectOptions(source, "server");
    await user.click(save);
    expect(updateMe).toHaveBeenLastCalledWith({
      notification_providers: ["pushover"],
      pushover_app_token_source: "server",
    });
  });

  it("uses the refreshed profile source until the user edits the selector", async () => {
    const user = userEvent.setup();
    const { refreshUser } = renderSettings({
      notification_providers: ["pushover"],
      pushover_token_configured: true,
      pushover_configured: true,
      pushover_app_token_source: "server",
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    const source = screen.getByLabelText("Application token source");
    expect(source).toHaveValue("server");

    refreshUser({
      pushover_app_token_source: "personal",
      pushover_app_token_configured: true,
    });
    expect(source).toHaveValue("personal");
    const panel = within(
      screen.getByRole("region", { name: "Pushover notifications" }),
    );
    await user.click(
      panel.getByRole("button", { name: "Send test notification" }),
    );
    expect(sendTestNotification).toHaveBeenCalledWith({
      notification_provider: "pushover",
      pushover_app_token_source: "personal",
    });
  });

  it("requires a Pushover key for testing and shows a failed test without saving", async () => {
    const user = userEvent.setup();
    vi.mocked(sendTestNotification).mockRejectedValueOnce(
      new Error("Pushover is not configured on this server."),
    );
    renderSettings({
      notification_providers: ["pushover"],
      pushover_token: null,
    });
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    const poRegion = screen.getByRole("region", {
      name: "Pushover notifications",
    });
    expect(
      within(poRegion).getByRole("button", { name: "Send test notification" }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Pushover User Key"), {
      target: { value: "draft-key" },
    });
    await user.click(
      within(poRegion).getByRole("button", { name: "Send test notification" }),
    );
    expect(sendTestNotification).toHaveBeenCalledExactlyOnceWith({
      notification_provider: "pushover",
      pushover_app_token_source: "server",
      pushover_token: "draft-key",
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Pushover is not configured",
    );
    expect(updateMe).not.toHaveBeenCalled();
  });

  it("respects canTest=false on Pushover", () => {
    renderSettings(
      {
        notification_providers: ["pushover"],
        pushover_token: "saved-key",
      },
      { canTest: false, testDisabledReason: "Testing is paused." },
    );
    fireEvent.click(screen.getByRole("button", { name: "Configure Pushover" }));
    const poRegion = screen.getByRole("region", {
      name: "Pushover notifications",
    });
    expect(
      within(poRegion).getByText("Testing is paused."),
    ).toBeInTheDocument();
    expect(
      within(poRegion).getByRole("button", { name: "Send test notification" }),
    ).toBeDisabled();
  });
});

describe("Browser, PWA & Mobile App enrollment panel", () => {
  it.each([
    ["Mobile App", "Browser & PWA", "mobile_app", "Camply on iOS"],
    ["Browser & PWA", "Mobile App", "web_push", "Safari on iPhone"],
  ] as const)(
    "opens and hides %s settings without changing enrollment",
    async (method, otherMethod, provider, deviceLabel) => {
      const user = userEvent.setup();
      vi.mocked(listWebPushSubscriptions).mockResolvedValue({
        items: [
          {
            id: "sub-1",
            endpoint: "https://push.example.test/sub-1",
            device_label: deviceLabel,
            client_type: provider === "mobile_app" ? "mobile_app" : "pwa",
            created_at: "2026-12-01T12:00:00Z",
          },
        ],
      });
      renderSettings({
        notification_providers: ["mobile_app", "web_push", "ntfy", "pushover"],
      });

      for (const name of ["Mobile App", "Browser & PWA", "ntfy", "Pushover"]) {
        expect(
          screen.getByRole("button", { name: `Configure ${name}` }),
        ).toHaveAttribute("aria-expanded", "false");
      }

      const region = within(
        screen.getByRole("region", { name: `${method} notifications` }),
      );
      const removeDevice = { name: `Remove ${deviceLabel}` };
      const configure = { name: `Configure ${method}` };
      expect(region.queryByRole("button", removeDevice)).toBeNull();
      await user.click(region.getByRole("button", configure));
      expect(await region.findByRole("button", removeDevice)).toBeVisible();
      expect(
        screen.getByRole("button", { name: `Configure ${otherMethod}` }),
      ).toHaveAttribute("aria-expanded", "false");

      const hide = region.getByRole("button", {
        name: `Hide ${method} settings`,
      });
      expect(hide).toHaveAttribute("aria-expanded", "true");
      await user.click(hide);
      expect(region.queryByRole("button", removeDevice)).toBeNull();
      expect(
        region.getByRole("switch", { name: `Enable ${method} notifications` }),
      ).toBeChecked();
      expect(updateMe).not.toHaveBeenCalled();
      expect(deleteWebPushSubscription).not.toHaveBeenCalled();

      await user.click(region.getByRole("button", configure));
      expect(region.getByRole("button", removeDevice)).toBeVisible();
    },
  );

  it("shows iOS 2-step Add to Home Screen guidance tailored to Safari, Chrome, and in-app browsers", async () => {
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue(
      "ios_needs_install",
    );
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);

    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValue({
      browser: "safari",
      platform: "ios",
      deviceLabel: "Safari on iPhone",
      isStandalone: false,
    });
    const first = renderSettings({ notification_providers: [] });
    fireEvent.click(
      screen.getByRole("button", { name: "Configure Browser & PWA" }),
    );
    expect(await screen.findByText(/Safari's toolbar/i)).toBeInTheDocument();
    expect(screen.getByText(/^Add to Home Screen$/i)).toBeInTheDocument();
    first.unmount();

    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValue({
      browser: "chrome",
      platform: "ios",
      deviceLabel: "Chrome on iPhone",
      isStandalone: false,
    });
    const second = renderSettings({ notification_providers: [] });
    fireEvent.click(
      screen.getByRole("button", { name: "Configure Browser & PWA" }),
    );
    expect(await screen.findByText(/in the address bar/i)).toBeInTheDocument();
    second.unmount();

    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValue({
      browser: "other",
      platform: "ios",
      deviceLabel: "Browser on iPhone",
      isStandalone: false,
    });
    renderSettings({ notification_providers: [] });
    fireEvent.click(
      screen.getByRole("button", { name: "Configure Browser & PWA" }),
    );
    expect(await screen.findByText(/open Camply in/i)).toBeInTheDocument();
  });

  it("shows platform-specific unblock steps when denied and recovers when permission changes", async () => {
    let permissionChanged: (() => void) | undefined;
    vi.spyOn(webPush, "watchNotificationPermission").mockImplementation(
      (cb) => {
        permissionChanged = cb;
        return () => {};
      },
    );
    const supportSpy = vi
      .spyOn(webPush, "getWebPushSupportState")
      .mockReturnValue("denied");
    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValue({
      browser: "safari",
      platform: "ios",
      deviceLabel: "Safari on iPhone",
      isStandalone: true,
    });
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);

    renderSettings({ notification_providers: ["web_push"] });
    fireEvent.click(
      screen.getByRole("button", { name: "Configure Browser & PWA" }),
    );
    expect(
      await screen.findByText(/Settings → Notifications → Camply/i),
    ).toBeInTheDocument();

    supportSpy.mockReturnValue("supported");
    act(() => {
      permissionChanged?.();
    });
    expect(
      await screen.findByRole("button", {
        name: /Enable notifications on this device/i,
      }),
    ).toBeInTheDocument();
  });

  it("enables notifications on the current device, lists devices, sends a test, and removes a device", async () => {
    const user = userEvent.setup();
    const onConfigured = vi.fn();
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.spyOn(webPush, "subscribeCurrentBrowser").mockResolvedValue({
      endpoint: "https://push.example.test/sub-1",
      p256dh: "synthetic-p256dh",
      auth: "synthetic-auth",
      device_label: "Chrome on macOS",
      client_type: "browser",
    });
    vi.spyOn(webPush, "unsubscribeCurrentBrowser").mockResolvedValue(undefined);

    const savedItem = {
      id: "sub-1",
      endpoint: "https://push.example.test/sub-1",
      device_label: "Chrome on macOS",
      client_type: "browser" as const,
      user_agent: "Chrome",
      created_at: "2026-12-01T12:00:00Z",
      last_used_at: null,
    };
    vi.mocked(listWebPushSubscriptions)
      .mockResolvedValueOnce({ items: [] })
      .mockResolvedValueOnce({ items: [savedItem] })
      .mockResolvedValueOnce({ items: [] });
    vi.mocked(getWebPushConfig).mockResolvedValue({
      vapid_public_key: "BTestVapidPublicKey",
    });
    vi.mocked(registerWebPushSubscription).mockResolvedValue(savedItem);
    vi.mocked(sendTestNotification).mockResolvedValue({
      status: "sent",
      provider: "web_push",
    });

    renderSettings({ notification_providers: ["web_push"] }, { onConfigured });
    fireEvent.click(
      screen.getByRole("button", { name: "Configure Browser & PWA" }),
    );

    await user.click(
      await screen.findByRole("button", {
        name: /Enable notifications on this device/i,
      }),
    );

    await waitFor(() =>
      expect(registerWebPushSubscription).toHaveBeenCalledWith({
        endpoint: "https://push.example.test/sub-1",
        p256dh: "synthetic-p256dh",
        auth: "synthetic-auth",
        device_label: "Chrome on macOS",
        client_type: "browser",
      }),
    );
    expect(onConfigured).toHaveBeenCalledOnce();
    expect(await screen.findByText("Chrome on macOS")).toBeInTheDocument();
    expect(screen.getAllByText("This device").length).toBeGreaterThanOrEqual(1);

    const wpRegion = screen.getByRole("region", {
      name: "Browser & PWA notifications",
    });
    await user.click(
      within(wpRegion).getByRole("button", { name: "Send test notification" }),
    );
    await waitFor(() =>
      expect(sendTestNotification).toHaveBeenCalledWith({
        notification_provider: "web_push",
      }),
    );

    await user.click(
      screen.getByRole("button", { name: "Remove Chrome on macOS" }),
    );
    await waitFor(() =>
      expect(deleteWebPushSubscription).toHaveBeenCalledWith("sub-1"),
    );
  });

  it("shows multi-method status with enrolled Mobile App & PWA and hides phone PWA instructions", async () => {
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({
      items: [
        {
          id: "sub-mobile",
          endpoint:
            "https://relay.example.test/api/push/v1/push/dddddddddddddddddddddddddddddddd",
          device_label: "Camply on iOS",
          client_type: "mobile_app",
          created_at: "2026-12-01T12:00:00Z",
          last_used_at: null,
        },
        {
          id: "sub-pwa",
          endpoint: "https://push.example.test/pwa-ios",
          device_label: "Safari on iPhone",
          client_type: "pwa",
          created_at: "2026-12-02T12:00:00Z",
          last_used_at: null,
        },
      ],
    });

    renderSettings({
      notification_providers: ["mobile_app", "web_push", "ntfy"],
      ntfy_topic: "camply-multi",
      ntfy_server_url: "https://ntfy.sh",
      notifications_configured: true,
      active_web_push_count: 2,
      active_mobile_app_push_count: 1,
      active_pwa_push_count: 1,
      active_browser_push_count: 0,
    });

    expect(await screen.findByText("3 methods active")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Mobile App (1) · PWA (1) · ntfy (camply-multi · ntfy.sh)",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("switch", { name: "Enable Mobile App notifications" }),
    ).toBeChecked();
    expect(
      screen.getByRole("switch", {
        name: "Enable Browser & PWA notifications",
      }),
    ).toBeChecked();
    expect(
      screen.queryByText("Get alerts on your phone"),
    ).not.toBeInTheDocument();
  });

  it("refreshes readiness when removing a device and hides duplicate iOS install details", async () => {
    const user = userEvent.setup();
    const refresh = vi.fn().mockResolvedValue(undefined);
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue(
      "ios_needs_install",
    );
    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValue({
      browser: "safari",
      platform: "ios",
      deviceLabel: "Safari on iPhone",
      isStandalone: false,
    });
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({
      items: [
        {
          id: "sub-ios",
          endpoint: "https://push.example.test/ios",
          device_label: "Safari on iPhone",
          client_type: "pwa",
          user_agent: "Safari",
          created_at: "2026-12-01T12:00:00Z",
          last_used_at: null,
        },
      ],
    });

    renderSettings(
      {
        notification_providers: ["web_push"],
        notifications_configured: true,
        active_web_push_count: 1,
        active_pwa_push_count: 1,
      },
      { refresh },
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Configure Browser & PWA" }),
    );

    expect(
      screen.queryByText("Get alerts on your phone"),
    ).not.toBeInTheDocument();
    await user.click(
      await screen.findByRole("button", { name: "Remove Safari on iPhone" }),
    );
    await waitFor(() => {
      expect(deleteWebPushSubscription).toHaveBeenCalledWith("sub-ios");
      expect(refresh).toHaveBeenCalled();
    });
  });

  it("allows pausing Browser & phone while keeping enrolled devices visible", async () => {
    const user = userEvent.setup();
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({
      items: [
        {
          id: "sub-browser",
          endpoint: "https://push.example.test/browser",
          device_label: "Chrome on macOS",
          client_type: "browser",
          created_at: "2026-12-01T12:00:00Z",
          last_used_at: null,
        },
      ],
    });

    renderSettings({
      notification_providers: ["web_push", "ntfy"],
      notifications_configured: true,
      active_web_push_count: 1,
      active_browser_push_count: 1,
    });

    await user.click(
      await screen.findByRole("switch", {
        name: "Enable Browser & PWA notifications",
      }),
    );
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_providers: ["ntfy"],
      }),
    );
  });
});
