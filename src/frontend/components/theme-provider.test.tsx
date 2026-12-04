import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "@/components/theme-provider";
import { ThemeProviderContext, useTheme } from "@/hooks/use-theme";

function ThemeProbe() {
  const { theme, userTheme, setTheme, toggleTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme">{theme}</span>
      <span data-testid="user-theme">{userTheme}</span>
      <button type="button" onClick={toggleTheme}>
        Toggle
      </button>
      <button type="button" onClick={() => setTheme("dark")}>
        Force Dark
      </button>
      <button type="button" onClick={() => setTheme("light")}>
        Force Light
      </button>
    </div>
  );
}

describe("ThemeProvider and useTheme", () => {
  const originalMatchMedia = window.matchMedia;

  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("light", "dark");
    window.matchMedia = vi.fn((query: string) => ({
      matches: query.includes("dark"),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia;
  });

  afterEach(() => {
    window.matchMedia = originalMatchMedia;
    localStorage.clear();
  });

  it("falls back to system prefers-color-scheme when nothing is stored, and toggles/persists changes", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider storageKey="camply-theme-test">
        <ThemeProbe />
      </ThemeProvider>,
    );

    expect(screen.getByTestId("user-theme")).toHaveTextContent("dark");
    expect(document.documentElement).toHaveClass("dark");

    await user.click(screen.getByRole("button", { name: "Toggle" }));
    expect(screen.getByTestId("user-theme")).toHaveTextContent("light");
    expect(document.documentElement).toHaveClass("light");
    expect(document.documentElement).not.toHaveClass("dark");
    expect(localStorage.getItem("camply-theme-test")).toBe("light");

    await user.click(screen.getByRole("button", { name: "Force Dark" }));
    expect(screen.getByTestId("user-theme")).toHaveTextContent("dark");
    expect(localStorage.getItem("camply-theme-test")).toBe("dark");
  });

  it("restores previously persisted user theme over OS preference", () => {
    localStorage.setItem("camply-theme-test", "light");
    render(
      <ThemeProvider storageKey="camply-theme-test">
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByTestId("user-theme")).toHaveTextContent("light");
    expect(document.documentElement).toHaveClass("light");
  });

  it("throws when ThemeProviderContext is explicitly undefined", () => {
    const consoleError = vi
      .spyOn(console, "error")
      .mockImplementation(() => {});
    expect(() =>
      render(
        <ThemeProviderContext.Provider value={undefined as never}>
          <ThemeProbe />
        </ThemeProviderContext.Provider>,
      ),
    ).toThrow("useTheme must be used within a ThemeProvider");
    consoleError.mockRestore();
  });
});
