# Research: Account and Data Deletion

## 1. Preventing Ghost Re-Provisioning from Stale Auth0 Tokens

- **Decision**: Add a non-PII `deleted_identities` table keyed by `subject_hash = sha256(auth0_id)` with `deleted_at` and `expires_at` (`deleted_at + 24h`). When `_resolve_auth0_user` does not find a `User` row for `auth0_id`, check `deleted_identities`: if an unexpired tombstone exists and the JWT's numeric `iat` is absent or `<= deleted_at`, reject with `401 ERR_ACCOUNT_DELETED` and do not provision a new account. If `iat > deleted_at` (intentional fresh login/signup) or the tombstone is expired, delete the tombstone and proceed with provisioning.
- **Rationale**: Auth0 access tokens are stateless RS256 JWTs that remain cryptographically valid until `exp` even after a user deletes their account (or even when Auth0 Management API deletes the Auth0 user record). Without a short-lived tombstone, any concurrent tab or in-flight request carrying a pre-deletion JWT would call `_provision_auth0_user` and silently recreate the deleted user account. Hashing `auth0_id` keeps zero PII in the tombstone table.
- **Alternatives considered**:
  - In-memory set only: Lost across multiple Gunicorn workers or restarts.
  - Permanent blocklist: Would prevent users from intentionally signing back up later and retain an identifier indefinitely.

## 2. Preserving Admin Audit History When Deleting Administrators

- **Decision**: Alter `admin_audit_events.actor_id` to `nullable=True` with `ON DELETE SET NULL` (matching `access_requests.reviewed_by_id` and `access_requests.user_id`), explicitly null out `actor_id` during account deletion, and serialize `actor_id is None` as `"Deleted administrator"` in `GET /api/admin/audit` and `AdminAudit.tsx`.
- **Rationale**: `admin_audit_events.actor_id` currently has a non-nullable FK to `users.id` without an `ON DELETE` clause. Deleting an admin who previously approved invitations or suspended users would fail with a foreign-key violation or require deleting immutable governance history.
- **Alternatives considered**:
  - Deleting historical audit rows on admin deletion: Breaks audit trail integrity for actions affecting surviving users.
  - Blocking deletion of any user who ever acted as an admin: Prevents deleting former administrators even after demotion.

## 3. SQLite + PostgreSQL Alembic Migration Strategy

- **Decision**: Use `op.batch_alter_table(..., recreate="always", naming_convention={"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"})` for SQLite so unnamed legacy FKs on `admin_audit_events.actor_id` and `user_scans.user_id` are rebuilt with named `ON DELETE SET NULL` / `ON DELETE CASCADE` constraints. On PostgreSQL, handle both live inspection (`sa.inspect(bind).get_foreign_keys`) and offline DDL compilation (`context.is_offline_mode()` falling back to `admin_audit_events_actor_id_fkey` / `user_scans_user_id_fkey`). Refuse downgrade with `RuntimeError` if any `admin_audit_events` row has `actor_id IS NULL`.
- **Rationale**: `067d9d721253` / `36b6b307eef5` / `8a1b2c3d4e5f` created unnamed inline FKs in SQLite and standard `<table_col_fkey>` FKs in PostgreSQL, and tests (`test_user_session_migration.py`) compile PostgreSQL DDL offline with `sql=True`.
- **Alternatives considered**:
  - Hardcoding constraint drop names for both dialects: Fails on SQLite because SQLite requires table recreation to change FK `ON DELETE` clauses.

## 4. Explicit Erasure Inside `delete_user_account()` Alongside DB Cascades

- **Decision**: Execute explicit SQL `DELETE` / `UPDATE` statements in `delete_user_account()` for `notification_outbox`, `scan_targets`, `user_scans`, `user_sessions`, `web_push_subscriptions`, `access_requests`, `admin_audit_events`, and `users` inside one database transaction, in addition to schema-level `ON DELETE CASCADE` / `ON DELETE SET NULL`.
- **Rationale**: `tests/server/conftest.py` creates an SQLite test engine without enabling `PRAGMA foreign_keys=ON` on connect (unlike `db.config.DatabaseConfig`). Explicit deletes guarantee deterministic behavior across test harnesses, SQLite, and PostgreSQL. Also preserves shared `unique_targets` and `scan_results` while removing `access_requests` matching either `user_id` OR `lower(email)`.
- **Alternatives considered**:
  - Relying solely on ORM relationships / DB `ON DELETE CASCADE`: Leaves dangling rows when `PRAGMA foreign_keys` is off and leaves `access_requests` matched only by email orphaned.

## 5. Auth0 Management API Integration & Transaction Boundaries

- **Decision**: Use `httpx2` (already in base dependencies) in `camply.server.services.auth0_management` with optional `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`, `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET`, and `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE` (defaulting to `https://{auth0_domain}/api/v2/`). Validate permissions/guardrails and release the DB read transaction (`await session.rollback()`) BEFORE issuing external HTTP calls; only erase local DB rows after Auth0 deletion returns `204` or `404`.
- **Rationale**: Holding `FOR UPDATE` DB locks over external HTTP calls risks connection-pool exhaustion and SQLite `SQLITE_BUSY` timeouts. Performing external deletion first means an Auth0 outage returns `503` cleanly without deleting local data, while `404` is safely idempotent. Supporting `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE` ensures Auth0 Custom Domain deployments work even when the tenant Management API audience uses the canonical `*.auth0.com` domain.
- **Alternatives considered**:
  - Adding `auth0-python` SDK: Unnecessary dependency weight for two simple REST endpoints.
  - Deleting local DB first then calling Auth0: Would leave an Auth0 account orphaned if Management API failed.

## 6. Auth0 Frontend Sign-Out & Confirmation Feedback

- **Decision**: Pass a one-shot flag via `sessionStorage` (`camply:account_deleted`) and keep `Auth0AuthProvider`'s existing exact `logoutParams.returnTo` (`window.location.origin` / `resolveMobileAuthCallback(...)`), rendering a dismissible confirmation banner in `Layout.tsx`.
- **Rationale**: Auth0 tenants validate Allowed Logout URLs by exact string match; appending `?deleted=1` to `returnTo` would break Auth0 logout on deployments configured with `https://camply.rocks` or `http://localhost:5173`.
- **Alternatives considered**:
  - Redirecting Auth0 `returnTo` to `/?deleted=1`: Risks Auth0 `Callback URL mismatch` errors on existing deployments.
