import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AlertTriangle } from "lucide-react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { DismissibleBanner } from "@/components/DismissibleBanner";

describe("DismissibleBanner", () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  afterEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  it("dismisses and persists dismissal state in sessionStorage by default", async () => {
    const user = userEvent.setup();
    const { unmount } = render(
      <DismissibleBanner id="alpha" icon={AlertTriangle}>
        <span>Maintenance tonight</span>
      </DismissibleBanner>,
    );

    expect(screen.getByText("Maintenance tonight")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close banner" }));
    expect(screen.queryByText("Maintenance tonight")).not.toBeInTheDocument();
    expect(sessionStorage.getItem("banner-dismissed-alpha")).toBe("true");
    unmount();

    // Remounting respects persisted dismissal
    render(
      <DismissibleBanner id="alpha">
        <span>Maintenance tonight</span>
      </DismissibleBanner>,
    );
    expect(screen.queryByText("Maintenance tonight")).not.toBeInTheDocument();
  });

  it("persists dismissal in localStorage when storageType='local'", async () => {
    const user = userEvent.setup();
    render(
      <DismissibleBanner id="beta" storageType="local">
        <span>Permanent notice</span>
      </DismissibleBanner>,
    );
    await user.click(screen.getByRole("button", { name: "Close banner" }));
    expect(localStorage.getItem("banner-dismissed-beta")).toBe("true");
  });

  it("respects showCondition=false and dismissible=false", () => {
    const { rerender } = render(
      <DismissibleBanner id="gamma" showCondition={false}>
        <span>Hidden banner</span>
      </DismissibleBanner>,
    );
    expect(screen.queryByText("Hidden banner")).not.toBeInTheDocument();

    rerender(
      <DismissibleBanner id="gamma" dismissible={false}>
        <span>Mandatory notice</span>
      </DismissibleBanner>,
    );
    expect(screen.getByText("Mandatory notice")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Close banner" }),
    ).not.toBeInTheDocument();
  });
});
