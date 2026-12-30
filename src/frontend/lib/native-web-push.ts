import {
  Capacitor,
  registerPlugin,
  type PluginListenerHandle,
} from "@capacitor/core";

interface NativeWebPushPlugin {
  getKeys(): Promise<{ p256dh: string; auth: string }>;
  registration(options: {
    silent: boolean;
  }): Promise<{ fcm_token: string; attest_token: string }>;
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

export function relayOrigin(): URL {
  const relay = new URL(import.meta.env.VITE_CAMPLY_PUSH_BRIDGE_URL);
  if (relay.protocol !== "https:" || relay.href !== relay.origin + "/") {
    throw new Error("Invalid push relay");
  }
  return relay;
}

export function nativePushAvailable(): boolean {
  if (Capacitor.isPluginAvailable?.("WebPushCrypto") !== true) return false;
  try {
    relayOrigin();
    return true;
  } catch {
    return false;
  }
}
