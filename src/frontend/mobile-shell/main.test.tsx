import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

const { addListener, loadHostedPushState, open, mount } = vi.hoisted(() => ({
  addListener: vi.fn(),
  loadHostedPushState: vi.fn(),
  open: vi.fn(),
  mount: vi.fn<(root: ReactNode) => void>(),
}));

vi.mock("react-dom/client", () => ({
  createRoot: () => ({ render: mount }),
}));
vi.mock("@capacitor/core", () => ({
  registerPlugin: () => ({ addListener, loadHostedPushState, open }),
  Capacitor: { isNativePlatform: () => true },
}));
vi.mock("@capacitor/preferences", () => ({
  Preferences: { get: async () => ({ value: null }) },
}));
vi.mock("@/lib/native-web-push", () => ({
  nativePushAvailable: () => true,
  nativeWebPush: () => ({ addListener: async () => ({}) }),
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
    vi.stubEnv("VITE_CAMPLY_HOSTED_PUSH_CANDIDATE", "1");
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
    expect(loadHostedPushState).toHaveBeenCalledOnce();
    expect(await screen.findByRole("alert")).toHaveTextContent("certificate");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(open).toHaveBeenCalledTimes(2);
    expect(open.mock.calls[1]).toEqual(open.mock.calls[0]);
  },
);
