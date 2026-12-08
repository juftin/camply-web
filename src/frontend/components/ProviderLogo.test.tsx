import { existsSync } from "node:fs";
import path from "node:path";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ThemeProviderContext } from "@/hooks/use-theme";
import { ProviderLogo, type ProviderLogoConfig } from "./ProviderLogo";

const EXPECTED_FILES = [
  "branding/recreation-gov.png",
  "branding/providers/reserve-california.png",
  "branding/providers/reserve-america.svg",
  "branding/providers/reserve-america-dark.svg",
  "branding/providers/arizona-state-parks.gif",
  "branding/providers/florida-state-parks.png",
  "branding/providers/minnesota-state-parks.svg",
  "branding/providers/minnesota-state-parks-dark.svg",
  "branding/providers/missouri-state-parks.png",
  "branding/providers/ohio-state-parks.png",
  "branding/providers/ohio-state-parks-dark.png",
  "branding/providers/virginia-state-parks.png",
  "branding/providers/fairfax-county-parks.png",
  "branding/providers/oregon-metro.svg",
  "branding/providers/northern-territory.png",
  "branding/providers/washington-state-parks.png",
  "branding/providers/wisconsin-state-parks.png",
  "branding/providers/michigan-state-parks.svg",
  "branding/providers/tacoma-power-parks.svg",
  "branding/providers/parks-canada.svg",
  "branding/providers/parks-canada-dark.svg",
  "branding/providers/bc-parks.svg",
  "branding/providers/bc-parks-dark.svg",
  "branding/providers/ontario-parks.svg",
  "branding/providers/manitoba-parks.png",
  "branding/providers/newfoundland-labrador-parks.svg",
  "branding/providers/newfoundland-labrador-parks-dark.svg",
  "branding/providers/gatineau-park.png",
  "branding/providers/long-point-region.png",
  "branding/providers/maitland-valley.png",
  "branding/providers/st-clair-region.png",
] as const;

const makeTheme = (userTheme: "light" | "dark") => ({
  theme: "system" as const,
  userTheme,
  setTheme: vi.fn(),
  toggleTheme: vi.fn(),
});

describe("ProviderLogo", () => {
  it("has every referenced official logo asset on disk", () => {
    for (const rel of EXPECTED_FILES) {
      const fullPath = path.resolve(import.meta.dirname, "../public", rel);
      expect(existsSync(fullPath), `Missing asset: ${rel}`).toBe(true);
    }
  });

  it("switches to darkSrc in dark mode for dual logos", () => {
    const logo: ProviderLogoConfig = {
      src: "/branding/providers/reserve-america.svg",
      darkSrc: "/branding/providers/reserve-america-dark.svg",
      mode: "dual",
    };
    const { rerender } = render(
      <ThemeProviderContext.Provider value={makeTheme("light")}>
        <ProviderLogo name="ReserveAmerica" logo={logo} />
      </ThemeProviderContext.Provider>,
    );

    const img = screen.getByRole("img", { name: "ReserveAmerica logo" });
    expect(img).toHaveAttribute("src", logo.src);

    rerender(
      <ThemeProviderContext.Provider value={makeTheme("dark")}>
        <ProviderLogo name="ReserveAmerica" logo={logo} />
      </ThemeProviderContext.Provider>,
    );
    expect(img).toHaveAttribute("src", logo.darkSrc);
  });

  it("inverts dark-on-transparent logos in dark mode and white-on-transparent logos in light mode", () => {
    const darkInk: ProviderLogoConfig = {
      src: "/branding/recreation-gov.png",
      mode: "dark-on-transparent",
    };
    const whiteInk: ProviderLogoConfig = {
      src: "/branding/providers/florida-state-parks.png",
      mode: "white-on-transparent",
    };

    const { rerender } = render(
      <ThemeProviderContext.Provider value={makeTheme("light")}>
        <ProviderLogo name="Recreation.gov" logo={darkInk} />
        <ProviderLogo name="Florida State Parks" logo={whiteInk} />
      </ThemeProviderContext.Provider>,
    );

    const rec = screen.getByRole("img", { name: "Recreation.gov logo" });
    const fl = screen.getByRole("img", { name: "Florida State Parks logo" });
    expect(rec.className).not.toContain("invert");
    expect(fl.className).toContain("brightness-0");

    rerender(
      <ThemeProviderContext.Provider value={makeTheme("dark")}>
        <ProviderLogo name="Recreation.gov" logo={darkInk} />
        <ProviderLogo name="Florida State Parks" logo={whiteInk} />
      </ThemeProviderContext.Provider>,
    );

    expect(rec.className).toContain("brightness-0");
    expect(rec.className).toContain("invert");
    expect(fl.className).not.toContain("brightness-0");
  });

  it("applies a soft light pill only in dark mode for dark-pill logos", () => {
    const logo: ProviderLogoConfig = {
      src: "/branding/providers/missouri-state-parks.png",
      mode: "dark-pill",
    };

    const { rerender } = render(
      <ThemeProviderContext.Provider value={makeTheme("light")}>
        <ProviderLogo name="Missouri State Parks" logo={logo} />
      </ThemeProviderContext.Provider>,
    );

    const img = screen.getByRole("img", { name: "Missouri State Parks logo" });
    expect(img.parentElement?.className).not.toContain("bg-white");

    rerender(
      <ThemeProviderContext.Provider value={makeTheme("dark")}>
        <ProviderLogo name="Missouri State Parks" logo={logo} />
      </ThemeProviderContext.Provider>,
    );

    expect(img.parentElement?.className).toContain("bg-white/95");
  });
});
