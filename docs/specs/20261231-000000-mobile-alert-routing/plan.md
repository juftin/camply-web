# Implementation plan

1. Extend the distributed fan-out regression to cover a scan with Mobile App, Browser & PWA, ntfy, and Pushover enabled. Carry the selected push channel through the existing Celery task to the scoped delivery engine, preserving the browser default for queued jobs.
2. Simulate a failed native lookup with Notification settings open. Reconcile the existing registration when the document becomes visible, using the account-scoped native bridge.
3. Run the worker and frontend regression suites and check formatting, lint, and types. Reuse existing subscription and delivery paths to preserve permissions, retry behavior, and standalone outbox routing.
