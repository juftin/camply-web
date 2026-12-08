import { useMemo, useState } from "react";
import { ExternalLink, Globe, MapPin, RotateCcw, Sparkles } from "lucide-react";
import {
  AUSTRALIA_BACKDROP_PATHS,
  REGIONAL_MAP_PINS,
  TERRITORY_MAP_VIEWBOX,
  TERRITORY_REGIONS,
  type MapCountry,
  type TerritoryRegion,
} from "@/data/territoryMapPaths";
import {
  PROVIDERS_CATALOG,
  getDedicatedProvidersForRegion,
  getProvidersForRegion,
  getRegionalProvidersForRegion,
  providerCoversRegion,
  type ProviderCatalogEntry,
  type ProviderScope,
} from "@/data/providersCatalog";
import { cn } from "@/lib/utils";

export type MapOverlayMode =
  | "all"
  | "dedicated"
  | "recreation-gov"
  | "reserve-america"
  | "parks-canada";

interface ProviderTerritoryMapProps {
  selectedRegionId: string | null;
  selectedProviderId: string | null;
  onSelectRegion: (regionId: string | null) => void;
  onSelectProvider: (providerId: string | null) => void;
}

const OVERLAY_OPTIONS: Array<{ id: MapOverlayMode; label: string }> = [
  { id: "all", label: "All coverage" },
  { id: "dedicated", label: "State & provincial" },
  { id: "recreation-gov", label: "Recreation.gov" },
  { id: "reserve-america", label: "ReserveAmerica" },
  { id: "parks-canada", label: "Parks Canada" },
];

const QUICK_JUMP_REGIONS: Array<{ id: string; label: string }> = [
  { id: "US-CA", label: "California" },
  { id: "US-WA", label: "Washington" },
  { id: "US-FL", label: "Florida" },
  { id: "US-VA", label: "Virginia" },
  { id: "CA-ON", label: "Ontario" },
  { id: "CA-BC", label: "British Columbia" },
  { id: "AU-NT", label: "Northern Territory" },
];

const COUNTRY_LABELS: Record<MapCountry, string> = {
  US: "United States",
  CA: "Canada",
  AU: "Australia",
};

const SCOPE_LABELS: Record<ProviderScope, string> = {
  state: "State Parks",
  provincial: "Provincial Parks",
  territory: "Territory Parks",
  regional: "Regional / Local",
  federal: "Federal",
  "multi-state": "Nationwide",
};

function ProviderLogoThumb({ provider }: { provider: ProviderCatalogEntry }) {
  if (provider.logoKind === "wordmark") {
    return (
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#1d4e3e] p-1 text-[10px] font-bold tracking-tight text-[#faf3e6] shadow-xs">
        REC
      </div>
    );
  }
  return (
    <img
      src={provider.logo}
      alt=""
      aria-hidden="true"
      width={36}
      height={36}
      className="h-9 w-9 shrink-0 rounded-lg shadow-xs"
    />
  );
}

