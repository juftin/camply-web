# Implementation plan

Build on the shared provider cooldown and pacing transport. Extend its settings, event observer, and worker metrics. Keep endpoint validation and pool health in the provider layer and use one transport per configured endpoint. Expose proxy environment settings in Compose.

Verify disabled mode, round-robin routing, health changes while requests are queued, exhaustion, redaction on malformed credentials, and isolation in a base-only wheel.
