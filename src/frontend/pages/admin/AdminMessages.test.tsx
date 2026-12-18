import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { listAdminMessages, listMyMessages } from "@/lib/api";
import { AdminMessages, MyMessages } from "../Messages";

vi.mock("@/lib/api", () => ({
  listAdminMessages: vi.fn(),
  listMyMessages: vi.fn(),
}));

it("renders private messages as text and lets admins reach older pages", async () => {
  vi.mocked(listAdminMessages).mockImplementation(async ({ offset }) => ({
    total: 26,
    messages: [
      {
        id: String(offset),
        subject: offset === 0 ? "Recent question" : "Older question",
        message: "<em>Text as sent</em>",
        sender_id: "user-1",
        sender_email: "sender@example.test",
        created_at: "2026-12-16T00:00:00Z",
        last_activity_at: "2026-12-16T01:00:00Z",
        initiated_by_admin: false,
      },
    ],
  }));

  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <AdminMessages />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Recent question")).toBeInTheDocument();
  expect(screen.getByText("<em>Text as sent</em>")).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "sender@example.test" }),
  ).toHaveAttribute("href", "/admin/users/user-1");

  await userEvent.setup().click(screen.getByRole("button", { name: "Next" }));
  expect(await screen.findByText("Older question")).toBeInTheDocument();
  expect(listAdminMessages).toHaveBeenLastCalledWith({ limit: 25, offset: 25 });
});

it("applies profile inbox search, initiator, and sort across pages", async () => {
  vi.mocked(listMyMessages).mockResolvedValue({
    total: 26,
    messages: [],
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/profile/messages?page=1"]}>
        <MyMessages />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await waitFor(() =>
    expect(listMyMessages).toHaveBeenLastCalledWith({
      limit: 25,
      offset: 25,
    }),
  );

  const user = userEvent.setup();
  await user.type(
    screen.getByRole("searchbox", { name: "Search messages" }),
    "scan",
  );
  await user.click(screen.getByRole("button", { name: "Search" }));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Started by" }),
    "admin",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Sort by" }),
    "oldest",
  );
  await waitFor(() =>
    expect(listMyMessages).toHaveBeenLastCalledWith({
      limit: 25,
      offset: 0,
      search: "scan",
      initiator: "admin",
      sort: "oldest",
    }),
  );

  await user.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(
    screen.getByRole("searchbox", { name: "Search messages" }),
  ).toHaveValue("");
  await waitFor(() =>
    expect(listMyMessages).toHaveBeenLastCalledWith({
      limit: 25,
      offset: 0,
    }),
  );
});
