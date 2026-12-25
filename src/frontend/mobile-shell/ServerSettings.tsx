import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  defaultMobileServerUrl,
  loadMobileServer,
  normalizeServerUrl,
  saveMobileServer,
} from "@/lib/mobile-server";

function connectionError(error: unknown): string {
  const code = (error as { code?: string } | null)?.code;
  switch (code) {
    case "TIMEOUT":
      return "The server took too long to respond. Try again or check the address.";
    case "CERTIFICATE":
      return "Camply couldn't verify the server's certificate. Check the address or contact the server operator.";
    case "UNUSABLE_PAGE":
      return "This address didn't load a Camply page. Check the server address and try again.";
    case "RENDERER_EXITED":
      return "Camply closed unexpectedly. After reconnecting, check any scan changes before trying them again.";
    case "WEBVIEW_UNAVAILABLE":
      return "This device can't open Camply in the app. Open the server in your browser.";
    default:
      return "Camply couldn't connect to the server. Try again or check the address.";
  }
}

export function ServerSettings({
  openDeployment,
}: {
  openDeployment: (url: string) => Promise<void>;
}) {
  const [address, setAddress] = useState(defaultMobileServerUrl);
  const [saved, setSaved] = useState(defaultMobileServerUrl);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const launch = useRef(openDeployment);

  useEffect(() => {
    let active = true;
    async function start() {
      try {
        const server = await loadMobileServer();
        if (!active) return;
        if (server) {
          setAddress(server.url);
          setSaved(server.url);
          await launch.current(server.url);
        }
      } catch (cause) {
        if (active) setError(connectionError(cause));
      } finally {
        if (active) setBusy(false);
      }
    }
    void start();
    return () => {
      active = false;
    };
  }, []);

  async function connect(value: string) {
    setError("");
    let url: string;
    try {
      url = normalizeServerUrl(value);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Enter an HTTPS server address.",
      );
      return;
    }
    setBusy(true);
    try {
      if (url !== saved) {
        await saveMobileServer(url, "");
        setSaved(url);
      }
      setAddress(url);
      await openDeployment(url);
    } catch (cause) {
      setError(connectionError(cause));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void connect(address);
  }

  return (
    <main className="min-h-dvh bg-background px-6 py-12 text-foreground">
      <div className="mx-auto max-w-sm">
        <h1 className="font-serif text-2xl font-semibold">Camply server</h1>
        <form onSubmit={submit} className="mt-6 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="server-address">Server address</Label>
            <Input
              id="server-address"
              type="url"
              inputMode="url"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              className="min-h-11 text-base"
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              disabled={busy}
              required
            />
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {busy && (
            <p role="status" className="text-sm text-muted-foreground">
              Opening Camply…
            </p>
          )}
          <Button type="submit" className="min-h-11 w-full" disabled={busy}>
            {error && address === saved ? "Try again" : "Connect"}
          </Button>
          {saved !== defaultMobileServerUrl && (
            <Button
              type="button"
              variant="outline"
              className="min-h-11 w-full"
              onClick={() => void connect(defaultMobileServerUrl)}
              disabled={busy}
            >
              Restore {new URL(defaultMobileServerUrl).host}
            </Button>
          )}
          {error && (
            <Button asChild variant="link" className="min-h-11 w-full">
              <a href={saved} target="_blank" rel="noreferrer">
                Open in browser
              </a>
            </Button>
          )}
        </form>
      </div>
    </main>
  );
}
