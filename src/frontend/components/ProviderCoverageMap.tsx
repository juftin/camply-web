import { useEffect, useMemo, useRef, useState } from "react";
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
import { Compass, Flame, Globe, Layers, RotateCcw } from "lucide-react";
import {
  PROVIDERS_CATALOG,
  PROVIDER_BY_ID,
  type ProviderScope,
} from "@/data/providersCatalog";
import { basemapConfig, fitLocations } from "@/lib/maps";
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

const CAMERA_PRESETS: readonly CameraPreset[] = [
  { id: "na", label: "North America", center: [-97, 43], zoom: 2.8 },
  { id: "west", label: "West Coast", center: [-120.5, 41.5], zoom: 4.8 },
  { id: "lakes", label: "Great Lakes", center: [-84.5, 44.5], zoom: 5.2 },
  { id: "east", label: "East Coast", center: [-79.5, 34.5], zoom: 4.8 },
  { id: "canada", label: "Canada", center: [-96, 54], zoom: 3.1 },
  { id: "nt", label: "Northern Territory", center: [133.5, -19.5], zoom: 4.7 },
];

const SOURCE_ID = "camply-provider-coverage";
const HEATMAP_LAYER_ID = "camply-coverage-heatmap";
const DOTS_LAYER_ID = "camply-coverage-dots";

