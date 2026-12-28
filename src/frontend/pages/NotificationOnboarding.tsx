import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Bell, CheckCircle2, Loader2 } from "lucide-react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { NotificationSettings } from "@/components/NotificationSettings";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { getApiErrorMessage, sendTestNotification, updateMe } from "@/lib/api";
import {
  getDeliverableProviders,
  getNotificationStatusSummary,
  safeOnboardingReturnTo,
} from "@/lib/notifications";
import { hasHostedNativeShell } from "@/lib/hosted-native";

export function NotificationOnboarding() {
  const { user, isLoading, refresh, inviteOnly, isInvited } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const returnTo = safeOnboardingReturnTo(searchParams.get("returnTo"));
  const fromSignup = searchParams.get("from") === "signup";
  const nativeApp = hasHostedNativeShell();

  const [configuredNow, setConfiguredNow] = useState(false);
  const [editing, setEditing] = useState(false);

  const completeMutation = useMutation({
    mutationFn: () => updateMe({ notification_onboarding_completed: true }),
    onSuccess: (updated) => {
      if (updated && typeof updated === "object" && "id" in updated) {
        queryClient.setQueryData(["me"], updated);
      } else {
        void refresh();
      }
      navigate(returnTo, { replace: true });
    },
  });

  const testMutation = useMutation({
    mutationFn: async () => {
      const providers = user ? getDeliverableProviders(user) : [];
      if (providers.length === 0) {
        return sendTestNotification({});
      }
      await Promise.all(
        providers.map((provider) =>
          sendTestNotification({ notification_provider: provider }),
        ),
      );
      return { status: "sent" as const, provider: providers[0] };
    },
  });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <p className="text-muted-foreground">Not signed in</p>
      </div>
    );
  }

  if (
    fromSignup &&
    user.notifications_configured === true &&
    user.notification_onboarding_completed === true &&
    !editing
  ) {
    return <Navigate to={returnTo} replace />;
  }

  const eligibleForScans = !inviteOnly || isInvited;
  const canTest = user.scanning_enabled !== false && eligibleForScans;
  const testDisabledReason =
    user.scanning_enabled === false
      ? "Test notifications are paused while automated scanning is suspended for this account."
      : !eligibleForScans
        ? "Test notifications are available once your invitation is approved."
        : undefined;

  const statusSummary = getNotificationStatusSummary(user, nativeApp);
  const showConfirmation =
    !editing && (configuredNow || user.notifications_configured === true);

  const handleContinue = () => {
    if (user.notification_onboarding_completed === true) {
      navigate(returnTo, { replace: true });
      return;
    }
    completeMutation.mutate();
  };

  return (
    <div className="container mx-auto max-w-2xl px-4 py-8 sm:py-12">
      <header className="mb-6 space-y-2">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
          {showConfirmation ? (
            <>
              Your alerts are <span className="text-brand-heading">ready</span>
            </>
          ) : (
            <>
              Set up campsite <span className="text-brand-heading">alerts</span>
            </>
          )}
        </h1>
        <p className="max-w-[62ch] text-muted-foreground">
          {showConfirmation
            ? "You’re all set to receive alerts when matching campsites open up. Send a quick test to verify delivery before starting your first scan."
            : "Cancellations disappear in minutes. Pick where camply should reach you so you can book as soon as a site opens."}
        </p>
      </header>

      {showConfirmation ? (
        <Card>
          <CardContent className="space-y-6 p-6">
            <div className="flex items-start gap-3 rounded-md border bg-muted/40 p-4">
              <CheckCircle2
                aria-hidden="true"
                className="mt-0.5 h-5 w-5 shrink-0 text-green-700 dark:text-green-400"
              />
              <div className="min-w-0 space-y-0.5">
                <p className="font-medium text-foreground">
                  {statusSummary.providerLabel} enabled
                </p>
                <p className="text-sm text-muted-foreground break-words">
                  {statusSummary.detail}
                </p>
              </div>
            </div>

            <div className="space-y-3">
              <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap [&>button]:min-h-11 sm:[&>button]:min-h-0">
                <Button
                  type="button"
                  onClick={handleContinue}
                  disabled={completeMutation.isPending}
                >
                  {completeMutation.isPending ? (
                    <>
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      Continuing…
                    </>
                  ) : (
                    <>
                      {returnTo === "/dashboard"
                        ? "Continue to My Scans"
                        : "Continue"}
                      <ArrowRight
                        aria-hidden="true"
                        className="ml-1.5 h-4 w-4"
                      />
                    </>
                  )}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={!canTest || testMutation.isPending}
                  onClick={() => testMutation.mutate()}
                >
                  <Bell aria-hidden="true" className="mr-1.5 h-4 w-4" />
                  {testMutation.isPending
                    ? "Sending test…"
                    : "Send test notification"}
                </Button>
              </div>

              {testMutation.isSuccess && (
                <p role="status" className="text-sm text-foreground">
                  Test notification sent. Check your device.
                </p>
              )}
              {testMutation.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {getApiErrorMessage(testMutation.error)}
                </p>
              )}
              {completeMutation.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {getApiErrorMessage(completeMutation.error)}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-4">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="min-h-11 sm:min-h-0"
                onClick={() => setEditing(true)}
              >
                Edit or add notification methods
              </Button>
              {returnTo === "/dashboard" && (
                <Button
                  variant="outline"
                  size="sm"
                  asChild
                  className="min-h-11 sm:min-h-0"
                >
                  <Link to="/search">Explore campgrounds</Link>
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          <Card>
            <CardContent className="min-w-0 p-6 break-words">
              <NotificationSettings
                key={user.id}
                user={user}
                refresh={refresh}
                mode="onboarding"
                canTest={canTest}
                testDisabledReason={testDisabledReason}
                onConfigured={() => {
                  setEditing(false);
                  setConfiguredNow(true);
                }}
              />
            </CardContent>
          </Card>

          <div className="flex flex-wrap items-center justify-between gap-3 px-1">
            <p className="text-sm text-muted-foreground">
              You can set up or update notifications anytime from Notifications.
            </p>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="min-h-11 sm:min-h-0"
              disabled={completeMutation.isPending}
              onClick={() => completeMutation.mutate()}
            >
              {completeMutation.isPending ? "Skipping…" : "Skip for now"}
            </Button>
          </div>
          {completeMutation.isError && (
            <p role="alert" className="px-1 text-sm text-destructive">
              {getApiErrorMessage(completeMutation.error)}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
