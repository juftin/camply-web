import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { SearchPage } from "./SearchPage";
import {
  listOfferingMapPins,
  listOfferings,
  mapQueryParams,
  type SearchExploreParams,
} from "@/lib/api";
import type { SavedMapView } from "@/components/ExploreMap";
import * as searchHook from "@/hooks/useSearch";
import type { MapPin } from "@/lib/maps";
import type { SearchExploreResponse } from "@/lib/structs";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  listOfferingMapPins: vi.fn(),
  listOfferings: vi.fn(),
}));

vi.mock("@/components/MapComponent", () => ({
  MapComponent: ({ pins }: { pins: MapPin[] }) => (
    <div data-testid="offering-map">
      {pins.map((pin) => (
        <button key={pin.id} title={pin.description} onClick={pin.onSelect}>
          {pin.label}
        </button>
      ))}
    </div>
  ),
}));

vi.mock("@/components/OfferingWatchForm", () => ({
  OfferingWatchForm: () => <p>Choose dates and party size</p>,
}));

vi.mock("@/components/ScanForm", () => ({
  ScanForm: ({ trigger }: { trigger: React.ReactNode }) => (
    <div data-testid="scan-form-mock">{trigger}</div>
  ),
}));

vi.mock("@/components/ExploreMap", () => ({
  ExploreMap: ({
    saved,
    params,
    onSave,
    onViewport,
    initialBounds,
  }: {
    saved: SavedMapView | null;
    params: SearchExploreParams;
    onSave: (view: SavedMapView) => void;
    onViewport: (bounds: SavedMapView["bounds"], resetPage: boolean) => void;
    initialBounds?: SavedMapView["bounds"];
  }) => (
    <div
      data-testid="explore-map"
      data-camera={JSON.stringify(saved?.camera)}
      data-initial-bounds={JSON.stringify(initialBounds)}
      data-reservable={String(params.reservable)}
    >
      Map results
      <button
        onClick={() =>
          onViewport({ west: -106, east: -104, south: 34, north: 36 }, true)
        }
      >
        Zoom map
      </button>
      <button
        onClick={() =>
          onSave({
            context: JSON.stringify(mapQueryParams(params)),
            moved: true,
            camera: { lat: 35, lng: -105, zoom: 9 },
            bounds: { west: -106, east: -104, south: 34, north: 36 },
          })
        }
      >
        Pan map
      </button>
    </div>
  ),
}));
function LocationControls() {
  const location = useLocation(),
    navigate = useNavigate();
  return (
    <>
      <output data-testid="location">{location.search}</output>
      <button onClick={() => navigate(-1)}>Back</button>
    </>
  );
}
const mockExploreData: SearchExploreResponse = {
  items: [
    {
      id: "Camp/1/1001/2001",
      entity_type: "Campground",
      provider_id: 1,
      provider_name: "recreation_dot_gov",
      recreation_area_id: "1001",
      recreation_area_name: "Yosemite National Park",
      campground_id: "2001",
      campground_name: "Upper Pines",
      city: "Yosemite Valley",
      state: "CA",
      country: "USA",
      latitude: 37.737,
      longitude: -119.565,
      reservable: true,
      campsite_types: ["TENT", "RV"],
      has_electric: true,
      has_water: false,
      has_sewer: false,
      pets_allowed: true,
      ada_accessible: true,
      max_rv_length: 35,
    },
  ],
  total: 1,
  page: 1,
  page_size: 20,
  total_pages: 1,
  facets: {
    providers: { recreation_dot_gov: 1 },
    states: { CA: 1 },
    entity_types: { Campground: 1 },
  },
};

function HistoryControls() {
  const navigate = useNavigate();
  return (
    <>
      <button onClick={() => navigate(-1)}>Go back</button>
      <button onClick={() => navigate(1)}>Go forward</button>
    </>
  );
}

