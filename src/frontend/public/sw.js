/* Camply lightweight Web Push Service Worker (no fetch interception). */

function resolveSafeTargetUrl(rawUrl, scopeUrl) {
  const scope = new URL(scopeUrl || self.location.origin + "/");
  if (typeof rawUrl !== "string") {
    return scope.href;
  }
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    return scope.href;
  }

  // Reject protocol-relative URLs (e.g. //evil.example).
  if (trimmed.startsWith("//")) {
    return scope.href;
  }

  // Safe root-relative path: resolve within scope base path if hosted under a subpath.
  if (trimmed.startsWith("/")) {
    const basePath = scope.pathname.replace(/\/+$/, "");
    const combinedPath =
      basePath && !trimmed.startsWith(basePath + "/") && trimmed !== basePath
        ? basePath + trimmed
        : trimmed;
    const resolved = new URL(combinedPath, scope.origin);
    return resolved.origin === scope.origin ? resolved.href : scope.href;
  }

  // Only allow explicit http(s) URLs matching the Service Worker origin.
  try {
    const parsed = new URL(trimmed);
    if (
      (parsed.protocol === "https:" || parsed.protocol === "http:") &&
      parsed.origin === scope.origin
    ) {
      return parsed.href;
    }
  } catch {
    // Fall through to safe default scope URL.
  }

  return scope.href;
}

function parsePushPayload(event) {
  if (!event || !event.data) {
    return {};
  }
  try {
    const parsed = event.data.json();
    if (parsed && typeof parsed === "object") {
      return parsed;
    }
  } catch {
    try {
      const text = event.data.text();
      if (text) {
        return { body: text };
      }
    } catch {
      return {};
    }
  }
  return {};
}

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
  const payload = parsePushPayload(event);
  const scopeUrl = self.registration.scope || self.location.origin + "/";
  const defaultIcon = new URL("icons/notification-icon-192.png", scopeUrl).href;
  const defaultBadge = new URL("icons/badge-96.png", scopeUrl).href;

  const title =
    typeof payload.title === "string" && payload.title.trim()
      ? payload.title.trim()
      : "Camply Alert";
  const body =
    typeof payload.body === "string" && payload.body.trim()
      ? payload.body.trim()
      : typeof payload.message === "string" && payload.message.trim()
        ? payload.message.trim()
        : "A campsite matching your scan is available.";

  const data =
    payload.data && typeof payload.data === "object" ? payload.data : {};
  const scanId = typeof data.scan_id === "string" ? data.scan_id : null;
  const rawUrl =
    typeof data.url === "string"
      ? data.url
      : scanId
        ? `/dashboard/scans/${scanId}#results`
        : "/";

  const icon =
    typeof payload.icon === "string" && payload.icon.trim()
      ? resolveSafeTargetUrl(payload.icon, scopeUrl)
      : defaultIcon;
  const badge =
    typeof payload.badge === "string" && payload.badge.trim()
      ? resolveSafeTargetUrl(payload.badge, scopeUrl)
      : defaultBadge;

  const options = {
    body,
    icon,
    badge,
    tag:
      typeof payload.tag === "string" && payload.tag.trim()
        ? payload.tag.trim()
        : scanId
          ? `camply-scan-${scanId}`
          : "camply-alert",
    renotify: typeof payload.renotify === "boolean" ? payload.renotify : true,
    data: {
      url: resolveSafeTargetUrl(rawUrl, scopeUrl),
      scan_id: scanId,
    },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const scopeUrl = self.registration.scope || self.location.origin + "/";
  const notificationData =
    event.notification &&
    event.notification.data &&
    typeof event.notification.data === "object"
      ? event.notification.data
      : {};
  const targetUrl = resolveSafeTargetUrl(notificationData.url, scopeUrl);

  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((windowClients) => {
        for (const client of windowClients) {
          if (
            typeof client.url === "string" &&
            client.url.startsWith(new URL(scopeUrl).origin)
          ) {
            const navigatePromise =
              typeof client.navigate === "function" && client.url !== targetUrl
                ? client.navigate(targetUrl).catch(() => client)
                : Promise.resolve(client);
            return navigatePromise.then((navigated) =>
              navigated && typeof navigated.focus === "function"
                ? navigated.focus()
                : client.focus(),
            );
          }
        }
        if (typeof self.clients.openWindow === "function") {
          return self.clients.openWindow(targetUrl);
        }
        return undefined;
      }),
  );
});
