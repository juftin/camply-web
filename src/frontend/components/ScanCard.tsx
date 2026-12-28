import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Accessibility,
  ArrowRight,
  Clock,
  Calendar,
  Activity,
  Zap,
  Trash2,
  Pencil,
} from "lucide-react";
import { ScanForm } from "@/components/ScanForm";
import { getScanWriteErrorMessage } from "@/lib/api";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  toTitleCase,
  formatDate,
  daysBetween,
  formatRelativeTime,
} from "@/lib/utils";
import type { ScanResponse } from "@/lib/structs";
import { formatAllowedWeekdays } from "@/lib/weekdays";

type ScanCardProps = { scan: ScanResponse } & (
  | {
      examplePath?: never;
      onToggleActive: (scanId: string, isActive: boolean) => void;
      onDelete: (scanId: string) => void | Promise<void>;
      toggling?: boolean;
    }
  | {
      examplePath: string;
      onToggleActive?: never;
      onDelete?: never;
      toggling?: never;
    }
);

export function ScanCard({
  scan,
  examplePath,
  onToggleActive,
  onDelete,
  toggling = false,
}: ScanCardProps) {
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const handleDelete = async () => {
    if (deleting || !onDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await onDelete(scan.id);
      setShowDeleteDialog(false);
    } catch (error) {
      setDeleteError(getScanWriteErrorMessage(error));
    } finally {
      setDeleting(false);
    }
  };

  const lastChecked = scan.last_checked_at
    ? formatRelativeTime(scan.last_checked_at)
    : "Never";

  const isOffering = Boolean(scan.offering_id);
  const daysDiff = daysBetween(scan.start_date, scan.end_date);
  const isExample = examplePath !== undefined;
  const isExpired = !isExample && scan.status === "expired";
  const isActive = scan.status === "active" && scan.check_status !== "retired";

  return (
    <Card
      className={`min-w-0 transition-all hover:shadow-md ${!isActive ? "opacity-60" : ""} ${isExpired ? "ring-1 ring-yellow-400/30" : ""}`}
    >
      <Link
        to={examplePath ?? `/dashboard/scans/${scan.id}`}
        className="block rounded-t-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-start justify-between gap-y-2">
            <div className="min-w-0 flex-1 pr-2">
              <CardTitle className="text-base break-words sm:truncate">
                {toTitleCase(
                  scan.destination_name ||
                    scan.campground_name ||
                    scan.recreation_area_name ||
                    "Unknown Campground",
                )}
              </CardTitle>
              {isOffering && (
                <p className="text-sm text-muted-foreground">
                  {scan.destination_type === "scheduled_tour"
                    ? "Scheduled tour"
                    : "Wilderness permit"}{" "}
                  · Party of {scan.party_size}
                </p>
              )}
              {scan.destination_type === "recreation_area" && (
                <p className="text-sm text-muted-foreground">
                  {scan.coverage_mode === "all"
                    ? "All campgrounds"
                    : "Selected campgrounds"}{" "}
                  · {scan.eligible_campground_count ?? 0} eligible ·{" "}
                  {scan.unavailable_selection_count ?? 0} unavailable
                </p>
              )}
              {scan.recreation_area_name && scan.campground_name && (
                <p className="text-xs text-muted-foreground break-words sm:truncate mt-0.5">
                  {toTitleCase(scan.recreation_area_name)}
                </p>
              )}
            </div>
            <div className="flex items-center gap-1.5 flex-wrap">
              <Badge
                variant={
                  isExpired
                    ? "warning"
                    : !isExample && isActive
                      ? "success"
                      : "secondary"
                }
                className="text-[10px] px-1.5 py-0"
              >
                {isExample
                  ? "Example"
                  : scan.check_status === "retired"
                    ? "Unavailable"
                    : toTitleCase(scan.status)}
              </Badge>
            </div>
          </div>
        </CardHeader>

        <CardContent className="pb-3 space-y-2">
          {/* Dates */}
          <div className="flex items-center gap-1.5 text-sm text-muted-foreground">
            <Calendar className="h-3.5 w-3.5 shrink-0" />
            <span>
              {formatDate(scan.start_date)} – {formatDate(scan.end_date)}
              {!isOffering && (
                <span className="ml-1">
                  ({daysDiff} night{daysDiff !== 1 ? "s" : ""})
                </span>
              )}
            </span>
          </div>

          {/* Found count */}
          <div className="flex items-center gap-1.5 text-sm">
            <Activity className="h-3.5 w-3.5 shrink-0 text-primary" />
            <span>
              <strong className="text-foreground">{scan.found_count}</strong>{" "}
              <span className="text-muted-foreground">
                {isOffering ? "opening" : "campsite"}
                {scan.found_count !== 1 ? "s" : ""} found
              </span>
            </span>
          </div>

          {/* Filters */}
          {!isOffering && (
            <div className="flex flex-wrap gap-1.5">
              <Badge
                variant="secondary"
                className="max-w-full whitespace-normal text-[10px]"
              >
                {formatAllowedWeekdays(scan.allowed_weekdays)}
              </Badge>
              {scan.require_electric && (
                <Badge variant="secondary" className="text-[10px] gap-0.5">
                  <Zap className="h-3 w-3" /> Electric
                </Badge>
              )}
              {scan.require_accessible && (
                <Badge variant="secondary" className="text-[10px] gap-0.5">
                  <Accessibility className="h-3 w-3" /> ADA
                </Badge>
              )}
              {scan.min_rv_length != null && (
                <Badge variant="secondary" className="text-[10px]">
                  Min {scan.min_rv_length} ft
                </Badge>
              )}
              {scan.min_stay_length > 1 && (
                <Badge variant="secondary" className="text-[10px]">
                  Min {scan.min_stay_length} nights
                </Badge>
              )}
              {(scan.preferred_types ?? []).length > 0 && (
                <Badge
                  variant="secondary"
                  className="max-w-full whitespace-normal break-words text-[10px]"
                >
                  {(scan.preferred_types ?? []).join(", ")}
                </Badge>
              )}
            </div>
          )}

          {isExample ? (
            <span className="inline-flex items-center gap-1.5 font-semibold text-primary-ink">
              Open example scan{" "}
              <ArrowRight aria-hidden="true" className="size-4" />
            </span>
          ) : (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <Clock className="h-3 w-3 shrink-0" />
              <span>Last checked: {lastChecked}</span>
            </div>
          )}
        </CardContent>
      </Link>

      {onToggleActive && (
        <>
          <CardFooter className="border-t pt-3 flex flex-wrap justify-between gap-2 [&_button[aria-label]]:min-h-11 [&_button[aria-label]]:min-w-11 sm:[&_button[aria-label]]:min-h-0 sm:[&_button[aria-label]]:min-w-0">
            {!isExpired && scan.check_status !== "retired" && (
              <div className="flex items-center gap-2">
                <Switch
                  id={`active-${scan.id}`}
                  checked={isActive}
                  onCheckedChange={(checked) =>
                    onToggleActive(scan.id, checked)
                  }
                  disabled={toggling}
                />
                <Label
                  htmlFor={`active-${scan.id}`}
                  className="text-xs text-muted-foreground cursor-pointer"
                >
                  {toTitleCase(scan.status)}
                </Label>
              </div>
            )}
            <div className="flex items-center gap-1">
              {isOffering ? (
                <Button variant="ghost" size="sm" asChild>
                  <Link
                    to={`/dashboard/scans/${scan.id}`}
                    aria-label="Open scan to edit"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </Link>
                </Button>
              ) : (
                <ScanForm
                  scan={scan}
                  trigger={
                    <Button variant="ghost" size="sm" aria-label="Edit scan">
                      <Pencil className="h-3.5 w-3.5" />
                    </Button>
                  }
                />
              )}
              <Button
                variant="ghost"
                size="sm"
                className="text-destructive hover:text-destructive hover:bg-destructive/10"
                aria-label="Delete scan"
                disabled={deleting}
                onClick={() => {
                  setDeleteError(null);
                  setShowDeleteDialog(true);
                }}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          </CardFooter>

          <Dialog
            open={showDeleteDialog}
            onOpenChange={(open) => {
              if (!deleting) setShowDeleteDialog(open);
            }}
          >
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Delete Scan</DialogTitle>
                <DialogDescription>
                  Are you sure you want to delete this scan? This action cannot
                  be undone.
                </DialogDescription>
              </DialogHeader>
              {deleteError && (
                <p
                  role="alert"
                  className="break-words text-sm text-destructive"
                >
                  {deleteError}
                </p>
              )}
              <DialogFooter>
                <Button
                  variant="outline"
                  disabled={deleting}
                  onClick={() => setShowDeleteDialog(false)}
                >
                  Cancel
                </Button>
                <Button
                  variant="destructive"
                  disabled={deleting}
                  onClick={handleDelete}
                >
                  {deleting ? "Deleting..." : "Delete"}
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </>
      )}
    </Card>
  );
}
