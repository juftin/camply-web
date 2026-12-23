# Notification Architecture

camply separates availability detection from alert delivery so provider checks never block on outbound HTTP calls and every pending alert is revalidated right before sending.

## Interface and payload

All notification channels implement `BaseNotificationProvider` under `camply.notifications` and accept a `NotificationDTO` (`title`, `message`, `booking_url`, `url_title`, `park_name`, `campsite_name`, `start_date`, `end_date`, `metadata`).

`CAMPLY_NOTIFICATION_MODE` controls alert granularity across both runtimes:

- **`summary` (default):** Sends one alert per saved scan when new matching sites open, linking to `{CAMPLY_APP_URL}/dashboard/scans/{scan_id}#results`.
- **`direct`:** Sends individual site alerts pointing directly to the provider's booking URL.

## Supported channels

Each user chooses **Pushover** (default), **ntfy**, or **Browser / PWA notifications** (`web_push`) in account settings:

- **Pushover:** Requires a deployment `PUSHOVER_APP_TOKEN` and the user's Pushover user key.
- **ntfy:** Assigns each user an editable unique topic (`camply-<7-char-id>`), using `CAMPLY_NTFY_SUBSCRIPTION_URL` (default `https://ntfy.sh`) for user subscriptions and optional `CAMPLY_NTFY_PUBLISH_URL` for private server-side publishing. Users can also supply a custom server URL and optional bearer token.
- **Browser, PWA, and native app (Web Push):** Uses RFC 8291 (`aes128gcm`) encryption and RFC 8292 (VAPID ES256 JWT) via `pywebpush` and the shared async `httpx2` transport with zero manual configuration:
  - Auto-generates and stores an ECDSA P-256 VAPID keypair in `web_push_vapid_keys` unless `CAMPLY_VAPID_*` overrides are supplied.
  - Stores per-device subscriptions in `web_push_subscriptions` (unique `endpoint`, never returning `p256dh`, `auth`, or the private key), prunes `404`/`410` browser endpoints on delivery, and classifies transient (`429`/`5xx`/transport) vs. permanent errors.
  - Displays notifications via a lightweight `sw.js` service worker (no `fetch` interception; skipped inside Capacitor WebViews) that routes clicks to validated same-origin paths.
- **Native mobile push relay:** Capacitor devices register an attested bridge URL through `/api/me/web-push/subscriptions`. The server encrypts and sends directly to the subscription URL; the [hosted push relay](https://github.com/juftin/camply-web/tree/main/deploy/push-bridge) forwards opaque ciphertext via FCM to Android or APNs. Self-hosted servers need no mobile push credentials.

`POST /api/me/notifications/test` validates unsaved settings and sends a single test message without creating a scan or outbox record.

## Pre-send revalidation and delivery paths

Before sending any queued alert, both runtimes recheck scan ownership, active status, user eligibility, current UTC date cutoff, `allowed_weekdays`, `min_stay_length`, and target linkage (`scan_revision` for area scans). Unmatched deliveries are skipped cleanly.

- **Standalone outbox:** Writes `notification_outbox` rows atomically with `scan_results`, retries transient failures after 120s (up to 4 attempts), and prunes terminal rows after 24h.
- **Distributed tasks:** Enqueues `notifications.send_pushover`, `notifications.send_ntfy`, or `notifications.send_web_push`.
- **Area scan coalescing:** `area_alerts.py` batches new recreation-area openings under `delivery_key="area-summary"` across a 5s window. Standalone drains due rows locally; distributed mode schedules `notifications.send_area_alerts` via Celery `eta` with heartbeat recovery for orphans.
