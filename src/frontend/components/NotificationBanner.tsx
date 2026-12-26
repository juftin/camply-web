import { useEffect, useState } from "react";
import { Bell, X } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { listWebPushSubscriptions } from "@/lib/api";
import {
  discoverNativeCapabilities,
  hasHostedNativeShell,
} from "@/lib/hosted-native";
import { reconcileHostedPush } from "@/lib/hosted-web-push";
import {
  currentNativeSubscription,
  nativePushAvailable,
} from "@/lib/native-web-push";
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

async function phoneNeedsNotificationSetup(account: string): Promise<boolean> {
  if (hasHostedNativeShell()) {
    if (!(await discoverNativeCapabilities())?.nativePush) return false;
    return (await reconcileHostedPush(account)) === null;
  }
  if (!nativePushAvailable()) return false;
  const subscriptionId = await currentNativeSubscription(account);
  if (!subscriptionId) return true;
  const { items } = await listWebPushSubscriptions();
  return !items.some((item) => item.id === subscriptionId && !item.expired_at);
}

export function NotificationBanner() {
  const { user, inviteOnly, isInvited, autoLogin } = useAuth();
  const { pathname } = useLocation();
  const userId = user?.id;
  const [dismissed, setDismissed] = useState(() => readDismissed(userId));
  const [dismissedPhone, setDismissedPhone] = useState<string>();
  const [needsPhoneSetup, setNeedsPhoneSetup] = useState<string>();

  useEffect(() => {
    setDismissed(readDismissed(userId));
    setDismissedPhone(undefined);
  }, [userId]);

  const hiddenRoute = HIDDEN_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );

  const canPromptForPhone =
    Boolean(userId) &&
    !autoLogin &&
    !hiddenRoute &&
    user?.scanning_enabled !== false &&
    !user?.must_change_password &&
    (!inviteOnly || isInvited);

  useEffect(() => {
    setNeedsPhoneSetup(undefined);
    if (!userId || !canPromptForPhone || dismissedPhone === userId) return;
    let active = true;
    void phoneNeedsNotificationSetup(userId)
      .then((needed) => {
        if (active && needed) setNeedsPhoneSetup(userId);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [userId, canPromptForPhone, dismissedPhone]);

  const showPhoneReminder =
    canPromptForPhone &&
    needsPhoneSetup === userId &&
    dismissedPhone !== userId;

  if (
    hiddenRoute ||
    (!showPhoneReminder &&
      (dismissed ||
        !shouldShowUnconfiguredBanner(user, { inviteOnly, isInvited })))
  ) {
    return null;
  }

  const handleDismiss = () => {
    if (showPhoneReminder) setDismissedPhone(userId);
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
      <div className="container relative mx-auto px-12 py-2 text-center text-[13px] leading-snug sm:px-14 sm:text-sm">
        <p className="text-foreground">
          <Bell
            aria-hidden="true"
            className="mr-1.5 inline-block h-4 w-4 -translate-y-px text-primary-ink"
          />
          {showPhoneReminder
            ? "Get campsite alerts on this phone."
            : "Notifications aren’t set up yet. Turn on alerts so you don’t miss openings."}{" "}
          <Link
            to="/notifications"
            className="whitespace-nowrap font-semibold text-primary-ink underline decoration-brand underline-offset-4 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 sm:ml-2 sm:inline-flex sm:h-8 sm:items-center sm:rounded-md sm:bg-primary sm:px-3 sm:text-xs sm:font-medium sm:text-primary-foreground sm:no-underline sm:hover:bg-primary/90 sm:hover:text-primary-foreground"
          >
            {showPhoneReminder ? "Set up phone alerts" : "Set up alerts"}
          </Link>
        </p>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="absolute right-2 top-1/2 min-h-11 min-w-11 -translate-y-1/2 text-muted-foreground hover:text-foreground sm:right-6 sm:h-8 sm:w-8 sm:min-h-0 sm:min-w-0"
          aria-label="Dismiss notifications reminder"
          onClick={handleDismiss}
        >
          <X className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}
