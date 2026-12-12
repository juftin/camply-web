import { nativePushAvailable } from "@/lib/native-web-push";
import { isCapacitorNative } from "@/lib/web-push";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CopyButton } from "@/components/CopyButton";
import { WebPushSettings } from "@/components/WebPushSettings";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import {
  listWebPushSubscriptions,
  sendTestNotification,
  shouldRetryProtectedQuery,
  updateMe,
} from "@/lib/api";
import type {
  MeResponse,
  MeUpdateRequest,
  NotificationProvider,
} from "@/lib/structs";

export const NotificationSettings = ({
  user,
  refresh,
}: {
  user: MeResponse;
  refresh: () => Promise<void>;
}) => {
  const [provider, setProvider] = useState<NotificationProvider>(
    user.notification_provider ?? "pushover",
  );
  const [advancedOpen, setAdvancedOpen] = useState(
    Boolean(user.pushover_token) || user.notification_provider === "ntfy",
  );
  const [saveOnEnable, setSaveOnEnable] = useState(false);
  const nativeApp = isCapacitorNative();
  const [pushoverKey, setPushoverKey] = useState(user.pushover_token ?? "");
  const [topic, setTopic] = useState(
    user.ntfy_topic || `camply-${user.id.slice(0, 7)}`,
  );
  const publicServer = "https://ntfy.sh";
  const savedServer = user.ntfy_server_url?.replace(/\/+$/, "");
  const [serverChoice, setServerChoice] = useState<
    "default" | "ntfy.sh" | "custom"
  >(
    savedServer
      ? savedServer === publicServer
        ? "ntfy.sh"
        : "custom"
      : user.ntfy_default_subscription_url
        ? "default"
        : "ntfy.sh",
  );
  const [server, setServer] = useState(
    savedServer && savedServer !== publicServer ? savedServer : "",
  );
  const subscriptionServer =
    serverChoice === "default"
      ? user.ntfy_default_subscription_url || publicServer
      : serverChoice === "ntfy.sh"
        ? publicServer
        : server.trim();
  const [token, setToken] = useState(user.ntfy_access_token ?? "");

  const webPushQuery = useQuery({
    queryKey: ["me", "web-push", "subscriptions"],
    queryFn: listWebPushSubscriptions,
    enabled: provider === "web_push",
    retry: shouldRetryProtectedQuery,
  });
  const webPushSubscriptions = webPushQuery.data?.items ?? [];

  const settings: MeUpdateRequest =
    provider === "ntfy"
      ? {
          notification_provider: "ntfy",
          ntfy_topic: topic.trim(),
          ntfy_server_url:
            serverChoice === "default"
              ? null
              : serverChoice === "ntfy.sh"
                ? publicServer
                : server.trim(),
          ntfy_access_token: token.trim() || null,
        }
      : provider === "web_push"
        ? { notification_provider: "web_push" }
        : {
            notification_provider: "pushover",
            pushover_token: pushoverKey.trim() || null,
          };

  const mutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => updateMe(payload),
    onSuccess: refresh,
  });
  const testMutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => sendTestNotification(payload),
  });
  const currentTest =
    JSON.stringify(testMutation.variables) === JSON.stringify(settings);
  const currentSave =
    JSON.stringify(mutation.variables) === JSON.stringify(settings);
  const invalidNtfy =
    provider === "ntfy" &&
    (!topic.trim() || (serverChoice === "custom" && !server.trim()));
  const missingWebPushDevice =
    provider === "web_push" &&
    !webPushSubscriptions.some((item) => !item.expired_at);

  return (
    <section
      id="notifications"
      tabIndex={-1}
      className="min-w-0 scroll-mt-24 space-y-3 break-words"
    >
      <h2 className="text-lg font-semibold">Campsite alerts</h2>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="outline"
          aria-pressed={provider === "web_push"}
          className="min-h-11"
          onClick={() => {
            setProvider("web_push");
            setSaveOnEnable(true);
            setAdvancedOpen(false);
          }}
        >
          {nativeApp ? "Phone notifications" : "Browser notifications"}
        </Button>
        {!nativeApp && (
          <details className="w-full">
            <summary className="min-h-11 cursor-pointer py-2 text-sm font-medium text-primary-ink">
              Get alerts on your phone
            </summary>
            <div className="space-y-2 pb-2 text-sm text-muted-foreground">
              <p>
                The Camply app for iPhone and Android is still in testing. Add
                this site to your Home Screen to get alerts on your phone today.
              </p>
              <ul className="list-disc space-y-1 pl-5">
                <li>
                  iPhone or iPad: open this site in Safari, tap Share, then Add
                  to Home Screen.
                </li>
                <li>
                  Android: open this site in Chrome and choose Add to Home
                  screen or Install app from the menu.
                </li>
              </ul>
              <p>
                Open Camply from your Home Screen, sign in, and enable
                notifications in your profile.
              </p>
            </div>
          </details>
        )}
      </div>
      <details
        className="space-y-2"
        open={advancedOpen}
        onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}
      >
        <summary className="min-h-11 cursor-pointer py-2 text-sm font-medium text-primary-ink">
          Other notification options
        </summary>
        <Label htmlFor="notification-provider">Notification provider</Label>
        <select
          id="notification-provider"
          className="w-full rounded-md border border-input bg-background min-h-11 px-3 py-2 text-base sm:min-h-0 sm:text-sm"
          value={provider}
          onChange={(event) => {
            setProvider(event.target.value as NotificationProvider);
            setSaveOnEnable(false);
            setAdvancedOpen(true);
          }}
        >
          <option value="pushover">Pushover</option>
          <option value="ntfy">ntfy</option>
          <option value="web_push">
            {nativePushAvailable()
              ? "Push notifications"
              : "Browser notifications"}
          </option>
        </select>
        <p className="text-xs text-muted-foreground">
          Alerts are sent through your selected provider.
        </p>
        {provider === "pushover" && (
          <>
            <Label htmlFor="pushover-key">Pushover User Key</Label>
            <Input
              id="pushover-key"
              type="password"
              value={pushoverKey}
              onChange={(event) => setPushoverKey(event.target.value)}
              placeholder="Enter your Pushover user key"
            />
            <p className="text-xs text-muted-foreground">
              Find your user key in the Pushover app or at{" "}
              <a
                href="https://pushover.net"
                target="_blank"
                rel="noopener noreferrer"
                className="text-primary-ink hover:underline"
              >
                pushover.net
              </a>
              .
            </p>
          </>
        )}
        {provider === "ntfy" && (
          <>
            <Label htmlFor="ntfy-server-choice">ntfy server</Label>
            <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
              <select
                id="ntfy-server-choice"
                className="min-w-0 flex-1 rounded-md border border-input bg-background min-h-11 px-3 py-2 text-base sm:min-h-0 sm:text-sm"
                value={serverChoice}
                onChange={(event) => {
                  setToken("");
                  setServerChoice(
                    event.target.value as "default" | "ntfy.sh" | "custom",
                  );
                }}
              >
                {user.ntfy_default_subscription_url && (
                  <option value="default">
                    Configured server ({user.ntfy_default_subscription_url})
                  </option>
                )}
                <option value="ntfy.sh">ntfy.sh</option>
                <option value="custom">Enter your own server</option>
              </select>
              {serverChoice !== "custom" && (
                <CopyButton
                  label="Copy ntfy server URL"
                  value={subscriptionServer.replace(/\/+$/, "")}
                />
              )}
            </div>
            {serverChoice === "custom" && (
              <>
                <Label htmlFor="ntfy-server">Your ntfy server URL</Label>
                <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
                  <Input
                    id="ntfy-server"
                    className="min-w-0 flex-1"
                    type="url"
                    value={server}
                    onChange={(event) => {
                      setToken("");
                      setServer(event.target.value);
                    }}
                    placeholder="https://ntfy.example.com"
                  />
                  <CopyButton
                    label="Copy ntfy server URL"
                    value={subscriptionServer.replace(/\/+$/, "")}
                  />
                </div>
              </>
            )}
            <Label htmlFor="ntfy-topic">Your ntfy topic</Label>
            <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
              <Input
                id="ntfy-topic"
                className="min-w-0 flex-1"
                value={topic}
                onChange={(event) => setTopic(event.target.value)}
                maxLength={64}
              />
              <CopyButton label="Copy ntfy topic" value={topic.trim()} />
            </div>
            <p className="text-xs text-muted-foreground">
              Defaults to camply- followed by the first seven characters of your
              user ID, with a suffix if already taken. You can change it.
            </p>
            <p className="text-xs text-muted-foreground">
              In the ntfy app, subscribe using this server and topic, then send
              a test.
            </p>
            <Label htmlFor="ntfy-token">Access token (optional)</Label>
            <Input
              id="ntfy-token"
              type="password"
              autoComplete="off"
              value={token}
              onChange={(event) => setToken(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Use a token with publish permission for your selected server.
              Changing servers clears the token.
            </p>
          </>
        )}
      </details>
      {provider === "web_push" && (
        <WebPushSettings
          subscriptions={webPushSubscriptions}
          nativeAccount={user.id}
          isLoading={webPushQuery.isLoading}
          loadError={webPushQuery.error}
          savedProvider={user.notification_provider ?? "pushover"}
          onEnabled={
            saveOnEnable && user.notification_provider !== "web_push"
              ? async () => {
                  await mutation.mutateAsync({
                    notification_provider: "web_push",
                  });
                }
              : undefined
          }
        />
      )}
      <div
        className="space-y-2"
        hidden={!advancedOpen && provider !== "web_push"}
      >
        <div className="flex flex-wrap gap-2 [&>button]:min-h-11 [&>button]:whitespace-normal sm:[&>button]:min-h-0">
          <Button
            size="sm"
            disabled={
              mutation.isPending || testMutation.isPending || invalidNtfy
            }
            onClick={() => mutation.mutate(settings)}
          >
            Save notification settings
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={
              mutation.isPending ||
              testMutation.isPending ||
              invalidNtfy ||
              missingWebPushDevice ||
              (provider === "pushover" && !pushoverKey.trim())
            }
            onClick={() => testMutation.mutate(settings)}
          >
            {testMutation.isPending
              ? "Sending test…"
              : "Send test notification"}
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Send a test using the settings above without saving them.
        </p>
        {currentTest && testMutation.isSuccess && (
          <p role="status">Test notification sent. Check your device.</p>
        )}
        {currentTest && testMutation.isError && (
          <p role="alert">{testMutation.error.message}</p>
        )}
        {currentSave && mutation.isSuccess && (
          <p role="status">Notification settings updated.</p>
        )}
        {currentSave && mutation.isError && (
          <p role="alert">
            {provider === "ntfy"
              ? "Could not save notification settings. Check your settings and choose an unused topic."
              : "Could not save notification settings. Try saving again."}
          </p>
        )}
      </div>
    </section>
  );
};
