import { act, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthState } from "@/hooks/useAuth";
import { MobileNotificationPrompt } from "./MobileNotificationPrompt";

import {
  discoverNativeCapabilities,
  hasHostedNativeShell,
} from "@/lib/hosted-native";
import { enableHostedPush, reconcileHostedPush } from "@/lib/hosted-web-push";
vi.mock("@/lib/hosted-native", () => ({
  discoverNativeCapabilities: vi.fn(),
  hasHostedNativeShell: vi.fn(),
}));
vi.mock("@/lib/hosted-web-push", () => ({
  enableHostedPush: vi.fn(),
  reconcileHostedPush: vi.fn(),
}));
let auth: Partial<AuthState>;
vi.mock("@/hooks/useAuth", () => ({ useAuth: () => auth }));

const registrationFixture = {
  id: "phone-1",
  endpoint: "https://push.example.test/phone-1",
  created_at: "2026-12-01T00:00:00Z",
  client_type: "mobile_app" as const,
};

const account = {
  id: "camper",
  email: "camper@example.test",
  is_invited: true,
  is_admin: false,
  scanning_enabled: true,
  pushover_token: null,
  notifications_configured: true,
  active_web_push_count: 2,
};

function Fixture() {
  const [client] = useState(() => new QueryClient());
  return (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/dashboard"]}>
        <MobileNotificationPrompt />
        <Routes>
          <Route path="/dashboard" element={<p>Scans</p>} />
          <Route path="/notifications" element={<p>Notification settings</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  auth = { user: account, isReady: true, isLoading: false, isInvited: true };
  vi.mocked(hasHostedNativeShell).mockReturnValue(false);
});

describe("MobileNotificationPrompt", () => {
  it("dismisses a stale setup prompt when foreground renewal succeeds", async () => {
    vi.mocked(hasHostedNativeShell).mockReturnValue(true);
    vi.mocked(discoverNativeCapabilities).mockResolvedValue({
      version: 1,
      nativePush: true,
    });
    vi.mocked(reconcileHostedPush).mockResolvedValue(null);
    render(<Fixture />);
    expect(await screen.findByRole("dialog")).toBeVisible();

    act(() => {
      window.dispatchEvent(
        new CustomEvent("camply-native-push-renewed", { detail: account.id }),
      );
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("opens after sign-in on an unenrolled app and can be deferred until the next sign-in", async () => {
    auth.user = null;
    vi.mocked(hasHostedNativeShell).mockReturnValue(true);
    vi.mocked(discoverNativeCapabilities).mockResolvedValue({
      version: 1,
      nativePush: true,
    });
    vi.mocked(reconcileHostedPush).mockResolvedValue(null);
    const view = render(<Fixture />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(reconcileHostedPush).not.toHaveBeenCalled();

    auth.user = account;
    view.rerender(<Fixture />);
    const dialog = await screen.findByRole("dialog", {
      name: "Get campsite alerts on this device?",
    });
    expect(reconcileHostedPush).toHaveBeenCalledWith(account.id);
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Not now" }),
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    view.rerender(<Fixture />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    auth.user = null;
    view.rerender(<Fixture />);
    auth.user = account;
    view.rerender(<Fixture />);
    expect(await screen.findByRole("dialog")).toBeVisible();
  });

  it.each([null, "current-phone"])(
    "opens only when the hosted phone has no registration (%s)",
    async (registration) => {
      vi.mocked(hasHostedNativeShell).mockReturnValue(true);
      vi.mocked(discoverNativeCapabilities).mockResolvedValue({
        version: 1,
        nativePush: true,
      });
      vi.mocked(reconcileHostedPush).mockResolvedValue(registration);
      await act(async () => {
        render(<Fixture />);
      });
      expect(reconcileHostedPush).toHaveBeenCalledWith(account.id);
      if (registration) {
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      } else {
        vi.mocked(enableHostedPush).mockResolvedValue(registrationFixture);
        const dialog = await screen.findByRole("dialog");
        expect(enableHostedPush).not.toHaveBeenCalled();
        await userEvent.click(
          within(dialog).getByRole("button", { name: "Enable notifications" }),
        );
        expect(enableHostedPush).toHaveBeenCalledExactlyOnceWith(account.id);
        await waitFor(() =>
          expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
        );
        expect(screen.getByText("Scans")).toBeVisible();
      }
    },
  );

  it("keeps the dialog open when native setup fails and retries on demand", async () => {
    vi.mocked(hasHostedNativeShell).mockReturnValue(true);
    vi.mocked(discoverNativeCapabilities).mockResolvedValue({
      version: 1,
      nativePush: true,
    });
    vi.mocked(reconcileHostedPush).mockResolvedValue(null);
    vi.mocked(enableHostedPush)
      .mockRejectedValueOnce(new Error("Permission denied"))
      .mockResolvedValueOnce(registrationFixture);

    render(<Fixture />);
    const enable = await screen.findByRole("button", {
      name: "Enable notifications",
    });
    expect(enableHostedPush).not.toHaveBeenCalled();
    await userEvent.click(enable);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Check that Camply can send notifications",
    );
    expect(screen.getByRole("dialog")).toBeVisible();
    await userEvent.click(enable);
    expect(enableHostedPush).toHaveBeenNthCalledWith(2, account.id);
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
    expect(screen.getByText("Scans")).toBeVisible();
  });

  it("does not open in an ordinary browser", async () => {
    await act(async () => {
      render(<Fixture />);
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(reconcileHostedPush).not.toHaveBeenCalled();
  });
});
