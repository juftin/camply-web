# Implementation plan

1. Add the source and personal token to user preferences with an additive database migration. Use the existing notification token storage and masking pattern. Verify that profile responses expose only metadata.
2. Apply the selection to test notifications, standalone outbox delivery, distributed tasks, and admin invitation alerts. Verify the outgoing token with synthetic credentials.
3. Extend the shared notification settings form and refresh the generated API schema. Verify selection, save, and draft test behavior with frontend tests.

The database changes preserve existing accounts. The existing shared notification provider continues to own the Pushover request, and server and worker entry points stay independent.
