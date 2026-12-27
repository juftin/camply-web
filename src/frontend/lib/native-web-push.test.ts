import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  deleteSubscription: vi.fn(),
  getConfig: vi.fn(),
  getKeys: vi.fn(),
  getPreference: vi.fn(),
  list: vi.fn(),
  post: vi.fn(),
  registration: vi.fn(),
  request: vi.fn(),
  reset: vi.fn(),
  saveSubscription: vi.fn(),
  setPreference: vi.fn(),
  removePreference: vi.fn(),
}));

vi.mock("@capacitor/core", () => ({
  Capacitor: {
    getPlatform: () => "android",
    isPluginAvailable: () => true,
  },
  CapacitorHttp: { post: mocks.post, request: mocks.request },
  registerPlugin: () => mocks,
}));

vi.mock("@capacitor/preferences", () => ({
  Preferences: {
    get: mocks.getPreference,
    set: mocks.setPreference,
    remove: mocks.removePreference,
  },
}));

vi.mock("@/lib/api", () => ({
  deleteWebPushSubscription: mocks.deleteSubscription,
  getWebPushConfig: mocks.getConfig,
  listWebPushSubscriptions: mocks.list,
  registerWebPushSubscription: mocks.saveSubscription,
}));

vi.mock("@/lib/mobile-server", () => ({
  getMobileServer: () => ({ url: "https://camply.example.test/" }),
}));

import {
  clearNativePush,
  enableNativePush,
  notificationRoute,
  reconcileNativePush,
  removeCurrentNativeSubscription,
} from "@/lib/native-web-push";

const bridge = "https://push.example.test";
const endpoint = bridge + "/api/push/v1/push/" + "x".repeat(32);
const prior = {
  id: "old",
  endpoint: bridge + "/api/push/v1/push/" + "y".repeat(32),
  revokeToken: "old-revoke",
  tokenHash: "old-hash",
  account: "account",
  server: "https://camply.example.test/",
  vapidKey: "sender-public-key",
  registeredAt: Date.now(),
};
let preferences: Map<string, string>;

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubEnv("VITE_CAMPLY_PUSH_BRIDGE_URL", bridge);
  preferences = new Map([
    ["camply-native-push-subscription-v2", JSON.stringify(prior)],
  ]);
  mocks.registration.mockResolvedValue({
    fcm_token: "synthetic",
    attest_token: "test",
    token_hash: "new-hash",
  });
  mocks.getKeys.mockResolvedValue({ p256dh: "public", auth: "auth" });
  mocks.getConfig.mockResolvedValue({ vapid_public_key: "sender-public-key" });
  mocks.post.mockResolvedValue({
    status: 200,
    data: { endpoint, revoke_token: "new-revoke" },
  });
  mocks.saveSubscription.mockResolvedValue({ id: "new" });
  mocks.list.mockResolvedValue({ items: [{ id: "old" }] });
  mocks.request.mockResolvedValue({ status: 204 });
  mocks.getPreference.mockImplementation(async ({ key }) => ({
    value: preferences.get(key) ?? null,
  }));
  mocks.setPreference.mockImplementation(async ({ key, value }) => {
    preferences.set(key, value);
  });
  mocks.removePreference.mockImplementation(async ({ key }) => {
    preferences.delete(key);
  });
  mocks.deleteSubscription.mockResolvedValue(undefined);
  mocks.reset.mockResolvedValue(undefined);
});

afterEach(() => vi.unstubAllEnvs());

