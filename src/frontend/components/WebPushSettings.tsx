import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, Loader2, Share, Smartphone, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  deleteWebPushSubscription,
  getApiErrorMessage,
  getWebPushConfig,
  registerWebPushSubscription,
} from "@/lib/api";
import type { WebPushSubscriptionItem } from "@/lib/structs";
import { parseDateTime } from "@/lib/utils";
import {
  getCurrentPushSubscription,
  getWebPushSupportState,
  subscribeCurrentBrowser,
  unsubscribeCurrentBrowser,
  type WebPushSupportState,
} from "@/lib/web-push";

function formatSubscriptionTimestamp(value: string): string {
  const date = parseDateTime(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

export function WebPushSettings({
  subscriptions,
  isLoading,
  loadError,
}: {
  subscriptions: WebPushSubscriptionItem[];
  isLoading: boolean;
  loadError: unknown;
}) {
  const queryClient = useQueryClient();
  const [supportState, setSupportState] = useState<WebPushSupportState>(() =>
    getWebPushSupportState(),
  );
  const [currentEndpoint, setCurrentEndpoint] = useState<string | null>(null);
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void getCurrentPushSubscription().then((sub) => {
      if (active) {
        setCurrentEndpoint(sub?.endpoint ?? null);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  const currentRegistered = Boolean(
    currentEndpoint &&
    subscriptions.some((item) => item.endpoint === currentEndpoint),
  );

  const subscribeMutation = useMutation({
    mutationFn: async () => {
      const config = await getWebPushConfig();
      const subscription = await subscribeCurrentBrowser(
        config.vapid_public_key,
      );
      return registerWebPushSubscription(subscription);
    },
    onMutate: () => {
      setFeedback(null);
      setActionError(null);
    },
    onSuccess: async (saved) => {
      setCurrentEndpoint(saved.endpoint);
      setSupportState(getWebPushSupportState());
      await queryClient.invalidateQueries({
        queryKey: ["me", "web-push", "subscriptions"],
      });
      setFeedback(
        "Browser notifications enabled on this device. Save notification settings to use browser push for scan alerts.",
      );
    },
    onError: (err) => {
      setSupportState(getWebPushSupportState());
      setActionError(getApiErrorMessage(err));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (item: WebPushSubscriptionItem) => {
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
      if (currentEndpoint && item.endpoint === currentEndpoint) {
        setCurrentEndpoint(null);
      }
      await queryClient.invalidateQueries({
        queryKey: ["me", "web-push", "subscriptions"],
      });
      setFeedback("Device removed.");
    },
    onError: (err) => {
      setActionError(getApiErrorMessage(err));
    },
    onSettled: () => {
      setPendingDeleteId(null);
    },
  });

  return (
    <div className="space-y-3 rounded-md border bg-muted/20 p-3">
      <div className="space-y-1">
        <p className="text-sm font-medium flex items-center gap-2">
          <Bell className="h-4 w-4 text-muted-foreground" />
          Browser &amp; PWA notifications
        </p>
        <p className="text-xs text-muted-foreground">
          Receive campsite alerts directly in your browser or installed Camply
          app with no third-party account required.
        </p>
      </div>

      {supportState === "ios_needs_install" && (
        <div
          role="note"
          className="space-y-1.5 rounded-md border bg-background p-3 text-xs"
        >
          <p className="font-medium flex items-center gap-1.5 text-sm">
            <Share className="h-4 w-4 text-primary" />
            Install Camply on iOS to enable notifications
          </p>
          <ol className="list-decimal pl-5 space-y-1 text-muted-foreground">
            <li>
              Tap{" "}
              <strong className="text-foreground">
                Share → Add to Home Screen
              </strong>{" "}
              in Safari.
            </li>
            <li>
              Open <strong className="text-foreground">Camply</strong> from your
              Home Screen, then return here to enable notifications.
            </li>
          </ol>
        </div>
      )}

      {supportState === "native_app" && (
        <p className="text-xs text-muted-foreground">
          Browser &amp; PWA notifications are intended for desktop and mobile
          web browsers and are not active inside the native app WebView.
        </p>
      )}

      {supportState === "unsupported" && (
        <p className="text-xs text-muted-foreground">
          This browser does not support Web Push notifications, or this page is
          not served over HTTPS.
        </p>
      )}

      {supportState === "denied" && (
        <p role="alert" className="text-xs text-destructive">
          Notifications are blocked for this site in your browser settings.
          Allow notifications for Camply and reload this page to subscribe.
        </p>
      )}

      {supportState === "supported" && (
        <div className="flex flex-wrap items-center gap-2">
          {currentRegistered ? (
            <Badge variant="secondary">This device is enabled</Badge>
          ) : (
            <Button
              type="button"
              variant="secondary"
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
          )}
        </div>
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
              const isCurrent = Boolean(
                currentEndpoint && item.endpoint === currentEndpoint,
              );
              const isRemoving = pendingDeleteId === item.id;
              return (
                <li
                  key={item.id}
                  className="flex min-w-0 flex-col gap-2 rounded-md border bg-background p-2.5 sm:flex-row sm:items-center sm:justify-between"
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
