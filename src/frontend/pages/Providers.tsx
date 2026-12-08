import { useMemo, useRef, useState } from "react";
import { ExternalLink, MapPin, RotateCcw } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { SearchBar } from "@/components/SearchBar.tsx";
import { ProviderTerritoryMap } from "@/components/ProviderTerritoryMap";
import {
  PROVIDERS_CATALOG,
  getProvidersForRegion,
  type ProviderCatalogEntry,
} from "@/data/providersCatalog";
import { TERRITORY_REGIONS } from "@/data/territoryMapPaths";
import { cn } from "@/lib/utils";

function ProviderLogo({ provider }: { provider: ProviderCatalogEntry }) {
  if (provider.logoKind === "wordmark") {
    return (
      <div className="mb-2 flex h-11 items-center">
        <img
          src={provider.logo}
          alt={`${provider.name} logo`}
          width={185}
          height={24}
          className="max-h-10 max-w-full rounded bg-white p-2 object-contain box-content"
        />
      </div>
    );
  }

  return (
    <div className="mb-2 flex h-11 items-center">
      <img
        src={provider.logo}
        alt={`${provider.name} logo`}
        width={44}
        height={44}
        className="h-11 w-11 rounded-xl shadow-xs"
      />
    </div>
  );
}

export function Providers() {
  const [selectedRegionId, setSelectedRegionId] = useState<string | null>(null);
  const [selectedProviderId, setSelectedProviderId] = useState<string | null>(
    null,
  );
  const mapSectionRef = useRef<HTMLDivElement>(null);

  const selectedRegion = useMemo(
    () =>
      selectedRegionId
        ? (TERRITORY_REGIONS.find((r) => r.id === selectedRegionId) ?? null)
        : null,
    [selectedRegionId],
  );

  const featuredProviders = useMemo(
    () => PROVIDERS_CATALOG.filter((p) => p.popular),
    [],
  );

  const visibleProviders = useMemo(() => {
    if (!selectedRegion) return PROVIDERS_CATALOG;
    return getProvidersForRegion(selectedRegion.id, selectedRegion.country);
  }, [selectedRegion]);

  const handleShowOnMap = (providerId: string) => {
    setSelectedRegionId(null);
    setSelectedProviderId((curr) => (curr === providerId ? null : providerId));
    if (typeof mapSectionRef.current?.scrollIntoView === "function") {
      mapSectionRef.current.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }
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
        <ProviderTerritoryMap
          selectedRegionId={selectedRegionId}
          selectedProviderId={selectedProviderId}
          onSelectRegion={setSelectedRegionId}
          onSelectProvider={setSelectedProviderId}
        />
      </div>

      <section className="mb-16">
        <h2 className="text-3xl font-bold text-center mb-4">
          Featured providers
        </h2>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 mb-12">
          {featuredProviders.map((provider) => {
            const isHighlighted = selectedProviderId === provider.id;
            return (
              <Card
                key={provider.id}
                className={cn(
                  "flex flex-col transition-shadow",
                  isHighlighted && "ring-2 ring-brand",
                )}
              >
                <CardHeader>
                  <ProviderLogo provider={provider} />
                  <CardTitle className="flex items-center justify-between max-sm:flex-wrap max-sm:gap-2">
                    {provider.name}
                    <a
                      href={provider.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`Visit ${provider.name}`}
                      className="text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </CardTitle>
                  <CardDescription>{provider.description}</CardDescription>
                </CardHeader>
                <CardContent className="mt-auto">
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

                    <div className="flex items-center justify-between gap-2 pt-1">
                      {provider.campgroundCount ? (
                        <div className="text-sm">
                          <span className="font-semibold">
                            {provider.campgroundCount.toLocaleString()}+
                          </span>
                          <span className="text-muted-foreground">
                            {" "}
                            campgrounds
                          </span>
                        </div>
                      ) : (
                        <span />
                      )}
                      <button
                        type="button"
                        onClick={() => handleShowOnMap(provider.id)}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors",
                          isHighlighted
                            ? "bg-brand text-brand-foreground"
                            : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                        )}
                      >
                        <MapPin className="h-3.5 w-3.5" />
                        {isHighlighted ? "Shown on map" : "Show on map"}
                      </button>
                    </div>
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
        <p className="text-muted-foreground text-center mb-8 max-w-2xl mx-auto">
          Complete list of booking platforms and reservation systems that camply
          monitors for availability.
        </p>

        {selectedRegion && (
          <div className="mb-8 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand/40 bg-card px-4 py-3 text-sm">
            <span>
              Showing{" "}
              <strong className="font-semibold">
                {visibleProviders.length}
              </strong>{" "}
              {visibleProviders.length === 1 ? "provider" : "providers"}{" "}
              covering{" "}
              <strong className="font-semibold">{selectedRegion.name}</strong>
            </span>
            <button
              type="button"
              onClick={() => setSelectedRegionId(null)}
              className="inline-flex items-center gap-1.5 rounded-md bg-secondary px-2.5 py-1 text-xs font-medium text-secondary-foreground transition-colors hover:bg-secondary/80"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Show all {PROVIDERS_CATALOG.length} providers
            </button>
          </div>
        )}

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {visibleProviders.map((provider) => {
            const isHighlighted = selectedProviderId === provider.id;
            return (
              <Card
                key={provider.id}
                className={cn(
                  "flex flex-col transition-shadow",
                  isHighlighted && "ring-2 ring-brand",
                )}
              >
                <CardHeader>
                  <ProviderLogo provider={provider} />
                  <CardTitle className="flex items-center justify-between max-sm:flex-wrap max-sm:gap-2">
                    {provider.name}
                    <a
                      href={provider.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`Visit ${provider.name}`}
                      className="text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </CardTitle>
                  <CardDescription>{provider.description}</CardDescription>
                </CardHeader>
                <CardContent className="mt-auto">
                  <div className="space-y-3">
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

                    <div className="flex items-center justify-between gap-2 pt-1">
                      {provider.campgroundCount ? (
                        <div className="text-sm">
                          <span className="font-semibold">
                            {provider.campgroundCount.toLocaleString()}+
                          </span>
                          <span className="text-muted-foreground">
                            {" "}
                            campgrounds
                          </span>
                        </div>
                      ) : (
                        <span />
                      )}
                      <button
                        type="button"
                        onClick={() => handleShowOnMap(provider.id)}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors",
                          isHighlighted
                            ? "bg-brand text-brand-foreground"
                            : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                        )}
                      >
                        <MapPin className="h-3.5 w-3.5" />
                        {isHighlighted ? "Shown on map" : "Show on map"}
                      </button>
                    </div>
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
