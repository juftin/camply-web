# API Contracts: Account and Data Deletion

## 1. `GET /api/auth-config` (Updated Response Fields)

Additions to `AuthConfigResponse`:

```json
{
  "account_deletion_enabled": true,
  "auth0_identity_deletion_enabled": false
}
```

- `account_deletion_enabled`: `true` when `auth_mode` is `"session"` or `"auth0"`, `false` when `"none"`.
- `auth0_identity_deletion_enabled`: `true` when `auth_mode == "auth0"` and Management API M2M credentials are configured.

## 2. `POST /api/me/delete` (New Self-Service Endpoint)

- **Auth & Guards**: `CurrentUserDep`, `Depends(require_password_not_expired)`. Intentionally omits `require_invitation` so uninvited users in `invite_only` mode can delete their own account.
- **Request Body (`AccountDeleteRequest`)**:
  ```json
  {
    "confirm_email": "camper@example.com",
    "current_password": "optional-required-in-session-mode"
  }
  ```
- **Responses**:
  - `200 OK` (`AccountDeleteResponse`, `Cache-Control: no-store`, clears `camply_session` & `camply_csrf` cookies in cookie-session mode):
    ```json
    {
      "status": "deleted",
      "auth0_identity_deleted": false
    }
    ```
  - `400 Bad Request`:
    - `{"error": "ERR_DELETION_UNAVAILABLE", "message": "..."}` in `none` mode
    - `{"error": "ERR_EMAIL_CONFIRMATION_MISMATCH", "message": "Entered email does not match your account email."}`
    - `"Current password is incorrect"` in `session` mode when missing or mismatched
    - `{"error": "ERR_BOOTSTRAP_ADMIN_PROTECTED", "message": "..."}`
    - `{"error": "ERR_LAST_ADMIN_PROTECTED", "message": "..."}`
  - `401 Unauthorized`: Unauthenticated, revoked/deleted session, or stale Auth0 token (`ERR_ACCOUNT_DELETED`)
  - `403 Forbidden`: `ERR_PASSWORD_CHANGE_REQUIRED` or invalid CSRF token
  - `503 Service Unavailable`: `ERR_AUTH0_DELETION_FAILED` (no local data deleted)

## 3. `DELETE /api/admin/users/{user_id}` (New Admin Endpoint)

- **Auth & Guards**: `AdminUserDep` (`require_admin`, `require_password_not_expired`)
- **Responses**:
  - `200 OK` (`AdminUserDeleteResponse`):
    ```json
    {
      "status": "deleted",
      "user_id": "11111111-1111-1111-1111-111111111111",
      "auth0_identity_deleted": false
    }
    ```
  - `400 Bad Request`:
    - `{"error": "ERR_SELF_DELETE_USE_PROFILE", "message": "..."}`
    - `{"error": "ERR_BOOTSTRAP_ADMIN_PROTECTED", "message": "..."}`
    - `{"error": "ERR_LAST_ADMIN_PROTECTED", "message": "..."}`
  - `403 Forbidden`: Non-admin user (`ERR_ADMIN_REQUIRED`)
  - `404 Not Found`: `"User not found"`
  - `503 Service Unavailable`: `ERR_AUTH0_DELETION_FAILED` (no local data deleted)

## 4. `GET /api/admin/audit` (Updated Actor Handling)

- `AdminAuditEventItem.actor_id`: `uuid.UUID | None` (nullable when the acting administrator was subsequently deleted).
- `AdminAuditEventItem.actor_email`: `"Deleted administrator"` when `actor_id is None`, `"system@camply.local"` if legacy orphan, otherwise `actor.email`.
- New `action` value: `"user.delete"` (`subject_type: "user"`, `subject_id: <deleted user UUID>`).
