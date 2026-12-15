# Implementation plan

Add an in-memory gate to the shared provider transport. Keep cooldown timestamps per concrete provider class and scope asyncio synchronization to the current loop. Load environment settings using the existing base package. Emit structured wait events and register the Prometheus observer in the worker package.

Test simultaneous requests with synthetic responses, including pacing during a new cooldown, slow response bodies, cancellation, exhausted retries, and contended sequential event loops. Preserve the base wheel import boundary.

## Review follow-up

Check cooldown and actual request-start spacing together immediately before dispatch. Wait outside the semaphore, then recheck after acquiring it. Keep only a weak reference to a loop's semaphore so the gate cannot retain a closed loop.

Wrap open response streams to carry their admission slot through body consumption or close. Close discarded 429 and retryable 5xx responses before backoff, and close outstanding responses during client teardown. Read transport defaults from one source and use a single registry per provider class.
