import { useEffect, useState } from "react";
import { useAuth0, type AppState } from "@auth0/auth0-react";
import { consumeMobileAuthCallback } from "@/lib/mobile-auth";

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
    const handleUrl = async ({ url }: { url: string }) => {
      if (!active) return;
      if (url.split(/[?#]/, 1)[0] !== redirectUri || url.includes("#")) return;
      const flow = consumeMobileAuthCallback(new URL(url));
      if (!flow) return;
      setError(undefined);

      try {
        const redirect =
          flow === "login" ? handleRedirectCallback(url) : undefined;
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

    const handleHostedUrl = (event: Event) => {
      const url: unknown = (event as CustomEvent<unknown>).detail;
      if (typeof url === "string") void handleUrl({ url });
    };
    window.addEventListener("camply-auth0-callback", handleHostedUrl);
    return () => {
      active = false;
      window.removeEventListener("camply-auth0-callback", handleHostedUrl);
    };
  }, [handleRedirectCallback, onRedirect, redirectUri]);

  return error ? (
    <p role="alert" className="p-4 text-center text-destructive">
      {error}
    </p>
  ) : null;
}
