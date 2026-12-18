# Implementation plan

1. Add optional administrator attribution to existing conversation rows and verify migration with replies in place.
2. Allow administrators to create threads and scope filtering, sorting, and search to each inbox. Verify authorization, audit events, and account deletion.
3. Link the inbox from Profile, add the admin composer, and expose shared inbox controls. Verify the UI, generated API contract, and snapshots.

Downgrading to the user-initiated schema requires removing administrator-started threads first to preserve authorship.
