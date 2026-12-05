import React, { useState, useEffect, useRef } from "react";
import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useNavigate } from "react-router-dom";
import { SearchDropdown } from "@/components/SearchDropdown";
import { useSearch } from "@/hooks/useSearch";
import { toTitleCase } from "@/lib/utils";
import { SearchResult } from "@/lib/structs.ts";

interface SearchBarProps {
  placeholder?: string;
  className?: string;
  submitLabel?: string;
}

export function SearchBar({
  placeholder = "Search campgrounds...",
  className = "max-w-2xl mx-auto",
  submitLabel,
}: SearchBarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const searchRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  // Debounce search query to avoid making too many API calls
  useEffect(() => {
    const trimmedQuery = searchQuery.trim();
    const timer = setTimeout(() => {
      setDebouncedQuery(trimmedQuery);
    }, 300);

    return () => clearTimeout(timer);
  }, [searchQuery]);

  const {
    data: searchResults = [],
    isLoading,
    error,
    isFetching,
  } = useSearch(debouncedQuery);

  // Open dropdown when we have a query and close when empty
  useEffect(() => {
    const trimmedQuery = searchQuery.trim();
    const shouldOpen = trimmedQuery.length >= 2;
    setIsDropdownOpen(shouldOpen);
    // Only reset selected index when dropdown closes or opens from closed state
    if (!shouldOpen) {
      setSelectedIndex(-1);
    }
  }, [searchQuery]);

  // Reset selected index when results change due to new query
  useEffect(() => {
    setSelectedIndex(-1);
  }, [debouncedQuery]);

  // Handle click outside to close dropdown
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        searchRef.current &&
        !searchRef.current.contains(event.target as Node)
      ) {
        setIsDropdownOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const handleSearchResultSelect = (result: SearchResult) => {
    const displayName =
      result.entity_type === "RecreationArea"
        ? result.recreation_area_name
        : result.campground_name;

    setSearchQuery(toTitleCase(displayName || ""));
    setIsDropdownOpen(false);
    setSelectedIndex(-1);

    // Navigate to the appropriate page based on entity type
    if (result.entity_type === "RecreationArea" && result.recreation_area_id) {
      navigate(`/rec-area/${result.provider_id}/${result.recreation_area_id}`);
    } else if (result.entity_type === "Campground" && result.campground_id) {
      navigate(`/campground/${result.provider_id}/${result.campground_id}`);
    }
  };

  const handleViewAll = () => {
    const query = searchQuery.trim();
    if (query || submitLabel) {
      setIsDropdownOpen(false);
      navigate(query ? `/search?q=${encodeURIComponent(query)}` : "/search");
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      if (selectedIndex >= 0 && selectedIndex < searchResults.length) {
        handleSearchResultSelect(searchResults[selectedIndex]);
      } else {
        handleViewAll();
      }
      return;
    }

    if (!isDropdownOpen || searchResults.length === 0) return;

    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        setSelectedIndex((prev) =>
          prev < searchResults.length - 1 ? prev + 1 : 0,
        );
        break;
      case "ArrowUp":
        event.preventDefault();
        setSelectedIndex((prev) =>
          prev > 0 ? prev - 1 : searchResults.length - 1,
        );
        break;
      case "Escape":
        event.preventDefault();
        setIsDropdownOpen(false);
        setSelectedIndex(-1);
        inputRef.current?.blur();
        break;
    }
  };

  return (
    <div className={className}>
      <div className="relative" ref={searchRef}>
        <form
          role="search"
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            handleViewAll();
          }}
        >
          <div className="relative min-w-0 flex-1">
            <Search
              aria-hidden="true"
              className="absolute left-4 top-1/2 transform -translate-y-1/2 text-muted-foreground h-5 w-5"
            />
            <Input
              ref={inputRef}
              placeholder={placeholder}
              aria-label={placeholder}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={handleKeyDown}
              onFocus={() => {
                if (searchQuery.trim().length >= 2) {
                  setIsDropdownOpen(true);
                }
              }}
              className="pl-12 h-12 text-lg sm:h-12 sm:text-lg bg-gray-50 text-foreground border-gray-300 dark:bg-background dark:border-border"
            />
          </div>
          {submitLabel && (
            <Button type="submit" className="h-12 px-4">
              {submitLabel}
            </Button>
          )}
        </form>

        {/* Search Dropdown */}
        <SearchDropdown
          anchorRef={searchRef}
          results={searchResults}
          isLoading={isLoading}
          error={error}
          query={debouncedQuery}
          isOpen={isDropdownOpen}
          onSelect={handleSearchResultSelect}
          onViewAll={handleViewAll}
          isFetching={isFetching}
          selectedIndex={selectedIndex}
        />
      </div>
    </div>
  );
}
