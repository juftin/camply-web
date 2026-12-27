---
description: "Task list for notification onboarding, standalone configuration, and reminder banner"
---

# Tasks: Notification Onboarding, Standalone Configuration, and Reminder Banner

**Input**: Design documents from `docs/specs/20261223-200623-notification-onboarding/`
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api-and-ui.md](contracts/api-and-ui.md)

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`)

## Phase 1: Setup

**Purpose**: Establish spec artifacts and baseline verification.

- [x] T001 Initialize Spec-Kit feature directory and author `docs/specs/20261223-200623-notification-onboarding/spec.md` and `checklists/requirements.md`
- [x] T002 Generate `plan.md`, `research.md`, `data-model.md`, `contracts/api-and-ui.md`, and `quickstart.md` in `docs/specs/20261223-200623-notification-onboarding/`

---

## Phase 2: Foundational (Backend Persistence & API Contract)

**Purpose**: Add onboarding completion persistence and server-side readiness metadata needed by all user stories.

- [x] T003 [US4] Add nullable `notification_onboarding_completed_at` (`DateTime(timezone=True)`) column to `User` in `src/camply/db/models/users.py`
- [x] T004 [US4] Add Alembic migration `src/camply/db/migrations/versions/a7c9e1f3b5d2_notification_onboarding.py` revising `8f9b0edc2a71` with `CURRENT_TIMESTAMP` backfill for existing rows and SQLite `batch_alter_table`
- [x] T005 [P] [US4] Expose `notification_onboarding_completed_at: datetime.datetime | None = None` on `CurrentUser` and populate it in `resolve_current_user` in `src/camply/server/auth.py`
- [x] T006 [P] [US4] Add `notifications_configured`, `active_web_push_count`, `notification_onboarding_completed`, and `pushover_configured` to `MeResponse`, and `notification_onboarding_completed` to `MeUpdateRequest` in `src/camply/server/schemas.py`
- [x] T007 [US4] Implement `count_active_web_push_subscriptions`, `is_notifications_configured`, `serialize_me_response`, onboarding stamping on `PATCH /api/me` and `POST /api/me/web-push/subscriptions`, and `/notifications` test push route in `src/camply/server/routers/me.py`
- [x] T008 [US4] Switch `login`, `exchange_native_login_code`, and `change_password` to `serialize_me_response` in `src/camply/server/routers/sessions.py`
- [x] T009 [P] [US4] Add migration round-trip and backfill tests in `tests/db/test_notification_onboarding_migration.py`
- [x] T010 [P] [US4] Update Web Push test route assertion in `tests/server/routers/test_web_push.py` and add onboarding/readiness router tests in `tests/server/routers/test_notification_onboarding.py`
- [x] T011 Regenerate OpenAPI TypeScript types in `src/frontend/lib/api/generated/schema.ts` via `task api:generate`
- [x] T012 [P] [US4] Update `MeResponse` / `MeUpdateRequest` optional fields in `src/frontend/lib/structs.ts`
- [x] T013 [P] [US4] Add pure readiness, gating, redirect sanitization, and status summary helpers in `src/frontend/lib/notifications.ts`
- [x] T014 [P] [US2] Allow `/notifications` in `notificationRoute` in `src/frontend/lib/native-web-push.ts` and add coverage in `src/frontend/lib/native-web-push.test.ts`

**Checkpoint**: Backend contract, migration, OpenAPI schema, and shared frontend helpers ready.

---

## Phase 3: User Story 2 - Standalone Notification Configuration Workspace (Priority: P1)

**Goal**: Provide a clean, standalone `NotificationSettings` component hosted at `/notifications`, decoupled from `/profile`, with all 3 channels directly selectable.

**Independent Test**: Open `/notifications`, verify all three channels are directly selectable without hidden dropdowns, enable Web Push or save ntfy/Pushover, send a test, remove devices, and confirm `/profile` shows only a summary link and redirects `/profile#notifications`.

- [x] T015 [US2] Remove outer bordered wrapper and add `onSubscriptionsChanged` callback with primary amber enable button in `src/frontend/components/WebPushSettings.tsx`
- [x] T016 [US2] Redesign `src/frontend/components/NotificationSettings.tsx` with live status row, accessible 3-option `radiogroup` defaulting unconfigured users to `web_push`, single-step Web Push auto-save, `ntfy` token clearing, Pushover server availability notice, and `mode`/`canTest`/`onConfigured` props
- [x] T017 [US2] Create dedicated `/notifications` page in `src/frontend/pages/Notifications.tsx`
- [x] T018 [US2] Remove embedded `NotificationSettings` from `src/frontend/pages/Profile.tsx`, add compact Notifications summary/link section, and redirect `/profile#notifications` to `/notifications`
- [x] T019 [P] [US2] Update `src/frontend/components/NotificationSettings.test.tsx`, `src/frontend/pages/Profile.test.tsx`, and add `src/frontend/pages/Notifications.test.tsx`

