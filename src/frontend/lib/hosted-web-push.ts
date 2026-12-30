import { isAxiosError } from "axios";
import {
  confirmWebPushReplacement,
  deleteWebPushSubscription,
  getWebPushConfig,
  registerWebPushSubscription,
  stageWebPushReplacement,
} from "@/lib/api";
import { requestHostedPush } from "@/lib/hosted-native";
import type { WebPushSubscriptionItem } from "@/lib/structs";

export function enableHostedPush(
  accountId: string,
): Promise<WebPushSubscriptionItem> {
  return enrollHostedPush(accountId);
}

async function enrollHostedPush(
  accountId: string,
  renewSubscriptionId?: string,
): Promise<WebPushSubscriptionItem> {
  const config = await getWebPushConfig();
  const prepared = await requestHostedPush("preparePush", {
    accountId,
    vapidKey: config.vapid_public_key,
    ...(renewSubscriptionId && { renewSubscriptionId }),
  });
  const {
    enrollmentId,
    endpoint,
    p256dh,
    auth,
    deviceLabel,
    replaceSubscriptionId,
    preparedSubscriptionId,
  } = prepared;
  if (
    typeof enrollmentId !== "string" ||
    !/^[\w-]{1,128}$/.test(enrollmentId)
  ) {
    throw new Error("The app returned an invalid registration.");
  }

  let saved: WebPushSubscriptionItem | undefined;
  try {
    if (
      renewSubscriptionId !== undefined &&
      replaceSubscriptionId !== renewSubscriptionId
    ) {
      throw new Error("Registration is no longer eligible for renewal");
    }
    const url = typeof endpoint === "string" ? new URL(endpoint) : null;
    if (
      !url ||
      url.protocol !== "https:" ||
      url.href !== url.origin + url.pathname ||
      !/^\/api\/push\/v1\/push\/[\w-]{32}$/.test(url.pathname) ||
      typeof p256dh !== "string" ||
      typeof auth !== "string" ||
      typeof deviceLabel !== "string" ||
      (replaceSubscriptionId !== undefined &&
        typeof replaceSubscriptionId !== "string")
    ) {
      throw new Error("The app returned an invalid registration.");
    }
    const subscription = {
      endpoint: url.href,
      p256dh,
      auth,
      device_label: deviceLabel,
      client_type: "mobile_app" as const,
      ...(typeof preparedSubscriptionId === "string" && {
        subscription_id: preparedSubscriptionId,
      }),
    };
    saved =
      replaceSubscriptionId === undefined
        ? await registerWebPushSubscription(subscription, accountId)
        : await stageWebPushReplacement(
            { ...subscription, replace_subscription_id: replaceSubscriptionId },
            accountId,
          );
    const committed = await requestHostedPush("commitPush", {
      enrollmentId,
      accountId,
      subscriptionId: saved.id,
    });
    if (committed.ok !== true)
      throw new Error("The app could not finish registering this device.");
  } catch (error) {
    // An unacknowledged commit may have succeeded. Only remove the row if
    // the app confirms it aborted the prepared enrollment.
    const aborted = await requestHostedPush("abortPush", {
      enrollmentId,
      accountId,
    }).catch(() => null);
    const cleanupId =
      saved?.id ??
      (typeof preparedSubscriptionId === "string"
        ? preparedSubscriptionId
        : undefined);
    if (cleanupId && aborted?.ok === true) {
      await deleteWebPushSubscription(cleanupId, accountId).catch(() => {});
    }
    throw error;
  }
  if (replaceSubscriptionId === undefined) return saved;

  let activated: WebPushSubscriptionItem;
  try {
    activated = await confirmWebPushReplacement(saved.id, accountId);
  } catch (error) {
    if (isAxiosError(error) && error.response?.status === 404) {
      await deleteWebPushSubscription(saved.id, accountId).catch(() => {});
      await retireHostedRelay(accountId, saved.id).catch(() => {});
    }
    throw error;
  }
  await retireHostedRelay(accountId, replaceSubscriptionId).catch(() => {});
  return activated;
}

export async function reconcileHostedPush(
  accountId: string,
): Promise<string | null> {
  return (await refreshHostedPush(accountId)).id;
}

type PushRefresh = { id: string | null; renewed: boolean };
const refreshes = new Map<string, Promise<PushRefresh>>();

export function refreshHostedPush(accountId: string): Promise<PushRefresh> {
  const existing = refreshes.get(accountId);
  if (existing) return existing;
  const refresh = refreshRegistration(accountId).finally(() => {
    refreshes.delete(accountId);
  });
  refreshes.set(accountId, refresh);
  return refresh;
}

async function refreshRegistration(accountId: string): Promise<PushRefresh> {
  const { subscriptionId, pendingSubscriptionId, renewSubscriptionId } =
    await requestHostedPush("reconcilePush", { accountId });
  if (
    typeof pendingSubscriptionId === "string" &&
    typeof subscriptionId === "string"
  ) {
    try {
      const activated = await confirmWebPushReplacement(
        pendingSubscriptionId,
        accountId,
      );
      await retireHostedRelay(accountId, subscriptionId).catch(() => {});
      return { id: activated.id, renewed: true };
    } catch (error) {
      if (!isAxiosError(error) || error.response?.status !== 404) throw error;
      await deleteWebPushSubscription(pendingSubscriptionId, accountId).catch(
        () => {},
      );
      await retireHostedRelay(accountId, pendingSubscriptionId).catch(() => {});
      return { id: null, renewed: false };
    }
  }
  const id = typeof subscriptionId === "string" ? subscriptionId : null;
  if (typeof renewSubscriptionId === "string") {
    const renewed = await enrollHostedPush(
      accountId,
      renewSubscriptionId,
    ).catch(() => null);
    if (renewed) return { id: renewed.id, renewed: true };
  }
  return { id, renewed: false };
}

export async function removeHostedPush(
  accountId: string,
  subscriptionId: string,
): Promise<void> {
  await deleteWebPushSubscription(subscriptionId, accountId);
  await retireHostedRelay(accountId, subscriptionId);
}

async function retireHostedRelay(
  accountId: string,
  subscriptionId: string,
): Promise<void> {
  const result = await requestHostedPush("removePush", {
    accountId,
    subscriptionId,
  });
  if (result.ok !== true)
    throw new Error("The app could not finish removing this device.");
}
