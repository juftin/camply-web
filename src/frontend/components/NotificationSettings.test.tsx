import {
  act,
  render,
  screen,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, it, expect, vi } from "vitest";
import { NotificationSettings } from "./NotificationSettings";
import {
  deleteWebPushSubscription,
  getWebPushConfig,
  listWebPushSubscriptions,
  registerWebPushSubscription,
  sendTestNotification,
  updateMe,
} from "@/lib/api";
import type { MeResponse } from "@/lib/structs";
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
    user_agent: "Chrome",
    created_at: "2026-12-01T12:00:00Z",
    last_used_at: null,
  }),
  deleteWebPushSubscription: vi.fn().mockResolvedValue(undefined),
  getApiErrorMessage: (err: unknown) =>
    err instanceof Error ? err.message : "Error",
  shouldRetryProtectedQuery: () => false,
}));

const renderReviewSettings = (overrides: Partial<MeResponse> = {}) => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NotificationSettings
        refresh={vi.fn().mockResolvedValue(undefined)}
        user={{
          id: "1234567a-abcd-1234-1234-123456789abc",
          email: "review@example.test",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: null,
          notification_provider: "ntfy",
          ntfy_topic: "camply-1234567",
          ntfy_server_url: "https://old.example.test",
          ntfy_access_token: "synthetic-old-token",
          ...overrides,
        }}
      />
    </QueryClientProvider>,
  );
};

it.each(["ntfy.sh", "default", "custom"])(
  "clears the saved token when changing to %s and never tests with the old token",
  async (choice) => {
    vi.mocked(sendTestNotification).mockClear();
    renderReviewSettings({
      ntfy_default_subscription_url: "https://app.example.test",
    });
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: choice },
    });
    if (choice === "custom") {
      fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
        target: { value: "https://new.example.test" },
      });
    }
    expect(screen.getByLabelText("Access token (optional)")).toHaveValue("");
    fireEvent.click(
      screen.getByRole("button", { name: "Send test notification" }),
    );
    await waitFor(() =>
      expect(sendTestNotification).toHaveBeenCalledWith(
        expect.objectContaining({ ntfy_access_token: null }),
      ),
    );
  },
);

it("keeps a new server's token when editing only its topic", async () => {
  vi.mocked(updateMe).mockClear();
  renderReviewSettings();
  fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
    target: { value: "edited-topic" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Save notification settings" }),
  );
  await waitFor(() =>
    expect(updateMe).toHaveBeenCalledWith(
      expect.objectContaining({ ntfy_access_token: "synthetic-old-token" }),
    ),
  );
});

it("retains a private application's default when subscriptions use ntfy.sh", async () => {
  vi.mocked(updateMe).mockClear();
  renderReviewSettings({
    ntfy_server_url: null,
    ntfy_default_subscription_url: "https://ntfy.sh",
  });
  expect(screen.getByLabelText("ntfy server")).toHaveValue("default");
  fireEvent.click(
    screen.getByRole("button", { name: "Save notification settings" }),
  );
  await waitFor(() =>
    expect(updateMe).toHaveBeenCalledWith(
      expect.objectContaining({ ntfy_server_url: null }),
    ),
  );
});

it.each(["Your ntfy topic", "Pushover"])(
  "hides saved feedback after editing %s",
  async (field) => {
    renderReviewSettings();
    fireEvent.click(
      screen.getByRole("button", { name: "Save notification settings" }),
    );
    await screen.findByText("Notification settings updated.");
    if (field === "Your ntfy topic") {
      fireEvent.change(screen.getByLabelText(field), {
        target: { value: "unsaved-topic" },
      });
    } else {
      fireEvent.click(screen.getByRole("radio", { name: /Pushover/i }));
    }
    expect(
      screen.queryByText("Notification settings updated."),
    ).not.toBeInTheDocument();
  },
);

it("does not confirm edits made while a save is pending", async () => {
  let finish!: (value: MeResponse) => void;
  vi.mocked(updateMe).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  renderReviewSettings();
  fireEvent.click(
    screen.getByRole("button", { name: "Save notification settings" }),
  );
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
    screen.queryByText("Notification settings updated."),
  ).not.toBeInTheDocument();
});

it("explains subscribing in the ntfy app before testing", () => {
  renderReviewSettings();
  expect(
    screen.getByText(
      /In the ntfy app, subscribe using this server and topic, then send a test/,
    ),
  ).toBeInTheDocument();
});