interface ProviderCoverageMapProps {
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

export function ProviderCoverageMap({
  coverage,
  loading,
  activeProviderIds,
  soloProviderId,
  onToggleProvider,
  onSetProviders,
}: ProviderCoverageMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LibreMap | null>(null);
  const popupRef = useRef<Popup | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState(false);
  const [displayMode, setDisplayMode] = useState<CoverageDisplayMode>("hybrid");
  const [activePreset, setActivePreset] = useState<string>("na");

  const filteredPoints = useMemo(() => {
    if (!coverage) return [];
    return coverage.points.filter((pt) => activeProviderIds.has(pt[2]));
  }, [coverage, activeProviderIds]);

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

  // Initialize MapLibre once
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    let style: string | StyleSpecification;
    try {
      const cfg = basemapConfig();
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

    let map: LibreMap;
    try {
      map = new LibreMap({
        container: el,
        style,
        center: [-97, 43],
        zoom: 2.8,
        minZoom: 1.5,
        maxZoom: 14,
        attributionControl: { compact: true },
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
        const providerName = provider?.name ?? "camply provider";
        const searchHref = `/search?q=${encodeURIComponent(cgName)}`;

        popupRef.current?.remove();
        const html = `
          <div style="min-width:170px;max-width:240px;">
            <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">
              <span style="width:8px;height:8px;border-radius:9999px;background:${color};display:inline-block;flex-shrink:0;"></span>
              <span style="font-size:11px;font-weight:600;opacity:0.8;">${escapeHtml(providerName)}</span>
            </div>
            <div style="font-weight:700;font-size:13px;line-height:1.25;">${escapeHtml(cgName)}</div>
            <div style="margin-top:8px;display:flex;gap:10px;font-size:12px;">
              <a href="${searchHref}" style="color:#e98f23;font-weight:600;text-decoration:underline;">Search in camply</a>
              ${
                provider
                  ? `<a href="${escapeHtml(provider.website)}" target="_blank" rel="noopener noreferrer" style="opacity:0.75;text-decoration:underline;">Booking site</a>`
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
    };
  }, []);

  // Push GeoJSON updates whenever active providers or coverage change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const source = map.getSource(SOURCE_ID) as GeoJSONSource | undefined;
    source?.setData(geojson);
  }, [geojson, mapReady]);

  // Update layer opacities when switching between Heat + Dots / Dots / Heatmap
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

  // Fly to fit campgrounds when soloing a specific provider from a card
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

  const handleFlyTo = (preset: CameraPreset) => {
    setActivePreset(preset.id);
    mapRef.current?.flyTo({
      center: preset.center,
      zoom: preset.zoom,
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
      className="mb-14 rounded-2xl border bg-card/90 p-5 shadow-xs sm:p-6"
    >
      {/* Header + Display Mode Switcher */}
      <div className="flex flex-col gap-4 border-b pb-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="mb-1.5 inline-flex items-center gap-1.5 rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
            <Flame className="h-3.5 w-3.5 text-brand" />
            Interactive Coverage Heatmap
          </div>
          <h2
            id="coverage-map-heading"
            className="text-2xl font-bold tracking-tight sm:text-3xl"
          >
            Explore Campground Coverage
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            Zoom in to watch the heatmap dissolve into color-coded provider
            campgrounds, click any dot to inspect it, or toggle providers below
            to see how territories overlap.
          </p>
        </div>

        <div
          role="group"
          aria-label="Map display mode"
          className="flex flex-wrap items-center gap-1.5"
        >
          {(
            [
              { id: "hybrid", label: "Heat + Dots", icon: Flame },
              { id: "dots", label: "Provider Dots", icon: Layers },
              { id: "heatmap", label: "Heatmap Only", icon: Globe },
            ] as const
          ).map(({ id, label, icon: Icon }) => {
            const active = displayMode === id;
            return (
              <button
                key={id}
                type="button"
                aria-pressed={active}
                onClick={() => setDisplayMode(id)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors",
                  active
                    ? "border-transparent bg-brand text-brand-foreground shadow-xs"
                    : "border-border bg-background/70 text-muted-foreground hover:bg-secondary hover:text-foreground",
                )}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Camera Quick-Fly Bar + Live Point Counter */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
            <Compass className="h-3.5 w-3.5" />
            Fly to:
          </span>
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

        <div className="text-xs text-muted-foreground">
          {loading ? (
            <span>Loading campground coordinates…</span>
          ) : (
            <span>
              Showing{" "}
              <strong className="font-semibold text-foreground">
                {filteredPoints.length.toLocaleString()}
              </strong>{" "}
              campgrounds across{" "}
              <strong className="font-semibold text-foreground">
                {activeProviderIds.size}
              </strong>{" "}
              {activeProviderIds.size === 1 ? "provider" : "providers"}
            </span>
          )}
        </div>
      </div>

      {/* MapLibre Canvas */}
      <div className="relative mt-3 overflow-hidden rounded-xl border bg-muted/40">
        <div
          ref={containerRef}
          data-testid="provider-coverage-map"
          className="h-[380px] w-full sm:h-[460px]"
        />
        {mapError && (
          <div className="absolute inset-0 flex items-center justify-center bg-card/90 p-6 text-center text-sm text-muted-foreground">
            Interactive map preview requires WebGL in your browser. Use the
            provider filters below to explore coverage.
          </div>
        )}
      </div>

      {/* Interactive Provider Overlap Toggles */}
      <div className="mt-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-semibold text-foreground">
              Toggle providers:
            </span>
            <button
              type="button"
              onClick={() => applyScopePreset("all")}
              className={cn(
                "rounded-md px-2 py-1 text-xs font-medium transition-colors",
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
              className="rounded-md bg-secondary px-2 py-1 text-xs font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
            >
              Federal &amp; US
            </button>
            <button
              type="button"
              onClick={() => applyScopePreset("state")}
              className="rounded-md bg-secondary px-2 py-1 text-xs font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
            >
              State &amp; Provincial
            </button>
            <button
              type="button"
              onClick={() => applyScopePreset("regional")}
              className="rounded-md bg-secondary px-2 py-1 text-xs font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
            >
              Regional &amp; Local
            </button>
          </div>

          {!allSelected && (
            <button
              type="button"
              onClick={() => applyScopePreset("all")}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset all
            </button>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5">
          {PROVIDERS_CATALOG.map((provider) => {
            const active = activeProviderIds.has(provider.providerId);
            const liveCount =
              coverage?.providers[String(provider.providerId)]?.count;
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
                    backgroundColor: active ? provider.color : "currentColor",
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
      </div>
    </section>
  );
}
