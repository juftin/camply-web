import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { useAuth } from "@/hooks/useAuth";
import { sendAdminMessage } from "@/lib/api";
import { Contact } from "./Contact";

vi.mock("@/hooks/useAuth", () => ({ useAuth: vi.fn() }));
vi.mock("@/lib/api", () => ({ sendAdminMessage: vi.fn() }));

const signedInUser = {
  id: "user-1",
  email: "sender@example.test",
  is_invited: true,
  is_admin: false,
  scanning_enabled: true,
  pushover_token: null,
};

function renderContact(user: ReturnType<typeof useAuth>["user"]) {
  vi.mocked(useAuth).mockReturnValue({
    ...({} as ReturnType<typeof useAuth>),
    isReady: true,
    isLoading: false,
    user,
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Contact />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

it("hides messaging from signed-out visitors while retaining contact methods", () => {
  renderContact(null);
  expect(screen.queryByText("Message the admins")).not.toBeInTheDocument();
  expect(
    screen.queryByText("Sign in to send a message"),
  ).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Message")).not.toBeInTheDocument();
  expect(
    screen.queryByText("Include the campground and dates."),
  ).not.toBeInTheDocument();
  const otherMethods = screen.getByRole("region", {
    name: "Contact Options",
  });
  expect(within(otherMethods).getByText("camply@juftin.com")).toBeVisible();
  expect(
    within(otherMethods)
      .getAllByRole("link")
      .map((link) => link.textContent),
  ).toEqual([
    "Send email",
    "View issues",
    "Report a bug on GitHub",
    "Suggest a feature on GitHub",
  ]);
});

it("retains a failed draft and clears it after successful delivery", async () => {
  vi.mocked(sendAdminMessage)
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce({ id: "thread-1" });
  renderContact(signedInUser);

  const user = userEvent.setup();
  const picker = screen.getByRole("combobox", { name: "Subject" });
  await user.selectOptions(picker, "Scans or alerts");
  expect(screen.getByLabelText("Message")).toHaveAccessibleDescription(
    "Include the campground and dates.",
  );
  await user.selectOptions(picker, "Other");
  const subjectField = screen.getByRole("textbox", { name: "Custom subject" });
  const messageField = screen.getByLabelText("Message");
  const sendButton = screen.getByRole("button", { name: "Send message" });
  await user.type(messageField, " Where are my alerts? ");
  expect(sendButton).toBeDisabled();
  await user.type(subjectField, " Scan question ");
  await user.click(sendButton);

  expect(await screen.findByRole("alert")).toHaveTextContent("Try again");
  expect(messageField).toHaveValue(" Where are my alerts? ");
  await user.click(sendButton);

  expect(vi.mocked(sendAdminMessage).mock.lastCall?.[0]).toEqual({
    subject: "Scan question",
    message: "Where are my alerts?",
  });
  expect(await screen.findByRole("status")).toHaveTextContent("Message sent");
  expect(
    screen.getByRole("link", { name: "View conversation" }),
  ).toHaveAttribute("href", "/profile/messages/thread-1");
  expect(picker).toHaveValue("");
  expect(screen.queryByLabelText("Custom subject")).not.toBeInTheDocument();
  expect(messageField).toHaveValue("");
});

it("uses the selected preset as the subject", async () => {
  vi.mocked(sendAdminMessage).mockResolvedValueOnce({ id: "thread-1" });
  renderContact(signedInUser);

  const user = userEvent.setup();
  await user.type(
    screen.getByLabelText("Message"),
    "The page stopped loading.",
  );
  const sendButton = screen.getByRole("button", { name: "Send message" });
  expect(sendButton).toBeDisabled();

  await user.selectOptions(
    screen.getByRole("combobox", { name: "Subject" }),
    "Bug report",
  );
  expect(screen.queryByLabelText("Custom subject")).not.toBeInTheDocument();
  await user.click(sendButton);
  expect(await screen.findByRole("status")).toHaveTextContent("Message sent");
  expect(vi.mocked(sendAdminMessage).mock.lastCall?.[0]).toEqual({
    subject: "Bug report",
    message: "The page stopped loading.",
  });
});
