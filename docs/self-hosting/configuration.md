# Configuration

camply reads settings from environment variables. Export them in your shell or pass an `.env` file to `uvx`:

```bash
uvx --env-file .env --from "camply-web[server] @ git+https://github.com/juftin/camply-web" camply serve
```

Docker Compose reads `.env` automatically. Start from `deploy/compose/production.env.example` for production Compose or `docs/examples/.env.example` for local development. For every variable and default, see [Environment Variables](../operations/CONFIGURATION.md).

## Authentication

Choose `CAMPLY_AUTH_MODE` before sharing your instance:

| Mode      | Behavior                                                                                         |
| --------- | ------------------------------------------------------------------------------------------------ |
| `none`    | Default. Signs every visitor in as a shared administrator. Use only on a private local instance. |
| `session` | In-app username/password login using signed session cookies.                                     |
| `auth0`   | Multi-user login via your Auth0 tenant, with optional `CAMPLY_INVITE_ONLY=true`.                 |

For `session` login, set credentials and a signing secret of at least 32 characters:

```dotenv
CAMPLY_AUTH_MODE=session
CAMPLY_LOGIN_USERNAME=your-username
CAMPLY_LOGIN_PASSWORD=replace-with-your-password
CAMPLY_SESSION_SECRET=replace-with-a-random-secret-at-least-32-characters
```

Over plain HTTP (not behind HTTPS), set `CAMPLY_SESSION_COOKIE_SECURE=false` and add your exact frontend origin to `CAMPLY_CORS_ORIGINS` (for example `'["http://127.0.0.1:8000"]'` in standalone mode). Keep secure cookies enabled behind HTTPS.

Common auth options:

- **`CAMPLY_ADMIN_EMAIL`:** Shared account identity for `none` and `session` modes (default `admin@camply.local`). In `auth0` mode, a non-default matching verified email automatically grants administrator and invited status.
- **`CAMPLY_INVITE_ONLY=true`:** Requires invitation approval before signed-in users can create or manage scans.
- **Auth0 settings:** Set `CAMPLY_AUTH0_DOMAIN`, `CAMPLY_AUTH0_AUDIENCE`, and `CAMPLY_AUTH0_CLIENT_ID`, and allow your frontend origin in Auth0's callback, logout, and web-origin URLs.
- **Auth0 account deletion (optional):** Set `CAMPLY_AUTH0_MANAGEMENT_CLIENT_ID` and `CAMPLY_AUTH0_MANAGEMENT_CLIENT_SECRET` (plus `CAMPLY_AUTH0_MANAGEMENT_AUDIENCE` when using a custom domain) to delete users' Auth0 logins when they delete their Camply account.

## Notifications

Users choose **Browser notifications** (Web Push), **Pushover**, or **ntfy** in **Profile**.

- **Browser / PWA notifications (Web Push):** Zero configuration required. Camply auto-generates an ECDSA P-256 VAPID keypair and stores it in the database. Requires HTTPS (or `localhost`); on iPhone and iPad, users must add Camply to their Home Screen first. Optionally set `CAMPLY_VAPID_PUBLIC_KEY`, `CAMPLY_VAPID_PRIVATE_KEY`, and `CAMPLY_VAPID_SUBJECT` to manage keys explicitly.
- **Pushover:** Users can supply a personal application token in Notifications. To offer a shared token as an option, set `PUSHOVER_APP_TOKEN` on both the API and worker, or on the standalone process. Both options require the user’s Pushover User Key.
- **ntfy:** Optionally override the public server and internal publish address below.

| Variable                       | Purpose                                                                                | Default                                                                                                                                      |
| ------------------------------ | -------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `PUSHOVER_APP_TOKEN`           | Pushover application token (API and worker)                                            | Unset                                                                                                                                        |
| `CAMPLY_NTFY_SUBSCRIPTION_URL` | Public ntfy server shown to users                                                      | `https://ntfy.sh`                                                                                                                            |
| `CAMPLY_NTFY_PUBLISH_URL`      | Optional private server URL used only when publishing alerts                           | Uses `CAMPLY_NTFY_SUBSCRIPTION_URL`                                                                                                          |
| `CAMPLY_NOTIFICATION_MODE`     | `summary` (one alert per scan with results link) or `direct` (one alert per site link) | `summary`                                                                                                                                    |
| `CAMPLY_APP_URL`               | Public frontend base URL used in summary alert links                                   | Standalone: listener URL; `docker-compose.yaml`: `http://localhost`; `standalone.yaml`: `http://localhost:8000`; `production.yaml`: required |

Always set `CAMPLY_APP_URL` to an address your phone or browser can open (such as `https://camply.example.com`).

## Storage, polling, and limits

| Variable                           | Purpose                                                                  | Default                                        |
| ---------------------------------- | ------------------------------------------------------------------------ | ---------------------------------------------- |
| `CAMPLY_DB_HOST`                   | Absolute SQLite file path (standalone) or database hostname (PostgreSQL) | `~/.local/share/camply/camply.db` (standalone) |
| `CAMPLY_HEARTBEAT_INTERVAL`        | Seconds between scheduler discovery heartbeats                           | `300`                                          |
| `CAMPLY_TARGET_COOLDOWN`           | Minimum seconds before re-checking the same campground target            | `55`                                           |
| `CAMPLY_MAX_ACTIVE_SCANS_PER_USER` | Maximum active scans per non-admin user (admins are unlimited)           | `5`                                            |
| `CAMPLY_MAX_TOTAL_SCANS_PER_USER`  | Maximum total saved scans per non-admin user                             | `25`                                           |
| `CAMPLY_TRUSTED_PROXY_MODE`        | Visitor IP header mode (`direct`, `cloudflare`, or `forwarded`)          | `direct`                                       |
| `CAMPLY_API_RATE_LIMIT_ENABLED`    | Enable API IP and account rate limiting                                  | `true`                                         |

For Sentry (`CAMPLY_SENTRY_DSN` and `CAMPLY_FRONTEND_SENTRY_DSN`), provider rate limiting, abuse prevention controls, custom map tiles, and health-probe overrides, see [Environment Variables](../operations/CONFIGURATION.md) and [Abuse Prevention](../operations/ABUSE_PREVENTION.md).
