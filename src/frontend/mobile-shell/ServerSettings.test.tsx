import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { Capacitor } from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";
import { defaultMobileServerUrl } from "@/lib/mobile-server";
import { ServerSettings } from "./ServerSettings";

vi.mock("@capacitor/core", () => ({
  Capacitor: { isNativePlatform: vi.fn(() => true) },
}));
vi.mock("@capacitor/preferences", () => ({
  Preferences: { get: vi.fn(), set: vi.fn() },
}));

const savedUrl = "https://example.invalid/camp/trips/";

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true);
  vi.mocked(Preferences.get).mockResolvedValue({ value: null });
});

it("migrates the old server preference and opens its complete path", async () => {
  const selection = { url: savedUrl, auth0ClientId: "synthetic-client" };
  localStorage.setItem("camply-mobile-server", JSON.stringify(selection));
  const open = vi.fn().mockResolvedValue(undefined);
  render(<ServerSettings openDeployment={open} />);

  await waitFor(() => expect(open).toHaveBeenCalledExactlyOnceWith(savedUrl));
  expect(Preferences.set).toHaveBeenCalledWith({
    key: "camply-mobile-server",
    value: JSON.stringify({ url: savedUrl }),
  });
  expect(localStorage.getItem("camply-mobile-server")).toBeNull();
});

it("offers retry and restore-default after a certificate error", async () => {
  const user = userEvent.setup();
  vi.mocked(Preferences.get).mockResolvedValue({
    value: JSON.stringify({ url: savedUrl, auth0ClientId: "" }),
  });
  const open = vi
    .fn()
    .mockRejectedValueOnce({ code: "CERTIFICATE" })
    .mockResolvedValue(undefined);
  render(<ServerSettings openDeployment={open} />);

  expect(await screen.findByRole("alert")).toHaveTextContent("certificate");
  expect(screen.getByRole("link", { name: "Open in browser" })).toHaveAttribute(
    "href",
    savedUrl,
  );
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(open).toHaveBeenNthCalledWith(2, savedUrl);
  await user.click(screen.getByRole("button", { name: "Use camply.rocks" }));
  expect(open).toHaveBeenNthCalledWith(3, defaultMobileServerUrl);
  expect(Preferences.set).toHaveBeenLastCalledWith({
    key: "camply-mobile-server",
    value: JSON.stringify({ url: defaultMobileServerUrl }),
  });
});

it.each([
  ["TIMEOUT", "took too long"],
  ["CONNECTION", "couldn't connect"],
  ["UNUSABLE_PAGE", "didn't load a Camply page"],
])("keeps local server recovery available for %s", async (code, message) => {
  const open = vi.fn().mockRejectedValue({ code });
  render(<ServerSettings openDeployment={open} />);

  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(screen.getByLabelText("Server URL")).toBeEnabled();
  expect(screen.getByRole("button", { name: "Try again" })).toBeEnabled();
});

it("waits for an explicit retry after the deployment view closes unexpectedly", async () => {
  const user = userEvent.setup();
  const open = vi
    .fn()
    .mockRejectedValueOnce({ code: "RENDERER_EXITED" })
    .mockResolvedValue(undefined);
  render(<ServerSettings openDeployment={open} />);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Camply closed unexpectedly. After reconnecting, check any scan changes before trying them again.",
  );
  expect(open).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(open).toHaveBeenNthCalledWith(2, defaultMobileServerUrl);
});

it("reopens the saved deployment when returning from server settings", async () => {
  const user = userEvent.setup();
  vi.mocked(Preferences.get).mockResolvedValue({
    value: JSON.stringify({ url: savedUrl }),
  });
  let triggerReturn: (() => void) | undefined;
  const unsubscribe = vi.fn();
  const subscribe = vi.fn((handler: () => void) => {
    triggerReturn = handler;
    return unsubscribe;
  });
  const open = vi.fn().mockResolvedValue(undefined);
  const { unmount } = render(
    <ServerSettings
      openDeployment={open}
      subscribeReturnToDeployment={subscribe}
    />,
  );

  await waitFor(() => expect(open).toHaveBeenCalledExactlyOnceWith(savedUrl));
  const input = screen.getByLabelText("Server URL");
  await user.clear(input);
  await user.type(input, "https://other.invalid/");
  act(() => {
    triggerReturn?.();
  });

  await waitFor(() => expect(open).toHaveBeenCalledTimes(2));
  expect(open).toHaveBeenNthCalledWith(2, savedUrl);
  expect(input).toHaveValue(savedUrl);

  unmount();
  expect(unsubscribe).toHaveBeenCalledOnce();
});
