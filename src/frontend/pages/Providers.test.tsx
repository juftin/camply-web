import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { PROVIDERS_CATALOG } from "@/data/providersCatalog";
import { Providers } from "./Providers";

vi.mock("@/components/SearchBar.tsx", () => ({ SearchBar: () => null }));

describe("Providers", () => {
  it("lists all supported providers with canonical website links and excludes retired systems", () => {
    render(
      <MemoryRouter>
        <Providers />
      </MemoryRouter>,
    );

    const cards = screen
      .getAllByText("ReserveAmerica")
      .filter((el) => within(el).queryByRole("link") !== null);
    expect(cards).toHaveLength(2);
    for (const title of cards) {
      expect(within(title).getByRole("link")).toHaveAttribute(
        "href",
        "https://www.reserveamerica.com",
      );
    }

    for (const retired of [
      "Yellowstone Lodges",
      "Alabama State Parks",
      "Maricopa County Parks",
    ]) {
      expect(screen.queryByText(retired)).not.toBeInTheDocument();
    }

    const sampleGoingToCamp: Array<[string, string]> = [
      ["Washington State Parks", "https://washington.goingtocamp.com"],
      ["Wisconsin State Parks", "https://wisconsin.goingtocamp.com"],
      ["Michigan State Parks", "https://midnrreservations.com"],
      ["Parks Canada", "https://reservation.pc.gc.ca"],
      ["BC Parks", "https://camping.bcparks.ca"],
      ["Ontario Parks", "https://reservations.ontarioparks.ca"],
      ["Newfoundland & Labrador Provincial Parks", "https://www.nlcamping.ca"],
      ["St. Clair Region", "https://stclair.goingtocamp.com"],
    ];
    for (const [name, url] of sampleGoingToCamp) {
      const title = screen
        .getAllByText(name)
        .find((el) => within(el).queryByRole("link") !== null);
      expect(title).toBeDefined();
      expect(within(title!).getByRole("link")).toHaveAttribute("href", url);
    }

    expect(
      screen.getByText(/find campsites from thousands of campgrounds/i),
    ).toBeVisible();

    for (const name of [
      "Recreation.gov",
      "ReserveCalifornia",
      "ReserveAmerica",
      "Parks Canada",
      "Ontario Parks",
      "Northern Territory",
    ]) {
      expect(
        screen.getAllByAltText(`${name} logo`).length,
      ).toBeGreaterThanOrEqual(1);
    }
  });

  it("filters providers and updates the inspector when selecting a territory or regional pin on the map", () => {
    render(
      <MemoryRouter>
        <Providers />
      </MemoryRouter>,
    );

    const california = screen.getByRole("button", {
      name: /^California \(3 providers\)$/,
    });
    fireEvent.click(california);

    expect(california).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/providers covering/i)).toBeVisible();
    expect(
      screen.getByRole("button", {
        name: new RegExp(`Show all ${PROVIDERS_CATALOG.length} providers`),
      }),
    ).toBeVisible();

    // Clear filter returns full directory
    fireEvent.click(
      screen.getByRole("button", {
        name: new RegExp(`Show all ${PROVIDERS_CATALOG.length} providers`),
      }),
    );
    expect(california).toHaveAttribute("aria-pressed", "false");

    // Clicking a regional pin selects that provider in the inspector
    const oregonMetroPin = screen.getByRole("button", {
      name: "Oregon Metro regional pin",
    });
    fireEvent.click(oregonMetroPin);
    expect(oregonMetroPin).toHaveAttribute("aria-pressed", "true");
    const visitOregonMetroLinks = screen.getAllByRole("link", {
      name: /Visit Oregon Metro/i,
    });
    expect(visitOregonMetroLinks.length).toBeGreaterThanOrEqual(2);
    expect(visitOregonMetroLinks[0]).toHaveAttribute(
      "href",
      "https://reservemetro.usedirect.com/MetroWeb",
    );

    // Overlay layer toggle updates pressed state
    const recGovLayer = screen.getByRole("button", {
      name: "Recreation.gov",
    });
    fireEvent.click(recGovLayer);
    expect(recGovLayer).toHaveAttribute("aria-pressed", "true");
  });
});
