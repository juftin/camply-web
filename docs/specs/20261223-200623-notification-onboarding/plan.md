# Implementation Plan: Notification Onboarding, Standalone Configuration, and Reminder Banner

**Branch**: `notification-onboarding-flow` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `docs/specs/20261223-200623-notification-onboarding/spec.md`

## Summary

Add server-persisted post-signup notification onboarding (`users.notification_onboarding_completed_at` backfilled for pre-existing users), derived notification readiness metadata on `MeResponse`, a standalone `/notifications` workspace powered by a redesigned `NotificationSettings` component (accessible 3-channel radiogroup, zero hidden dropdowns, single-step Web Push enablement), a focused `/onboarding/notifications` flow with skip and test-alert confirmation, a slim per-account session-dismissible `NotificationBanner` in `Layout`, a `Notifications` header icon with subtle amber dot, and a slimmed `Profile` page showing only a status summary and link (with `/profile#notifications` redirect).

## Technical Context

**Language/Version**: Python >=3.11 (3.15 default runtime), TypeScript 7 (React 18, Vite 8)
**Primary Dependencies**: FastAPI, SQLAlchemy (async), Alembic, Pydantic v2, TanStack Query, React Router, Tailwind CSS, Shadcn/UI, Lucide icons, Capacitor (native push allowlist)
**Storage**: SQLite (base/standalone) & PostgreSQL (distributed), single nullable `DateTime(timezone=True)` column added to `users` via Alembic `batch_alter_table`
**Testing**: `pytest` (unit, router, migration, docs hygiene), `vitest` + Testing Library (unit, integration, DOM snapshots), Playwright visual/overflow scenarios
**Target Platform**: Web (desktop + mobile browsers, installed Home Screen PWAs) and Capacitor native mobile WebView
**Project Type**: Monorepo web application (`src/camply/` Python package + `src/frontend/` React app)
**Performance Goals**: Zero extra round trips for onboarding/banner gating (readiness fields ride on existing `/api/me` response); immediate UI update via query refresh after saves and Web Push device changes
**Constraints**: Preserve existing `MeResponse` parity across `/api/me`, `/api/login`, `/api/login/exchange`, and `/api/change-password`; never mutate account state in `POST /api/me/notifications/test`; strict `=== false` checks on new frontend fields so minimal test fixtures keep working; adhere strictly to `docs/DESIGN.md` and `craft-floor.md`
**Scale/Scope**: 1 DB column + migration, 4 backend modules touched, ~12 frontend modules created/updated, targeted test/snapshot/doc updates

## Constitution Check

_GATE: Checked against `.specify/memory/constitution.md` v3.0.0 before implementation._

- **I. Reliability & Precision**: PASS. Readiness is computed from real persisted credentials and non-expired `web_push_subscriptions` (`expired_at IS NULL`); test sends do not mutate account state; Web Push auto-save completes in one step and immediately refreshes readiness.
- **II. Type Safety & Static Analysis**: PASS. Pydantic schemas regenerated via `task api:generate` into `src/frontend/lib/api/generated/schema.ts`; verified with `task check` (`ty`, `tsc`) and `task lint` (`ruff`, `oxlint`, `oxfmt`, `lint-imports`).
- **III. Modern Workflow & Automation**: PASS. All verification, OpenAPI generation, lint, type, build, and test workflows run through `task`.
- **IV. Monorepos & Separation of Concerns**: PASS. Only `src/camply/db`, `src/camply/server`, and `src/frontend` are modified; no new optional dependencies cross internal boundaries; providers and CLI remain independent of server/frontend changes.
- **V. Automated Verification**: PASS. Migration round-trip (`upgrade`/`downgrade`/`re-upgrade`), backend router contract tests, frontend unit/integration/DOM snapshot tests, docs hygiene tests, and production frontend build are all included.

## Project Structure

### Documentation (this feature)

```text
docs/specs/20261223-200623-notification-onboarding/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── api-and-ui.md
├── checklists/
│   └── requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
src/camply/
├── db/
│   ├── models/users.py
│   └── migrations/versions/<rev>_notification_onboarding.py
└── server/
    ├── auth.py
    ├── schemas.py
    └── routers/
        ├── me.py
        └── sessions.py

src/frontend/
├── App.tsx
├── components/
│   ├── Header.tsx
│   ├── Layout.tsx
│   ├── NotificationBanner.tsx       # new
│   ├── NotificationSettings.tsx     # redesigned standalone component
│   ├── ProtectedRoute.tsx
│   └── WebPushSettings.tsx
├── hooks/useAuth.tsx
├── lib/
│   ├── api/generated/schema.ts      # regenerated via task api:generate
│   ├── native-web-push.ts
│   ├── notifications.ts             # new pure helpers
│   └── structs.ts
├── pages/
│   ├── Auth.tsx
│   ├── Dashboard.tsx
│   ├── FAQ.tsx
│   ├── HowItWorks.tsx
│   ├── NotificationOnboarding.tsx   # new
│   ├── Notifications.tsx            # new
│   └── Profile.tsx
└── tooling/run-snapshots.ts
```

**Structure Decision**: Extends the existing monorepo layout directly with minimal, focused additions (`NotificationBanner.tsx`, `Notifications.tsx`, `NotificationOnboarding.tsx`, `lib/notifications.ts`) and clean reuse of `NotificationSettings.tsx` and `WebPushSettings.tsx`.

## Phase 0 & Phase 1 Artifacts

- [research.md](research.md) — Key architectural decisions, rationale, and rejected alternatives.
- [data-model.md](data-model.md) — Column addition, migration backfill, and derived `MeResponse` fields.
- [contracts/api-and-ui.md](contracts/api-and-ui.md) — Backend endpoint contract and frontend route/component contracts.
- [quickstart.md](quickstart.md) — Verification commands and end-to-end validation steps.

## Post-Design Constitution Check

No violations introduced. Zero new runtime dependencies, zero extra API calls on page load, clean separation between server persistence and frontend presentation, and full backwards compatibility with minimal test fixtures.

## Complexity Tracking

No constitution violations to justify.