function renderSearchPage(initialEntries = ["/search?q=Upper"]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <SearchPage />
        <HistoryControls />
        <LocationControls />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("SearchPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(searchHook, "useIpLocation").mockReturnValue({
      data: null,
      isPending: false,
    } as ReturnType<typeof searchHook.useIpLocation>);
  });

  it("renders search page title and campgrounds list", () => {
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: mockExploreData,
      isLoading: false,
      isFetching: false,
      error: null,
    } as unknown as ReturnType<typeof searchHook.useSearchExplore>);

    renderSearchPage();

    expect(
      screen.getByRole("heading", { name: "Discover Campgrounds" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Upper Pines")).toBeInTheDocument();
    expect(screen.getByText(/Yosemite National Park/)).toBeInTheDocument();
    expect(screen.getByText("Electric")).toBeInTheDocument();
    expect(screen.getByText("Pets Allowed")).toBeInTheDocument();
    expect(screen.getByText("Monitor")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Sort By" })).toHaveValue(
      "relevance",
    );
    const filters = screen.getByRole("button", { name: "Filters" });
    expect(filters).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(filters);
    expect(filters).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "35'+" })).toHaveClass("min-h-9");
  });

  it.each(["", "&view=map", "&view=list", "&view=invalid"])(
    "starts with the map above the list without view controls (%s)",
    (legacyView) => {
      vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
        data: mockExploreData,
        isLoading: false,
        isFetching: false,
        error: null,
      } as unknown as ReturnType<typeof searchHook.useSearchExplore>);
      renderSearchPage([`/search?q=Upper${legacyView}`]);
      const map = screen.getByTestId("explore-map");
      const result = screen.getByRole("link", { name: "Upper Pines" });
      expect(map).toBeVisible();
      expect(result).toBeVisible();
      expect(map.compareDocumentPosition(result)).toBe(
        Node.DOCUMENT_POSITION_FOLLOWING,
      );
      expect(
        screen.queryByRole("group", { name: "Result view" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Map" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "List" }),
      ).not.toBeInTheDocument();
    },
  );

  it("collapses only the map and preserves its latest area and camera", () => {
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: { ...mockExploreData, total: 60, total_pages: 3 },
      isLoading: false,
      isFetching: false,
      error: null,
    } as unknown as ReturnType<typeof searchHook.useSearchExplore>);
    renderSearchPage(["/search?q=Upper&page=2&state=CA"]);
    const toggle = screen.getByRole("button", { name: "Hide map" });
    const controlledId = toggle.getAttribute("aria-controls")!;
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(screen.getByRole("button", { name: "Pan map" }));
    fireEvent.click(toggle);
    expect(screen.queryByTestId("explore-map")).not.toBeInTheDocument();
    expect(document.getElementById(controlledId)).not.toBeVisible();
    expect(screen.getByRole("link", { name: "Upper Pines" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Monitor" })).toBeVisible();
    expect(screen.getByTestId("location")).toHaveTextContent(
      "?q=Upper&state=CA",
    );
    const show = screen.getByRole("button", { name: "Show map" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.queryByTestId("explore-map")).not.toBeInTheDocument();
    fireEvent.click(show);
    expect(screen.getByTestId("explore-map")).toBeVisible();
    expect(screen.getByTestId("explore-map")).toHaveAttribute(
      "data-camera",
      JSON.stringify({ lat: 35, lng: -105, zoom: 9 }),
    );
    expect(screen.getByTestId("location")).toHaveTextContent("page=2");
  });

  it("keeps both representations through pagination and filter history", () => {
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: { ...mockExploreData, total: 60, total_pages: 3 },
      isLoading: false,
      isFetching: false,
      error: null,
    } as unknown as ReturnType<typeof searchHook.useSearchExplore>);
    renderSearchPage(["/search?q=First&page=2", "/search?q=Second&page=2"]);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByTestId("location")).toHaveTextContent("page=3");
    expect(screen.getByTestId("explore-map")).toBeVisible();
    expect(screen.getByRole("link", { name: "Upper Pines" })).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(
      screen.getByRole("searchbox", { name: "Search campgrounds" }),
    ).toHaveValue("First");
    expect(screen.getByTestId("location")).toHaveTextContent("page=2");
    expect(screen.getByTestId("explore-map")).toBeVisible();
    expect(screen.getByRole("link", { name: "Upper Pines" })).toBeVisible();
  });

  it("renders empty state when no campgrounds match", () => {
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: {
        items: [],
        total: 0,
        page: 1,
        page_size: 20,
        total_pages: 1,
        facets: { providers: {}, states: {}, entity_types: {} },
      },
      isLoading: false,
      isFetching: false,
      error: null,
    } as unknown as ReturnType<typeof searchHook.useSearchExplore>);

    renderSearchPage();

    expect(screen.getByText("No campgrounds found")).toBeInTheDocument();
  });

  it("marks results busy without a visible search indicator", () => {
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: undefined,
      isLoading: true,
      isFetching: true,
      error: null,
    } as unknown as ReturnType<typeof searchHook.useSearchExplore>);

    renderSearchPage();

    expect(
      screen.getByRole("region", { name: "Explore results", busy: true }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/Searching campgrounds/i),
    ).not.toBeInTheDocument();
  });

  it("keeps existing results visible without a refresh indicator", () => {
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: mockExploreData,
      isLoading: false,
      isFetching: true,
      isPlaceholderData: true,
      error: null,
    } as ReturnType<typeof searchHook.useSearchExplore>);

    renderSearchPage();

    expect(screen.getByRole("link", { name: "Upper Pines" })).toBeVisible();
    expect(
      screen.queryByText(/Searching campgrounds/i),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/Updating/)).not.toBeInTheDocument();
  });
});