describe("NotificationSettings", () => {
  it("shows the assigned topic and saves custom server settings", async () => {
    const refresh = vi.fn().mockResolvedValue(undefined);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={refresh}
          user={{
            id: "user",
            email: "test@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            ntfy_topic: "camply-random",
            ntfy_server_url: null,
            ntfy_subscription_url: "https://public.example.test/push",
            ntfy_default_subscription_url: "https://public.example.test/push",
            notification_provider: "pushover",
          }}
        />
      </QueryClientProvider>,
    );
    expect(screen.queryByLabelText("Your ntfy topic")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /ntfy/i }));
    expect(screen.getByLabelText("Your ntfy topic")).toHaveValue(
      "camply-random",
    );
    expect(screen.queryByLabelText("Subscription URL")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Copy subscription URL" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Copy ntfy topic" }),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "custom" },
    });
    fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
      target: { value: "https://custom.example.test/push" },
    });
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "ntfy.sh" },
    });
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "default" },
    });
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "custom" },
    });
    fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
      target: { value: " https://custom.example.test/push/// " },
    });
    fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
      target: { value: "https://custom.example.test/push" },
    });
    fireEvent.change(screen.getByLabelText("Access token (optional)"), {
      target: { value: "synthetic" },
    });
    fireEvent.click(screen.getByText("Save notification settings"));
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_provider: "ntfy",
        ntfy_topic: "camply-random",
        ntfy_server_url: "https://custom.example.test/push",
        ntfy_access_token: "synthetic",
      }),
    );
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Notification settings updated.",
    );
  });
});

it("previews the public application server and retains defaults when saving", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NotificationSettings
        refresh={vi.fn()}
        user={{
          id: "fallback",
          email: "fallback@example.test",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: null,
          notification_provider: "ntfy",
          ntfy_topic: "camply-fallback",
          ntfy_server_url: null,
          ntfy_subscription_url: "https://push.example.test/prefix",
          ntfy_default_subscription_url: "https://push.example.test/prefix",
        }}
      />
    </QueryClientProvider>,
  );
  expect(
    screen.queryByLabelText("Your ntfy server URL"),
  ).not.toBeInTheDocument();
  expect(screen.getByLabelText("ntfy server")).toHaveValue("default");
  fireEvent.click(screen.getByText("Save notification settings"));
  await waitFor(() =>
    expect(updateMe).toHaveBeenLastCalledWith({
      notification_provider: "ntfy",
      ntfy_topic: "camply-fallback",
      ntfy_server_url: null,
      ntfy_access_token: null,
    }),
  );
});

it.each([null, "https://application.example.test"])(
  "offers ntfy.sh and a user-provided URL with configured server %s",
  async (configured) => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn()}
          user={{
            id: "choices",
            email: "test@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "ntfy",
            ntfy_default_subscription_url: configured,
            ntfy_subscription_url: configured || "https://ntfy.sh",
            ntfy_topic: "camply-choices",
          }}
        />
      </QueryClientProvider>,
    );
    const select = screen.getByLabelText("ntfy server");
    expect(
      screen.queryByRole("option", { name: /Configured server/ }) !== null,
    ).toBe(Boolean(configured));
    fireEvent.change(select, { target: { value: "ntfy.sh" } });
    expect(
      screen.queryByLabelText("Your ntfy server URL"),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Save notification settings"));
    await waitFor(() =>
      expect(updateMe).toHaveBeenLastCalledWith({
        notification_provider: "ntfy",
        ntfy_topic: "camply-choices",
        ntfy_server_url: "https://ntfy.sh",
        ntfy_access_token: null,
      }),
    );
    fireEvent.change(select, { target: { value: "custom" } });
    expect(screen.getByLabelText("Your ntfy server URL")).toBeInTheDocument();
    expect(screen.getByText("Save notification settings")).toBeDisabled();
  },
);

