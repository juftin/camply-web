import {
  Capacitor,
  CapacitorHttp,
  registerPlugin,
  type PluginListenerHandle,
} from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";
import {
  deleteWebPushSubscription,
  getWebPushConfig,
  listWebPushSubscriptions,
  registerWebPushSubscription,
} from "@/lib/api";
import { getMobileServer } from "@/lib/mobile-server";
import type { WebPushSubscriptionItem } from "@/lib/structs";

interface NativeWebPushPlugin {
  getKeys(): Promise<{ p256dh: string; auth: string }>;
  registration(options: {
    silent: boolean;
    knownTokenHash?: string;
  }): Promise<
    | { fcm_token: string; attest_token: string; token_hash: string }
    | { unchanged: true }
  >;
  reset(): Promise<void>;
  consumeRoute(): Promise<{
    url?: string;
    subscriptionId?: string;
    registrationId?: string;
  }>;
  addListener(
    event: "notificationTap",
    listener: () => void,
  ): Promise<PluginListenerHandle>;
}

let plugin: NativeWebPushPlugin | undefined;

export function nativeWebPush(): NativeWebPushPlugin {
  plugin ??= registerPlugin<NativeWebPushPlugin>("WebPushCrypto");
  return plugin;
}

interface RelayRegistration {
  endpoint: string;
  revokeToken: string;
}

interface NativeSubscription extends RelayRegistration {
  id: string;
  account: string;
  server: string;
  tokenHash: string;
  vapidKey: string;
  registeredAt: number;
}

const subscriptionKey = "camply-native-push-subscription-v2";
const pendingRevocationsKey = "camply-native-push-revocations";
const renewalInterval = 90 * 24 * 60 * 60 * 1000;
let pending: Promise<unknown> = Promise.resolve();

function serialize<T>(operation: () => Promise<T>): Promise<T> {
  const result = pending.then(operation);
  pending = result.catch(() => {});
  return result;
}

export function nativePushAvailable(): boolean {
  return (
    Boolean(import.meta.env.VITE_CAMPLY_PUSH_BRIDGE_URL) &&
    Capacitor.isPluginAvailable?.("WebPushCrypto") === true
  );
}

function bridgeOrigin(): URL {
  const bridge = new URL(import.meta.env.VITE_CAMPLY_PUSH_BRIDGE_URL);
  if (bridge.protocol !== "https:" || bridge.href !== bridge.origin + "/") {
    throw new Error("The push bridge must be an HTTPS origin.");
  }
  return bridge;
}

function validRelayEndpoint(value: string): boolean {
  const endpoint = new URL(value);
  return (
    endpoint.href === endpoint.origin + endpoint.pathname &&
    endpoint.origin === bridgeOrigin().origin &&
    /^\/api\/push\/v1\/push\/[\w-]{32}$/.test(endpoint.pathname)
  );
}

async function readPreference<T>(key: string, fallback: T): Promise<T> {
  const { value } = await Preferences.get({ key });
  return value ? (JSON.parse(value) as T) : fallback;
}

async function readSubscription(): Promise<NativeSubscription | null> {
  return readPreference<NativeSubscription | null>(subscriptionKey, null);
}

export async function currentNativeSubscription(
  account?: string,
): Promise<string | null> {
  if (!nativePushAvailable()) return null;
  const subscription = await readSubscription();
  return subscription && (!account || belongsTo(subscription, account))
    ? subscription.id
    : null;
}

async function relayStatus(
  registration: RelayRegistration,
  method: "GET" | "DELETE",
): Promise<number> {
  if (!validRelayEndpoint(registration.endpoint)) {
    throw new Error("Invalid stored relay endpoint.");
  }
  const response = await CapacitorHttp.request({
    method,
    url: registration.endpoint,
    headers: { Authorization: `Bearer ${registration.revokeToken}` },
    connectTimeout: 5000,
    readTimeout: 5000,
    disableRedirects: true,
  });
  return response.status;
}

async function queueRevocation(registration: RelayRegistration): Promise<void> {
  const queue = await readPreference<RelayRegistration[]>(
    pendingRevocationsKey,
    [],
  );
  if (queue.some(({ endpoint }) => endpoint === registration.endpoint)) return;

  await Preferences.set({
    key: pendingRevocationsKey,
    value: JSON.stringify([...queue, registration]),
  });
}

async function revokeOrQueue(registration: RelayRegistration): Promise<void> {
  try {
    await queueRevocation(registration);
  } catch (error) {
    const status = await relayStatus(registration, "DELETE").catch(() => 0);
    if (status !== 204 && status !== 410) throw error;
    return;
  }
  await retryRevocations().catch(() => {});
}

async function retryRevocations(): Promise<void> {
  const queue = await readPreference<RelayRegistration[]>(
    pendingRevocationsKey,
    [],
  );
  if (queue.length === 0) return;
  const cleared = await Promise.all(
    queue.map(async (registration) => {
      const status = await relayStatus(registration, "DELETE").catch(() => 0);
      return status === 204 || status === 410;
    }),
  );
  const remaining = queue.filter((_registration, index) => !cleared[index]);
  await Preferences.set({
    key: pendingRevocationsKey,
    value: JSON.stringify(remaining),
  });
}

