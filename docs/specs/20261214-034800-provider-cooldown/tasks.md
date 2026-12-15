# Tasks

- [x] Isolate the shared transport gate, settings, worker metrics, and existing focused tests from PR #404.
- [x] Document the controls and deployment defaults.
- [x] T001 Reproduce dispatch timing, retry-disabled 429s, response lifetime, loop contention, and stable gate reuse with regression tests.
- [x] T002 Recheck cooldown and pacing at dispatch and allow contended loops to be collected.
- [x] T003 Hold admission through response close and close discarded streams before retry or teardown.
- [x] T004 Share transport defaults, keep one gate per provider class, and align the deployment docs.
- [x] T005 Run the targeted checks and audit the implementation against the acceptance criteria.
