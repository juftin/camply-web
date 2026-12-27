# Implementation plan

1. Add reply storage linked to the original message and author. Verify SQLite migration, PostgreSQL DDL, and account deletion.
2. Add scoped conversation lists, paginated replies, and reply submission behind the existing user and admin guards. Verify ownership, ordering, validation, and round-trip delivery.
3. Link Contact and the admin inbox to conversation views, regenerate API types, and verify two-way replies, history navigation, and failed-send recovery.

The migration preserves the original message rows. API responses use typed schemas, and the frontend uses the authenticated client and existing pagination controls.
