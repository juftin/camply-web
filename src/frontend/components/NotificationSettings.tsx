import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bell, Info, Radio, Smartphone } from "lucide-react";
import { CopyButton } from "@/components/CopyButton";
import { WebPushSettings } from "@/components/WebPushSettings";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  listWebPushSubscriptions,
  sendTestNotification,
  shouldRetryProtectedQuery,
  updateMe,
} from "@/lib/api";
import {
  countActiveWebPushByType,
  getNotificationStatusSummary,
  summarizeWebPushEnrollments,
} from "@/lib/notifications";
import type {
  MeResponse,
  MeUpdateRequest,
  NotificationProvider,
  WebPushSubscriptionItem,
} from "@/lib/structs";
import { cn } from "@/lib/utils";
import { getWebPushSupportState, isCapacitorNative } from "@/lib/web-push";

export interface NotificationSettingsProps {
  user: MeResponse;
  refresh: () => Promise<void>;
  mode?: "manage" | "onboarding";
  canTest?: boolean;
  testDisabledReason?: string;
  onConfigured?: () => void;
}

function isConfiguredPayload(
  payload: MeUpdateRequest,
  webPushSubscriptions: WebPushSubscriptionItem[],
): boolean {
  if (payload.notification_provider === "web_push") {
    return webPushSubscriptions.some((item) => !item.expired_at);
  }
  if (payload.notification_provider === "ntfy") {
    return Boolean(payload.ntfy_topic?.trim());
  }
  return Boolean(payload.pushover_token?.trim());
}

