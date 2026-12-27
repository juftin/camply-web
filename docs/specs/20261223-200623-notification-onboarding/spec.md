# Feature Specification: Notification Onboarding, Standalone Configuration, and Reminder Banner

**Feature Branch**: `notification-onboarding-flow`

**Created**: 2026-12-23

**Status**: Approved

**Input**: User description: "Notification onboarding and configuration is the core requirement of the web application. Let's refine that experience and notification configuration as its own flow following sign up, configuration as a separate component apart from the profile page, and a small banner when notifications haven't been set up."

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Post-Signup Notification Onboarding Flow (Priority: P1)

A camper creating a new account (or signing in for the first time on a newly created account) is guided directly into a focused notification setup flow before landing on their campsite monitoring workspace. They can pick a delivery channel (browser and phone notifications, ntfy, or Pushover), enable or configure it right there, optionally send a test alert to confirm delivery, and continue to their destination. If they are not ready, they can skip the flow and return later without being prompted again on future visits.

**Why this priority**: Catching cancellations requires timely alerts. Placing notification setup immediately after sign-up gets new campers to real value on their first visit while keeping setup skippable so no one is blocked.

**Independent Test**: Provision a brand-new eligible account with no notification channel configured, sign in, confirm the user enters the onboarding flow, and verify both paths: (a) completing setup reaches the confirmation state with a test-alert action and persists completion, and (b) skipping persists dismissal so subsequent visits open the normal destination directly.

**Acceptance Scenarios**:

1. **Given** a brand-new eligible user account with no completed onboarding and no configured alert channel, **When** the user finishes signing up or first navigates to their monitoring workspace, **Then** the application routes them to the notification onboarding flow while preserving their intended return destination.
2. **Given** a new account that must first complete a required password change or wait for invitation approval, **When** the user signs in, **Then** password rotation and invitation gating run first, and notification onboarding begins only after the user becomes eligible to monitor campsites.
3. **Given** a user in the onboarding flow who chooses browser or phone notifications and enables this device, **When** enrollment succeeds, **Then** the channel is saved as active and the user sees a confirmation state with a test-alert option and a primary button to continue to their destination.
4. **Given** a user in the onboarding flow who chooses ntfy or Pushover and saves valid settings, **When** saving succeeds, **Then** onboarding is marked complete and the user sees the confirmation state before continuing.
5. **Given** a user in the onboarding flow who clicks "Skip for now", **When** the skip is recorded, **Then** the user is taken directly to their intended destination and is not automatically redirected into onboarding again on later visits.
6. **Given** a pre-existing user account or an automatic single-account local session with no alerts configured, **When** the user visits their monitoring workspace, **Then** they are not forced into the post-signup onboarding flow (they see the subtle reminder banner instead).
7. **Given** a user who already has configured alerts and completed onboarding and mistakenly enters sign-up again, **When** they arrive at the onboarding entry from sign-up, **Then** they pass directly through to their intended destination without repeating setup.

---

### User Story 2 - Standalone Notification Configuration Workspace (Priority: P1)

A signed-in camper manages campsite alerts from a dedicated notifications workspace separate from their account profile. All three supported delivery channels (browser and phone notifications, ntfy, and Pushover) are presented as clear, equal, directly selectable choices without hidden dropdowns. The profile page displays only a concise notification status summary and a direct link to the dedicated notifications workspace, and legacy links to the profile notifications anchor route directly to the new workspace.

**Why this priority**: Alert configuration is the core requirement of the web application and deserves a dedicated, uncluttered home rather than being buried alongside account email, active sessions, and account deletion.

**Independent Test**: Open the dedicated notifications workspace, verify all three channels are directly selectable with clear status feedback, configure and test each channel, remove registered devices, and confirm the profile page no longer embeds the notification form and redirects legacy profile notification links cleanly.

**Acceptance Scenarios**:

1. **Given** a signed-in user opening the dedicated notifications workspace, **When** no alert channel is configured yet, **Then** the status shows "Not set up", browser and phone notifications are selected by default, and all three channels (browser and phone, ntfy, Pushover) are immediately visible as selectable options.
2. **Given** a signed-in user who configures browser or phone notifications on their current device, **When** they enable the device, **Then** it registers immediately, updates their active delivery status across the app, and lists the device with options to remove it later.
3. **Given** a user selecting ntfy, **When** they switch servers between the deployment default, public ntfy.sh, or a custom server URL, **Then** any previously entered access token is cleared before saving or testing so credentials are never sent to a different server.
4. **Given** a user selecting Pushover on a self-hosted instance where Pushover is not configured by the operator, **When** they view the Pushover option, **Then** a calm note explains that Pushover is not configured on this server without breaking other channels.
5. **Given** a signed-in user visiting their profile page, **When** the page loads, **Then** it displays a compact notifications summary (active status and channel detail) with a link to manage or set up notifications, and does not render the full notification configuration form.
6. **Given** a user following a legacy link targeting the profile notifications section, **When** the browser loads that link, **Then** they are redirected seamlessly to the dedicated notifications workspace.
7. **Given** a user receiving a test Web Push alert, **When** they tap or click the alert, **Then** it opens the dedicated notifications workspace.

---

### User Story 3 - Small Unconfigured-Notifications Banner & Navigation Cue (Priority: P2)

An eligible signed-in camper whose alerts are not yet configured sees a slim, unobtrusive reminder banner across user-facing pages and a subtle indicator dot on the Notifications navigation control. Both disappear immediately once a valid notification channel is configured, and the banner can be dismissed for the current browser session without affecting other accounts on the same browser.

**Why this priority**: Existing unconfigured accounts and users who skipped onboarding need a gentle, persistent-until-dismissed way to discover alert setup without blocking browsing or scan management.

**Independent Test**: Sign in with an unconfigured eligible account, verify the reminder banner and navigation indicator appear on user-facing pages and remain hidden on notification setup, sign-in, and invite-only pages; dismiss the banner and verify it stays dismissed for that user's session; switch accounts on the same browser and verify the second account still sees its own banner; configure alerts and confirm both banner and indicator vanish immediately.

**Acceptance Scenarios**:

1. **Given** an eligible signed-in user with no configured alert channel, **When** they browse user-facing pages such as the homepage, Explore, or My Scans, **Then** a slim reminder banner invites them to set up alerts with a direct action to the notifications workspace, and the Notifications navigation button shows a subtle indicator dot.
2. **Given** the same unconfigured user visiting the notifications workspace, the notification onboarding flow, the sign-in screen, or the invite-only gate, **When** the page renders, **Then** the reminder banner is hidden so it never duplicates the page's own purpose.
3. **Given** an uninvited user on an invite-only instance, a suspended user, or a user who must change their password, **When** they browse the app, **Then** both the reminder banner and header setup indicator are hidden.
4. **Given** a user who dismisses the reminder banner, **When** they navigate to another page in the same browser session, **Then** the banner stays hidden for that account while another account signing in on the same browser still sees its own reminder.
5. **Given** a user whose alerts are active via browser notifications, ntfy, or Pushover, **When** they remove their last active browser notification device while browser notifications remain their chosen channel, **Then** their status transitions back to unconfigured and the reminder banner and indicator reappear.

---

### User Story 4 - Consistent Notification Readiness & Onboarding State (Priority: P2)

The application accurately reports whether each user's notifications are configured, how many active browser or phone notification devices they have, whether post-signup onboarding has been completed, and whether Pushover is available on the server—consistently across account retrieval, sign-in, password rotation, profile updates, and device registration.

**Why this priority**: Keeping readiness and onboarding state authoritative on the server prevents stale reminders, duplicate onboarding prompts across devices, and inconsistent behavior across self-hosted and hosted authentication modes.

**Independent Test**: Exercise account creation, onboarding completion/skip, channel switching, Web Push device registration/expiration/deletion, sign-in, and password change flows; verify readiness and onboarding flags stay consistent everywhere and test alerts never alter saved state.

**Acceptance Scenarios**:

1. **Given** a user with pre-existing account data upgraded to this release, **When** they sign in with no notification channel configured, **Then** they are treated as having already passed onboarding so they are not forced into first-run onboarding, while still being reported as unconfigured so the reminder banner appears.
2. **Given** a newly created user account, **When** their account is created through hosted sign-up or by an administrator in password-login mode, **Then** onboarding is marked incomplete until the user configures a channel or explicitly skips.
3. **Given** a user sending a test alert with unsaved draft settings, **When** the test runs, **Then** neither their saved notification settings nor their onboarding completion state is modified.
4. **Given** a user whose only registered browser or phone notification device has expired, **When** their notification readiness is evaluated, **Then** expired devices do not count as active and the account is reported as unconfigured.

### Edge Cases

- What happens when a user removes their last active browser/phone notification device after completing onboarding? Onboarding remains completed (they are not forced back into the first-run flow), while readiness flips to unconfigured so the subtle banner and header dot reappear.
- What happens when a user has an expired native mobile push subscription alongside no active subscriptions? Expired subscriptions are excluded from the active count and readiness is reported as unconfigured.
- What happens when a self-hosted instance does not configure a Pushover application token? Pushover remains inspectable in the channel selector with a clear explanation that it is unavailable on this server, while browser/phone notifications and ntfy work normally.
- What happens when an invite-only user signs up, waits for approval, and is later approved? They do not see onboarding or the reminder banner while uninvited; once approved, their first visit to the monitoring workspace routes them into onboarding once.
- What happens when a password-login user is created with a forced password change? They must rotate their password first; after rotation, they enter notification onboarding once.
- What happens when two different accounts share the same browser? Dismissal of the reminder banner is scoped to each user account so one user dismissing the banner never hides it for the other.
- What happens when a return destination points to the onboarding route itself, the sign-in route, or an external website? It is sanitized back to the monitoring workspace to prevent redirect loops or open redirects.
- What happens when a user on iOS Safari outside Home Screen mode selects browser/phone notifications? Existing two-step Add to Home Screen instructions display directly without duplicating the same instructions in a second collapsible section.
- What happens when a test alert fails or cannot be sent because the user is suspended or uninvited? The user receives a clear explanation and can still save valid settings or complete/skip onboarding without being trapped.
- What happens when a user uses an automatic single-account local deployment? They are never forced into the post-signup onboarding redirect, though they can still open the onboarding or notifications workspace directly and see the banner when unconfigured.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: The system MUST persist a per-user onboarding completion timestamp on user accounts, leaving newly created accounts incomplete and backfilling all pre-existing accounts as completed during upgrade.
- **FR-002**: The system MUST report accurate notification readiness (whether the active channel is actually configured), active browser/phone device count (excluding expired registrations), onboarding completion state, and whether Pushover is available on the deployment across all account-returning flows (profile lookup, sign-in, native code exchange, password change, and profile update).
- **FR-003**: A user's notifications MUST be considered configured only when their selected delivery channel has what it needs to deliver alerts: at least one non-expired registered device for browser/phone notifications, a non-empty topic for ntfy, or a non-empty user key for Pushover.
- **FR-004**: Sending a test notification MUST validate and deliver using the provided draft settings without modifying saved notification preferences or onboarding completion state.
- **FR-005**: The system MUST automatically mark onboarding complete when a user saves a configured notification channel, registers an active device while browser/phone notifications are selected, or explicitly chooses to skip onboarding.
- **FR-006**: Eligible newly created accounts (signed in, not automatic single-account mode, password up to date, invited when invite-only is enabled, scanning enabled, onboarding incomplete, and notifications unconfigured) MUST be routed once to the dedicated notification onboarding flow while preserving a safe return destination.
- **FR-007**: Users in the notification onboarding flow MUST be able to configure a channel, test delivery, skip setup for now, or edit their settings from the confirmation state before continuing to their intended destination.
- **FR-008**: Already-configured users who have completed onboarding and re-enter the onboarding flow directly from sign-up MUST proceed immediately to their intended destination.
- **FR-009**: The system MUST provide a standalone, reusable notification configuration component hosted on a dedicated notifications workspace separate from the profile page.
- **FR-010**: The notification configuration component MUST present all three delivery channels (browser/phone notifications, ntfy, and Pushover) as directly visible, keyboard-accessible choices with clear status indicators, defaulting unconfigured accounts to browser/phone notifications.
- **FR-011**: Enabling browser/phone notifications when another channel is currently saved MUST automatically switch and save the active channel to browser/phone notifications without requiring a separate save click, and adding or removing a device MUST immediately refresh account readiness across the application.
- **FR-012**: The profile page MUST NOT embed the notification configuration form; it MUST show a compact notifications status summary linking to the dedicated notifications workspace, and legacy links to the profile notifications anchor MUST redirect to the dedicated workspace.
- **FR-013**: Top-level navigation MUST include a Notifications entry on desktop (with a subtle visual indicator when eligible and unconfigured) and in mobile navigation, and the monitoring workspace MUST link directly to the dedicated notifications workspace.
- **FR-014**: The system MUST display a slim, session-dismissible reminder banner across user-facing pages when an eligible signed-in user has unconfigured notifications, hiding it on notification setup, onboarding, sign-in, and invite-only pages, and scoping dismissal per account.
- **FR-015**: Test alerts delivered via browser or phone notifications MUST navigate users to the dedicated notifications workspace when tapped, and the native notification route allowlist MUST accept that destination.
- **FR-016**: All new and refined UI surfaces MUST follow the project's Campfire Tent visual system and accessibility standards (no eyebrow/kicker labels above page headings, no nested bordered/shadowed cards, no one-sided colored border stripes, dark ink on amber fills, 44px mobile touch targets, and 16px minimum mobile form inputs).

