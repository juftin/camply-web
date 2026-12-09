import { useEffect, useMemo, useRef, useState } from "react";
import { ExternalLink, MapPin } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ProviderLogo } from "@/components/ProviderLogo";
import {
  ProviderCoverageMap,
  type ProviderCoveragePayload,
} from "@/components/ProviderCoverageMap";
import { SearchBar } from "@/components/SearchBar.tsx";
import { PROVIDERS_CATALOG } from "@/data/providersCatalog";
import { cn } from "@/lib/utils";

const ALL_PROVIDER_IDS = PROVIDERS_CATALOG.map((p) => p.providerId);

export function Providers() {
  const [mapExpanded, setMapExpanded] = useState(false);
  const [coverage, setCoverage] = useState<ProviderCoveragePayload | null>(
    null,
  );
  const [loadingCoverage, setLoadingCoverage] = useState(true);
  const [activeProviderIds, setActiveProviderIds] = useState<Set<number>>(
    () => new Set(ALL_PROVIDER_IDS),
  );
  const [soloProviderId, setSoloProviderId] = useState<number | null>(null);
  const mapSectionRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    const url = `${import.meta.env.BASE_URL}data/provider-coverage.json`;
    fetch(url)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: ProviderCoveragePayload | null) => {
        if (!cancelled && data && Array.isArray(data.points)) {
          setCoverage(data);
        }
      })
      .catch(() => {
        // Gracefully keep static catalog metadata if coverage file is unavailable.
      })
      .finally(() => {
        if (!cancelled) setLoadingCoverage(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const featuredProviders = useMemo(
    () => PROVIDERS_CATALOG.filter((p) => p.popular),
    [],
  );

  const handleToggleProvider = (providerId: number) => {
    setSoloProviderId(null);
    setActiveProviderIds((prev) => {
      const next = new Set(prev);
      if (next.has(providerId)) {
        if (next.size > 1) next.delete(providerId);
      } else {
        next.add(providerId);
      }
      return next;
    });
  };

  const handleSetProviders = (
    providerIds: number[],
    soloId: number | null = null,
  ) => {
    setActiveProviderIds(new Set(providerIds));
    setSoloProviderId(soloId);
  };

  const handleShowOnMap = (providerId: number) => {
    if (soloProviderId === providerId && mapExpanded) {
      setSoloProviderId(null);
      setActiveProviderIds(new Set(ALL_PROVIDER_IDS));
      return;
    }
    setMapExpanded(true);
    setSoloProviderId(providerId);
    setActiveProviderIds(new Set([providerId]));
    if (typeof mapSectionRef.current?.scrollIntoView === "function") {
      mapSectionRef.current.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }
  };

  const getCampgroundCount = (
    providerId: number,
    fallback?: number,
  ): { count: number; exact: boolean } | null => {
    const live = coverage?.providers[String(providerId)]?.count;
    if (typeof live === "number" && live > 0) {
      return { count: live, exact: true };
    }
    if (typeof fallback === "number") {
      return { count: fallback, exact: false };
    }
    return null;
  };

  return (
    <div className="container mx-auto py-12 px-4 max-w-6xl">
      <div className="mb-8 text-center">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
          Supported <span className="text-brand-heading">Providers</span>
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-lg leading-snug text-muted-foreground">
          camply monitors availability across major booking platforms and
          recreation systems. Find campsites from thousands of campgrounds
          across the world.
        </p>
      </div>

      <div className="mb-10">
        <SearchBar
          placeholder="Search campgrounds..."
          className="max-w-3xl mx-auto"
        />
      </div>

      <div ref={mapSectionRef}>
        <ProviderCoverageMap
          expanded={mapExpanded}
          onExpandedChange={setMapExpanded}
          coverage={coverage}
          loading={loadingCoverage}
          activeProviderIds={activeProviderIds}
          soloProviderId={soloProviderId}
          onToggleProvider={handleToggleProvider}
          onSetProviders={handleSetProviders}
        />
      </div>

      <section className="mb-16">
        <h2 className="text-3xl font-bold text-center mb-4">
          Featured providers
        </h2>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 mb-12">
          {featuredProviders.map((provider) => {
            const countInfo = getCampgroundCount(
              provider.providerId,
              provider.campgroundCount,
            );
            const isSolo = soloProviderId === provider.providerId;
            return (
              <Card
                key={provider.name}
                className={cn(
                  "flex flex-col transition-shadow",
                  isSolo && "ring-2 ring-brand",
                )}
              >
                <CardHeader>
                  <CardTitle className="flex items-center justify-between max-sm:flex-wrap max-sm:gap-2">
                    {provider.name}
                    <a
                      href={provider.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </CardTitle>
                  <CardDescription>{provider.description}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col">
                  <div className="space-y-4">
                    <div>
                      <h4 className="font-semibold text-sm mb-2">Coverage:</h4>
                      <div className="flex flex-wrap gap-1">
                        {provider.coverage.map((area) => (
                          <span
                            key={area}
                            className="bg-secondary text-secondary-foreground px-2 py-1 rounded-md text-xs"
                          >
                            {area}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h4 className="font-semibold text-sm mb-2">Features:</h4>
                      <ul className="text-sm text-muted-foreground space-y-1">
                        {provider.features.slice(0, 3).map((feature) => (
                          <li key={feature} className="flex items-center gap-2">
                            <div className="w-1 h-1 bg-brand rounded-full"></div>
                            {feature}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>

                  <div className="mt-auto flex items-end justify-between gap-3 pt-4">
                    <div className="space-y-1">
                      {countInfo && (
                        <div className="text-sm">
                          <span className="font-semibold">
                            {countInfo.count.toLocaleString()}
                            {countInfo.exact ? "" : "+"}
                          </span>
                          <span className="text-muted-foreground">
                            {" "}
                            campgrounds
                          </span>
                        </div>
                      )}
                      <button
                        type="button"
                        onClick={() => handleShowOnMap(provider.providerId)}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium transition-colors",
                          isSolo
                            ? "bg-brand text-brand-foreground"
                            : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                        )}
                      >
                        <MapPin className="h-3 w-3" />
                        {isSolo ? "Shown on map" : "Show on map"}
                      </button>
                    </div>
                    <ProviderLogo name={provider.name} logo={provider.logo} />
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      {/* All Providers */}
      <section>
        <h2 className="text-3xl font-bold text-center mb-4">
          All Supported Providers
        </h2>
        <p className="text-muted-foreground text-center mb-12 max-w-2xl mx-auto">
          Complete list of booking platforms and reservation systems that camply
          monitors for availability.
        </p>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {PROVIDERS_CATALOG.map((provider) => {
            const countInfo = getCampgroundCount(
              provider.providerId,
              provider.campgroundCount,
            );
            const isSolo = soloProviderId === provider.providerId;
            return (
              <Card
                key={provider.name}
                className={cn(
                  "flex flex-col transition-shadow",
                  isSolo && "ring-2 ring-brand",
                )}
              >
                <CardHeader>
                  <CardTitle className="flex items-center justify-between max-sm:flex-wrap max-sm:gap-2">
                    {provider.name}
                    <a
                      href={provider.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </CardTitle>
                  <CardDescription>{provider.description}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col">
                  <div>
                    <div className="flex flex-wrap gap-1">
                      {provider.coverage.map((area) => (
                        <span
                          key={area}
                          className="bg-secondary text-secondary-foreground px-2 py-1 rounded-md text-xs"
                        >
                          {area}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="mt-auto flex items-end justify-between gap-3 pt-4">
                    <div className="space-y-1">
                      {countInfo && (
                        <div className="text-sm">
                          <span className="font-semibold">
                            {countInfo.count.toLocaleString()}
                            {countInfo.exact ? "" : "+"}
                          </span>
                          <span className="text-muted-foreground">
                            {" "}
                            campgrounds
                          </span>
                        </div>
                      )}
                      <button
                        type="button"
                        onClick={() => handleShowOnMap(provider.providerId)}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium transition-colors",
                          isSolo
                            ? "bg-brand text-brand-foreground"
                            : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                        )}
                      >
                        <MapPin className="h-3 w-3" />
                        {isSolo ? "Shown on map" : "Show on map"}
                      </button>
                    </div>
                    <ProviderLogo name={provider.name} logo={provider.logo} />
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>
    </div>
  );
}
