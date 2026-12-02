# Implementation Plan: PWA Web Push Notifications

**Branch**: `pwa-web-push`
**Spec**: [spec.md](spec.md)

## Constitution Check

- **I. Reliability & Precision**: Web Push delivery uses `Urgency: high`, revalidates scans pre-send just like Pushover/ntfy, classifies transient vs. permanent errors accurately, and auto-prunes expired (`404`/`410`) endpoints.
- **II. Type Safety & Static Analysis**: Strict Python type annotations (`mypy`), Ruff formatting/linting, Import Linter contracts, OpenAPI codegen sync (`task api:check`), TypeScript (`tsc`), Oxlint, and Oxfmt.
- **III. Modern Workflow & Automation**: All quality checks and codegen run via `task`.
- **IV. Monorepos & Separation of Concerns**:
  - `cryptography==50.0.2` is added to the `distributed` extra (matching `server`, mirroring `prometheus-client`) so worker-only installs can encrypt/sign Web Push notifications without installing `server` dependencies.
  - Base `camply-web` stays free of `cryptography`; `camply.notifications.web_push` is guarded with a lazy/optional `cryptography` import and declared as an explicit Import Linter gateway exception in `"Base dependencies stay optional-free"`.
  - `"Workers avoid server dependencies"` removes `cryptography` because it is now a shared runtime extra (like `prometheus_client`).
- **V. Automated Verification**: Comprehensive unit tests (including RFC 8291 Appendix A crypto vector + real decryptor round-trip), API router tests, worker/outbox/distributed dispatch tests, frontend unit tests, and packaging isolation tests.

## Technical Architecture

### 1. Database & Configuration (`src/camply/db/`)

- `src/camply/db/models/web_push.py`:
  - `WebPushVapidKey` (`web_push_vapid_keys`): singleton table (`id = 1`, check constraint) storing base64url `public_key`, `private_key`, `subject`, `created_at`, `updated_at`.
  - `WebPushSubscription` (`web_push_subscriptions`): `id` (UUID PK), `user_id` (UUID FK -> `users.id` ON DELETE CASCADE, indexed), `endpoint` (String 2048, unique), `p256dh` (String 255), `auth` (String 255), `device_label` (String 120, nullable), `user_agent` (String 512, nullable), `created_at`, `updated_at`, `last_used_at` (nullable).
- `src/camply/db/models/users.py`:
  - Extend `User.notification_provider` type to `Literal["pushover", "ntfy", "web_push"]` and add `web_push_subscriptions` relationship with cascade delete.
- `src/camply/db/notification_config.py`:
  - Add `NotificationProviderName = Literal["pushover", "ntfy", "web_push"]`.
  - Add `WebPushConfig` (`env_prefix="CAMPLY_VAPID_"`) with optional `public_key`, `private_key`, `subject`, plus validation (both keys or neither; valid `mailto:`/`https:` subject; default subject derived from `CAMPLY_ADMIN_EMAIL` / `mailto:admin@camply.local`).
- Additive Alembic migration from head `a1c3e5f7b9d2` compatible with both SQLite and PostgreSQL.

### 2. Web Push Crypto, VAPID Manager & Provider (`src/camply/notifications/web_push.py`)

- Pure `cryptography` + `httpx2` implementation (no extra third-party libraries):
  - `VapidKeyPair` dataclass (`public_key`, `private_key`, `subject`).
  - `generate_vapid_keypair()` using ECDSA P-256 (`SECP256R1`), returning unpadded base64url 65-byte uncompressed public key + 32-byte raw private scalar.
  - `get_or_create_vapid_keys(session)` checking env overrides first, then querying/inserting singleton DB row with `IntegrityError` race handling and committing durability.
  - `encrypt_web_push_payload(plaintext, p256dh, auth)` implementing RFC 8291 (`aes128gcm`) + RFC 8188 single-record framing.
  - `build_vapid_headers(endpoint, vapid_keys)` implementing RFC 8292 ES256 JWT (64-byte IEEE P1363 raw signature).
  - `WebPushProvider(BaseNotificationProvider)`:
    - Multi-subscription fan-out (`send_to_subscriptions`) returning `WebPushDeliveryResult(sent_ids, expired_ids, transient_failures, permanent_failures)`.
    - Classifies 2xx as success, `404`/`410` as expired (prunable), `429`/`5xx`/transport/timeout as transient, other 4xx/bad keys as permanent.
    - Builds compact JSON payload containing `title`, `body`, `icon`, `badge`, `tag`, and `data: { url, scan_id, park_name, booking_url }`.
