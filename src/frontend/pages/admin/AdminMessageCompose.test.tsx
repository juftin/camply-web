import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { listAdminUsers, startAdminMessage } from "@/lib/api";
import { AdminMessageCompose } from "./AdminMessageCompose";

vi.mock("@/hooks/useAuth", () => ({ useAuth: () => ({ inviteOnly: true }) }));
vi.mock("@/lib/api", () => ({
  listAdminUsers: vi.fn(),
  startAdminMessage: vi.fn(),
  getApiErrorMessage: () => "Try again",
}));

it("starts a new conversation with the selected recipient", async () => {
  vi.mocked(listAdminUsers).mockResolvedValue({
    total: 1,
    users: [
      {
        id: "user-1",
        email: "camper@example.test",
        is_admin: false,
        is_invited: true,
        scanning_enabled: true,
        has_pushover_token: false,
        must_change_password: false,
        total_scans: 0,
        active_scans: 0,
        created_at: "2026-12-16T00:00:00Z",
      },
    ],
  });
  vi.mocked(startAdminMessage).mockResolvedValue({ id: "thread-1" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/admin/messages/new"]}>
        <Routes>
          <Route path="/admin/messages/new" element={<AdminMessageCompose />} />
          <Route
            path="/admin/messages/thread-1"
            element={<p>New conversation</p>}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.type(
    screen.getByRole("searchbox", { name: "Find a recipient" }),
    "camper",
  );
  await user.click(screen.getByRole("button", { name: "Search" }));
  await user.selectOptions(
    await screen.findByRole("combobox", { name: "Recipient" }),
    "user-1",
  );
  await user.type(
    screen.getByRole("textbox", { name: "Subject" }),
    " Scan update ",
  );
  await user.type(
    screen.getByRole("textbox", { name: "Message" }),
    " Your scan is ready. ",
  );
  await user.click(screen.getByRole("button", { name: "Send message" }));
  expect(await screen.findByText("New conversation")).toBeVisible();
  expect(listAdminUsers).toHaveBeenCalledWith({
    search: "camper",
    is_invited: true,
    limit: 10,
  });
  expect(vi.mocked(startAdminMessage).mock.lastCall?.[0]).toEqual({
    participant_id: "user-1",
    subject: "Scan update",
    message: "Your scan is ready.",
  });
});
