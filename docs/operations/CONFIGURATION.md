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

| Variable                                | Description                                                                                                       | Default                                                            |
| --------------------------------------- | ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `CAMPLY_ENVIRONMENT`                    | Deployment stage (`local`, `development`, `production`)                                                           | `local`                                                            |
| `CAMPLY_DEBUG`                          | Enable debug logs and FastAPI docs                                                                                | `true`                                                             |
| `CAMPLY_SENTRY_DSN`                     | Sentry DSN for error tracking                                                                                     | `None` (disabled)                                                  |
| `CAMPLY_SENTRY_TRACES_SAMPLE_RATE`      | Sentry traces sample rate                                                                                         | `0.0`                                                              |
| `CAMPLY_AUTH_MODE`                      | Owner-selected authentication (`none`, `session`, or `auth0`)                                                     | `none`                                                             |
| `CAMPLY_INVITE_ONLY`                    | Require invited status for scan operations                                                                        | `false`                                                            |
| `CAMPLY_MAX_ACTIVE_SCANS_PER_USER`      | Maximum active scans per non-admin user; admins are unlimited (create/reactivate returns 409 beyond it)           | `5`                                                                |
| `CAMPLY_LOGIN_USERNAME`                 | Shared username for in-app password login                                                                         | `None`                                                             |
| `CAMPLY_LOGIN_PASSWORD`                 | Shared password for in-app password login                                                                         | `None`                                                             |
| `CAMPLY_SESSION_SECRET`                 | Cookie signing secret (at least 32 characters)                                                                    | `None`                                                             |
| `CAMPLY_SESSION_MAX_AGE`                | Absolute session lifetime in seconds                                                                              | `2592000`                                                          |
| `CAMPLY_SESSION_COOKIE_SECURE`          | Require HTTPS for session cookies                                                                                 | `true`                                                             |
| `CAMPLY_CORS_ORIGINS`                   | JSON list of trusted frontend origins for CORS and login                                                          | localhost:5173 and camply.rocks                                    |
| `CAMPLY_CORS_ORIGIN_REGEX`              | Regex of additional trusted origins for CORS and login                                                            | Local/Tailscale origins and HTTPS camply-81r.pages.dev deployments |
| `CAMPLY_ADMIN_EMAIL`                    | Shared identity for automatic login and password sessions                                                         | `admin@camply.local`                                               |
| `CAMPLY_AUTH0_DOMAIN`                   | Auth0 tenant domain (e.g., `dev-xyz.us.auth0.com`)                                                                | `None`                                                             |
| `CAMPLY_AUTH0_AUDIENCE`                 | Auth0 API Audience/Identifier                                                                                     | `None`                                                             |
| `CAMPLY_AUTH0_CLIENT_ID`                | Auth0 frontend Client ID                                                                                          | `None`                                                             |
| `CAMPLY_AUTH0_MOBILE_CLIENT_ID`         | Optional Auth0 Native mobile Client ID advertised by `/api/auth-config`                                           | `None`                                                             |
| `CAMPLY_AUTH0_MOBILE_CALLBACK_URL`      | Optional HTTPS App Link callback URL (e.g. `https://camply.rocks/auth/callback`) advertised by `/api/auth-config` | `None`                                                             |
| `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`     | Optional Auth0 Machine-to-Machine Client ID used to delete Auth0 user logins on account deletion                  | `None`                                                             |
| `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET` | Optional Auth0 Machine-to-Machine Client Secret paired with `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID`                   | `None`                                                             |
| `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE`      | Optional Auth0 Management API audience override (defaults to `https://<CAMPLY_AUTH0_DOMAIN>/api/v2/`)             | `None`                                                             |
| `CAMPLY_ANDROID_APP_LINK_SHA256`        | Comma-separated Android signing SHA-256 fingerprints served at `/.well-known/assetlinks.json`                     | `""` (returns 404)                                                 |

Database config uses `CAMPLY_DB_` prefix (defined in `src/camply/db/config.py`):

| Variable               | Description        | Default                           |
| ---------------------- | ------------------ | --------------------------------- |
| `CAMPLY_DB_DRIVERNAME` | Database driver    | `sqlite+aiosqlite`                |
| `CAMPLY_DB_USERNAME`   | Database username  | `camply`                          |
| `CAMPLY_DB_HOST`       | Database host/path | `~/.local/share/camply/camply.db` |
| `CAMPLY_DB_DATABASE`   | Database name      | `camply`                          |

Valkey/Celery & Operations config:

