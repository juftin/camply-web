import { Capacitor, CapacitorHttp } from "@capacitor/core";
import {
  nativePushAvailable,
  nativeWebPush,
  relayOrigin,
} from "@/lib/native-web-push";
import { notificationRoute } from "@/lib/notification-route";

export interface HostedPushRequest {
  id: string;
  deployment: string;
  documentId: string;
  operation: string;
  payload: Record<string, unknown>;
}

export type ReadHostedPush = (path: string) => Promise<{
  status: number;
  data?: {
    id?: string;
    endpoint?: string;
    client_type?: string;
    created_at?: string;
    expired_at?: string | null;
    pending_replacement?: boolean;
    vapid_public_key?: string;
  };
}>;

export interface HostedPushStorage {
  loadHostedPushState(): Promise<{ value: string }>;
  saveHostedPushState(options: { value: string }): Promise<void>;
}

interface Enrollment {
  enrollmentId: string;
  deployment: string;
  accountId: string;
  endpoint: string;
  revokeToken: string;
  documentId: string;
  expiresAt: number;
  subscriptionId?: string;
  previousSubscriptionId?: string;
  revoking?: boolean;
}

const uuid = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i;
// Renew 30 days before the hosted relay's 180-day registration limit.
const renewalAgeMs = 150 * 86_400_000;
let pending: Promise<unknown> = Promise.resolve();
let revocations: Promise<void> = Promise.resolve();
let selection: { deployment: string } | undefined;
let activeCommand: AbortController | undefined;
let retirementEpoch = 0;

function interruptible<T>(
  work: Promise<T>,
  signal: AbortSignal,
  onLate?: (value: T) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const stop = () => reject(signal.reason);
    signal.addEventListener("abort", stop, { once: true });
    if (signal.aborted) stop();
    void work.then(
      (value) => {
        signal.removeEventListener("abort", stop);
        if (signal.aborted) onLate?.(value);
        else resolve(value);
      },
      (error) => {
        signal.removeEventListener("abort", stop);
        reject(error);
      },
    );
  });
}

function relayEndpoint(endpoint: string): boolean {
  const url = new URL(endpoint);
  return (
    url.origin === relayOrigin().origin &&
    url.href === url.origin + url.pathname &&
    /^\/api\/push\/v1\/push\/[\w-]{32}$/.test(url.pathname)
  );
}

async function revokeRelay(enrollment: Enrollment): Promise<boolean> {
  if (!relayEndpoint(enrollment.endpoint)) return false;
  const response = await CapacitorHttp.request({
    method: "DELETE",
    url: enrollment.endpoint,
    headers: { Authorization: `Bearer ${enrollment.revokeToken}` },
    connectTimeout: 3_000,
    readTimeout: 3_000,
    disableRedirects: true,
  }).catch(() => null);
  return response?.status === 204 || response?.status === 410;
}

function serialize<T>(operation: () => Promise<T>): Promise<T> {
  const result = pending.then(operation);
  pending = result.catch(() => {});
  return result;
}

async function retireAccount(
  request: HostedPushRequest,
  read: ReadHostedPush,
  storage: HostedPushStorage,
  assertCurrent: () => void,
): Promise<object> {
  const accountId = request.payload.accountId;
  const identity = await read("api/me");
  assertCurrent();
  if (
    typeof accountId !== "string" ||
    !uuid.test(accountId) ||
    identity.status !== 200 ||
    identity.data?.id !== accountId
  ) {
    throw new Error("The active account changed");
  }
  retirementEpoch += 1;
  activeCommand?.abort(new Error("Push account retired"));
  await serialize(async () => {
    const { value } = await storage.loadHostedPushState();
    const entries: Enrollment[] = JSON.parse(value);
    await queueRevocations(
      entries,
      (entry) =>
        entry.deployment === request.deployment &&
        entry.accountId === accountId,
      () => storage.saveHostedPushState({ value: JSON.stringify(entries) }),
    );
  });
  void retryHostedPushRevocations(storage).catch(() => {});
  return { ok: true };
}

