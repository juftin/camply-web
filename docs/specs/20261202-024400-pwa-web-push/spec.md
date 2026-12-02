# Feature Specification: PWA Web Push Notifications

**Feature Branch**: `pwa-web-push`
**Created**: 2026-12-02
**Status**: In Progress

## Overview

Enable end-to-end Progressive Web App (PWA) Web Push notifications in Camply with zero manual configuration required for self-hosters and hosted deployments alike. Users can receive native OS notifications directly in desktop browsers and installed mobile PWAs (including iOS Safari Home Screen PWAs) without configuring Pushover or ntfy.

## User Stories & Acceptance Criteria

### User Story 1 — Zero-Config PWA & Browser Notification Setup (P1)

As a Camply user, I can select **Browser / PWA notifications** in my Profile notification settings, enable notifications on the current browser or installed PWA in one click, and immediately receive a test notification without any administrator setup.

**Acceptance Scenarios**:

1. **Zero-config VAPID generation**: On a fresh deployment with no `CAMPLY_VAPID_*` environment variables configured, calling `GET /api/me/web-push/config` auto-generates an ECDSA P-256 VAPID keypair, persists it durably in the database (singleton row, race-safe under concurrent requests), and returns only the base64url public key.
2. **Environment override**: When `CAMPLY_VAPID_PUBLIC_KEY` and `CAMPLY_VAPID_PRIVATE_KEY` (and optional `CAMPLY_VAPID_SUBJECT`) are configured via environment variables, those credentials take precedence over database-generated keys.
3. **Device subscription**: Registering a subscription via `POST /api/me/web-push/subscriptions` persists the `endpoint`, `p256dh`, `auth`, optional `device_label`, and `user_agent` without returning `p256dh` or `auth` in any API response. Re-registering an existing `endpoint` updates keys and transfers ownership to the currently authenticated user.
4. **Test notification**: Clicking **Send test notification** sends a live Web Push notification to all registered subscriptions for the user without saving unsaved preferences.

### User Story 2 — Multi-Device Management & iOS Install Guidance (P1)

As a Camply user with multiple devices (e.g., laptop Chrome and iPhone PWA), I can view and remove individual registered browsers/devices, and if I visit Camply in iOS Safari before installing it to my Home Screen, I see clear 2-step installation instructions.

**Acceptance Scenarios**:

1. **Multi-device fan-out & management**: Users can register multiple browsers/devices, see each registered device in Profile with its label and "This device" badge when matching the active browser subscription, and remove individual subscriptions via `DELETE /api/me/web-push/subscriptions/{id}` (scoped strictly to the owning user).
2. **iOS Safari non-standalone guidance**: On iOS Safari when not running in standalone display mode, Notification Settings shows concise 2-step instructions ("Tap **Share → Add to Home Screen**, then open Camply from your Home Screen to enable notifications") instead of a broken subscribe button.
3. **Capacitor native WebView safety**: Inside Capacitor native mobile WebViews, Service Worker registration and Web Push setup are skipped cleanly without errors.

### User Story 3 — Reliable Availability Alert Delivery & Auto-Pruning (P1)

As a Camply user with **Browser / PWA notifications** selected, when a monitored campground or recreation area opens up, Camply delivers an encrypted Web Push alert to all of my active browsers/devices, opens the matching scan results page when clicked, and automatically removes expired subscriptions.

**Acceptance Scenarios**:

1. **Standards-compliant Web Push**: Payloads are encrypted using RFC 8291 (`aes128gcm`) and authenticated using RFC 8292 (VAPID ES256 JWT) with `TTL` and `Urgency: high` headers over `httpx2` + `cryptography`.
2. **Full runtime parity**: Web Push works identically across standalone outbox (`NotificationOutbox`), distributed Celery tasks (`notifications.send_web_push`), recreation-area coalesced summaries (`notifications.send_area_alerts`), `POST /api/me/notifications/test`, and best-effort admin access-request alerts.
3. **Automatic pruning & retry classification**: Push endpoints returning HTTP `404` or `410` are automatically deleted from `web_push_subscriptions`. Partial success across multiple devices counts as delivered; transient failures (`429`, `5xx`, network timeouts) trigger retries when no device succeeded; permanent failures fail cleanly without retrying.
4. **Safe notification click routing**: Clicking a notification closes it and focuses an existing Camply window or opens the validated same-origin path (e.g. `/dashboard/scans/{scan_id}#results`), rejecting cross-origin or unsafe URLs.

### User Story 4 — Installable PWA Manifest & Non-Intrusive Service Worker (P2)

As a Camply user on desktop or mobile, I can install Camply as a standalone PWA with branded icons and colors, and the Service Worker never interferes with `/api/*`, `/docs/*`, standalone hosting, Nginx proxying, or Cloudflare Pages Functions.

**Acceptance Scenarios**:

1. **Manifest & meta tags**: `manifest.webmanifest` defines `display: "standalone"`, Campfire Tent colors (`#a35b1f` / `#f8f5ef`), and 192px/512px/maskable PNG icons derived from Camply branding; `index.html` includes manifest link, theme-color, and iOS PWA meta tags + `apple-touch-icon`.
2. **Zero fetch interception**: `sw.js` only listens to `install`, `activate`, `push`, and `notificationclick` (no `fetch` handler), ensuring zero interference with API calls, docs, or static hosting.

## Security & Privacy Requirements

- Never expose VAPID private keys or subscription `p256dh` / `auth` secrets in API responses, logs, or outbox/Celery payloads.
- Reject non-HTTPS or credential-bearing subscription endpoints and invalid P-256/auth key material at the API boundary.
- Disable HTTP redirects (`follow_redirects=False`) when posting to push service endpoints.
- Validate notification click URLs in `sw.js` to allow only same-origin paths.
- Keep the base `camply-web` CLI package free of `cryptography` and optional runtime dependencies.