| Variable                    | Description                                                                                                             | Default                    |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------- | -------------------------- |
| `CAMPLY_VALKEY_URL`         | Valkey connection string for Celery                                                                                     | `redis://localhost:6379/0` |
| `CAMPLY_HEARTBEAT_INTERVAL` | Heartbeat interval for periodic campsite availability discovery in seconds                                              | `300` (5 minutes)          |
| `CAMPLY_TARGET_COOLDOWN`    | Minimum seconds elapsed before an existing target is eligible for re-checking                                           | `55`                       |
| `CAMPLY_NOTIFICATION_MODE`  | `summary`: one alert per saved scan/check with new matching openings; `direct`: individual provider booking-link alerts | `summary`                  |
| `CAMPLY_APP_URL`            | Public frontend base URL, including an optional path prefix, used by summary alerts                                     | `https://camply.rocks`     |

Summary alerts link to `/dashboard/scans/{scan_id}#results` under `CAMPLY_APP_URL`. Set this on the **Celery worker** to the address recipients can open, for example `https://camply.example.com` or `https://example.com/camply/`. Use an absolute HTTP(S) base URL without credentials, a query, or a fragment. Login preserves the scan destination. Docker Compose defaults to `http://localhost:5173`; use a reachable hostname when opening notifications on another device.

For local deployments that prefer the previous individual alerts with booking-provider links, set `CAMPLY_NOTIFICATION_MODE=direct` on the worker. The default remains `summary` in every environment. Unchanged availability does not alert again; newly matching nights can alert, and openings that disappear and return can alert again. Different saved scans receive separate summaries. Direct mode can produce multiple alerts per check.

The campsite-details migration is required before starting the updated API/worker: run `task backend:migration-upgrade`. Existing snapshot attributes remain unknown until the next successful check; unknown types/electric hookups do not satisfy restrictive filters. Fresh snapshots replace them automatically. The results list, dashboard counts and alerts use the same saved filters and minimum consecutive stay.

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

`camply serve` (or `task standalone:run` in a checkout) selects standalone, validates file-backed SQLite and assets, migrates, and binds to loopback; use `camply serve --host <address> --port <port>` to override the listener, or pass the flags after `--` to the Task wrapper. `CAMPLY_DB_HOST` is the SQLite file path; the default comes from `platformdirs.user_data_dir("camply")`, including on macOS. `:memory:` and PostgreSQL are rejected by the standalone launcher. `WEB_CONCURRENCY`, `GUNICORN_WORKERS`, and `UVICORN_WORKERS` must be unset or `1`, and `GUNICORN_RELOAD` must be disabled. Never run multiple standalone instances against the same file. The launcher defaults `CAMPLY_APP_URL` to its HTTP listener for summary links; set it explicitly to your public HTTPS URL or path prefix when using a reverse proxy.

Standalone uses the existing positive `CAMPLY_HEARTBEAT_INTERVAL` (300 seconds) and `CAMPLY_TARGET_COOLDOWN` (55 seconds). No broker or Prometheus URL is queried; distributed settings continue to apply in distributed mode. Local admin history retains up to 1,000 attempts for 24 hours and clears on restart. Pending delivery is stored separately in SQLite. Both runtimes honor `CAMPLY_NOTIFICATION_MODE` (`summary` by default, or `direct`); summaries are revalidated and recounted before standalone delivery. Set `PUSHOVER_APP_TOKEN` and the current user's Pushover key for delivery. Missing credentials skip alerts rather than reporting success. Runtime selection does not enable login or invitation checks; configure authentication explicitly as below.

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

Each probe prints `healthy` and exits 0 on success; an unhealthy service exits 1 with a short diagnostic on stderr. Invalid CLI usage exits 2. The probes do not migrate databases or dispatch application tasks. HTTP and beat checks work with the base package; the worker check requires `camply-web[distributed]`. Beat PID checks require Unix. Help never requires optional runtime dependencies. Run each local probe in the same container and environment as its serving role.

HTTP probes accept `--url` for a custom listener and `--timeout` for the network timeout (5 seconds by default). They require a 2xx status, reject redirects, and ignore environment HTTP proxies. For example, `camply serve healthcheck --url http://127.0.0.1:9000/api/health` matches standalone serving on port 9000. An init container can use `camply serve healthcheck backend --url http://backend:8000/api/health` to wait for the API. The backend endpoint verifies its database with a two-second query budget and returns HTTP 503 when unavailable. Standalone additionally checks its local runner. `/api/ping` checks API responsiveness independently of the database and is the Helm chart's liveness endpoint. Frontend checks only Nginx, independently of its upstream. Keep separate broker probes when Valkey availability matters.

