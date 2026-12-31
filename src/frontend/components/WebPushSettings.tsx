import { isAxiosError } from "axios";
import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AppWindow,
  Bell,
  CheckCircle2,
  Download,
  Globe,
  Loader2,
  RefreshCw,
  Share,
  Smartphone,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  deleteWebPushSubscription,
  getApiErrorMessage,
  getWebPushConfig,
  registerWebPushSubscription,
} from "@/lib/api";
import {
  countActiveWebPushByType,
  formatWebPushClientType,
  resolveSubscriptionClientType,
  summarizeWebPushEnrollments,
} from "@/lib/notifications";
import type { WebPushClientType, WebPushSubscriptionItem } from "@/lib/structs";
import {
  discoverNativeCapabilities,
  hasHostedNativeShell,
} from "@/lib/hosted-native";
import {
  enableHostedPush,
  refreshHostedPush,
  removeHostedPush,
} from "@/lib/hosted-web-push";
import { parseDateTime } from "@/lib/utils";
import {
  detectWebPushEnvironment,
  getCurrentPushSubscription,
  getNotificationPermissionState,
  getWebPushSupportState,
  hasPwaInstallPrompt,
  initPwaInstallCapture,
  subscribeCurrentBrowser,
  subscribePwaInstallPrompt,
  triggerPwaInstallPrompt,
  unsubscribeCurrentBrowser,
  watchNotificationPermission,
  type WebPushEnvironment,
  type WebPushSupportState,
} from "@/lib/web-push";

