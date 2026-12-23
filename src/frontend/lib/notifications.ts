import { authReturnTo } from "@/lib/authRedirect";
import type { MeResponse } from "@/lib/structs";

export interface NotificationStatusSummary {
  configured: boolean;
  badgeLabel: string;
  providerLabel: string;
  detail: string;
}

/**
 * Determine whether a newly created eligible user should enter post-signup
 * notification onboarding before landing on their destination.
 *
 * Uses strict `=== false` checks so minimal test fixtures omitting the new
 * readiness fields never trigger unexpected redirects.
 */
export function shouldPromptNotificationOnboarding(
  user: MeResponse | null | undefined,
  options: { autoLogin: boolean },
): boolean {
  return (
    Boolean(user) &&
    !options.autoLogin &&
    user?.scanning_enabled !== false &&
    user?.notification_onboarding_completed === false &&
    user?.notifications_configured === false
  );
}

/**
 * Determine whether the unconfigured-notifications reminder banner and header
 * indicator dot should be displayed for the signed-in account.
 */
export function shouldShowUnconfiguredBanner(
  user: MeResponse | null | undefined,
  options: { inviteOnly: boolean; isInvited: boolean },
): boolean {
  return (
    Boolean(user) &&
    user?.notifications_configured === false &&
    user?.scanning_enabled !== false &&
    !user?.must_change_password &&
    (!options.inviteOnly || options.isInvited)
  );
}

/**
 * Sanitize a post-onboarding destination path, preventing open redirects and
 * loops back into onboarding or auth pages.
 */
export function safeOnboardingReturnTo(value: string | null): string {
  const destination = authReturnTo(value);
  const parsed = new URL(destination, window.location.origin);
  if (
    parsed.pathname === "/onboarding/notifications" ||
    parsed.pathname.startsWith("/onboarding/notifications/") ||
    parsed.pathname === "/auth" ||
    parsed.pathname.startsWith("/auth/")
  ) {
    return "/dashboard";
  }
  return destination;
}

function inferConfigured(user: MeResponse): boolean {
  if (typeof user.notifications_configured === "boolean") {
    return user.notifications_configured;
  }
  const provider = user.notification_provider ?? "pushover";
  if (provider === "web_push") {
    return (user.active_web_push_count ?? 0) > 0;
  }
  if (provider === "ntfy") {
    return Boolean(user.ntfy_topic?.trim());
  }
  return Boolean(user.pushover_token?.trim());
}

function formatServerHost(rawUrl: string | undefined): string {
  if (!rawUrl) return "ntfy.sh";
  try {
    return new URL(rawUrl).host || rawUrl;
  } catch {
    return rawUrl;
  }
}

/**
 * Build a concise, human-readable summary of a user's current notification
 * delivery status for Profile, Notifications, and Onboarding confirmation.
 */
export function getNotificationStatusSummary(
  user: MeResponse,
  nativeApp = false,
): NotificationStatusSummary {
  const configured = inferConfigured(user);
  const provider = user.notification_provider ?? "pushover";

  if (provider === "web_push") {
    const count = user.active_web_push_count ?? 0;
    const providerLabel = nativeApp ? "Phone notifications" : "Browser & phone";
    return {
      configured,
      badgeLabel: configured ? "Active" : "Not set up",
      providerLabel,
      detail: configured
        ? `${providerLabel} · ${count} ${count === 1 ? "device" : "devices"} registered`
        : `${providerLabel} · No devices registered yet`,
    };
  }

  if (provider === "ntfy") {
    const topic = user.ntfy_topic?.trim();
    const host = formatServerHost(
      user.ntfy_server_url ||
        user.ntfy_subscription_url ||
        user.ntfy_default_subscription_url ||
        "https://ntfy.sh",
    );
    return {
      configured,
      badgeLabel: configured ? "Active" : "Not set up",
      providerLabel: "ntfy",
      detail: topic ? `ntfy · ${topic} (${host})` : "ntfy · No topic saved yet",
    };
  }

  return {
    configured,
    badgeLabel: configured ? "Active" : "Not set up",
    providerLabel: "Pushover",
    detail: configured
      ? "Pushover · User key saved"
      : user.pushover_configured === false
        ? "Pushover · Not configured on this server"
        : "Pushover · No user key saved yet",
  };
}
