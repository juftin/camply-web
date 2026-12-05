import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SearchBar } from "@/components/SearchBar";
import { SearchDropdown } from "@/components/SearchDropdown";
import { useSearch } from "@/hooks/useSearch";
import type { SearchResult } from "@/lib/structs";

vi.mock("@/hooks/useSearch", () => ({
  useSearch: vi.fn(),
}));

const campResult: SearchResult = {
  id: "cg-1",
  entity_type: "Campground",
  provider_id: 1,
  provider_name: "RECREATION.GOV",
  campground_id: "232447",
  campground_name: "UPPER PINES CAMPGROUND",
  recreation_area_id: "2991",
  recreation_area_name: "YOSEMITE NATIONAL PARK",
};

const areaResult: SearchResult = {
  id: "area-1",
  entity_type: "RecreationArea",
  provider_id: 1,
  provider_name: "RECREATION.GOV",
  campground_id: null,
  campground_name: null,
  recreation_area_id: "2991",
  recreation_area_name: "YOSEMITE NATIONAL PARK",
};

function LocationDisplay() {
  const location = useLocation();
  return (
    <div data-testid="location">{`${location.pathname}${location.search}`}</div>
  );
}

function renderSearchBar(initialEntry = "/", submitLabel?: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <SearchBar submitLabel={submitLabel} />
      <Routes>
        <Route path="*" element={<LocationDisplay />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("SearchBar and SearchDropdown", () => {
  const originalMatchMedia = window.matchMedia;

  beforeEach(() => {
    vi.clearAllMocks();
    window.matchMedia = vi.fn((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia;
    vi.mocked(useSearch).mockReturnValue({
      data: [campResult, areaResult],
      isLoading: false,
      error: null,
      isFetching: false,
    } as unknown as ReturnType<typeof useSearch>);
  });

  afterEach(() => {
    window.matchMedia = originalMatchMedia;
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("submits the typed query with the visible search button", async () => {
    const user = userEvent.setup();
    renderSearchBar("/", "Search");

    await user.type(
      screen.getByPlaceholderText("Search campgrounds..."),
      "Yosemite",
    );
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(screen.getByTestId("location")).toHaveTextContent(
      "/search?q=Yosemite",
    );
  });

  it("debounces input before querying and keeps dropdown hidden below 2 characters", () => {
    vi.useFakeTimers();
    renderSearchBar();

    const input = screen.getByPlaceholderText("Search campgrounds...");
    fireEvent.change(input, { target: { value: "y" } });
    act(() => {
      vi.advanceTimersByTime(350);
    });
    expect(useSearch).toHaveBeenLastCalledWith("y");
    expect(
      screen.queryByText("Upper Pines Campground"),
    ).not.toBeInTheDocument();

    fireEvent.change(input, { target: { value: "yo" } });
    act(() => {
      vi.advanceTimersByTime(150);
    });
    // Not yet debounced
    expect(useSearch).toHaveBeenLastCalledWith("y");

    fireEvent.change(input, { target: { value: "yosemite" } });
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(useSearch).toHaveBeenLastCalledWith("yosemite");
    expect(screen.getByText("Upper Pines Campground")).toBeInTheDocument();
    expect(screen.getByText("in Yosemite National Park")).toBeInTheDocument();
  });

  it("supports ArrowDown/ArrowUp wraparound, Enter selection, and Escape dismissal", async () => {
    const user = userEvent.setup();
    renderSearchBar();

    const input = screen.getByPlaceholderText("Search campgrounds...");
    await user.type(input, "yosemite");

    await waitFor(() => {
      expect(screen.getByText("Upper Pines Campground")).toBeInTheDocument();
    });

    // ArrowUp from -1 wraps to the last item (areaResult)
    await user.keyboard("{ArrowUp}{Enter}");
    expect(screen.getByTestId("location")).toHaveTextContent(
      "/rec-area/1/2991",
    );
    expect(input).toHaveValue("Yosemite National Park");

    // Reopen on focus, navigate down twice (0 -> 1 -> wraps to 0) and select campground
    await user.click(input);
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}{Enter}");
    expect(screen.getByTestId("location")).toHaveTextContent(
      "/campground/1/232447",
    );
    expect(input).toHaveValue("Upper Pines Campground");

    // Focus reopens and Escape closes + blurs
    await user.click(input);
    const panel = document.querySelector("[data-search-suggestions]");
    expect(panel?.className).toContain("visible");
    await user.keyboard("{Escape}");
    expect(panel?.className).toContain("invisible");
    expect(document.activeElement).not.toBe(input);
  });

  it("navigates to /search on Enter without selection or clicking View all, and closes on outside click", async () => {
    const user = userEvent.setup();
    renderSearchBar();

    const input = screen.getByPlaceholderText("Search campgrounds...");
    await user.type(input, "pines");

    await waitFor(() => {
      expect(
        screen.getByText(/View all results for "pines"/i),
      ).toBeInTheDocument();
    });

    // Outside click closes dropdown
    fireEvent.mouseDown(document.body);
    const panel = document.querySelector("[data-search-suggestions]");
    expect(panel?.className).toContain("invisible");

    // Focus reopens and clicking View all navigates to /search?q=pines
    fireEvent.focus(input);
    expect(panel?.className).toContain("visible");
    await user.click(screen.getByText(/View all results for "pines"/i));
    expect(screen.getByTestId("location")).toHaveTextContent("/search?q=pines");

    // Pressing Enter with no highlighted item also navigates to /search
    await user.clear(input);
    await user.type(input, "big sur{Enter}");
    expect(screen.getByTestId("location")).toHaveTextContent(
      "/search?q=big%20sur",
    );
  });

  it("renders loading, error, empty, and background-fetching states in SearchDropdown", () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <SearchDropdown
        results={[]}
        isLoading={true}
        error={null}
        query="pines"
        isOpen={true}
        onSelect={onSelect}
      />,
    );
    expect(screen.getByText("Searching campgrounds...")).toBeInTheDocument();

    rerender(
      <SearchDropdown
        results={[]}
        isLoading={false}
        error={new Error("Network down")}
        query="pines"
        isOpen={true}
        onSelect={onSelect}
      />,
    );
    expect(
      screen.getByText(/Failed to search campgrounds/i),
    ).toBeInTheDocument();

    rerender(
      <SearchDropdown
        results={[]}
        isLoading={false}
        error={null}
        query="zzzzz"
        isOpen={true}
        onSelect={onSelect}
      />,
    );
    expect(
      screen.getByText(/No campgrounds found for "zzzzz"/i),
    ).toBeInTheDocument();

    rerender(
      <SearchDropdown
        results={[campResult]}
        isLoading={false}
        error={null}
        query="pines"
        isOpen={true}
        isFetching={true}
        onSelect={onSelect}
      />,
    );
    expect(screen.getByText("Upper Pines Campground")).toBeInTheDocument();
  });

  it("places dropdown above anchor on narrow mobile viewports when space below is tight and scrolls selected items into view", () => {
    const originalMatchMedia = window.matchMedia;
    const originalVisualViewport = window.visualViewport;
    const listeners = new Map<string, () => void>();
    const mockViewport = {
      offsetTop: 0,
      height: 500,
      addEventListener: vi.fn((event: string, fn: () => void) => {
        listeners.set(event, fn);
      }),
      removeEventListener: vi.fn(),
    };
    Object.defineProperty(window, "visualViewport", {
      configurable: true,
      value: mockViewport,
    });
    window.matchMedia = vi.fn((query: string) => ({
      matches:
        query.includes("max-width: 639.98px") || query.includes("reduce"),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia;

    try {
      const anchor = document.createElement("div");
      // Anchor sits right at the bottom of the 500px visual viewport so below < desired
      anchor.getBoundingClientRect = () =>
        ({
          top: 455,
          bottom: 495,
          left: 0,
          right: 320,
          width: 320,
          height: 40,
          x: 0,
          y: 455,
          toJSON: () => ({}),
        }) as DOMRect;
      const anchorRef = { current: anchor };

      const { rerender } = render(
        <SearchDropdown
          anchorRef={anchorRef}
          results={[campResult, areaResult]}
          isLoading={false}
          error={null}
          query="yosemite"
          isOpen={true}
          selectedIndex={-1}
          onSelect={vi.fn()}
        />,
      );

      const panel = document.querySelector(
        "[data-search-suggestions]",
      ) as HTMLDivElement;
      expect(panel.style.bottom).toBe("calc(100% + 0.25rem)");

      // Simulate scrolling selected item into view when below panel fold
      const scrollToSpy = vi.fn();
      panel.scrollTo = scrollToSpy;
      panel.getBoundingClientRect = () =>
        ({
          top: 100,
          bottom: 200,
          height: 100,
          left: 0,
          right: 300,
          width: 300,
          x: 0,
          y: 100,
          toJSON: () => ({}),
        }) as DOMRect;
      Object.defineProperty(panel, "clientHeight", {
        configurable: true,
        value: 100,
      });

      const items = panel.querySelectorAll("div.cursor-pointer");
      (items[1] as HTMLDivElement).getBoundingClientRect = () =>
        ({
          top: 220,
          bottom: 270,
          height: 50,
          left: 0,
          right: 300,
          width: 300,
          x: 0,
          y: 220,
          toJSON: () => ({}),
        }) as DOMRect;

      rerender(
        <SearchDropdown
          anchorRef={anchorRef}
          results={[campResult, areaResult]}
          isLoading={false}
          error={null}
          query="yosemite"
          isOpen={true}
          selectedIndex={1}
          onSelect={vi.fn()}
        />,
      );
      expect(scrollToSpy).toHaveBeenCalledWith(
        expect.objectContaining({ top: 70, behavior: "instant" }),
      );

      // Anchor scrolled completely offscreen sets height to 0 (hides panel)
      anchor.getBoundingClientRect = () =>
        ({
          top: 600,
          bottom: 650,
          left: 0,
          right: 320,
          width: 320,
          height: 50,
          x: 0,
          y: 600,
          toJSON: () => ({}),
        }) as DOMRect;
      act(() => {
        listeners.get("scroll")?.();
      });
      expect(panel.className).toContain("invisible");
    } finally {
      window.matchMedia = originalMatchMedia;
      Object.defineProperty(window, "visualViewport", {
        configurable: true,
        value: originalVisualViewport,
      });
    }
  });
});
