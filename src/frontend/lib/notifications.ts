import { authReturnTo } from "@/lib/authRedirect";
import type {
  MeResponse,
  NotificationProvider,
  WebPushClientType,
  WebPushSubscriptionItem,
} from "@/lib/structs";

export const NOTIFICATION_PROVIDER_ORDER: readonly NotificationProvider[] = [
  "mobile_app",
  "web_push",
  "ntfy",
  "pushover",
];

export interface NotificationStatusSummary {
  configured: boolean;
  activeMethodCount: number;
  badgeLabel: string;
  providerLabel: string;
  detail: string;
}

export interface WebPushEnrollmentCounts {
  mobileApp: number;
  pwa: number;
  browser: number;
  total?: number;
}

export interface WebPushEnrollmentSummary {
  hasAny: boolean;
  total: number;
  activeTypes: WebPushClientType[];
  headline: string;
  compactBadge: string;
  detail: string;
}

const NATIVE_RELAY_PATH_PATTERN = /\/api\/push\/v1\/push\/[A-Za-z0-9_-]{32}$/;

/**
 * Determine the client runtime for a push subscription, preferring the
 * server-resolved ``client_type`` field and falling back to safe heuristics.
 */
export function resolveSubscriptionClientType(
  item: Pick<
    WebPushSubscriptionItem,
    "client_type" | "endpoint" | "device_label" | "user_agent"
  >,
): WebPushClientType {
  if (
    item.client_type === "mobile_app" ||
    item.client_type === "pwa" ||
    item.client_type === "browser"
  ) {
    return item.client_type;
  }
  try {
    const pathname = new URL(item.endpoint, "https://example.test").pathname;
    if (NATIVE_RELAY_PATH_PATTERN.test(pathname)) {
      return "mobile_app";
    }
  } catch {
    // Ignore malformed endpoints during fallback inference.
  }
  if (
    item.device_label === "Camply on iOS" ||
    item.device_label === "Camply on Android"
  ) {
    return "mobile_app";
  }
  const labelLower = (item.device_label ?? "").toLowerCase();
  const uaLower = (item.user_agent ?? "").toLowerCase();
  if (
    labelLower.includes("iphone") ||
    labelLower.includes("ipad") ||
    uaLower.includes("iphone") ||
    uaLower.includes("ipad")
  ) {
    return "pwa";
  }
  return "browser";
}

/**
 * Human-readable label for a Web Push client runtime.
 */
export function formatWebPushClientType(kind: WebPushClientType): string {
  if (kind === "mobile_app") return "Mobile App";
  if (kind === "pwa") return "PWA";
  return "Browser";
}

/**
 * Tally active (non-expired) Web Push subscriptions by client runtime.
 */
export function countActiveWebPushByType(
  subscriptions: WebPushSubscriptionItem[],
): WebPushEnrollmentCounts & { total: number } {
  let mobileApp = 0;
  let pwa = 0;
  let browser = 0;
  for (const item of subscriptions) {
    if (item.expired_at) continue;
    const kind = resolveSubscriptionClientType(item);
    if (kind === "mobile_app") mobileApp += 1;
    else if (kind === "pwa") pwa += 1;
    else browser += 1;
  }
  return {
    mobileApp,
    pwa,
    browser,
    total: mobileApp + pwa + browser,
  };
}

/**
 * Build consistent headline, compact badge, and detail copy distinguishing
 * Mobile App, PWA, and Browser push enrollments.
 */
