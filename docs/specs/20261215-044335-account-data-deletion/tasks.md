---
description: "Task list for Account and Data Deletion"
---

# Tasks: Account and Data Deletion

**Input**: Design documents from `/docs/specs/20261215-044335-account-data-deletion/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/account-deletion-api.md`

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1..US5)

## Phase 1: Setup (Configuration & Contract Preparation)

- [x] T001 Add optional `auth0_management_client_id`, `auth0_management_client_secret`, and `auth0_management_audience` settings, partial-credential validation, and `auth0_management_enabled` property in `src/camply/server/config.py`
- [x] T002 [P] Expose `account_deletion_enabled` and `auth0_identity_deletion_enabled` on `AuthConfigResponse` in `src/camply/server/routers/auth_config.py`
- [x] T003 [P] Forward optional `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`, `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET`, and `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE` in `docker-compose.yaml`, `deploy/compose/docker-compose.yaml`, `deploy/compose/docker-compose.production.yaml`, `deploy/compose/docker-compose.standalone.yaml`, and `deploy/compose/production.env.example`

---

## Phase 2: Foundational (Database Models, Migration & Shared Helpers)

**Purpose**: Core database schema, foreign-key cascade/SET NULL updates, tombstone table, and cookie-clearing helper required by all deletion flows.

- [x] T004 Create `DeletedIdentity` model (`subject_hash` `String(64)` PK, `deleted_at` `DateTime(timezone=True)` non-null, `expires_at` `DateTime(timezone=True)` non-null indexed) in `src/camply/db/models/deleted_identity.py` and export from `src/camply/db/models/__init__.py`
- [x] T005 [P] Update `AdminAuditEvent.actor_id` to `nullable=True` with `ForeignKey("users.id", ondelete="SET NULL")` and nullable `actor` relationship in `src/camply/db/models/admin_audit.py`
- [x] T006 [P] Update `UserScan.user_id` FK to `ondelete="CASCADE"` in `src/camply/db/models/user_scans.py` and update `User.user_scans` (`cascade="all, delete-orphan", passive_deletes=True`) and `User.audit_events` (`passive_deletes=True`) in `src/camply/db/models/users.py`
- [x] T007 Create Alembic migration `src/camply/db/migrations/versions/<rev>_account_data_deletion.py` (`down_revision = "d1a967f9320b"`) creating `deleted_identities` (`ix_deleted_identities_expires_at`), making `admin_audit_events.actor_id` nullable with `ON DELETE SET NULL` (`fk_admin_audit_events_actor_id_users`), updating `user_scans.user_id` FK to `ON DELETE CASCADE` (`fk_user_scans_user_id_users`), and refusing downgrade when `actor_id IS NULL` rows exist
- [x] T008 Update pinned Alembic head assertions in `tests/db/test_migration.py`, `tests/db/test_ntfy_migration.py`, `tests/db/test_standalone_database.py`, and `tests/db/test_user_session_migration.py`, and add `tests/db/test_account_deletion_migration.py` covering upgrade/downgrade/re-upgrade, FK cascade and SET NULL behavior, downgrade guard, and PostgreSQL SQL compilation
- [x] T009 Move `clear_session_cookies` into `src/camply/server/auth.py` and reuse it from `src/camply/server/routers/sessions.py` to avoid circular imports with `me.py`

**Checkpoint**: Database schema, migration tests, and shared auth helpers pass before story implementation.

---

## Phase 3: User Story 1 & User Story 2 — Self-Service Deletion, Complete Erasure & Stale-Credential Protection (Priority: P1) 🎯 MVP

**Goal**: Authenticated users in `session` or `auth0` mode (including uninvited users in invite-only mode) can immediately and permanently delete their accounts and all associated personal data while preserving shared polling targets/results and blocking stale Auth0 token re-provisioning.

**Independent Test**: Delete accounts in `session`, `auth0`, `none`, and `invite_only` modes via `POST /api/me/delete` and `/profile`; verify complete personal erasure, preserved shared `unique_targets`/`scan_results`, immediate session rejection, and stale JWT tombstone rejection vs. fresh re-signup.

