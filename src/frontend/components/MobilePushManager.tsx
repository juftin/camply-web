import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { PushNotifications } from "@capacitor/push-notifications";
import { useAuth } from "@/hooks/useAuth";
import { registerMyDevice } from "@/lib/api";
import {
  consumePendingNotificationRoute,
  ensureMobilePushRegisteredIfGranted,
  getMobilePushPlatform,
  openExternalNotificationUrl,
  resolveNotificationTapTarget,
  storePendingNotificationRoute,
} from "@/lib/mobile-push";

/**
 * Coordinates native push token refresh and notification-tap navigation inside
 * the Capacitor mobile client. No-ops on ordinary web builds.
 */
export function MobilePushManager() {
  const { user, isReady } = useAuth();
  const navigate = useNavigate();
  const syncedKeyRef = useRef<string | null>(null);
  const userRef = useRef(user);
  userRef.current = user;

  // Listen for notification taps (foreground, background, and cold start).
  useEffect(() => {
    if (!getMobilePushPlatform()) return;
    let active = true;

    const listener = PushNotifications.addListener(
      "pushNotificationActionPerformed",
      (event) => {
        if (!active) return;
        const target = resolveNotificationTapTarget(
          event.notification.data as Record<string, unknown> | undefined,
        );
        if (!target) return;
        if (target.kind === "external") {
          void openExternalNotificationUrl(target.url).catch(() => {});
          return;
        }
        if (userRef.current) {
          void navigate(target.path);
        } else {
          storePendingNotificationRoute(target.path);
        }
      },
    );

    return () => {
      active = false;
      void listener.then((handle) => handle.remove()).catch(() => {});
    };
  }, [navigate]);

  // Complete navigation to a tapped scan once authentication finishes.
  useEffect(() => {
    if (!getMobilePushPlatform() || !isReady || !user) return;
    const pending = consumePendingNotificationRoute();
    if (pending) {
      void navigate(pending, { replace: true });
    }
  }, [isReady, user, navigate]);

  // Keep the device push token registered/fresh when mobile push is active and granted.
  useEffect(() => {
    const platform = getMobilePushPlatform();
    if (
      !platform ||
      !isReady ||
      !user ||
      user.notification_provider !== "mobile"
    ) {
      return;
    }
    const syncKey = `${user.id}:${platform}`;
    if (syncedKeyRef.current === syncKey) return;

    let cancelled = false;
    void ensureMobilePushRegisteredIfGranted()
      .then((registration) => {
        if (cancelled || !registration) return;
        return registerMyDevice({
          platform: registration.platform,
          push_token: registration.pushToken,
          device_name: registration.deviceName,
        }).then(() => {
          if (!cancelled) syncedKeyRef.current = syncKey;
        });
      })
      .catch(() => {
        // Silent background refresh; user can re-enable explicitly in Profile.
      });

    return () => {
      cancelled = true;
    };
  }, [isReady, user]);

  return null;
}
