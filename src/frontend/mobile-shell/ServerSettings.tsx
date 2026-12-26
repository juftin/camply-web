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

  const defaultHost = new URL(defaultMobileServerUrl).host;

  return (
    <main className="flex min-h-dvh items-center justify-center bg-background px-4 py-12 text-foreground">
      <div className="w-full max-w-sm rounded-lg border bg-card p-6 shadow-lg">
        <div className="space-y-1.5 text-center">
          <h1 className="font-serif text-lg font-semibold leading-none tracking-tight">
            Server settings
          </h1>
          <p className="text-sm text-muted-foreground">
            Switching servers starts a new app session.
          </p>
        </div>
        <p
          role="note"
          className="mt-4 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm"
        >
          Connecting to a self-hosted deployment of camply? Enter your server
          address here, otherwise you can leave this setting alone.
        </p>
        <form onSubmit={submit} className="mt-4 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="server-address">Server URL</Label>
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
          <div className="flex flex-col gap-2">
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
                Use {defaultHost}
              </Button>
            )}
            {error && (
              <Button asChild variant="link" className="min-h-11 w-full">
                <a href={saved} target="_blank" rel="noreferrer">
                  Open in browser
                </a>
              </Button>
            )}
          </div>
        </form>
      </div>
    </main>
  );
}
