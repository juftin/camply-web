import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { OfferingWatchForm } from "./OfferingWatchForm";

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({ user: { id: "test-owner" }, authMode: "none" }),
}));

const offering = {
  offering_id: "zone",
  kind: "wilderness_permit",
  party_limit: 12,
} as const;

it("enforces the pilot date window and exposes party limits", () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <OfferingWatchForm offering={offering} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(screen.getByLabelText("Party size")).toHaveAttribute("max", "12");
  fireEvent.change(screen.getByLabelText("First date"), {
    target: { value: "2027-06-01" },
  });
  expect(screen.getByLabelText("Last date")).toHaveValue("2027-06-01");
  fireEvent.change(screen.getByLabelText("Last date"), {
    target: { value: "2027-06-08" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save scan" }));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Choose one to seven dates",
  );
});