---

## Phase 4: User Story 1 - Post-Signup Notification Onboarding Flow (Priority: P1)

**Goal**: Route newly created eligible accounts once into `/onboarding/notifications` after any forced password change or invite gate, with skip and test-alert confirmation.

**Independent Test**: Sign in as a new eligible account, confirm redirect to `/onboarding/notifications`, test configuring a channel to reach confirmation state + test send + Continue, and test "Skip for now" persistence.

- [x] T020 [US1] Create `src/frontend/pages/NotificationOnboarding.tsx` with setup and ready/confirmation states, inline test notification, "Skip for now" persistence, safe `returnTo` handling, and already-configured pass-through
- [x] T021 [US1] Add `skipOnboarding` and new-account onboarding redirect logic in `src/frontend/components/ProtectedRoute.tsx`
- [x] T022 [US1] Register `/notifications` and `/onboarding/notifications` routes (and pass `skipOnboarding` on `/profile/messages*`) in `src/frontend/App.tsx`
- [x] T023 [P] [US1] Route Auth0 sign-up `appState.returnTo` to `/onboarding/notifications?from=signup` in `src/frontend/hooks/useAuth.tsx` and `src/frontend/pages/Auth.tsx`
- [x] T024 [P] [US1] Add `src/frontend/pages/NotificationOnboarding.test.tsx` and update `src/frontend/components/ProtectedRoute.test.tsx`

---

## Phase 5: User Story 3 - Unconfigured Reminder Banner & Navigation Cue (Priority: P2)

**Goal**: Show a slim, per-account session-dismissible reminder banner and header indicator dot when eligible users have unconfigured notifications.

**Independent Test**: Render user-facing pages with an unconfigured eligible account, verify banner and header dot appear, verify hiding on excluded routes and ineligible accounts, dismiss and switch accounts, and confirm instant removal after configuring notifications.

- [x] T025 [US3] Create slim session-dismissible `src/frontend/components/NotificationBanner.tsx` scoped per account and hidden on `/notifications`, `/onboarding/notifications`, `/auth`, and `/invite-only`
- [x] T026 [US3] Mount `NotificationBanner` directly below `<Header />` in `src/frontend/components/Layout.tsx`
- [x] T027 [US3] Add `Notifications` icon button (with amber indicator dot when unconfigured & eligible) on desktop and `Notifications` button in mobile drawer in `src/frontend/components/Header.tsx`
- [x] T028 [US3] Update Dashboard header button and empty-state link to `/notifications` in `src/frontend/pages/Dashboard.tsx`
- [x] T029 [P] [US3] Update secondary links in `src/frontend/pages/HowItWorks.tsx` and `src/frontend/pages/FAQ.tsx` to point to `/notifications`
- [x] T030 [P] [US3] Add `src/frontend/components/NotificationBanner.test.tsx` and update `src/frontend/components/Header.test.tsx`, `src/frontend/components/Layout.test.tsx`, `src/frontend/pages/Dashboard.test.tsx`, and `src/frontend/App.test.tsx`

---

## Phase 6: Snapshots, Documentation & Final Verification

**Purpose**: Align visual/DOM snapshots, docs, and pass every project quality gate.

- [x] T031 Update DOM snapshots via `pnpm exec vitest run src/frontend/test/snapshots.test.tsx -u` and review diff
- [x] T032 Update `MOCK_USER`, profile/notifications/onboarding/banner scenarios, and `AUDIT_ROUTES` in `src/frontend/tooling/run-snapshots.ts`
- [x] T033 [P] Update `docs/using-camply.md`, `docs/architecture/DESIGN_FRONTEND.md`, `docs/architecture/DESIGN_NOTIFICATIONS.md`, `docs/specs/index.md`, and `docs/CHECKLIST.md`
- [x] T034 Run `task api:check`, `task fix`, `task check`, `task lint`, `task backend:test`, `task frontend:test`, and `task frontend:build:static` (plus targeted Playwright/overflow checks if Chromium is installed)

## Dependencies & Execution Order

- Phase 1 (Setup) -> Phase 2 (Foundational backend + OpenAPI + helpers) -> Phases 3, 4, 5 (US2 component -> US1 page/routes & US3 banner/nav) -> Phase 6 (Snapshots, Docs & Quality Gates).
- Parallel opportunities: T005/T006/T009/T010, T012/T013/T014, T019, T023/T024, T029/T030, and T033 can execute concurrently within their phases.