describe("live Explore", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(searchHook, "useIpLocation").mockReturnValue({
      data: null,
      isPending: false,
    } as ReturnType<typeof searchHook.useIpLocation>);
    vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
      data: mockExploreData,
      isLoading: false,
      isFetching: false,
      error: null,
    } as unknown as ReturnType<typeof searchHook.useSearchExplore>);
  });

  it("filters and resets the full list on zoom while preserving bounds for sort and pagination", () => {
    vi.mocked(searchHook.useSearchExplore).mockReturnValue({
      data: { ...mockExploreData, total_pages: 3 },
      isLoading: false,
      isFetching: false,
    } as ReturnType<typeof searchHook.useSearchExplore>);
    renderSearchPage(["/search?q=Upper&page=3"]);
    fireEvent.click(screen.getByRole("button", { name: "Zoom map" }));
    const bounds = { west: -106, east: -104, south: 34, north: 36 };
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 1, bounds }),
      true,
    );
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2, bounds }),
      true,
    );
    fireEvent.change(screen.getByRole("combobox"), {
      target: { value: "name_asc" },
    });
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ sortBy: "name_asc", bounds }),
      true,
    );
    fireEvent.click(screen.getByRole("switch", { name: "Electric Hookups" }));
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ hasElectric: true, bounds: undefined }),
      true,
    );
  });

  it("starts unfiltered visits with the IP region, but leaves explicit searches alone", () => {
    vi.mocked(searchHook.useIpLocation).mockReturnValue({
      data: { lat: 35, lng: -105 },
      isPending: false,
    } as ReturnType<typeof searchHook.useIpLocation>);
    renderSearchPage(["/search"]);
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({
        bounds: { west: -108, east: -102, south: 33, north: 37 },
      }),
      true,
    );
  });

  it("falls back to North America map framing when the IP lookup fails", () => {
    renderSearchPage(["/search"]);
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ bounds: undefined }),
      true,
    );
    const map = screen.getByTestId("explore-map");
    expect(map).toBeVisible();
    expect(JSON.parse(map.getAttribute("data-initial-bounds")!)).toEqual({
      west: -130,
      south: 24,
      east: -64,
      north: 62,
    });
  });

  it("abandons pending location initialization when the visitor starts a search", () => {
    const lookup = vi
      .mocked(searchHook.useIpLocation)
      .mockReturnValue({ data: undefined, isPending: true } as ReturnType<
        typeof searchHook.useIpLocation
      >);
    renderSearchPage(["/search"]);
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.anything(),
      false,
    );
    expect(screen.queryByTestId("explore-map")).not.toBeInTheDocument();
    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "Pines" },
    });
    lookup.mockReturnValue({
      data: { lat: 35, lng: -105 },
      isPending: false,
    } as ReturnType<typeof searchHook.useIpLocation>);
    fireEvent.click(screen.getByRole("button", { name: /^Search$/ }));
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ query: "Pines", bounds: undefined }),
      true,
    );
  });

  it("skips IP initialization on explicit search links", () => {
    renderSearchPage(["/search?q=Upper&state=CA&page=2"]);
    expect(searchHook.useIpLocation).toHaveBeenLastCalledWith(false);
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({
        query: "Upper",
        state: "CA",
        page: 2,
        bounds: undefined,
      }),
      true,
    );
  });

  it("searches after typing without submitting and resets the page", async () => {
    vi.useFakeTimers();
    try {
      renderSearchPage(["/search?q=Upper&page=3"]);
      fireEvent.change(
        screen.getByRole("searchbox", { name: "Search campgrounds" }),
        {
          target: { value: "Pines" },
        },
      );
      expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: "Upper", page: 3 }),
        true,
      );
      await act(async () => {
        vi.advanceTimersByTime(300);
      });
      expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: "Pines", page: 1 }),
        true,
      );
    } finally {
      vi.useRealTimers();
    }
  });

  it("applies filters to the pending query immediately", () => {
    renderSearchPage();
    fireEvent.change(
      screen.getByRole("searchbox", { name: "Search campgrounds" }),
      {
        target: { value: "Pines" },
      },
    );
    fireEvent.click(screen.getByRole("switch", { name: "Electric Hookups" }));
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ query: "Pines", hasElectric: true, page: 1 }),
      true,
    );
  });

  it("wires ada=true URL state and ADA Accessible filter switch", () => {
    renderSearchPage(["/search?ada=true"]);
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.objectContaining({ adaAccessible: true, page: 1 }),
      true,
    );
    expect(
      screen.getByRole("switch", { name: "ADA Accessible" }),
    ).toBeChecked();
    fireEvent.click(screen.getByRole("switch", { name: "ADA Accessible" }));
    expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
      expect.not.objectContaining({ adaAccessible: true }),
      true,
    );
  });

  it("reset cancels pending typing and clears filters", async () => {
    vi.useFakeTimers();
    try {
      renderSearchPage(["/search?q=Upper&electric=true&page=2"]);
      fireEvent.change(
        screen.getByRole("searchbox", { name: "Search campgrounds" }),
        {
          target: { value: "Pines" },
        },
      );
      fireEvent.click(screen.getByRole("button", { name: "Reset" }));
      await act(async () => {
        vi.advanceTimersByTime(300);
      });
      expect(
        screen.getByRole("searchbox", { name: "Search campgrounds" }),
      ).toHaveValue("");
      expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
        expect.objectContaining({
          query: undefined,
          hasElectric: undefined,
          page: 1,
        }),
        true,
      );
    } finally {
      vi.useRealTimers();
    }
  });
});

