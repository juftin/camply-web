import { useEffect, useState } from "react";
import { Bell, X } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { shouldShowUnconfiguredBanner } from "@/lib/notifications";

const HIDDEN_PREFIXES = [
  "/notifications",
  "/onboarding/notifications",
  "/auth",
  "/invite-only",
];

function bannerStorageKey(userId: string): string {
  return `banner-dismissed-notifications-setup:${userId}`;
}

function readDismissed(userId: string | undefined): boolean {
  if (!userId || typeof window === "undefined") return false;
  return sessionStorage.getItem(bannerStorageKey(userId)) === "true";
}

export function NotificationBanner() {
  const { user, inviteOnly, isInvited } = useAuth();
  const { pathname } = useLocation();
  const userId = user?.id;
  const [dismissed, setDismissed] = useState(() => readDismissed(userId));

  useEffect(() => {
    setDismissed(readDismissed(userId));
  }, [userId]);

  const hiddenRoute = HIDDEN_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );

  if (
    dismissed ||
    hiddenRoute ||
    !shouldShowUnconfiguredBanner(user, { inviteOnly, isInvited })
  ) {
    return null;
  }

  const handleDismiss = () => {
    setDismissed(true);
    if (userId) {
      sessionStorage.setItem(bannerStorageKey(userId), "true");
    }
  };

  return (
    <div
      role="region"
      aria-label="Notification setup reminder"
      className="border-b bg-secondary/70"
    >
      <div className="container mx-auto flex items-center justify-between gap-3 px-4 py-2 text-sm sm:px-6">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="flex min-w-0 items-center gap-2 text-foreground">
            <Bell
              aria-hidden="true"
              className="h-4 w-4 shrink-0 text-primary-ink"
            />
            <span>
              Notifications aren&apos;t set up yet. Turn on alerts so you
              don&apos;t miss openings.
            </span>
          </span>
          <Button size="sm" asChild className="h-8 min-h-9 sm:min-h-0">
            <Link to="/notifications">Set up alerts</Link>
          </Button>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="min-h-11 min-w-11 shrink-0 sm:min-h-0 sm:min-w-0 sm:h-8 sm:w-8"
          aria-label="Dismiss notifications reminder"
          onClick={handleDismiss}
        >
          <X className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}