describe("notification field copying", () => {
  const renderCopySettings = () =>
    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn()}
          user={{
            id: "1234567a-abcd-1234-1234-123456789abc",
            email: "test@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "ntfy",
            ntfy_topic: "camply-1234567",
            ntfy_server_url: null,
            ntfy_default_subscription_url: "https://push.example.test/prefix",
            ntfy_subscription_url: "https://push.example.test/prefix",
          }}
        />
      </QueryClientProvider>,
    );

  afterEach(() => vi.restoreAllMocks());

  it("copies the resolved public server and current topic without saving", async () => {
    const user = userEvent.setup();
    const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    vi.mocked(updateMe).mockClear();
    renderCopySettings();
    await user.click(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    );
    expect(copy).toHaveBeenLastCalledWith("https://push.example.test/prefix");
    expect(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    ).toHaveTextContent("Copied");
    await user.click(screen.getByRole("button", { name: "Copy ntfy topic" }));
    expect(copy).toHaveBeenLastCalledWith("camply-1234567");

    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "ntfy.sh" },
    });
    await user.click(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    );
    expect(copy).toHaveBeenLastCalledWith("https://ntfy.sh");
    fireEvent.change(screen.getByLabelText("ntfy server"), {
      target: { value: "custom" },
    });
    expect(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
      target: { value: " https://custom.example.test/alerts/// " },
    });
    fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
      target: { value: "edited-topic" },
    });
    expect(
      screen.getByRole("button", { name: "Copy ntfy topic" }),
    ).toHaveTextContent("Copy");
    await user.click(
      screen.getByRole("button", { name: "Copy ntfy server URL" }),
    );
    expect(copy).toHaveBeenLastCalledWith("https://custom.example.test/alerts");
    await user.click(screen.getByRole("button", { name: "Copy ntfy topic" }));
    expect(copy).toHaveBeenLastCalledWith("edited-topic");
    fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
      target: { value: "" },
    });
    expect(
      screen.getByRole("button", { name: "Copy ntfy topic" }),
    ).toBeDisabled();
    expect(updateMe).not.toHaveBeenCalled();
  });

  it("reports clipboard failures and lets the user retry", async () => {
    const user = userEvent.setup();
    const copy = vi
      .spyOn(navigator.clipboard, "writeText")
      .mockRejectedValueOnce(new Error("Clipboard denied"))
      .mockResolvedValue();
    renderCopySettings();
    await user.click(screen.getByRole("button", { name: "Copy ntfy topic" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Copy failed");
    expect(
      screen.getByRole("button", { name: "Copy ntfy topic" }),
    ).toHaveTextContent("Copy");
    await user.click(screen.getByRole("button", { name: "Copy ntfy topic" }));
    expect(copy).toHaveBeenLastCalledWith("camply-1234567");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Copy ntfy topic" }),
    ).toHaveTextContent("Copied");
  });
});

it("tests unsaved ntfy settings once, shows pending/success feedback and does not save", async () => {
  const user = userEvent.setup();
  let finish!: (value: { status: "sent"; provider: "ntfy" }) => void;
  vi.mocked(sendTestNotification)
    .mockClear()
    .mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve;
      }),
    );
  vi.mocked(updateMe).mockClear();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NotificationSettings
        refresh={vi.fn()}
        user={{
          id: "1234567a-abcd-1234-1234-123456789abc",
          email: "test@example.test",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: null,
          notification_provider: "ntfy",
          ntfy_topic: "saved-topic",
        }}
      />
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
    target: { value: "draft-topic" },
  });
  fireEvent.change(screen.getByLabelText("ntfy server"), {
    target: { value: "custom" },
  });
  expect(
    screen.getByRole("button", { name: "Send test notification" }),
  ).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Your ntfy server URL"), {
    target: { value: "https://custom.example.test/push" },
  });
  fireEvent.change(screen.getByLabelText("Access token (optional)"), {
    target: { value: "draft-token" },
  });
  await user.click(
    screen.getByRole("button", { name: "Send test notification" }),
  );
  expect(sendTestNotification).toHaveBeenCalledExactlyOnceWith({
    notification_provider: "ntfy",
    ntfy_topic: "draft-topic",
    ntfy_server_url: "https://custom.example.test/push",
    ntfy_access_token: "draft-token",
  });
  expect(screen.getByRole("button", { name: "Sending test…" })).toBeDisabled();
  expect(
    screen.getByRole("button", { name: "Save notification settings" }),
  ).toBeDisabled();
  await act(async () => finish({ status: "sent", provider: "ntfy" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Test notification sent",
  );
  expect(updateMe).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Your ntfy topic"), {
    target: { value: "another-topic" },
  });
  expect(
    screen.queryByText("Test notification sent. Check your device."),
  ).not.toBeInTheDocument();
});

