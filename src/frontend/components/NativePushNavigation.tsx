import { useContext, useEffect } from "react";
import { AuthContext } from "@/hooks/useAuth";
import { useNavigate } from "react-router-dom";
import {
  discoverNativeCapabilities,
  requestHostedPush,
  updateHostedPushAccount,
} from "@/lib/hosted-native";
import { notificationRoute } from "@/lib/notification-route";

export function NativePushNavigation() {
  const navigate = useNavigate();
  const account = useContext(AuthContext)?.user?.id;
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

  return null;
}
