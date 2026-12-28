# Abuse Prevention and Resilience

Camply uses layered protections across the edge, reverse proxy, FastAPI boundary, Valkey, PostgreSQL, and outbound notification senders so the service stays responsive under scraping, spam, and traffic spikes without requiring CAPTCHA or blocking legitimate mobile apps.

## Production topology

The hosted `camply.rocks` deployment routes through Cloudflare Tunnel into Envoy Gateway in Kubernetes. Native mobile apps and external self-hosted Camply instances (for the hosted push bridge) connect directly to the HTTPS origin. Cloudflare Pages serves preview and development builds.

1. **Cloudflare Tunnel and WAF**: Keep the origin unreachable outside the tunnel. Enable Cloudflare Managed Rules and Bot Fight Mode on the zone.
2. **Cloudflare Rate Limiting Rules**: Rate-limit `POST /api/request-access`, `POST /api/login*`, `POST /api/push/v1/register`, and high-rate anonymous `/api/search*` bursts by client IP. Exempt `/api/push/v1/push/*` from browser bot challenges because self-hosted servers call it server-to-server with VAPID signatures.
3. **Cloudflare Edge Caching**: Cache anonymous `GET`/`HEAD` responses on `/api/search*`, `/api/campground/*`, `/api/rec-area/*`, `/api/providers`, and `/api/offerings*`, which return `Cache-Control: public, max-age=60, s-maxage=300, stale-while-revalidate=600`. Leave auth, private, and mutation routes uncached.
4. **Envoy Gateway policies**: Apply `BackendTrafficPolicy` for timeouts, circuit breakers, and aggregate `:path`-based local ceilings, and apply `ClientTrafficPolicy` separately on the `Gateway` in its namespace (see `deploy/helm/examples/envoy-protection.yaml` in the repository). Per-client-IP limits remain enforced by Cloudflare and Camply's Valkey-backed FastAPI middleware unless Envoy global rate limiting is deployed.
5. **FastAPI protection layer**: Runs behind CORS so `429` and `413` responses include CORS headers while `OPTIONS` preflight requests skip quotas.

## Trusted client IP resolution

Set `CAMPLY_TRUSTED_PROXY_MODE` explicitly to match your ingress:

| Mode               | Behavior                                                                                                                                                   |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `direct` (default) | Uses `request.client.host` and ignores forwarding headers.                                                                                                 |
| `cloudflare`       | Trusts a single valid `CF-Connecting-IP` (falling back to rightmost untrusted `X-Forwarded-For`) only when the peer IP is in `CAMPLY_TRUSTED_PROXY_CIDRS`. |
| `forwarded`        | Walks `X-Forwarded-For` right-to-left skipping `CAMPLY_TRUSTED_PROXY_CIDRS` and returns the first untrusted IP.                                            |

IPv4-mapped IPv6 addresses normalize to IPv4, and IPv6 addresses group by `/64` prefix for rate-limit buckets. The same resolver feeds API quotas, password-session IP logs, and push-bridge registration limits.

## API rate limits and fallback

In distributed deployments, `ValkeyRateLimits` enforces atomic fixed-window Lua counters in Valkey (`camply:api-quota:<scope>:<sha256>`). If Valkey is unreachable or times out, Camply backs off for 30 seconds, increments `camply_api_rate_limit_fallbacks_total`, and falls back to bounded LRU in-memory limits at half the configured per-worker threshold so the API remains online.

| Scope               | Identity         | Default limit | Routes                                                                                                    |
| ------------------- | ---------------- | ------------- | --------------------------------------------------------------------------------------------------------- |
| `discovery`         | Client IP        | 240 / min     | `GET`/`HEAD` on `/api/search*`, `/api/campground*`, `/api/rec-area*`, `/api/provider*`, `/api/offerings*` |
| `general`           | Client IP        | 240 / min     | Other public `/api/*` requests                                                                            |
| `pre-auth`          | Client IP        | 240 / min     | Private routes before auth verification                                                                   |
| `login`             | Client IP        | 10 / 5 min    | `POST /api/login`, `/api/login/native-code`, `/api/login/exchange`                                        |
| `request-access`    | Client IP        | 5 / hour      | `POST /api/request-access`                                                                                |
| `write`             | Verified account | 30 / min      | Authenticated mutations                                                                                   |
| `message-create`    | Verified account | 5 / hour      | `POST /api/me/messages`                                                                                   |
| `message-reply`     | Verified account | 20 / hour     | `POST /api/me/messages/{id}/replies`                                                                      |
| `test-notification` | Verified account | 20 / 10 min   | `POST /api/me/notifications/test`                                                                         |
| `account-delete`    | Verified account | 3 / hour      | `POST /api/me/delete`                                                                                     |
| `password-change`   | Verified account | 5 / 15 min    | `POST /api/change-password`                                                                               |
| `provider-sync`     | Verified admin   | 3 / 10 min    | `POST /api/admin/operations/sync-providers`                                                               |

