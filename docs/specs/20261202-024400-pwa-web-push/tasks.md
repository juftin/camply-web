# Tasks: PWA Web Push Notifications

- [x] **T001** Update `pyproject.toml`, `uv.lock`, and `src/camply/cli/serve.py` for shared `cryptography` in `distributed` extra and Import Linter gateway exception
- [x] **T002** Add `WebPushVapidKey` and `WebPushSubscription` ORM models, extend `User.notification_provider`, add `WebPushConfig`, and author additive Alembic migration
- [x] **T003** Implement RFC 8291 (`aes128gcm`), RFC 8292 (VAPID ES256 JWT), auto-generated DB VAPID manager, and `WebPushProvider` in `src/camply/notifications/web_push.py`
- [x] **T004** Wire `web_push` into worker alerts, scanner, engine notifications, outbox, Celery tasks, and worker re-exports
- [x] **T005** Add `/api/me/web-push/*` endpoints, extend `MeResponse`/`MeUpdateRequest`/`CurrentUser`, wire `POST /api/me/notifications/test` and admin access-request alerts
- [x] **T006** Generate PWA icons, add `manifest.webmanifest`, `sw.js`, iOS meta tags in `index.html`, and Nginx `sw.js` cache header
- [x] **T007** Implement `src/frontend/lib/web-push.ts`, passive SW registration in `main.tsx`, and Browser/PWA section in `NotificationSettings.tsx` (including iOS 2-step guide and device list)
- [x] **T008** Regenerate OpenAPI TypeScript schema (`task api:generate`) and update admin task labels
- [x] **T009** Add unit and integration tests for Web Push crypto/VAPID, API endpoints, worker/outbox/Celery delivery, frontend helpers/UI, and packaging isolation
- [x] **T010** Update `docs/architecture/DESIGN_NOTIFICATIONS.md`, `docs/operations/CONFIGURATION.md`, `docs/CHECKLIST.md`, and `docs/specs/index.md`
- [x] **T011** Run full quality gates (`task fix`, `task lint`, `task check`, `task api:check`, `task test`, `task docs:check`) and open PR