export const NotificationSettings = ({
  user,
  refresh,
  mode = "manage",
  canTest = true,
  testDisabledReason,
  onConfigured,
}: NotificationSettingsProps) => {
  const nativeApp = isCapacitorNative();
  const [supportState] = useState(() => getWebPushSupportState());
  const [provider, setProvider] = useState<NotificationProvider>(() => {
    if (
      user.notifications_configured === false &&
      (user.notification_provider ?? "pushover") === "pushover"
    ) {
      return "web_push";
    }
    return user.notification_provider ?? "pushover";
  });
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
    onSuccess: async (_data, payload) => {
      await refresh();
      if (isConfiguredPayload(payload, webPushSubscriptions)) {
        onConfigured?.();
      }
    },
  });
  const testMutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => sendTestNotification(payload),
  });

  const handleWebPushEnabled = async () => {
    if (user.notification_provider !== "web_push") {
      await updateMe({ notification_provider: "web_push" });
    }
    await refresh();
    onConfigured?.();
  };

  const liveWebPushSubscriptions = webPushQuery.isSuccess
    ? webPushSubscriptions
    : undefined;
  const webPushCounts = liveWebPushSubscriptions
    ? countActiveWebPushByType(liveWebPushSubscriptions)
    : {
        mobileApp: user.active_mobile_app_push_count ?? 0,
        pwa: user.active_pwa_push_count ?? 0,
        browser: user.active_browser_push_count ?? 0,
        total: user.active_web_push_count ?? 0,
      };
  const webPushSummary = summarizeWebPushEnrollments(webPushCounts);
  const statusSummary = getNotificationStatusSummary(
    user,
    nativeApp,
    liveWebPushSubscriptions,
  );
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
  const showSaveButton =
    provider !== "web_push" ||
    (user.notification_provider ?? "pushover") !== "web_push";

  const channels: ReadonlyArray<{
    id: NotificationProvider;
    title: string;
    description: string;
    badge?: string;
    badgeVariant?: "secondary" | "success";
    note?: string;
    icon: typeof Bell;
  }> = [
    {
      id: "web_push",
      title: nativeApp ? "Phone notifications" : "Browser & phone",
      description:
        "Instant alerts in the Camply Mobile App, installed PWA, or browser. No extra account needed.",
      badge: webPushSummary.hasAny
        ? webPushSummary.compactBadge
        : "Recommended",
      badgeVariant: webPushSummary.hasAny ? "success" : "secondary",
      icon: Bell,
    },
    {
      id: "ntfy",
      title: "ntfy",
      description:
        "Free, open-source push alerts via the ntfy app or your own server.",
      icon: Radio,
    },
    {
      id: "pushover",
      title: "Pushover",
      description: "Push alerts delivered to your Pushover account.",
      note:
        user.pushover_configured === false
          ? "Not configured on this server"
          : undefined,
      icon: Smartphone,
    },
  ];

  return (
    <section
      id="notifications"
      tabIndex={-1}
      className="min-w-0 scroll-mt-24 space-y-5 break-words"
    >
      {(mode === "manage" || statusSummary.configured) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border bg-muted/40 px-4 py-3 text-sm">
          <div className="min-w-0 space-y-0.5">
            <p className="font-medium text-foreground">Current delivery</p>
            <p className="text-xs text-muted-foreground break-words">
              {statusSummary.detail}
            </p>
          </div>
          <Badge variant={statusSummary.configured ? "success" : "warning"}>
            {statusSummary.badgeLabel}
          </Badge>
        </div>
      )}

      <fieldset className="space-y-3">
        <legend className="text-sm font-medium text-foreground">
          Notification channel
        </legend>
        <div
          role="radiogroup"
          aria-label="Notification channel"
          className="grid gap-2.5 sm:grid-cols-3"
        >
          {channels.map(
            ({
              id,
              title,
              description,
              badge,
              badgeVariant,
              note,
              icon: Icon,
            }) => {
              const selected = provider === id;
              return (
                <label
                  key={id}
                  className={cn(
                    "relative flex min-h-11 cursor-pointer flex-col gap-1.5 rounded-md border p-3.5 text-left transition-colors",
                    selected
                      ? "border-primary bg-accent/40 text-foreground"
                      : "border-border bg-background hover:bg-muted/40",
                    "has-[:focus-visible]:outline-none has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring has-[:focus-visible]:ring-offset-2",
                  )}
                >
                  <input
                    type="radio"
                    name="notification-channel"
                    value={id}
                    checked={selected}
                    onChange={() => setProvider(id)}
                    className="absolute inset-0 z-10 h-full w-full cursor-pointer opacity-0"
                  />
                  <span className="flex items-start justify-between gap-2">
                    <span className="flex items-center gap-2 font-medium text-sm text-foreground">
                      <Icon
                        aria-hidden="true"
                        className="h-4 w-4 shrink-0 text-primary-ink"
                      />
                      {title}
                    </span>
                    <span
                      aria-hidden="true"
                      className={cn(
                        "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border",
                        selected
                          ? "border-primary bg-primary"
                          : "border-muted-foreground/50 bg-background",
                      )}
                    >
                      {selected && (
                        <span className="h-1.5 w-1.5 rounded-full bg-brand-foreground" />
                      )}
                    </span>
                  </span>
                  {badge && (
                    <Badge
                      variant={badgeVariant ?? "secondary"}
                      className="w-fit text-[11px]"
                    >
                      {badge}
                    </Badge>
                  )}
                  <span className="text-xs leading-relaxed text-muted-foreground">
                    {description}
                  </span>
                  {note && (
                    <span className="text-xs font-medium text-muted-foreground">
                      {note}
                    </span>
                  )}
                </label>
              );
            },
          )}
        </div>
      </fieldset>

      <div className="space-y-4 border-t pt-5">
        {provider === "web_push" && (
          <>
            <WebPushSettings
              subscriptions={webPushSubscriptions}
              nativeAccount={user.id}
              isLoading={webPushQuery.isLoading}
              loadError={webPushQuery.error}
              savedProvider={user.notification_provider ?? "pushover"}
              onEnabled={handleWebPushEnabled}
              onSubscriptionsChanged={refresh}
            />
            {!nativeApp &&
              supportState !== "ios_needs_install" &&
              webPushCounts.mobileApp === 0 && (
                <details className="rounded-md border bg-muted/20 px-3">
                  <summary className="min-h-11 cursor-pointer py-2.5 text-sm font-medium text-primary-ink">
                    Get alerts on your phone
                  </summary>
                  <div className="space-y-2 pb-3 text-sm text-muted-foreground">
                    <p>
                      The Camply app for iPhone and Android is still in testing.
                      Add this site to your Home Screen to get alerts on your
                      phone today.
                    </p>
                    <ul className="list-disc space-y-1 pl-5">
                      <li>
                        iPhone or iPad: open this site in Safari, tap Share,
                        then Add to Home Screen.
                      </li>
                      <li>
                        Android: open this site in Chrome and choose Add to Home
                        screen or Install app from the menu.
                      </li>
                    </ul>
                    <p>
                      Open Camply from your Home Screen, sign in, and enable
                      notifications here.
                    </p>
                  </div>
                </details>
              )}
          </>
        )}

        {provider === "ntfy" && (
          <div className="space-y-3">
            <div className="space-y-1.5">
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
            </div>

            {serverChoice === "custom" && (
              <div className="space-y-1.5">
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
              </div>
            )}

            <div className="space-y-1.5">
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
                Defaults to camply- followed by the first seven characters of
                your user ID, with a suffix if already taken. You can change it.
              </p>
              <p className="text-xs text-muted-foreground">
                In the ntfy app, subscribe using this server and topic, then
                send a test.
              </p>
            </div>

            <div className="space-y-1.5">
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
            </div>
          </div>
        )}

        {provider === "pushover" && (
          <div className="space-y-3">
            {user.pushover_configured === false && (
              <div
                role="note"
                className="flex items-start gap-2 rounded-md border bg-muted/40 p-3 text-xs text-muted-foreground"
              >
                <Info
                  aria-hidden="true"
                  className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink"
                />
                <p>
                  Pushover is not configured on this server. Choose Browser
                  &amp; phone or ntfy, or ask your instance administrator to add
                  a Pushover application token.
                </p>
              </div>
            )}
            <div className="space-y-1.5">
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
                  className="text-primary-ink underline underline-offset-2"
                >
                  pushover.net
                </a>
                .
              </p>
            </div>
          </div>
        )}
      </div>

      <div className="space-y-2 border-t pt-4">
        <div className="flex flex-wrap gap-2 [&>button]:min-h-11 [&>button]:whitespace-normal sm:[&>button]:min-h-0">
          {showSaveButton && (
            <Button
              size="sm"
              disabled={
                mutation.isPending || testMutation.isPending || invalidNtfy
              }
              onClick={() => mutation.mutate(settings)}
            >
              {mutation.isPending ? "Saving…" : "Save notification settings"}
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={
              mutation.isPending ||
              testMutation.isPending ||
              !canTest ||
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
          {!canTest && testDisabledReason
            ? testDisabledReason
            : "Send a test using the settings above without saving them."}
        </p>
        {currentTest && testMutation.isSuccess && (
          <p role="status" className="text-sm text-foreground">
            Test notification sent. Check your device.
          </p>
        )}
        {currentTest && testMutation.isError && (
          <p role="alert" className="text-sm text-destructive">
            {testMutation.error.message}
          </p>
        )}
        {currentSave && mutation.isSuccess && (
          <p role="status" className="text-sm text-foreground">
            Notification settings updated.
          </p>
        )}
        {currentSave && mutation.isError && (
          <p role="alert" className="text-sm text-destructive">
            {provider === "ntfy"
              ? "Could not save notification settings. Check your settings and choose an unused topic."
              : "Could not save notification settings. Try saving again."}
          </p>
        )}
      </div>
    </section>
  );
};
