import { isAxiosError } from "axios";
import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Download,
  Loader2,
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
import type {
  NotificationProvider,
  WebPushSubscriptionItem,
} from "@/lib/structs";
import {
  currentNativeSubscription,
  enableNativePush,
  nativePushAvailable,
  removeCurrentNativeSubscription,
} from "@/lib/native-web-push";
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
  savedProvider,
  onEnabled,
  onSubscriptionsChanged,
}: {
  subscriptions: WebPushSubscriptionItem[];
  nativeAccount?: string;
  isLoading: boolean;
  loadError: unknown;
  savedProvider?: NotificationProvider;
  onEnabled?: () => Promise<void>;
  onSubscriptionsChanged?: () => Promise<void> | void;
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
  const [nativeSubscriptionId, setNativeSubscriptionId] = useState<
    string | null
  >(null);
  const nativeEnabled =
    supportState === "native_app" &&
    Boolean(nativeAccount) &&
    nativePushAvailable();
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
    if (!nativeEnabled) return;
    let active = true;
    void currentNativeSubscription()
      .then((id) => {
        if (active) setNativeSubscriptionId(id);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [nativeEnabled, subscriptions]);

  const currentRegistered = Boolean(
    currentEndpoint &&
    subscriptions.some((item) => item.endpoint === currentEndpoint),
  );

  const subscribeMutation = useMutation({
    mutationFn: async () => {
      if (nativeEnabled && nativeAccount)
        return enableNativePush(nativeAccount);
      const config = await getWebPushConfig();
      const enroll = async () =>
        registerWebPushSubscription(
          await subscribeCurrentBrowser(config.vapid_public_key),
        );
      try {
        return await enroll();
      } catch (error) {
        if (!isAxiosError(error) || error.response?.status !== 409) throw error;
        // A browser shared by two accounts needs a fresh subscription for the new owner.
        await unsubscribeCurrentBrowser();
        return enroll();
      }
    },
    onMutate: () => {
      setFeedback(null);
      setActionError(null);
    },
    onSuccess: async (saved) => {
      if (!saved) return;
      if (nativeEnabled) setNativeSubscriptionId(saved.id);
      setCurrentEndpoint(saved.endpoint);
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
      setFeedback(
        savedProvider === "web_push" || onEnabled
          ? "Notifications enabled on this device."
          : "Notifications enabled on this device. Click Save notification settings below to switch your scan alerts.",
      );
    },
    onError: (err) => {
      setSupportState(getWebPushSupportState());
      setPermissionState(getNotificationPermissionState());
      setActionError(getApiErrorMessage(err));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (item: WebPushSubscriptionItem) => {
      if (await removeCurrentNativeSubscription(item.id)) return;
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
      if (item.id === nativeSubscriptionId) setNativeSubscriptionId(null);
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
      if (isAxiosError(err) && err.response?.status === 404) {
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
      <div className="space-y-1">
        <p className="text-sm font-medium flex items-center gap-2">
          <Bell className="h-4 w-4 text-muted-foreground" />
          {nativeEnabled ? "Phone notifications" : "Browser notifications"}
        </p>
        <p className="text-xs text-muted-foreground">
          Receive campsite alerts on your registered browsers and devices.
        </p>
      </div>

      {supportState === "ios_needs_install" && (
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
              Open <strong className="text-foreground">Camply</strong> from your
              Home Screen, then return here to enable notifications.
            </li>
          </ol>
        </div>
      )}

      {supportState === "native_app" && !nativeEnabled && (
        <p className="text-xs text-muted-foreground">
          Native notifications are unavailable in this build.
        </p>
      )}

      {nativeEnabled && (
        <Button
          type="button"
          variant={
            subscriptions.some((item) => item.id === nativeSubscriptionId)
              ? "secondary"
              : "default"
          }
          size="sm"
          className="min-h-11 sm:min-h-0"
          disabled={subscribeMutation.isPending}
          onClick={() => subscribeMutation.mutate()}
        >
          {subscribeMutation.isPending
            ? "Registering…"
            : subscriptions.some((item) => item.id === nativeSubscriptionId)
              ? "Refresh device registration"
              : "Enable notifications on this device"}
        </Button>
      )}

      {supportState === "unsupported" && (
        <p className="text-xs text-muted-foreground">
          This browser does not support Web Push notifications, or this page is
          not served over HTTPS.
        </p>
      )}

      {supportState === "denied" && <DeniedGuidance env={env} />}

      {supportState === "supported" && (
        <div className="space-y-2">
          {currentRegistered ? (
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">This device is enabled</Badge>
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
              <p className="text-xs text-muted-foreground">
                {backgroundDeliveryNote(env)}
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              <p className="text-xs text-muted-foreground">
                {permissionState === "granted"
                  ? `Notifications are allowed in this browser (${env.deviceLabel}), but this device isn't registered for your account yet.`
                  : env.platform === "ios" && env.isStandalone
                    ? "Camply is installed on your Home Screen. Tap below to allow alerts — they arrive even when Camply is closed."
                    : `On ${env.deviceLabel}, clicking below asks your browser for permission. Once allowed, alerts arrive even when this tab is closed.`}
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="default"
                  size="sm"
                  className="min-h-11 sm:min-h-0"
                  disabled={subscribeMutation.isPending}
                  onClick={() => subscribeMutation.mutate()}
                >
                  {subscribeMutation.isPending ? (
                    <>
                      <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />
                      Enabling…
                    </>
                  ) : (
                    <>
                      <Bell className="h-4 w-4 mr-1.5" />
                      Enable notifications on this device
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
        </div>
      )}

      {subscriptions.some((item) => !item.expired_at) &&
        savedProvider &&
        savedProvider !== "web_push" && (
          <p className="text-xs text-muted-foreground">
            Click{" "}
            <strong className="text-foreground">
              Save notification settings
            </strong>{" "}
            below to switch your campsite alerts.
          </p>
        )}

      <div className="space-y-2 pt-2 border-t">
        <p className="text-xs font-medium flex items-center gap-1.5 text-muted-foreground">
          <Smartphone className="h-3.5 w-3.5" />
          Registered browsers &amp; devices
        </p>

        {isLoading && (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            <span>Loading registered devices…</span>
          </div>
        )}

        {loadError ? (
          <p role="alert" className="text-xs text-destructive">
            {getApiErrorMessage(loadError)}
          </p>
        ) : null}

        {!isLoading && !loadError && subscriptions.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No browsers or devices registered yet.
          </p>
        )}

        {!isLoading && !loadError && subscriptions.length > 0 && (
          <ul className="space-y-2">
            {subscriptions.map((item) => {
              const isCurrent =
                Boolean(currentEndpoint && item.endpoint === currentEndpoint) ||
                item.id === nativeSubscriptionId;
              const isRemoving = pendingDeleteId === item.id;
              return (
                <li
                  key={item.id}
                  className="flex min-w-0 flex-col gap-2 rounded-md border bg-muted/20 p-2.5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className="text-sm font-medium break-words"
                        title={item.user_agent ?? undefined}
                      >
                        {item.device_label || "Browser"}
                      </span>
                      {isCurrent && (
                        <Badge variant="secondary">This device</Badge>
                      )}
                      {item.expired_at && (
                        <Badge variant="secondary">Expired</Badge>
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
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="min-h-11 shrink-0 self-start sm:min-h-0 sm:self-center"
                    disabled={isRemoving}
                    aria-label={`Remove ${item.device_label || "Browser"}`}
                    onClick={() => deleteMutation.mutate(item)}
                  >
                    <Trash2 className="h-3.5 w-3.5 mr-1" />
                    {isRemoving ? "Removing…" : "Remove"}
                  </Button>
                </li>
              );
            })}
          </ul>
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