it("requires a Pushover key for testing and shows a failed test without saving", async () => {
  const user = userEvent.setup();
  vi.mocked(sendTestNotification)
    .mockClear()
    .mockRejectedValueOnce(
      new Error("Pushover is not configured on this server."),
    );
  vi.mocked(updateMe).mockClear();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NotificationSettings
        refresh={vi.fn()}
        user={{
          id: "user",
          email: "test@example.test",
          is_invited: true,
          is_admin: false,
          scanning_enabled: true,
          pushover_token: null,
          notification_provider: "pushover",
        }}
      />
    </QueryClientProvider>,
  );
  expect(
    screen.getByRole("button", { name: "Send test notification" }),
  ).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Pushover User Key"), {
    target: { value: "draft-key" },
  });
  await user.click(
    screen.getByRole("button", { name: "Send test notification" }),
  );
  expect(sendTestNotification).toHaveBeenCalledExactlyOnceWith({
    notification_provider: "pushover",
    pushover_token: "draft-key",
  });
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Pushover is not configured",
  );
  expect(updateMe).not.toHaveBeenCalled();
  expect(
    screen.getByRole("button", { name: "Send test notification" }),
  ).toBeEnabled();
});

describe("Browser / PWA Web Push settings", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows iOS 2-step Add to Home Screen guidance tailored to Safari, Chrome, and in-app browsers", async () => {
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue(
      "ios_needs_install",
    );
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({ items: [] });

    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValueOnce({
      browser: "safari",
      platform: "ios",
      deviceLabel: "Safari on iPhone",
      isStandalone: false,
    });
    const first = render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn().mockResolvedValue(undefined)}
          user={{
            id: "u1",
            email: "ios@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "web_push",
          }}
        />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Safari's toolbar/i)).toBeInTheDocument();
    expect(screen.getByText(/^Add to Home Screen$/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Send test notification" }),
    ).toBeDisabled();
    first.unmount();

    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValueOnce({
      browser: "chrome",
      platform: "ios",
      deviceLabel: "Chrome on iPhone",
      isStandalone: false,
    });
    const second = render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn().mockResolvedValue(undefined)}
          user={{
            id: "u2",
            email: "ios-chrome@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "web_push",
          }}
        />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/in the address bar/i)).toBeInTheDocument();
    expect(screen.queryByText(/Safari's toolbar/i)).not.toBeInTheDocument();
    second.unmount();

    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValueOnce({
      browser: "other",
      platform: "ios",
      deviceLabel: "Browser on iPhone",
      isStandalone: false,
    });
    renderReviewSettings({ notification_provider: "web_push" });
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
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({ items: [] });

    renderReviewSettings({ notification_provider: "web_push" });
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

  it("offers one-tap Install Camply app button when beforeinstallprompt is available and reminds to save provider switch", async () => {
    const user = userEvent.setup();
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "detectWebPushEnvironment").mockReturnValue({
      browser: "chrome",
      platform: "android",
      deviceLabel: "Chrome on Android",
      isStandalone: false,
    });
    vi.spyOn(webPush, "hasPwaInstallPrompt").mockReturnValue(true);
    const triggerInstall = vi
      .spyOn(webPush, "triggerPwaInstallPrompt")
      .mockResolvedValue("accepted");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({
      items: [
        {
          id: "sub-android",
          endpoint: "https://push.example.test/android",
          device_label: "Chrome on Android",
          client_type: "browser" as const,
          user_agent: "Chrome",
          created_at: "2026-12-01T12:00:00Z",
          last_used_at: null,
        },
      ],
    });

    renderReviewSettings({ notification_provider: "pushover" });
    fireEvent.click(screen.getByRole("radio", { name: /Browser & phone/i }));

    const installBtn = await screen.findByRole("button", {
      name: /Install Camply app/i,
    });
    expect(
      await screen.findByText(/switch your campsite alerts/i),
    ).toBeInTheDocument();

    await user.click(installBtn);
    expect(triggerInstall).toHaveBeenCalledOnce();
    expect(
      await screen.findByText(/Camply app installed on this device/i),
    ).toBeInTheDocument();
  });

  it("enables notifications on the current device, lists devices, sends a test, and removes a device", async () => {
    const user = userEvent.setup();
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.spyOn(webPush, "subscribeCurrentBrowser").mockResolvedValue({
      endpoint: "https://push.example.test/sub-1",
      p256dh: "synthetic-p256dh",
      auth: "synthetic-auth",
      device_label: "Chrome on macOS",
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

    renderReviewSettings({ notification_provider: "web_push" });

    const enableBtn = await screen.findByRole("button", {
      name: /Enable notifications on this device/i,
    });
    await user.click(enableBtn);

    await waitFor(() =>
      expect(registerWebPushSubscription).toHaveBeenCalledWith({
        endpoint: "https://push.example.test/sub-1",
        p256dh: "synthetic-p256dh",
        auth: "synthetic-auth",
        device_label: "Chrome on macOS",
      }),
    );

    expect(await screen.findByText("Chrome on macOS")).toBeInTheDocument();
    expect(screen.getAllByText("This device").length).toBeGreaterThanOrEqual(1);

    const testBtn = screen.getByRole("button", {
      name: "Send test notification",
    });
    expect(testBtn).toBeEnabled();
    await user.click(testBtn);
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

  it("defaults unconfigured accounts to Browser & phone and saves after enrollment", async () => {
    const user = userEvent.setup();
    const onConfigured = vi.fn();
    vi.mocked(updateMe).mockClear();
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.spyOn(webPush, "subscribeCurrentBrowser").mockResolvedValue({
      endpoint: "https://push.example.test/sub-1",
      p256dh: "synthetic-p256dh",
      auth: "synthetic-auth",
      device_label: "Chrome",
    });

    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn().mockResolvedValue(undefined)}
          onConfigured={onConfigured}
          user={{
            id: "1234567a-abcd-1234-1234-123456789abc",
            email: "review@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "pushover",
            notifications_configured: false,
            active_web_push_count: 0,
            pushover_configured: false,
          }}
        />
      </QueryClientProvider>,
    );

    expect(
      screen.getByRole("radio", { name: /Browser & phone/i }),
    ).toBeChecked();
    expect(
      screen.getByText("Not configured on this server"),
    ).toBeInTheDocument();

    await user.click(screen.getByText("Get alerts on your phone"));
    expect(screen.getByText(/open this site in Safari/i)).toBeVisible();
    expect(screen.getByText(/open this site in Chrome/i)).toBeVisible();

    await user.click(
      screen.getByRole("button", {
        name: "Enable notifications on this device",
      }),
    );
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_provider: "web_push",
      }),
    );
    await waitFor(() => expect(onConfigured).toHaveBeenCalledOnce());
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

    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={refresh}
          user={{
            id: "u-ios",
            email: "ios@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "web_push",
            notifications_configured: true,
            active_web_push_count: 1,
          }}
        />
      </QueryClientProvider>,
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

  it("saves web_push as the selected notification provider and respects canTest=false", async () => {
    const user = userEvent.setup();
    vi.spyOn(webPush, "getWebPushSupportState").mockReturnValue("supported");
    vi.spyOn(webPush, "getCurrentPushSubscription").mockResolvedValue(null);
    vi.mocked(listWebPushSubscriptions).mockResolvedValue({ items: [] });
    vi.mocked(updateMe).mockClear();

    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn().mockResolvedValue(undefined)}
          canTest={false}
          testDisabledReason="Testing is paused."
          user={{
            id: "u-wp",
            email: "wp@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "pushover",
          }}
        />
      </QueryClientProvider>,
    );
    expect(screen.getByText("Testing is paused.")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Send test notification" }),
    ).toBeDisabled();

    fireEvent.click(screen.getByRole("radio", { name: /Browser & phone/i }));
    await user.click(
      screen.getByRole("button", { name: "Save notification settings" }),
    );
    await waitFor(() =>
      expect(updateMe).toHaveBeenCalledWith({
        notification_provider: "web_push",
      }),
    );
  });

  it("shows enrolled Mobile App & PWA status in Current delivery, channel badge, and hides phone PWA instructions", async () => {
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

    render(
      <QueryClientProvider client={new QueryClient()}>
        <NotificationSettings
          refresh={vi.fn().mockResolvedValue(undefined)}
          user={{
            id: "u-enrolled",
            email: "enrolled@example.test",
            is_invited: true,
            is_admin: false,
            scanning_enabled: true,
            pushover_token: null,
            notification_provider: "web_push",
            notifications_configured: true,
            active_web_push_count: 2,
            active_mobile_app_push_count: 1,
            active_pwa_push_count: 1,
            active_browser_push_count: 0,
          }}
        />
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText("Mobile App (1) · PWA (1)"),
    ).toBeInTheDocument();
    expect(screen.getByText("Mobile App & PWA")).toBeInTheDocument();
    expect(
      screen.queryByText("Get alerts on your phone"),
    ).not.toBeInTheDocument();
  });
});
