import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { ScanForm } from "@/components/ScanForm";
import { useAuth } from "@/hooks/useAuth";
import { getCampground, getRecreationArea } from "@/lib/api";
import type { Campground, RecreationArea } from "@/lib/structs";
import { SCAN_INTENT_PARAM } from "@/lib/scanIntent";

export function ResumeScan({ children }: { children: ReactNode }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { authMode, user, inviteOnly, isInvited } = useAuth();
  const params = new URLSearchParams(location.search);
  const intent = params.get(SCAN_INTENT_PARAM) ?? "";
  const [, kind, providerId, id] =
    /^(campground|recreation_area)\/([1-9]\d*)\/(.+)$/.exec(intent) ?? [];
  const isArea = kind === "recreation_area";
  const validDestination =
    Number.isSafeInteger(Number(providerId)) &&
    !!id &&
    id !== "." &&
    id !== "..";
  const needsAccountAction =
    user && (user.must_change_password || (inviteOnly && !isInvited));
  const canResume = authMode !== "none" && !!user && !needsAccountAction;

  const destination = useQuery<Campground | RecreationArea>({
    queryKey: [isArea ? "recreationArea" : "campground", providerId, id],
    queryFn: () =>
      isArea
        ? getRecreationArea(Number(providerId), encodeURIComponent(id))
        : getCampground(Number(providerId), encodeURIComponent(id)),
    enabled: canResume && validDestination,
  });

  const dismiss = () => {
    params.delete(SCAN_INTENT_PARAM);
    navigate(
      {
        pathname: location.pathname,
        search: params.toString(),
        hash: location.hash,
      },
      { replace: true, preventScrollReset: true },
    );
  };

  if (!intent || authMode === "none" || !user) return <>{children}</>;
  if (needsAccountAction)
    return (
      <ProtectedRoute requireInvite skipOnboarding>
        {children}
      </ProtectedRoute>
    );

  return (
    <>
      {children}
      {(!validDestination && intent !== "new") ||
      destination.isError ||
      destination.data?.enabled === false ? (
        <div
          role="alert"
          className="container mx-auto flex flex-wrap items-center gap-2 px-4 pt-4"
        >
          <p>Couldn’t reopen this scan. Try choosing the destination again.</p>
          <Button
            variant="outline"
            className="min-h-11 sm:min-h-0"
            onClick={dismiss}
          >
            Dismiss
          </Button>
        </div>
      ) : destination.data || intent === "new" ? (
        <ScanForm
          key={intent}
          preselectedCampground={
            isArea ? undefined : (destination.data as Campground | undefined)
          }
          preselectedArea={isArea ? destination.data : undefined}
          preselectedProviderId={providerId ? Number(providerId) : undefined}
          onResumeClose={dismiss}
        />
      ) : (
        <p role="status" className="container mx-auto px-4 pt-4">
          Reopening your scan…
        </p>
      )}
    </>
  );
}
