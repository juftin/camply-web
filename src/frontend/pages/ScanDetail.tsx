import {
  useParams,
  useNavigate,
  useSearchParams,
  useLocation,
} from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorPage } from "@/components/ErrorPage";
import { OfferingScanDetail } from "@/components/OfferingScanDetail";
import { ScanForm } from "@/components/ScanForm";
import { ScanDetailContent } from "@/components/ScanDetailContent";
import { useScanDetail } from "@/hooks/useScans";
import { getCampground, getRecreationArea } from "@/lib/api";

export function ScanDetail() {
  const { key } = useLocation();
  const [searchParams] = useSearchParams();
  const notifiedCampsiteId = searchParams.get("campsite_id");

  return (
    <ScanDetailPage
      key={notifiedCampsiteId ? key : undefined}
      notifiedCampsiteId={notifiedCampsiteId}
      notifiedCampgroundId={searchParams.get("campground_id")}
    />
  );
}

function ScanDetailPage({
  notifiedCampsiteId,
  notifiedCampgroundId,
}: {
  notifiedCampsiteId: string | null;
  notifiedCampgroundId: string | null;
}) {
  const { scanId } = useParams<{ scanId: string }>();
  const navigate = useNavigate();
  const {
    data: scan,
    isLoading,
    error,
    refetch,
    isFetching,
    isFetchedAfterMount,
  } = useScanDetail(scanId ?? null, Boolean(notifiedCampsiteId));
  const { data: campground } = useQuery({
    queryKey: [
      scan?.destination_type ?? "campground",
      scan ? String(scan.provider_id) : null,
      scan?.recreation_area_id ?? scan?.campground_id,
    ],
    queryFn: () =>
      scan!.destination_type === "recreation_area"
        ? getRecreationArea(scan!.provider_id, scan!.recreation_area_id!)
        : getCampground(scan!.provider_id, scan!.campground_id!),
    enabled: !!scan && !scan.offering_id,
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="container mx-auto max-w-5xl px-4 py-8">
        <div className="flex min-h-[40vh] items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      </div>
    );
  }

  if (!scan) {
    return (
      <ErrorPage
        variant="empty-clearing"
        code="404"
        headingLevel="h2"
        title="Scan Not Found"
        description="The scan you're looking for could not be found."
        actions={
          <>
            <Button variant="outline" onClick={() => navigate("/dashboard")}>
              Back to Dashboard
            </Button>
            <Button disabled={isFetching} onClick={() => refetch()}>
              Try again
            </Button>
          </>
        }
      />
    );
  }

  return (
    <div className="container mx-auto max-w-5xl px-4 py-8">
      <Button
        variant="ghost"
        size="sm"
        className="mb-4 -ml-2"
        onClick={() => navigate("/dashboard")}
      >
        <ChevronLeft className="mr-1 h-4 w-4" />
        Back to Dashboard
      </Button>

      {scan.destination_type === "wilderness_permit" ||
      scan.destination_type === "scheduled_tour" ? (
        <OfferingScanDetail scan={scan} kind={scan.destination_type} />
      ) : (
        <ScanDetailContent
          scan={scan}
          campgroundUrl={campground?.url}
          editAction={<ScanForm scan={scan} />}
          notifiedCampsiteId={
            isFetchedAfterMount && !error ? notifiedCampsiteId : null
          }
          notifiedCampgroundId={notifiedCampgroundId}
          notice={
            error && (
              <div
                role="alert"
                className="mb-6 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
              >
                <span>
                  Could not refresh availability. Showing the last loaded
                  results.
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={isFetching}
                  onClick={() => refetch()}
                >
                  Try again
                </Button>
              </div>
            )
          }
        />
      )}
    </div>
  );
}