- [x] T010 [P] [US2] Add `hash_auth0_subject`, `evict_userinfo_cache`, and `_resolve_auth0_user` tombstone validation (`ERR_ACCOUNT_DELETED` when unexpired and `iat` missing or `<= deleted_at`; delete tombstone when `iat > deleted_at` or expired) in `src/camply/server/auth.py`
- [x] T011 [P] [US2] Prune expired `DeletedIdentity` rows in `src/camply/worker/outbox.py` (`prune_finished`) and `src/camply/worker/tasks/notifications.py` (`prune_native_push`)
- [x] T012 [US1] [US2] Implement `delete_user_account()` in `src/camply/server/services/account_deletion.py` (validation/guardrails before external I/O, atomic explicit deletion of `notification_outbox`, `scan_targets`, `user_scans`, `user_sessions`, `web_push_subscriptions`, `access_requests`, `users`, nullifying `reviewed_by_id` and `admin_audit_events.actor_id`, inserting `DeletedIdentity`, and evicting userinfo cache)
- [x] T013 [US1] Add `AccountDeleteRequest`, `AccountDeleteResponse`, `AdminUserDeleteResponse`, and nullable `AdminAuditEventItem.actor_id` in `src/camply/server/schemas.py`
- [x] T014 [US1] Add `POST /api/me/delete` endpoint (gated by `require_password_not_expired`, NOT `require_invitation`; clears session/CSRF cookies in cookie-session mode; `Cache-Control: no-store`) in `src/camply/server/routers/me.py`
- [x] T015 [US1] Regenerate OpenAPI schema and TypeScript types (`src/frontend/lib/api/generated/schema.ts`), and update `src/frontend/lib/structs.ts`, `src/frontend/lib/api.ts`, and `AuthState` in `src/frontend/hooks/useAuth.tsx` (`accountDeletionEnabled`, `auth0IdentityDeletionEnabled`, `deleteAccount` ordering API delete before cache/token/push teardown and preserving exact Auth0 `returnTo`)
- [x] T016 [US1] Create `src/frontend/components/DeleteAccountSection.tsx`, mount it in `src/frontend/pages/Profile.tsx`, add post-deletion confirmation banner in `src/frontend/components/Layout.tsx` using `sessionStorage`, and add `/profile` account-management link on `src/frontend/pages/InviteOnly.tsx`
- [x] T017 [P] [US1] [US2] Add backend deletion/tombstone/config tests in `tests/server/routers/test_account_deletion.py` and `tests/server/test_backend_config.py`, and frontend tests in `src/frontend/pages/Profile.test.tsx`, `src/frontend/hooks/useAuth.test.tsx`, and `src/frontend/pages/InviteOnly.test.tsx` (plus any `AuthState` test fixtures)

---

## Phase 4: User Story 3 — Optional Auth0 Identity Deletion & Honest Disclosure (Priority: P2)

**Goal**: When Auth0 Management API credentials are configured in `auth0` mode, also delete the user's external Auth0 user before local erasure (failing safely with 503 if Auth0 fails); when unconfigured, disclose clearly before and after deletion.

**Independent Test**: Mock `httpx2` transport for Auth0 M2M token acquisition and `DELETE /api/v2/users/{id}` (`204`, `404`, `401` retry, `503` rollback); verify pre/post-deletion UI disclosures in `Profile.test.tsx` and `Layout.tsx`.

- [x] T018 [US3] Implement Auth0 Management API v2 M2M client (`delete_auth0_user`, token cache, single `401` retry, `204`/`404` idempotency, `Auth0ManagementError`, injectable `_management_transport`) in `src/camply/server/services/auth0_management.py`
- [x] T019 [US3] Wire `delete_auth0_user()` into `delete_user_account()` outside database write transactions in `src/camply/server/services/account_deletion.py` (raising `503 ERR_AUTH0_DELETION_FAILED` on upstream error without mutating local rows)
- [x] T020 [US3] Add Management API integration tests (204, 404, 401 token refresh retry, 503 local-data preservation) in `tests/server/routers/test_account_deletion.py`