describe("native Web Push", () => {
  it("binds the relay endpoint to the selected server and keeps the revocation secret on-device", async () => {
    await enableNativePush("account");
    expect(mocks.post).toHaveBeenCalledWith(
      expect.objectContaining({
        url: bridge + "/api/push/v1/register",
        data: {
          fcm_token: "synthetic",
          platform: "android",
          attest_token: "test",
          vapid_key: "sender-public-key",
        },
      }),
    );
    expect(mocks.saveSubscription).toHaveBeenCalledWith(
      {
        endpoint,
        p256dh: "public",
        auth: "auth",
        device_label: "Camply on Android",
        client_type: "mobile_app",
        replace_subscription_id: "old",
      },
      "account",
    );
    expect(mocks.request).toHaveBeenCalledWith(
      expect.objectContaining({
        method: "DELETE",
        url: prior.endpoint,
        headers: { Authorization: "Bearer old-revoke" },
      }),
    );
    expect(mocks.deleteSubscription).not.toHaveBeenCalled();
  });

  it("rejects an endpoint from a different origin", async () => {
    mocks.post.mockResolvedValue({
      status: 200,
      data: {
        endpoint: endpoint.replace(bridge, "https://other.example.test"),
        revoke_token: "secret",
      },
    });
    await expect(enableNativePush("account")).rejects.toThrow(
      "could not register",
    );
    expect(mocks.saveSubscription).not.toHaveBeenCalled();
  });

  it("only renews on authenticated launch when the token or sender key changes", async () => {
    mocks.registration.mockResolvedValueOnce({ unchanged: true });
    expect(await reconcileNativePush("account")).toBeNull();
    expect(mocks.registration).toHaveBeenCalledWith({
      silent: true,
      knownTokenHash: "old-hash",
    });
    expect(mocks.post).not.toHaveBeenCalled();
    await reconcileNativePush("account");
    expect(mocks.saveSubscription).toHaveBeenCalled();
  });

  it("renews a relay endpoint that expired even if the app server still has its row", async () => {
    mocks.request.mockResolvedValueOnce({ status: 410 });
    await reconcileNativePush("account");
    expect(mocks.registration).toHaveBeenCalledWith({ silent: true });
    expect(mocks.saveSubscription).toHaveBeenCalled();
  });

  it("respects remote removal and preserves a failed revocation for retry", async () => {
    mocks.list.mockResolvedValue({ items: [] });
    mocks.request.mockRejectedValueOnce(new Error("offline"));
    expect(await reconcileNativePush("account")).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    expect(preferences.get("camply-native-push-revocations")).toContain(
      "old-revoke",
    );
    expect(preferences.has("camply-native-push-subscription-v2")).toBe(false);
    await reconcileNativePush("account");
    expect(preferences.get("camply-native-push-revocations")).toBe("[]");
  });

  it("clears device keys even if the app server cannot delete the subscription", async () => {
    mocks.deleteSubscription.mockRejectedValue(new Error("offline"));
    await clearNativePush();
    expect(mocks.reset).toHaveBeenCalled();
    expect(mocks.removePreference).toHaveBeenCalled();
  });

  it("keeps the active keys if explicit removal fails", async () => {
    mocks.deleteSubscription.mockRejectedValue(new Error("offline"));
    await expect(removeCurrentNativeSubscription("old")).rejects.toThrow(
      "offline",
    );
    expect(mocks.reset).not.toHaveBeenCalled();
    expect(mocks.removePreference).not.toHaveBeenCalled();
  });

  it("honors a remote removal even if the relay endpoint also expired", async () => {
    mocks.list.mockResolvedValue({ items: [] });
    mocks.request.mockResolvedValue({ status: 410 });
    expect(await reconcileNativePush("account")).toBeNull();
    expect(mocks.registration).not.toHaveBeenCalled();
    expect(mocks.saveSubscription).not.toHaveBeenCalled();
  });

  it("removes the current registration after automatic rotation", async () => {
    await reconcileNativePush("account");
    await expect(removeCurrentNativeSubscription("new")).resolves.toBe(true);
    expect(mocks.deleteSubscription).toHaveBeenCalledWith("new");
    expect(mocks.reset).toHaveBeenCalled();
    expect(mocks.request).toHaveBeenCalledWith(
      expect.objectContaining({
        method: "DELETE",
        url: endpoint,
        headers: { Authorization: "Bearer new-revoke" },
      }),
    );
  });

  it("keeps the credential when neither revocation nor durable queuing succeeds", async () => {
    mocks.setPreference.mockRejectedValueOnce(new Error("storage unavailable"));
    mocks.request.mockRejectedValueOnce(new Error("offline"));
    await clearNativePush();
    expect(preferences.get("camply-native-push-subscription-v2")).toContain(
      "old-revoke",
    );
    expect(mocks.removePreference).not.toHaveBeenCalled();
    expect(mocks.deleteSubscription).toHaveBeenCalledWith("old");

    mocks.list.mockResolvedValue({ items: [] });
    await reconcileNativePush("account");
    expect(preferences.has("camply-native-push-subscription-v2")).toBe(false);
    expect(mocks.request).toHaveBeenCalledTimes(2);
  });

  it("accepts only validated scan and dashboard tap routes", () => {
    const route =
      "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834#results";
    expect(notificationRoute(route)).toBe(route);
    const campsiteRoute =
      "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834?campsite_id=site-42#results";
    expect(notificationRoute(campsiteRoute)).toBe(campsiteRoute);
    const encodedRoute =
      "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834?campground_id=cg%207&campsite_id=site%2042#results";
    expect(notificationRoute(encodedRoute)).toBe(encodedRoute);
    expect(notificationRoute("/dashboard")).toBe("/dashboard");
    expect(notificationRoute("/notifications")).toBe("/notifications");
    expect(notificationRoute("//evil.example.test")).toBeUndefined();
    expect(notificationRoute("/dashboard/../admin")).toBeUndefined();
    expect(notificationRoute("/dashboard\n")).toBeUndefined();
  });
});
