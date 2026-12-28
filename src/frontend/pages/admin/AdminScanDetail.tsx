import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { Loader2, Calendar, Clock, Target, Zap } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { AdminFeedback } from "@/components/admin/AdminFeedback";
import { getApiErrorMessage } from "@/lib/api";
import { parseDateTime } from "@/lib/utils";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { useAdminScan, useUpdateAdminScan } from "@/hooks/useAdmin";

export function AdminScanDetail() {
  const { scanId } = useParams<{ scanId: string }>();
  const [updating, setUpdating] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const { data: scan, isLoading, error, refetch } = useAdminScan(scanId || "");
  const updateScanMutation = useUpdateAdminScan();

  if (isLoading) {
    return (
      <div>
        <AdminPageHeader
          title="Loading scan…"
          breadcrumbs={[
            { label: "Scans", to: "/admin/scans" },
            { label: "Scan Detail" },
          ]}
        />
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      </div>
    );
  }

  if (error || !scan) {
    return (
      <div>
        <AdminPageHeader
          title="Scan not found"
          breadcrumbs={[
            { label: "Scans", to: "/admin/scans" },
            { label: "Not found" },
          ]}
        />
        <div className="rounded-md bg-destructive/10 p-6 text-center">
          <p className="text-destructive font-medium">
            Scan not found or error loading scan
          </p>
          <Button asChild variant="outline" size="sm" className="mt-3">
            <Link to="/admin/scans">Back to Scans</Link>
          </Button>
        </div>
      </div>
    );
  }

  const handleToggleActive = async () => {
    setErrorMessage(null);
    setSuccessMessage(null);
    if (!scan.is_active && !scan.user_scanning_enabled) {
      setErrorMessage(
        "Cannot resume this scan while the owner’s scanning access is suspended.",
      );
      return;
    }
    try {
      setUpdating(true);
      await updateScanMutation.mutateAsync({
        scanId: scan.id,
        payload: { is_active: !scan.is_active },
      });
      await refetch();
      setSuccessMessage(
        scan.is_active
          ? "Scan paused."
          : "Scan resumed and eligible for checks.",
      );
    } catch (err: unknown) {
      setErrorMessage(getApiErrorMessage(err));
    } finally {
      setUpdating(false);
    }
  };

  const destinationLabel =
    scan.destination_name ||
    scan.campground_name ||
    scan.recreation_area_name ||
    "Scan Detail";

  return (
    <div>
      <AdminPageHeader
        title={destinationLabel}
        breadcrumbs={[
          { label: "Scans", to: "/admin/scans" },
          { label: destinationLabel },
        ]}
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {scan.destination_type === "recreation_area" && (
              <span>
                {scan.coverage_mode === "all"
                  ? "All campgrounds"
                  : "Selected campgrounds"}{" "}
                · {scan.eligible_campground_count ?? 0} eligible ·{" "}
                {scan.unavailable_selection_count ?? 0} unavailable
              </span>
            )}
            {scan.destination_type === "scheduled_tour" && (
              <span>Scheduled tour</span>
            )}
            {scan.destination_type === "wilderness_permit" && (
              <span>Wilderness permit</span>
            )}
            <span className="font-mono text-xs">Scan UUID: {scan.id}</span>
          </span>
        }
      />

      {errorMessage && (
        <div
          role="alert"
          className="mb-4 rounded-md bg-destructive/10 border border-destructive/30 p-3 text-destructive text-sm flex items-center justify-between"
        >
          <span>{errorMessage}</span>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setErrorMessage(null)}
          >
            Dismiss
          </Button>
        </div>
      )}

      <AdminFeedback message={successMessage} />
      {/* Scan Overview & Controls */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle className="text-lg">Scan Configuration</CardTitle>
            <CardDescription>
              Dates and preferences saved for this scan.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <span className="text-xs text-muted-foreground block">
                  Scan Owner
                </span>
                <Link
                  to={`/admin/users/${scan.user_id}`}
                  className="font-medium text-primary-ink hover:underline"
                >
                  {scan.user_email}
                </Link>
              </div>
              <div>
                <span className="text-xs text-muted-foreground block">
                  Provider
                </span>
                <span className="font-medium">
                  {scan.provider_name || `Provider #${scan.provider_id}`}
                </span>
              </div>
              <div>
                <span className="text-xs text-muted-foreground block">
                  Shared Target
                </span>
                {scan.offering_id ? (
                  <span className="font-mono text-xs">
                    {scan.target_id?.slice(0, 8)}
                  </span>
                ) : scan.target_id ? (
                  <Link
                    to={`/admin/targets/${scan.target_id}`}
                    className="min-w-0 break-all font-mono text-xs text-primary-ink hover:underline flex items-center gap-1"
                  >
                    <Target className="h-3 w-3" /> {scan.target_id.slice(0, 8)}
                    ...
                  </Link>
                ) : (
                  <div className="space-y-1">
                    {(scan.campgrounds ?? []).map((member, index) =>
                      member.target_id ? (
                        <Link
                          key={`${member.campground_id}-${index}`}
                          to={`/admin/targets/${member.target_id}`}
                          className="block text-xs text-primary-ink hover:underline"
                        >
                          {member.campground_name} ({member.outcome})
                        </Link>
                      ) : (
                        <span
                          key={`${member.campground_id}-${index}`}
                          className="block text-xs text-muted-foreground"
                        >
                          {member.campground_name} (unavailable)
                        </span>
                      ),
                    )}
                  </div>
                )}
              </div>
              <div>
                <span className="text-xs text-muted-foreground block">
                  Dates
                </span>
                <span className="flex items-center gap-1 font-medium">
                  <Calendar className="h-3.5 w-3.5 text-muted-foreground" />
                  {scan.start_date} → {scan.end_date}
                </span>
              </div>
              {scan.offering_id ? (
                <div>
                  <span className="text-xs text-muted-foreground block">
                    Party size
                  </span>
                  <span>{scan.party_size}</span>
                </div>
              ) : (
                <>
                  {" "}
                  <div>
                    <span className="text-xs text-muted-foreground block">
                      Stay Requirement
                    </span>
                    <span>Minimum {scan.min_stay_length} night(s)</span>
                  </div>
                  <div>
                    <span className="text-xs text-muted-foreground block">
                      Electric Hookup
                    </span>
                    <span className="flex items-center gap-1">
                      <Zap className="h-3.5 w-3.5 text-muted-foreground" />
                      {scan.require_electric ? "Required" : "Any"}
                    </span>
                  </div>
                  <div>
                    <span className="text-xs text-muted-foreground block">
                      Preferred Campsite Types
                    </span>
                    <span>
                      {(scan.preferred_types ?? []).length > 0
                        ? (scan.preferred_types ?? []).join(", ")
                        : "All"}
                    </span>
                  </div>
                </>
              )}
              <div>
                <span className="text-xs text-muted-foreground block">
                  Last Checked
                </span>
                <span className="flex items-center gap-1 text-xs">
                  <Clock className="h-3 w-3 text-muted-foreground" />
                  {scan.last_checked_at
                    ? parseDateTime(scan.last_checked_at).toLocaleString()
                    : "Never"}
                </span>
              </div>
              <div>
                <span className="text-xs text-muted-foreground block">
                  Created At
                </span>
                <span className="flex items-center gap-1 text-xs">
                  <Clock className="h-3 w-3 text-muted-foreground" />
                  {parseDateTime(scan.created_at).toLocaleString()}
                </span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* State and Status Card */}
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Scan Status</CardTitle>
            <CardDescription>
              A scan can run only when it is set to active and its owner has
              scanning access.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center justify-between p-3 rounded-lg border bg-background">
              <div>
                <p className="font-medium text-sm">Scan setting</p>
                <p className="text-xs text-muted-foreground">
                  On means active; off means paused
                </p>
              </div>
              <Switch
                aria-label="Saved active scan"
                checked={scan.is_active}
                disabled={updating}
                onCheckedChange={handleToggleActive}
              />
            </div>

            <div className="p-3 rounded-lg border bg-muted/20 space-y-2 text-xs">
              <div className="flex justify-between items-center">
                <span className="text-muted-foreground">
                  Owner scanning access
                </span>
                {scan.user_scanning_enabled ? (
                  <Badge variant="success" className="text-[10px]">
                    Enabled
                  </Badge>
                ) : (
                  <Badge variant="warning" className="text-[10px]">
                    Suspended
                  </Badge>
                )}
              </div>
              <div className="flex justify-between items-center">
                <span className="text-muted-foreground">Check eligibility</span>
                {scan.is_eligible ? (
                  <Badge variant="success" className="text-[10px]">
                    Eligible for checks
                  </Badge>
                ) : (
                  <Badge variant="secondary" className="text-[10px]">
                    {scan.user_scanning_enabled
                      ? "Scan paused"
                      : "Owner scanning suspended"}
                  </Badge>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {scan.offering_id ? (
        <section>
          <h2 className="mb-3 text-xl font-semibold">Matching openings</h2>
          {scan.openings?.length ? (
            <ul className="divide-y rounded-lg border bg-card">
              {scan.openings.map((opening) => (
                <li
                  key={opening.opening_id}
                  className="flex flex-wrap justify-between gap-2 p-4"
                >
                  <span className="tabular-nums">
                    {opening.starts_at
                      ? new Date(opening.starts_at).toLocaleString(undefined, {
                          timeZone: opening.timezone,
                          dateStyle: "medium",
                          timeStyle: "short",
                        })
                      : opening.local_date}
                  </span>
                  <span className="text-muted-foreground">
                    {opening.remaining} {opening.unit}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">
              No matching openings recorded.
            </p>
          )}
        </section>
      ) : (
        <div>
          <h2 className="text-xl font-semibold mb-4">
            Latest Shared Target Results ({(scan.results ?? []).length})
          </h2>
          <p className="text-sm text-muted-foreground mb-3">
            Availability recorded for the shared target. These results may not
            match this scan’s minimum stay, electric hookup, or campsite type
            preferences.
          </p>
          {(scan.results ?? []).length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-muted-foreground">
                No available campsites currently recorded for this target.
              </CardContent>
            </Card>
          ) : (
            <div className="rounded-md border bg-card overflow-hidden">
              <div className="min-w-0 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-muted/50 border-b">
                    <tr>
                      {scan.destination_type === "recreation_area" && (
                        <th className="py-3 px-4 text-left font-medium">
                          Campground
                        </th>
                      )}
                      <th className="py-3 px-4 text-left font-medium">
                        Campsite ID
                      </th>
                      <th className="py-3 px-4 text-left font-medium">
                        Campsite Name
                      </th>
                      <th className="py-3 px-4 text-left font-medium">
                        Available Dates
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {(scan.results ?? []).map((r, i) => (
                      <tr
                        key={`${r.campground_id ?? ""}-${r.campsite_id}-${i}`}
                        className="hover:bg-muted/30"
                      >
                        {scan.destination_type === "recreation_area" && (
                          <td className="py-3 px-4 text-xs text-muted-foreground">
                            {r.campground_name ||
                              r.campground_id ||
                              "Campground"}
                          </td>
                        )}
                        <td className="py-3 px-4 font-mono text-xs">
                          {r.campsite_id}
                        </td>
                        <td className="py-3 px-4 font-medium">
                          {r.campsite_name || "Campsite"}
                        </td>
                        <td className="py-3 px-4">
                          <div className="flex flex-wrap gap-1">
                            {(r.available_dates ?? []).map((date) => (
                              <Badge
                                key={date}
                                variant="outline"
                                className="text-xs"
                              >
                                {date}
                              </Badge>
                            ))}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
