import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { OfferingWatchForm } from "@/components/OfferingWatchForm";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { listOfferings } from "@/lib/api";
import type { OfferingKind, ScanDetailResponse } from "@/lib/structs";
import { formatDate } from "@/lib/utils";

const statusText = {
  pending: "Waiting for the first availability check.",
  success: "No openings match your dates and party size.",
  failed:
    "The last check failed. Any results shown are from the last successful check.",
  paused: "This scan is paused.",
  retired:
    "This offering is unavailable for monitoring. Edit your scan to choose another offering.",
};

export const OfferingScanDetail = ({
  scan,
  kind,
}: {
  scan: ScanDetailResponse;
  kind: OfferingKind;
}) => {
  const [editing, setEditing] = useState(false);
  const [replacement, setReplacement] = useState("");
  const [offeringQuery, setOfferingQuery] = useState("");
  const retired = scan.check_status === "retired";
  const {
    data: offerings,
    isPending,
    isError,
  } = useQuery({
    queryKey: ["offering-edit", kind, offeringQuery],
    queryFn: () =>
      listOfferings(kind, offeringQuery, 0, {
        monitorable: true,
        reservable: false,
      }),
    enabled: editing,
  });
  const current = offerings?.find(
    (item) => item.offering_id === (replacement || scan.offering_id),
  );
  const choice =
    current ??
    (!retired && !replacement && scan.offering_id
      ? {
          offering_id: scan.offering_id,
          kind,
          party_limit: null,
        }
      : null);
  const openings = scan.openings ?? [];

  return (
    <section className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">
            {scan.destination_name}
          </h1>
          <p className="mt-1 text-muted-foreground">
            {kind === "wilderness_permit"
              ? "Wilderness permit"
              : "Scheduled tour"}{" "}
            · Recreation.gov
          </p>
          <p className="mt-2 text-sm tabular-nums">
            {formatDate(scan.start_date)}–{formatDate(scan.end_date)} · Party of{" "}
            {scan.party_size}
          </p>
        </div>
        <Button
          variant="outline"
          className="min-h-11"
          onClick={() => setEditing(!editing)}
        >
          {editing ? "Cancel editing" : "Edit scan"}
        </Button>
      </header>
      {editing && (
        <div className="space-y-4 rounded-lg border bg-card p-4">
          <div className="space-y-1.5">
            <Label htmlFor="replacement-offering-query">
              Find a replacement
            </Label>
            <Input
              id="replacement-offering-query"
              type="search"
              value={offeringQuery}
              onChange={(event) => {
                setReplacement("");
                setOfferingQuery(event.target.value);
              }}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="replacement-offering">Offering</Label>
            <select
              id="replacement-offering"
              value={replacement}
              onChange={(event) => setReplacement(event.target.value)}
              className="block min-h-11 w-full rounded-md border bg-background px-3 text-base"
            >
              <option value="">
                {retired ? "Choose an offering" : "Keep the current offering"}
              </option>
              {offerings?.map((item) => (
                <option key={item.offering_id} value={item.offering_id}>
                  {item.name}
                </option>
              ))}
            </select>
            {isPending && (
              <p role="status" className="text-sm text-muted-foreground">
                Loading offerings…
              </p>
            )}
            {isError && (
              <p role="alert" className="text-sm text-destructive">
                Could not load replacement offerings.
              </p>
            )}
          </div>
          {choice && (
            <OfferingWatchForm
              key={choice.offering_id}
              offering={choice}
              scan={scan}
              onSaved={() => {
                setReplacement("");
                setOfferingQuery("");
                setEditing(false);
              }}
            />
          )}
        </div>
      )}
      <section id="results" aria-labelledby="offer-results-heading">
        <h2 id="offer-results-heading" className="mb-3 text-xl font-semibold">
          {kind === "wilderness_permit" ? "Entry dates" : "Departures"}
        </h2>
        {scan.check_status &&
          (scan.check_status !== "success" || !openings.length) && (
            <p
              role="status"
              className="mb-3 rounded-lg border bg-card p-3 text-muted-foreground"
            >
              {statusText[scan.check_status]}
            </p>
          )}
        {scan.last_checked_at && (
          <p className="mb-3 text-sm text-muted-foreground">
            Last successful check{" "}
            {new Date(scan.last_checked_at).toLocaleString()}
          </p>
        )}
        {openings.length > 0 && (
          <ul className="divide-y rounded-lg border bg-card">
            {openings.map((opening) => (
              <li
                key={opening.opening_id}
                className="flex flex-wrap items-center justify-between gap-3 p-4"
              >
                <div>
                  <p className="font-semibold tabular-nums">
                    {opening.starts_at
                      ? new Date(opening.starts_at).toLocaleString(undefined, {
                          timeZone: opening.timezone,
                          month: "short",
                          day: "numeric",
                          hour: "numeric",
                          minute: "2-digit",
                          timeZoneName: "short",
                        })
                      : formatDate(opening.local_date)}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {opening.remaining}{" "}
                    {opening.unit === "people"
                      ? opening.remaining === 1
                        ? "place"
                        : "places"
                      : opening.remaining === 1
                        ? "ticket"
                        : "tickets"}{" "}
                    {opening.is_stale ? "at last check" : "available"}
                  </p>
                </div>
                <Button variant="outline" className="min-h-11" asChild>
                  <a
                    href={opening.booking_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Book on Recreation.gov{" "}
                    <ExternalLink aria-hidden="true" className="size-4" />
                  </a>
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  );
};
