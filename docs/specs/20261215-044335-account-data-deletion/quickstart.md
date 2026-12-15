# Quickstart Validation: Account and Data Deletion

## 1. Database Migration Round-Trip

Verify upgrade, foreign-key cascades (`PRAGMA foreign_keys = ON`), `SET NULL` audit preservation, downgrade safety guard, and PostgreSQL SQL compilation:

```bash
uv run --all-extras -- pytest tests/db/test_account_deletion_migration.py tests/db/test_migration.py
```

## 2. Backend Account Deletion & Auth0 Management Suites

Verify self-service deletion (`session`, `auth0`, `none`, invite-only uninvited), guardrails (wrong password, wrong email, bootstrap admin, last admin, self-admin-delete), stale-token tombstone rejection and re-signup, Auth0 Management API success/404/retry/failure rollback, and admin deletion + audit history:

```bash
uv run --all-extras -- pytest tests/server/routers/test_account_deletion.py tests/server/test_backend_config.py
```

## 3. OpenAPI Contract & Frontend Validation

Regenerate schema types and validate UI flows (`Profile`, `useAuth`, `AdminUserDetail`, `AdminAudit`, `InviteOnly`):

```bash
uv run --all-extras -- python -m camply.server.openapi --output build/openapi.json
CAMPLY_OPENAPI_SCHEMA=build/openapi.json pnpm run codegen -- --check
pnpm run test:run -- src/frontend/pages/Profile.test.tsx src/frontend/hooks/useAuth.test.tsx src/frontend/pages/admin/AdminUserDetail.test.tsx src/frontend/pages/admin/AdminPages.test.tsx src/frontend/pages/InviteOnly.test.tsx
```

## 4. Full Repository Gates

```bash
uv run --all-extras -- ruff format --check src/camply src/hatchling tests
uv run --all-extras -- ruff check src/camply src/hatchling tests
uv run --all-extras -- lint-imports
uv run --all-extras -- ty check --output-format concise src/camply src/hatchling
uv run --all-extras -- pytest --ignore=tests/packaging -n auto
pnpm exec oxfmt -c src/frontend/.oxfmtrc.json --ignore-path src/frontend/.oxfmtignore --check .
pnpm run lint
pnpm run typecheck
pnpm run test:run
CAMPLY_STANDALONE_BUILD=1 VITE_API_URL=/api pnpm run build
```
