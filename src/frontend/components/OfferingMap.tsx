import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { MapComponent } from "@/components/MapComponent";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { listOfferingMapPins, shouldRetryPublicQuery } from "@/lib/api";
import type { MapPin } from "@/lib/maps";
import type { OfferingKind, OfferingMapPin } from "@/lib/structs";

export const OfferingMap = ({
  kind,
  query,
  reservable,
  selected,
  onSelect,
}: {
  kind: OfferingKind;
  query: string;
  reservable: boolean;
  selected?: Pick<OfferingMapPin, "latitude" | "longitude">;
  onSelect: (pin: OfferingMapPin) => void;
}) => {
  const locations = useQuery({
    queryKey: ["offering-map", kind, query, reservable],
    queryFn: ({ signal }) =>
      listOfferingMapPins(kind, query, reservable, signal),
    retry: shouldRetryPublicQuery,
  });
  const pins = useMemo<MapPin[]>(
    () =>
      (locations.data ?? []).map((pin) => ({
        id: `${pin.latitude},${pin.longitude}`,
        lat: pin.latitude,
        lng: pin.longitude,
        label:
          pin.count === 1 ? pin.name : `${pin.name} and ${pin.count - 1} more`,
        count: pin.count > 1 ? pin.count : undefined,
        description:
          pin.area_count === pin.count
            ? "Recreation area location"
            : pin.area_count > 0
              ? "Includes recreation area locations"
              : undefined,
        onSelect: () => onSelect(pin),
      })),
    [locations.data, onSelect],
  );

  if (locations.isPending) {
    return <Skeleton role="status" aria-label="Loading map" className="h-96" />;
  }
  if (locations.isError) {
    return (
      <div
        role="alert"
        className="flex flex-wrap items-center gap-3 rounded-lg border bg-card p-4"
      >
        <p>Map locations could not load.</p>
        <Button variant="outline" onClick={() => void locations.refetch()}>
          Retry map
        </Button>
      </div>
    );
  }
  if (!pins.length) {
    return (
      <p
        role="status"
        className="rounded-lg border bg-card p-4 text-muted-foreground"
      >
        No map locations found for these listings.
      </p>
    );
  }

  const selectedPin = pins.find(
    (pin) => pin.lat === selected?.latitude && pin.lng === selected.longitude,
  );
  return (
    <>
      <MapComponent pins={pins} className="h-96 rounded-lg border" />
      {selectedPin?.description && (
        <p className="mt-2 text-sm text-muted-foreground">
          {selectedPin.description}
        </p>
      )}
    </>
  );
};