The worker probe uses the current Python environment to run Celery inspection, requests a reply from exactly one named worker, and enforces a subprocess deadline with `--timeout` (5 seconds by default). Another healthy replica cannot satisfy the default local probe. If serving with a custom `--hostname`, pass its expanded node name via `camply serve healthcheck worker --destination custom@hostname`. Worker remote control must be enabled. A busy solo pool can delay control replies; size the timeout accordingly or use the default prefork pool. This checks worker control responsiveness and broker connectivity, rather than completion of an application task.

`camply serve beat` uses a persistent Celery scheduler that atomically writes its PID and timestamp after each completed scheduling tick. Its default maximum sleep is 30 seconds. The probe checks that PID and requires a timestamp no more than 60 seconds old. Set `CAMPLY_BEAT_HEALTH_FILE` on both serving and probing processes to override the default `camply-beat-health.json` under Python's temporary directory, or pass `--heartbeat-file` to the probe. The directory must be writable by beat; keep the marker local to one beat instance and its PID namespace. Startup clears old state and clean shutdown removes the marker. A forced kill leaves a marker that fails the PID check. Use `--max-age` to adjust the freshness window when forwarding a larger `--max-interval` to beat. Replacing beat's `--scheduler` disables this heartbeat unless the replacement implements the same contract. A fresh marker confirms scheduler-loop progress, not successful broker publication or worker task execution.

