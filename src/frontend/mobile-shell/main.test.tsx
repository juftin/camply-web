import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

const {
  addListener,
  loadHostedPushState,
  open,
  mount,
  pushListener,
  isPluginAvailable,
} = vi.hoisted(() => ({
  addListener: vi.fn(),
  pushListener: vi.fn(async () => ({})),
  isPluginAvailable: vi.fn(),
  loadHostedPushState: vi.fn(),
  open: vi.fn(),
  mount: vi.fn<(root: ReactNode) => void>(),
}));

vi.mock("react-dom/client", () => ({
  createRoot: () => ({ render: mount }),
}));
vi.mock("@capacitor/core", () => ({
  registerPlugin: (name: string) =>
    name === "WebPushCrypto"
      ? { addListener: pushListener }
      : { addListener, loadHostedPushState, open },
  Capacitor: { isNativePlatform: () => true, isPluginAvailable },
}));
vi.mock("@capacitor/preferences", () => ({
  Preferences: { get: async () => ({ value: null }) },
}));
vi.mock("@/components/theme-provider", () => ({
  ThemeProvider: ({ children }: { children: ReactNode }) => children,
}));

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetAllMocks();
  vi.resetModules();
});

it.each(["pending", "rejected"])(
  "opens the saved deployment and allows retry while push listener setup is %s",
  async (setup) => {
    vi.stubEnv("VITE_CAMPLY_PUSH_BRIDGE_URL", "https://push.example.test");
    isPluginAvailable.mockReturnValue(true);
    loadHostedPushState.mockReturnValue(new Promise(() => {}));
    if (setup === "pending") {
      addListener.mockReturnValue(new Promise(() => {}));
    } else {
      addListener.mockRejectedValue(new Error("Push unavailable"));
    }
    open
      .mockRejectedValueOnce({ code: "CERTIFICATE" })
      .mockResolvedValue(undefined);

    await import("./main");
    render(mount.mock.calls[0][0]);
    await waitFor(() => expect(open).toHaveBeenCalledOnce());
    expect(open).toHaveBeenCalledWith({
      url: "https://camply.rocks/",
      hostedPush: true,
    });
    expect(loadHostedPushState).toHaveBeenCalledOnce();
    expect(await screen.findByRole("alert")).toHaveTextContent("certificate");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(open).toHaveBeenCalledTimes(2);
    expect(open.mock.calls[1]).toEqual(open.mock.calls[0]);
  },
);

it.each([
  { relay: "", pluginAvailable: true },
  { relay: "http://push.example.test", pluginAvailable: true },
  { relay: "https://push.example.test/path", pluginAvailable: true },
  { relay: "https://push.example.test", pluginAvailable: false },
])(
  "opens without push when configuration is incomplete (%j)",
  async ({ relay, pluginAvailable }) => {
    vi.stubEnv("VITE_CAMPLY_PUSH_BRIDGE_URL", relay);
    isPluginAvailable.mockReturnValue(pluginAvailable);
    addListener.mockResolvedValue({ remove: vi.fn() });
    open.mockResolvedValue(undefined);

    await import("./main");
    render(mount.mock.calls[0][0]);
    await waitFor(() =>
      expect(open).toHaveBeenCalledWith({
        url: "https://camply.rocks/",
        hostedPush: false,
      }),
    );
    expect(addListener).toHaveBeenCalledWith(
      "returnToDeployment",
      expect.any(Function),
    );
    expect(addListener).not.toHaveBeenCalledWith(
      "hostedPushRequest",
      expect.any(Function),
    );
    expect(pushListener).not.toHaveBeenCalled();
    expect(loadHostedPushState).not.toHaveBeenCalled();
  },
);