it("synchronizes the input with browser back and forward navigation", () => {
  vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
    data: mockExploreData,
    isLoading: false,
    isFetching: false,
    error: null,
  } as unknown as ReturnType<typeof searchHook.useSearchExplore>);
  renderSearchPage(["/search?q=Upper"]);
  const input = screen.getByRole("searchbox", { name: "Search campgrounds" });
  fireEvent.change(input, { target: { value: "Pines" } });
  fireEvent.click(screen.getByRole("button", { name: /^Search$/ }));
  fireEvent.click(screen.getByRole("button", { name: "Go back" }));
  expect(input).toHaveValue("Upper");
  expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
    expect.objectContaining({ query: "Upper" }),
    true,
  );
  fireEvent.click(screen.getByRole("button", { name: "Go forward" }));
  expect(input).toHaveValue("Pines");
});

it("offers Monitor recreation area action for recreation area explore results", () => {
  vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
    data: {
      ...mockExploreData,
      items: [
        {
          id: "Area/1/1001",
          entity_type: "RecreationArea",
          provider_id: 1,
          provider_name: "recreation_dot_gov",
          recreation_area_id: "1001",
          recreation_area_name: "Yosemite National Park",
          campground_id: null,
          campground_name: null,
          city: null,
          state: "CA",
          country: "USA",
          latitude: 37.737,
          longitude: -119.565,
          reservable: true,
          campsite_types: [],
          has_electric: false,
          has_water: false,
          has_sewer: false,
          pets_allowed: false,
          ada_accessible: false,
          max_rv_length: null,
        },
      ],
    },
    isLoading: false,
    isFetching: false,
    error: null,
  } as unknown as ReturnType<typeof searchHook.useSearchExplore>);

  renderSearchPage(["/search?q=Yosemite"]);
  expect(
    screen.getByRole("button", { name: "Monitor recreation area" }),
  ).toBeInTheDocument();
});