Exact `GET`/`HEAD` `/api/ping` and `/api/health`, `OPTIONS` preflight, and `/api/push/v1/*` (which has its own attestation, VAPID, body caps, and Valkey quotas) bypass this middleware.

## Valkey isolation

Run ephemeral search and catalog caching on a separate Valkey instance (`volatile-lfu`) when scaling by setting `CAMPLY_CACHE_VALKEY_URL`. Keep Celery queues, distributed locks, push-bridge subscriptions, and rate-limit counters (`CAMPLY_RATE_LIMIT_VALKEY_URL` or `CAMPLY_VALKEY_URL`) on a persistent `noeviction` instance so cache pressure cannot evict active subscriptions or counters.

Search caching uses a 30-minute TTL, normalizes query text, rounds geographic coordinates to three decimals, skips caching Explore pages beyond 5 and `/api/offerings` offsets beyond 150, and skips payloads larger than 256 KiB.

## Resource caps, query bounds, and SSRF

- **Body size limit**: `CAMPLY_API_MAX_BODY_BYTES` defaults to `131072` (128 KiB) for declared and streamed request bodies (`413`).
- **Search bounds**: Queries cap parsed tokens at 8 and Explore and `/api/offerings` offsets at `50,000` (`422`).
- **Database safety**: PostgreSQL enforces `CAMPLY_DB_STATEMENT_TIMEOUT_MS` (`10000` ms) on API connections and bounded pool settings (`CAMPLY_DB_POOL_SIZE`, `CAMPLY_DB_MAX_OVERFLOW`, `CAMPLY_DB_POOL_TIMEOUT`). Alembic migrations disable `statement_timeout` (`statement_timeout_ms=0`) so DDL index builds are not interrupted, and Compose defaults workers to `CAMPLY_WORKER_DB_STATEMENT_TIMEOUT_MS=0`.
- **Account caps (non-admin)**: 5 active scans, 25 total saved scans, 365-day max scan window, 100 unique active targets across active scans, and 15 Web Push subscriptions.
- **Access-request alert cooldown**: `CAMPLY_ACCESS_REQUEST_ALERT_COOLDOWN_SECONDS` (default `300`) suppresses repeated admin push alerts while still persisting submitted requests.
- **Custom ntfy SSRF protection**: User-supplied `ntfy_server_url` destinations resolve via DNS and pin vetted public IPs, rejecting loopback, private, link-local/metadata, multicast, reserved (including NAT64 `64:ff9b::/96`), and site-local addresses unless listed in `CAMPLY_NTFY_ALLOWED_PRIVATE_NETWORKS`. Literal disallowed IPs are also rejected when saved via `PATCH /api/me`. Operator-configured `CAMPLY_NTFY_PUBLISH_URL` remains allowed for private internal ntfy deployments, and local CLI `ntfy` alerts explicitly permit private/loopback servers while server and worker delivery paths enforce DNS-pinned SSRF blocking by default.
- **API docs exposure**: `/api/docs` and `/api/openapi.json` follow `CAMPLY_DEBUG` unless overridden by `CAMPLY_EXPOSE_API_DOCS`.

## Self-hosted Nginx defaults

The packaged Nginx configuration disables `server_tokens`, caps bodies at `256k`, enforces short read/header/send timeouts, restores visitor IPs from private/loopback proxies (`set_real_ip_from` + `real_ip_recursive on`), and applies `limit_req` (`10r/s`, burst `40`) and `limit_conn` (`40`) to `/api/` while exempting `OPTIONS` preflights, `/api/push/v1/`, `/api/ping`, and `/api/health`. See [Configuration](CONFIGURATION.md) for every environment variable.
