# Data Model: Account and Data Deletion

## New Table: `deleted_identities` (`DeletedIdentity`)

Records short-lived, non-PII tombstones for deleted Auth0 identities so pre-deletion JWTs cannot silently re-provision deleted accounts.

| Column         | Type                      | Constraints                   | Description                                          |
| -------------- | ------------------------- | ----------------------------- | ---------------------------------------------------- |
| `subject_hash` | `String(64)`              | Primary key, `nullable=False` | Lowercase SHA-256 hex digest of deleted `auth0_id`   |
| `deleted_at`   | `DateTime(timezone=True)` | `nullable=False`              | UTC timestamp when the account was deleted           |
| `expires_at`   | `DateTime(timezone=True)` | `nullable=False`, indexed     | UTC expiration (`deleted_at + 24h`) for auto-pruning |

**Lifecycle**:

- Inserted/upserted atomically during `delete_user_account()` when `user.auth0_id` is present.
- Checked during `_resolve_auth0_user()` when no `User` row matches `auth0_id`:
  - Expired row (`expires_at <= now`): deleted, provisioning proceeds.
  - Unexpired row + JWT `iat` > `deleted_at`: deleted, fresh signup provisioning proceeds.
  - Unexpired row + JWT `iat` missing or `<= deleted_at`: rejected with `401 ERR_ACCOUNT_DELETED`.
- Expired rows pruned in `worker.outbox.prune_finished()` and `worker.tasks.notifications.prune_native_push()`.

## Updated Foreign Keys & Columns

### `admin_audit_events` (`AdminAuditEvent`)

- `actor_id`: Changed from `nullable=False` (no `ondelete`) to `nullable=True`, `ForeignKey("users.id", ondelete="SET NULL")`, constraint name `fk_admin_audit_events_actor_id_users`.
- When an administrator account is deleted, historical events retain their `action`, `subject_type`, `subject_id`, `prev_value`, `new_value`, and `created_at` with `actor_id = NULL`.
- New audit action emitted on admin deletion: `action = "user.delete"`, `subject_type = "user"`, `subject_id = <deleted user UUID>`, `prev_value = None`, `new_value = None`.

### `user_scans` (`UserScan`)

- `user_id`: Updated FK to `ForeignKey("users.id", ondelete="CASCADE")`, constraint name `fk_user_scans_user_id_users`.
- `User.user_scans` relationship updated with `cascade="all, delete-orphan", passive_deletes=True`.

## Deletion Impact Matrix Across All Tables

| Table                    | Effect on Account Deletion                                | Mechanism & Notes                                                                                                         |
| ------------------------ | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `users`                  | Deleted                                                   | Primary account row removed                                                                                               |
| `user_scans`             | Deleted                                                   | Explicit delete + `ON DELETE CASCADE`                                                                                     |
| `scan_targets`           | Deleted for user's scans                                  | Explicit delete + `ON DELETE CASCADE` from `user_scans`                                                                   |
| `user_sessions`          | Deleted                                                   | Explicit delete + `ON DELETE CASCADE`                                                                                     |
| `web_push_subscriptions` | Deleted                                                   | Explicit delete + `ON DELETE CASCADE`                                                                                     |
| `notification_outbox`    | Deleted for user or scans                                 | Explicit delete (`user_id = uid OR scan_id IN scan_ids`)                                                                  |
| `access_requests`        | Deleted if requester; `reviewed_by_id` nulled if reviewer | `DELETE WHERE user_id = uid OR lower(email) = email_lower`; `UPDATE SET reviewed_by_id = NULL WHERE reviewed_by_id = uid` |
| `admin_audit_events`     | `actor_id` set to `NULL`                                  | Explicit update + `ON DELETE SET NULL`; new `user.delete` row added if admin-initiated                                    |
| `deleted_identities`     | Inserted (if `auth0_id`)                                  | 24h non-PII SHA-256 subject tombstone                                                                                     |
| `unique_targets`         | **Preserved**                                             | Shared polling definitions remain intact for other users                                                                  |
| `scan_results`           | **Preserved**                                             | Shared availability snapshots remain intact                                                                               |