it("shows rate-limit feedback when search returns 429", async () => {
  const axios = (await import("axios")).default;
  const error429 = new axios.AxiosError(
    "Too many requests",
    "ERR_BAD_REQUEST",
    undefined,
    undefined,
    {
      status: 429,
      statusText: "Too Many Requests",
      headers: {},
      config: {} as never,
      data: { detail: "Too many requests" },
    },
  );
  vi.spyOn(searchHook, "useSearchExplore").mockReturnValue({
    data: undefined,
    isLoading: false,
    isFetching: false,
    error: error429,
    refetch: vi.fn(),
  } as unknown as ReturnType<typeof searchHook.useSearchExplore>);

  renderSearchPage(["/search?q=Yosemite"]);
  expect(
    screen.getByText(/Too many search requests right now/i),
  ).toBeInTheDocument();
});

it.each([
  ["wilderness_permit", "Wilderness Permits", "Permits"],
  ["scheduled_tour", "Tickets and Tours", "Tours"],
])(
  "labels the %s section and highlights its inventory word",
  (kind, title, word) => {
    vi.mocked(listOfferings).mockResolvedValue([]);
    renderSearchPage([`/search?inventory=${kind}`]);
    const heading = screen.getByRole("heading", { level: 1, name: title });
    expect(within(heading).getByText(word)).toHaveClass("text-brand-heading");
    expect(screen.getByRole("link", { name: title })).toHaveAttribute(
      "aria-current",
      "page",
    );
  },
);

it("defaults to reservable campgrounds and resets list and map filters together", () => {
  renderSearchPage(["/search?q=Pines&page=3"]);
  const toggle = screen.getByRole("switch", { name: "Reservable" });
  expect(toggle).toBeChecked();
  expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
    expect.objectContaining({ reservable: true, page: 3 }),
    true,
  );
  fireEvent.click(toggle);
  expect(toggle).not.toBeChecked();
  expect(screen.getByTestId("location").textContent).toBe(
    "?q=Pines&reservable=false",
  );
  expect(searchHook.useSearchExplore).toHaveBeenLastCalledWith(
    expect.objectContaining({ reservable: false, page: 1 }),
    true,
  );
  expect(screen.getByTestId("explore-map")).toHaveAttribute(
    "data-reservable",
    "false",
  );
  fireEvent.click(screen.getByRole("button", { name: "Reset" }));
  expect(toggle).toBeChecked();
});

it.each(["wilderness_permit", "scheduled_tour"])(
  "resets the %s page when turning off Reservable",
  async (kind) => {
    vi.mocked(listOfferings).mockResolvedValue([]);
    renderSearchPage([
      `/search?inventory=${kind}&offering_q=Pines&offering_page=3&page=3`,
    ]);
    const toggle = screen.getByRole("switch", { name: "Reservable" });
    expect(toggle).toBeChecked();
    await screen.findByText(/No matches/);
    expect(listOfferings).toHaveBeenLastCalledWith(kind, "Pines", 60, {
      reservable: true,
    });
    fireEvent.click(toggle);
    expect(toggle).not.toBeChecked();
    await screen.findByText(/No matches/);
    expect(listOfferings).toHaveBeenLastCalledWith(kind, "Pines", 0, {
      reservable: false,
    });
    expect(screen.getByRole("link", { name: "Campgrounds" })).toHaveAttribute(
      "href",
      "/search?offering_q=Pines&reservable=false",
    );
  },
);