export function retryHostedPushRevocations(
  storage: HostedPushStorage,
): Promise<void> {
  const result = revocations.then(async () => {
    const entries: Enrollment[] = await serialize(async () =>
      JSON.parse((await storage.loadHostedPushState()).value),
    );
    const revoked = new Set<string>();
    for (const entry of entries) {
      if (entry.revoking && (await revokeRelay(entry)))
        revoked.add(entry.enrollmentId);
    }
    if (!revoked.size) return;
    await serialize(async () => {
      const latest: Enrollment[] = JSON.parse(
        (await storage.loadHostedPushState()).value,
      );
      await storage.saveHostedPushState({
        value: JSON.stringify(
          latest.filter((entry) => !revoked.has(entry.enrollmentId)),
        ),
      });
    });
  });
  revocations = result.catch(() => {});
  return result;
}

async function queueRevocations(
  entries: Enrollment[],
  shouldRetire: (entry: Enrollment) => boolean,
  save: () => Promise<void>,
): Promise<void> {
  const retired = entries.filter(
    (entry) => !entry.revoking && shouldRetire(entry),
  );
  if (!retired.length) return;
  for (const entry of retired) entry.revoking = true;
  await save();
}

export function selectHostedPushDeployment(
  deployment: string,
  storage: HostedPushStorage,
): Promise<void> {
  if (selection?.deployment !== deployment) selection = { deployment };
  return serialize(async () => {
    const { value } = await storage.loadHostedPushState();
    const entries: Enrollment[] = JSON.parse(value);
    const save = () =>
      storage.saveHostedPushState({ value: JSON.stringify(entries) });
    await queueRevocations(
      entries,
      (entry) => entry.deployment !== deployment,
      save,
    );
  }).then(() => retryHostedPushRevocations(storage));
}

