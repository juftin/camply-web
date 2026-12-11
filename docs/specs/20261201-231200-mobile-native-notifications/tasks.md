# Tasks

- [x] Add `h2`, `cryptography`, and `pyjwt` to runtime extras, update import-linter contracts, and add `@capacitor/push-notifications`.
- [x] Add `MobileDevice` model, `User.notification_provider` `mobile` support, `MobilePushConfig`, and SQLite/PostgreSQL Alembic migration.
- [x] Implement `MobilePushProvider` for APNs HTTP/2 (ES256) and FCM HTTP v1 (RS256 OAuth2) with multi-device delivery and stale-token reporting.
- [x] Add `/api/me/devices` endpoints, `MeResponse` push capabilities, `mobile` test delivery, and admin access-request mobile alerts.
- [x] Wire `mobile` delivery into scanner dispatch, standalone outbox, Celery `notifications.send_mobile`, and area alerts with stale-token pruning.
- [x] Add Capacitor push registration, sign-out unregistration, safe notification-tap scan routing, and Profile `Mobile app` UI.
- [x] Update Android/iOS native files, sync Capacitor projects, regenerate OpenAPI client types, and update documentation and checklists.
- [x] Add comprehensive backend and frontend tests and pass `task check`, `task api:check`, and `task test`.
- [x] Add Gorush push relay support (`CAMPLY_GORUSH_*`), optional Gorush Helm chart deployment (disabled by default), and Gorush client/chart tests.
