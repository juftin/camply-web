import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, Loader2 } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ScanForm } from "@/components/ScanForm";
import { ScanDetailContent } from "@/components/ScanDetailContent";
import { useScanDetail } from "@/hooks/useScans";
import { getCampground, getRecreationArea } from "@/lib/api";

export function ScanDetail() {
  const { scanId } = useParams<{ scanId: string }>();
  const navigate = useNavigate();
  const {
    data: scan,
    isLoading,
    error,
    refetch,
    isFetching,
  } = useScanDetail(scanId ?? null);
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
    enabled: !!scan,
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
      <div className="container mx-auto max-w-5xl px-4 py-8">
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <h2 className="mb-2 text-xl font-semibold">Scan Not Found</h2>
            <p className="mb-4 text-muted-foreground">
              The scan you're looking for could not be found.
            </p>
            <Button variant="outline" onClick={() => navigate("/dashboard")}>
              Back to Dashboard
            </Button>
            <Button
              className="mt-3"
              disabled={isFetching}
              onClick={() => refetch()}
            >
              Try again
            </Button>
          </CardContent>
        </Card>
      </div>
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

      <ScanDetailContent
        scan={scan}
        campgroundUrl={campground?.url}
        editAction={<ScanForm scan={scan} />}
        notice={
          error && (
            <div
              role="alert"
              className="mb-6 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
            >
              <span>
                Could not refresh availability. Showing the last loaded results.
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
    </div>
  );
}
