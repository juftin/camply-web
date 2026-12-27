import { Browser } from "@capacitor/browser";
import { Capacitor } from "@capacitor/core";
import {
  hasHostedSignInBridge,
  openHostedSessionSignIn,
  openHostedAuth0,
  supportsHostedHttpsCallback,
} from "@/lib/hosted-native";

export const mobileAuthCallback = "com.juftin.camply://auth/callback";

export function resolveMobileAuthCallback(configured?: string | null): string {
  if (!configured) return mobileAuthCallback;
  try {
    const parsed = new URL(configured);
    if (
      parsed.protocol === "https:" &&
      parsed.pathname === "/auth/callback" &&
      !parsed.search &&
      !parsed.hash
    ) {
      return parsed.href;
    }
  } catch {
    // Fall back to custom URL scheme when callback URL is invalid.
  }
  return mobileAuthCallback;
}

export function resolveAppAuthCallback(configured?: string | null): string {
  return hasHostedSignInBridge()
    ? (resolveHostedAuthCallback(configured) ?? mobileAuthCallback)
    : resolveMobileAuthCallback(configured);
}

export function resolveHostedAuthCallback(
  configured?: string | null,
): string | null {
  if (!configured || configured === mobileAuthCallback)
    return mobileAuthCallback;
  return configured === "https://camply.rocks/auth/callback" &&
    supportsHostedHttpsCallback()
    ? configured
    : null;
}
const pendingBrowserKey = "camply.mobile.auth-browser";
const pendingSessionKey = "camply.mobile.session-browser";
const statePattern = /^[A-Za-z0-9_-]{16,128}$/;
const challengePattern = /^[A-Za-z0-9_-]{43,128}$/;

interface PendingMobileSessionLogin {
  state: string;
  verifier: string;
  returnTo: string;
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) {
    binary += String.fromCharCode(byte);
  }
  return btoa(binary)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");
}

function randomBase64Url(byteLength = 32): string {
  const bytes = new Uint8Array(byteLength);
  crypto.getRandomValues(bytes);
  return toBase64Url(bytes);
}

async function computePkceChallenge(verifier: string): Promise<string> {
  const data = new TextEncoder().encode(verifier);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return toBase64Url(new Uint8Array(digest));
}

export function auth0BrowserOptions(flow: "login" | "logout" = "login") {
  const hosted = hasHostedSignInBridge();
  if (!Capacitor.isNativePlatform() && !hosted) return {};
  return {
    openUrl: async (url: string) => {
      const state =
        flow === "login" ? new URL(url).searchParams.get("state") : null;
      if (flow === "login" && !state) {
        throw new Error("The Auth0 sign-in URL is missing OAuth state.");
      }
      const pending = state ? `login:${state}` : "logout";
      sessionStorage.setItem(pendingBrowserKey, pending);
      try {
        if (hosted) {
          await openHostedAuth0(url);
          if (
            flow === "logout" &&
            sessionStorage.getItem(pendingBrowserKey) === pending
          ) {
            sessionStorage.removeItem(pendingBrowserKey);
          }
        } else await Browser.open({ url });
      } catch (error) {
        if (sessionStorage.getItem(pendingBrowserKey) === pending) {
          sessionStorage.removeItem(pendingBrowserKey);
        }
        throw error;
      }
    },
  };
}

export function hasPendingMobileAuth(): boolean {
  return (
    (Capacitor.isNativePlatform() || hasHostedSignInBridge()) &&
    sessionStorage.getItem(pendingBrowserKey) !== null
  );
}

export function consumeMobileAuthCallback({ search, searchParams }: URL) {
  const flow = search ? "login" : "logout";
  const states = searchParams.getAll("state");
  if (flow === "login") {
    const responses = [
      ...searchParams.getAll("code"),
      ...searchParams.getAll("error"),
    ];
    if (
      states.length !== 1 ||
      !states[0] ||
      responses.length !== 1 ||
      !responses[0]
    ) {
      return;
    }
  }
  const received = flow === "login" ? `login:${states[0]}` : "logout";
  if (sessionStorage.getItem(pendingBrowserKey) !== received) return;
  sessionStorage.removeItem(pendingBrowserKey);
  return flow;
}

export async function startMobileSessionLogin(
  serverUrl: string,
  returnTo: string,
): Promise<void> {
  const state = randomBase64Url(32);
  const verifier = randomBase64Url(32);
  const challenge = await computePkceChallenge(verifier);
  const pending: PendingMobileSessionLogin = { state, verifier, returnTo };
  const serialized = JSON.stringify(pending);
  sessionStorage.setItem(pendingSessionKey, serialized);
  const loginUrl = new URL("auth", serverUrl);
  loginUrl.searchParams.set("native_login", "1");
  loginUrl.searchParams.set("state", state);
  loginUrl.searchParams.set("code_challenge", challenge);
  try {
    if (hasHostedSignInBridge())
      await openHostedSessionSignIn(state, challenge);
    else await Browser.open({ url: loginUrl.href });
  } catch (error) {
    if (sessionStorage.getItem(pendingSessionKey) === serialized) {
      sessionStorage.removeItem(pendingSessionKey);
    }
    throw error;
  }
}

export function cancelMobileSessionLogin(): void {
  sessionStorage.removeItem(pendingSessionKey);
}

export function consumeMobileSessionCallback({
  searchParams,
}: URL): { code: string; verifier: string; returnTo: string } | undefined {
  const states = searchParams.getAll("state");
  const codes = searchParams.getAll("code");
  if (states.length !== 1 || !states[0] || codes.length !== 1 || !codes[0]) {
    return;
  }
  const raw = sessionStorage.getItem(pendingSessionKey);
  if (!raw) return;
  try {
    const saved = JSON.parse(raw) as Partial<PendingMobileSessionLogin>;
    if (
      saved.state !== states[0] ||
      typeof saved.verifier !== "string" ||
      !saved.verifier ||
      typeof saved.returnTo !== "string"
    ) {
      return;
    }
    sessionStorage.removeItem(pendingSessionKey);
    return {
      code: codes[0],
      verifier: saved.verifier,
      returnTo: saved.returnTo,
    };
  } catch {
    sessionStorage.removeItem(pendingSessionKey);
    return;
  }
}

export function parseNativeBrowserLoginParams(
  searchParams: URLSearchParams,
): { state: string; codeChallenge: string } | null {
  if (searchParams.get("native_login") !== "1") return null;
  const state = searchParams.get("state") ?? "";
  const codeChallenge = searchParams.get("code_challenge") ?? "";
  if (!statePattern.test(state) || !challengePattern.test(codeChallenge)) {
    return null;
  }
  return { state, codeChallenge };
}

export function buildNativeLoginCallbackUrl(
  code: string,
  state: string,
): string {
  return `${mobileAuthCallback}?${new URLSearchParams({ code, state })}`;
}
