import { readFileSync } from "node:fs";
import path from "node:path";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ThemeProviderContext } from "@/hooks/use-theme";
import { ProviderLogo } from "./ProviderLogo";

const PROVIDER_SLUGS = [
  "reserve-california",
  "reserve-america",
  "arizona-state-parks",
  "florida-state-parks",
  "minnesota-state-parks",
  "missouri-state-parks",
  "ohio-state-parks",
  "virginia-state-parks",
  "fairfax-county-parks",
  "oregon-metro",
  "northern-territory",
  "washington-state-parks",
  "wisconsin-state-parks",
  "michigan-state-parks",
  "tacoma-power-parks",
  "parks-canada",
  "bc-parks",
  "ontario-parks",
  "nova-scotia-parks",
  "manitoba-parks",
  "newfoundland-labrador-parks",
  "gatineau-park",
  "long-point-region",
  "maitland-valley",
  "st-clair-region",
] as const;

describe("ProviderLogo", () => {
  it("loads valid light and dark SVG emblems for every provider slug", () => {
    const baseTheme = {
      theme: "system" as const,
      userTheme: "light" as const,
      setTheme: vi.fn(),
      toggleTheme: vi.fn(),
    };

    for (const slug of PROVIDER_SLUGS) {
      const { rerender, unmount } = render(
        <ThemeProviderContext.Provider value={baseTheme}>
          <ProviderLogo name={slug} slug={slug} />
        </ThemeProviderContext.Provider>,
      );

      const img = screen.getByRole("img", { name: `${slug} logo` });

      for (const userTheme of ["light", "dark"] as const) {
        rerender(
          <ThemeProviderContext.Provider value={{ ...baseTheme, userTheme }}>
            <ProviderLogo name={slug} slug={slug} />
          </ThemeProviderContext.Provider>,
        );
        const src = img.getAttribute("src")!;
        expect(src).toBe(
          `${import.meta.env.BASE_URL}branding/providers/${slug}${userTheme === "dark" ? "-dark" : ""}.svg`,
        );

        const svg = new DOMParser().parseFromString(
          readFileSync(
            path.resolve(
              import.meta.dirname,
              "../public",
              src.replace(import.meta.env.BASE_URL, ""),
            ),
            "utf8",
          ),
          "image/svg+xml",
        );
        expect(svg.querySelector("parsererror")).toBeNull();
        expect(svg.querySelector("text, style, image")).toBeNull();
      }

      unmount();
    }
  });

  it("adapts wordmark logos for dark mode without a white box", () => {
    const baseTheme = {
      theme: "system" as const,
      userTheme: "light" as const,
      setTheme: vi.fn(),
      toggleTheme: vi.fn(),
    };

    const { rerender } = render(
      <ThemeProviderContext.Provider value={baseTheme}>
        <ProviderLogo
          name="Recreation.gov"
          wordmarkSrc="/branding/recreation-gov.png"
        />
      </ThemeProviderContext.Provider>,
    );

    const img = screen.getByRole("img", { name: "Recreation.gov logo" });
    expect(img.className).not.toContain("invert");
    expect(img.className).not.toContain("bg-white");

    rerender(
      <ThemeProviderContext.Provider
        value={{ ...baseTheme, userTheme: "dark" }}
      >
        <ProviderLogo
          name="Recreation.gov"
          wordmarkSrc="/branding/recreation-gov.png"
        />
      </ThemeProviderContext.Provider>,
    );

    expect(img.className).toContain("brightness-0");
    expect(img.className).toContain("invert");
  });
});
