import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { openHostedSessionSignIn } from "./hosted-native";
import {
  buildNativeLoginCallbackUrl,
  consumeMobileSessionCallback,
  mobileAuthCallback,
  parseNativeBrowserLoginParams,
  startMobileSessionLogin,
} from "./mobile-auth";

vi.mock("./hosted-native", () => ({ openHostedSessionSignIn: vi.fn() }));

describe("mobile session browser login", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.clearAllMocks();
  });

  afterEach(() => {
    sessionStorage.clear();
  });

  it("opens the configured server auth page with PKCE challenge and consumes matching callback", async () => {
    vi.mocked(openHostedSessionSignIn).mockResolvedValueOnce();

    await startMobileSessionLogin("/scans");

    expect(openHostedSessionSignIn).toHaveBeenCalledTimes(1);
    const [state, challenge] = vi.mocked(openHostedSessionSignIn).mock.calls[0];
    expect(challenge).toMatch(/^[A-Za-z0-9_-]{43}$/);

    // Wrong state is ignored without clearing pending state
    expect(
      consumeMobileSessionCallback(
        new URL(`${mobileAuthCallback}?code=synthetic-code&state=wrong-state`),
      ),
    ).toBeUndefined();

    // Matching callback returns code, verifier, and returnTo once
    const callbackUrl = buildNativeLoginCallbackUrl("synthetic-code", state);
    const consumed = consumeMobileSessionCallback(new URL(callbackUrl));
    expect(consumed).toMatchObject({
      code: "synthetic-code",
      returnTo: "/scans",
    });
    expect(consumed?.verifier.length).toBeGreaterThanOrEqual(43);

    // Second consumption is rejected
    expect(consumeMobileSessionCallback(new URL(callbackUrl))).toBeUndefined();
  });

  it("clears pending session state if opening the browser fails", async () => {
    vi.mocked(openHostedSessionSignIn).mockRejectedValueOnce(
      new Error("browser failed"),
    );

    await expect(startMobileSessionLogin("/dashboard")).rejects.toThrow(
      "browser failed",
    );
    expect(sessionStorage.length).toBe(0);
  });

  it("rejects malformed native browser login query parameters", () => {
    expect(parseNativeBrowserLoginParams(new URLSearchParams())).toBeNull();
    expect(
      parseNativeBrowserLoginParams(
        new URLSearchParams({
          native_login: "1",
          state: "short",
          code_challenge: "A".repeat(43),
        }),
      ),
    ).toBeNull();
    expect(
      parseNativeBrowserLoginParams(
        new URLSearchParams({
          native_login: "1",
          state: "A".repeat(32),
          code_challenge: "short",
        }),
      ),
    ).toBeNull();
  });
});
