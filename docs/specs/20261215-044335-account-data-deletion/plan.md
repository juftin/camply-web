# Implementation Plan: Account and Data Deletion

**Branch**: `account-data-deletion` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/docs/specs/20261215-044335-account-data-deletion/spec.md`

## Summary

Implement immediate, permanent self-service and administrator-initiated account and data deletion across Camply's backend, database schema, worker cleanup, web/mobile frontend, and public documentation.

Key architectural elements:

- **Database (`camply.db`)**: Add a non-PII `deleted_identities` tombstone table (SHA-256 subject hash + 24h expiry) to block stale pre-deletion Auth0 tokens from re-provisioning ghost accounts; make `admin_audit_events.actor_id` nullable with `ON DELETE SET NULL`; add `ON DELETE CASCADE` to `user_scans.user_id`; ship a cross-dialect SQLite + PostgreSQL Alembic migration.
- **Backend Services & Endpoints (`camply.server`)**: Add an optional Auth0 Management API v2 M2M client (`httpx2`) using `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`, `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET`, and optional `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE`; implement `delete_user_account()` executing validation, external Auth0 deletion (outside any DB lock), explicit atomic erasure across all user-owned tables while preserving shared `unique_targets`, `scan_results`, and `admin_audit_events`, and `_userinfo_cache` eviction; expose `POST /api/me/delete`, `DELETE /api/admin/users/{user_id}`, and public capability flags in `GET /api/auth-config`.
- **Worker Cleanup (`camply.worker`)**: Prune expired `DeletedIdentity` tombstones alongside existing outbox and native-push pruning.
- **Frontend & Docs (`src/frontend`, `docs/`)**: Add `<DeleteAccountSection />` on `/profile` (accessible even to uninvited users in invite-only mode), post-deletion confirmation banner in `Layout.tsx` backed by `sessionStorage` (preserving Auth0 `returnTo` allowlist exactness), Admin User Detail deletion controls and `AdminAudit` deleted-actor/action rendering, and full Privacy Policy, FAQ, User Guide, and Configuration documentation updates.

## Technical Context

**Language/Version**: Python >=3.11 (runtime 3.15, `ty` target `py311`), TypeScript 7 (React 18, Vite 8)
**Primary Dependencies**: FastAPI, SQLAlchemy 2.1 asyncio, Alembic, Pydantic v2, `httpx2`, `pyjwt`, React Query, React Hook Form / Zod, Shadcn/UI (Radix Dialog)
**Storage**: SQLite (`aiosqlite`) in standalone/tests and PostgreSQL (`psycopg`) in distributed deployments
**Testing**: `pytest` (with `pytest-asyncio`), `vitest` + Testing Library, OpenAPI TypeScript drift checks (`codegen --check`), Playwright visual snapshots
**Target Platform**: Linux server / Docker / standalone Python CLI + Web / Capacitor iOS & Android
**Project Type**: Full-stack web application + worker + CLI monorepo
**Performance Goals**: Immediate transactional deletion (<500ms DB transaction; bounded 10s Auth0 Management API HTTP timeout with single M2M token refresh)
**Constraints**: Preserve Import Linter dependency boundaries (`camply.db` free of server/worker/optional deps; `camply.worker` free of `camply.server`), never hold DB write locks during external HTTP calls, keep Auth0 `logoutParams.returnTo` exact (`origin` / mobile callback)
**Scale/Scope**: Single-user atomic deletion across 8 user-linked tables, shared target preservation across multi-user deployments

## Constitution Check

_GATE: Must pass before Phase 0 research. Re-check after Phase 1 design._

1. **Principle I (Reliability & Precision)**: Deleting an account preserves shared `unique_targets` and `scan_results` for other users and never blocks scanning/polling; stale notification outbox intents are erased atomically so deleted users do not trigger spurious alerts. **PASS.**
2. **Principle II (Type Safety & Static Analysis)**: All Python changes target strict `ty` (Python 3.11) and `ruff` checks; all TypeScript changes use regenerated OpenAPI schemas (`task api:generate`) and pass `tsc`, `oxlint`, and `oxfmt`. **PASS.**
3. **Principle III (Modern Workflow & Automation)**: Migrations use Alembic (`camply db migrate`), OpenAPI client codegen stays in sync, and all checks align with `Taskfile.yaml` / `tasks/*.yaml`. **PASS.**
4. **Principle IV (Monorepos & Separation of Concerns)**:
   - `DeletedIdentity` and FK updates live in `camply.db` without importing `camply.server` or `camply.worker`.
   - `camply.worker` imports only `DeletedIdentity` from `camply.db.models` for pruning without importing `camply.server`.
   - `camply.server` uses `httpx2` (base dependency) for Auth0 Management API calls; zero new runtime dependencies are added. **PASS.**
5. **Principle V (Automated Verification)**: Covered by migration round-trip/cascade/PostgreSQL-SQL tests, backend router/service unit+integration tests with mocked `httpx2` transports, and frontend Vitest suites. **PASS.**

_Post-Design Re-Check_: All Phase 1 artifacts (`research.md`, `data-model.md`, `contracts/account-deletion-api.md`, `quickstart.md`) uphold all five constitutional principles with zero complexity exceptions needed.

## Project Structure

### Documentation (this feature)

```text
docs/specs/20261215-044335-account-data-deletion/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
├── contracts/
│   └── account-deletion-api.md
└── tasks.md
```

### Source Code (repository root)

```text
src/
├── camply/
│   ├── db/
│   │   ├── migrations/versions/<rev>_account_data_deletion.py
│   │   └── models/
│   │       ├── __init__.py
│   │       ├── admin_audit.py
│   │       ├── deleted_identity.py
│   │       ├── user_scans.py
│   │       └── users.py
│   ├── server/
│   │   ├── auth.py
│   │   ├── config.py
│   │   ├── routers/
│   │   │   ├── admin.py
│   │   │   ├── auth_config.py
│   │   │   ├── me.py
│   │   │   └── sessions.py
│   │   ├── schemas.py
│   │   └── services/
│   │       ├── account_deletion.py
│   │       └── auth0_management.py
│   └── worker/
│       ├── outbox.py
│       └── tasks/notifications.py
└── frontend/
    ├── components/
    │   ├── DeleteAccountSection.tsx
    │   └── Layout.tsx
    ├── hooks/
    │   ├── useAdmin.ts
    │   └── useAuth.tsx
    ├── lib/
    │   ├── api.ts
    │   ├── api/generated/schema.ts
    │   └── structs.ts
    └── pages/
        ├── FAQ.tsx
        ├── InviteOnly.tsx
        ├── PrivacyPolicy.tsx
        ├── Profile.tsx
        └── admin/
            ├── AdminAudit.tsx
            ├── AdminUserDetail.tsx
            └── AdminUsers.tsx
tests/
├── db/
│   ├── test_account_deletion_migration.py
│   ├── test_migration.py
│   ├── test_ntfy_migration.py
│   ├── test_standalone_database.py
│   └── test_user_session_migration.py
└── server/
    ├── routers/test_account_deletion.py
    └── test_backend_config.py
```

**Structure Decision**: Extend existing `camply.db`, `camply.server`, `camply.worker`, and `src/frontend/` modules cleanly while keeping strict package boundaries intact.

## Complexity Tracking

No constitution violations; section left empty.
