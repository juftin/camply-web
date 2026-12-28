# Tasks: Abuse Prevention and Resilience

[Specification](spec.md) · [Plan](plan.md)

- [x] T001 Create Spec Kit artifacts (`spec.md`, `plan.md`, `tasks.md`) and register in `docs/specs/index.md`.
- [x] T002 Add runtime configuration fields (`BackendConfig`, `DatabaseConfig`, `NtfyConfig`) and update `pyproject.toml` Import Linter rules.
- [x] T003 Implement `src/camply/server/client_ip.py` and `src/camply/server/rate_limits.py`, and wire client IP resolution into `sessions.py` and `push_bridge.py`.
- [x] T004 Implement `src/camply/server/api_protection.py`, wire middleware/docs toggle/lifespan in `app.py`, enforce account quotas in `auth.py`, offload PBKDF2 hashing/verification, bound Prometheus labels in `_prometheus.py`, and add rejection trends in `trends.py`.
- [x] T005 Harden search token count, Explore offset cap, Valkey search cache, catalog caching, public `Cache-Control` headers, PostgreSQL `statement_timeout`/pools, and Cloudflare Pages proxy header stripping/cache passthrough.
- [x] T006 Add access-request admin alert cooldown, scan window/total/active-target caps, Web Push subscription cap, and DNS-pinned `ntfy` SSRF protection.
- [x] T007 Add `src/frontend/public/robots.txt`, `shouldRetryPublicQuery` (skipping `4xx`), and `429` feedback copy in `SearchPage`.
- [x] T008 Harden packaged Nginx config, update production Compose files, add `deploy/helm/examples/envoy-protection.yaml`, and update documentation (`ABUSE_PREVENTION.md`, `CONFIGURATION.md`, `DESIGN_API.md`, `self-hosting/configuration.md`, `PLAN.md`, `CHECKLIST.md`).
- [x] T009 Add and update automated backend and frontend tests covering IP resolution, rate limits, fallback, middleware, body caps, PBKDF2, search/cache hardening, anti-spam caps, `ntfy` SSRF, push bridge, Pages proxy, and `SearchPage`.
- [x] T010 Run `task fix`, `task check`, `task api:check`, `task test`, `task docs:check`, `task helm:test`, and `task backend:nginx:test` (if Docker is available). (`helm` and `docker` are not installed in this environment; all runnable suites passed.)
