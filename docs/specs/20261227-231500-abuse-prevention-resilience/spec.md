# Feature Specification: Abuse Prevention and Resilience

**Feature** · `20261227-231500-abuse-prevention-resilience`

**Created** · 2026-12-27

**Supersedes** · Draft PR #383 (`docs/specs/034-api-abuse-prevention/`)

## Background and Topology

Production `camply.rocks` routes through **Cloudflare Tunnel -> Envoy Gateway** in Kubernetes, with Cloudflare Pages serving preview/dev deployments (`camply-81r.pages.dev` proxying to `camply.juftin.dev`). Native Capacitor mobile apps and external self-hosted Camply instances (for the hosted push bridge) connect directly to the HTTPS origin. Self-hosted users run Docker Compose behind Nginx or standalone SQLite.

Unlike draft PR #383, this design does not mandate a Cloudflare Pages gateway secret or block mobile/server-to-server clients. It also avoids Turnstile/CAPTCHA gates and degrades gracefully to stricter per-worker in-memory limits during Valkey outages so legitimate campers stay online.

## User Scenarios and Requirements

### 1. Trusted client identity across proxy topologies

- **FR-001** · Support `CAMPLY_TRUSTED_PROXY_MODE` (`direct`, `cloudflare`, `forwarded`) and `CAMPLY_TRUSTED_PROXY_CIDRS`.
- **FR-002** · Ignore `CF-Connecting-IP` and `X-Forwarded-For` unless the peer IP is within `CAMPLY_TRUSTED_PROXY_CIDRS` and the configured mode trusts that header.
- **FR-003** · Normalize IPv4-mapped IPv6 addresses to IPv4 and group IPv6 addresses by `/64` for rate-limit buckets.
- **FR-004** · Reuse the unified client IP resolver in API rate limiting, password-session records (`sessions.py`), and hosted push-bridge registration (`push_bridge.py`).

### 2. Resilient dual-backend API rate limiting

- **FR-005** · Enforce fixed-window IP and verified-account quotas under `/api` (configurable via `CAMPLY_API_RATE_LIMIT_ENABLED` and `CAMPLY_API_RATE_LIMIT_STORAGE=auto|valkey|memory`).
- **FR-006** · Use atomic Lua counters in Valkey for distributed deployments (with optional `CAMPLY_RATE_LIMIT_VALKEY_URL` override) and bounded LRU `MemoryRateLimits` for standalone or Valkey fallback (evicting least-recently-used buckets instead of raising `503`).
- **FR-007** · On Valkey failure or timeout, back off temporarily, record `camply_api_rate_limit_fallbacks_total`, and fall back to per-worker `MemoryRateLimits` at halved limits.
- **FR-008** · Return HTTP `429` with positive integer `Retry-After` and `Cache-Control: no-store`, while preserving CORS headers for browser and native WebView origins.
- **FR-009** · Exempt exact `GET`/`HEAD` `/api/ping` and `/api/health`, `OPTIONS` preflight, and `/api/push/v1/*` (which keeps its dedicated App Check/VAPID quotas and tighter body caps).

| Policy              | Identity         | Default Budget | Covered Scope                                                                                             |
| ------------------- | ---------------- | -------------- | --------------------------------------------------------------------------------------------------------- |
| `discovery`         | Client IP        | 240 / min      | `GET`/`HEAD` on `/api/search*`, `/api/campground*`, `/api/rec-area*`, `/api/provider*`, `/api/offerings*` |
| `general`           | Client IP        | 240 / min      | Other public `/api/*` requests                                                                            |
| `pre-auth`          | Client IP        | 240 / min      | Private routes before user verification                                                                   |
| `login`             | Client IP        | 10 / 5 min     | `POST /api/login`, `/api/login/native-code`, `/api/login/exchange`                                        |
| `request-access`    | Client IP        | 5 / hour       | `POST /api/request-access`                                                                                |
| `write`             | Verified account | 30 / min       | Authenticated mutations                                                                                   |
| `message-create`    | Verified account | 5 / hour       | `POST /api/me/messages`                                                                                   |
| `message-reply`     | Verified account | 20 / hour      | `POST /api/me/messages/{id}/replies`                                                                      |
| `test-notification` | Verified account | 20 / 10 min    | `POST /api/me/notifications/test`                                                                         |
| `account-delete`    | Verified account | 3 / hour       | `POST /api/me/delete`                                                                                     |
| `password-change`   | Verified account | 5 / 15 min     | `POST /api/change-password`                                                                               |
| `provider-sync`     | Verified admin   | 3 / 10 min     | `POST /api/admin/operations/sync-providers`                                                               |

### 3. Request bounds, event-loop safety, and observability