async function operate(
  request: HostedPushRequest,
  read: ReadHostedPush,
  storage: HostedPushStorage,
  assertCurrent: () => void,
  signal: AbortSignal,
): Promise<object> {
  const { deployment, documentId, operation, payload } = request;
  const { accountId, subscriptionId, enrollmentId, renewSubscriptionId } =
    payload;
  if (
    !nativePushAvailable() ||
    typeof accountId !== "string" ||
    !uuid.test(accountId)
  ) {
    throw new Error("Native push unavailable");
  }
  const base = new URL(deployment);
  if (
    base.protocol !== "https:" ||
    base.username ||
    base.password ||
    base.search ||
    base.hash ||
    !base.pathname.endsWith("/")
  )
    throw new Error("Invalid deployment");
  async function subscription(id: string) {
    if (!uuid.test(id)) throw new Error("Invalid subscription");
    return read(
      `api/me/web-push/subscriptions/${id}?expected_account_id=${accountId}`,
    );
  }

  const identity = await read("api/me");
  assertCurrent();
  if (identity.status !== 200 || identity.data?.id !== accountId) {
    throw new Error("The active account changed");
  }
  const { value } = await storage.loadHostedPushState();
  const entries: Enrollment[] = JSON.parse(value);
  const save = () =>
    storage.saveHostedPushState({ value: JSON.stringify(entries) });

  assertCurrent();
  await queueRevocations(
    entries,
    (entry) => entry.deployment === deployment && entry.accountId !== accountId,
    save,
  );
  void retryHostedPushRevocations(storage).catch(() => {});
  async function revoke(enrollment: Enrollment) {
    enrollment.revoking = true;
    await save();
  }

  const owned = entries.filter(
    (item) =>
      !item.revoking &&
      item.deployment === deployment &&
      item.accountId === accountId,
  );
  const enrollment = owned.find(
    (item) =>
      item.enrollmentId === enrollmentId && item.documentId === documentId,
  );

  async function recoverPreparations() {
    for (const item of owned) {
      if (item.subscriptionId) continue;
      const found = await subscription(item.enrollmentId);
      assertCurrent();
      if (
        found.status === 200 &&
        found.data?.endpoint === item.endpoint &&
        found.data.client_type === "mobile_app"
      ) {
        if (
          found.data.pending_replacement !== false &&
          found.data.expired_at &&
          item.previousSubscriptionId
        ) {
          const prior = await subscription(item.previousSubscriptionId);
          assertCurrent();
          if (prior.status === 404) {
            await queueRevocations(entries, (entry) => entry === item, save);
            continue;
          }
          if (prior.status !== 200) continue;
        }
        item.subscriptionId = item.enrollmentId;
        await save();
      } else if (found.status === 404 && item.expiresAt <= Date.now()) {
        await queueRevocations(entries, (entry) => entry === item, save);
      }
    }
  }

  switch (operation) {
    case "consumePushTap": {
      const tap = await nativeWebPush().consumeRoute();
      assertCurrent();
      const route = notificationRoute(tap.url);
      const target = owned.find(
        (item) =>
          item.subscriptionId &&
          item.subscriptionId === tap.subscriptionId &&
          typeof tap.registrationId === "string" &&
          /^[\w-]{32}$/.test(tap.registrationId) &&
          item.endpoint.endsWith(`/${tap.registrationId}`),
      );
      if (!route || !target?.subscriptionId) return {};
      const current = await subscription(target.subscriptionId);
      assertCurrent();
      if (
        current.status !== 200 ||
        current.data?.endpoint !== target.endpoint ||
        current.data.client_type !== "mobile_app" ||
        current.data.expired_at
      )
        return {};
      return { route };
    }
    case "syncPushAccount":
      await recoverPreparations();
      return { ok: true };
    case "preparePush": {
      await recoverPreparations();
      if (owned.some((item) => !item.revoking && !item.subscriptionId)) {
        throw new Error("A device registration is already in progress");
      }
      const config = await read("api/me/web-push/config");
      const vapidKey: unknown = config.data?.vapid_public_key;
      if (
        config.status !== 200 ||
        typeof vapidKey !== "string" ||
        vapidKey !== payload.vapidKey
      ) {
        throw new Error("The push configuration changed");
      }
      const previous = owned.find(
        (item) => !item.revoking && item.subscriptionId,
      );
      const current = previous?.subscriptionId
        ? await subscription(previous.subscriptionId)
        : null;
      if (current && current.status !== 200 && current.status !== 404)
        throw new Error("Could not verify the prior registration");
      if (previous && current?.status === 404) await revoke(previous);
      if (
        renewSubscriptionId !== undefined &&
        (previous?.subscriptionId !== renewSubscriptionId ||
          current?.status !== 200 ||
          current.data?.endpoint !== previous?.endpoint ||
          current.data?.client_type !== "mobile_app" ||
          current.data.pending_replacement === true)
      ) {
        throw new Error("Registration is no longer eligible for renewal");
      }
      const credentials = await interruptible(
        nativeWebPush().registration({
          silent: renewSubscriptionId !== undefined,
        }),
        signal,
      );
      assertCurrent();
      const keys = await interruptible(nativeWebPush().getKeys(), signal);
      const platform = Capacitor.getPlatform();
      const registration = CapacitorHttp.post({
        url: new URL("/api/push/v1/register", relayOrigin()).href,
        headers: { "Content-Type": "application/json" },
        data: {
          fcm_token: credentials.fcm_token,
          attest_token: credentials.attest_token,
          platform,
          vapid_key: vapidKey,
        },
        connectTimeout: 5_000,
        readTimeout: 10_000,
        disableRedirects: true,
      }).then((response) => {
        const endpoint: unknown = response.data?.endpoint;
        const revokeToken: unknown = response.data?.revoke_token;
        if (
          response.status !== 200 ||
          typeof endpoint !== "string" ||
          !relayEndpoint(endpoint) ||
          typeof revokeToken !== "string" ||
          !revokeToken
        ) {
          throw new Error(
            `The push relay rejected the registration (HTTP ${response.status})`,
          );
        }
        return {
          enrollmentId: crypto.randomUUID(),
          deployment,
          documentId,
          accountId,
          endpoint,
          revokeToken,
          expiresAt: Date.now() + 120_000,
          previousSubscriptionId:
            current?.status === 200 ? previous?.subscriptionId : undefined,
        } satisfies Enrollment;
      });
      const prepared = await interruptible(registration, signal, (entry) => {
        void serialize(async () => {
          const { value } = await storage.loadHostedPushState();
          const saved: Enrollment[] = JSON.parse(value);
          saved.push({ ...entry, revoking: true });
          await storage.saveHostedPushState({ value: JSON.stringify(saved) });
        })
          .then(
            () => retryHostedPushRevocations(storage),
            () => revokeRelay(entry),
          )
          .catch(() => {});
      });
      entries.unshift(prepared);
      try {
        await save();
      } catch (error) {
        await revokeRelay(prepared);
        throw error;
      }
      assertCurrent();
      return {
        ...keys,
        endpoint: prepared.endpoint,
        enrollmentId: prepared.enrollmentId,
        preparedSubscriptionId: prepared.enrollmentId,
        deviceLabel: platform === "ios" ? "Camply on iOS" : "Camply on Android",
        ...(prepared.previousSubscriptionId && {
          replaceSubscriptionId: prepared.previousSubscriptionId,
        }),
      };
    }
    case "commitPush": {
      if (!enrollment || typeof subscriptionId !== "string")
        return { ok: false };
      if (enrollment.subscriptionId)
        return { ok: enrollment.subscriptionId === subscriptionId };
      const verified = await subscription(subscriptionId);
      assertCurrent();
      if (
        verified.status !== 200 ||
        verified.data?.endpoint !== enrollment.endpoint ||
        verified.data?.client_type !== "mobile_app" ||
        enrollment.expiresAt <= Date.now()
      )
        return { ok: false };
      enrollment.subscriptionId = subscriptionId;
      await save();
      return { ok: true };
    }
    case "abortPush":
      if (!enrollment || enrollment.subscriptionId) return { ok: false };
      await revoke(enrollment);
      return { ok: true };
    case "removePush": {
      if (typeof subscriptionId !== "string") return { ok: false };
      const retired = owned.find(
        (item) => item.subscriptionId === subscriptionId,
      );
      if ((await subscription(subscriptionId)).status !== 404)
        return { ok: false };
      if (retired) await revoke(retired);
      return { ok: true };
    }
    case "reconcilePush": {
      for (const item of owned) {
        const id = item.subscriptionId ?? item.enrollmentId;
        const found = await subscription(id);
        if (found.status === 404) {
          if (item.subscriptionId || item.expiresAt <= Date.now())
            await revoke(item);
          continue;
        }
        if (
          found.status !== 200 ||
          found.data?.endpoint !== item.endpoint ||
          found.data.client_type !== "mobile_app"
        ) {
          throw new Error("Could not verify the saved registration");
        }
        if (!item.subscriptionId) {
          item.subscriptionId = id;
          await save();
        }
        if (!found.data.expired_at) {
          const prior = owned.find(
            (entry) => entry.subscriptionId === item.previousSubscriptionId,
          );
          if (
            prior?.subscriptionId &&
            (await subscription(prior.subscriptionId)).status === 404
          ) {
            await revoke(prior);
          }
          const due =
            Date.now() - Date.parse(found.data.created_at ?? "") >=
            renewalAgeMs;
          return {
            subscriptionId: id,
            ...(due && { renewSubscriptionId: id }),
          };
        }
        if (
          found.data.pending_replacement !== false &&
          item.previousSubscriptionId
        ) {
          const prior = await subscription(item.previousSubscriptionId);
          if (prior.status === 200) {
            return {
              subscriptionId: item.previousSubscriptionId,
              pendingSubscriptionId: item.subscriptionId,
            };
          }
          if (prior.status !== 404)
            throw new Error("Could not verify the prior registration");
          await revoke(item);
          continue;
        }
        return { subscriptionId: null, renewSubscriptionId: id };
      }
      return { subscriptionId: null };
    }
    default:
      throw new Error("Unsupported push operation");
  }
}

export function handleHostedPush(
  request: HostedPushRequest,
  read: ReadHostedPush,
  storage: HostedPushStorage,
): Promise<object> {
  const current = selection;
  const assertSelection = () => {
    if (
      selection !== current ||
      (current && current.deployment !== request.deployment)
    ) {
      throw new Error("Selected deployment changed");
    }
  };
  if (request.operation === "retirePushAccount") {
    return retireAccount(request, read, storage, assertSelection);
  }
  const epoch = retirementEpoch;
  return serialize(async () => {
    const controller = new AbortController();
    const assertCurrent = () => {
      assertSelection();
      if (epoch !== retirementEpoch) throw new Error("Push account retired");
    };
    assertCurrent();
    activeCommand = controller;
    try {
      return await operate(
        request,
        (path) => interruptible(read(path), controller.signal),
        storage,
        assertCurrent,
        controller.signal,
      );
    } finally {
      activeCommand = undefined;
    }
  });
}