it.each(["wilderness_permit", "scheduled_tour"] as const)(
  "filters %s listings by a shared recreation-area pin",
  async (kind) => {
    vi.mocked(listOfferingMapPins).mockResolvedValue([
      {
        latitude: 39,
        longitude: -120,
        count: 2,
        area_count: 2,
        name: "Synthetic Permit or Tour",
      },
    ]);
    vi.mocked(listOfferings).mockImplementation(
      async (_kind, _q, _offset, filters) =>
        filters?.latitude === 39 && filters.longitude === -120
          ? [
              {
                offering_id: "selected-offering",
                kind,
                name: "Synthetic Permit or Tour",
                facility_name: "Pines",
                timezone: "UTC",
                booking_url: "https://www.recreation.gov/",
                provider_id: 1,
                party_limit: null,
                monitorable: true,
                check_dates: false,
              },
            ]
          : [],
    );
    renderSearchPage([
      `/search?inventory=${kind}&offering_q=Pines&offering_page=3`,
    ]);
    expect(screen.queryByTestId("offering-map")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show map" }));
    const marker = await screen.findByRole("button", {
      name: "Synthetic Permit or Tour and 1 more",
    });
    expect(marker).toHaveAttribute("title", "Recreation area location");
    expect(listOfferingMapPins).toHaveBeenCalledWith(
      kind,
      "Pines",
      true,
      expect.any(AbortSignal),
    );
    fireEvent.click(marker);
    expect(
      await screen.findByRole("heading", { name: "Synthetic Permit or Tour" }),
    ).toBeVisible();
    expect(screen.getByText("Recreation area location")).toBeVisible();
    expect(listOfferings).toHaveBeenLastCalledWith(kind, "Pines", 0, {
      reservable: true,
      latitude: 39,
      longitude: -120,
    });
    expect(
      screen.getByRole("link", { name: "Monitor availability" }),
    ).toBeVisible();
    expect(
      screen.getByRole("link", { name: "View on Recreation.gov" }),
    ).toBeVisible();
    fireEvent.click(screen.getByRole("switch", { name: "Reservable" }));
    await screen.findByText(/No matches/);
    expect(listOfferingMapPins).toHaveBeenLastCalledWith(
      kind,
      "Pines",
      false,
      expect.any(AbortSignal),
    );
    expect(listOfferings).toHaveBeenLastCalledWith(kind, "Pines", 0, {
      reservable: false,
    });
    expect(
      screen.queryByRole("button", { name: "Clear map selection" }),
    ).not.toBeInTheDocument();
  },
);

it("searches permits separately and opens the watch setup", async () => {
  vi.mocked(listOfferings).mockResolvedValue([
    {
      offering_id: "zone-1",
      monitorable: true,
      check_dates: false,
      kind: "wilderness_permit",
      name: "Genevieve",
      facility_name: "Desolation Wilderness",
      provider_id: 1,
      party_limit: 12,
      timezone: "America/Los_Angeles",
      booking_url: "https://www.recreation.gov/permits/233261",
    },
  ]);
  renderSearchPage([
    "/search?inventory=wilderness_permit&offering_q=Desolation",
  ]);
  expect(
    await screen.findByRole("heading", { name: "Genevieve" }),
  ).toBeInTheDocument();
  expect(listOfferings).toHaveBeenCalledWith(
    "wilderness_permit",
    "Desolation",
    0,
    { reservable: true },
  );
  expect(screen.queryByTestId("explore-map")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("link", { name: "Monitor availability" }));
  expect(screen.getByText("Choose dates and party size")).toBeInTheDocument();
});

it("keeps a browse-only permit in Explore with its provider link", async () => {
  vi.mocked(listOfferings).mockResolvedValue([
    {
      offering_id: "browse-only",
      kind: "wilderness_permit",
      name: "Example Lottery Permit",
      facility_name: "Synthetic Forest",
      provider_id: 1,
      party_limit: null,
      timezone: "America/Denver",
      booking_url: "https://www.recreation.gov/permits/400",
      monitorable: false,
      check_dates: false,
    },
  ]);
  renderSearchPage([
    "/search?inventory=wilderness_permit&offering=browse-only&reservable=false",
  ]);
  expect(
    await screen.findByRole("heading", { name: "Example Lottery Permit" }),
  ).toBeInTheDocument();
  expect(screen.getByText("Monitoring unavailable")).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "View on Recreation.gov" }),
  ).toHaveAttribute("href", "https://www.recreation.gov/permits/400");
  expect(
    screen.queryByRole("link", { name: "Monitor availability" }),
  ).toBeNull();
  expect(screen.queryByText("Choose dates and party size")).toBeNull();
});

it("offers date verification for a permit with inconclusive catalog availability", async () => {
  vi.mocked(listOfferings).mockResolvedValue([
    {
      offering_id: "seasonal",
      kind: "wilderness_permit",
      name: "Seasonal Permit",
      facility_name: "Synthetic Forest",
      provider_id: 1,
      party_limit: null,
      timezone: "America/Denver",
      booking_url: "https://www.recreation.gov/permits/401",
      monitorable: false,
      check_dates: true,
    },
  ]);
  renderSearchPage(["/search?inventory=wilderness_permit"]);
  fireEvent.click(
    await screen.findByRole("link", { name: "Check monitoring for dates" }),
  );
  expect(screen.getByText("Choose dates and party size")).toBeInTheDocument();
});
