import { afterEach, describe, expect, it, vi } from "vitest";
import {
  discoverNativeCapabilities,
  openHostedAuth0,
  openHostedServerSettings,
} from "@/lib/hosted-native";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("opens Auth0 through the hosted shell with the active document ID", async () => {
  vi.stubGlobal("camplyNativeDocument", "current-document");
  const channel = new EventTarget();
  const url = "https://identity.example.test/authorize";
  vi.stubGlobal(
    "camplyAuth0",
    Object.assign(channel, {
      postMessage(message: string) {
        const request = JSON.parse(message);
        expect(request).toMatchObject({
          version: 1,
          documentId: "current-document",
          operation: "openAuth0",
          payload: { url },
        });
        channel.dispatchEvent(
          new MessageEvent("message", {
            data: JSON.stringify({
              requestId: request.requestId,
              result: { opened: true },
            }),
          }),
        );
      },
    }),
  );
  await expect(openHostedAuth0(url)).resolves.toBeUndefined();
});

describe("hosted native discovery", () => {
  it("falls back immediately in an ordinary browser", async () => {
    await expect(discoverNativeCapabilities()).resolves.toBeNull();
  });

  it("accepts a versioned reply for this request after the document is ready", async () => {
    const postMessage = vi.fn(async (message: string) => {
      const request = JSON.parse(message);
      expect(request).toMatchObject({
        version: 1,
        operation: "capabilities",
        documentId: "current-document",
        payload: {},
      });
      return JSON.stringify({
        requestId: request.requestId,
        result: { version: 1, nativePush: false },
      });
    });
    vi.stubGlobal("webkit", {
      messageHandlers: { camplyNative: { postMessage } },
    });
    const capabilities = discoverNativeCapabilities();
    expect(postMessage).not.toHaveBeenCalled();
    vi.stubGlobal("camplyNativeDocument", "current-document");
    window.dispatchEvent(new Event("camply-native-ready"));
    await expect(capabilities).resolves.toEqual({
      version: 1,
      nativePush: false,
    });
  });

  it("falls back when the shell cannot reply", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("camplyNativeDocument", "current-document");
    vi.stubGlobal("webkit", {
      messageHandlers: {
        camplyNative: { postMessage: () => new Promise(() => {}) },
      },
    });
    const capabilities = discoverNativeCapabilities();
    await vi.runAllTimersAsync();
    await expect(capabilities).resolves.toBeNull();
  });

  it("treats an unsupported version as unavailable", async () => {
    vi.stubGlobal("camplyNativeDocument", "current-document");
    vi.stubGlobal("webkit", {
      messageHandlers: {
        camplyNative: {
          postMessage: async (message: string) =>
            JSON.stringify({
              requestId: JSON.parse(message).requestId,
              error: "UNSUPPORTED_VERSION",
            }),
        },
      },
    });
    await expect(discoverNativeCapabilities()).resolves.toBeNull();
  });

  it("waits for delayed Android document readiness and ignores unrelated replies", async () => {
    vi.useFakeTimers();
    const android = new EventTarget();
    vi.stubGlobal(
      "camplyNative",
      Object.assign(android, {
        postMessage(message: string) {
          const { requestId } = JSON.parse(message);
          for (const id of ["other-request", requestId]) {
            android.dispatchEvent(
              new MessageEvent("message", {
                data: JSON.stringify({
                  requestId: id,
                  result: { version: 1, nativePush: id !== requestId },
                }),
              }),
            );
          }
        },
      }),
    );
    const capabilities = discoverNativeCapabilities();
    await vi.advanceTimersByTimeAsync(2_000);
    vi.stubGlobal("camplyNativeDocument", "current-document");
    window.dispatchEvent(new Event("camply-native-ready"));
    await expect(capabilities).resolves.toEqual({
      version: 1,
      nativePush: false,
    });
  });

  it("opens hosted server settings via camplyNative", async () => {
    vi.stubGlobal("camplyNativeDocument", "current-document");
    const postMessage = vi.fn(async (message: string) => {
      const request = JSON.parse(message);
      expect(request).toMatchObject({
        version: 1,
        documentId: "current-document",
        operation: "openServerSettings",
        payload: {},
      });
      return JSON.stringify({
        requestId: request.requestId,
        result: { opened: true },
      });
    });
    vi.stubGlobal("webkit", {
      messageHandlers: { camplyNative: { postMessage } },
    });
    await expect(openHostedServerSettings()).resolves.toBe(true);
    expect(postMessage).toHaveBeenCalledTimes(1);
  });
});
