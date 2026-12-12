import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AuthContext } from "@/hooks/useAuth";
import { useContext } from "react";
import { useNavigate } from "react-router-dom";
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
