import type { ReactNode } from "react";
import {
  Accessibility,
  Calendar,
  Clock,
  ExternalLink,
  Zap,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { FoundCampsites } from "@/components/FoundCampsites";
import { CoverageSummary } from "@/components/found-campsites/CoverageSummary";
import type { ScanDetailResponse } from "@/lib/structs";
import { formatAllowedWeekdays } from "@/lib/weekdays";
import {
  toTitleCase,
  daysBetween,
  formatRelativeTime,
  formatDisplayDate,
} from "@/lib/utils";

interface ScanDetailContentProps {
  scan: ScanDetailResponse;
  campgroundUrl?: string | null;
  editAction?: ReactNode;
  notice?: ReactNode;
  notifiedCampsiteId?: string | null;
  notifiedCampgroundId?: string | null;
  example?: boolean;
  exampleProviderUrl?: string;
}

export const ScanDetailContent = ({
  scan,
  campgroundUrl,
  editAction,
  notice,
  notifiedCampsiteId,
  notifiedCampgroundId,
  example = false,
  exampleProviderUrl,
}: ScanDetailContentProps) => {
  const daysDiff = daysBetween(scan.start_date, scan.end_date);
  const isExpired = !example && scan.status === "expired";
  const isMonitoring = !example && scan.status === "active";
  const lastChecked = scan.last_checked_at
    ? formatRelativeTime(scan.last_checked_at)
    : "Not checked yet";

  return (
    <>
      <header className="mb-6 rounded-lg border bg-card p-5 text-card-foreground shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="break-words text-2xl font-bold sm:text-3xl">
                {toTitleCase(
                  scan.destination_name ||
                    scan.campground_name ||
                    scan.recreation_area_name ||
                    "Unknown Campground",
                )}
              </h1>
              <Badge
                variant={
                  isExpired ? "warning" : isMonitoring ? "success" : "secondary"
                }
              >
                {example
                  ? "Example"
                  : isMonitoring
                    ? "Monitoring"
                    : toTitleCase(scan.status)}
              </Badge>
            </div>

            {scan.recreation_area_name && scan.campground_name && (
              <p className="text-sm text-muted-foreground">
                {toTitleCase(scan.recreation_area_name)}
              </p>
            )}

            {campgroundUrl && (
              <a
                href={campgroundUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center sm:min-h-9 gap-1.5 text-sm font-medium text-primary-ink hover:underline"
              >
                {scan.destination_type === "recreation_area"
                  ? "View recreation area on provider"
                  : "View campground on provider"}
                <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
              </a>
            )}
          </div>

          {editAction && <div className="shrink-0">{editAction}</div>}
        </div>

        {/* Dates, freshness, and saved criteria */}
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t pt-4 text-sm text-muted-foreground">
          <span className="inline-flex items-center gap-1.5 text-foreground">
            <Calendar
              aria-hidden="true"
              className="h-4 w-4 shrink-0 text-muted-foreground"
            />
            {formatDisplayDate(scan.start_date, false)} –{" "}
            {formatDisplayDate(scan.end_date, false)}{" "}
            <span className="text-muted-foreground">
              ({daysDiff} night{daysDiff !== 1 ? "s" : ""})
            </span>
          </span>
          {!example && (
            <>
              <span className="inline-flex items-center gap-1.5">
                <Clock aria-hidden="true" className="h-4 w-4 shrink-0" />
                Last checked: {lastChecked}
              </span>
              <span>Created {formatRelativeTime(scan.created_at)}</span>
            </>
          )}
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <Badge variant="secondary">
            Min {scan.min_stay_length} night
            {scan.min_stay_length !== 1 ? "s" : ""}
          </Badge>
          <Badge variant="secondary">
            {formatAllowedWeekdays(scan.allowed_weekdays)}
          </Badge>
          {scan.require_electric && (
            <Badge variant="secondary" className="gap-1">
              <Zap aria-hidden="true" className="h-3 w-3" />
              Electric required
            </Badge>
          )}
          {scan.require_accessible && (
            <Badge variant="secondary" className="gap-1">
              <Accessibility aria-hidden="true" className="h-3 w-3" />
              ADA accessible
            </Badge>
          )}
          {scan.min_rv_length != null && (
            <Badge variant="secondary">Min {scan.min_rv_length} ft</Badge>
          )}
          {(scan.preferred_types ?? []).length > 0 && (
            <Badge variant="secondary">
              Types: {(scan.preferred_types ?? []).join(", ")}
            </Badge>
          )}
        </div>
      </header>

      {scan.destination_type === "recreation_area" && (
        <CoverageSummary scan={scan} />
      )}

      {notice}
      <FoundCampsites
        key={scan.id}
        scan={scan}
        exampleProviderUrl={exampleProviderUrl}
        notifiedCampsiteId={notifiedCampsiteId}
        notifiedCampgroundId={notifiedCampgroundId}
      />
    </>
  );
};