function formatSubscriptionTimestamp(value: string): string {
  const date = parseDateTime(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function IosInstallStepOne({ env }: { env: WebPushEnvironment }) {
  if (env.browser === "safari") {
    return (
      <>
        Tap the <strong className="text-foreground">Share</strong> button in
        Safari&apos;s toolbar, then tap{" "}
        <strong className="text-foreground">Add to Home Screen</strong>.
      </>
    );
  }
  if (env.browser === "chrome" || env.browser === "edge") {
    return (
      <>
        Tap the <strong className="text-foreground">Share</strong> button in the
        address bar, then tap{" "}
        <strong className="text-foreground">Add to Home Screen</strong>.
      </>
    );
  }
  return (
    <>
      Tap{" "}
      <strong className="text-foreground">Share → Add to Home Screen</strong>{" "}
      (if you don&apos;t see it, open Camply in{" "}
      <strong className="text-foreground">Safari</strong> or{" "}
      <strong className="text-foreground">Chrome</strong> first).
    </>
  );
}

function DeniedGuidance({ env }: { env: WebPushEnvironment }) {
  if (env.platform === "ios") {
    return (
      <p role="alert" className="text-xs text-destructive">
        Notifications are blocked for Camply. Open iOS{" "}
        <strong>Settings → Notifications → Camply</strong>, turn on{" "}
        <strong>Allow Notifications</strong>, then return here.
      </p>
    );
  }
  if (env.platform === "macos" && env.browser === "safari") {
    return (
      <p role="alert" className="text-xs text-destructive">
        Notifications are blocked for this site. Open{" "}
        <strong>Safari → Settings → Websites → Notifications</strong>, set
        Camply to <strong>Allow</strong>, then reload this page.
      </p>
    );
  }
  return (
    <p role="alert" className="text-xs text-destructive">
      Notifications are blocked for this site. Click the site settings icon next
      to your address bar, set <strong>Notifications</strong> to{" "}
      <strong>Allow</strong>, then reload if needed.
    </p>
  );
}

function ClientTypeBadge({ kind }: { kind: WebPushClientType }) {
  if (kind === "mobile_app") {
    return (
      <Badge
        variant="outline"
        className="border-transparent bg-accent text-accent-foreground"
      >
        Mobile App
      </Badge>
    );
  }
  if (kind === "pwa") {
    return <Badge variant="secondary">PWA</Badge>;
  }
  return <Badge variant="outline">Browser</Badge>;
}

function ClientTypeIconTile({ kind }: { kind: WebPushClientType }) {
  if (kind === "mobile_app") {
    return (
      <span
        aria-hidden="true"
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground"
      >
        <Smartphone className="h-4 w-4" />
      </span>
    );
  }
  if (kind === "pwa") {
    return (
      <span
        aria-hidden="true"
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground"
      >
        <AppWindow className="h-4 w-4" />
      </span>
    );
  }
  return (
    <span
      aria-hidden="true"
      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground"
    >
      <Globe className="h-4 w-4" />
    </span>
  );
}

function currentDeviceHeading(kind: WebPushClientType): string {
  if (kind === "mobile_app") return "Enrolled in Mobile App notifications";
  if (kind === "pwa") return "Enrolled in PWA notifications on this device";
  return "Enrolled in browser notifications on this device";
}

function SubscriptionList({
  items,
  emptyLabel,
  currentEndpoint,
  nativeSubscriptionId,
  pendingDeleteId,
  isLoading,
  loadError,
  onRemove,
}: {
  items: WebPushSubscriptionItem[];
  emptyLabel: string;
  currentEndpoint: string | null;
  nativeSubscriptionId: string | null;
  pendingDeleteId: string | null;
  isLoading: boolean;
  loadError: unknown;
  onRemove: (item: WebPushSubscriptionItem) => void;
}) {
  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        <span>Loading registered devices…</span>
      </div>
    );
  }
  if (loadError) {
    return (
      <p role="alert" className="text-xs text-destructive">
        {getApiErrorMessage(loadError)}
      </p>
    );
  }
  if (items.length === 0) {
    return <p className="text-xs text-muted-foreground">{emptyLabel}</p>;
  }
  return (
    <ul className="space-y-2">
      {items.map((item) => {
        const kind = resolveSubscriptionClientType(item);
        const isCurrent =
          Boolean(currentEndpoint && item.endpoint === currentEndpoint) ||
          item.id === nativeSubscriptionId;
        const isRemoving = pendingDeleteId === item.id;
        return (
          <li
            key={item.id}
            className="flex min-w-0 flex-col gap-2 rounded-md border bg-muted/20 p-2.5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex min-w-0 items-start gap-2.5">
              <ClientTypeIconTile kind={kind} />
              <div className="min-w-0 space-y-0.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className="text-sm font-medium break-words"
                    title={item.user_agent ?? undefined}
                  >
                    {item.device_label || formatWebPushClientType(kind)}
                  </span>
                  <ClientTypeBadge kind={kind} />
                  {item.expired_at ? (
                    <Badge variant="warning">Expired</Badge>
                  ) : (
                    isCurrent && <Badge variant="success">This device</Badge>
                  )}
                </div>
                <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
                  <span>
                    Added {formatSubscriptionTimestamp(item.created_at)}
                  </span>
                  {item.last_used_at && (
                    <span>
                      Last alert{" "}
                      {formatSubscriptionTimestamp(item.last_used_at)}
                    </span>
                  )}
                </div>
                {item.expired_at && (
                  <p className="text-xs text-muted-foreground">
                    Registration expired — re-enable notifications on this
                    device to resume alerts.
                  </p>
                )}
              </div>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="min-h-11 shrink-0 self-start sm:min-h-0 sm:self-center"
              disabled={isRemoving}
              aria-label={`Remove ${item.device_label || "Browser"}`}
              onClick={() => onRemove(item)}
            >
              <Trash2 className="h-3.5 w-3.5 mr-1" />
              {isRemoving ? "Removing…" : "Remove"}
            </Button>
          </li>
        );
      })}
    </ul>
  );
}

function formatDeviceBreakdown(counts: {
  mobileApp: number;
  pwa: number;
  browser: number;
}): string {
  const parts: string[] = [];
  if (counts.mobileApp > 0) parts.push(`${counts.mobileApp} Mobile App`);
  if (counts.pwa > 0) parts.push(`${counts.pwa} PWA`);
  if (counts.browser > 0) parts.push(`${counts.browser} Browser`);
  return parts.join(" · ");
}

function formatOtherEnrollmentsNote(
  currentKind: WebPushClientType,
  counts: { mobileApp: number; pwa: number; browser: number },
  currentRegistered: boolean,
): string | null {
  const adjusted = { ...counts };
  if (currentRegistered) {
    if (currentKind === "mobile_app") adjusted.mobileApp -= 1;
    else if (currentKind === "pwa") adjusted.pwa -= 1;
    else adjusted.browser -= 1;
  }
  const parts: string[] = [];
  if (currentKind !== "mobile_app" && adjusted.mobileApp > 0) {
    parts.push(`Mobile App (${adjusted.mobileApp})`);
  }
  if (currentKind !== "pwa" && adjusted.pwa > 0) {
    parts.push(`PWA (${adjusted.pwa})`);
  }
  if (currentKind !== "browser" && adjusted.browser > 0) {
    parts.push(`Browser (${adjusted.browser})`);
  }
  return parts.length > 0 ? `Also enrolled in ${parts.join(" · ")}.` : null;
}

