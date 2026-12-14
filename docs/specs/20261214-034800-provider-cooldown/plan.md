# Implementation plan

Add an in-memory gate to the shared provider transport. Keep cooldown timestamps per concrete provider class and scope asyncio synchronization to the current loop. Load environment settings using the existing base package. Emit structured wait events and register the Prometheus observer in the worker package.

Test simultaneous requests with synthetic responses, including pacing during a new cooldown, slow response bodies, cancellation, exhausted retries, and contended sequential event loops. Preserve the base wheel import boundary.