- **FR-010** · Enforce a streaming request body limit (`CAMPLY_API_MAX_BODY_BYTES`, default `131072` / 128 KiB), rejecting oversized declared and chunked payloads with HTTP `413` before parsing.
- **FR-011** · Offload PBKDF2 password hashing and verification (`hash_password_async`, `verify_password_async`) via `asyncio.to_thread` across login, password change, account deletion, and admin user management.
- **FR-012** · Bound Prometheus HTTP metrics to registered route templates, allowlisted HTTP methods (`OTHER` fallback), and `/unmatched`, and expose `camply_api_rate_limit_rejections_total{scope}`, `camply_api_body_limit_rejections_total`, and `camply_api_rate_limit_fallbacks_total`. Surface rate-limit rejections in Admin API trends.
- **FR-013** · Gate `/api/docs` and `/api/openapi.json` behind `CAMPLY_EXPOSE_API_DOCS` (defaulting to `CAMPLY_DEBUG`).

### 4. Search, Valkey cache, and database hardening

- **FR-014** · Cap tokenized search queries to 8 tokens (`MAX_SEARCH_TOKENS`) in SQLite and PostgreSQL queries and reject `/api/search/explore` and `/api/offerings` offsets above `50_000` with HTTP `422`, clamping advertised `total_pages`.
- **FR-015** · Support optional `CAMPLY_CACHE_VALKEY_URL`, lower search cache TTL to 30 minutes (`1800s`), quantize float coordinates (`lat`, `lng`, viewport bounds) to 3 decimals in cache keys, normalize `term`, skip caching `explore` pages `> 5`, `/api/offerings` offsets `> 150`, and payloads `> 256 KiB`, and cache public catalog endpoints (`/api/campground/*`, `/api/rec-area/*`, `/api/providers`, `/api/offerings`).
- **FR-016** · Emit `Cache-Control: public, max-age=60, s-maxage=300, stale-while-revalidate=600` on public read-only catalog/search routes and allow Cloudflare Pages proxy passthrough for anonymous `GET`/`HEAD` responses with public cache headers while stripping caller forwarding headers.
- **FR-017** · Add configurable PostgreSQL `statement_timeout` (`CAMPLY_DB_STATEMENT_TIMEOUT_MS=10000`) and connection pool bounds (`CAMPLY_DB_POOL_SIZE`, `CAMPLY_DB_MAX_OVERFLOW`, `CAMPLY_DB_POOL_TIMEOUT`). Cap `/monitoring-campgrounds` `query` length to 200 chars.

### 5. Anti-spam caps and SSRF protection

- **FR-018** · Coalesce/suppress admin push notifications for new access requests using `CAMPLY_ACCESS_REQUEST_ALERT_COOLDOWN_SECONDS` (default `300s`) while still persisting requests (`201`).
- **FR-019** · Enforce non-admin caps: `CAMPLY_MAX_TOTAL_SCANS_PER_USER` (`25`), `CAMPLY_MAX_SCAN_WINDOW_DAYS` (`365`, checked as date span so future test dates remain valid), `CAMPLY_MAX_ACTIVE_TARGETS_PER_USER` (`100`), and `CAMPLY_MAX_WEB_PUSH_SUBSCRIPTIONS_PER_USER` (`15`).
- **FR-020** · Protect user-supplied `ntfy_server_url` destinations with DNS resolution and IP pinning (`resolve_ntfy_addresses`) rejecting loopback, private, link-local/metadata, multicast, and site-local addresses unless matched by `CAMPLY_NTFY_ALLOWED_PRIVATE_NETWORKS` (while allowing operator-configured `CAMPLY_NTFY_PUBLISH_URL`). Local CLI `ntfy` alerts explicitly opt in to private/loopback destinations (`allow_private_destinations=True`), while server and worker delivery paths keep SSRF blocking enabled by default.

### 6. Frontend, Nginx, deployment, and docs

- **FR-021** · Stop TanStack Query retries on `4xx` responses (including `429`), show a dedicated rate-limit message in `SearchPage`, and ship `src/frontend/public/robots.txt`.
- **FR-022** · Harden packaged Nginx (`server_tokens off`, `client_max_body_size 256k`, timeouts, `limit_req`/`limit_conn` on `/api/` with `/api/ping` and `/api/health` exempt, and cache header for `/robots.txt`).
- **FR-023** · Update production Compose, provide an Envoy Gateway policy example (`deploy/helm/examples/envoy-protection.yaml`), document operations in `docs/operations/ABUSE_PREVENTION.md`, and keep `CONFIGURATION.md` in sync with all runtime config models.

## Success Criteria

- All unit, integration, docs, OpenAPI, frontend, Pages, and Helm checks pass.
- Spoofed forwarding headers from untrusted peers never alter client IP or rate-limit buckets.
- Valkey outages degrade cleanly to halved per-worker memory limits without taking the API offline.
- `MemoryRateLimits` stays bounded via LRU eviction under unbounded unique IP traffic.
- Oversized bodies (`413`), deep Explore offsets (`422`), excess tokens, internal ntfy targets (`400`), and excess scans/targets/subscriptions (`409`/`422`) are rejected before expensive work.
