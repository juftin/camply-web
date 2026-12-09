import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Providers } from "./Providers";

vi.mock("@/components/SearchBar.tsx", () => ({ SearchBar: () => null }));

const mapMock = vi.hoisted(() => ({
  handlers: new Map<string, Set<(...args: unknown[]) => void>>(),
  bounds: { west: -180, south: -85, east: 180, north: 85 },
  fire(event: string) {
    this.handlers.get(event)?.forEach((fn) => fn());
  },
}));

vi.mock("maplibre-gl", () => {
  class MockMap {
    on = vi.fn((event: string, fnOrLayer: unknown, maybeFn?: unknown) => {
      const fn = (typeof fnOrLayer === "function" ? fnOrLayer : maybeFn) as
        | ((...args: unknown[]) => void)
        | undefined;
      if (fn) {
        if (!mapMock.handlers.has(event))
          mapMock.handlers.set(event, new Set());
        mapMock.handlers.get(event)!.add(fn);
      }
    });
    off = vi.fn((event: string, fn: (...args: unknown[]) => void) => {
      mapMock.handlers.get(event)?.delete(fn);
    });
    remove = vi.fn();
    addControl = vi.fn();
    getSource = vi.fn();
    addSource = vi.fn();
    getLayer = vi.fn();
    addLayer = vi.fn();
    setPaintProperty = vi.fn();
    flyTo = vi.fn();
    fitBounds = vi.fn();
    getBounds = vi.fn(() => ({
      getWest: () => mapMock.bounds.west,
      getSouth: () => mapMock.bounds.south,
      getEast: () => mapMock.bounds.east,
      getNorth: () => mapMock.bounds.north,
    }));
    getCanvas = vi.fn(() => ({ style: {} }));
  }
  class MockControl {}
  class MockPopup {
    setLngLat = vi.fn(() => this);
    setHTML = vi.fn(() => this);
    addTo = vi.fn(() => this);
    remove = vi.fn();
  }
  return {
    Map: MockMap,
    NavigationControl: MockControl,
    Popup: MockPopup,
    setWorkerUrl: vi.fn(),
  };
});

const MOCK_COVERAGE = {
  generatedAt: "2026-12-09T06:55:00Z",
  providers: {
    "1": { name: "Recreation.gov", count: 3812 },
    "2": { name: "ReserveCalifornia", count: 294 },
    "13": { name: "ReserveAmerica", count: 1120 },
  },
  points: [
    [-119.583, 37.745, 1, "Upper Pines"],
    [-121.895, 36.251, 2, "Pfeiffer Big Sur"],
    [-105.581, 40.342, 13, "Moraine Park"],
  ],
};

describe("Providers", () => {
  beforeEach(() => {
    mapMock.handlers.clear();
    mapMock.bounds = { west: -180, south: -85, east: 180, north: 85 };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => MOCK_COVERAGE,
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lists all supported providers with logos and canonical website links and excludes retired systems", async () => {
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

    await waitFor(() => {
      expect(screen.getAllByText("3,812").length).toBeGreaterThanOrEqual(2);
    });
  });

  it("starts collapsed by default and supports expanding, display modes, and provider toggles", async () => {
    render(
      <MemoryRouter>
        <Providers />
      </MemoryRouter>,
    );

    // Collapsed by default: map canvas is not mounted yet
    expect(
      screen.queryByTestId("provider-coverage-map"),
    ).not.toBeInTheDocument();

    const expandButton = screen.getByRole("button", { name: "Show map" });
    expect(expandButton).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(expandButton);

    expect(screen.getByTestId("provider-coverage-map")).toBeInTheDocument();

    // Attribution bubble starts collapsed and opens refined map credits on click
    const attributionBtn = screen.getByRole("button", {
      name: "Map attribution",
    });
    expect(attributionBtn).toHaveAttribute("aria-expanded", "false");
    expect(
      screen.queryByRole("region", { name: "Map attribution details" }),
    ).not.toBeInTheDocument();
    fireEvent.click(attributionBtn);
    expect(attributionBtn).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: "© OpenStreetMap" })).toBeVisible();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(attributionBtn).toHaveAttribute("aria-expanded", "false");

    await waitFor(() => {
      expect(screen.getByText(/3 campgrounds · 26 providers/)).toBeVisible();
    });

    const dotsButton = screen.getByRole("button", { name: "Dots" });
    fireEvent.click(dotsButton);
    expect(dotsButton).toHaveAttribute("aria-pressed", "true");

    // Toggle off Recreation.gov -> 2 campgrounds · 25 providers
    const recGovChip = screen.getByRole("button", {
      name: /Recreation\.gov\s*3,812/,
    });
    fireEvent.click(recGovChip);
    expect(recGovChip).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText(/2 campgrounds · 25 providers/)).toBeVisible();

    // Filter to Federal preset -> 2 campgrounds · 3 providers
    fireEvent.click(screen.getByRole("button", { name: "Federal" }));
    expect(screen.getByText(/2 campgrounds · 3 providers/)).toBeVisible();

    // Reset restores all 26 providers
    fireEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(screen.getByText(/3 campgrounds · 26 providers/)).toBeVisible();

    // Pan/zoom into California bounds -> legend filters to only providers in view (Rec.gov + ReserveCalifornia)
    mapMock.bounds = { west: -125, south: 32, east: -114, north: 42 };
    act(() => {
      mapMock.fire("load");
    });
    expect(
      screen.getByText(/2 campgrounds · 2 providers in view/),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: /ReserveCalifornia\s*1/ }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /ReserveAmerica/ }),
    ).not.toBeInTheDocument();

    // Collapsing hides the map again
    fireEvent.click(screen.getByRole("button", { name: "Hide map" }));
    expect(
      screen.queryByTestId("provider-coverage-map"),
    ).not.toBeInTheDocument();
  });
});
