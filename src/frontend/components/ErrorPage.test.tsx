import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ErrorPage, type ErrorPageVariant } from "./ErrorPage";
import { Button } from "@/components/ui/button";

describe("ErrorPage", () => {
  it.each<[ErrorPageVariant, string]>([
    ["lost-trail", "404"],
    ["ranger-gate", "403"],
    ["campfire-out", "500"],
    ["signal-lost", "503"],
    ["empty-clearing", "404"],
  ])("renders %s variant with code %s", (variant, code) => {
    render(
      <ErrorPage
        variant={variant}
        code={code}
        title="Trail"
        titleAccent="Issue"
        description="Something happened on the trail."
        actions={<Button type="button">Return Home</Button>}
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Trail Issue" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Something happened on the trail."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Return Home" }),
    ).toBeInTheDocument();
  });

  it("toggles optional trail log details", async () => {
    const user = userEvent.setup();
    render(
      <ErrorPage
        title="Campfire"
        titleAccent="Out"
        description="Unexpected error."
        details="TypeError: Cannot read properties of undefined"
      />,
    );

    const toggle = screen.getByRole("button", { name: /show trail log/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(
      screen.queryByText(/TypeError: Cannot read properties of undefined/),
    ).not.toBeInTheDocument();

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText(/TypeError: Cannot read properties of undefined/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /hide trail log/i }));
    expect(
      screen.queryByText(/TypeError: Cannot read properties of undefined/),
    ).not.toBeInTheDocument();
  });
});
