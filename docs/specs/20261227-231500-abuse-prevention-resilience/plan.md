# Implementation Plan: Abuse Prevention and Resilience

**Feature** · `20261227-231500-abuse-prevention-resilience` | **Date** · 2026-12-27 | [Specification](spec.md)

## Summary

Implement layered abuse prevention, rate limiting, anti-spam caps, query/cache hardening, SSRF protection, and deployment guidance compatible with `Cloudflare Tunnel -> Envoy Gateway` in Kubernetes, Cloudflare Pages previews/dev, native Capacitor apps, the hosted push bridge, and self-hosted Docker Compose or standalone deployments.

## Architecture and Topology

```mermaid
flowchart LR
    U[Browsers & Mobile Apps] --> CF[Cloudflare Tunnel + WAF + Cache]
    CF --> EG[Envoy Gateway: Policies + Local RL]
    EG --> FE[Frontend / Static / Nginx]
    EG --> API[FastAPI: ApiProtectionMiddleware]
    API --> VK_RL[Valkey: Rate Limits & Cooldowns]
    API --> VK_CACHE[Valkey: Search & Catalog Cache]
    API --> PG[PostgreSQL: statement_timeout + Pools]
```

- **Edge layer**: Cloudflare terminates external traffic through Cloudflare Tunnel and applies WAF, rate limiting, and public catalog edge caching. Envoy Gateway adds L7 traffic policies, body caps, timeouts, circuit breaking, and trusted client IP extraction.
- **API boundary layer**: `PrometheusMiddleware` wraps `CORSMiddleware`, which wraps `ApiProtectionMiddleware`, which wraps `GZipMiddleware` and FastAPI routers. That ensures `429`/`413` responses are counted in Prometheus and include proper CORS headers while `OPTIONS` preflight skips quotas.
- **State isolation**: `CAMPLY_RATE_LIMIT_VALKEY_URL` and `CAMPLY_CACHE_VALKEY_URL` optionally separate ephemeral `volatile-lfu` search cache traffic from persistent `noeviction` broker, lock, push-bridge, and rate-limit state; both fall back to `CAMPLY_VALKEY_URL`.
- **Optional dependencies**: Only `src/camply/server/rate_limits.py` imports `redis` (allowlisted in `pyproject.toml`), preserving base and server-only installs without the `distributed` extra.
- **Graceful degradation**: `ValkeyRateLimits` catches connection/command/timeout errors, backs off for 30 seconds, increments `camply_api_rate_limit_fallbacks_total`, and delegates to a bounded LRU `MemoryRateLimits` instance at halved limits.

## Implementation Phases

1. **Configuration and import boundaries**: Extend `BackendConfig`, `DatabaseConfig`, `NtfyConfig`, and `pyproject.toml` Import Linter rules.
2. **Client IP and rate limiting**: Add `client_ip.py` and `rate_limits.py`; wire `resolve_client_ip` into `sessions.py` and `push_bridge.py`.
3. **API protection, PBKDF2 offloading, and metrics**: Add `api_protection.py`, wire middleware and docs toggle in `app.py`, enforce account quotas in `auth.py`, offload PBKDF2 via `asyncio.to_thread`, bound route labels in `_prometheus.py`, and add API rate-limit rejection diagnostics in `trends.py`.
4. **Search, cache, and database hardening**: Cap search tokens at 8, cap Explore offset at 50,000, add coordinate quantization, 30-minute TTL, page/payload write skips, catalog caching, public `Cache-Control` headers, and Pages proxy forwarding-header stripping + public cache passthrough.
5. **Anti-spam caps and SSRF blocking**: Add access-request alert cooldown, scan window/total/active-target caps, Web Push subscription cap, and `ntfy` DNS-pinned IP validation with operator `publish_url` exemption.
6. **Frontend, Nginx, Compose, Helm, and docs**: Add `robots.txt`, non-retry `shouldRetryPublicQuery` for `4xx`, `429` messaging on `SearchPage`, hardened Nginx templates, production Compose passthrough, `deploy/helm/examples/envoy-protection.yaml`, and operator guides (`ABUSE_PREVENTION.md`, `CONFIGURATION.md`, `DESIGN_API.md`, `self-hosting/configuration.md`).
7. **Verification**: Add focused backend/frontend tests and pass `task fix`, `task check`, `task api:check`, `task test`, `task docs:check`, `task helm:test`, and `task backend:nginx:test` (if Docker is available).

## Rollout Strategy

1. Deploy the application image with `CAMPLY_TRUSTED_PROXY_MODE=direct` (safe default) or `cloudflare` when Envoy/Cloudflare forwards `CF-Connecting-IP` from trusted cluster CIDRs.
2. Verify `camply_api_rate_limit_rejections_total` and `camply_api_rate_limit_fallbacks_total` in Admin Metrics.
3. Apply Envoy Gateway `ClientTrafficPolicy` / `BackendTrafficPolicy` from `deploy/helm/examples/envoy-protection.yaml` and Cloudflare Tunnel WAF/rate-limit/cache rules.
4. Separate ephemeral search-cache Valkey from persistent broker/rate-limit/push-bridge Valkey when traffic warrants.
5. Close superseded draft PR #383 once this branch merges.
