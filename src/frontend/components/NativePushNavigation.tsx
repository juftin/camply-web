import { useContext, useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AuthContext } from "@/hooks/useAuth";
import { useNavigate } from "react-router-dom";
import {
  discoverNativeCapabilities,
  requestHostedPush,
  updateHostedPushAccount,
} from "@/lib/hosted-native";
import { notificationRoute } from "@/lib/notification-route";
import { refreshHostedPush } from "@/lib/hosted-web-push";

export function NativePushNavigation() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const account = useContext(AuthContext)?.user?.id;
  useEffect(() => {
    if (!account) return;
    const accountId = account;
    let active = true;
    let consuming = false;
    let requested = true;
    const sync = updateHostedPushAccount(account, "syncPushAccount");
    async function consume() {
      requested = true;
      if (consuming) return;
      consuming = true;
      try {
        await sync;
        while (active && requested) {
          requested = false;
          if (!(await discoverNativeCapabilities())?.nativePush || !active)
            return;
          const { route } = await requestHostedPush("consumePushTap", {
            accountId: account,
          });
          const safeRoute =
            typeof route === "string" ? notificationRoute(route) : undefined;
          if (active && safeRoute) navigate(safeRoute);
        }
      } finally {
        consuming = false;
      }
    }
    const onTap = () => void consume().catch(() => {});
    async function refreshOnForeground() {
      if (document.visibilityState !== "visible") return;
      await consume().catch(() => {});
      if (!active) return;
      const capabilities = await discoverNativeCapabilities();
      if (!active || !capabilities?.nativePush) return;
      const { renewed } = await refreshHostedPush(accountId);
      if (active && renewed) {
        window.dispatchEvent(
          new CustomEvent("camply-native-push-renewed", { detail: accountId }),
        );
        void queryClient.invalidateQueries({ queryKey: ["me"] });
      }
    }
    const onForeground = () => void refreshOnForeground().catch(() => {});
    window.addEventListener("camply-native-notification", onTap);
    document.addEventListener("visibilitychange", onForeground);
    onForeground();
    return () => {
      active = false;
      window.removeEventListener("camply-native-notification", onTap);
      document.removeEventListener("visibilitychange", onForeground);
    };
  }, [account, navigate, queryClient]);

  return null;
}
