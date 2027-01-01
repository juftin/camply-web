import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp, Globe, Radio, Smartphone } from "lucide-react";
import { CopyButton } from "@/components/CopyButton";
import { WebPushSettings } from "@/components/WebPushSettings";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  listWebPushSubscriptions,
  sendTestNotification,
  shouldRetryProtectedQuery,
  updateMe,
} from "@/lib/api";
import {
  countActiveWebPushByType,
  getEnabledProviders,
  getNotificationStatusSummary,
  hasNtfyAccessToken,
  hasPushoverToken,
  isProviderDeliverable,
  summarizeWebPushEnrollments,
  toggleNotificationProvider,
} from "@/lib/notifications";
import type {
  MeResponse,
  MeUpdateRequest,
  NotificationProvider,
  NotificationTestRequest,
  PushoverAppTokenSource,
} from "@/lib/structs";
import { getWebPushSupportState } from "@/lib/web-push";
import { hasHostedNativeShell } from "@/lib/hosted-native";

function NotificationDisclosure({
  method,
  expanded,
  onClick,
}: {
  method: string;
  expanded: boolean;
  onClick: () => void;
}) {
  const Chevron = expanded ? ChevronUp : ChevronDown;

  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      className="min-h-11 sm:min-h-0"
      aria-expanded={expanded}
      aria-label={expanded ? `Hide ${method} settings` : `Configure ${method}`}
      onClick={onClick}
    >
      {expanded ? "Hide" : "Configure"}
      <Chevron aria-hidden="true" className="ml-1 h-3.5 w-3.5" />
    </Button>
  );
}

export interface NotificationSettingsProps {
  user: MeResponse;
  refresh: () => Promise<void>;
  mode?: "manage" | "onboarding";
  canTest?: boolean;
  testDisabledReason?: string;
  onConfigured?: () => void;
}

