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
- **Browser, PWA and native app (Web Push):** Uses standard RFC 8291 (`aes128gcm`) payload encryption and RFC 8292 (VAPID ES256 JWT) authentication using `pywebpush` encryption and the shared async `httpx2` transport with **zero manual configuration**. On first use, Camply auto-generates an ECDSA P-256 VAPID keypair and persists it in the singleton `web_push_vapid_keys` table (unless explicit `CAMPLY_VAPID_*` overrides are supplied). Each user can register multiple browsers/devices in `web_push_subscriptions` (unique `endpoint`, ownership stays with the registered user, never exposing `p256dh`, `auth`, or the VAPID private key via API). Delivery fans out to all active subscriptions, automatically prunes expired `404`/`410` endpoints, and classifies transient (`429`/`5xx`/transport) vs. permanent failures. A lightweight `sw.js` Service Worker (with no `fetch` interception, and skipped inside Capacitor native WebViews) displays native notifications and routes clicks to validated same-origin paths (such as `/dashboard/scans/{scan_id}#results`).

`POST /api/me/notifications/test` validates unsaved settings and sends a single test message directly through the chosen channel without creating a scan, outbox record, or altering onboarding state. Web Push test alerts route taps to `/notifications`.

Account responses (`GET /api/me`, `PATCH /api/me`, `POST /api/login`, `POST /api/login/exchange`, and `POST /api/change-password`) include derived readiness metadata: `notifications_configured`, `active_web_push_count` (excluding expired subscriptions), `notification_onboarding_completed`, and `pushover_configured`. Newly created accounts start with `users.notification_onboarding_completed_at = NULL`, while pre-existing accounts are backfilled during migration so only new signups enter post-signup onboarding. Setting `notification_onboarding_completed: true` on `PATCH /api/me`, saving a configured channel, or registering an active Web Push device while `web_push` is selected stamps completion idempotently.

Native devices use the same `/api/me/web-push/subscriptions` endpoint and the same notification channel. Capacitor obtains an attested bridge URL and saves its `endpoint`, `p256dh` and `auth` through that endpoint. The app server encrypts one record per device and sends it directly to its subscription URL. The [hosted Camply API relay](https://github.com/juftin/camply-web/tree/main/deploy/push-bridge) forwards native ciphertext through FCM to Android or APNs. Its opaque endpoints are bound to a server VAPID key and revocable by the enrolled app. The notification handlers decrypt locally. Self-hosted deployments use the same sender and need no mobile push credentials.

## Pre-send revalidation and delivery paths

Before sending any queued alert, both standalone and distributed adapters recheck scan ownership, active status, user eligibility, current UTC date cutoff, `allowed_weekdays`, `min_stay_length`, and target linkage (`scan_revision` for area scans). If no qualifying stay remains, the delivery is skipped cleanly.

- **Standalone outbox:** Inserts `notification_outbox` intents atomically in the same transaction as `scan_results`, retries transient failures after 120 seconds (up to 4 total attempts), and prunes terminal rows after 24 hours.
- **Distributed tasks:** Enqueues Celery tasks (`notifications.send_pushover`, `notifications.send_ntfy`, or `notifications.send_web_push`).
- **Area scan coalescing:** `area_alerts.py` batches new recreation-area openings under `delivery_key="area-summary"` across a 5-second window so multi-campground rounds produce one clean summary instead of a flood of messages. Standalone mode drains due rows in its local outbox loop; distributed mode schedules `notifications.send_area_alerts` on demand via Celery `eta` when windows are enqueued or retried, with heartbeat recovery for orphaned rows.
