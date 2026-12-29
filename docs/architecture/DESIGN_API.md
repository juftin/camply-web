# API Contract and Security

`camply.server.app:app` serves a FastAPI JSON API (`JSONResponse` + Pydantic v2 schemas) that drives OpenAPI TypeScript codegen for the React frontend (`task api:generate`).

## Authentication modes

`CAMPLY_AUTH_MODE` selects authentication independently of `CAMPLY_ENVIRONMENT`:

- **`none` (default):** Signs every request in as the shared admin account and hides login/logout UI.
- **`session`:** Authenticates via `POST /api/login`. Browsers and the hosted mobile shell use signed HTTP-only JWT session cookies and supply `X-CSRF-Token` on mutations. Sessions use `jti` backed by `user_sessions`. Password changes or `DELETE /api/me/sessions/{id}` revoke sessions immediately.
- **`auth0`:** Validates RS256 bearer tokens against Auth0 JWKS (with 10-minute cached `/userinfo` fallback for email claims and 24-hour hashed `deleted_identities` tombstones blocking stale pre-deletion tokens). The React SDK keeps tokens strictly in memory with refresh token rotation; `Axios` retries at most one `401` on idempotent reads. `GET /api/auth-config` advertises `account_deletion_enabled` and `auth0_identity_deletion_enabled`.

camply never merges accounts by email automatically: verified email collisions across distinct identities return `409 Conflict` (`ERR_EMAIL_CONFLICT`), and missing verified emails return `403 Forbidden`.

### Native password sessions

`GET /api/auth-config` advertises `native_browser_login` in session mode. The app opens the deployment's `/auth` page in a browser with an S256 PKCE challenge. A user can submit credentials to `POST /api/login/native-code` or explicitly approve their current browser account via `POST /api/login/native-approval`. Approval requires a browser cookie session, a valid CSRF token, and the expected user ID. Both endpoints issue a short-lived, single-use code and leave the browser session intact.

`POST /api/login/exchange` redeems the code and verifier from a trusted browser origin. The hosted WebView receives a separate HTTP-only session cookie and CSRF cookie. Each authenticated request checks expiration, current credentials, and the stored session record. Password changes issue replacement cookies.

`/api/logout` revokes the session, its approving browser session, and any sessions or pending handoffs linked to that browser. Independent logins and sessions created before browser links were recorded remain separate.

## Invite-only access

When `CAMPLY_INVITE_ONLY=true`, `/api/scans` routes require `is_invited=true`. Uninvited users can submit `POST /api/request-access` (which alerts eligible admins via Pushover or ntfy) and admins approve or reject requests via `/api/admin/access-requests`.

On invite-only Auth0 instances, Camply provisions the account and creates one linked pending request at the first verified sign-in. If a request already exists for that verified email, Camply links it and honors its existing decision. Administrators receive the same best-effort alerts for automatic and manual requests.

## Scan lifecycle

Scan responses report `status` (`active`, `paused`, or `expired`). Checkout dates are exclusive and expire at local midnight in the campground's IANA timezone (falling back to UTC-12 without coordinates, or the westernmost timezone for multi-timezone areas).

`is_active` preserves the saved monitoring preference if a scan is later extended. Expired recreation-area scans report `coverage_status: "expired"` with unfinished member checks shown as `unchecked`.

## Core endpoint groups

| Prefix                                                                  | Audience                | Purpose                                                                                                                                                                                                                                       |
| ----------------------------------------------------------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/api/search*`, `/api/providers*`, `/api/campground*`, `/api/rec-area*` | Public                  | Explore search (`campsite_types`, `has_electric`, `pets_allowed`, `ada_accessible`, `min_rv_length`, proximity, viewport bounds) and catalog metadata                                                                                         |
| `/api/me*`, `/api/login`, `/api/logout`, `/api/change-password`         | Authenticated           | Profile, Pushover/ntfy preferences, test alerts (`POST /api/me/notifications/test`), session management, and permanent self-service account deletion (`POST /api/me/delete`)                                                                  |
| `/api/scans*`                                                           | Authenticated + Invited | Campground and recreation-area scan CRUD, filters (`preferred_types`, `require_electric`, `require_accessible`, `min_rv_length`, `allowed_weekdays`), optimistic locking (`row_version`), and filtered live results                           |
| `/api/me/messages*`                                                     | Eligible signed-in user | Starts a conversation and reads or replies to conversations belonging to the account.                                                                                                                                                         |
| `/api/admin/messages*`                                                  | Admin                   | Starts a conversation with an eligible account and reads or replies to any conversation. Administrator initiation records the actor and recipient in the audit log.                                                                           |
| `/api/admin/*`                                                          | Admin                   | User/scan management (`DELETE /api/admin/users/{user_id}` with `user.delete` audit trail), access-request review, audit logs (showing `"Deleted administrator"` when `actor_id` is null), Celery/standalone operations, and Prometheus trends |
| `/api/ping`, `/api/health`                                              | Public                  | Liveness (`/api/ping`) and DB + runtime readiness (`/api/health`, returns `503` when unhealthy)                                                                                                                                               |

Both inbox list endpoints accept `search`, `initiator` (`user` or `admin`), `sort` (`activity`, `newest`, or `oldest`), `limit`, and `offset`. Search checks subjects, opening messages, and replies. The administrator inbox also searches participant email. The existing `sender_id` and `sender_email` fields identify the user who participates in the thread. `initiated_by_admin` identifies the opening post's role.

## Abuse prevention and caching

FastAPI enforces IP- and account-scoped fixed-window rate limits, a 128 KiB streaming request body limit, bounded route-template Prometheus labels, and non-admin scan/target/subscription caps behind CORS. See [Abuse Prevention and Resilience](../operations/ABUSE_PREVENTION.md) for proxy modes, Valkey fallback, query bounds, and `ntfy` SSRF controls.

Public read-only catalog and search endpoints emit `Cache-Control: public, max-age=60, s-maxage=300, stale-while-revalidate=600`, while authentication and private routes remain uncached.

Search, map, and offering discovery default to `reservable=true`. Pass `reservable=false` to include browse-only public entries. Autocomplete at `/api/search` omits the seasonal date check so the scan picker can suggest campgrounds for future stays. The offerings endpoint also accepts `monitorable=true` when a caller needs confirmed monitoring support.

`/api/offerings/map` groups matching offerings at the same coordinates using the list's `kind`, `q`, and `reservable` filters. The public catalog resolves missing offering coordinates through the same provider's recreation area. Pass a pin's `latitude` and `longitude` to `/api/offerings` to page through the listings at that point.

## Standalone static serving

When `CAMPLY_RUNTIME_MODE=standalone`, FastAPI serves bundled frontend assets at `/` and static docs at `/docs/`. API misses under `/api/*` never fall back to SPA HTML, missing `/docs/*` paths return `404`, and `/metrics` is disabled.

See [Runtime & Packaging](../operations/RUNNING.md) for role commands and [Environment Variables](../operations/CONFIGURATION.md) for all auth and CORS settings.