---

## Phase 5: User Story 4 — Administrator-Initiated User Deletion & Audit Trail (Priority: P2)

**Goal**: Administrators can permanently delete eligible other users from the Admin UI with self/bootstrap/last-admin guardrails, `user.delete` audit events, and graceful rendering of `"Deleted administrator"` on historical audit events.

**Independent Test**: Call `DELETE /api/admin/users/{user_id}` and exercise `AdminUserDetail`, `AdminUsers`, and `AdminAudit` across self-delete, bootstrap admin, last admin, and multi-admin historical-audit scenarios.

- [x] T021 [US4] Add `DELETE /api/admin/users/{user_id}` and update `list_admin_audit` (`"Deleted administrator"` when `actor_id is None`) in `src/camply/server/routers/admin.py`, then refresh OpenAPI TypeScript schema
- [x] T022 [US4] Add `deleteAdminUser` in `src/frontend/lib/api.ts` and `useDeleteAdminUser` in `src/frontend/hooks/useAdmin.ts`
- [x] T023 [US4] Add Delete Account card and confirmation dialog in `src/frontend/pages/admin/AdminUserDetail.tsx`, deletion feedback state banner in `src/frontend/pages/admin/AdminUsers.tsx`, and `"user.delete"` / null `actor_id` handling in `src/frontend/pages/admin/AdminAudit.tsx`
- [x] T024 [P] [US4] Add admin deletion and audit log tests in `tests/server/routers/test_account_deletion.py`, `src/frontend/pages/admin/AdminUserDetail.test.tsx`, and `src/frontend/pages/admin/AdminPages.test.tsx`

---

## Phase 6: User Story 5 — Public Documentation, Legal Pages & Roadmap Updates (Priority: P3)

**Goal**: Document self-service deletion, immediate scope, external/shared exceptions, manual contact path, and Auth0 Management API setup across public pages and technical docs.

- [x] T025 [P] [US5] Add `<section id="account-deletion">` in `src/frontend/pages/PrivacyPolicy.tsx` and the account-deletion FAQ item in `src/frontend/pages/FAQ.tsx`
- [x] T026 [P] [US5] Add **Delete your account** guide in `docs/using-camply.md` and Auth0 Management API settings in `docs/operations/CONFIGURATION.md`
- [x] T027 [P] [US5] Update `docs/architecture/DESIGN_API.md`, `docs/architecture/DESIGN_DATA.md`, and `docs/architecture/DESIGN_FRONTEND.md`, and check off Account and Data Deletion in `docs/PLAN.md` and `docs/CHECKLIST.md`

---

## Phase 7: Polish, Visual Snapshots, Convergence & Full Verification

- [ ] T028 Update `auth-config` mock in `src/frontend/tooling/run-snapshots.ts` and verify/update affected visual snapshots (`profile*`, `privacy*`, `faq*`, `admin-user-detail*`, `admin-audit*`) cleanly (Note: `run-snapshots.ts` mock updated and Profile / AdminUserDetail captures visually verified; baseline PNG refresh deferred to an environment with pinned CI Chromium system libraries so subpixel font deltas are not introduced)
- [x] T029 Run OpenAPI schema drift check (`python -m camply.server.openapi` + `pnpm run codegen -- --check`)
- [x] T030 Run backend formatting, ruff lint, import-linter, and `ty` static type checks
- [x] T031 Run frontend formatting (`oxfmt`), `oxlint`, `tsc` typecheck, Vitest suite, Vite standalone build, and Pages proxy tests
- [x] T032 Run full backend `pytest` suite (`uv run --all-extras -- pytest --ignore=tests/packaging -n auto`)
- [x] T033 Run Spec-Kit convergence assessment against `spec.md`, `plan.md`, `tasks.md`, and `.specify/memory/constitution.md`
