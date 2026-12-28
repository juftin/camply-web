import { Fragment, useEffect, useId, useMemo, useRef, useState } from "react";
import {
  Map as LibreMap,
  NavigationControl,
  Popup,
  type ExpressionSpecification,
  type GeoJSONSource,
  type MapLayerMouseEvent,
  type StyleSpecification,
  setWorkerUrl,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { ChevronDown, ChevronUp, Info, Map as MapIcon } from "lucide-react";
import {
  PROVIDERS_CATALOG,
  PROVIDER_BY_ID,
  type ProviderScope,
} from "@/data/providersCatalog";
import {
  basemapConfig,
  fitLocations,
  initialMapAttributions,
  NORTH_AMERICA_CENTER,
  OPENFREEMAP_MINIMUM_ATTRIBUTIONS,
  viewportBounds,
  type GeoBounds,
  type MapAttributionItem,
} from "@/lib/maps";
import { cn } from "@/lib/utils";

setWorkerUrl(workerUrl);

/** Compact tuple exported by `scripts/export_provider_coverage.py`: [lng, lat, providerId, name]. */
export type CoveragePointTuple = [number, number, number, string];

export interface ProviderCoveragePayload {
  generatedAt: string;
  providers: Record<string, { name: string; count: number }>;
  points: CoveragePointTuple[];
}

export type CoverageDisplayMode = "hybrid" | "dots" | "heatmap";

interface CameraPreset {
  id: string;
  label: string;
  center: [number, number];
  zoom: number;
}

const MOBILE_BREAKPOINT_PX = 640;

const CAMERA_PRESETS: readonly CameraPreset[] = [
  { id: "na", label: "North America", center: NORTH_AMERICA_CENTER, zoom: 2.8 },
  { id: "west", label: "West Coast", center: [-120.5, 41.5], zoom: 4.8 },
  { id: "lakes", label: "Great Lakes", center: [-84.5, 44.5], zoom: 5.2 },
  { id: "east", label: "East Coast", center: [-79.5, 34.5], zoom: 4.8 },
  { id: "canada", label: "Canada", center: [-96, 54], zoom: 3.1 },
  { id: "nt", label: "Northern Territory", center: [133.5, -19.5], zoom: 4.7 },
];

function presetZoomForViewport(preset: CameraPreset): number {
  const isMobile =
    typeof window !== "undefined" && window.innerWidth < MOBILE_BREAKPOINT_PX;
  return isMobile ? Math.max(1.5, preset.zoom - 1) : preset.zoom;
}

const SOURCE_ID = "camply-provider-coverage";
const HEATMAP_LAYER_ID = "camply-coverage-heatmap";
const DOTS_LAYER_ID = "camply-coverage-dots";

interface ProviderCoverageMapProps {
  expanded: boolean;
  onExpandedChange: (expanded: boolean) => void;
  coverage: ProviderCoveragePayload | null;
  loading: boolean;
  activeProviderIds: ReadonlySet<number>;
  soloProviderId: number | null;
  onToggleProvider: (providerId: number) => void;
  onSetProviders: (providerIds: number[], soloId?: number | null) => void;
}

function buildProviderColorExpression(): ExpressionSpecification {
  const expr: unknown[] = ["match", ["get", "providerId"]];
  for (const p of PROVIDERS_CATALOG) {
    expr.push(p.providerId, p.color);
  }
  expr.push("#e98f23");
  return expr as ExpressionSpecification;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function isPointInBounds(lng: number, lat: number, bounds: GeoBounds): boolean {
  if (lat < bounds.south || lat > bounds.north) return false;
  if (bounds.west <= bounds.east) {
    return lng >= bounds.west && lng <= bounds.east;
  }
  // Viewport crosses the antimeridian
  return lng >= bounds.west || lng <= bounds.east;
}

export function ProviderCoverageMap({
  expanded,
  onExpandedChange,
  coverage,
  loading,
  activeProviderIds,
  soloProviderId,
  onToggleProvider,
  onSetProviders,
}: ProviderCoverageMapProps) {
  const attributionId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const attributionRef = useRef<HTMLDivElement>(null);
  const attributionButtonRef = useRef<HTMLButtonElement>(null);
  const mapRef = useRef<LibreMap | null>(null);
  const popupRef = useRef<Popup | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState(false);
  const [attributions, setAttributions] = useState<MapAttributionItem[]>([]);
  const [attributionOpen, setAttributionOpen] = useState(false);
  const [displayMode, setDisplayMode] = useState<CoverageDisplayMode>("hybrid");
  const [activePreset, setActivePreset] = useState<string>("na");
  const [viewBounds, setViewBounds] = useState<GeoBounds | null>(null);

  const filteredPoints = useMemo(() => {
    if (!coverage) return [];
    return coverage.points.filter((pt) => activeProviderIds.has(pt[2]));
  }, [coverage, activeProviderIds]);

  const inViewCountsByProvider = useMemo(() => {
    if (!coverage || !viewBounds) return null;
    const counts = new Map<number, number>();
    for (const [lng, lat, providerId] of coverage.points) {
      if (isPointInBounds(lng, lat, viewBounds)) {
        counts.set(providerId, (counts.get(providerId) ?? 0) + 1);
      }
    }
    return counts;
  }, [coverage, viewBounds]);

  const visibleLegendProviders = useMemo(() => {
    if (!inViewCountsByProvider) return PROVIDERS_CATALOG;
    return PROVIDERS_CATALOG.filter(
      (provider) =>
        (inViewCountsByProvider.get(provider.providerId) ?? 0) > 0 ||
        soloProviderId === provider.providerId,
    );
  }, [inViewCountsByProvider, soloProviderId]);

  const visibleActiveCount = useMemo(() => {
    if (!inViewCountsByProvider) return filteredPoints.length;
    let total = 0;
    for (const [providerId, count] of inViewCountsByProvider) {
      if (activeProviderIds.has(providerId)) total += count;
    }
    return total;
  }, [inViewCountsByProvider, filteredPoints.length, activeProviderIds]);

  const visibleActiveProviderCount = useMemo(() => {
    if (!inViewCountsByProvider) return activeProviderIds.size;
    return visibleLegendProviders.filter((p) =>
      activeProviderIds.has(p.providerId),
    ).length;
  }, [inViewCountsByProvider, visibleLegendProviders, activeProviderIds]);

  const geojson = useMemo(
    () => ({
      type: "FeatureCollection" as const,
      features: filteredPoints.map(([lng, lat, providerId, name]) => ({
        type: "Feature" as const,
        geometry: {
          type: "Point" as const,
          coordinates: [lng, lat] as [number, number],
        },
        properties: { providerId, name },
      })),
    }),
    [filteredPoints],
  );

  // Initialize MapLibre only while expanded
  useEffect(() => {
    if (!expanded) return;
    const el = containerRef.current;
    if (!el) return;

    setMapError(false);
    setAttributionOpen(false);

    let style: string | StyleSpecification;
    let initialCredits: MapAttributionItem[] = [
      ...OPENFREEMAP_MINIMUM_ATTRIBUTIONS,
    ];
    try {
      const cfg = basemapConfig();
      initialCredits = initialMapAttributions(cfg);
      style =
        cfg.kind === "style"
          ? cfg.styleUrl
          : {
              version: 8,
              sources: {
                raster: {
                  type: "raster",
                  tiles: [cfg.url],
                  tileSize: 256,
                  maxzoom: cfg.maxNativeZoom,
                  attribution: cfg.text,
                },
              },
              layers: [{ id: "raster", type: "raster", source: "raster" }],
            };
    } catch {
      style = "https://tiles.openfreemap.org/styles/liberty";
    }
    setAttributions(initialCredits);

    const defaultPreset = CAMERA_PRESETS[0];
    let map: LibreMap;
    try {
      map = new LibreMap({
        container: el,
        style,
        center: defaultPreset.center,
        zoom: presetZoomForViewport(defaultPreset),
        minZoom: 1.5,
        maxZoom: 14,
        attributionControl: false,
      });
    } catch {
      setMapError(true);
      return;
    }

    mapRef.current = map;
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");

    const handleLoad = () => {
      if (!map.getSource(SOURCE_ID)) {
        map.addSource(SOURCE_ID, {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }

      if (!map.getLayer(HEATMAP_LAYER_ID)) {
        map.addLayer({
          id: HEATMAP_LAYER_ID,
          type: "heatmap",
          source: SOURCE_ID,
          paint: {
            "heatmap-weight": 1,
            "heatmap-intensity": [
              "interpolate",
              ["linear"],
              ["zoom"],
              2,
              0.65,
              7,
              1.6,
            ],
            "heatmap-color": [
              "interpolate",
              ["linear"],
              ["heatmap-density"],
              0,
              "rgba(31, 106, 92, 0)",
              0.15,
              "rgba(31, 106, 92, 0.45)",
              0.4,
              "rgba(45, 155, 125, 0.72)",
              0.68,
              "rgba(233, 143, 35, 0.85)",
              1,
              "rgba(220, 62, 38, 0.92)",
            ],
            "heatmap-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              2,
              14,
              5,
              22,
              8,
              28,
            ],
            "heatmap-opacity": [
              "interpolate",
              ["linear"],
              ["zoom"],
              5,
              0.85,
              8,
              0,
            ],
          },
        });
      }

      if (!map.getLayer(DOTS_LAYER_ID)) {
        map.addLayer({
          id: DOTS_LAYER_ID,
          type: "circle",
          source: SOURCE_ID,
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              2,
              2.5,
              6,
              4.5,
              10,
              7,
            ],
            "circle-color": buildProviderColorExpression(),
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": [
              "interpolate",
              ["linear"],
              ["zoom"],
              3,
              0.5,
              8,
              1.4,
            ],
            "circle-opacity": [
              "interpolate",
              ["linear"],
              ["zoom"],
              4.5,
              0,
              6.5,
              0.92,
            ],
          },
        });
      }

      map.on("mouseenter", DOTS_LAYER_ID, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", DOTS_LAYER_ID, () => {
        map.getCanvas().style.cursor = "";
      });
      map.on("click", DOTS_LAYER_ID, (event: MapLayerMouseEvent) => {
        const feature = event.features?.[0];
        if (!feature || feature.geometry.type !== "Point") return;
        const coords = feature.geometry.coordinates as [number, number];
        const providerId = Number(feature.properties?.providerId);
        const cgName = String(feature.properties?.name ?? "Campground");
        const provider = PROVIDER_BY_ID.get(providerId);
        const color = provider?.color ?? "#e98f23";
        const providerName = provider?.name ?? "Provider";
        const searchHref = `/search?q=${encodeURIComponent(cgName)}`;

        popupRef.current?.remove();
        const html = `
          <div style="min-width:160px;max-width:240px;">
            <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">
              <span style="width:8px;height:8px;border-radius:9999px;background:${color};display:inline-block;flex-shrink:0;"></span>
              <span style="font-size:11px;font-weight:600;opacity:0.8;">${escapeHtml(providerName)}</span>
            </div>
            <div style="font-weight:700;font-size:13px;line-height:1.25;">${escapeHtml(cgName)}</div>
            <div style="margin-top:8px;display:flex;gap:10px;font-size:12px;">
              <a href="${searchHref}" style="color:#e98f23;font-weight:600;text-decoration:underline;">Search</a>
              ${
                provider
                  ? `<a href="${escapeHtml(provider.website)}" target="_blank" rel="noopener noreferrer" style="opacity:0.75;text-decoration:underline;">Website</a>`
                  : ""
              }
            </div>
          </div>
        `;
        popupRef.current = new Popup({ offset: 10, maxWidth: "260px" })
          .setLngLat(coords)
          .setHTML(html)
          .addTo(map);
      });

      const syncBounds = () => {
        const b = map.getBounds();
        setViewBounds(
          viewportBounds(b.getWest(), b.getSouth(), b.getEast(), b.getNorth()),
        );
      };
      syncBounds();
      map.on("moveend", syncBounds);

      setMapReady(true);
    };

    map.on("load", handleLoad);
    return () => {
      popupRef.current?.remove();
      popupRef.current = null;
      map.off("load", handleLoad);
      map.remove();
      mapRef.current = null;
      setMapReady(false);
      setViewBounds(null);
    };
  }, [expanded]);

  // Push GeoJSON updates whenever active providers or coverage change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const source = map.getSource(SOURCE_ID) as GeoJSONSource | undefined;
    source?.setData(geojson);
  }, [geojson, mapReady]);

  // Update layer opacities when switching between Auto / Dots / Heatmap
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    if (map.getLayer(HEATMAP_LAYER_ID)) {
      if (displayMode === "dots") {
        map.setPaintProperty(HEATMAP_LAYER_ID, "heatmap-opacity", 0);
      } else if (displayMode === "heatmap") {
        map.setPaintProperty(HEATMAP_LAYER_ID, "heatmap-opacity", 0.88);
      } else {
        map.setPaintProperty(HEATMAP_LAYER_ID, "heatmap-opacity", [
          "interpolate",
          ["linear"],
          ["zoom"],
          5,
          0.85,
          8,
          0,
        ]);
      }
    }

    if (map.getLayer(DOTS_LAYER_ID)) {
      if (displayMode === "heatmap") {
        map.setPaintProperty(DOTS_LAYER_ID, "circle-opacity", 0);
      } else if (displayMode === "dots") {
        map.setPaintProperty(DOTS_LAYER_ID, "circle-opacity", 0.88);
      } else {
        map.setPaintProperty(DOTS_LAYER_ID, "circle-opacity", [
          "interpolate",
          ["linear"],
          ["zoom"],
          4.5,
          0,
          6.5,
          0.92,
        ]);
      }
    }
  }, [displayMode, mapReady]);

  // Fit bounds when soloing a provider from a card
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || soloProviderId === null || !coverage) return;
    const pts = coverage.points
      .filter((p) => p[2] === soloProviderId)
      .map(([lng, lat]) => ({ lat, lng }));
    const bounds = fitLocations(pts);
    if (!bounds) return;
    setActivePreset("");
    map.fitBounds(
      [
        [bounds.west, bounds.south],
        [bounds.east, bounds.north],
      ],
      { padding: 48, maxZoom: 9, duration: 750 },
    );
  }, [soloProviderId, coverage, mapReady]);

  // Close attribution popover on outside click or Escape
  useEffect(() => {
    if (!attributionOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (
        attributionRef.current &&
        !attributionRef.current.contains(event.target as Node)
      ) {
        setAttributionOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      const focusInside = attributionRef.current?.contains(
        document.activeElement,
      );
      setAttributionOpen(false);
      if (focusInside) attributionButtonRef.current?.focus();
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [attributionOpen]);

  const handleFlyTo = (preset: CameraPreset) => {
    setActivePreset(preset.id);
    mapRef.current?.flyTo({
      center: preset.center,
      zoom: presetZoomForViewport(preset),
      duration: 750,
    });
  };

  const applyScopePreset = (scope: "all" | ProviderScope) => {
    if (scope === "all") {
      onSetProviders(
        PROVIDERS_CATALOG.map((p) => p.providerId),
        null,
      );
      return;
    }
    const matching = PROVIDERS_CATALOG.filter((p) =>
      scope === "federal"
        ? p.scope === "federal" || p.scope === "multi-state"
        : p.scope === scope,
    ).map((p) => p.providerId);
    onSetProviders(matching, null);
  };

  const allSelected = activeProviderIds.size === PROVIDERS_CATALOG.length;

  return (
    <section
      aria-labelledby="coverage-map-heading"
      className="mb-12 rounded-xl border bg-card/90 shadow-xs"
    >
      {/* Collapsible Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 sm:px-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-secondary text-secondary-foreground">
            <MapIcon className="h-4 w-4 text-brand" />
          </div>
          <div>
            <h2
              id="coverage-map-heading"
              className="text-lg font-bold tracking-tight"
            >
              Coverage map
            </h2>
            <p className="text-xs text-muted-foreground">
              {coverage
                ? `${coverage.points.length.toLocaleString()} mapped campgrounds across ${PROVIDERS_CATALOG.length} providers`
                : `Campground coverage across ${PROVIDERS_CATALOG.length} providers`}
            </p>
          </div>
        </div>

        <button
          type="button"
          aria-expanded={expanded}
          aria-controls="coverage-map-panel"
          onClick={() => onExpandedChange(!expanded)}
          className="inline-flex items-center gap-1.5 rounded-lg border bg-background px-3 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-secondary"
        >
          {expanded ? (
            <>
              Hide map
              <ChevronUp className="h-3.5 w-3.5" />
            </>
          ) : (
            <>
              Show map
              <ChevronDown className="h-3.5 w-3.5" />
            </>
          )}
        </button>
      </div>

      {/* Expandable Map & Controls */}
      {expanded && (
        <div id="coverage-map-panel" className="border-t p-4 sm:p-5">
          {/* Mode & Region Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {CAMERA_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => handleFlyTo(preset)}
                  className={cn(
                    "rounded-full border px-2.5 py-1 text-xs font-medium transition-colors",
                    activePreset === preset.id
                      ? "border-brand/60 bg-secondary text-foreground"
                      : "border-border bg-background/60 text-muted-foreground hover:bg-secondary hover:text-foreground",
                  )}
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <div
              role="group"
              aria-label="Map display mode"
              className="flex items-center gap-1"
            >
              {(
                [
                  { id: "hybrid", label: "Heat & dots" },
                  { id: "dots", label: "Dots" },
                  { id: "heatmap", label: "Heatmap" },
                ] as const
              ).map(({ id, label }) => {
                const active = displayMode === id;
                return (
                  <button
                    key={id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setDisplayMode(id)}
                    className={cn(
                      "rounded-full border px-2.5 py-1 text-xs font-medium transition-colors",
                      active
                        ? "border-transparent bg-brand text-brand-foreground"
                        : "border-border bg-background/70 text-muted-foreground hover:bg-secondary hover:text-foreground",
                    )}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* MapLibre Canvas */}
          <div className="relative mt-3 overflow-hidden rounded-lg border bg-muted/40">
            <div
              ref={containerRef}
              data-testid="provider-coverage-map"
              className="h-[360px] w-full sm:h-[440px]"
            />
            {!mapError && attributions.length > 0 && (
              <div
                ref={attributionRef}
                className="absolute bottom-2 right-2 z-10 flex flex-col items-end"
              >
                {attributionOpen && (
                  <div
                    id={attributionId}
                    role="region"
                    aria-label="Map attribution details"
                    className="mb-1.5 flex w-max max-w-[min(18rem,calc(100vw-3rem))] flex-wrap items-center justify-end gap-x-1.5 gap-y-0.5 rounded-md border bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-md"
                  >
                    {attributions.map((item, index) => (
                      <Fragment key={`${item.href ?? ""}|${item.text}`}>
                        {index > 0 && (
                          <span
                            aria-hidden="true"
                            className="text-muted-foreground"
                          >
                            ·
                          </span>
                        )}
                        {item.href ? (
                          <a
                            href={item.href}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="hover:underline underline-offset-2"
                          >
                            {item.text}
                          </a>
                        ) : (
                          <span>{item.text}</span>
                        )}
                      </Fragment>
                    ))}
                  </div>
                )}
                <button
                  ref={attributionButtonRef}
                  type="button"
                  aria-label="Map attribution"
                  aria-expanded={attributionOpen}
                  aria-controls={attributionId}
                  title="Map attribution"
                  onClick={() => setAttributionOpen((open) => !open)}
                  className="inline-flex h-6 w-6 items-center justify-center rounded-full border bg-background/90 text-muted-foreground shadow-sm backdrop-blur-sm transition-colors hover:bg-background hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <Info className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            )}
            {mapError && (
              <div className="absolute inset-0 flex items-center justify-center bg-card/90 p-6 text-center text-sm text-muted-foreground">
                Map requires WebGL.
              </div>
            )}
          </div>

          {/* Provider Toggles */}
          <div className="mt-4 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => applyScopePreset("all")}
                  className={cn(
                    "rounded-md px-2 py-1 font-medium transition-colors",
                    allSelected
                      ? "bg-brand text-brand-foreground"
                      : "bg-secondary text-secondary-foreground hover:bg-secondary/80",
                  )}
                >
                  All ({PROVIDERS_CATALOG.length})
                </button>
                <button
                  type="button"
                  onClick={() => applyScopePreset("federal")}
                  className="rounded-md bg-secondary px-2 py-1 font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
                >
                  Federal
                </button>
                <button
                  type="button"
                  onClick={() => applyScopePreset("state")}
                  className="rounded-md bg-secondary px-2 py-1 font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
                >
                  State &amp; provincial
                </button>
                <button
                  type="button"
                  onClick={() => applyScopePreset("regional")}
                  className="rounded-md bg-secondary px-2 py-1 font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
                >
                  Regional
                </button>
                {!allSelected && (
                  <button
                    type="button"
                    onClick={() => applyScopePreset("all")}
                    className="rounded-md px-2 py-1 font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
                  >
                    Reset
                  </button>
                )}
              </div>

              <div className="text-muted-foreground">
                {loading ? (
                  <span>Loading map data…</span>
                ) : (
                  <span>
                    {visibleActiveCount.toLocaleString()} campgrounds ·{" "}
                    {visibleActiveProviderCount}{" "}
                    {visibleActiveProviderCount === 1
                      ? "provider"
                      : "providers"}
                    {inViewCountsByProvider ? " in view" : ""}
                  </span>
                )}
              </div>
            </div>

            {visibleLegendProviders.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No mapped campgrounds in the current map view.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {visibleLegendProviders.map((provider) => {
                  const active = activeProviderIds.has(provider.providerId);
                  const liveCount = inViewCountsByProvider
                    ? inViewCountsByProvider.get(provider.providerId)
                    : coverage?.providers[String(provider.providerId)]?.count;
                  return (
                    <button
                      key={provider.providerId}
                      type="button"
                      aria-pressed={active}
                      onClick={() => onToggleProvider(provider.providerId)}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-all",
                        active
                          ? "border-border bg-background text-foreground shadow-2xs hover:bg-secondary"
                          : "border-transparent bg-muted/50 text-muted-foreground opacity-55 hover:opacity-85",
                      )}
                    >
                      <span
                        aria-hidden="true"
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{
                          backgroundColor: active
                            ? provider.color
                            : "currentColor",
                        }}
                      />
                      <span>{provider.name}</span>
                      {typeof liveCount === "number" && liveCount > 0 && (
                        <span className="text-[11px] text-muted-foreground">
                          {liveCount.toLocaleString()}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