function formatEnrolledDeviceList(items: WebPushSubscriptionItem[]): string {
  const labels = items.map(
    (item) =>
      item.device_label ||
      formatWebPushClientType(resolveSubscriptionClientType(item)),
  );
  if (labels.length <= 2) return labels.join(", ");
  return `${labels.slice(0, 2).join(", ")}, and ${labels.length - 2} more`;
}

function backgroundDeliveryNote(env: WebPushEnvironment): string {
  if (
    env.platform === "ios" ||
    env.platform === "android" ||
    (env.platform === "macos" && env.browser === "safari")
  ) {
    return `Alerts will arrive on this ${env.deviceLabel} even when Camply is closed.`;
  }
  return `Alerts will arrive on this ${env.deviceLabel} even when this tab is closed (keep your browser running in the background).`;
}

export function WebPushSettings({
  subscriptions,
  nativeAccount,
  isLoading,
  loadError,
  isEnabled = true,
  scope = "all",
  onEnabled,
  onSubscriptionsChanged,
  canTest = true,
  testDisabledReason,
  onSendTest,
  isTesting = false,
  testSuccess = false,
  testError = null,
}: {
  subscriptions: WebPushSubscriptionItem[];
  nativeAccount?: string;
  isLoading: boolean;
  loadError: unknown;
  isEnabled?: boolean;
  scope?: "all" | "mobile_app" | "web_push";
  onEnabled?: () => Promise<void>;
  onSubscriptionsChanged?: () => Promise<void> | void;
  canTest?: boolean;
  testDisabledReason?: string;
  onSendTest?: () => void;
  isTesting?: boolean;
  testSuccess?: boolean;
  testError?: string | null;
}) {
  const queryClient = useQueryClient();
  const [env] = useState<WebPushEnvironment>(() => detectWebPushEnvironment());
  const [supportState, setSupportState] = useState<WebPushSupportState>(() =>
    getWebPushSupportState(),
  );
  const [permissionState, setPermissionState] = useState(() =>
    getNotificationPermissionState(),
  );
  const [canInstallApp, setCanInstallApp] = useState<boolean>(() =>
    hasPwaInstallPrompt(),
  );
  const [installingApp, setInstallingApp] = useState(false);
  const [hostedPushSupported, setHostedPushSupported] = useState<
    boolean | null
  >();
  const hostedPush = scope !== "web_push" && hostedPushSupported === true;
  const [nativeSubscription, setNativeSubscription] = useState<{
    account: string;
    id: string | null;
  } | null>(null);
  const nativeSubscriptionId =
    nativeSubscription && nativeSubscription.account === nativeAccount
      ? nativeSubscription.id
      : null;
  const nativeEnabled = Boolean(nativeAccount) && hostedPush;
  const [currentEndpoint, setCurrentEndpoint] = useState<string | null>(null);
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    initPwaInstallCapture();
    setCanInstallApp(hasPwaInstallPrompt());

    const unsubInstall = subscribePwaInstallPrompt(() => {
      if (active) {
        setCanInstallApp(hasPwaInstallPrompt());
      }
    });
    const unsubPermission = watchNotificationPermission(() => {
      if (active) {
        setSupportState(getWebPushSupportState());
        setPermissionState(getNotificationPermissionState());
      }
    });

    void getCurrentPushSubscription().then((sub) => {
      if (active) {
        setCurrentEndpoint(sub?.endpoint ?? null);
      }
    });

    return () => {
      active = false;
      unsubInstall();
      unsubPermission();
    };
  }, []);

  useEffect(() => {
    if (scope === "web_push") return;
    let active = true;
    const discover = async () => {
      const capabilities = await discoverNativeCapabilities();
      if (active) setHostedPushSupported(capabilities?.nativePush ?? null);
      return capabilities !== null;
    };
    let discovery = discover();
    const onVisibilityChange = () => {
      if (document.visibilityState !== "visible") return;
      discovery = discovery.then((known) => known || (active && discover()));
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [scope]);

  useEffect(() => {
    if (!nativeEnabled || !nativeAccount) return;
    let active = true;
    const account = nativeAccount;
    const reconcile = (foreground = false) =>
      refreshHostedPush(account)
        .then(({ id, renewed }) => {
          if (!active) return;
          setNativeSubscription({ account, id });
          if (renewed) void queryClient.invalidateQueries({ queryKey: ["me"] });
          else if (
            foreground &&
            id &&
            !subscriptions.some((item) => item.id === id && !item.expired_at)
          ) {
            void queryClient.invalidateQueries({
              queryKey: ["me", "web-push", "subscriptions"],
            });
          }
        })
        .catch(() => {});
    let lookup = reconcile();
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        lookup = lookup.then(() => {
          if (active) return reconcile(true);
        });
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [nativeAccount, nativeEnabled, queryClient, subscriptions]);

  const activeSubscriptions = subscriptions.filter((item) => !item.expired_at);
  const mobileAppSubscriptions = subscriptions.filter(
    (item) => resolveSubscriptionClientType(item) === "mobile_app",
  );
  const browserPwaSubscriptions = subscriptions.filter(
    (item) => resolveSubscriptionClientType(item) !== "mobile_app",
  );
  const clientTypeCounts = countActiveWebPushByType(subscriptions);
  const browserPwaActiveCount = clientTypeCounts.pwa + clientTypeCounts.browser;
  const currentClientType: WebPushClientType = nativeEnabled
    ? "mobile_app"
    : env.isStandalone
      ? "pwa"
      : "browser";

  const browserRegistered = Boolean(
    currentEndpoint &&
    activeSubscriptions.some((item) => item.endpoint === currentEndpoint),
  );
  const currentRegistered = nativeEnabled
    ? Boolean(
        nativeSubscriptionId &&
        activeSubscriptions.some((item) => item.id === nativeSubscriptionId),
      )
    : browserRegistered;
  const alreadyActiveElsewhere =
    !currentRegistered && activeSubscriptions.length > 0;
  const otherEnrollmentsNote = formatOtherEnrollmentsNote(
    currentClientType,
    clientTypeCounts,
    currentRegistered,
  );
  const breakdownLabel = formatDeviceBreakdown(clientTypeCounts);

  const scopedSubscriptions =
    scope === "mobile_app"
      ? mobileAppSubscriptions
      : scope === "web_push"
        ? browserPwaSubscriptions
        : subscriptions;
  const scopedActiveSubscriptions = scopedSubscriptions.filter(
    (item) => !item.expired_at,
  );
  const showMobileSection = scope === "all" || scope === "mobile_app";
  const showBrowserSection = scope === "all" || scope === "web_push";
  const isCurrentInScope =
    scope === "all"
      ? currentRegistered
      : scope === "mobile_app"
        ? nativeEnabled && currentRegistered
        : browserRegistered;
  const scopedEnrollmentSummary = summarizeWebPushEnrollments(
    countActiveWebPushByType(scopedSubscriptions),
  );

  const subscribeMutation = useMutation({
    mutationFn: async (channel: "native" | "browser") => {
      if (channel === "native") {
        if (!nativeEnabled || !nativeAccount)
          throw new Error("Native notifications are unavailable.");
        const saved = await enableHostedPush(nativeAccount);
        return { saved, account: nativeAccount };
      }
      const config = await getWebPushConfig();
      const enroll = async () =>
        registerWebPushSubscription(
          await subscribeCurrentBrowser(config.vapid_public_key),
        );
      try {
        return { saved: await enroll() };
      } catch (error) {
        if (!isAxiosError(error) || error.response?.status !== 409) throw error;
        // A browser shared by two accounts needs a fresh subscription for the new owner.
        await unsubscribeCurrentBrowser();
        return { saved: await enroll() };
      }
    },
    onMutate: () => {
      setFeedback(null);
      setActionError(null);
    },
    onSuccess: async ({ saved, account }) => {
      if (!saved) return;
      if (account) {
        if (account !== nativeAccount) return;
        setNativeSubscription({ account, id: saved.id });
      } else {
        setCurrentEndpoint(saved.endpoint);
      }
      setSupportState(getWebPushSupportState());
      setPermissionState(getNotificationPermissionState());
      await queryClient.invalidateQueries({
        queryKey: ["me", "web-push", "subscriptions"],
      });
      if (onEnabled) {
        try {
          await onEnabled();
        } catch {
          return;
        }
      } else {
        await onSubscriptionsChanged?.();
      }
      setFeedback("Notifications enabled on this device.");
    },
    onError: (err) => {
      setSupportState(getWebPushSupportState());
      setPermissionState(getNotificationPermissionState());
      setActionError(getApiErrorMessage(err));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (item: WebPushSubscriptionItem) => {
      if (hostedPush && nativeAccount && item.id === nativeSubscriptionId) {
        await removeHostedPush(nativeAccount, item.id);
        return;
      }
      await deleteWebPushSubscription(item.id);
      if (currentEndpoint && item.endpoint === currentEndpoint) {
        await unsubscribeCurrentBrowser();
      }
    },
    onMutate: (item) => {
      setFeedback(null);
      setActionError(null);
      setPendingDeleteId(item.id);
    },
    onSuccess: async (_data, item) => {
      if (item.id === nativeSubscriptionId) setNativeSubscription(null);
      if (currentEndpoint && item.endpoint === currentEndpoint) {
        setCurrentEndpoint(null);
      }
      await queryClient.invalidateQueries({
        queryKey: ["me", "web-push", "subscriptions"],
      });
      await onSubscriptionsChanged?.();
      setFeedback("Device removed.");
    },
    onError: async (err) => {
      setActionError(getApiErrorMessage(err));
      if (hostedPush || (isAxiosError(err) && err.response?.status === 404)) {
        await queryClient.invalidateQueries({
          queryKey: ["me", "web-push", "subscriptions"],
        });
      }
    },
    onSettled: () => {
      setPendingDeleteId(null);
    },
  });

  const handleInstallApp = async () => {
    setInstallingApp(true);
    setFeedback(null);
    setActionError(null);
    try {
      const outcome = await triggerPwaInstallPrompt();
      if (outcome === "accepted") {
        setFeedback("Camply app installed on this device.");
      }
    } catch (err) {
      setActionError(getApiErrorMessage(err));
    } finally {
      setInstallingApp(false);
    }
  };

  return (
    <div className="space-y-4">
      {scopedActiveSubscriptions.length > 0 &&
        (isEnabled ? (
          <div
            role="status"
            className="space-y-2 rounded-md border border-green-600/30 bg-green-50/70 p-3.5 dark:border-green-500/30 dark:bg-green-950/20"
          >
            <div className="flex items-start gap-2.5">
              <CheckCircle2
                aria-hidden="true"
                className="mt-0.5 h-4 w-4 shrink-0 text-green-700 dark:text-green-400"
              />
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="space-y-1.5">
                  <p className="text-sm font-medium text-foreground">
                    {isCurrentInScope
                      ? currentDeviceHeading(currentClientType)
                      : `Already enrolled in ${scopedEnrollmentSummary.headline}`}
                  </p>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {isCurrentInScope ? (
                      <>
                        <ClientTypeBadge kind={currentClientType} />
                        <Badge variant="success">This device</Badge>
                      </>
                    ) : (
                      scopedEnrollmentSummary.activeTypes.map((kind) => (
                        <ClientTypeBadge key={kind} kind={kind} />
                      ))
                    )}
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">
                  {isCurrentInScope
                    ? nativeEnabled
                      ? "Alerts arrive in the Camply app on this phone, even when it’s closed."
                      : backgroundDeliveryNote(env)
                    : supportState === "ios_needs_install"
                      ? `Active on ${formatEnrolledDeviceList(scopedActiveSubscriptions)}. You don’t need to install the Home Screen PWA unless you also want web alerts on this device.`
                      : `Active on ${formatEnrolledDeviceList(scopedActiveSubscriptions)}. Adding this device is optional.`}
                </p>
                {scope === "all" &&
                  isCurrentInScope &&
                  otherEnrollmentsNote && (
                    <p className="text-xs text-muted-foreground">
                      {otherEnrollmentsNote}
                    </p>
                  )}
                {isCurrentInScope && (nativeEnabled || canInstallApp) && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {nativeEnabled && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="min-h-11 sm:min-h-0"
                        disabled={subscribeMutation.isPending}
                        onClick={() => subscribeMutation.mutate("native")}
                      >
                        <RefreshCw
                          aria-hidden="true"
                          className="mr-1.5 h-3.5 w-3.5"
                        />
                        {subscribeMutation.isPending
                          ? "Registering…"
                          : "Refresh device registration"}
                      </Button>
                    )}
                    {!nativeEnabled && canInstallApp && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="min-h-11 sm:min-h-0"
                        disabled={installingApp}
                        onClick={() => void handleInstallApp()}
                      >
                        <Download className="h-4 w-4 mr-1.5" />
                        {installingApp ? "Installing…" : "Install Camply app"}
                      </Button>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : (
          <div
            role="status"
            className="space-y-1.5 rounded-md border bg-muted/40 p-3.5 text-xs"
          >
            <p className="text-sm font-medium text-foreground">
              Devices enrolled (paused)
            </p>
            <p className="text-muted-foreground">
              Turn on{" "}
              {scope === "mobile_app"
                ? "Mobile App"
                : scope === "web_push"
                  ? "Browser & PWA"
                  : "Browser & phone"}{" "}
              alerts above to resume delivery to{" "}
              {formatEnrolledDeviceList(scopedActiveSubscriptions)}.
            </p>
          </div>
        ))}

      {onSendTest && scopedActiveSubscriptions.length > 0 && (
        <div className="space-y-1.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="min-h-11 sm:min-h-0"
            disabled={!canTest || isTesting}
            onClick={onSendTest}
          >
            {isTesting ? "Sending test…" : "Send test notification"}
          </Button>
          {!canTest && testDisabledReason && (
            <p className="text-xs text-muted-foreground">
              {testDisabledReason}
            </p>
          )}
          {testSuccess && (
            <p role="status" className="text-sm text-foreground">
              Test notification sent. Check your device.
            </p>
          )}
          {testError && (
            <p role="alert" className="text-sm text-destructive">
              {testError}
            </p>
          )}
        </div>
      )}

      {scope === "all" && breakdownLabel && (
        <p className="text-xs tabular-nums text-muted-foreground">
          {breakdownLabel}
        </p>
      )}

      <div
        className={scope === "all" ? "grid gap-3 md:grid-cols-2" : "space-y-3"}
      >
        {showMobileSection && (
          <section
            aria-label={
              scope === "all" ? "Mobile App notifications" : undefined
            }
            className={
              scope === "all"
                ? "min-w-0 space-y-3 rounded-md border bg-background/60 p-3.5"
                : "min-w-0 space-y-3"
            }
          >
            {scope === "all" && (
              <div className="space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
                    <Smartphone
                      aria-hidden="true"
                      className="h-4 w-4 shrink-0 text-primary-ink"
                    />
                    Mobile App
                  </h3>
                  {clientTypeCounts.mobileApp > 0 && (
                    <Badge variant="secondary" className="tabular-nums">
                      {clientTypeCounts.mobileApp} active
                    </Badge>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  Push alerts delivered in the Camply iOS or Android app.
                </p>
              </div>
            )}

            {hasHostedNativeShell() && hostedPushSupported === false && (
              <p className="text-xs text-muted-foreground">
                Native notifications are unavailable in this build.
              </p>
            )}
            {hasHostedNativeShell() && hostedPushSupported === null && (
              <p className="text-xs text-muted-foreground">
                Camply couldn't check native notification support. Reopen this
                page to try again.
              </p>
            )}

            {nativeEnabled && !currentRegistered && (
              <Button
                type="button"
                variant={alreadyActiveElsewhere ? "outline" : "default"}
                size="sm"
                className="min-h-11 sm:min-h-0"
                disabled={subscribeMutation.isPending}
                onClick={() => subscribeMutation.mutate("native")}
              >
                {subscribeMutation.isPending
                  ? "Registering…"
                  : alreadyActiveElsewhere
                    ? "Also enable notifications on this device"
                    : "Enable notifications on this device"}
              </Button>
            )}

            <SubscriptionList
              items={mobileAppSubscriptions}
              emptyLabel="No mobile app devices registered yet."
              currentEndpoint={currentEndpoint}
              nativeSubscriptionId={nativeSubscriptionId}
              pendingDeleteId={pendingDeleteId}
              isLoading={isLoading}
              loadError={loadError}
              onRemove={(item) => deleteMutation.mutate(item)}
            />
          </section>
        )}

        {showBrowserSection && (
          <section
            aria-label={
              scope === "all" ? "Browser & PWA notifications" : undefined
            }
            className={
              scope === "all"
                ? "min-w-0 space-y-3 rounded-md border bg-background/60 p-3.5"
                : "min-w-0 space-y-3"
            }
          >
            {scope === "all" && (
              <div className="space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
                    <Globe
                      aria-hidden="true"
                      className="h-4 w-4 shrink-0 text-primary-ink"
                    />
                    Browser &amp; PWA
                  </h3>
                  {browserPwaActiveCount > 0 && (
                    <Badge variant="secondary" className="tabular-nums">
                      {browserPwaActiveCount} active
                    </Badge>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  Web Push alerts in a browser or installed Home Screen app.
                </p>
              </div>
            )}

            {supportState === "ios_needs_install" &&
              (alreadyActiveElsewhere ? (
                <details className="rounded-md border bg-muted/20 px-3">
                  <summary className="min-h-11 cursor-pointer py-2.5 text-sm font-medium text-primary-ink">
                    Also want Home Screen PWA notifications on this device?
                  </summary>
                  <ol className="list-decimal space-y-1 pb-3 pl-5 text-xs text-muted-foreground">
                    <li>
                      <IosInstallStepOne env={env} />
                    </li>
                    <li>
                      Open <strong className="text-foreground">Camply</strong>{" "}
                      from your Home Screen, then return here to enable
                      notifications.
                    </li>
                  </ol>
                </details>
              ) : (
                <div
                  role="note"
                  className="space-y-1.5 rounded-md border bg-muted/30 p-3 text-xs"
                >
                  <p className="font-medium flex items-center gap-1.5 text-sm">
                    <Share className="h-4 w-4 text-primary" />
                    Install Camply on iOS to enable notifications
                  </p>
                  <ol className="list-decimal pl-5 space-y-1 text-muted-foreground">
                    <li>
                      <IosInstallStepOne env={env} />
                    </li>
                    <li>
                      Open <strong className="text-foreground">Camply</strong>{" "}
                      from your Home Screen, then return here to enable
                      notifications.
                    </li>
                  </ol>
                </div>
              ))}

            {supportState === "unsupported" && (
              <p className="text-xs text-muted-foreground">
                This browser does not support Web Push notifications, or this
                page is not served over HTTPS.
              </p>
            )}

            {supportState === "denied" && <DeniedGuidance env={env} />}

            {supportState === "supported" && !browserRegistered && (
              <div className="space-y-2">
                <p className="text-xs text-muted-foreground">
                  {alreadyActiveElsewhere
                    ? "Optional: add this browser or Home Screen app if you also want alerts here."
                    : permissionState === "granted"
                      ? `Notifications are allowed in this browser (${env.deviceLabel}), but this device isn't registered for your account yet.`
                      : env.platform === "ios" && env.isStandalone
                        ? "Camply is installed on your Home Screen. Tap below to allow alerts — they arrive even when Camply is closed."
                        : `On ${env.deviceLabel}, clicking below asks your browser for permission. Once allowed, alerts arrive even when this tab is closed.`}
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant={alreadyActiveElsewhere ? "outline" : "default"}
                    size="sm"
                    className="min-h-11 sm:min-h-0"
                    disabled={subscribeMutation.isPending}
                    onClick={() => subscribeMutation.mutate("browser")}
                  >
                    {subscribeMutation.isPending ? (
                      <>
                        <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />
                        Enabling…
                      </>
                    ) : (
                      <>
                        <Bell className="h-4 w-4 mr-1.5" />
                        {alreadyActiveElsewhere
                          ? "Also enable notifications on this device"
                          : "Enable notifications on this device"}
                      </>
                    )}
                  </Button>
                  {canInstallApp && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="min-h-11 sm:min-h-0"
                      disabled={installingApp}
                      onClick={() => void handleInstallApp()}
                    >
                      <Download className="h-4 w-4 mr-1.5" />
                      {installingApp ? "Installing…" : "Install Camply app"}
                    </Button>
                  )}
                </div>
              </div>
            )}

            <SubscriptionList
              items={browserPwaSubscriptions}
              emptyLabel="No browsers or Home Screen apps registered yet."
              currentEndpoint={currentEndpoint}
              nativeSubscriptionId={nativeSubscriptionId}
              pendingDeleteId={pendingDeleteId}
              isLoading={isLoading}
              loadError={loadError}
              onRemove={(item) => deleteMutation.mutate(item)}
            />
          </section>
        )}
      </div>

      {feedback && (
        <p role="status" className="text-xs text-muted-foreground">
          {feedback}
        </p>
      )}

      {actionError && (
        <p role="alert" className="text-xs text-destructive">
          {actionError}
        </p>
      )}
    </div>
  );
}