async function registerNativePush(
  account: string,
  previous: NativeSubscription | null,
  silent: boolean,
): Promise<WebPushSubscriptionItem | null> {
  const config = await getWebPushConfig();
  const knownTokenHash =
    previous?.vapidKey === config.vapid_public_key &&
    Date.now() - previous.registeredAt < renewalInterval
      ? previous.tokenHash
      : undefined;
  const credentials = await nativeWebPush().registration({
    silent,
    ...(silent && knownTokenHash ? { knownTokenHash } : {}),
  });
  if ("unchanged" in credentials) return null;
  const keys = await nativeWebPush().getKeys();
  const platform = Capacitor.getPlatform();
  const response = await CapacitorHttp.post({
    url: new URL("/api/push/v1/register", bridgeOrigin()).href,
    headers: { "Content-Type": "application/json" },
    data: {
      fcm_token: credentials.fcm_token,
      attest_token: credentials.attest_token,
      platform,
      vapid_key: config.vapid_public_key,
    },
    connectTimeout: 10000,
    readTimeout: 15000,
    disableRedirects: true,
  });
  const endpoint = response.data?.endpoint;
  const revokeToken = response.data?.revoke_token;
  if (
    response.status !== 200 ||
    typeof endpoint !== "string" ||
    typeof revokeToken !== "string" ||
    !validRelayEndpoint(endpoint)
  ) {
    throw new Error("The push bridge could not register this device.");
  }
  let saved: WebPushSubscriptionItem | undefined;
  try {
    saved = await registerWebPushSubscription(
      {
        ...keys,
        endpoint,
        device_label:
          platform === "ios" ? "Camply on iOS" : "Camply on Android",
        client_type: "mobile_app",
        ...(previous ? { replace_subscription_id: previous.id } : {}),
      },
      account,
    );
    if (previous) await revokeOrQueue(previous);
    const record: NativeSubscription = {
      id: saved.id,
      account,
      server: getMobileServer()?.url ?? "",
      endpoint,
      revokeToken,
      tokenHash: credentials.token_hash,
      vapidKey: config.vapid_public_key,
      registeredAt: Date.now(),
    };
    await Preferences.set({
      key: subscriptionKey,
      value: JSON.stringify(record),
    });
  } catch (error) {
    await revokeOrQueue({ endpoint, revokeToken }).catch(() => {});
    if (saved)
      await deleteWebPushSubscription(saved.id, account).catch(() => {});
    throw error;
  }
  return saved;
}

export function enableNativePush(
  account: string,
): Promise<WebPushSubscriptionItem | null> {
  return serialize(async () => {
    await retryRevocations().catch(() => {});
    const previous = await readSubscription();
    if (previous && belongsTo(previous, account)) {
      const subscriptions = await listWebPushSubscriptions();
      if (subscriptions.items.some((item) => item.id === previous.id)) {
        return registerNativePush(account, previous, false);
      }
    }
    if (previous && !(await clearSubscription(previous))) {
      throw new Error(
        "Could not retire the previous notification registration. Try again.",
      );
    }
    return registerNativePush(account, null, false);
  });
}

function belongsTo(subscription: NativeSubscription, account: string): boolean {
  return (
    subscription.account === account &&
    subscription.server === (getMobileServer()?.url ?? "")
  );
}

export function reconcileNativePush(
  account?: string,
): Promise<WebPushSubscriptionItem | null> {
  if (!nativePushAvailable()) return Promise.resolve(null);
  return serialize(async () => {
    await retryRevocations().catch(() => {});
    if (!account) return null;
    const previous = await readSubscription();
    if (!previous) return null;
    if (!belongsTo(previous, account)) {
      await clearSubscription(previous);
      return null;
    }
    const subscriptions = await listWebPushSubscriptions();
    const enrollment = subscriptions.items.find(
      (item) => item.id === previous.id,
    );
    if (!enrollment) {
      await clearSubscription(previous);
      return null;
    }
    const status = await relayStatus(previous, "GET");
    if (status === 410 || (status === 204 && enrollment.expired_at)) {
      return registerNativePush(
        account,
        { ...previous, registeredAt: 0 },
        true,
      );
    }
    if (status !== 204) return null;
    return registerNativePush(account, previous, true);
  });
}

async function clearSubscription(
  subscription: NativeSubscription | null,
): Promise<boolean> {
  await nativeWebPush()
    .reset()
    .catch(() => {});
  try {
    if (subscription) await revokeOrQueue(subscription);
  } catch {
    // Keep the existing credential when neither revocation nor queue retention succeeded.
    return false;
  }
  await Preferences.remove({ key: subscriptionKey }).catch(() => {});
  return true;
}

export function removeCurrentNativeSubscription(id: string): Promise<boolean> {
  if (!nativePushAvailable()) return Promise.resolve(false);
  return serialize(async () => {
    const current = await readSubscription();
    if (!current || current.id !== id) return false;
    await deleteWebPushSubscription(id);
    await clearSubscription(current);
    return true;
  });
}

export function clearNativePush(): Promise<void> {
  if (!nativePushAvailable()) return Promise.resolve();
  return serialize(async () => {
    const subscription = await readSubscription().catch(() => undefined);
    if (subscription === undefined) {
      await nativeWebPush()
        .reset()
        .catch(() => {});
      return;
    }
    await clearSubscription(subscription);
    if (subscription)
      await deleteWebPushSubscription(subscription.id).catch(() => {});
  });
}

export function notificationRoute(value?: string): string | undefined {
  if (!value || value !== value.trim()) return undefined;
  return /^(?:\/notifications|\/dashboard(?:\/scans\/[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}(?:\?(?:campsite_id|campground_id)=[^&#\s]+(?:&(?:campsite_id|campground_id)=[^&#\s]+)?)?(?:#results)?)?)$/i.test(
    value,
  )
    ? value
    : undefined;
}
