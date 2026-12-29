import { getHostedPushAccessToken } from "@/lib/api";

// Android and iOS allow 15 seconds for the hosted page to finish loading.
const HOSTED_DOCUMENT_READY_TIMEOUT_MS = 15_000;

interface NativeCapabilities {
  version: 1;
  nativePush: boolean;
}

interface NativeMessagePort {
  postMessage(message: string): void;
  addEventListener(
    type: "message",
    listener: (event: { data: unknown }) => void,
  ): void;
  removeEventListener(
    type: "message",
    listener: (event: { data: unknown }) => void,
  ): void;
}

type HostedWindow = Window & {
  camplyNativeDocument?: string;
  camplyNative?: NativeMessagePort;
  camplyAuth0?: NativeMessagePort;
  webkit?: {
    messageHandlers?: {
      camplyNative?: { postMessage(message: string): Promise<unknown> };
      camplyAuth0?: { postMessage(message: string): Promise<unknown> };
    };
  };
};

function requestHostedNative<T>(
  channel: "camplyNative" | "camplyAuth0",
  operation: string,
  payload: object,
  result: (value: unknown) => T | null,
  timeoutMs: number,
  onError?: (message: string) => void,
  readyTimeoutMs?: number,
): Promise<T | null> {
  const page: HostedWindow = window;
  const android = page[channel];
  const ios = page.webkit?.messageHandlers?.[channel];
  if (!android && !ios) return Promise.resolve(null);

  return new Promise((resolve) => {
    const requestId = crypto.randomUUID();
    let timeout = window.setTimeout(
      () => finish(null),
      readyTimeoutMs ?? timeoutMs,
    );

    function finish(value: T | null) {
      window.clearTimeout(timeout);
      page.removeEventListener("camply-native-ready", send);
      page.removeEventListener("pagehide", cancel);
      android?.removeEventListener("message", receive);
      resolve(value);
    }

    function cancel() {
      finish(null);
    }

    function accept(raw: unknown) {
      if (typeof raw !== "string") return;
      try {
        const reply = JSON.parse(raw);
        if (reply?.requestId !== requestId) return;
        if (typeof reply.errorMessage === "string" && reply.errorMessage) {
          onError?.(reply.errorMessage);
        }
        finish(result(reply.result));
      } catch {
        // An unrelated or malformed message must not complete this request.
      }
    }

    function receive(event: { data: unknown }) {
      accept(event.data);
    }

    function send() {
      const documentId = page.camplyNativeDocument;
      if (typeof documentId !== "string") return;
      page.removeEventListener("camply-native-ready", send);
      if (readyTimeoutMs !== undefined) {
        window.clearTimeout(timeout);
        timeout = window.setTimeout(() => finish(null), timeoutMs);
      }
      const message = JSON.stringify({
        version: 1,
        requestId,
        documentId,
        operation,
        payload,
      });
      try {
        if (ios) void ios.postMessage(message).then(accept, cancel);
        else android?.postMessage(message);
      } catch {
        cancel();
      }
    }

    page.addEventListener("pagehide", cancel, { once: true });
    page.addEventListener("camply-native-ready", send);
    android?.addEventListener("message", receive);
    send();
  });
}

export function discoverNativeCapabilities(): Promise<NativeCapabilities | null> {
  return requestHostedNative(
    "camplyNative",
    "capabilities",
    {},
    (result) => {
      const value = result as Partial<NativeCapabilities> | null | undefined;
      return value?.version === 1 && typeof value.nativePush === "boolean"
        ? { version: 1, nativePush: value.nativePush }
        : null;
    },
    1_500,
    undefined,
    HOSTED_DOCUMENT_READY_TIMEOUT_MS,
  );
}

export async function requestHostedPush(
  operation:
    | "preparePush"
    | "commitPush"
    | "abortPush"
    | "reconcilePush"
    | "removePush"
    | "syncPushAccount"
    | "retirePushAccount"
    | "consumePushTap",
  payload: object,
  timeoutMs = 60_000,
): Promise<Record<string, unknown>> {
  const accessToken = await getHostedPushAccessToken();
  let errorMessage = "";
  const result = await requestHostedNative(
    "camplyNative",
    operation,
    { ...payload, ...(accessToken && { accessToken }) },
    (value) =>
      value && typeof value === "object" && !Array.isArray(value)
        ? (value as Record<string, unknown>)
        : null,
    timeoutMs,
    (message) => {
      errorMessage = message;
    },
  );
  if (!result)
    throw new Error(
      errorMessage || "The app could not complete notification setup.",
    );
  return result;
}

export async function updateHostedPushAccount(
  accountId: string | undefined,
  operation: "syncPushAccount" | "retirePushAccount",
): Promise<void> {
  if (!accountId) return;
  try {
    if (!(await discoverNativeCapabilities())?.nativePush) return;
    await requestHostedPush(operation, { accountId }, 6_000);
  } catch {
    // Enrollment cleanup is optional and must not prevent login or logout.
  }
}

export function hasHostedSignInBridge(): boolean {
  const page: HostedWindow = window;
  return Boolean(page.camplyAuth0 || page.webkit?.messageHandlers?.camplyAuth0);
}

export function supportsHostedHttpsCallback(): boolean {
  const page: HostedWindow = window;
  return Boolean(
    page.camplyAuth0 && !page.webkit?.messageHandlers?.camplyAuth0,
  );
}

async function openHostedBrowser(
  operation: "openAuth0" | "openBrowserSignIn" | "openSessionSignIn",
  payload: object,
): Promise<void> {
  const opened = await requestHostedNative(
    "camplyAuth0",
    operation,
    payload,
    (result) =>
      (result as { opened?: unknown } | null | undefined)?.opened === true
        ? true
        : null,
    8_000,
  );
  if (!opened) throw new Error("Camply could not open the sign-in browser.");
}

export function openHostedAuth0(url: string): Promise<void> {
  return openHostedBrowser("openAuth0", { url });
}

export function openHostedSessionSignIn(
  state: string,
  challenge: string,
): Promise<void> {
  return openHostedBrowser("openSessionSignIn", { state, challenge });
}

export function openHostedBrowserSignIn(): Promise<void> {
  return openHostedBrowser("openBrowserSignIn", {});
}

export function hasHostedNativeShell(): boolean {
  const page: HostedWindow = window;
  return Boolean(
    page.camplyNative || page.webkit?.messageHandlers?.camplyNative,
  );
}

export async function openHostedServerSettings(): Promise<boolean> {
  const opened = await requestHostedNative(
    "camplyNative",
    "openServerSettings",
    {},
    (result) =>
      (result as { opened?: unknown } | null | undefined)?.opened === true
        ? true
        : null,
    1_500,
  );
  return opened === true;
}
