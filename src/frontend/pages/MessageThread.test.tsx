import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { getMessageThread, sendMessageReply } from "@/lib/api";
import type { AdminMessageThreadResponse } from "@/lib/structs";
import { MessageThread } from "./MessageThread";

vi.mock("@/lib/api", () => ({
  getMessageThread: vi.fn(),
  sendMessageReply: vi.fn(),
}));

it.each([false, true])(
  "loads and replies to the conversation as admin=%s",
  async (isAdmin) => {
    const path = isAdmin ? "/admin/messages" : "/profile/messages";
    const scope = isAdmin ? "admin" : "me";
    let data: AdminMessageThreadResponse = {
      message: {
        id: "thread-1",
        sender_id: "user-1",
        sender_email: "camper@example.test",
        subject: "Scans or alerts",
        initiated_by_admin: !isAdmin,
        message: "Why did my scan stop?",
        created_at: "2026-12-16T01:00:00Z",
      },
      replies: [
        {
          id: "reply-1",
          message: "Please check the dates.",
          author_is_admin: true,
          created_at: "2026-12-16T02:00:00Z",
        },
      ],
      total: 1,
    };
    vi.mocked(getMessageThread).mockImplementation(async () => data);
    vi.mocked(sendMessageReply)
      .mockRejectedValueOnce(new Error("offline"))
      .mockImplementationOnce(async (_scope, _id, message) => {
        data = {
          ...data,
          replies: [
            {
              id: "reply-2",
              message,
              author_is_admin: isAdmin,
              created_at: "2026-12-16T03:00:00Z",
            },
            ...data.replies,
          ],
          total: 2,
        };
      });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={[`${path}/thread-1`]}>
          <Routes>
            <Route
              path={`${path}/:messageId`}
              element={<MessageThread isAdmin={isAdmin} />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(
      await screen.findByRole("heading", { name: "Scans or alerts" }),
    ).toBeVisible();
    expect(screen.getByText("Please check the dates.")).toBeVisible();
    expect(screen.getAllByText("Camply admin")).toHaveLength(isAdmin ? 1 : 2);
    expect(getMessageThread).toHaveBeenLastCalledWith(scope, "thread-1", {
      limit: 25,
      offset: 0,
    });

    const user = userEvent.setup();
    const draft = screen.getByRole("textbox", { name: "Reply" });
    const send = screen.getByRole("button", { name: "Send reply" });
    expect(send).toBeDisabled();
    await user.type(draft, " Dates confirmed. ");
    await user.click(send);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Please try again",
    );
    expect(draft).toHaveValue(" Dates confirmed. ");

    await user.click(send);
    expect(await screen.findByText("Dates confirmed.")).toBeVisible();
    expect(draft).toHaveValue("");
    expect(sendMessageReply).toHaveBeenLastCalledWith(
      scope,
      "thread-1",
      "Dates confirmed.",
    );
  },
);
