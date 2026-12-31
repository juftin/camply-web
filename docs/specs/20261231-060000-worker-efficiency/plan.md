# Implementation plan

- Reuse the worker's existing catalog due predicates. Keep metadata repair independent of provider imports and keep daily retention independent of the weekly schedule.
- Apply a stable database cursor to the ordered campsite discovery query. Check destination-local expiry before filling the requested result limit.
- Coordinate distributed wake-ups with expiring Valkey reservations. Compare due times atomically, ignore superseded messages at consumption, and use the existing database outbox recovery when coordination or publishing fails.
- Notify the standalone consumer after scanner and offering outbox commits. Use the earliest pending delivery to bound idle wait with a periodic recovery fallback.
