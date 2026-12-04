import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CollapsibleDescription } from "@/components/CollapsibleDescription";

describe("CollapsibleDescription", () => {
  it("renders fallback text when description is missing", () => {
    render(
      <CollapsibleDescription
        description={null}
        fallback="Custom empty description"
      />,
    );
    expect(screen.getByText("Custom empty description")).toBeInTheDocument();
  });

  it("collapses long plain-text descriptions (>50 words) and toggles expansion", async () => {
    const user = userEvent.setup();
    const longText = Array.from({ length: 65 }, (_, i) => `word${i + 1}`).join(
      " ",
    );
    render(<CollapsibleDescription description={longText} />);

    expect(screen.getByText(/word40\.\.\./i)).toBeInTheDocument();
    expect(screen.queryByText(/word65/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Show more/i }));
    expect(screen.getByText(/word65/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Show less/i }));
    expect(screen.queryByText(/word65/i)).not.toBeInTheDocument();
  });

  it("collapses multi-paragraph HTML descriptions, strips scripts, and expands full sanitized markup", async () => {
    const user = userEvent.setup();
    const html =
      "<p>First scenic paragraph.</p>" +
      "<p>Second detailed paragraph with trailheads, elevation, and campfire rules.</p>" +
      "<script>window.__xss = true;</script>";

    const { container } = render(<CollapsibleDescription description={html} />);

    expect(screen.getByText("First scenic paragraph.")).toBeInTheDocument();
    expect(
      screen.queryByText(/Second detailed paragraph/),
    ).not.toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();

    await user.click(screen.getByRole("button", { name: /Show more/i }));
    expect(
      screen.getByText(/Second detailed paragraph with trailheads/),
    ).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
  });

  it("extracts first non-<p> element when HTML has no paragraph tag", () => {
    const html =
      "<h3>Summary block</h3><ul><li>Extra details that make the content significantly longer than the preview heading alone</li></ul>";
    render(<CollapsibleDescription description={html} />);
    expect(screen.getByText("Summary block")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Show more/i }),
    ).toBeInTheDocument();
  });
});
