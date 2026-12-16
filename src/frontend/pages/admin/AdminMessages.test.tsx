import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { listAdminMessages } from "@/lib/api";
import { AdminMessages } from "./AdminMessages";

vi.mock("@/lib/api", () => ({ listAdminMessages: vi.fn() }));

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
