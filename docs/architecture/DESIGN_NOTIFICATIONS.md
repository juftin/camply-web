# Notification Architecture

camply separates availability detection from alert delivery so provider checks never block on outbound HTTP calls and every pending alert is revalidated right before sending.

## Interface and payload

All notification channels implement `BaseNotificationProvider` under `camply.notifications` and accept a `NotificationDTO` (`title`, `message`, `booking_url`, `url_title`, `park_name`, `campsite_name`, `start_date`, `end_date`, `metadata`).

`CAMPLY_NOTIFICATION_MODE` controls alert granularity across both runtimes:

- **`summary` (default):** Sends one alert per saved scan when new matching sites open, linking to `{CAMPLY_APP_URL}/dashboard/scans/{scan_id}#results`.
- **`direct`:** Sends individual site alerts pointing directly to the provider's booking URL.

## Supported channels

Each user chooses **Pushover** (default), **ntfy**, **Mobile app** (`mobile`), or **Browser / PWA notifications** (`web_push`) in account settings:

- **Pushover:** Requires a deployment `PUSHOVER_APP_TOKEN` and the user's Pushover user key.
- **ntfy:** Assigns each user an editable unique topic (`camply-<7-char-id>`), using `CAMPLY_NTFY_SUBSCRIPTION_URL` (default `https://ntfy.sh`) for user subscriptions and optional `CAMPLY_NTFY_PUBLISH_URL` for private server-side publishing. Users can also supply a custom server URL and optional bearer token.
- **Mobile app (`mobile`):** Delivers to all registered iOS (APNs HTTP/2) and Android (FCM HTTP v1) devices stored in `mobile_devices`, either through a self-hosted [Gorush](https://github.com/appleboy/gorush) push gateway (`CAMPLY_GORUSH_URL`, also available as an opt-in Helm chart component) or directly using APNs ES256 `.p8` and FCM RS256 OAuth2 credentials. Users register devices from the Capacitor mobile app via `POST /api/me/devices`, manage or remove them via `GET /api/me/devices` and `DELETE /api/me/devices/{device_id}`, and unregister the active token on sign-out via `POST /api/me/devices/unregister`. Permanently invalid tokens (`Unregistered` / `BadDeviceToken` / `UNREGISTERED` / `NotRegistered`) returned by Gorush, APNs, or FCM are automatically pruned. Notification payloads carry `scan_id` and `route` (`/dashboard/scans/{scan_id}#results`) so tapping an alert opens the matching scan in the mobile app.
- **Browser / PWA (Web Push):** Uses standard RFC 8291 (`aes128gcm`) payload encryption and RFC 8292 (VAPID ES256 JWT) authentication over `httpx2` + `cryptography` with **zero manual configuration**. On first use, Camply auto-generates an ECDSA P-256 VAPID keypair and persists it in the singleton `web_push_vapid_keys` table (unless explicit `CAMPLY_VAPID_*` overrides are supplied). Each user can register multiple browsers/devices in `web_push_subscriptions` (unique `endpoint`, transferring ownership on re-register, never exposing `p256dh`, `auth`, or the VAPID private key via API). Delivery fans out to all active subscriptions, automatically prunes expired `404`/`410` endpoints, and classifies transient (`429`/`5xx`/transport) vs. permanent failures. A lightweight `sw.js` Service Worker (with no `fetch` interception, and skipped inside Capacitor native WebViews) displays native notifications and routes clicks to validated same-origin paths (such as `/dashboard/scans/{scan_id}#results`).

`POST /api/me/notifications/test` validates unsaved settings and sends a single test message directly through the chosen channel without creating a scan or outbox record.

## Pre-send revalidation and delivery paths

Before sending any queued alert, both standalone and distributed adapters recheck scan ownership, active status, user eligibility, current UTC date cutoff, `allowed_weekdays`, `min_stay_length`, and target linkage (`scan_revision` for area scans). If no qualifying stay remains, the delivery is skipped cleanly.

- **Standalone outbox:** Inserts `notification_outbox` intents atomically in the same transaction as `scan_results`, retries transient failures after 120 seconds (up to 4 total attempts), and prunes terminal rows after 24 hours.
- **Distributed tasks:** Enqueues Celery tasks (`notifications.send_pushover`, `notifications.send_ntfy`, `notifications.send_mobile`, or `notifications.send_web_push`).
- **Area scan coalescing:** `area_alerts.py` batches new recreation-area openings under `delivery_key="area-summary"` across a 5-second window so multi-campground rounds produce one clean summary instead of a flood of messages. Standalone mode drains due rows in its local outbox loop; distributed mode schedules `notifications.send_area_alerts` on demand via Celery `eta` when windows are enqueued or retried, with heartbeat recovery for orphaned rows.
