# Quickstart Validation Guide

## Prerequisites

- Repo dependencies installed (`task install` or `uv sync --locked --all-extras` + `pnpm install --frozen-lockfile`).

## End-to-End Automated Verification

1. **OpenAPI contract sync**:

   ```bash
   task api:generate && task api:check
   ```

   Expected: `API types match the backend contract.`

2. **Database migration round-trip (SQLite)**:

   ```bash
   task backend:test -- tests/db/test_notification_onboarding_migration.py
   ```

   Expected: Upgrades from `8f9b0edc2a71`, backfills existing users as completed, leaves newly inserted users `NULL`, downgrades cleanly, and re-upgrades.

3. **Backend router & docs tests**:

   ```bash
   task backend:test -- tests/server/routers/test_notification_onboarding.py tests/server/routers/test_web_push.py tests/server/routers/test_notification_test.py tests/server/routers/test_sessions.py tests/server/routers/test_admin_user_passwords.py tests/docs/test_docs.py
   ```

   Expected: All pass; `POST /api/me/notifications/test` uses `route: "/notifications"` and does not mutate `/api/me`.

4. **Frontend unit, integration & snapshot tests**:

   ```bash
   task frontend:test
   ```

   Expected: All Vitest suites pass including `NotificationSettings`, `NotificationBanner`, `Notifications`, `NotificationOnboarding`, `Profile`, `Header`, `Layout`, `ProtectedRoute`, `Dashboard`, `App`, `native-web-push`, and DOM snapshots.

5. **Full quality gates & production build**:
   ```bash
   task fix && task check && task lint && task backend:test && task frontend:build:static
   ```
   Expected: Zero type, lint, format, import-boundary, test, or build errors.

## Visual & Responsive Scenarios

Run Playwright snapshot/overflow checks if Chromium is available locally:

- `/notifications` (light/dark, desktop + mobile)
- `/onboarding/notifications` (light/dark, desktop + mobile)
- `/profile` (no embedded notification form; compact summary row)
- `/dashboard` with `notifications_configured: false` (slim reminder banner visible, header dot visible)
- Overflow sweep at 375px, 390px, and 768px (`scrollWidth <= innerWidth`).
