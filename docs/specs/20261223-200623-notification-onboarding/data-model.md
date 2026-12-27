# Data Model: Notification Onboarding & Readiness

## Database Schema Change

### Table: `users` (`src/camply/db/models/users.py`)

| Column                                 | Type                      | Nullable | Default                        | Migration Backfill                            | Purpose                                                                                                                                                               |
| -------------------------------------- | ------------------------- | -------- | ------------------------------ | --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `notification_onboarding_completed_at` | `DateTime(timezone=True)` | Yes      | `None` (Python / new accounts) | `CURRENT_TIMESTAMP` for all pre-existing rows | UTC timestamp when the user finished or skipped post-signup notification onboarding. `NULL` indicates a new account that has not yet completed or skipped onboarding. |

- **Migration parent**: `8f9b0edc2a71`
- **SQLite compatibility**: Uses `op.batch_alter_table("users")` for both `upgrade()` and `downgrade()`.
- **Existing accounts**: Backfilled with `CURRENT_TIMESTAMP` during `upgrade()`, so existing unconfigured users are never redirected into forced onboarding.
- **New accounts**: Created via `_provision_auth0_user` or admin creation (`POST /api/admin/users`) with `notification_onboarding_completed_at = None`.

## Derived Response Fields (`MeResponse`)

Computed dynamically in `camply.server.routers.me.build_me_response` / `serialize_me_response`:

| Field                               | Type   | Default | Computation                                                                                                                                                                    |
| ----------------------------------- | ------ | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `active_web_push_count`             | `int`  | `0`     | `COUNT(web_push_subscriptions.id)` where `user_id == user.id` and `expired_at IS NULL`.                                                                                        |
| `notifications_configured`          | `bool` | `False` | `web_push`: `active_web_push_count > 0`; `ntfy`: `bool(user.ntfy_topic and user.ntfy_topic.strip())`; `pushover`: `bool(user.pushover_token and user.pushover_token.strip())`. |
| `notification_onboarding_completed` | `bool` | `False` | `user.notification_onboarding_completed_at is not None or notifications_configured`.                                                                                           |
| `pushover_configured`               | `bool` | `False` | `bool(PushoverProvider.config.app_token)`.                                                                                                                                     |

## Request Field (`MeUpdateRequest`)

| Field                               | Type           | Default | Validation / Semantics                                                                                                                                                            |
| ----------------------------------- | -------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `notification_onboarding_completed` | `bool \| None` | `None`  | When `True`, stamps `User.notification_onboarding_completed_at` to current UTC time if still `NULL`. Popped prior to ORM `setattr`. Ignored by `POST /api/me/notifications/test`. |

## State Transitions

1. **New account provisioned** -> `notification_onboarding_completed_at = NULL`.
   - If unconfigured: `notification_onboarding_completed = False`, `notifications_configured = False`.
2. **User clicks "Skip for now"** (`PATCH /api/me { notification_onboarding_completed: true }`) -> `notification_onboarding_completed_at = now()`.
   - `notification_onboarding_completed = True`, `notifications_configured` remains `False` (banner and header dot appear).
3. **User saves configured `ntfy` or `pushover` channel** (`PATCH /api/me`) -> `notification_onboarding_completed_at = now()` (if still `NULL`).
   - `notification_onboarding_completed = True`, `notifications_configured = True`.
4. **User enables Web Push device** (`POST /api/me/web-push/subscriptions` while `notification_provider == "web_push"`) -> `notification_onboarding_completed_at = now()` (if still `NULL`).
   - `notification_onboarding_completed = True`, `notifications_configured = True`, `active_web_push_count >= 1`.
5. **User removes last active Web Push device** (`DELETE /api/me/web-push/subscriptions/{id}` while `notification_provider == "web_push"`) -> `notification_onboarding_completed_at` unchanged.
   - `notification_onboarding_completed = True` (never re-enters onboarding), `notifications_configured = False` (banner and header dot reappear).
6. **User sends test notification** (`POST /api/me/notifications/test`) -> zero database mutations on `users`.
