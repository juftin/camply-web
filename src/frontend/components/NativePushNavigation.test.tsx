import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { refreshHostedPush } from "@/lib/hosted-web-push";
import { NativePushNavigation } from "./NativePushNavigation";

vi.mock("@/hooks/useAuth", async () => {
  const { createContext } = await import("react");
  return { AuthContext: createContext({ user: { id: "camper" } }) };
});
vi.mock("@/lib/hosted-native", () => ({
  discoverNativeCapabilities: async () => ({ version: 1, nativePush: true }),
  requestHostedPush: async () => ({}),
  updateHostedPushAccount: async () => {},
}));
vi.mock("@/lib/hosted-web-push", () => ({ refreshHostedPush: vi.fn() }));

it("checks push on launch and retries when the signed-in app returns to the foreground", async () => {
  const client = new QueryClient();
  const invalidate = vi.spyOn(client, "invalidateQueries");
  const visibility = vi.spyOn(document, "visibilityState", "get");
  const refresh = vi.mocked(refreshHostedPush);
  visibility.mockReturnValue("visible");
  refresh.mockRejectedValueOnce(new Error("offline")).mockResolvedValue({
    id: "replacement",
    renewed: true,
  });
  const view = render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <NativePushNavigation />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  try {
    await waitFor(() =>
      expect(refresh).toHaveBeenCalledExactlyOnceWith("camper"),
    );
    await act(async () => {
      visibility.mockReturnValue("hidden");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(refresh).toHaveBeenCalledOnce();
    visibility.mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledExactlyOnceWith({ queryKey: ["me"] }),
    );
    expect(refresh).toHaveBeenCalledTimes(2);
  } finally {
    view.unmount();
    visibility.mockRestore();
  }
});