- Re-export in `src/camply/worker/notifications/web_push.py`.

### 3. Worker, Outbox, & Server Integration

- **Scanner & Alerts**:
  - `src/camply/worker/engine/alerts.py` & `area_alerts.py`: include `scan_id` in summary metadata.
  - `src/camply/worker/engine/scanner.py`: support `channel == "web_push"` and `dispatch_web_push` callback.
  - `src/camply/worker/tasks/scanner.py`: dispatch `notifications.send_web_push`.
  - `src/camply/worker/tasks/notifications.py`: add `notifications.send_web_push` task with retry on transient errors only.
  - `src/camply/worker/engine/notifications.py`: load user subscriptions & VAPID keys, deliver outside DB session, prune expired (`404`/`410`) and stamp `last_used_at`.
  - `src/camply/worker/outbox.py`: resolve `web_push` channel, deliver, prune expired subscriptions, classify outcomes (`success`/`retry`/`failure`/`skipped`).
- **API Endpoints (`src/camply/server/routers/me.py`, `access.py`, `schemas.py`, `auth.py`)**:
  - `GET /api/me/web-push/config` -> `{ vapid_public_key }`
  - `GET /api/me/web-push/subscriptions` -> `{ items: [...] }` (no `p256dh` or `auth`)
  - `POST /api/me/web-push/subscriptions` -> upsert by `endpoint` (transferring ownership on re-register), return item without secrets
  - `DELETE /api/me/web-push/subscriptions/{subscription_id}` -> owner-scoped deletion
  - `POST /api/me/notifications/test` -> support `web_push` provider, pruning expired subscriptions
  - `POST /api/request-access` -> include admins using `web_push` in best-effort alerts with `/admin/invitations` route

### 4. PWA Frontend & Settings UI (`src/frontend/`)

- Generate PNG PWA icons in `src/frontend/public/icons/` (`icon-192.png`, `icon-512.png`, `icon-512-maskable.png`, `apple-touch-icon.png`) from `src/frontend/public/branding/camply.png`.
- Add `src/frontend/public/manifest.webmanifest` and `src/frontend/public/sw.js` (no `fetch` handler).
- Update `src/frontend/index.html` with manifest link and iOS/PWA meta tags.
- Update `src/camply/cli/nginx/server.conf` with `Cache-Control: no-cache` for `/sw.js`.
- Add `src/frontend/lib/web-push.ts` with Capacitor WebView guard, iOS Safari standalone detection, SW registration, and PushManager subscribe/unsubscribe helpers.
- Register SW passively on startup in `src/frontend/main.tsx` (no-op in Capacitor / unsupported environments).
- Update `src/frontend/components/NotificationSettings.tsx`, `src/frontend/lib/api.ts`, `src/frontend/lib/structs.ts`, `src/frontend/components/admin/labels.ts`.
- Regenerate `src/frontend/lib/api/generated/schema.ts` via `task api:generate`.

### 5. Documentation & Verification

- Update `docs/architecture/DESIGN_NOTIFICATIONS.md`, `docs/operations/CONFIGURATION.md`, `docs/CHECKLIST.md`, and `docs/specs/index.md`.
- Run `task fix`, `task lint`, `task check`, `task api:check`, `task test`, `task docs:check`.
