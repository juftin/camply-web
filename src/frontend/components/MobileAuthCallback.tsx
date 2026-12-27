import { useEffect, useState } from "react";
import { useAuth0, type AppState } from "@auth0/auth0-react";
import { App as NativeApp } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { consumeMobileAuthCallback } from "@/lib/mobile-auth";
import { hasHostedSignInBridge } from "@/lib/hosted-native";

interface MobileAuthCallbackProps {
  redirectUri: string;
  onRedirect: (appState?: AppState) => void;
}

export function MobileAuthCallback({
  redirectUri,
  onRedirect,
}: MobileAuthCallbackProps) {
  const { handleRedirectCallback } = useAuth0();
  const [error, setError] = useState<string>();

  useEffect(() => {
    let active = true;
    const hosted = hasHostedSignInBridge();
    const handleUrl = async ({ url }: { url: string }) => {
      if (!active) return;
      if (url.split(/[?#]/, 1)[0] !== redirectUri || url.includes("#")) return;
      const flow = consumeMobileAuthCallback(new URL(url));
      if (!flow) return;
      setError(undefined);

      try {
        const redirect =
          flow === "login" ? handleRedirectCallback(url) : undefined;
        // Close this browser before the SDK's token exchange can outlast it.
        if (!hosted) void Browser.close().catch(() => {});
        if (flow === "logout") {
          window.history.replaceState(
            {},
            document.title,
            import.meta.env.BASE_URL,
          );
          window.dispatchEvent(new PopStateEvent("popstate"));
          return;
        }
        const result = await redirect;
        if (active && result)
          onRedirect("appState" in result ? result.appState : undefined);
      } catch {
        if (active) setError("Could not finish signing in. Please try again.");
      }
    };

    if (hosted) {
      const handleHostedUrl = (event: Event) => {
        const url: unknown = (event as CustomEvent<unknown>).detail;
        if (typeof url === "string") void handleUrl({ url });
      };
      window.addEventListener("camply-auth0-callback", handleHostedUrl);
      return () => {
        active = false;
        window.removeEventListener("camply-auth0-callback", handleHostedUrl);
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
  }, [handleRedirectCallback, onRedirect, redirectUri]);

  return error ? (
    <p role="alert" className="p-4 text-center text-destructive">
      {error}
    </p>
  ) : null;
}
