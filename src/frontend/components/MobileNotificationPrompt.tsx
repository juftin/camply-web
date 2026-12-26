import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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

const HIDDEN_ROUTES = [
  "/auth",
  "/notifications",
  "/onboarding/notifications",
  "/invite-only",
];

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

export function MobileNotificationPrompt() {
  const { user, isReady, isLoading, inviteOnly, isInvited, autoLogin } =
    useAuth();
  const { pathname } = useLocation();
  const account = user?.id;
  const [dismissed, setDismissed] = useState(false);
  const [needsSetup, setNeedsSetup] = useState<string>();

  const eligible =
    Boolean(account) &&
    isReady &&
    !isLoading &&
    !autoLogin &&
    user?.scanning_enabled !== false &&
    !user?.must_change_password &&
    (!inviteOnly || isInvited);
  const hiddenRoute = HIDDEN_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`),
  );

  useEffect(() => {
    setDismissed(false);
    setNeedsSetup(undefined);
  }, [account]);

  useEffect(() => {
    if (!account || !eligible || hiddenRoute || dismissed) return;
    let active = true;
    void phoneNeedsNotificationSetup(account)
      .then((needed) => {
        if (active) setNeedsSetup(needed ? account : undefined);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [account, eligible, hiddenRoute, dismissed]);

  const dismiss = () => setDismissed(true);

  return (
    <Dialog
      open={eligible && !hiddenRoute && !dismissed && needsSetup === account}
      onOpenChange={(open) => {
        if (!open) dismiss();
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Get campsite alerts on this device?</DialogTitle>
          <DialogDescription>
            Camply can notify you when a campsite matches one of your scans.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={dismiss}>
            Not now
          </Button>
          <Button asChild>
            <Link to="/notifications" onClick={dismiss}>
              Set up alerts
            </Link>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
