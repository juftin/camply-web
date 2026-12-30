import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";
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
import {
  discoverNativeCapabilities,
  hasHostedNativeShell,
} from "@/lib/hosted-native";
import { enableHostedPush, reconcileHostedPush } from "@/lib/hosted-web-push";
const HIDDEN_ROUTES = [
  "/auth",
  "/notifications",
  "/onboarding/notifications",
  "/invite-only",
];

async function phoneNeedsNotificationSetup(account: string): Promise<boolean> {
  if (
    !hasHostedNativeShell() ||
    !(await discoverNativeCapabilities())?.nativePush
  )
    return false;
  return (await reconcileHostedPush(account)) === null;
}

export function MobileNotificationPrompt() {
  const { user, isReady, isLoading, inviteOnly, isInvited, autoLogin } =
    useAuth();
  const { pathname } = useLocation();
  const account = user?.id;
  const [dismissed, setDismissed] = useState(false);
  const [needsSetup, setNeedsSetup] = useState<string>();

  const queryClient = useQueryClient();
  const {
    mutate: enable,
    reset: resetEnable,
    isPending,
    isError,
    isSuccess,
    variables,
  } = useMutation({
    mutationFn: async (accountId: string) => {
      const saved = await enableHostedPush(accountId);
      if (!saved) throw new Error("No device registration was returned.");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });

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
    resetEnable();
  }, [account, resetEnable]);

  useEffect(() => {
    if (!account || !eligible || hiddenRoute || dismissed) return;
    let active = true;
    const onRenewed = (event: Event) => {
      if ((event as CustomEvent<unknown>).detail !== account) return;
      active = false;
      setNeedsSetup(undefined);
    };
    window.addEventListener("camply-native-push-renewed", onRenewed);
    void phoneNeedsNotificationSetup(account)
      .then((needed) => {
        if (active) setNeedsSetup(needed ? account : undefined);
      })
      .catch(() => {});
    return () => {
      active = false;
      window.removeEventListener("camply-native-push-renewed", onRenewed);
    };
  }, [account, eligible, hiddenRoute, dismissed]);

  const dismiss = () => setDismissed(true);

  return (
    <Dialog
      open={
        eligible &&
        !hiddenRoute &&
        !dismissed &&
        needsSetup === account &&
        !(isSuccess && variables === account)
      }
      onOpenChange={(open) => {
        if (!open && !isPending) dismiss();
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Get campsite alerts on this device?</DialogTitle>
          <DialogDescription>
            Camply can notify you when a campsite matches one of your scans.
          </DialogDescription>
        </DialogHeader>
        {isError && variables === account && (
          <p role="alert" className="text-sm text-destructive">
            Couldn’t enable alerts. Check that Camply can send notifications in
            your device settings, then try again.
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={dismiss} disabled={isPending}>
            Not now
          </Button>
          <Button
            onClick={() => {
              if (account) enable(account);
            }}
            disabled={isPending}
          >
            {isPending ? "Enabling…" : "Enable notifications"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
