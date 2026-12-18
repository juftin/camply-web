import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

function Boom({ shouldThrow }: { shouldThrow: boolean }) {
  if (shouldThrow) {
    throw new Error("Broken tent pole");
  }
  return <div>Camp is pitched</div>;
}

describe("ErrorBoundary", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders children when no error occurs", () => {
    render(
      <ErrorBoundary>
        <Boom shouldThrow={false} />
      </ErrorBoundary>,
    );

    expect(screen.getByText("Camp is pitched")).toBeInTheDocument();
  });

  it("catches rendering errors and allows resetting", async () => {
    const user = userEvent.setup();
    vi.spyOn(console, "error").mockImplementation(() => {});
    const onReset = vi.fn();

    let shouldThrow = true;
    const { rerender } = render(
      <ErrorBoundary onReset={onReset}>
        <Boom shouldThrow={shouldThrow} />
      </ErrorBoundary>,
    );

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /The campfire went out/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /show trail log/i }));
    expect(screen.getByText("Broken tent pole")).toBeInTheDocument();

    shouldThrow = false;
    rerender(
      <ErrorBoundary onReset={onReset}>
        <Boom shouldThrow={shouldThrow} />
      </ErrorBoundary>,
    );

    await user.click(screen.getByRole("button", { name: /try again/i }));
    expect(onReset).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Camp is pitched")).toBeInTheDocument();
  });
});
