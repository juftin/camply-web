# Implementation plan

## Technical context

Camply uses the optional Sentry Python SDK, the HTTPX2 client, and a shared async engine for Celery and standalone runtime jobs. Admin provider health uses Prometheus metrics and task history.

## Constitution check

Keep Sentry imports in the server and Celery bootstraps, keep provider and worker logic SDK-independent, preserve retries and database outcomes, and verify using Taskfile checks and synthetic tests.

## Design

1. Attach bounded failure metadata to recognized exceptions at the shared provider invocation boundary. Keep the original exception and retry behavior.
2. Reuse Sentry's Celery capture for terminal failures. In standalone mode, inject the capture function and call it at the final scanner attempt or failed catalog job.
3. Rebuild provider Issue payloads from allowlisted data and sanitize automatic outbound HTTP spans and breadcrumbs. Keep push error filtering and trace sampling defaults.
4. Document operations and test both runtimes, including payloads produced by the installed SDK. Admin API and UI work is outside this change.
