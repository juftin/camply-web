# API and UI Contracts: Notification Onboarding

## Backend HTTP Contracts

### `GET /api/me`, `PATCH /api/me`, `POST /api/login`, `POST /api/login/exchange`, `POST /api/change-password`

All endpoints returning `MeResponse` serialize via `serialize_me_response(session, user)` and include:

```json
{
  "notifications_configured": false,
  "active_web_push_count": 0,
  "notification_onboarding_completed": false,
  "pushover_configured": true
}
```

### `PATCH /api/me`

Accepts optional `"notification_onboarding_completed": true`. Never overwrites an existing non-null `notification_onboarding_completed_at` and never exposes `notification_onboarding_completed_at` directly.

### `POST /api/me/web-push/subscriptions`

When a non-expired subscription is created or refreshed for a user whose `notification_provider == "web_push"` and `notification_onboarding_completed_at IS NULL`, stamps `notification_onboarding_completed_at = now` in the same database commit.

### `POST /api/me/notifications/test`

- Unchanged draft validation semantics; never mutates `users`.
- For `notification_provider == "web_push"`, sends payload `metadata: { "route": "/notifications" }`.

## Frontend Routes

| Route                       | Component                | Guard                                                | Purpose                                                                                   |
| --------------------------- | ------------------------ | ---------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `/notifications`            | `Notifications`          | `ProtectedRoute` (`skipOnboarding`)                  | Dedicated standalone notification settings page.                                          |
| `/onboarding/notifications` | `NotificationOnboarding` | `ProtectedRoute` (`requireInvite`, `skipOnboarding`) | Post-signup guided alert setup & skip flow.                                               |
| `/profile`                  | `Profile`                | `ProtectedRoute`                                     | Account email, compact Notifications status/link row, sessions, sign out, delete account. |
| `/profile#notifications`    | Redirect                 | `Profile`                                            | Redirects to `/notifications` (`replace`).                                                |

## Frontend Component & Helper Contracts

- `src/frontend/lib/notifications.ts`:
  - `shouldPromptNotificationOnboarding(user, { autoLogin }): boolean`
  - `shouldShowUnconfiguredBanner(user, { inviteOnly, isInvited }): boolean`
  - `safeOnboardingReturnTo(value: string | null): string`
  - `getNotificationStatusSummary(user, nativeApp): { configured: boolean; badgeLabel: string; providerLabel: string; detail: string }`
- `src/frontend/components/NotificationSettings.tsx`:
  - Props: `{ user, refresh, mode?: "manage" | "onboarding", canTest?: boolean, testDisabledReason?: string, onConfigured?: () => void }`
  - Accessible `radiogroup` for `web_push`, `ntfy`, `pushover`; defaults unconfigured users to `web_push`.
- `src/frontend/components/WebPushSettings.tsx`:
  - Adds optional `onSubscriptionsChanged?: () => Promise<void> | void` invoked after subscribe and delete success.
  - Renders flat without outer bordered card box.
- `src/frontend/components/NotificationBanner.tsx`:
  - Mounted in `Layout.tsx` directly below `<Header />`.
  - Hidden on `/notifications`, `/onboarding/notifications`, `/auth`, `/invite-only`.
  - Session storage key: `banner-dismissed-notifications-setup:${user.id}`.
- `src/frontend/lib/native-web-push.ts`:
  - `notificationRoute("/notifications")` returns `"/notifications"`.
