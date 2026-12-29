import { useParams, useNavigate, Link } from "react-router-dom";
import {
  Tent,
  MapPin,
  Mountain,
  ExternalLink,
  ChevronLeft,
  ChevronRight,
  Bell,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SearchBar } from "@/components/SearchBar";
import {
  hasMappableCoordinates,
  withRecreationAreaCoordinates,
} from "@/lib/maps";
import { MapComponent } from "@/components/MapComponent";
import { CollapsibleDescription } from "@/components/CollapsibleDescription";
import { DestinationDetails } from "@/components/DestinationDetails";
import { ErrorPage } from "@/components/ErrorPage";
import { ScanForm } from "@/components/ScanForm";
import {
  getCampground,
  getProvider,
  getRecreationArea,
  getCampgrounds,
} from "@/lib/api";
import { toTitleCase } from "@/lib/utils";

export function Campground() {
  const { providerId, campgroundId } = useParams<{
    providerId: string;
    campgroundId: string;
  }>();
  const navigate = useNavigate();

  const {
    data: campground,
    isLoading: isCampgroundLoading,
    error: campgroundError,
  } = useQuery({
    queryKey: ["campground", providerId, campgroundId],
    queryFn: () => getCampground(Number(providerId!), campgroundId!),
    enabled: !!(providerId && campgroundId),
  });

  const {
    data: provider,
    isLoading: isProviderLoading,
    error: providerError,
  } = useQuery({
    queryKey: ["provider", providerId],
    queryFn: () => getProvider(Number(providerId!)),
    enabled: !!providerId,
  });

  const { data: recreationArea, isLoading: isRecAreaLoading } = useQuery({
    queryKey: ["recreationArea", providerId, campground?.recreation_area_id],
    queryFn: () =>
      getRecreationArea(Number(providerId!), campground!.recreation_area_id!),
    enabled: !!(providerId && campground?.recreation_area_id),
  });

  const { data: otherCampgrounds } = useQuery({
    queryKey: ["campgrounds", providerId, campground?.recreation_area_id],
    queryFn: () =>
      getCampgrounds(Number(providerId!), campground!.recreation_area_id!),
    enabled: !!(providerId && campground?.recreation_area_id),
  });

  if (isCampgroundLoading || isProviderLoading || isRecAreaLoading) {
    return (
      <div className="container mx-auto px-4 py-8">
        <div className="max-w-4xl mx-auto">
          <div className="animate-pulse">
            <div className="h-8 bg-gray-200 rounded w-1/3 mb-4"></div>
            <div className="h-4 bg-gray-200 rounded w-2/3 mb-8"></div>
            <div className="h-64 bg-gray-200 rounded mb-6"></div>
            <div className="h-32 bg-gray-200 rounded"></div>
          </div>
        </div>
      </div>
    );
  }

  if (campgroundError || providerError || !campground || !provider) {
    return (
      <ErrorPage
        variant="empty-clearing"
        code="404"
        headingLevel="h2"
        title="Campground"
        titleAccent="Not Found"
        description="The campground you're looking for could not be found on this trail."
        actions={
          <>
            <Button asChild>
              <Link to="/search">Explore Campgrounds</Link>
            </Button>
            <Button asChild variant="outline">
              <Link to="/">Back to Trailhead</Link>
            </Button>
          </>
        }
      />
    );
  }

  const mapLocation = withRecreationAreaCoordinates(campground, recreationArea);

  return (
    <div className="container mx-auto px-4 py-8">
      {/* Search Bar at top */}
      <div className="mb-8">
        <SearchBar
          placeholder="Search other campgrounds..."
          className="max-w-4xl mx-auto"
        />
      </div>

      <div className="max-w-4xl mx-auto">
        <div className="mb-8">
          <div className="flex flex-col items-start justify-between gap-4 sm:flex-row">
            <div className="flex min-w-0 items-start gap-3">
              <Tent className="h-8 w-8 text-primary shrink-0" />
              <div className="min-w-0">
                <h1 className="break-words text-2xl font-bold sm:text-3xl">
                  {toTitleCase(campground.name)}
                </h1>
                <p className="flex flex-wrap items-center gap-x-2 break-words text-muted-foreground">
                  <span>Provided by {toTitleCase(provider.name)}</span>
                  {provider.url && (
                    <a
                      href={campground.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center space-x-1 text-primary-ink hover:underline"
                    >
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </p>
                {recreationArea && (
                  <div className="mt-2">
                    <button
                      onClick={() =>
                        navigate(`/rec-area/${providerId}/${recreationArea.id}`)
                      }
                      className="inline-flex items-center space-x-1 text-sm text-muted-foreground hover:text-primary-ink transition-colors"
                    >
                      <ChevronLeft className="h-3 w-3" />
                      <Mountain className="h-3 w-3" />
                      <span>{toTitleCase(recreationArea.name)}</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
            {campground.enabled && campground.reservable && (
              <ScanForm
                preselectedCampground={{
                  id: campground.id,
                  provider_id: provider.id,
                  recreation_area_id: campground.recreation_area_id,
                  name: campground.name,
                  description: campground.description,
                  country: campground.country,
                  state: campground.state,
                  longitude: campground.longitude,
                  latitude: campground.latitude,
                  reservable: campground.reservable,
                  enabled: campground.enabled,
                  url: campground.url,
                }}
                preselectedProviderId={provider.id}
                trigger={
                  <Button
                    size="default"
                    className="min-h-11 shrink-0 sm:min-h-0"
                  >
                    <Bell className="h-4 w-4 mr-1.5" />
                    Monitor
                  </Button>
                }
              />
            )}
          </div>
        </div>

        <div className="grid gap-6">
          <DestinationDetails
            key={`${providerId}/${campgroundId}`}
            name={toTitleCase(campground.name)}
            details={campground.details}
          >
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center space-x-2">
                  <MapPin className="h-5 w-5" />
                  <span>Campground</span>
                </CardTitle>
                <CardDescription>
                  <CollapsibleDescription
                    description={
                      campground.details?.description || campground.description
                    }
                    fallback="Information About This Campground"
                  />
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {[campground.state, campground.country].filter(Boolean)
                    .length > 0 && (
                    <div>
                      <span className="font-medium text-sm">Location:</span>
                      <p className="text-muted-foreground">
                        {[campground.state, campground.country]
                          .filter(Boolean)
                          .map((item) => item!.toUpperCase())
                          .join(", ")}
                      </p>
                    </div>
                  )}
                  <div>
                    <span className="font-medium text-sm">Status:</span>
                    <div className="flex items-center space-x-2 mt-1">
                      {campground.enabled && (
                        <span className="bg-green-100 text-green-800 px-2 py-1 rounded-full text-xs">
                          Active
                        </span>
                      )}
                      {campground.reservable && (
                        <span className="bg-blue-100 text-blue-800 px-2 py-1 rounded-full text-xs">
                          Reservable
                        </span>
                      )}
                    </div>
                  </div>
                  {hasMappableCoordinates(mapLocation) && (
                    <MapComponent
                      primaryType="campground"
                      latitude={mapLocation.latitude!}
                      longitude={mapLocation.longitude!}
                      label={toTitleCase(campground.name)}
                      additionalLocations={
                        otherCampgrounds
                          ?.map((c) =>
                            withRecreationAreaCoordinates(c, recreationArea),
                          )
                          .filter(
                            (c) =>
                              c.id !== campgroundId &&
                              hasMappableCoordinates(c),
                          )
                          .map((c) => ({
                            id: `${c.provider_id}/campground/${c.id}`,
                            lat: c.latitude!,
                            lng: c.longitude!,
                            label: toTitleCase(c.name),
                            type: "campground" as const,
                          })) || []
                      }
                      className="h-96 rounded-lg overflow-hidden border"
                    />
                  )}
                </div>
              </CardContent>
            </Card>
          </DestinationDetails>

          {/* Other Campgrounds Section */}
          {recreationArea &&
            otherCampgrounds &&
            otherCampgrounds.length > 1 && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center space-x-2">
                    <Mountain className="h-5 w-5" />
                    <span>
                      Other Campgrounds in {toTitleCase(recreationArea.name)}
                    </span>
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    {otherCampgrounds
                      .filter((c) => c.id !== campgroundId)
                      .map((otherCampground) => (
                        <div
                          key={otherCampground.id}
                          className="group p-4 border rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors cursor-pointer"
                          onClick={() =>
                            navigate(
                              `/campground/${providerId}/${otherCampground.id}`,
                            )
                          }
                        >
                          <div className="flex flex-wrap justify-between items-center gap-2">
                            <h4 className="min-w-0 break-words font-medium">
                              {toTitleCase(otherCampground.name)}
                            </h4>
                            <div className="flex items-center space-x-2">
                              <div className="flex items-center space-x-2 text-xs">
                                {otherCampground.enabled && (
                                  <span className="bg-green-100 text-green-800 px-2 py-1 rounded-full">
                                    Active
                                  </span>
                                )}
                                {otherCampground.reservable && (
                                  <span className="bg-blue-100 text-blue-800 px-2 py-1 rounded-full">
                                    Reservable
                                  </span>
                                )}
                              </div>
                              <ChevronRight className="w-4 h-4 text-gray-400 group-hover:text-gray-600 transition-colors" />
                            </div>
                          </div>
                          {[
                            otherCampground.state,
                            otherCampground.country,
                          ].filter(Boolean).length > 0 && (
                            <div className="text-xs text-muted-foreground mt-1">
                              {[otherCampground.state, otherCampground.country]
                                .filter(Boolean)
                                .map((item) => item!.toUpperCase())
                                .join(", ")}
                            </div>
                          )}
                        </div>
                      ))}
                  </div>
                </CardContent>
              </Card>
            )}
        </div>
      </div>
    </div>
  );
}
