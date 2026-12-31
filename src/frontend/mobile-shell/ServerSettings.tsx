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
  subscribeReturnToDeployment,
}: {
  openDeployment: (url: string) => Promise<void>;
  subscribeReturnToDeployment?: (handler: () => void) => () => void;
}) {
  const [address, setAddress] = useState(defaultMobileServerUrl);
  const [saved, setSaved] = useState(defaultMobileServerUrl);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const launch = useRef(openDeployment);
  const returnHandler = useRef<() => void>(() => {});

  useEffect(() => {
    let active = true;
    async function start() {
      try {
        const server = await loadMobileServer();
        if (!active) return;
        if (server) {
          setAddress(server);
          setSaved(server);
          await launch.current(server);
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
        await saveMobileServer(url);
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

  useEffect(() => {
    returnHandler.current = () => {
      if (busy) return;
      void connect(saved);
    };
  });

  useEffect(() => {
    if (!subscribeReturnToDeployment) return;
    return subscribeReturnToDeployment(() => {
      returnHandler.current();
    });
  }, [subscribeReturnToDeployment]);

  const defaultHost = new URL(defaultMobileServerUrl).host;

  return (
    <main className="flex min-h-dvh items-center justify-center bg-black/80 px-4 py-12 text-foreground">
      <div className="grid max-h-[calc(100dvh-2rem)] w-full max-w-lg gap-4 overflow-y-auto rounded-lg border bg-background p-6 shadow-lg">
        <div
          data-dialog-header=""
          className="flex flex-col space-y-1.5 text-center sm:text-left"
        >
          <h1 className="font-serif text-lg font-semibold leading-none tracking-tight">
            Server settings
          </h1>
          <p className="text-sm text-muted-foreground">
            Switching servers starts a new app session.
          </p>
        </div>
        <p
          role="note"
          className="rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm"
        >
          Connecting to a self-hosted deployment of camply? Enter your server
          address here, otherwise you can leave this setting alone.
        </p>
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="server-address">Server URL</Label>
            <Input
              id="server-address"
              type="url"
              inputMode="url"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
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
          <div
            data-dialog-footer=""
            className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end max-sm:[&>button]:min-h-11"
          >
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => void connect(defaultMobileServerUrl)}
            >
              Use {defaultHost}
            </Button>
            <Button type="submit" disabled={busy}>
              {error && address === saved ? "Try again" : "Connect"}
            </Button>
          </div>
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
