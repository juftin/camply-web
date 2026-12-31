# Worker efficiency

Full scheduled catalog imports run Sundays at midnight UTC in both runtimes. A daily maintenance pass starts only due campsite ingestion and provider enrichment batches. Operators can still request an immediate full sync, and empty-catalog bootstrap remains available.

Availability discovery reads ordered database pages until it finds enough unexpired targets. The configured heartbeat and local checkout rules continue to apply.

Distributed area and offering notifications share one pending wake-up per outbox, with earlier work able to supersede a later wake-up. Heartbeat recovery continues to pick up overdue durable intents. Standalone delivery wakes on committed alerts, at the next due retry, or on an occasional recovery pass.