export function ProviderTerritoryMap({
  selectedRegionId,
  selectedProviderId,
  onSelectRegion,
  onSelectProvider,
}: ProviderTerritoryMapProps) {
  const [overlay, setOverlay] = useState<MapOverlayMode>("all");
  const [hoveredRegionId, setHoveredRegionId] = useState<string | null>(null);
  const [hoveredPinId, setHoveredPinId] = useState<string | null>(null);

  const regionById = useMemo(
    () => new Map(TERRITORY_REGIONS.map((region) => [region.id, region])),
    [],
  );

  const providerById = useMemo(
    () => new Map(PROVIDERS_CATALOG.map((provider) => [provider.id, provider])),
    [],
  );

  const providerByPinId = useMemo(
    () =>
      new Map(
        PROVIDERS_CATALOG.filter((p) => p.pinId).map((p) => [p.pinId!, p]),
      ),
    [],
  );

  const selectedRegion = selectedRegionId
    ? (regionById.get(selectedRegionId) ?? null)
    : null;
  const selectedProvider = selectedProviderId
    ? (providerById.get(selectedProviderId) ?? null)
    : null;
  const hoveredRegion = hoveredRegionId
    ? (regionById.get(hoveredRegionId) ?? null)
    : null;
  const hoveredPinProvider = hoveredPinId
    ? (providerByPinId.get(hoveredPinId) ?? null)
    : null;

  const selectedRegionProviders = useMemo(() => {
    if (!selectedRegion) return [];
    return getProvidersForRegion(selectedRegion.id, selectedRegion.country);
  }, [selectedRegion]);

  const activeOverlayProvider = useMemo(() => {
    if (
      overlay === "recreation-gov" ||
      overlay === "reserve-america" ||
      overlay === "parks-canada"
    ) {
      return providerById.get(overlay) ?? null;
    }
    return null;
  }, [overlay, providerById]);

  const stats = useMemo(() => {
    const dedicated = PROVIDERS_CATALOG.filter(
      (p) =>
        p.scope === "state" ||
        p.scope === "provincial" ||
        p.scope === "territory",
    ).length;
    const regional = PROVIDERS_CATALOG.filter(
      (p) => p.scope === "regional",
    ).length;
    const national = PROVIDERS_CATALOG.filter(
      (p) => p.scope === "federal" || p.scope === "multi-state",
    ).length;
    return { total: PROVIDERS_CATALOG.length, dedicated, regional, national };
  }, []);

  const getRegionVisualState = (region: TerritoryRegion) => {
    const isSelected = selectedRegionId === region.id;
    const isHovered = hoveredRegionId === region.id;
    const dedicated = getDedicatedProvidersForRegion(region.id);
    const regional = getRegionalProvidersForRegion(region.id);

    if (selectedProvider) {
      const covered = providerCoversRegion(
        selectedProvider,
        region.id,
        region.country,
      );
      if (covered) return isHovered ? "brand-hover" : "brand";
      return "dim";
    }

    if (activeOverlayProvider) {
      const covered = providerCoversRegion(
        activeOverlayProvider,
        region.id,
        region.country,
      );
      if (isSelected) return "brand";
      if (covered) return isHovered ? "dedicated-hover" : "dedicated";
      return "dim";
    }

    if (isSelected) return "brand";

    if (dedicated.length > 0) {
      return isHovered ? "dedicated-hover" : "dedicated";
    }

    if (overlay === "dedicated") {
      return isHovered ? "muted-hover" : "dim";
    }

    if (regional.length > 0) {
      return isHovered ? "regional-hover" : "regional";
    }

    return isHovered ? "national-hover" : "national";
  };

  const regionFillClass = (
    state: ReturnType<typeof getRegionVisualState>,
  ): string => {
    switch (state) {
      case "brand":
        return "fill-[var(--brand)]";
      case "brand-hover":
        return "fill-[#f0a03e]";
      case "dedicated":
        return "fill-[#1f6a5c] dark:fill-[#278271]";
      case "dedicated-hover":
        return "fill-[#298574] dark:fill-[#34a18d]";
      case "regional":
        return "fill-[#5b8e7d] dark:fill-[#3a6b5c]";
      case "regional-hover":
        return "fill-[#6da491] dark:fill-[#498472]";
      case "national":
        return "fill-[#d9d0be] dark:fill-[#36312b]";
      case "national-hover":
        return "fill-[#cbbda5] dark:fill-[#474038]";
      case "muted-hover":
        return "fill-[#cfc5b2] dark:fill-[#3d3730]";
      case "dim":
        return "fill-[#ebe5d9] dark:fill-[#25211d]";
    }
  };

  const handleRegionActivate = (regionId: string) => {
    onSelectProvider(null);
    onSelectRegion(selectedRegionId === regionId ? null : regionId);
  };

  const handlePinActivate = (providerId: string) => {
    onSelectRegion(null);
    onSelectProvider(selectedProviderId === providerId ? null : providerId);
  };

  const handleClearSelection = () => {
    onSelectRegion(null);
    onSelectProvider(null);
    setOverlay("all");
  };

  const hoverSummary = useMemo(() => {
    if (hoveredPinProvider) {
      return {
        title: hoveredPinProvider.name,
        subtitle: hoveredPinProvider.coverage.join(" · "),
      };
    }
    if (hoveredRegion) {
      const providers = getProvidersForRegion(
        hoveredRegion.id,
        hoveredRegion.country,
      );
      const dedicated = getDedicatedProvidersForRegion(hoveredRegion.id);
      const subtitle =
        dedicated.length > 0
          ? `${dedicated.map((p) => p.name).join(", ")} + ${providers.length - dedicated.length} more`
          : `${providers.length} ${providers.length === 1 ? "provider" : "providers"} available`;
      return {
        title: `${hoveredRegion.name}, ${COUNTRY_LABELS[hoveredRegion.country]}`,
        subtitle,
      };
    }
    return null;
  }, [hoveredPinProvider, hoveredRegion]);

  return (
    <section
      aria-labelledby="territory-map-heading"
      className="mb-14 rounded-2xl border bg-card/90 p-5 shadow-xs sm:p-6"
    >
      <div className="flex flex-col gap-4 border-b pb-5 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="mb-1.5 inline-flex items-center gap-1.5 rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
            <Globe className="h-3.5 w-3.5 text-brand" />
            Interactive Coverage Map
          </div>
          <h2
            id="territory-map-heading"
            className="text-2xl font-bold tracking-tight sm:text-3xl"
          >
            Explore Provider Territories
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            Hover or click any state, province, territory, or regional pin to
            inspect coverage and filter the directory below.
          </p>
        </div>

        <div
          role="group"
          aria-label="Map coverage layer"
          className="flex flex-wrap gap-1.5"
        >
          {OVERLAY_OPTIONS.map((option) => {
            const active = overlay === option.id && !selectedProvider;
            return (
              <button
                key={option.id}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  onSelectProvider(null);
                  setOverlay(option.id);
                }}
                className={cn(
                  "rounded-full border px-3 py-1.5 text-xs font-medium transition-colors",
                  active
                    ? "border-transparent bg-brand text-brand-foreground shadow-xs"
                    : "border-border bg-background/70 text-muted-foreground hover:bg-secondary hover:text-foreground",
                )}
              >
                {option.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="mt-5 grid gap-6 lg:grid-cols-[1.55fr_1fr] lg:items-start">
        {/* Map Canvas */}
        <div className="relative overflow-hidden rounded-xl border bg-background/70 p-2 sm:p-3">
          <svg
            viewBox={TERRITORY_MAP_VIEWBOX}
            role="img"
            aria-label="Interactive map of Camply provider territories across the United States, Canada, and Australia's Northern Territory"
            className="h-auto w-full select-none"
          >
            {/* Inset frames for Alaska, Hawaii, and Australia */}
            <g className="pointer-events-none">
              <rect
                x="18"
                y="444"
                width="154"
                height="136"
                rx="10"
                className="fill-card/70 stroke-border"
                strokeWidth="1"
                strokeDasharray="3 3"
              />
              <text
                x="28"
                y="462"
                className="fill-muted-foreground text-[11px] font-semibold"
              >
                Alaska
              </text>

              <rect
                x="180"
                y="494"
                width="102"
                height="86"
                rx="10"
                className="fill-card/70 stroke-border"
                strokeWidth="1"
                strokeDasharray="3 3"
              />
              <text
                x="190"
                y="511"
                className="fill-muted-foreground text-[11px] font-semibold"
              >
                Hawaii
              </text>

              <rect
                x="784"
                y="444"
                width="154"
                height="136"
                rx="10"
                className="fill-card/70 stroke-border"
                strokeWidth="1"
                strokeDasharray="3 3"
              />
              <text
                x="795"
                y="462"
                className="fill-muted-foreground text-[11px] font-semibold"
              >
                Australia · NT
              </text>
            </g>

            {/* Australia non-NT silhouette */}
            <g className="pointer-events-none">
              {AUSTRALIA_BACKDROP_PATHS.map((d, idx) => (
                <path
                  key={`au-bg-${idx}`}
                  d={d}
                  className="fill-[#e6dfd2] stroke-card dark:fill-[#2b2622]"
                  strokeWidth="0.8"
                />
              ))}
            </g>

            {/* Interactive state, province, and territory polygons */}
            <g>
              {TERRITORY_REGIONS.map((region) => {
                const state = getRegionVisualState(region);
                const isSelected = selectedRegionId === region.id;
                const providers = getProvidersForRegion(
                  region.id,
                  region.country,
                );
                return (
                  <path
                    key={region.id}
                    d={region.d}
                    role="button"
                    tabIndex={0}
                    aria-label={`${region.name} (${providers.length} ${providers.length === 1 ? "provider" : "providers"})`}
                    aria-pressed={isSelected}
                    data-region-id={region.id}
                    onMouseEnter={() => setHoveredRegionId(region.id)}
                    onMouseLeave={() =>
                      setHoveredRegionId((curr) =>
                        curr === region.id ? null : curr,
                      )
                    }
                    onFocus={() => setHoveredRegionId(region.id)}
                    onBlur={() =>
                      setHoveredRegionId((curr) =>
                        curr === region.id ? null : curr,
                      )
                    }
                    onClick={() => handleRegionActivate(region.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleRegionActivate(region.id);
                      }
                    }}
                    className={cn(
                      "cursor-pointer stroke-card transition-colors duration-150 outline-none focus-visible:stroke-[var(--brand)] focus-visible:stroke-[2.5]",
                      regionFillClass(state),
                    )}
                    strokeWidth={isSelected ? 1.8 : 0.9}
                  />
                );
              })}
            </g>

            {/* Regional & local provider pins */}
            {overlay !== "recreation-gov" &&
              overlay !== "reserve-america" &&
              overlay !== "parks-canada" && (
                <g>
                  {REGIONAL_MAP_PINS.map((pin) => {
                    const provider = providerByPinId.get(pin.id);
                    if (!provider) return null;
                    const isPinSelected = selectedProviderId === provider.id;
                    const isPinHovered = hoveredPinId === pin.id;
                    const isRegionHighlighted =
                      selectedRegionId === pin.regionId;
                    const isDimmed =
                      selectedProviderId !== null && !isPinSelected;

                    return (
                      <g
                        key={pin.id}
                        role="button"
                        tabIndex={0}
                        aria-label={`${provider.name} regional pin`}
                        aria-pressed={isPinSelected}
                        data-pin-id={pin.id}
                        transform={`translate(${pin.x}, ${pin.y})`}
                        onMouseEnter={() => setHoveredPinId(pin.id)}
                        onMouseLeave={() =>
                          setHoveredPinId((curr) =>
                            curr === pin.id ? null : curr,
                          )
                        }
                        onFocus={() => setHoveredPinId(pin.id)}
                        onBlur={() =>
                          setHoveredPinId((curr) =>
                            curr === pin.id ? null : curr,
                          )
                        }
                        onClick={(e) => {
                          e.stopPropagation();
                          handlePinActivate(provider.id);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            e.stopPropagation();
                            handlePinActivate(provider.id);
                          }
                        }}
                        className={cn(
                          "cursor-pointer outline-none transition-opacity",
                          isDimmed && "opacity-35",
                        )}
                      >
                        {(isPinSelected ||
                          isPinHovered ||
                          isRegionHighlighted) && (
                          <circle
                            r={isPinSelected ? 11 : 9}
                            className="fill-[var(--brand)]/25"
                          />
                        )}
                        <circle
                          r={isPinSelected || isPinHovered ? 6 : 4.6}
                          className={cn(
                            "stroke-card transition-all",
                            isPinSelected
                              ? "fill-[var(--brand)]"
                              : "fill-[#d97706] dark:fill-[#f59e0b]",
                          )}
                          strokeWidth="1.8"
                        />
                      </g>
                    );
                  })}
                </g>
              )}
          </svg>

          {/* Hover live bar + Legend */}
          <div className="mt-2 flex flex-col gap-2 border-t pt-2.5 text-xs sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-muted-foreground">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#1f6a5c] dark:bg-[#278271]" />
                Dedicated state / provincial
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#d9d0be] dark:bg-[#36312b]" />
                Federal / nationwide
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-[#d97706] dark:bg-[#f59e0b]" />
                Regional / local pin
              </span>
            </div>

            <div className="min-h-[1.25rem] text-right font-medium text-foreground">
              {hoverSummary ? (
                <span>
                  {hoverSummary.title}{" "}
                  <span className="font-normal text-muted-foreground">
                    · {hoverSummary.subtitle}
                  </span>
                </span>
              ) : (
                <span className="font-normal text-muted-foreground">
                  Hover a territory to preview
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Interactive Inspector Panel */}
        <div className="flex flex-col rounded-xl border bg-background/60 p-4 sm:p-5">
          {selectedProvider ? (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-3">
                  <ProviderLogoThumb provider={selectedProvider} />
                  <div>
                    <span className="inline-block rounded-md bg-secondary px-2 py-0.5 text-[11px] font-medium text-secondary-foreground">
                      {SCOPE_LABELS[selectedProvider.scope]}
                    </span>
                    <h3 className="mt-1 text-lg font-bold leading-tight">
                      {selectedProvider.name}
                    </h3>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleClearSelection}
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset
                </button>
              </div>

              <p className="text-sm text-muted-foreground">
                {selectedProvider.description}
              </p>

              <div className="flex flex-wrap gap-1.5">
                {selectedProvider.coverage.map((area) => (
                  <span
                    key={area}
                    className="rounded-md bg-secondary px-2 py-1 text-xs font-medium text-secondary-foreground"
                  >
                    {area}
                  </span>
                ))}
              </div>

              {selectedProvider.campgroundCount && (
                <p className="text-sm">
                  <span className="font-semibold">
                    {selectedProvider.campgroundCount.toLocaleString()}+
                  </span>{" "}
                  <span className="text-muted-foreground">campgrounds</span>
                </p>
              )}

              <a
                href={selectedProvider.website}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand px-3.5 py-2 text-xs font-semibold text-brand-foreground transition-opacity hover:opacity-90"
              >
                Visit {selectedProvider.name}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          ) : selectedRegion ? (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-xs font-medium text-muted-foreground">
                    {COUNTRY_LABELS[selectedRegion.country]}
                  </span>
                  <h3 className="text-xl font-bold leading-tight">
                    {selectedRegion.name}
                  </h3>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {selectedRegionProviders.length}{" "}
                    {selectedRegionProviders.length === 1
                      ? "provider covers"
                      : "providers cover"}{" "}
                    this territory
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleClearSelection}
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Clear
                </button>
              </div>

              <ul className="space-y-2.5">
                {selectedRegionProviders.map((provider) => (
                  <li
                    key={provider.id}
                    className="flex items-start gap-3 rounded-lg border bg-card p-3 transition-colors hover:border-brand/50"
                  >
                    <ProviderLogoThumb provider={provider} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-sm font-semibold">
                          {provider.name}
                        </span>
                        <a
                          href={provider.website}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-label={`Open ${provider.name}`}
                          className="shrink-0 text-muted-foreground transition-colors hover:text-foreground"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-secondary px-1.5 py-0.5 text-[11px] font-medium text-secondary-foreground">
                          {SCOPE_LABELS[provider.scope]}
                        </span>
                        {provider.campgroundCount && (
                          <span className="text-[11px] text-muted-foreground">
                            {provider.campgroundCount.toLocaleString()}+ sites
                          </span>
                        )}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-brand" />
                <h3 className="text-base font-bold">Coverage Snapshot</h3>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-lg border bg-card p-2.5">
                  <div className="text-xl font-bold text-foreground">
                    {stats.dedicated}
                  </div>
                  <div className="text-[11px] text-muted-foreground">
                    State &amp; Prov.
                  </div>
                </div>
                <div className="rounded-lg border bg-card p-2.5">
                  <div className="text-xl font-bold text-foreground">
                    {stats.regional}
                  </div>
                  <div className="text-[11px] text-muted-foreground">
                    Regional
                  </div>
                </div>
                <div className="rounded-lg border bg-card p-2.5">
                  <div className="text-xl font-bold text-foreground">
                    {stats.national}
                  </div>
                  <div className="text-[11px] text-muted-foreground">
                    Federal / US
                  </div>
                </div>
              </div>

              <p className="text-xs leading-relaxed text-muted-foreground">
                Every US state is covered by{" "}
                <strong className="text-foreground">Recreation.gov</strong> and{" "}
                <strong className="text-foreground">ReserveAmerica</strong>, and
                every Canadian province is covered by{" "}
                <strong className="text-foreground">Parks Canada</strong>.
                Highlighted territories also have dedicated state, provincial,
                or regional booking systems.
              </p>

              <div>
                <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-foreground">
                  <MapPin className="h-3.5 w-3.5 text-brand" />
                  Jump to a territory
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_JUMP_REGIONS.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleRegionActivate(item.id)}
                      className="rounded-full border bg-card px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:border-brand hover:bg-secondary"
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