Compose configures these probes per role, with a 10-second outer timeout and startup grace periods. The shared image has no role-specific Dockerfile `HEALTHCHECK`; standalone or other downstream deployments should select the matching command. Kubernetes can use these commands as exec probes or retain the same HTTP endpoints as in [the downstream deployment example](https://github.com/juftin/home-ops/pull/257). Run `task backend:healthcheck:test` for real worker targeting, broker-loss detection, beat stall detection, and shutdown verification; CI runs the same smoke test.

## Process shutdown

Serving commands use process replacement (`exec`) to run in the foreground. Gunicorn, Celery worker/beat, and Nginx retain their native signal handling and child-process management. Bare `camply serve` runs Uvicorn in the main thread with one worker, so its normal shutdown invokes application lifespan cleanup: stop local scheduling, drain/cancel background work, and close database resources.

Compose sends `SIGTERM` to backend/worker/beat and `SIGQUIT` to frontend Nginx. Nginx treats `SIGTERM` as fast shutdown and `SIGQUIT` as graceful shutdown; changing the shared image's default stop signal would also affect Python roles. All application services have a one-minute `stop_grace_period`. For `docker run`, use `--stop-timeout 60`; add `--stop-signal SIGQUIT` for `camply serve frontend`. Extend the worker's Compose grace period when tasks need more than a minute to finish.

`SIGKILL` cannot be caught, forwarded, or used for cleanup. Docker forcibly kills a container after its grace period, and in-flight requests/tasks can be interrupted. Outside containers, use a service manager that owns all descendant processes (for example [systemd with `KillMode=mixed`](https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html)): signal the master first for graceful shutdown, then kill the complete service if the grace period expires. Killing only a master PID does not generally guarantee all descendants stop. Process replacement avoids an extra launcher parent but does not change OS process-group semantics. These behaviors follow [Docker's stop policy](https://docs.docker.com/reference/cli/docker/container/stop/), [Nginx signal handling](https://nginx.org/en/docs/control.html), and [Celery shutdown semantics](https://docs.celeryq.dev/en/stable/userguide/workers.html#stopping-the-worker).

## Authentication (toggleable)

The instance owner chooses `CAMPLY_AUTH_MODE`. `CAMPLY_ENVIRONMENT` does not select or override authentication. HTTP Basic authentication is never used; `basic` and the old `local` auth mode are rejected.

### Automatic single-user login (`none`, default)

Every request automatically uses `CAMPLY_ADMIN_EMAIL`. There is no password or login screen; anyone who can reach the instance uses the shared admin account. The frontend hides sign-in, signup, and sign-out controls. This is also the default local development experience.

### In-app password login (`session`)

Set `CAMPLY_AUTH_MODE=session`, `CAMPLY_LOGIN_USERNAME`, `CAMPLY_LOGIN_PASSWORD`, and `CAMPLY_SESSION_SECRET` (at least 32 characters). The app shows a username/password form, posts JSON to `/api/login`, and remembers login through a signed, expiring HTTP-only cookie. No Basic header or browser password prompt is involved. Administrators can provision additional local accounts through User Management; public signup is unavailable.

The configured credentials bootstrap the `CAMPLY_ADMIN_EMAIL` account. After an administrator resets its password or the account changes its password, the stored password replaces `CAMPLY_LOGIN_PASSWORD` for authentication. The account can then sign in with its email or the configured username and its new password. In session mode, its administrator role comes from the database, so another administrator can demote it. Automatic login always grants the configured account administrator access. Password-change requirements apply only in session mode, including when switching authentication modes.

Create User and Reset Password dialogs offer **Generate Password** and **Copy** actions. Generated passwords use browser cryptographic randomness and are visible only in the open dialog; copy them before saving or closing. Closing the dialog or successfully saving clears the generated value. Manually entered passwords remain masked. Generated passwords are not stored in browser storage or returned by the API after saving.

The local Docker Compose stack supplies `admin` / `camply` and a development signing secret when these variables are unset. It also sets `CAMPLY_SESSION_COOKIE_SECURE=false` for its HTTP frontend. These known values are only for local development. Override the username, password, and signing secret before exposing the stack to other users, and set `CAMPLY_SESSION_COOKIE_SECURE=true` when serving it over HTTPS.

Cookies default to `Secure` and `SameSite=Strict`. For an HTTP-only local setup, explicitly set `CAMPLY_SESSION_COOKIE_SECURE=false`. Serve the frontend and API on the same site (the Vite `/api` proxy supports local development); configure `CAMPLY_CORS_ORIGINS` for your frontend origin. `CAMPLY_CORS_ORIGIN_REGEX` also permits local development and Tailscale origins by default; both CORS and password login use this policy. A separate CSRF cookie supplies the request header required for authenticated mutations. Passwords are not retained by the frontend.

The web frontend verifies the session through `/api/me` after login before opening the dashboard. A successful `/api/login` response alone does not prove the browser accepted the cookies. If verification fails or scan requests return 401 immediately after login, check HTTPS versus `CAMPLY_SESSION_COOKIE_SECURE`, browser cookie settings, and whether the frontend and API share the same site. For local development, use the `/api` proxy rather than a separate API hostname. Scan queries do not automatically retry 401/403 responses.

The Capacitor app uses an in-memory bearer for password sessions. The API adds the exact Android and iOS WebView origins alongside the configured web CORS origins. See the [mobile deployment guide](../development/MOBILE.md#deployment-settings) for reverse proxy and Auth0 configuration.

Sessions expire after `CAMPLY_SESSION_MAX_AGE` seconds. A scan query returning 401 clears the cached profile and scan data and returns the user to sign-in. Logout revokes the current session and clears the web session cookies or the app token. Changing the configured username, password, or signing secret invalidates existing sessions. Resetting or changing a stored password invalidates earlier sessions for that account, even when the same password is assigned again. A successful password change issues fresh cookies to a browser or a replacement bearer to the app. Cookies from before credential versioning was introduced require a new login.

### Auth0 (`auth0`)

Set `CAMPLY_AUTH_MODE=auth0`. All three of `CAMPLY_AUTH0_DOMAIN`, `CAMPLY_AUTH0_AUDIENCE`, and `CAMPLY_AUTH0_CLIENT_ID` are required, including when the environment is local. The frontend obtains these public settings from `/api/auth-config` and requests access tokens for the configured API audience using `cacheLocation="memory"`, `useRefreshTokens={true}`, and `useRefreshTokensFallback={true}`. Configure Auth0 callback/logout URLs and **Allowed Web Origins** for the frontend origin and base path. Enable **Allow Offline Access** on the Auth0 API and **Refresh Token Rotation** (with reuse detection) on the SPA application so in-memory sessions renew seamlessly without storing tokens in `localStorage`. Because in-memory refresh falls back to silent Auth0 cookies across full page reloads, browsers that block third-party cookies (such as Safari ITP) require users to sign in again on reload unless an Auth0 **Custom Domain** sharing the application's parent domain is configured. Signup is available only in Auth0 mode.

Auth0 should be configured (via custom Actions or standard scopes) to emit `email` and `email_verified` claims (or namespaced `https://camply/email` and `https://camply/email_verified`). If omitted from access tokens, the backend automatically calls Auth0's `GET /userinfo` endpoint with the bearer token to retrieve the verified email, caching the result in memory for 10 minutes. Only verified emails are trusted for provisioning and synchronization. Setting `CAMPLY_ADMIN_EMAIL` to a non-default email address automatically grants administrator and invited status when a matching verified Auth0 account signs in.

Account deletion works in Auth0 mode with or without Auth0 Machine-to-Machine credentials. Without them, deleting an account in Profile or the Admin UI deletes all Camply data, ends the user's session, and rejects older Auth0 access tokens for 24 hours. The user's Auth0 login stays active in Auth0. If they sign in again, Auth0 issues a fresh token and Camply creates a new empty account. On invite-only instances, that new account must be invited again unless its email matches `CAMPLY_ADMIN_EMAIL`. Camply tells users and admins that the Auth0 login stays active.

To delete the Auth0 login at the same time, create an Auth0 Machine-to-Machine application authorized for the Auth0 Management API with the `delete:users` scope, and set both `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID` and `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET`. When you use an Auth0 custom domain, also set `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE` to your canonical tenant Management API identifier, `https://<tenant>.auth0.com/api/v2/`. With these credentials set, Camply calls Auth0 to delete the user first. If Auth0 rejects the request, Camply returns an error and leaves all local Camply data intact.

### Cloudflare Pages frontend

`src/frontend/wrangler.jsonc` defines Pages project `camply`, which serves `camply-81r.pages.dev`, compatibility date `2024-11-11`, and output `dist` relative to that configuration. Functions remain at `src/frontend/functions/api/[[path]].ts`. Root `task frontend:pages:check` validates an isolated local build/Function without credentials, and `task frontend:pages:dev` serves the built UI through Wrangler with `--cwd src/frontend`. The Vite development server retains its own `/api` proxy.

The production and branch-preview bundles include documentation at `/docs/`, linked from the app footer on the same Pages origin. The frontend build runs VitePress directly via Node. The deployed Pages runtime needs neither Python nor documentation generators. The local Pages check verifies the docs index, nested page, search index, asset routing, and documentation 404s alongside the API Function.

The main Pages site and PR previews set `CAMPLY_API_ORIGIN` to `https://camply.juftin.dev` and use the Camply Dev session login and database.

GitHub Actions builds the frontend and uploads it using Wrangler from `src/frontend` so the deploy includes the Pages Function. The build uses `/` for assets and `/api` for browser requests. The build copies `src/frontend/public/_routes.json` into output to invoke the Function only for `/api` and `/api/*`. The checked-in compatibility date supports standard Fetch `cache: "no-store"`. [Cloudflare compatibility change](https://developers.cloudflare.com/changelog/post/2024-11-11-cache-no-store/)

#### Switch the existing project to GitHub Actions

1. Confirm the `camply` project's production branch is `main`. Review `src/frontend/wrangler.jsonc` against the existing production and preview runtime settings. Wrangler uses the committed configuration for `CAMPLY_API_ORIGIN`, which must be the HTTPS backend origin without `/api`. Keep protected runtime bindings in Cloudflare. [Pages Functions configuration](https://developers.cloudflare.com/pages/functions/wrangler-configuration/)
2. In the GitHub repository's **Settings → Secrets and variables → Actions**, add the secret `CLOUDFLARE_API_TOKEN` with **Account → Cloudflare Pages → Edit** access to the project's account. Add `CLOUDFLARE_ACCOUNT_ID` as a repository variable to enable publishing. [Cloudflare deployment credentials](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/#get-credentials-from-cloudflare)
3. Verify the preview links in a same-repository PR's dedicated Cloudflare Pages comment and a production deploy from a successful `main` run. Then go to the Pages project's **Settings → Build → Branch control**, turn off automatic production deployments, and set automatic preview deployments to **None**. Update any branch protection rule that still requires the Cloudflare Git integration check to use GitHub Actions CI. [Cloudflare branch controls](https://developers.cloudflare.com/pages/configuration/branch-build-controls/)

Redeploy after changing these settings. The browser sends all API traffic to the Pages frontend host; the Function forwards it to the backend and relays both session cookies unchanged. The session cookie remains `HttpOnly`, `Secure`, and `SameSite=Strict`, and the readable CSRF cookie belongs to the frontend host. The backend must still trust the frontend origin through `CAMPLY_CORS_ORIGINS` or `CAMPLY_CORS_ORIGIN_REGEX`, since the proxy preserves `Origin` for password-login validation. API responses are not cached; missing/invalid proxy configuration returns 503, and an unreachable backend returns 502.

The default backend regex trusts `https://camply-81r.pages.dev` and its HTTPS deployment-hash and branch-alias origins, such as `https://da37cb45.camply-81r.pages.dev`. It does not trust other Pages projects, HTTP Pages origins, or nested subdomains. If the backend overrides `CAMPLY_CORS_ORIGIN_REGEX`, include the project-scoped pattern `https://(?:[a-z0-9-]+\.)?camply-81r\.pages\.dev` in the override or remove the override to use the default. Self-hosted deployments using another Pages project must explicitly configure their own trusted origins. Restart/redeploy the backend after changing this policy; a login response of `403 Untrusted login origin` indicates the frontend origin is not trusted.

See the [Pages Functions setup](https://developers.cloudflare.com/pages/functions/get-started/) and [environment variable documentation](https://developers.cloudflare.com/pages/functions/bindings/#environment-variables).

### Optional invite-only access

Set `CAMPLY_INVITE_ONLY=true` to require `is_invited=true` for all scan operations. It defaults to `false`: authenticated users may manage their scans without invitations. Public browsing and authenticated profile access remain available in either case. The shared admin for `none` and `session` is invited when created.

The Python model and API use `is_invited`; its existing database column remains `is_early_access_user` to preserve stored grants without a migration. Uninvited users can submit access requests through `/api/request-access`, which administrators approve or reject via `/api/admin/access-requests`.

---

## Notifications

### Pushover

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

### Apprise (legacy/future)

| Variable       | Description                                      |
| -------------- | ------------------------------------------------ |
| `APPRISE_URLS` | Comma-separated list of Apprise-compatible URLs. |

---

## Monitoring and observability

### Native Admin UI monitoring (VictoriaMetrics / Prometheus-backed)

The Admin UI provides native monitoring dashboards for usage trends, API latency/errors, worker throughput/outcomes, and provider performance, querying an internal VictoriaMetrics or Prometheus instance via FastAPI proxy (`GET /api/admin/trends`).

Booking Providers shows classified scan and catalog failures for the selected
time window, including retry attempts. Operations shows the reason for individual
attempts in both distributed and standalone mode. Both views use Camply's own
telemetry and work with Sentry disabled.

| Variable                         | Description                                                                                                                                                         | Default                 |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------- |
| `CAMPLY_PROMETHEUS_URL`          | VictoriaMetrics or Prometheus server base URL                                                                                                                       | `http://localhost:9090` |
| `CAMPLY_PROMETHEUS_EXTRA_FILTER` | Optional PromQL label matcher (e.g. `{namespace="camply"}`) injected into Trends queries to isolate environments on a shared VictoriaMetrics or Prometheus instance | `None`                  |

### Sentry

| Variable                           | Description                                   | Default |
| ---------------------------------- | --------------------------------------------- | ------- |
| `CAMPLY_SENTRY_DSN`                | Sentry DSN for error tracking (optional)      | `None`  |
| `CAMPLY_SENTRY_TRACES_SAMPLE_RATE` | Percentage of traces to capture (`0.0`–`1.0`) | `0.0`   |

When a DSN is configured, failed availability checks and catalog syncs can report
booking-provider Issues after the job's retry budget is exhausted. Filter Issues
by `provider_id`, `provider_operation`, or `provider_failure`. HTTP response
errors also carry an `http.status_code` tag. Rate limits, circuit-breaker skips,
and recovered retries stay in operational telemetry.

Issue capture works with the default trace sample rate. Set a positive sample rate
to investigate sampled outbound HTTP spans in Trace Explorer by hostname and
status. Backend and worker spans and HTTP breadcrumbs retain the destination
origin and omit raw paths, query strings, and fragments. Downstream requests
carry no Sentry HTTP trace headers.

---

## Docker and infrastructure

These variables configure the Docker Compose files (root `docker-compose.yaml` for local builds, and the GHCR-pulling flavors under `deploy/compose/`: `docker-compose.yaml`, `docker-compose.standalone.yaml`, and `docker-compose.production.yaml`).

| Variable               | Description                                                       | Default                                                                          |
| ---------------------- | ----------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `CAMPLY_VERSION`       | Shared camply Docker image tag                                    | `local` (root build) / `v2` (`deploy/compose/`)                                  |
| `POSTGRES_USER`        | PostgreSQL username                                               | `camply`                                                                         |
| `POSTGRES_PASSWORD`    | PostgreSQL password                                               | `camply` (local & quick start) / **required** (`docker-compose.production.yaml`) |
| `POSTGRES_DB`          | PostgreSQL database name                                          | `camply`                                                                         |
| `FRONTEND_BIND`        | Host bind address for frontend (`docker-compose.production.yaml`) | `127.0.0.1`                                                                      |
| `FRONTEND_PORT`        | Host port for frontend Nginx proxy                                | `80` (local & quick start) / `8080` (`docker-compose.production.yaml`)           |
| `CAMPLY_BIND`          | Host bind address (`docker-compose.standalone.yaml`)              | `127.0.0.1`                                                                      |
| `CAMPLY_PORT`          | Host port (`docker-compose.standalone.yaml`)                      | `8000`                                                                           |
| `PROMETHEUS_RETENTION` | Prometheus TSDB retention (`deploy/compose/` distributed stacks)  | `30d`                                                                            |

## Optional Contribute Page (Public Frontend Build Setting)

Ethos (`/ethos`) and FAQ (`/faq`) are available in every build. Set `VITE_ENABLE_COMMUNITY_PAGES=true` in the frontend build environment to enable Contribute (`/contribute`), its desktop and mobile navigation links, and the link in the FAQ answer about contributing. Only the exact value `true` enables Contribute. Direct visits to `/contribute` on builds where it is disabled redirect to the homepage.

For local development, run `VITE_ENABLE_COMMUNITY_PAGES=true task frontend:dev`. For static hosting (including Cloudflare Pages), set the variable in the build environment and rebuild. Docker accepts the same build argument, and Compose forwards it with a default of `false`. A root backend `.env` is not automatically a Vite environment file. The visual snapshot runner enables Contribute for coverage, and application tests cover both settings.

## Maps (Public Frontend Build Settings)

All maps use MapLibre GL JS and default to [OpenFreeMap](https://openfreemap.org/) vector tiles (`https://tiles.openfreemap.org/styles/liberty`) with zero API keys, accounts, or proxy infrastructure required. These public Vite values are embedded in the frontend bundle at build time only (there is no runtime map configuration endpoint); never put secrets in them. Set them in the frontend build environment (or Docker/Compose build arguments) and rebuild after a change. A root backend `.env` is not automatically a Vite environment file.

| Variable                    | Default                                        | Meaning                                                                                                                                  |
| --------------------------- | ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `VITE_MAP_STYLE_URL`        | `https://tiles.openfreemap.org/styles/liberty` | MapLibre vector style document URL; HTTPS or same-origin root-relative path (used when `VITE_MAP_TILE_URL` is unset or empty)            |
| `VITE_MAP_TILE_URL`         | _(unset)_                                      | Optional override for 256px raster XYZ tiles in EPSG:3857 (`{z}/{x}/{y}`); HTTPS or same-origin root-relative path; **takes precedence** |
| `VITE_MAP_ATTRIBUTION_TEXT` | _(unset)_                                      | Required plain-text source credit when `VITE_MAP_TILE_URL` is set; ignored in vector style mode                                          |
| `VITE_MAP_ATTRIBUTION_URL`  | _(unset)_                                      | Required HTTPS source attribution/license page when `VITE_MAP_TILE_URL` is set; ignored in vector style mode                             |
| `VITE_MAP_MAX_NATIVE_ZOOM`  | `19`                                           | Integer 0–19 used only when `VITE_MAP_TILE_URL` is set; tiles may be overzoomed up to map zoom 19                                        |

Precedence is deterministic: setting a non-empty `VITE_MAP_TILE_URL` selects custom raster XYZ mode (requiring `VITE_MAP_ATTRIBUTION_TEXT` and `VITE_MAP_ATTRIBUTION_URL`) and takes precedence over `VITE_MAP_STYLE_URL`. When `VITE_MAP_TILE_URL` is unset or empty, `VITE_MAP_STYLE_URL` selects a custom vector style (such as another OpenFreeMap style like `https://tiles.openfreemap.org/styles/bright` or `https://tiles.openfreemap.org/styles/dark`, or a self-hosted style like `/styles/liberty.json`), or falls back to OpenFreeMap's `liberty` style. Empty or whitespace-only values are treated as unset, and raster-only companion settings (such as a default `VITE_MAP_MAX_NATIVE_ZOOM=19`) do not activate raster mode on their own. Invalid URLs (plain HTTP, protocol-relative `//...`, `javascript:`, or embedded credentials) or missing raster attribution produce a recoverable map error while list search stays available. Docker builds and Hatchling wheel/sdist packaging forward all five settings; root Compose forwards their process/environment settings.

Open-source map software (MIT) and openly licensed OpenStreetMap/OpenMapTiles data (ODbL / CC-BY 4.0) are separate from hosted tile capacity and availability. OpenFreeMap's public service (`tiles.openfreemap.org`) permits public and commercial web use at zero hosting cost, but is community-operated and provided as-is without a contractual SLA. Camply replaces the default on-map attribution banner with a compact information button in the map corner that reveals only the minimum required attribution (`© OpenMapTiles · © OpenStreetMap` for OpenFreeMap, or the source-declared / configured credit for custom styles and raster tiles) on click. For strict SLA, custom cartography, or air-gapped deployments, override `VITE_MAP_STYLE_URL` or `VITE_MAP_TILE_URL` with a commercial provider or a self-hosted vector/PMTiles server (such as Protomaps or Martin). Map requests do not use the authenticated API client, attach authorization/CSRF headers, or submit scan settings, and send an origin-only referrer while preserving browser HTTP caching. External style and tile hosts still observe client IP addresses and requested tile coordinates; self-hosting avoids that external dependency. Device location is not requested.

MapLibre GL JS requires WebGL 2. If the browser cannot create a graphics context or a remote style document fails to load, the map shows a local error with **Retry map** while list search remains usable; transient tile errors on any basemap source show a non-blocking warning with **Retry tiles**. The renderer worker is bundled as a same-origin Vite asset, including under a repository subpath. Cross-origin style and tile sources must permit CORS for the frontend origin (OpenFreeMap does by default); self-hosted sources on the same origin need no CORS configuration. If you enforce a Content Security Policy, permit `worker-src 'self' blob:` for the bundled worker and allow the configured style/tile origin (default `https://tiles.openfreemap.org`) in `connect-src` and `img-src`.

## ntfy notifications

Set the application’s default ntfy server with these environment variables on both the API and notification workers (or the standalone process):

```dotenv
CAMPLY_NTFY_SUBSCRIPTION_URL=https://push.example.com
CAMPLY_NTFY_PUBLISH_URL=http://ntfy:80
```

`CAMPLY_NTFY_SUBSCRIPTION_URL` defaults to `https://ntfy.sh`. `CAMPLY_NTFY_PUBLISH_URL` is optional: when unset or empty, Camply publishes to the subscription URL. HTTP(S) URLs and path prefixes are supported. Both addresses must reach the same ntfy service and topic. Compose forwards both settings to the API and worker; Helm deployments can set them through the shared `env` values.

Only the public subscription URL is exposed to users. The default publish URL stays server-side and is never included in profile responses. For example, Camply can publish internally to `http://ntfy:80` while users subscribe to `https://push.example.com/camply-1234567`.

In **Profile**, users select **Pushover** or **ntfy**. Each user gets an editable topic defaulting to `camply-` plus the first seven characters of their user ID. If that topic is already taken during account creation, Camply adds a random suffix without changing the user ID or existing topics. The ntfy server dropdown offers the configured application server (when subscription or publishing defaults are customized), `ntfy.sh`, or **Enter your own server**. The URL input appears only for the last option. Selecting the configured server follows current deployment defaults; selecting ntfy.sh or entering a URL stores an explicit per-user server used for both publishing and subscribing. Profile shows the server and editable topic separately, each with a copy button for its current value, including unsaved edits. Use those two values to subscribe in the ntfy app. The server copy action always uses the public subscription address. Empty values cannot be copied, and clipboard failures allow retry or manual copying. Provider fields switch immediately with the selection and save together. Topics can be edited using 1–64 letters, digits, underscores or hyphens; topics already claimed by another account are rejected. After changing a topic, subscribe to the new topic before sending a test. The follow-up migration converts previously generated `camply-…` topics to `camply-` plus user-ID prefixes when unclaimed, retaining custom topics and existing topics where the prefix is taken.

An optional per-user ntfy access token supplies publish permission for protected servers. Changing servers in Profile clears the previous token; enter a token for the newly selected server if required. Partial API saves and test drafts that change the publishing destination also clear inherited credentials unless a replacement token is supplied. Topics are not automatically reserved or provisioned with access controls. Keep public topics private; anyone who knows a public topic can subscribe or publish. Prefer HTTPS when sending access tokens.

ntfy requires no Pushover application token. Summary/direct mode applies to either selected provider. Standalone persists a delivery intent for the selected channel; distributed mode dispatches its corresponding Celery task. Switching providers skips pending deliveries for the previous channel. Settings and credentials are fetched again at delivery time and never embedded in queued payloads. Publishing follows the [ntfy JSON API](https://docs.ntfy.sh/publish/#publish-as-json).

### Test notification settings

Use **Send test notification** in Profile to send one message through the selected provider using the current form values, including unsaved edits. This does not save your preferences or require an active scan or worker. Subscribe to the displayed ntfy topic first to see its test message. The button shows sending, success or failure feedback and prevents repeated sends while a request is pending. Save and test confirmations apply only to their submitted settings and disappear after further edits.

Tests use the same private default publish URL/custom-server resolution as normal delivery. Pushover tests require `PUSHOVER_APP_TOKEN` on the API process as well as the worker (Compose forwards it to both). Server-only installations can send tests without Celery. Password-change requirements, account suspension, invitation restrictions and session CSRF protection still apply. A success means the provider accepted the message; upstream failures return a safe error without private endpoints or credentials. No automatic retries are made for test sends.
