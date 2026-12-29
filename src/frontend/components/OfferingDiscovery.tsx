import { useCallback, useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, MapPin, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { OfferingMap } from "@/components/OfferingMap";
import { OfferingWatchForm } from "@/components/OfferingWatchForm";
import { ReservableFilter } from "@/components/ReservableFilter";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { listOfferings } from "@/lib/api";
import { hasMappableCoordinates } from "@/lib/maps";
import type { OfferingKind, OfferingMapPin } from "@/lib/structs";

const permitTitle = ["Wilderness", "Permits"] as const;
const tourTitle = ["Tickets and", "Tours"] as const;

const resetOfferingResults = (params: URLSearchParams) => {
  params.delete("offering");
  params.delete("offering_page");
  params.delete("offering_lat");
  params.delete("offering_lng");
};

export const InventoryNavigation = ({ active }: { active?: OfferingKind }) => {
  const [params] = useSearchParams();
  const modes = [
    [undefined, "Campgrounds"],
    ["wilderness_permit", permitTitle.join(" ")],
    ["scheduled_tour", tourTitle.join(" ")],
  ] as const;
  return (
    <nav
      aria-label="Discovery inventory"
      className="mb-5 grid max-w-max grid-cols-3 gap-1 sm:flex sm:gap-2"
    >
      {modes.map(([kind, label]) => {
        const next = new URLSearchParams(params);
        resetOfferingResults(next);
        if (kind) next.set("inventory", kind);
        else {
          next.delete("inventory");
          next.delete("offering_map");
        }
        return (
          <Button
            key={label}
            asChild
            variant={kind === active ? "secondary" : "ghost"}
            className="min-h-11 px-2 text-center leading-tight whitespace-normal sm:px-4"
          >
            <Link
              aria-current={kind === active ? "page" : undefined}
              to={{ search: next.toString() }}
            >
              {label}
            </Link>
          </Button>
        );
      })}
    </nav>
  );
};

export const OfferingDiscovery = ({ kind }: { kind: OfferingKind }) => {
  const [params, setParams] = useSearchParams();
  const query = params.get("offering_q") ?? "";
  const reservable = params.get("reservable") !== "false";
  const showMap = params.get("offering_map") === "true";
  const coordinates = {
    latitude: Number(params.get("offering_lat")?.trim() || NaN),
    longitude: Number(params.get("offering_lng")?.trim() || NaN),
  };
  const location =
    showMap && hasMappableCoordinates(coordinates) ? coordinates : undefined;
  const selected = params.get("offering");
  const rawPage = Number(params.get("offering_page") ?? "1");
  const page =
    Number.isSafeInteger(rawPage) && rawPage >= 1 && rawPage <= 1000
      ? rawPage
      : 1;
  const [prefix, highlight] =
    kind === "wilderness_permit" ? permitTitle : tourTitle;
  const title = `${prefix} ${highlight}`;
  const results = useQuery({
    queryKey: ["offerings", kind, query, page, reservable, location],
    queryFn: () =>
      listOfferings(kind, query, (page - 1) * 30, { reservable, ...location }),
  });
  const selectedLocation = useRef<HTMLDivElement>(null);
  const pendingPinFocus = useRef(false);
  useEffect(() => {
    if (!pendingPinFocus.current || !location) return;
    pendingPinFocus.current = false;
    selectedLocation.current?.focus();
  }, [location]);
  const selectPin = useCallback(
    (pin: OfferingMapPin) => {
      pendingPinFocus.current = true;
      setParams((current) => {
        const next = new URLSearchParams(current);
        resetOfferingResults(next);
        next.set("offering_lat", String(pin.latitude));
        next.set("offering_lng", String(pin.longitude));
        return next;
      });
    },
    [setParams],
  );
  return (
    <div className="container mx-auto px-4 py-6 lg:py-8">
      <h1 className="mb-4 text-3xl font-bold tracking-tight lg:text-4xl">
        {prefix} <span className="text-brand-heading">{highlight}</span>
      </h1>
      <InventoryNavigation active={kind} />
      <section className="max-w-3xl space-y-4" aria-label={title}>
        <form
          key={query}
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            const value = new FormData(event.currentTarget).get("query");
            const next = new URLSearchParams(params);
            resetOfferingResults(next);
            next.set("offering_q", String(value ?? "").trim());
            setParams(next);
          }}
        >
          <Input
            className="min-h-12 text-base"
            name="query"
            type="search"
            aria-label={`Search ${title.toLowerCase()}`}
            placeholder="Offering or destination name"
            defaultValue={query}
            maxLength={200}
          />
          <Button type="submit" className="min-h-12 gap-2">
            <Search aria-hidden="true" className="size-4" /> Search
          </Button>
        </form>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <ReservableFilter
            checked={reservable}
            onCheckedChange={(checked) => {
              const next = new URLSearchParams(params);
              resetOfferingResults(next);
              next.delete("page");
              if (checked) next.delete("reservable");
              else next.set("reservable", "false");
              setParams(next);
            }}
          />
          <Button
            variant="outline"
            className="min-h-11 gap-2"
            aria-expanded={showMap}
            aria-controls="offering-discovery-map"
            onClick={() => {
              const next = new URLSearchParams(params);
              if (showMap) {
                next.delete("offering_map");
                if (location) resetOfferingResults(next);
              } else {
                next.set("offering_map", "true");
              }
              setParams(next);
            }}
          >
            <MapPin aria-hidden="true" className="size-4" />
            {showMap ? "Hide map" : "Show map"}
          </Button>
        </div>
        {showMap && (
          <div id="offering-discovery-map">
            <OfferingMap
              kind={kind}
              query={query}
              reservable={reservable}
              selected={location}
              onSelect={selectPin}
            />
          </div>
        )}
        {location && (
          <div
            ref={selectedLocation}
            tabIndex={-1}
            className="flex flex-wrap items-center justify-between gap-2"
          >
            <h2 className="font-semibold">Listings at this map location</h2>
            <Button
              variant="outline"
              className="min-h-11"
              onClick={() => {
                const next = new URLSearchParams(params);
                resetOfferingResults(next);
                setParams(next);
              }}
            >
              Clear map selection
            </Button>
          </div>
        )}
        {results.isPending && (
          <Skeleton
            role="status"
            aria-label="Loading offerings"
            className="h-24 rounded-lg"
          />
        )}
        {results.isError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card p-4"
          >
            <p>Could not load {title.toLowerCase()}.</p>
            <Button variant="outline" onClick={() => void results.refetch()}>
              Try again
            </Button>
          </div>
        )}
        {results.data?.length === 0 && (
          <p
            role="status"
            className="rounded-lg border bg-card p-4 text-muted-foreground"
          >
            {location
              ? "No listings at this map location."
              : query
                ? "No matches. Try a different offering or destination name."
                : reservable
                  ? "No reservable offerings found. Turn off Reservable to see all listings."
                  : "No offerings found."}
          </p>
        )}
        {Boolean(results.data?.length) && (
          <ul className="divide-y rounded-lg border bg-card">
            {results.data?.map((offer) => {
              const canMonitor =
                offer.monitorable !== false || offer.check_dates;
              const isSelected = canMonitor && offer.offering_id === selected;
              const next = new URLSearchParams(params);
              if (isSelected) next.delete("offering");
              else next.set("offering", offer.offering_id);
              return (
                <li key={offer.offering_id} className="space-y-4 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-semibold">{offer.name}</h2>
                      <p className="text-sm text-muted-foreground">
                        {offer.facility_name} · Recreation.gov
                      </p>
                    </div>
                    {canMonitor ? (
                      <Button asChild variant="outline" className="min-h-11">
                        <Link
                          to={{ search: next.toString() }}
                          aria-expanded={isSelected}
                        >
                          {isSelected
                            ? "Cancel setup"
                            : offer.check_dates
                              ? "Check monitoring for dates"
                              : "Monitor availability"}
                        </Link>
                      </Button>
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        Monitoring unavailable
                      </p>
                    )}
                  </div>
                  {isSelected && <OfferingWatchForm offering={offer} />}
                  <a
                    href={offer.booking_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-primary-ink underline underline-offset-4"
                  >
                    {offer.booking_url.startsWith(
                      "https://www.recreation.gov/search?",
                    )
                      ? "Search Recreation.gov"
                      : "View on Recreation.gov"}{" "}
                    <ExternalLink aria-hidden="true" className="size-3.5" />
                  </a>
                </li>
              );
            })}
          </ul>
        )}
        {(page > 1 || results.data?.length === 30) && (
          <div className="flex gap-2">
            {[
              ["Previous", page - 1],
              ["Next", page + 1],
            ].map(([label, target], index) => {
              const next = new URLSearchParams(params);
              next.set("offering_page", String(target));
              next.delete("offering");
              if (index === 0 ? page <= 1 : results.data?.length !== 30)
                return null;
              return (
                <Button key={label} variant="outline" asChild>
                  <Link to={{ search: next.toString() }}>{label}</Link>
                </Button>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
};
