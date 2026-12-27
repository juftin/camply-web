# Research & Architectural Decisions

## Decision 1: Persist Onboarding Completion on `users` with Backfill

- **Decision**: Add nullable `notification_onboarding_completed_at: DateTime(timezone=True)` to `users`, backfill existing rows with `CURRENT_TIMESTAMP` in the migration, and leave newly created rows `NULL`.
- **Rationale**: Tracks completion server-side across devices and browsers so new users enter onboarding once and never get re-prompted after skipping or finishing. Backfilling guarantees pre-existing unconfigured users are never hijacked into post-signup onboarding; they see only the slim reminder banner.
- **Alternatives considered**:
  - Client-only `localStorage` flag: rejected because switching devices or clearing storage re-prompts the user and cannot distinguish existing accounts from new sign-ups.
  - Route all unconfigured users into onboarding: rejected by user decision in favor of new accounts only.

## Decision 2: Compute Readiness Fields Server-Side on `MeResponse`

- **Decision**: Return `notifications_configured`, `active_web_push_count`, `notification_onboarding_completed`, and `pushover_configured` from a single `serialize_me_response` helper used by `GET /api/me`, `PATCH /api/me`, `POST /api/login`, `POST /api/login/exchange`, and `POST /api/change-password`.
- **Rationale**: Avoids extra network requests for banner/header/onboarding gating, excludes expired `web_push_subscriptions` (`expired_at IS NOT NULL`) accurately on the server, avoids exposing Pushover secret values, and preserves strict JSON equality between `POST /api/change-password` and `GET /api/me` (tested in `tests/server/routers/test_admin_user_passwords.py`).
- **Alternatives considered**:
  - Separate `/api/me/notifications/status` endpoint: rejected because it adds an extra round trip on every authenticated route mount and risks drift from `/api/me`.
  - Infer readiness purely on the client: rejected because `/api/me` does not include Web Push subscription rows or server Pushover configuration.

## Decision 3: Single-Column Partial Update Handling in `PATCH /api/me`

- **Decision**: Accept optional `notification_onboarding_completed: bool | None` in `MeUpdateRequest`, pop it before `setattr` onto `UserDB`, and stamp `notification_onboarding_completed_at` whenever the flag is `True` OR the resulting user state has `is_notifications_configured(...) == True`. Also stamp it in `POST /api/me/web-push/subscriptions` when `notification_provider == "web_push"`.
- **Rationale**: Keeps the client API declarative and idempotent while preventing `AttributeError` or unintended unsetting of the timestamp. `POST /api/me/notifications/test` never mutates account state (preserving existing immutability guarantees).
- **Alternatives considered**:
  - Dedicated `POST /api/me/notifications/onboarding/complete` endpoint: rejected as unnecessary surface area when `PATCH /api/me` already handles user preference updates.

## Decision 4: Dedicated `/notifications` Route + `NotificationBanner` + Radiogroup UX

- **Decision**: Move `NotificationSettings` out of `Profile` to `/notifications`, add a slim `Header` bell icon (with amber indicator dot when unconfigured), show a compact status/link row in `Profile` (redirecting `/profile#notifications` -> `/notifications`), render a per-account session-dismissible `NotificationBanner` in `Layout`, and replace the hidden `<details>`/`<select>` channel picker with a keyboard-accessible 3-option `radiogroup` defaulting unconfigured users to `web_push`.
- **Rationale**: Aligns with the Trailhead Field Guide (`docs/DESIGN.md`) and Operate/Onboarding best practices: zero hidden options, clear live status, no nested cards, no kicker eyebrows, no left-edge colored stripes, dark ink on amber fills, and 44px mobile touch targets.
- **Alternatives considered**:
  - Keep notification settings inside a tab on `/profile`: rejected because the user explicitly requested notification configuration as its own component apart from the profile page.
  - Persistent non-dismissible banner: rejected to keep browsing and scan management uncluttered after a camper acknowledges the reminder for their session.

## Decision 5: Strict `=== false` Checks for Frontend Gating

- **Decision**: Gate onboarding redirects and the reminder banner using strict `user.notification_onboarding_completed === false` and `user.notifications_configured === false` checks.
- **Rationale**: Prevents regressions across existing unit tests that construct minimal `MeResponse` mocks without the newly added optional fields, while real backend responses always emit explicit booleans.