export function summarizeWebPushEnrollments(
  counts: WebPushEnrollmentCounts,
): WebPushEnrollmentSummary {
  const breakdownTotal = counts.mobileApp + counts.pwa + counts.browser;
  const total = counts.total ?? breakdownTotal;
  const activeTypes: WebPushClientType[] = [];
  const countByType: Record<WebPushClientType, number> = {
    mobile_app: counts.mobileApp,
    pwa: counts.pwa,
    browser: counts.browser,
  };
  if (counts.mobileApp > 0) activeTypes.push("mobile_app");
  if (counts.pwa > 0) activeTypes.push("pwa");
  if (counts.browser > 0) activeTypes.push("browser");

  if (total <= 0) {
    return {
      hasAny: false,
      total: 0,
      activeTypes: [],
      headline: "Browser & phone notifications",
      compactBadge: "Not set up",
      detail: "Browser & phone · No devices registered yet",
    };
  }

  if (activeTypes.length === 0) {
    return {
      hasAny: true,
      total,
      activeTypes: [],
      headline: "Browser & phone notifications",
      compactBadge: "Enrolled",
      detail: `Browser & phone · ${total} ${total === 1 ? "device" : "devices"} registered`,
    };
  }

  if (activeTypes.length === 1) {
    const only = activeTypes[0];
    const count = countByType[only];
    const label = formatWebPushClientType(only);
    const deviceWord = count === 1 ? "device" : "devices";
    const detailPrefix = only === "pwa" ? "PWA (Home Screen app)" : label;
    return {
      hasAny: true,
      total,
      activeTypes,
      headline: `${label} notifications`,
      compactBadge: `${label} enrolled`,
      detail: `${detailPrefix} · ${count} ${deviceWord} enrolled`,
    };
  }

  const labels = activeTypes.map(formatWebPushClientType);
  const headline =
    activeTypes.length === 2
      ? `${labels[0]} & ${labels[1]} notifications`
      : `${labels[0]}, ${labels[1]} & ${labels[2]} notifications`;
  const compactBadge =
    activeTypes.length === 2
      ? `${labels[0]} & ${labels[1]}`
      : "App, PWA & Browser";
  const detail = activeTypes
    .map((type) => `${formatWebPushClientType(type)} (${countByType[type]})`)
    .join(" · ");

  return {
    hasAny: true,
    total,
    activeTypes,
    headline,
    compactBadge,
    detail,
  };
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

/**
 * Return the account's enabled notification methods in canonical order.
 */
export function getEnabledProviders(user: MeResponse): NotificationProvider[] {
  const raw = user.notification_providers ?? [];
  const selected = new Set(raw);
  return NOTIFICATION_PROVIDER_ORDER.filter((provider) =>
    selected.has(provider),
  );
}

/**
 * Return a new canonical provider list with ``provider`` toggled on or off.
 */
export function toggleNotificationProvider(
  current: readonly NotificationProvider[],
  provider: NotificationProvider,
  enabled: boolean,
): NotificationProvider[] {
  const next = new Set(current);
  if (enabled) next.add(provider);
  else next.delete(provider);
  return NOTIFICATION_PROVIDER_ORDER.filter((item) => next.has(item));
}

function getWebPushCountsForSummary(
  user: MeResponse,
  subscriptions?: WebPushSubscriptionItem[],
): WebPushEnrollmentCounts & { total: number } {
  if (subscriptions) {
    return countActiveWebPushByType(subscriptions);
  }
  const mobileApp = user.active_mobile_app_push_count ?? 0;
  const pwa = user.active_pwa_push_count ?? 0;
  const browser = user.active_browser_push_count ?? 0;
  return {
    mobileApp,
    pwa,
    browser,
    total: user.active_web_push_count ?? mobileApp + pwa + browser,
  };
}

/**
 * Return True when the account has a stored Pushover user key.
 */
export function hasPushoverToken(user: MeResponse): boolean {
  return Boolean(user.pushover_token_configured ?? user.pushover_token?.trim());
}

/**
 * Return True when the account has a stored ntfy access token.
 */
export function hasNtfyAccessToken(user: MeResponse): boolean {
  return Boolean(
    user.ntfy_access_token_configured ?? user.ntfy_access_token?.trim(),
  );
}

/**
 * Return True when a single notification method has what it needs to deliver alerts.
 */
export function isProviderDeliverable(
  user: MeResponse,
  provider: NotificationProvider,
  subscriptions?: WebPushSubscriptionItem[],
): boolean {
  if (provider === "mobile_app") {
    return getWebPushCountsForSummary(user, subscriptions).mobileApp > 0;
  }
  if (provider === "web_push") {
    const counts = getWebPushCountsForSummary(user, subscriptions);
    return counts.pwa + counts.browser > 0;
  }
  if (provider === "ntfy") {
    return Boolean(user.ntfy_topic?.trim());
  }
  return (
    hasPushoverToken(user) &&
    (user.pushover_app_token_source === "personal"
      ? Boolean(user.pushover_app_token_configured)
      : user.pushover_configured !== false)
  );
}

/**
 * Return enabled notification methods that are currently deliverable.
 */
export function getDeliverableProviders(
  user: MeResponse,
  subscriptions?: WebPushSubscriptionItem[],
): NotificationProvider[] {
  return getEnabledProviders(user).filter((provider) =>
    isProviderDeliverable(user, provider, subscriptions),
  );
}

function inferConfigured(
  user: MeResponse,
  subscriptions?: WebPushSubscriptionItem[],
): boolean {
  if (!subscriptions && typeof user.notifications_configured === "boolean") {
    return user.notifications_configured;
  }
  return getDeliverableProviders(user, subscriptions).length > 0;
}

function formatServerHost(rawUrl: string | undefined): string {
  if (!rawUrl) return "ntfy.sh";
  try {
    return new URL(rawUrl).host || rawUrl;
  } catch {
    return rawUrl;
  }
}

function formatNtfyCompactDetail(user: MeResponse): string {
  const topic = user.ntfy_topic?.trim();
  const host = formatServerHost(
    user.ntfy_server_url ||
      user.ntfy_subscription_url ||
      user.ntfy_default_subscription_url ||
      "https://ntfy.sh",
  );
  return topic ? `ntfy (${topic} · ${host})` : "ntfy";
}

function formatSingleProviderLabel(
  provider: NotificationProvider,
  user: MeResponse,
  nativeApp: boolean,
  subscriptions?: WebPushSubscriptionItem[],
): { providerLabel: string; detail: string } {
  if (provider === "mobile_app") {
    const counts = getWebPushCountsForSummary(user, subscriptions);
    const deviceWord = counts.mobileApp === 1 ? "device" : "devices";
    return {
      providerLabel: "Mobile App notifications",
      detail:
        counts.mobileApp > 0
          ? `Mobile App · ${counts.mobileApp} ${deviceWord} enrolled`
          : "Mobile App · No devices registered yet",
    };
  }
  if (provider === "web_push") {
    const counts = getWebPushCountsForSummary(user, subscriptions);
    const summary = summarizeWebPushEnrollments({
      mobileApp: 0,
      pwa: counts.pwa,
      browser: counts.browser,
    });
    return {
      providerLabel: summary.hasAny
        ? summary.headline
        : nativeApp
          ? "Browser & PWA"
          : "Browser & PWA notifications",
      detail: summary.detail,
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
      providerLabel: "ntfy",
      detail: topic ? `ntfy · ${topic} (${host})` : "ntfy · No topic saved yet",
    };
  }
  const hasKey = hasPushoverToken(user);
  return {
    providerLabel: "Pushover",
    detail: isProviderDeliverable(user, "pushover")
      ? "Pushover · User key saved"
      : hasKey
        ? "Pushover · Application token required"
        : "Pushover · No user key saved yet",
  };
}

/**
 * Build a concise, human-readable summary of a user's active notification
 * methods and enrolled devices for Profile, Notifications, and Onboarding.
 */
export function getNotificationStatusSummary(
  user: MeResponse,
  nativeApp = false,
  subscriptions?: WebPushSubscriptionItem[],
): NotificationStatusSummary {
  const deliverable = getDeliverableProviders(user, subscriptions);
  const configured =
    deliverable.length > 0 ||
    (!subscriptions && inferConfigured(user, subscriptions));

  if (!configured) {
    const webPushCounts = getWebPushCountsForSummary(user, subscriptions);
    const enabled = getEnabledProviders(user);
    if (enabled.length === 0 && webPushCounts.total > 0) {
      const summary = summarizeWebPushEnrollments(webPushCounts);
      return {
        configured: false,
        activeMethodCount: 0,
        badgeLabel: "Paused",
        providerLabel: summary.headline,
        detail: `${summary.detail} · Paused`,
      };
    }
    return {
      configured: false,
      activeMethodCount: 0,
      badgeLabel: "Not set up",
      providerLabel: nativeApp ? "Phone notifications" : "Browser & phone",
      detail: "No notification methods active yet",
    };
  }

  if (deliverable.length === 1) {
    const single = formatSingleProviderLabel(
      deliverable[0],
      user,
      nativeApp,
      subscriptions,
    );
    return {
      configured: true,
      activeMethodCount: 1,
      badgeLabel: "Active",
      ...single,
    };
  }

  if (deliverable.length > 1) {
    const parts: string[] = [];
    const labels: string[] = [];
    for (const provider of deliverable) {
      if (provider === "mobile_app") {
        const counts = getWebPushCountsForSummary(user, subscriptions);
        labels.push("Mobile App");
        parts.push(`Mobile App (${counts.mobileApp})`);
      } else if (provider === "web_push") {
        const counts = getWebPushCountsForSummary(user, subscriptions);
        const summary = summarizeWebPushEnrollments({
          mobileApp: 0,
          pwa: counts.pwa,
          browser: counts.browser,
        });
        labels.push(
          summary.activeTypes.length > 0
            ? summary.headline.replace(/ notifications$/, "")
            : "Browser & PWA",
        );
        parts.push(
          summary.activeTypes.length > 1
            ? summary.detail
            : summary.activeTypes.length === 1
              ? `${formatWebPushClientType(summary.activeTypes[0])} (${summary.total})`
              : `Browser & PWA (${summary.total})`,
        );
      } else if (provider === "ntfy") {
        labels.push("ntfy");
        parts.push(formatNtfyCompactDetail(user));
      } else {
        labels.push("Pushover");
        parts.push("Pushover");
      }
    }
    return {
      configured: true,
      activeMethodCount: deliverable.length,
      badgeLabel: `${deliverable.length} methods active`,
      providerLabel: labels.join(" + "),
      detail: parts.join(" · "),
    };
  }

  return {
    configured: true,
    activeMethodCount: 1,
    badgeLabel: "Active",
    providerLabel: "Notifications",
    detail: "Notifications enabled",
  };
}
