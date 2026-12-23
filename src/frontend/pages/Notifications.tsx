import { AlertTriangle, ArrowLeft, Loader2, User } from "lucide-react";
import { Link } from "react-router-dom";
import { NotificationSettings } from "@/components/NotificationSettings";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";

export function Notifications() {
  const { user, isLoading, refresh, inviteOnly, isInvited } = useAuth();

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

  const eligibleForScans = !inviteOnly || isInvited;
  const canTest = user.scanning_enabled !== false && eligibleForScans;
  const testDisabledReason =
    user.scanning_enabled === false
      ? "Test notifications are paused while automated scanning is suspended for this account."
      : !eligibleForScans
        ? "Test notifications are available once your invitation is approved."
        : undefined;

  return (
    <div className="container mx-auto max-w-2xl px-4 py-8">
      <div className="mb-6 flex items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          asChild
          className="-ml-3 min-h-11 sm:min-h-0"
        >
          <Link to={eligibleForScans ? "/dashboard" : "/"}>
            <ArrowLeft className="mr-1 h-4 w-4" />
            {eligibleForScans ? "My Scans" : "Home"}
          </Link>
        </Button>
        <Button
          variant="outline"
          size="sm"
          asChild
          className="ml-auto min-h-11 sm:min-h-0"
        >
          <Link to="/profile">
            <User className="mr-1.5 h-4 w-4" />
            Profile
          </Link>
        </Button>
      </div>

      <header className="mb-6 space-y-1.5">
        <h1 className="text-3xl font-bold tracking-tight">
          Notification <span className="text-brand-heading">Settings</span>
        </h1>
        <p className="max-w-[62ch] text-muted-foreground">
          Enable one or more notification methods and devices to get alerted
          when matching campsites open up.
        </p>
      </header>

      {user.scanning_enabled === false && (
        <div
          role="note"
          className="mb-6 flex items-start gap-3 rounded-lg border border-amber-500/50 bg-amber-50 p-4 text-amber-900 dark:bg-amber-950/20 dark:text-amber-200"
        >
          <AlertTriangle
            aria-hidden="true"
            className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400"
          />
          <div className="space-y-0.5 text-sm">
            <p className="font-semibold">Notifications paused</p>
            <p className="text-xs text-amber-800 dark:text-amber-300">
              Automated scanning is suspended for your account. You can update
              your preferred channel here, but alerts will not be sent until
              scanning is re-enabled.
            </p>
          </div>
        </div>
      )}

      <Card>
        <CardContent className="min-w-0 p-6 break-words">
          <NotificationSettings
            key={user.id}
            user={user}
            refresh={refresh}
            mode="manage"
            canTest={canTest}
            testDisabledReason={testDisabledReason}
          />
        </CardContent>
      </Card>

      <p className="mt-4 max-w-[62ch] text-sm text-muted-foreground">
        By default, camply sends one summary alert per scan when new matching
        sites open up and links straight to your results.{" "}
        <Link
          to="/how-it-works"
          className="text-primary-ink underline underline-offset-2"
        >
          See how camply works
        </Link>
        .
      </p>
    </div>
  );
}
