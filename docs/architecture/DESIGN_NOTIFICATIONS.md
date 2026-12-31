# Notification Architecture

camply separates availability detection from alert delivery so provider checks never block on outbound HTTP calls and every pending alert is revalidated right before sending.

## Interface and payload

All notification channels implement `BaseNotificationProvider` under `camply.notifications` and accept a `NotificationDTO` (`title`, `message`, `booking_url`, `url_title`, `park_name`, `campsite_name`, `start_date`, `end_date`, `metadata`).

`CAMPLY_NOTIFICATION_MODE` controls alert granularity across both runtimes:

- **`summary` (default):** Sends one alert per saved scan when new matching sites open, linking to `{CAMPLY_APP_URL}/dashboard/scans/{scan_id}#results`.
- **`direct`:** Sends individual site alerts pointing directly to the provider's booking URL.

## Supported channels

Each user enables one or more channels simultaneously via `users.notification_providers` (`web_push`, `ntfy`, and/or `pushover`):

- **Pushover:** Requires the user's Pushover User Key and an application token. Users can supply their own application token or select the optional deployment token configured through `PUSHOVER_APP_TOKEN`.
- **ntfy:** Assigns each user an editable unique topic (`camply-<7-char-id>`), using `CAMPLY_NTFY_SUBSCRIPTION_URL` (default `https://ntfy.sh`) for user subscriptions and optional `CAMPLY_NTFY_PUBLISH_URL` for private server-side publishing. Users can also supply a custom server URL and optional bearer token.
- **Browser, PWA, and native app (Web Push):** Uses RFC 8291 (`aes128gcm`) encryption and RFC 8292 (VAPID ES256 JWT) via `pywebpush` and the shared async `httpx2` transport with zero manual configuration:
  - Auto-generates and stores an ECDSA P-256 VAPID keypair in `web_push_vapid_keys` unless `CAMPLY_VAPID_*` overrides are supplied.
  - Stores per-device subscriptions in `web_push_subscriptions` (unique `endpoint`, never returning `p256dh`, `auth`, or the private key), prunes `404`/`410` browser endpoints on delivery, and classifies transient (`429`/`5xx`/transport) vs. permanent errors.
  - Displays notifications via a lightweight `sw.js` service worker (no `fetch` interception; skipped inside Capacitor WebViews) that routes clicks to validated same-origin paths.
- **Native mobile push relay:** Capacitor devices register an attested bridge URL through `/api/me/web-push/subscriptions`. The server encrypts and sends directly to the subscription URL; the [hosted push relay](https://github.com/juftin/camply-web/tree/main/deploy/push-bridge) forwards opaque ciphertext via FCM to Android or APNs. Self-hosted servers need no mobile push credentials.

`POST /api/me/notifications/test` validates unsaved settings and sends a single test message for the target method without creating a scan, outbox record, or altering onboarding state. Web Push test alerts route taps to `/notifications`.

Account responses (`GET /api/me`, `PATCH /api/me`, `POST /api/login`, `POST /api/login/exchange`, and `POST /api/change-password`) expose `notification_providers` (canonical list of enabled channels) plus derived readiness metadata: `notifications_configured` (True when any enabled channel is deliverable), `active_web_push_count` (with per-runtime breakdowns `active_mobile_app_push_count`, `active_pwa_push_count`, and `active_browser_push_count`, excluding expired subscriptions), `notification_onboarding_completed`, and `pushover_configured` (shared application token availability). They also expose `pushover_app_token_source` and `pushover_app_token_configured` (a personal application token is saved). Application tokens stay server-side. Fresh device enrollment auto-enables `web_push` without clearing other enabled methods, while background renewal preserves paused channels. Each subscription resolves a server-authoritative `client_type` (`mobile_app`, `pwa`, or `browser`) stored on `web_push_subscriptions.client_type`: hosted relay endpoints always classify as `mobile_app`, non-native endpoints accept `pwa` or `browser`, and legacy rows default iOS labels/user-agents to `pwa`. Scanner fan-out enqueues one independent `notification_outbox` row (unique per `(detection_id, scan_id, channel, delivery_key)`) or Celery task per enabled channel, and admin access-request alerts notify every enabled method.

## Pre-send revalidation and delivery paths

Before sending any queued alert, both runtimes recheck scan ownership, active status, user eligibility, current UTC date cutoff, `allowed_weekdays`, `min_stay_length`, and target linkage (`scan_revision` for area scans). Unmatched deliveries are skipped cleanly.

- **Standalone outbox:** Writes `notification_outbox` rows atomically with `scan_results`, retries transient failures after 120s (up to 4 attempts), and prunes terminal rows after 24h.
- **Distributed tasks:** Enqueues `notifications.send_pushover`, `notifications.send_ntfy`, or `notifications.send_web_push`. Campground scans pass the enabled push channel so Mobile App alerts target native relay registrations and Browser & PWA alerts target web subscriptions.
- **Area scan coalescing:** `area_alerts.py` batches new recreation-area openings under `delivery_key="area-summary"` across a 5s window. Standalone drains due rows locally; distributed mode schedules `notifications.send_area_alerts` via Celery `eta` with heartbeat recovery for orphans.

## Native registration lifecycle

Notification settings recheck the signed-in phone's registration when the app returns to the foreground and restore the “This device” badge when the lookup succeeds.

Native renewal retains a retired registration's link to its successor during the expiry grace period. A removal from stale device settings follows that link so the replacement stops receiving alerts.

The standalone runner and Celery Beat check daily for phone registrations in the final seven days of the 180-day relay lifetime. The check requires an active scan and enabled phone alerts. Camply sends the reminder to each eligible expiring registration, regardless of other devices or alert channels. Tapping it opens Notification settings.

The worker claims the attempt on the subscription before sending. A new registration has its own attempt, and concurrent runs or restarts cannot repeat the warning for the old registration. Delivery is best effort because a network failure can leave the relay outcome unknown.

## Permit and tour alerts

Permit and tour checks commit credential-free offering alerts to the outbox in both deployment modes. The standalone consumer drains due rows locally. The distributed consumer checks for due rows periodically, so a committed alert survives worker interruption before dispatch.

Delivery rechecks the scan definition revision, watch eligibility, and currently matching opening. A new or materially edited watch starts with an empty match baseline. Pausing invalidates pending alerts and preserves the baseline for resume.
