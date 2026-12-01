# Mobile native notifications

Camply mobile users on Android and iOS can choose **Mobile app** (`mobile`) as their notification provider alongside Pushover and ntfy. Each account still routes newly detected alerts to its single selected provider; when `mobile` is selected, alerts are delivered directly from the Camply backend/worker to all registered mobile devices belonging to that user via **APNs HTTP/2** (iOS) and **FCM HTTP v1** (Android).

## Acceptance criteria

- Extend `notification_provider` to support `pushover`, `ntfy`, and `mobile`, keeping `pushover` as the existing default.
- Persist per-user mobile push device registrations (`mobile_devices` table with `id`, `user_id`, `platform` in `ios` | `android`, unique `push_token`, optional `device_name`, timestamps) via an additive Alembic migration compatible with both SQLite and PostgreSQL.
- Expose authenticated `/api/me/devices` endpoints to list, register/upsert, delete by device ID, and unregister by token without ever returning raw push tokens in API responses. Re-registering a physical push token under a newly signed-in user transfers ownership away from any previous account.
- Expose configured server push capabilities (`mobile_push_platforms`) on `GET /api/me` without exposing APNs private keys or FCM service account credentials.
- Implement `MobilePushProvider` supporting direct APNs HTTP/2 token-based authentication (ES256 `.p8` key, cached JWT) and FCM HTTP v1 OAuth2 service account authentication (RS256 assertion, cached access token), with strict response parsing, finite timeouts, no redirects, and stale-token detection (`Unregistered` / `BadDeviceToken` / `UNREGISTERED`).
- Deliver alerts for `mobile` users in both standalone (`notification_outbox`) and distributed (`notifications.send_mobile` Celery task + `notifications.send_area_alerts`) runtimes, as well as `POST /api/me/notifications/test` and best-effort admin access-request notifications. Automatically prune invalid/unregistered device tokens returned by APNs/FCM.
- Skip pending deliveries when a user switches away from `mobile`, is suspended/ineligible, has no registered devices, or when server push credentials are missing.
- Integrate `@capacitor/push-notifications` in the Capacitor 8 mobile client with Android `POST_NOTIFICATIONS` permission and a high-importance `camply_alerts` notification channel, plus iOS `AppDelegate` remote-notification token forwarding.
- Route notification taps (foreground, background, and cold-start) safely to the matching scan (`/dashboard/scans/<scan_id>#results`), preserving the destination across sign-in when unauthenticated, and opening validated external HTTPS booking links only when no internal scan route is present.
- Update Profile notification settings UI to support selecting **Mobile app**, enabling push permissions and registering the current device in the native app, viewing and removing registered devices on both mobile and web, and sending test notifications.
- Verify backend provider HTTP contracts, migrations, API endpoints, standalone outbox, Celery dispatch, packaging/import boundaries, and frontend unit/UI tests with mocked APNs/FCM and synthetic Capacitor events.