export const NotificationSettings = ({
  user,
  refresh,
  mode = "manage",
  canTest = true,
  testDisabledReason,
  onConfigured,
}: NotificationSettingsProps) => {
  const nativeApp = hasHostedNativeShell();
  const [supportState] = useState(() => getWebPushSupportState());
  const enabledProviders = getEnabledProviders(user);
  const mobileAppEnabled = enabledProviders.includes("mobile_app");
  const webPushEnabled = enabledProviders.includes("web_push");
  const ntfyEnabled = enabledProviders.includes("ntfy");
  const pushoverEnabled = enabledProviders.includes("pushover");

  const [mobileAppExpanded, setMobileAppExpanded] = useState(false);
  const [webPushExpanded, setWebPushExpanded] = useState(false);
  const [ntfyExpanded, setNtfyExpanded] = useState(false);
  const [pushoverExpanded, setPushoverExpanded] = useState(false);

  const pushoverTokenSaved = hasPushoverToken(user);
  const savedPushoverDeliverable = isProviderDeliverable(user, "pushover");
  const serverPushoverAvailable = user.pushover_configured !== false;
  const [draftAppTokenSource, setDraftAppTokenSource] =
    useState<PushoverAppTokenSource | null>(null);
  const pushoverAppTokenSource = serverPushoverAvailable
    ? (draftAppTokenSource ?? user.pushover_app_token_source ?? "server")
    : "personal";
  const [appToken, setAppToken] = useState("");
  const [appTokenCleared, setAppTokenCleared] = useState(false);
  const hasSavedAppToken =
    user.pushover_app_token_configured && !appTokenCleared;
  const ntfyTokenSaved = hasNtfyAccessToken(user);
  const [pushoverKey, setPushoverKey] = useState("");
  const [pushoverKeyCleared, setPushoverKeyCleared] = useState(false);
  const [topic, setTopic] = useState(
    user.ntfy_topic || `camply-${user.id.slice(0, 7)}`,
  );
  const publicServer = "https://ntfy.sh";
  const savedServer = user.ntfy_server_url?.replace(/\/+$/, "");
  const initialServerChoice: "default" | "ntfy.sh" | "custom" = savedServer
    ? savedServer === publicServer
      ? "ntfy.sh"
      : "custom"
    : user.ntfy_default_subscription_url
      ? "default"
      : "ntfy.sh";
  const [serverChoice, setServerChoice] = useState<
    "default" | "ntfy.sh" | "custom"
  >(initialServerChoice);
  const [server, setServer] = useState(
    savedServer && savedServer !== publicServer ? savedServer : "",
  );
  const subscriptionServer =
    serverChoice === "default"
      ? user.ntfy_default_subscription_url || publicServer
      : serverChoice === "ntfy.sh"
        ? publicServer
        : server.trim();
  const [token, setToken] = useState("");
  const [ntfyTokenCleared, setNtfyTokenCleared] = useState(false);
  const serverChanged =
    serverChoice !== initialServerChoice ||
    (serverChoice === "custom" &&
      server.trim().replace(/\/+$/, "") !== (savedServer ?? ""));
  const hasSavedNtfyToken =
    ntfyTokenSaved && !ntfyTokenCleared && !serverChanged;
  const hasSavedPushoverKey = pushoverTokenSaved && !pushoverKeyCleared;

  const webPushQuery = useQuery({
    queryKey: ["me", "web-push", "subscriptions"],
    queryFn: listWebPushSubscriptions,
    retry: shouldRetryProtectedQuery,
  });
  const webPushSubscriptions = webPushQuery.data?.items ?? [];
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
  const browserPwaCount = webPushCounts.pwa + webPushCounts.browser;
  const browserPwaSummary = summarizeWebPushEnrollments({
    mobileApp: 0,
    pwa: webPushCounts.pwa,
    browser: webPushCounts.browser,
  });
  const statusSummary = getNotificationStatusSummary(
    user,
    nativeApp,
    liveWebPushSubscriptions,
  );

  const ntfySettings: NotificationTestRequest = {
    notification_provider: "ntfy",
    ntfy_topic: topic.trim(),
    ntfy_server_url:
      serverChoice === "default"
        ? null
        : serverChoice === "ntfy.sh"
          ? publicServer
          : server.trim(),
    ...(token.trim()
      ? { ntfy_access_token: token.trim() }
      : ntfyTokenCleared || serverChanged
        ? { ntfy_access_token: null }
        : {}),
  };
  const pushoverAppSettings = {
    pushover_app_token_source: pushoverAppTokenSource,
    ...(pushoverAppTokenSource === "personal" &&
    (appToken.trim() || appTokenCleared)
      ? { pushover_app_token: appToken.trim() || null }
      : {}),
  };
  const pushoverSettings: NotificationTestRequest = {
    notification_provider: "pushover",
    ...pushoverAppSettings,
    ...(pushoverKey.trim() ? { pushover_token: pushoverKey.trim() } : {}),
  };

  const toggleMutation = useMutation({
    mutationFn: ({
      provider,
      enabled,
    }: {
      provider: NotificationProvider;
      enabled: boolean;
    }) =>
      updateMe({
        notification_providers: toggleNotificationProvider(
          enabledProviders,
          provider,
          enabled,
        ),
      }),
    onSuccess: async (_data, vars) => {
      await refresh();
      if (vars.enabled) {
        if (
          vars.provider === "ntfy" &&
          Boolean(user.ntfy_topic?.trim() || topic.trim())
        ) {
          onConfigured?.();
        } else if (vars.provider === "pushover" && savedPushoverDeliverable) {
          onConfigured?.();
        }
      }
    },
  });

  const ntfySaveMutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => updateMe(payload),
    onSuccess: async (_data, payload) => {
      setToken("");
      setNtfyTokenCleared(false);
      await refresh();
      if (payload.ntfy_topic?.trim()) {
        onConfigured?.();
      }
    },
  });

  const pushoverSaveMutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => updateMe(payload),
    onSuccess: async (_data, payload) => {
      setPushoverKey("");
      setPushoverKeyCleared(false);
      setAppToken("");
      setAppTokenCleared(false);
      await refresh();
      setDraftAppTokenSource(null);
      if (payload.notification_providers?.includes("pushover")) {
        onConfigured?.();
      }
    },
  });

  const mobileAppTestMutation = useMutation({
    mutationFn: () =>
      sendTestNotification({ notification_provider: "mobile_app" }),
  });
  const webPushTestMutation = useMutation({
    mutationFn: () =>
      sendTestNotification({ notification_provider: "web_push" }),
  });
  const ntfyTestMutation = useMutation({
    mutationFn: (payload: NotificationTestRequest) =>
      sendTestNotification(payload),
  });
  const pushoverTestMutation = useMutation({
    mutationFn: (payload: NotificationTestRequest) =>
      sendTestNotification(payload),
  });

  const handleWebPushEnabled = async () => {
    await refresh();
    onConfigured?.();
  };

  const invalidNtfy =
    !topic.trim() || (serverChoice === "custom" && !server.trim());
  const currentNtfySavePayload: MeUpdateRequest = {
    notification_providers: toggleNotificationProvider(
      enabledProviders,
      "ntfy",
      true,
    ),
    ntfy_topic: topic.trim(),
    ntfy_server_url: ntfySettings.ntfy_server_url,
    ...(token.trim()
      ? { ntfy_access_token: token.trim() }
      : ntfyTokenCleared || serverChanged
        ? { ntfy_access_token: null }
        : {}),
  };
  const currentNtfySave =
    JSON.stringify(ntfySaveMutation.variables) ===
    JSON.stringify(currentNtfySavePayload);
  const currentNtfyTest =
    JSON.stringify(ntfyTestMutation.variables) === JSON.stringify(ntfySettings);

  const canSendPushover =
    (Boolean(pushoverKey.trim()) || hasSavedPushoverKey) &&
    (pushoverAppTokenSource === "server" ||
      Boolean(appToken.trim()) ||
      hasSavedAppToken);
  const currentPushoverSavePayload: MeUpdateRequest = {
    ...pushoverAppSettings,
    notification_providers: toggleNotificationProvider(
      enabledProviders,
      "pushover",
      Boolean(canSendPushover),
    ),
    ...(pushoverKey.trim()
      ? { pushover_token: pushoverKey.trim() }
      : pushoverKeyCleared || !pushoverTokenSaved
        ? { pushover_token: null }
        : {}),
  };
  const currentPushoverTest =
    JSON.stringify(pushoverTestMutation.variables) ===
    JSON.stringify(pushoverSettings);

  const handleNtfyToggle = (checked: boolean) => {
    if (checked) setNtfyExpanded(true);
    toggleMutation.mutate({ provider: "ntfy", enabled: checked });
  };

  const handlePushoverToggle = (checked: boolean) => {
    if (checked) {
      setPushoverExpanded(true);
      if (!savedPushoverDeliverable) {
        return;
      }
    }
    toggleMutation.mutate({ provider: "pushover", enabled: checked });
  };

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
          <Badge
            variant={
              statusSummary.configured
                ? "success"
                : statusSummary.badgeLabel === "Paused"
                  ? "secondary"
                  : "warning"
            }
          >
            {statusSummary.badgeLabel}
          </Badge>
        </div>
      )}

      <p className="text-xs text-muted-foreground">
        Enable one or more methods — camply alerts all active channels and
        devices at once.
      </p>

      {toggleMutation.isError && (
        <p role="alert" className="text-sm text-destructive">
          Could not update notification methods. Try again.
        </p>
      )}

      {/* Mobile App */}
      <section
        aria-label="Mobile App notifications"
        className="min-w-0 rounded-md border"
      >
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 p-4">
          <div className="contents sm:block sm:min-w-0 sm:flex-1 sm:space-y-1">
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                <Smartphone
                  aria-hidden="true"
                  className="h-4 w-4 shrink-0 text-primary-ink"
                />
                Mobile App
              </h2>
              {webPushCounts.mobileApp > 0 && (
                <Badge variant={mobileAppEnabled ? "success" : "secondary"}>
                  {mobileAppEnabled
                    ? `${webPushCounts.mobileApp} enrolled`
                    : "Paused"}
                </Badge>
              )}
            </div>
            <p className="order-last w-full text-xs text-muted-foreground">
              Push alerts delivered in the Camply iOS or Android app.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <NotificationDisclosure
              method="Mobile App"
              expanded={mobileAppExpanded}
              onClick={() => setMobileAppExpanded((prev) => !prev)}
            />
            <div className="flex min-h-11 items-center sm:min-h-0">
              <Switch
                aria-label="Enable Mobile App notifications"
                checked={mobileAppEnabled}
                disabled={toggleMutation.isPending}
                onCheckedChange={(checked) => {
                  if (checked) setMobileAppExpanded(true);
                  toggleMutation.mutate({
                    provider: "mobile_app",
                    enabled: checked,
                  });
                }}
              />
            </div>
          </div>
        </div>

        {/* Keep push settings mounted so device reconciliation continues while hidden. */}
        <div hidden={!mobileAppExpanded} className="space-y-4 border-t p-4">
          <WebPushSettings
            scope="mobile_app"
            subscriptions={webPushSubscriptions}
            nativeAccount={user.id}
            isLoading={webPushQuery.isLoading}
            loadError={webPushQuery.error}
            isEnabled={mobileAppEnabled}
            onEnabled={handleWebPushEnabled}
            onSubscriptionsChanged={refresh}
            canTest={canTest}
            testDisabledReason={testDisabledReason}
            onSendTest={() => mobileAppTestMutation.mutate()}
            isTesting={mobileAppTestMutation.isPending}
            testSuccess={mobileAppTestMutation.isSuccess}
            testError={
              mobileAppTestMutation.isError
                ? mobileAppTestMutation.error.message
                : null
            }
          />
        </div>
      </section>

      {/* Browser & PWA */}
      <section
        aria-label="Browser & PWA notifications"
        className="min-w-0 rounded-md border"
      >
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 p-4">
          <div className="contents sm:block sm:min-w-0 sm:flex-1 sm:space-y-1">
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                <Globe
                  aria-hidden="true"
                  className="h-4 w-4 shrink-0 text-primary-ink"
                />
                Browser &amp; PWA
              </h2>
              {browserPwaCount > 0 ? (
                <Badge variant={webPushEnabled ? "success" : "secondary"}>
                  {webPushEnabled ? browserPwaSummary.compactBadge : "Paused"}
                </Badge>
              ) : (
                <Badge variant="secondary">Recommended</Badge>
              )}
            </div>
            <p className="order-last w-full text-xs text-muted-foreground">
              Instant Web Push alerts in your browser or installed Home Screen
              app. No extra account needed.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <NotificationDisclosure
              method="Browser & PWA"
              expanded={webPushExpanded}
              onClick={() => setWebPushExpanded((prev) => !prev)}
            />
            <div className="flex min-h-11 items-center sm:min-h-0">
              <Switch
                aria-label="Enable Browser & PWA notifications"
                checked={webPushEnabled}
                disabled={toggleMutation.isPending}
                onCheckedChange={(checked) => {
                  if (checked) setWebPushExpanded(true);
                  toggleMutation.mutate({
                    provider: "web_push",
                    enabled: checked,
                  });
                }}
              />
            </div>
          </div>
        </div>

        <div hidden={!webPushExpanded} className="space-y-4 border-t p-4">
          <WebPushSettings
            scope="web_push"
            subscriptions={webPushSubscriptions}
            nativeAccount={user.id}
            isLoading={webPushQuery.isLoading}
            loadError={webPushQuery.error}
            isEnabled={webPushEnabled}
            onEnabled={handleWebPushEnabled}
            onSubscriptionsChanged={refresh}
            canTest={canTest}
            testDisabledReason={testDisabledReason}
            onSendTest={() => webPushTestMutation.mutate()}
            isTesting={webPushTestMutation.isPending}
            testSuccess={webPushTestMutation.isSuccess}
            testError={
              webPushTestMutation.isError
                ? webPushTestMutation.error.message
                : null
            }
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
                      iPhone or iPad: open this site in Safari, tap Share, then
                      Add to Home Screen.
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
        </div>
      </section>

      {/* ntfy */}
      <section
        aria-label="ntfy notifications"
        className="min-w-0 rounded-md border"
      >
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 p-4">
          <div className="contents sm:block sm:min-w-0 sm:flex-1 sm:space-y-1">
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                <Radio
                  aria-hidden="true"
                  className="h-4 w-4 shrink-0 text-primary-ink"
                />
                ntfy
              </h2>
              {ntfyEnabled && Boolean(user.ntfy_topic?.trim()) && (
                <Badge variant="success">Active</Badge>
              )}
            </div>
            <p className="order-last w-full text-xs text-muted-foreground">
              Free, open-source push alerts via the ntfy app or your own server.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <NotificationDisclosure
              method="ntfy"
              expanded={ntfyExpanded}
              onClick={() => setNtfyExpanded((prev) => !prev)}
            />
            <div className="flex min-h-11 items-center sm:min-h-0">
              <Switch
                aria-label="Enable ntfy notifications"
                checked={ntfyEnabled}
                disabled={toggleMutation.isPending}
                onCheckedChange={handleNtfyToggle}
              />
            </div>
          </div>
        </div>

        {ntfyExpanded && (
          <div className="space-y-3 border-t p-4">
            <div className="space-y-1.5">
              <Label htmlFor="ntfy-server-choice">ntfy server</Label>
              <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
                <select
                  id="ntfy-server-choice"
                  className="min-w-0 flex-1 rounded-md border border-input bg-background min-h-11 px-3 py-2 text-base sm:min-h-0 sm:text-sm"
                  value={serverChoice}
                  onChange={(event) => {
                    setToken("");
                    setNtfyTokenCleared(false);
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
                      setNtfyTokenCleared(false);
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
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="ntfy-token">Access token (optional)</Label>
                {hasSavedNtfyToken && !token.trim() && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-auto px-2 py-0.5 text-xs text-muted-foreground hover:text-destructive"
                    onClick={() => setNtfyTokenCleared(true)}
                  >
                    Clear saved token
                  </Button>
                )}
              </div>
              <Input
                id="ntfy-token"
                type="password"
                autoComplete="off"
                value={token}
                placeholder={
                  hasSavedNtfyToken
                    ? "Saved (leave blank to keep)"
                    : ntfyTokenCleared
                      ? "Will be cleared on save"
                      : undefined
                }
                onChange={(event) => {
                  setToken(event.target.value);
                  setNtfyTokenCleared(false);
                }}
              />
              <p className="text-xs text-muted-foreground">
                Use a token with publish permission for your selected server.
                Changing servers clears the token.
              </p>
            </div>

            <div className="space-y-2 border-t pt-3">
              <div className="flex flex-wrap gap-2 [&>button]:min-h-11 [&>button]:whitespace-normal sm:[&>button]:min-h-0">
                <Button
                  type="button"
                  size="sm"
                  disabled={
                    ntfySaveMutation.isPending ||
                    ntfyTestMutation.isPending ||
                    invalidNtfy
                  }
                  onClick={() =>
                    ntfySaveMutation.mutate(currentNtfySavePayload)
                  }
                >
                  {ntfySaveMutation.isPending
                    ? "Saving…"
                    : "Save ntfy settings"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={
                    ntfySaveMutation.isPending ||
                    ntfyTestMutation.isPending ||
                    !canTest ||
                    invalidNtfy
                  }
                  onClick={() => ntfyTestMutation.mutate(ntfySettings)}
                >
                  {ntfyTestMutation.isPending
                    ? "Sending test…"
                    : "Send test notification"}
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">
                {!canTest && testDisabledReason
                  ? testDisabledReason
                  : "Send a test using these ntfy settings without saving them."}
              </p>
              {currentNtfyTest && ntfyTestMutation.isSuccess && (
                <p role="status" className="text-sm text-foreground">
                  Test notification sent. Check your device.
                </p>
              )}
              {currentNtfyTest && ntfyTestMutation.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {ntfyTestMutation.error.message}
                </p>
              )}
              {currentNtfySave && ntfySaveMutation.isSuccess && (
                <p role="status" className="text-sm text-foreground">
                  ntfy settings updated.
                </p>
              )}
              {currentNtfySave && ntfySaveMutation.isError && (
                <p role="alert" className="text-sm text-destructive">
                  Could not save ntfy settings. Check your settings and choose
                  an unused topic.
                </p>
              )}
            </div>
          </div>
        )}
      </section>

      {/* Pushover */}
      <section
        aria-label="Pushover notifications"
        className="min-w-0 rounded-md border"
      >
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 p-4">
          <div className="contents sm:block sm:min-w-0 sm:flex-1 sm:space-y-1">
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                <Smartphone
                  aria-hidden="true"
                  className="h-4 w-4 shrink-0 text-primary-ink"
                />
                Pushover
              </h2>
              {pushoverEnabled && savedPushoverDeliverable && (
                <Badge variant="success">Active</Badge>
              )}
            </div>
            <p className="order-last w-full text-xs text-muted-foreground">
              Push alerts delivered to your Pushover account.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <NotificationDisclosure
              method="Pushover"
              expanded={pushoverExpanded}
              onClick={() => setPushoverExpanded((prev) => !prev)}
            />
            <div className="flex min-h-11 items-center sm:min-h-0">
              <Switch
                aria-label="Enable Pushover notifications"
                checked={pushoverEnabled}
                disabled={
                  toggleMutation.isPending || pushoverSaveMutation.isPending
                }
                onCheckedChange={handlePushoverToggle}
              />
            </div>
          </div>
        </div>

        {pushoverExpanded && (
          <div className="space-y-3 border-t p-4">
            {serverPushoverAvailable && (
              <div className="space-y-1.5">
                <Label htmlFor="pushover-app-token-source">
                  Application token source
                </Label>
                <select
                  id="pushover-app-token-source"
                  disabled={pushoverSaveMutation.isPending}
                  className="min-h-11 w-full rounded-md border border-input bg-background px-3 py-2 text-base sm:min-h-0 sm:text-sm"
                  value={pushoverAppTokenSource}
                  onChange={(event) => {
                    pushoverSaveMutation.reset();
                    setDraftAppTokenSource(
                      event.target.value as PushoverAppTokenSource,
                    );
                  }}
                >
                  <option value="server">Server application token</option>
                  <option value="personal">Personal application token</option>
                </select>
              </div>
            )}
            {pushoverAppTokenSource === "personal" && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="pushover-app-token">
                    Pushover Application Token
                  </Label>
                  {hasSavedAppToken && !appToken.trim() && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="h-auto px-2 py-0.5 text-xs text-muted-foreground hover:text-destructive"
                      disabled={pushoverSaveMutation.isPending}
                      onClick={() => {
                        pushoverSaveMutation.reset();
                        setAppTokenCleared(true);
                      }}
                    >
                      Clear saved application token
                    </Button>
                  )}
                </div>
                <Input
                  id="pushover-app-token"
                  disabled={pushoverSaveMutation.isPending}
                  type="password"
                  autoComplete="off"
                  maxLength={128}
                  value={appToken}
                  onChange={(event) => {
                    pushoverSaveMutation.reset();
                    setAppToken(event.target.value);
                    setAppTokenCleared(false);
                  }}
                  placeholder={
                    hasSavedAppToken
                      ? "Saved (leave blank to keep)"
                      : appTokenCleared
                        ? "Will be cleared on save"
                        : "Enter your Pushover application token"
                  }
                />
                <p className="text-xs text-muted-foreground">
                  Find the API token in your application settings on
                  pushover.net.
                </p>
              </div>
            )}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="pushover-key">Pushover User Key</Label>
                {hasSavedPushoverKey && !pushoverKey.trim() && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-auto px-2 py-0.5 text-xs text-muted-foreground hover:text-destructive"
                    disabled={pushoverSaveMutation.isPending}
                    onClick={() => {
                      pushoverSaveMutation.reset();
                      setPushoverKeyCleared(true);
                    }}
                  >
                    Clear saved key
                  </Button>
                )}
              </div>
              <Input
                id="pushover-key"
                disabled={pushoverSaveMutation.isPending}
                type="password"
                autoComplete="off"
                value={pushoverKey}
                onChange={(event) => {
                  pushoverSaveMutation.reset();
                  setPushoverKey(event.target.value);
                  setPushoverKeyCleared(false);
                }}
                placeholder={
                  hasSavedPushoverKey
                    ? "Saved (leave blank to keep)"
                    : pushoverKeyCleared
                      ? "Will be cleared on save"
                      : "Enter your Pushover user key"
                }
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

            <div className="space-y-2 border-t pt-3">
              <div className="flex flex-wrap gap-2 [&>button]:min-h-11 [&>button]:whitespace-normal sm:[&>button]:min-h-0">
                <Button
                  type="button"
                  size="sm"
                  disabled={
                    pushoverSaveMutation.isPending ||
                    pushoverTestMutation.isPending
                  }
                  onClick={() =>
                    pushoverSaveMutation.mutate(currentPushoverSavePayload)
                  }
                >
                  {pushoverSaveMutation.isPending
                    ? "Saving…"
                    : "Save Pushover settings"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={
                    pushoverSaveMutation.isPending ||
                    pushoverTestMutation.isPending ||
                    !canTest ||
                    !canSendPushover
                  }
                  onClick={() => pushoverTestMutation.mutate(pushoverSettings)}
                >
                  {pushoverTestMutation.isPending
                    ? "Sending test…"
                    : "Send test notification"}
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">
                {!canTest && testDisabledReason
                  ? testDisabledReason
                  : "Send a test using these Pushover settings without saving them."}
              </p>
              {currentPushoverTest && pushoverTestMutation.isSuccess && (
                <p role="status" className="text-sm text-foreground">
                  Test notification sent. Check your device.
                </p>
              )}
              {currentPushoverTest && pushoverTestMutation.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {pushoverTestMutation.error.message}
                </p>
              )}
              {pushoverSaveMutation.isSuccess && (
                <p role="status" className="text-sm text-foreground">
                  Pushover settings updated.
                </p>
              )}
              {pushoverSaveMutation.isError && (
                <p role="alert" className="text-sm text-destructive">
                  Could not save Pushover settings. Try saving again.
                </p>
              )}
            </div>
          </div>
        )}
      </section>
    </section>
  );
};
