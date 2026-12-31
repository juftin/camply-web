# Environment Variables and Configuration Reference

Complete environment variable and runtime configuration reference for `camply-web`. For everyday hosting setup, see [Self-Hosting Configuration](../self-hosting/configuration.md).

## Python installation capabilities

Python >=3.11 is supported; development, primary CI, Docker, and release
runtimes default to 3.15. Base `camply-web` provides provider and SQLite APIs.
The `server`, `distributed`, `postgres`, and `sentry` extras independently add
HTTP, Celery/Redis, Psycopg, and Sentry dependencies. Selecting an extra does
not start or provision services. Configuration keys remain unchanged.

Use `camply-web[server]` for the API without broker integration and
`camply-web[server,distributed,postgres,sentry]` for the existing full stack.
API-only installs retain scan management, but scheduled checks need workers,
beat, and Valkey/Redis. Missing distributed support makes operations reads
unavailable and task detail/dispatch return authorized HTTP 503 responses.
A configured Sentry DSN needs the `sentry` extra; PostgreSQL engine creation
needs `postgres`. See [Runtime & Packaging](RUNNING.md#build-and-install-the-complete-application).

## Core configuration

All backend environment variables are prefixed with `CAMPLY_` to avoid conflicts.
They are defined in `src/camply/server/config.py` via `pydantic-settings`.

| Variable                                       | Description                                                                                                                      | Default                                                            |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `CAMPLY_ENVIRONMENT`                           | Deployment stage (`local`, `development`, `production`)                                                                          | `local`                                                            |
| `CAMPLY_DEBUG`                                 | Enable debug logs and default FastAPI docs exposure                                                                              | `true`                                                             |
| `CAMPLY_EXPOSE_API_DOCS`                       | Explicitly enable or disable `/api/docs` and `/api/openapi.json` (defaults to `CAMPLY_DEBUG` when unset)                         | `None`                                                             |
| `CAMPLY_SENTRY_DSN`                            | Backend Sentry DSN for error tracking                                                                                            | `None` (disabled)                                                  |
| `CAMPLY_FRONTEND_SENTRY_DSN`                   | Frontend Sentry DSN advertised by `/api/auth-config`                                                                             | `None` (disabled)                                                  |
| `CAMPLY_SENTRY_TRACES_SAMPLE_RATE`             | Sentry traces sample rate                                                                                                        | `0.0`                                                              |
| `CAMPLY_AUTH_MODE`                             | Owner-selected authentication (`none`, `session`, or `auth0`)                                                                    | `none`                                                             |
| `CAMPLY_INVITE_ONLY`                           | Require invited status for scan operations                                                                                       | `false`                                                            |
| `CAMPLY_MAX_ACTIVE_SCANS_PER_USER`             | Maximum active scans per non-admin user; admins are unlimited (create/reactivate returns 409 beyond it)                          | `5`                                                                |
| `CAMPLY_MAX_TOTAL_SCANS_PER_USER`              | Maximum total saved scans (active and paused) per non-admin user (returns 409 beyond it)                                         | `25`                                                               |
| `CAMPLY_MAX_SCAN_WINDOW_DAYS`                  | Maximum date span in days between check-in and check-out for non-admin users (returns 422 beyond it)                             | `365`                                                              |
| `CAMPLY_MAX_ACTIVE_TARGETS_PER_USER`           | Maximum unique active campground targets across a non-admin user's active scans (returns 409 beyond it)                          | `100`                                                              |
| `CAMPLY_MAX_WEB_PUSH_SUBSCRIPTIONS_PER_USER`   | Maximum registered Web Push subscriptions per non-admin user (returns 409 beyond it)                                             | `15`                                                               |
| `CAMPLY_ACCESS_REQUEST_ALERT_COOLDOWN_SECONDS` | Minimum interval in seconds between admin push alerts for new access requests (`0` disables)                                     | `300`                                                              |
| `CAMPLY_TRUSTED_PROXY_MODE`                    | Client IP derivation mode: `direct`, `cloudflare`, or `forwarded`                                                                | `direct`                                                           |
| `CAMPLY_TRUSTED_PROXY_CIDRS`                   | JSON list of trusted peer proxy CIDRs allowed to supply forwarding headers                                                       | Private/loopback/CGNAT/ULA ranges                                  |
| `CAMPLY_API_RATE_LIMIT_ENABLED`                | Enable API IP and verified-account rate limiting                                                                                 | `true`                                                             |
| `CAMPLY_API_RATE_LIMIT_STORAGE`                | Rate-limit store: `auto` (Valkey in distributed mode with memory fallback), `valkey`, or `memory`                                | `auto`                                                             |
| `CAMPLY_RATE_LIMIT_VALKEY_URL`                 | Optional Valkey URL override for rate limits and alert cooldowns (defaults to `CAMPLY_VALKEY_URL`)                               | `None`                                                             |
| `CAMPLY_CACHE_VALKEY_URL`                      | Optional Valkey URL override for ephemeral search/catalog caches and worker epoch invalidation (defaults to `CAMPLY_VALKEY_URL`) | `None`                                                             |
| `CAMPLY_API_MAX_BODY_BYTES`                    | Maximum API request body size in bytes before returning HTTP `413`                                                               | `131072` (128 KiB)                                                 |
| `CAMPLY_LOGIN_USERNAME`                        | Shared username for in-app password login                                                                                        | `None`                                                             |
| `CAMPLY_LOGIN_PASSWORD`                        | Shared password for in-app password login                                                                                        | `None`                                                             |
| `CAMPLY_SESSION_SECRET`                        | Cookie signing secret (at least 32 characters)                                                                                   | `None`                                                             |
| `CAMPLY_SESSION_MAX_AGE`                       | Absolute session lifetime in seconds                                                                                             | `2592000`                                                          |
| `CAMPLY_SESSION_COOKIE_SECURE`                 | Require HTTPS for session cookies                                                                                                | `true`                                                             |
| `CAMPLY_CORS_ORIGINS`                          | JSON list of trusted frontend origins for CORS and login                                                                         | localhost:5173 and camply.rocks                                    |
| `CAMPLY_CORS_ORIGIN_REGEX`                     | Regex of additional trusted origins for CORS and login                                                                           | Local/Tailscale origins and HTTPS camply-81r.pages.dev deployments |
| `CAMPLY_ADMIN_EMAIL`                           | Shared identity for automatic login and password sessions                                                                        | `admin@camply.local`                                               |
| `CAMPLY_AUTH0_DOMAIN`                          | Auth0 tenant domain (e.g., `dev-xyz.us.auth0.com`)                                                                               | `None`                                                             |
| `CAMPLY_AUTH0_AUDIENCE`                        | Auth0 API Audience/Identifier                                                                                                    | `None`                                                             |
| `CAMPLY_AUTH0_CLIENT_ID`                       | Auth0 frontend Client ID                                                                                                         | `None`                                                             |
| `CAMPLY_AUTH0_MOBILE_CLIENT_ID`                | Optional Auth0 Native mobile Client ID advertised by `/api/auth-config`                                                          | `None`                                                             |
| `CAMPLY_AUTH0_MOBILE_CALLBACK_URL`             | Optional HTTPS App Link callback URL (e.g. `https://camply.rocks/auth/callback`) advertised by `/api/auth-config`                | `None`                                                             |
| `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`            | Optional Auth0 Machine-to-Machine Client ID used to delete Auth0 user logins on account deletion                                 | `None`                                                             |
| `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET`        | Optional Auth0 Machine-to-Machine Client Secret paired with `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`                                  | `None`                                                             |
| `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE`             | Optional Auth0 Management API audience override (defaults to `https://<CAMPLY_AUTH0_DOMAIN>/api/v2/`)                            | `None`                                                             |
| `CAMPLY_ANDROID_APP_LINK_SHA256`               | Comma-separated Android signing SHA-256 fingerprints served at `/.well-known/assetlinks.json`                                    | `""` (returns 404)                                                 |
| `CAMPLY_ANDROID_APP_LINK_PACKAGE`              | Android application package name served at `/.well-known/assetlinks.json`                                                        | `com.juftin.camply`                                                |
| `CAMPLY_GEOIP_DB_PATH`                         | Optional path to a local MaxMind/DB-IP City `.mmdb` file for `/api/location` lookups (requires `maxminddb`)                      | `None` (disabled)                                                  |

Database config uses `CAMPLY_DB_` prefix (defined in `src/camply/db/config.py`):

| Variable                         | Description                                                     | Default                           |
| -------------------------------- | --------------------------------------------------------------- | --------------------------------- |
| `CAMPLY_DB_DRIVERNAME`           | Database driver                                                 | `sqlite+aiosqlite`                |
| `CAMPLY_DB_USERNAME`             | Database username                                               | `camply`                          |
| `CAMPLY_DB_PASSWORD`             | Database password                                               | `None`                            |
| `CAMPLY_DB_HOST`                 | Database host/path                                              | `~/.local/share/camply/camply.db` |
| `CAMPLY_DB_PORT`                 | Database port                                                   | `None`                            |
| `CAMPLY_DB_DATABASE`             | Database name                                                   | `camply`                          |
| `CAMPLY_DB_STATEMENT_TIMEOUT_MS` | PostgreSQL per-statement timeout in milliseconds (`0` disables) | `10000`                           |
| `CAMPLY_DB_POOL_SIZE`            | PostgreSQL persistent pool size per worker process              | `5`                               |
| `CAMPLY_DB_MAX_OVERFLOW`         | PostgreSQL max overflow connections above `pool_size`           | `10`                              |
| `CAMPLY_DB_POOL_TIMEOUT`         | Seconds to wait for a pooled PostgreSQL connection              | `30`                              |

Valkey/Celery & Operations config:

| Variable                    | Description                                                                                                             | Default                    |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------- | -------------------------- |
| `CAMPLY_VALKEY_URL`         | Valkey connection string for Celery                                                                                     | `redis://localhost:6379/0` |
| `CAMPLY_HEARTBEAT_INTERVAL` | Heartbeat interval for periodic campsite availability discovery in seconds                                              | `300` (5 minutes)          |
| `CAMPLY_LOCK_TIMEOUT`       | Target lock TTL in seconds to prevent ghost locks (minimum `105`)                                                       | `120`                      |
| `CAMPLY_TARGET_COOLDOWN`    | Minimum seconds elapsed before an existing target is eligible for re-checking                                           | `55`                       |
| `CAMPLY_METRICS_PORT`       | Worker Prometheus metrics HTTP server port (`0` disables it)                                                            | `8001`                     |
| `CAMPLY_NOTIFICATION_MODE`  | `summary`: one alert per saved scan/check with new matching openings; `direct`: individual provider booking-link alerts | `summary`                  |
| `CAMPLY_APP_URL`            | Public frontend base URL, including an optional path prefix, used by summary alerts                                     | `https://camply.rocks`     |

Summary alerts link to `/dashboard/scans/{scan_id}#results` under `CAMPLY_APP_URL`. Set this on the **Celery worker** to the address recipients can open, for example `https://camply.example.com` or `https://example.com/camply/`. Use an absolute HTTP(S) base URL without credentials, a query, or a fragment. Login preserves the scan destination. Docker Compose defaults to `http://localhost:5173`; use a reachable hostname when opening notifications on another device.

For local deployments that prefer the previous individual alerts with booking-provider links, set `CAMPLY_NOTIFICATION_MODE=direct` on the worker. The default remains `summary` in every environment. Unchanged availability does not alert again; newly matching nights can alert, and openings that disappear and return can alert again. Different saved scans receive separate summaries. Direct mode can produce multiple alerts per check.

Unknown campsite types or electric hookups do not satisfy restrictive filters; fresh snapshots populate them automatically. The results list, dashboard counts, and alerts use the same saved filters and minimum consecutive stay.

For recreation-area and selected-campground scans, worker round deadlines scale with `CAMPLY_HEARTBEAT_INTERVAL` (`2 * CAMPLY_HEARTBEAT_INTERVAL + 780` seconds) so unresponsive campgrounds cannot stall healthy results or round completion, while `area-outbox` (Celery Beat in distributed mode, the delivery loop in standalone mode) flushes coalesced area summaries across a `5`-second batching window without exceeding normal cooldown intervals (`CAMPLY_TARGET_COOLDOWN`).

---

## Provider rate limiting and pacing

Every booking provider (`BaseProvider`) routes upstream HTTP traffic through a shared in-process transport configured by `ProviderTransportConfig` (`src/camply/providers/transport_config.py`). These settings apply uniformly in the base CLI, standalone runtime, and distributed Celery workers with zero extra infrastructure required.

| Variable                               | Description                                                                                             | Default |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------- | ------- |
| `CAMPLY_PROVIDER_MAX_CONCURRENCY`      | Max concurrent in-flight HTTP requests per provider per process (`0` disables the cap)                  | `4`     |
| `CAMPLY_PROVIDER_MIN_INTERVAL_SECONDS` | Optional minimum spacing in seconds between outgoing request starts to the same provider (`0.0`–`60.0`) | `0.0`   |
| `CAMPLY_PROVIDER_MAX_COOLDOWN_SECONDS` | Upper cap in seconds for `Retry-After` waits and shared cooldowns                                       | `60.0`  |

Receiving HTTP 429 from a provider sets a shared in-process cooldown deadline for that provider so concurrent and subsequent requests wait together instead of amplifying rate limits. Both numeric delta-seconds and RFC 9110 HTTP-date `Retry-After` headers are parsed and clamped to `CAMPLY_PROVIDER_MAX_COOLDOWN_SECONDS`; missing or non-positive headers fall back to the provider's exponential backoff strategy. Cooldown deadlines move forward monotonically and never affect unrelated providers. Concurrency slots cover open response bodies and are released before pacing, cooldown, or retry sleeps. Restart the process after changing these transport settings.

---

## Runtime selection

| Variable              | Description                                                    | Default                                                                       |
| --------------------- | -------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| `CAMPLY_RUNTIME_MODE` | `distributed` or `standalone`; independent of auth/environment | `distributed`                                                                 |
| `CAMPLY_FRONTEND_DIR` | Absolute directory containing a built UI; standalone only      | Installed `camply/server/static`; development task uses root `build/frontend` |

`camply serve` (or `task standalone:run`) selects standalone mode, validates file-backed SQLite and assets, runs migrations, and binds to loopback. Override the listener with `--host` and `--port`.

- **Storage and process limits:** `CAMPLY_DB_HOST` points to the SQLite file (default from `platformdirs.user_data_dir("camply")`). `:memory:` and PostgreSQL are rejected, `WEB_CONCURRENCY` / `GUNICORN_WORKERS` / `UVICORN_WORKERS` must be unset or `1`, and `GUNICORN_RELOAD` must be disabled. Never run multiple standalone processes against the same file.
- **Public URL:** Defaults `CAMPLY_APP_URL` to its HTTP listener; override it when running behind a reverse proxy or path prefix.
- **Scheduling and history:** Uses `CAMPLY_HEARTBEAT_INTERVAL` (`300s`) and `CAMPLY_TARGET_COOLDOWN` (`55s`) with no broker or metrics server. Local admin history keeps up to 1,000 attempts for 24 hours in memory; pending alerts persist in SQLite.
- **Alerts and auth:** Honors `CAMPLY_NOTIFICATION_MODE` (`summary` or `direct`). Web Push is zero-config over HTTPS or `localhost`, Pushover uses the recipient's User Key with a personal or deployment application token, and ntfy uses `CAMPLY_NTFY_SUBSCRIPTION_URL` / `CAMPLY_NTFY_PUBLISH_URL`. Configure `CAMPLY_AUTH_MODE` explicitly before sharing.

## Nginx frontend proxy

`camply serve frontend` reads `CAMPLY_BACKEND_URL` at startup and renders it into the packaged Nginx `proxy_pass` directive. The default is `http://backend:8000` when the variable is unset or empty. Compose forwards this variable to the frontend container, and downstream deployments can pass it directly to the CLI or container environment.

```bash
CAMPLY_BACKEND_URL=http://api.internal:9000 camply serve frontend
```

Use an origin without a trailing slash to retain `/api/`: `/api/health` forwards to `http://api.internal:9000/api/health`. A URL with a URI path uses [Nginx's normal prefix replacement rules](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass). Restart the frontend after changing the variable. Browser requests continue to use the frontend's same-origin `/api/` endpoint.

HTTPS upstreams receive their configured hostname as TLS SNI, allowing connections to servers that require it. Run `task backend:nginx:test` to verify the packaged Nginx configuration against synthetic HTTP and SNI-required HTTPS upstreams. The test requires Docker and OpenSSL, uses `nginx:stable-alpine` by default, and accepts `CAMPLY_NGINX_SMOKE_IMAGE` to reuse another locally available Nginx image. CI runs it alongside the runtime health smoke.

## Distributed startup

`camply serve backend` finishes database migrations before launching the API. Compose workers
and beat depend on the backend's health check as well as healthy PostgreSQL and Valkey, so they
cannot process tasks against a schema still being migrated. Kubernetes deployments should make
worker/beat startup wait for the migrated API's health endpoint or an explicit migration Job;
a database TCP check alone does not establish schema readiness.

The [Helm chart](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md) provides a revision-specific migration
Job and init-container gates for the backend, worker, and beat. It supports bundled
or external PostgreSQL/Valkey/Prometheus, configurable PVCs, Ingress, and Gateway API.
Use `task helm:test` for rendering/gate checks and `task helm:smoke` for a disposable
kind installation and failed-upgrade verification.

Compose runs `camply serve beat --sync-providers`. The opt-in flag enqueues
`catalog.sync_all` with a ten-minute expiry before replacing the CLI with Celery
beat. Dispatch uses the same Python environment as the CLI, and a nonzero dispatch exit stops
startup. Bare `camply serve beat` keeps its existing schedule without dispatching an initial sync.
The flag requests work asynchronously; it does not wait for provider ingestion to finish.
Workers and beat never apply database migrations, including when the sync flag is set.

## Service health checks

| Command                             | Default check                                                                   |
| ----------------------------------- | ------------------------------------------------------------------------------- |
| `camply serve healthcheck`          | Standalone `http://127.0.0.1:8000/api/health`                                   |
| `camply serve healthcheck backend`  | API `http://127.0.0.1:8000/api/health`                                          |
| `camply serve healthcheck frontend` | Nginx `http://127.0.0.1:8080/healthz`                                           |
| `camply serve healthcheck worker`   | Directed Celery ping to `celery@<local hostname>` through the configured broker |
| `camply serve healthcheck beat`     | Fresh heartbeat from a live local scheduler PID                                 |

Each probe prints `healthy` and exits `0` on success, `1` with a diagnostic on stderr when unhealthy, and `2` on invalid CLI usage. HTTP and beat checks work with the base package; `worker` requires `camply-web[distributed]` and beat PID checks require Unix.

- **HTTP probes (`backend`, `frontend`, standalone):** Accept `--url` and `--timeout` (default `5s`), require a 2xx response, reject redirects, and ignore proxy env vars. `/api/ping` is liveness-only; `/api/health` checks the database (2s budget) and standalone runner, returning `503` when unhealthy. Frontend checks only Nginx.
- **Worker probe:** Sends a directed Celery ping to `celery@<hostname>` (override with `--destination custom@hostname`) with a `--timeout` deadline (default `5s`). Remote control must be enabled; this checks broker connectivity and control responsiveness, not task completion.
- **Beat probe:** Checks a live local PID and timestamp file updated after each tick (default max sleep `30s`, max age `60s`, override with `CAMPLY_BEAT_HEALTH_FILE`, `--heartbeat-file`, or `--max-age`). Startup clears stale state; clean shutdown removes the marker.
- **Runtime usage:** Compose runs these probes with a `10s` outer timeout. Run `task backend:healthcheck:test` to verify worker targeting, broker-loss, beat-stall, and shutdown behavior locally.

## Process shutdown

Serving commands replace the CLI process (`exec`) so signals reach Gunicorn, Celery, Uvicorn, or Nginx directly.

- **Stop signals:** Compose sends `SIGTERM` to Python roles and `SIGQUIT` to Nginx (graceful shutdown), each with a 60s `stop_grace_period`. Outside Compose, pass `--stop-timeout 60` (plus `--stop-signal SIGQUIT` for `frontend`).
- **Host supervisors:** Use a process manager that cleans up descendants (such as [systemd with `KillMode=mixed`](https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html)) so stalled child processes cannot survive shutdown. See [Docker stop](https://docs.docker.com/reference/cli/docker/container/stop/), [Nginx control](https://nginx.org/en/docs/control.html), and [Celery shutdown](https://docs.celeryq.dev/en/stable/userguide/workers.html#stopping-the-worker).

## Authentication (toggleable)

The instance owner chooses `CAMPLY_AUTH_MODE`. `CAMPLY_ENVIRONMENT` does not select or override authentication. HTTP Basic authentication is never used; `basic` and the old `local` auth mode are rejected.

### Automatic single-user login (`none`, default)

Every request automatically uses `CAMPLY_ADMIN_EMAIL`. There is no password or login screen; anyone who can reach the instance uses the shared admin account. The frontend hides sign-in, signup, and sign-out controls. This is also the default local development experience.

### In-app password login (`session`)

Set `CAMPLY_AUTH_MODE=session`, `CAMPLY_LOGIN_USERNAME`, `CAMPLY_LOGIN_PASSWORD`, and `CAMPLY_SESSION_SECRET` (at least 32 characters). The app authenticates via `POST /api/login` using signed, HTTP-only expiring cookies (no HTTP Basic prompts).

- **Bootstrapped admin & password management:** Configured credentials bootstrap `CAMPLY_ADMIN_EMAIL`. Once a password is set or reset in the UI, the stored password replaces `CAMPLY_LOGIN_PASSWORD` and the admin role follows the database. Create User and Reset Password include client-side **Generate Password** / **Copy** helpers that clear when closed.
- **Cookies, CORS, and CSRF:** Cookies default to `Secure` and `SameSite=Strict` with a separate CSRF cookie for mutations. Over plain HTTP, set `CAMPLY_SESSION_COOKIE_SECURE=false` and ensure `CAMPLY_CORS_ORIGINS` (or `CAMPLY_CORS_ORIGIN_REGEX`) matches the browser origin. Local Compose sets dev-only `admin` / `camply` defaults and `CAMPLY_SESSION_COOKIE_SECURE=false`.
- **Sessions & native app:** Sessions expire after `CAMPLY_SESSION_MAX_AGE` seconds. Rotating credentials or resetting a password revokes prior sessions immediately. The hosted shell uses the deployment’s cookie session (see [mobile deployment settings](../development/MOBILE.md#deployment-settings)).
- **Troubleshooting login 401s:** The frontend checks `/api/me` after login. Immediate 401s usually indicate a cookie mismatch (`CAMPLY_SESSION_COOKIE_SECURE`), blocked cookies, or mismatched frontend/API origins.

### Auth0 (`auth0`)

Set `CAMPLY_AUTH_MODE=auth0` along with `CAMPLY_AUTH0_DOMAIN`, `CAMPLY_AUTH0_AUDIENCE`, and `CAMPLY_AUTH0_CLIENT_ID` (public signup is available only in Auth0 mode).

- **SPA setup:** Configure Auth0 callback/logout URLs and **Allowed Web Origins** for your frontend URL. Enable **Allow Offline Access** on the API and **Refresh Token Rotation** (with reuse detection) on the SPA. Tokens stay in memory; browsers blocking third-party cookies (like Safari ITP) require re-login on full reload unless you use a matching Auth0 **Custom Domain**.
- **Verified emails & admin bootstrap:** Emit `email` and `email_verified` claims (or `https://camply/email` and `https://camply/email_verified`); otherwise the backend calls `GET /userinfo` and caches results for 10 minutes. Setting a non-default `CAMPLY_ADMIN_EMAIL` auto-grants admin and invited status to that verified account.
- **Account deletion:** Without M2M credentials, deleting an account erases Camply data, blocks old access tokens for 24 hours, and leaves the Auth0 login active (signing in again creates a new empty account). To delete Auth0 logins too, authorize an M2M app with `delete:users` and set `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID` and `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET` (plus `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE=https://<tenant>.auth0.com/api/v2/` when using a custom domain).

### Cloudflare Pages frontend

`src/frontend/wrangler.jsonc` configures the `camply` Pages project (`camply-81r.pages.dev`, compatibility date `2024-11-11`, output `dist`, Function at `src/frontend/functions/api/[[path]].ts`). Both production and PR previews bundle `/docs/` and proxy `/api` to `CAMPLY_API_ORIGIN` (`https://camply.juftin.dev`).

- **Local validation:** Run `task frontend:pages:check` (build + Function + `/docs/` checks, no credentials) or `task frontend:pages:dev`.
- **Proxy & cookies:** `src/frontend/public/_routes.json` routes only `/api` and `/api/*` through the Function, preserving `Origin` and `HttpOnly`/`Secure`/`SameSite=Strict` cookies with `cache: "no-store"`. Missing config returns `503`; unreachable backend returns `502`.
- **Trusted origins:** The default `CAMPLY_CORS_ORIGIN_REGEX` trusts `https://camply-81r.pages.dev` and its preview subdomains. Overrides must keep `https://(?:[a-z0-9-]+\.)?camply-81r\.pages\.dev` (or configure your own Pages origin); `403 Untrusted login origin` means the origin is missing.

#### Switch the existing project to GitHub Actions

1. Confirm the production branch is `main` and `CAMPLY_API_ORIGIN` in `src/frontend/wrangler.jsonc` is the HTTPS backend origin without `/api`.
2. Add GitHub secret `CLOUDFLARE_API_TOKEN` (**Account → Cloudflare Pages → Edit**) and variable `CLOUDFLARE_ACCOUNT_ID`.
3. Verify PR previews and a `main` deploy, then disable automatic Pages Git deployments (**Settings → Build → Branch control**) and update branch protection rules to require GitHub Actions CI.

See [Pages Functions configuration](https://developers.cloudflare.com/pages/functions/wrangler-configuration/) and [Cloudflare branch controls](https://developers.cloudflare.com/pages/configuration/branch-build-controls/).

### Optional invite-only access

Set `CAMPLY_INVITE_ONLY=true` to require `is_invited=true` for all scan operations. It defaults to `false`: authenticated users may manage their scans without invitations. Public browsing and authenticated profile access remain available in either case. The shared admin for `none` and `session` is invited when created.

The Python model and API use `is_invited`; its existing database column remains `is_early_access_user` to preserve stored grants without a migration. Uninvited users can submit access requests through `/api/request-access`, which administrators approve or reject via `/api/admin/access-requests`.

---

## Worker & Scheduler Tuning

### Campsite catalog ingestion

| Variable                               | Description                                                                                | Default |
| -------------------------------------- | ------------------------------------------------------------------------------------------ | ------- |
| `CAMPLY_CAMPSITE_CATALOG_BATCH_SIZE`   | Maximum campgrounds whose individual campsites are ingested per bounded pass               | `25`    |
| `CAMPLY_CAMPSITE_CATALOG_REFRESH_DAYS` | Days before a successfully ingested campground is refreshed again                          | `28`    |
| `CAMPLY_CAMPSITE_CATALOG_RETRY_HOURS`  | Hours before a failed campground ingestion attempt is retried                              | `24`    |
| `CAMPLY_BOOTSTRAP_CATALOG_ON_START`    | When `true`, worker triggers a non-blocking initial catalog sync if `campgrounds` is empty | `false` |

## Notifications

### Token encryption at rest (optional)

Stored per-user notification tokens (`pushover_token`, `pushover_app_token`, and `ntfy_access_token`) are always masked in `GET /api/me` responses. When `CAMPLY_ENCRYPTION_KEY` or `CAMPLY_ENCRYPTION_KEY_FILE` is set (set only one), tokens are encrypted at rest using authenticated Fernet encryption (`enc:v1:`). When neither is set, tokens are stored as plaintext with no warnings.

| Variable                     | Description                                                                           | Default |
| ---------------------------- | ------------------------------------------------------------------------------------- | ------- |
| `CAMPLY_ENCRYPTION_KEY`      | URL-safe base64-encoded 32-byte Fernet key for stored notification tokens             | `None`  |
| `CAMPLY_ENCRYPTION_KEY_FILE` | Path to a file containing the Fernet key (e.g. a mounted Kubernetes or Docker Secret) | `None`  |

### Pushover

In **Notifications**, each user supplies their Pushover User Key and can enter an application token from their own Pushover application. When the deployment configures `PUSHOVER_APP_TOKEN`, users can choose the server or personal application token. Camply keeps the shared token on the server and preserves the saved personal token when the user selects the server token.

Set the shared token on the API and worker processes in a distributed deployment, or on the standalone process. Existing accounts start with the server token selected.

| Variable             | Description                                    |
| -------------------- | ---------------------------------------------- |
| `PUSHOVER_APP_TOKEN` | The API Token for your Pushover "Application". |

### Web Push notifications (zero-config)

Web Push notifications work out of the box with **zero configuration**: on first use, Camply automatically generates an ECDSA P-256 VAPID keypair and persists it in the database (`web_push_vapid_keys`). For multi-replica deployments with ephemeral databases or explicit secret management, you can optionally supply your own VAPID credentials on both the API and worker processes:

| Variable                   | Description                                                                                | Default                                                     |
| -------------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------- |
| `CAMPLY_VAPID_PUBLIC_KEY`  | Unpadded base64url 65-byte uncompressed P-256 public key (must be paired with private key) | Auto-generated and persisted in DB                          |
| `CAMPLY_VAPID_PRIVATE_KEY` | Base64url 32-byte P-256 private scalar or PEM-encoded P-256 private key                    | Auto-generated and persisted in DB                          |
| `CAMPLY_VAPID_SUBJECT`     | RFC 8292 `sub` URI identifying the deployment (`mailto:...` or `https://...`)              | `mailto:{CAMPLY_ADMIN_EMAIL}` (`mailto:admin@camply.local`) |

Web Push requires HTTPS in browsers (or `localhost` during local development). On iOS Safari, users must first install Camply to their Home Screen (**Share → Add to Home Screen**) and open the installed PWA before enabling notifications. Camply removes expired browser subscriptions (`404`/`410`) on delivery. Expired native registrations stop receiving alerts and remain listed so users can remove them or let the signed-in app renew them.

Daily maintenance removes native registrations 30 days after recorded expiry or 210 days after enrollment if expiry was never recorded. If the app returns after cleanup, enable notifications on the device again.

The native app uses the same Web Push subscription and sender. Firebase and Apple credentials are provisioned for the hosted Camply API. Self-hosted Camply servers use the existing Web Push settings.

Web Push only connects to public endpoint addresses by default. To permit a private push distributor, set `CAMPLY_VAPID_ALLOWED_PRIVATE_NETWORKS` to a JSON list of approved CIDRs in the worker (or the API in standalone mode). Include the same setting on the API for test notifications.

### ntfy

Set the application's default ntfy server on both the API and notification workers (or the standalone process):

```dotenv
CAMPLY_NTFY_SUBSCRIPTION_URL=https://push.example.com
CAMPLY_NTFY_PUBLISH_URL=http://ntfy:80
```

- `CAMPLY_NTFY_SUBSCRIPTION_URL` defaults to `https://ntfy.sh`. `CAMPLY_NTFY_PUBLISH_URL` is optional and stays server-side (never returned in profile responses), allowing internal publishing while users subscribe at the public URL. Both must reach the same ntfy service and topic.
- `CAMPLY_NTFY_ALLOWED_PRIVATE_NETWORKS` accepts a JSON list of private CIDRs allowed for user-supplied custom ntfy servers (default `[]`). By default, custom ntfy servers only connect to public IP addresses via DNS pinning; operator-configured `CAMPLY_NTFY_PUBLISH_URL` remains exempt.
- See [Abuse Prevention and Resilience](ABUSE_PREVENTION.md) for Cloudflare Tunnel, Envoy Gateway, rate-limit policies, Valkey isolation, and SSRF guardrails.
- In **Profile**, each user gets an editable topic (`camply-` plus the first seven characters of their user ID, with a random suffix if taken) and chooses the configured server (when customized), `ntfy.sh`, or **Enter your own server**. Topics accept 1–64 letters, digits, underscores, or hyphens and must be unique across accounts.
- Optional per-user access tokens supply publish permission on protected servers. Changing servers clears any saved token; keep public topics private because anyone who knows the topic can subscribe or publish.
- ntfy requires no `PUSHOVER_APP_TOKEN`, honors `CAMPLY_NOTIFICATION_MODE`, and publishes via the [ntfy JSON API](https://docs.ntfy.sh/publish/#publish-as-json). Switching providers skips pending deliveries for the previous channel.

### Hosted mobile push relay

The official mobile app's push relay runs only on the hosted Camply API and is configured with `CAMPLY_PUSH_BRIDGE_ORIGIN`, `CAMPLY_PUSH_BRIDGE_IOS_APP_ID`, `CAMPLY_PUSH_BRIDGE_ANDROID_APP_ID`, and optional `CAMPLY_PUSH_BRIDGE_VALKEY_URL`. See the [hosted push relay guide](https://github.com/juftin/camply-web/blob/main/deploy/push-bridge/README.md).

### Test notification settings

Use **Send test notification** in Notifications to send one message using the current form values, including unsaved edits. Pushover tests use the application token source selected in the form. Tests return safe errors without retries or exposing private endpoints.

---

## Monitoring and observability

### Native Admin UI monitoring (VictoriaMetrics / Prometheus-backed)

The Admin UI provides native monitoring dashboards for usage trends, API latency/errors, worker throughput/outcomes, and provider performance, querying an internal VictoriaMetrics or Prometheus instance via FastAPI proxy (`GET /api/admin/trends`).

| Variable                          | Description                                                                                                                                                                                                      | Default                 |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------- |
| `CAMPLY_PROMETHEUS_URL`           | VictoriaMetrics or Prometheus server base URL                                                                                                                                                                    | `http://localhost:9090` |
| `CAMPLY_PROMETHEUS_EXTRA_FILTER`  | Optional PromQL label matcher (e.g. `namespace="camply"`; outer `{...}` braces are stripped if supplied) injected into Trends queries to isolate environments on a shared VictoriaMetrics or Prometheus instance | `None`                  |
| `CAMPLY_PROMETHEUS_MULTIPROC_DIR` | Directory holding Prometheus multiprocess metric files across Gunicorn or Celery worker processes (mirrors `PROMETHEUS_MULTIPROC_DIR`)                                                                           | `None`                  |

### Sentry

| Variable                           | Description                                          | Default |
| ---------------------------------- | ---------------------------------------------------- | ------- |
| `CAMPLY_SENTRY_DSN`                | Backend Sentry DSN for error tracking (optional)     | `None`  |
| `CAMPLY_FRONTEND_SENTRY_DSN`       | Frontend Sentry DSN advertised by `/api/auth-config` | `None`  |
| `CAMPLY_SENTRY_TRACES_SAMPLE_RATE` | Percentage of traces to capture (`0.0`–`1.0`)        | `0.0`   |

---

## Docker and infrastructure

These variables configure the Docker Compose files (root `docker-compose.yaml` for local builds, and the GHCR-pulling flavors under `deploy/compose/`: `docker-compose.yaml`, `docker-compose.standalone.yaml`, and `docker-compose.production.yaml`).

| Variable                     | Description                                                           | Default                                                                          |
| ---------------------------- | --------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `CAMPLY_VERSION`             | Shared camply Docker image tag                                        | `local` (root build) / `v2` (`deploy/compose/`)                                  |
| `POSTGRES_USER`              | PostgreSQL username                                                   | `camply`                                                                         |
| `POSTGRES_PASSWORD`          | PostgreSQL password                                                   | `camply` (local & quick start) / **required** (`docker-compose.production.yaml`) |
| `POSTGRES_DB`                | PostgreSQL database name                                              | `camply`                                                                         |
| `FRONTEND_BIND`              | Host bind address for frontend (`docker-compose.production.yaml`)     | `127.0.0.1`                                                                      |
| `FRONTEND_PORT`              | Host port for frontend Nginx proxy                                    | `80` (local & quick start) / `8080` (`docker-compose.production.yaml`)           |
| `CAMPLY_BIND`                | Host bind address (`docker-compose.standalone.yaml`)                  | `127.0.0.1`                                                                      |
| `CAMPLY_PORT`                | Host port (`docker-compose.standalone.yaml`)                          | `8000`                                                                           |
| `VICTORIA_METRICS_RETENTION` | VictoriaMetrics TSDB retention (`deploy/compose/` distributed stacks) | `30d`                                                                            |

## Optional Contribute Page (Public Frontend Build Setting)

Ethos (`/ethos`) and FAQ (`/faq`) are available in every build. Set `VITE_ENABLE_COMMUNITY_PAGES=true` in the frontend build environment to enable Contribute (`/contribute`), its desktop and mobile navigation links, and the link in the FAQ answer about contributing. Only the exact value `true` enables Contribute. Direct visits to `/contribute` on builds where it is disabled redirect to the homepage.

For local development, run `VITE_ENABLE_COMMUNITY_PAGES=true task frontend:dev`. For static hosting (including Cloudflare Pages), set the variable in the build environment and rebuild. Docker accepts the same build argument, and Compose forwards it with a default of `false`. A root backend `.env` is not automatically a Vite environment file. The visual snapshot runner enables Contribute for coverage, and application tests cover both settings.

## Hosting Camply Under a Path Prefix

Root hosting is the default. To serve a self-hosted web deployment at
`https://example.com/camp/trips/`, set the public build setting
`VITE_CAMPLY_BASE_PATH=/camp/trips` when building the application wheel,
or pass it as a Docker build argument. Rebuild if the public path changes.
The web router, asset URLs, API requests, and web Auth0 callback use that path.
The installed mobile shell can use the same deployment address.

Configure your reverse proxy to redirect `/camp/trips` to `/camp/trips/`
and strip the prefix when forwarding all requests, including
`/camp/trips/api/` and `/camp/trips/docs/`. Forward the original host and
scheme so web sign-in sees the public origin. In Auth0 mode, register
`https://example.com/camp/trips/` as the web callback and logout URL.

## Maps (Public Frontend Build Settings)

All maps use MapLibre GL JS and default to [OpenFreeMap](https://openfreemap.org/) vector tiles (`https://tiles.openfreemap.org/styles/liberty`) with zero API keys, accounts, or proxy infrastructure required. These public Vite values are embedded in the frontend bundle at build time only (there is no runtime map configuration endpoint); never put secrets in them. Set them in the frontend build environment (or Docker/Compose build arguments) and rebuild after a change. A root backend `.env` is not automatically a Vite environment file.

| Variable                    | Default                                        | Meaning                                                                                                                                  |
| --------------------------- | ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `VITE_MAP_STYLE_URL`        | `https://tiles.openfreemap.org/styles/liberty` | MapLibre vector style document URL; HTTPS or same-origin root-relative path (used when `VITE_MAP_TILE_URL` is unset or empty)            |
| `VITE_MAP_TILE_URL`         | _(unset)_                                      | Optional override for 256px raster XYZ tiles in EPSG:3857 (`{z}/{x}/{y}`); HTTPS or same-origin root-relative path; **takes precedence** |
| `VITE_MAP_ATTRIBUTION_TEXT` | _(unset)_                                      | Required plain-text source credit when `VITE_MAP_TILE_URL` is set; ignored in vector style mode                                          |
| `VITE_MAP_ATTRIBUTION_URL`  | _(unset)_                                      | Required HTTPS source attribution/license page when `VITE_MAP_TILE_URL` is set; ignored in vector style mode                             |
| `VITE_MAP_MAX_NATIVE_ZOOM`  | `19`                                           | Integer 0–19 used only when `VITE_MAP_TILE_URL` is set; tiles may be overzoomed up to map zoom 19                                        |

- **Precedence:** A non-empty `VITE_MAP_TILE_URL` selects custom raster mode (requiring `VITE_MAP_ATTRIBUTION_TEXT` and `VITE_MAP_ATTRIBUTION_URL`) and overrides `VITE_MAP_STYLE_URL`. Otherwise `VITE_MAP_STYLE_URL` is used, falling back to OpenFreeMap `liberty`. Invalid URLs or missing attribution fall back cleanly while list search stays available.
- **Privacy & SLAs:** OpenFreeMap is free and community-operated without an SLA; override the style or tile URL for self-hosted PMTiles/vector tiles (Protomaps, Martin) or commercial providers. Map requests send no auth cookies or scan settings, send an origin-only referrer, and never request device location.
- **Browser requirements & CSP:** Requires WebGL 2 and CORS-enabled cross-origin styles/tiles. If you enforce CSP, allow `worker-src 'self' blob:` and the configured tile/style origin (default `https://tiles.openfreemap.org`) in `connect-src` and `img-src`.
