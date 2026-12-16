import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { NotFound } from "./NotFound";

describe("NotFound", () => {
  it("renders 404 heading and navigation links", () => {
    render(
      <MemoryRouter>
        <NotFound />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("heading", { name: /Off the beaten trail/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Back to Trailhead/i }),
    ).toHaveAttribute("href", "/");
    expect(
      screen.getByRole("link", { name: /Explore Campgrounds/i }),
    ).toHaveAttribute("href", "/search");
  });
});
