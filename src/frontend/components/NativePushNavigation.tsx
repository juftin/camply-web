import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AuthContext } from "@/hooks/useAuth";
import { useContext } from "react";
import { useNavigate } from "react-router-dom";
import {
  discoverNativeCapabilities,
  requestHostedPush,
  updateHostedPushAccount,
} from "@/lib/hosted-native";
import {
  nativePushAvailable,
  nativeWebPush,
  notificationRoute,
  reconcileNativePush,
} from "@/lib/native-web-push";

export function NativePushNavigation() {
  const navigate = useNavigate();
  const account = useContext(AuthContext)?.user?.id;
  const queryClient = useQueryClient();
  useEffect(() => {
    void reconcileNativePush(account)
      .then((saved) => {
        if (saved)
          void queryClient.invalidateQueries({
            queryKey: ["me", "web-push", "subscriptions"],
          });
      })
      .catch(() => {});
  }, [account, queryClient]);

  useEffect(() => {
    if (!account) return;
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
    window.addEventListener("camply-native-notification", onTap);
    onTap();
    return () => {
      active = false;
      window.removeEventListener("camply-native-notification", onTap);
    };
  }, [account, navigate]);

  useEffect(() => {
    if (!nativePushAvailable()) return;
    let active = true;
    async function consume() {
      const { url } = await nativeWebPush().consumeRoute();
      const route = notificationRoute(url);
      if (active && route) navigate(route);
    }
    const handler = () => void consume().catch(() => {});
    const listener = nativeWebPush().addListener("notificationTap", handler);
    void listener.then(handler).catch(() => {});
    return () => {
      active = false;
      void listener.then((handle) => handle.remove()).catch(() => {});
    };
  }, [navigate]);
  return null;
}