### Key Entities

- **User Account**: Tracks the user's chosen notification provider, channel credentials/topic, account eligibility flags (invited, scanning enabled, password rotation required), and onboarding completion timestamp.
- **Push Device Registration**: A per-user browser, installed Home Screen app, or native mobile subscription with an optional expiration timestamp; only non-expired registrations count as active delivery endpoints.
- **Notification Readiness Summary**: Derived account state describing whether the selected channel can currently deliver alerts, how many active push devices exist, whether onboarding is complete, and whether Pushover is configured on the server.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: 100% of newly created eligible accounts enter the notification onboarding flow exactly once on first access, and 100% of pre-existing accounts upgraded from prior versions bypass forced onboarding while still seeing the reminder banner if unconfigured.
- **SC-002**: Users can choose a channel, enable browser notifications or configure ntfy/Pushover, and complete or skip onboarding in under 60 seconds with at most 2 primary actions.
- **SC-003**: 100% of unconfigured eligible users see the reminder banner on general user-facing pages and never see it on notification setup, onboarding, sign-in, or invite-only pages; dismissing the banner hides it for that user's session while preserving it for any other account on the same browser.
- **SC-004**: Adding or removing a browser/phone notification device or saving a channel updates readiness status, the reminder banner, and the navigation indicator immediately without a manual page reload.
- **SC-005**: Profile page contains zero embedded notification configuration inputs, and 100% of legacy links targeting the profile notifications section land cleanly on the dedicated notifications workspace.
- **SC-006**: All new and updated pages maintain zero horizontal overflow at 375px, 390px, and 768px viewports and pass all automated backend, migration, documentation, type, lint, and frontend verification suites.

## Assumptions

- Pushover, ntfy, and Web Push (browser/PWA/native) remain the three supported notification channels; adding new channels such as Email or Discord is out of scope.
- Existing accounts are identified solely by being present before this feature's upgrade runs; no additional heuristic is used to guess past onboarding intent.
- Existing server-side notification delivery behavior (summary vs. direct mode, outbox retries, area scan coalescing) remains unchanged.
- Dismissing the reminder banner is stored for the browser session (per account); permanently silencing the reminder without configuring notifications is out of scope because alerts are the core product requirement.
- Existing mobile native push enrollment and relay protocols remain unchanged; only the post-tap allowlist adds the dedicated notifications destination.
