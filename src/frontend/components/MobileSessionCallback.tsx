import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { AppState } from "@auth0/auth0-react";
import { App as NativeApp } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { exchangeNativeLoginCode } from "@/lib/api";
import { hasHostedSignInBridge } from "@/lib/hosted-native";
import { consumeMobileSessionCallback } from "@/lib/mobile-auth";

interface MobileSessionCallbackProps {
  redirectUri: string;
  onRedirect: (appState?: AppState) => void;
}

export function MobileSessionCallback({
  redirectUri,
  onRedirect,
}: MobileSessionCallbackProps) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string>();

  useEffect(() => {
    let active = true;
    const hosted = hasHostedSignInBridge();
    const handleUrl = async ({ url }: { url: string }) => {
      if (!active) return;
      if (url.split(/[?#]/, 1)[0] !== redirectUri || url.includes("#")) return;
      const pending = consumeMobileSessionCallback(new URL(url));
      if (!pending) return;
      setError(undefined);

      try {
        if (!hosted) void Browser.close().catch(() => {});
        const profile = await exchangeNativeLoginCode(
          pending.code,
          pending.verifier,
          hosted,
        );
        if (!active) return;
        queryClient.setQueryData(["me"], profile);
        onRedirect({ returnTo: pending.returnTo });
      } catch {
        if (active) setError("Could not finish signing in. Please try again.");
      }
    };

    if (hosted) {
      const receive = (event: Event) => {
        const url: unknown = (event as CustomEvent<unknown>).detail;
        if (typeof url === "string") void handleUrl({ url });
      };
      window.addEventListener("camply-session-callback", receive);
      return () => {
        active = false;
        window.removeEventListener("camply-session-callback", receive);
      };
    }

    const listener = NativeApp.addListener("appUrlOpen", handleUrl);
    void listener
      .then(() => NativeApp.getLaunchUrl())
      .then((launch) => launch && handleUrl(launch))
      .catch(() => {
        if (active)
          setError(
            "Could not listen for the sign-in callback. Please reopen Camply.",
          );
      });
    return () => {
      active = false;
      void listener.then((handle) => handle.remove()).catch(() => {});
    };
  }, [onRedirect, queryClient, redirectUri]);

  return error ? (
    <p role="alert" className="p-4 text-center text-destructive">
      {error}
    </p>
  ) : null;
}
