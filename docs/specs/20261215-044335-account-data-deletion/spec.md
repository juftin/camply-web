# Feature Specification: Account and Data Deletion

**Feature Branch**: `account-data-deletion`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Account and Data Deletion: Define and implement a process for users to delete their accounts and associated data."

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Self-Service Account and Data Deletion (Priority: P1)

As a registered Camply user (using either password login or federated sign-in, and whether or not my invitation has been approved in invite-only mode), I want to permanently delete my Camply account and all associated personal data directly from my account profile, so that I can stop using the service and exercise full control over my personal information without contacting support.

**Why this priority**: Giving users direct, immediate self-service deletion is the core purpose of this feature and satisfies user privacy rights and platform expectations (such as app store requirements).

**Independent Test**: Sign in as a non-bootstrap user with saved scans, notification preferences, push subscriptions, active sessions, and an invitation request (including an uninvited user when invite-only mode is active). Navigate to the profile page, review the clear deletion summary, complete the required confirmation prompt, and confirm that the account and all user-owned data are immediately erased, the user is signed out, and a confirmation message is shown.

**Acceptance Scenarios**:

1. **Given** an authenticated user in password-session mode on their profile page, **When** they choose to delete their account, enter their matching email address and current password, and confirm permanent deletion, **Then** their Camply account, saved scans, active sessions, notification preferences, push device registrations, pending outbound alerts, and matching invitation requests are permanently erased, their session is terminated, and they return to the public site with a confirmation notice.
2. **Given** an authenticated user in federated sign-in mode on their profile page (including an uninvited user awaiting approval on an invite-only instance), **When** they choose to delete their account, enter their matching email address, and confirm permanent deletion, **Then** their Camply account and associated personal data (including any pending or rejected invitation request) are permanently erased, their local browser or device notification registration is cleared, and they are signed out cleanly.
3. **Given** an instance running in automatic single-user login mode (where authentication is disabled and every visitor shares the local administrator identity), **When** a visitor views the profile page or attempts an account deletion request, **Then** self-service account deletion is hidden from the interface and rejected by the service.
4. **Given** a user entering an incorrect email confirmation or an incorrect current password during deletion confirmation, **When** they submit the deletion form, **Then** the deletion is rejected with a clear error message, and all account data, sessions, and push registrations remain intact.

---

### User Story 2 - Complete Erasure and Stale-Credential Protection (Priority: P1)

As a deleted user (and as an operator running a multi-tenant service), I want deletion to erase every personal record owned by the user—without destroying shared campground monitoring results used by other campers—and prevent stale credentials or in-flight requests from silently recreating the deleted account or sending post-deletion alerts.

**Why this priority**: Partial deletion or silent "ghost" account re-provisioning from an already-issued token immediately after deletion violates user trust and data-erasure guarantees.

**Independent Test**: Delete a user who shares a campground/date monitoring target with another user, holds active browser and native sessions, has queued outbound alerts, and holds a still-valid federated access token. Verify that all personal records are gone, the other user's scan and shared target observations remain intact, previously issued session credentials are rejected immediately, and reusing the pre-deletion federated token fails authentication instead of re-creating the account—while signing up later with a newly issued credential succeeds cleanly.

**Acceptance Scenarios**:

1. **Given** User A and User B both monitor the same campground and date range, **When** User A deletes their account, **Then** User A's saved scan, scan-target links, outbound notification intents, sessions, push device registrations, and account record are erased, while User B's scan, shared monitoring target, and cached campground availability remain unaffected.
2. **Given** a user with multiple active sessions across browsers or mobile devices, **When** their account is deleted, **Then** any subsequent request using any previously issued session credential is immediately rejected.
3. **Given** a deleted federated-auth user whose previously issued access token has not yet expired, **When** a client presents that pre-deletion token shortly after deletion, **Then** the service rejects the request rather than silently provisioning a new account.
4. **Given** a user who intentionally signs up again with a newly issued identity token after deleting their account, **When** they complete the new sign-in flow, **Then** they are treated as a brand-new user with no previously deleted scans, notification keys, or device registrations restored.

---

### User Story 3 - Optional Federated Identity Deletion and Honest Disclosure (Priority: P2)

As an instance operator or camper using federated sign-in, I want Camply to delete the user's external identity provider account automatically when identity-management credentials are configured, or clearly inform the user before and after deletion when only Camply data is erased so there are no misleading privacy claims.

**Why this priority**: Hosted and self-hosted deployments differ in whether they grant identity-provider management access; being accurate and failing safely prevents orphaned expectations and broken partial deletions.

**Independent Test**: Exercise deletion in federated mode both (a) without identity-management credentials configured (verifying accurate pre-deletion and post-deletion disclosure that the external login remains managed by the identity provider) and (b) with identity-management credentials configured (verifying that external identity deletion succeeds before local data erasure, and that an external provider outage aborts cleanly without deleting local data).

**Acceptance Scenarios**:

1. **Given** federated sign-in mode without external identity-management credentials configured, **When** a user views the deletion prompt and deletes their account, **Then** Camply clearly states before and after deletion that all Camply data was erased while their external federated login remains managed by the identity provider.
2. **Given** federated sign-in mode with external identity-management credentials configured, **When** a user deletes their account and the identity provider succeeds (or reports the external identity is already absent), **Then** both the external identity and all Camply data are deleted.
3. **Given** federated sign-in mode with external identity-management credentials configured and the identity provider is unreachable or rejects deletion, **When** deletion is attempted, **Then** Camply aborts the operation with a temporary unavailability error and preserves all local account data so the user is not stranded in an inconsistent state.

---

### User Story 4 - Administrator-Initiated User Deletion with Guardrails and Auditability (Priority: P2)

As a Camply administrator, I want to permanently delete another user's account from the User Management detail view when fulfilling a deletion request or removing an obsolete account, while being prevented from accidentally locking out the deployment or losing the governance audit log.

**Why this priority**: Operators need a built-in administrative path to honor manual deletion requests (such as non-self-service requests or disabled accounts) with strong guardrails against self-lockout.

**Independent Test**: Attempt administrative deletion of (a) oneself, (b) the configured bootstrap administrator, (c) the last remaining administrator, and (d) another standard user who previously approved invitations or triggered audit events. Verify that (a)–(c) are blocked with actionable errors, while (d) deletes the user and their personal data, preserves shared observations and audit history with a deleted-actor indicator, and records an account-deletion audit entry.

**Acceptance Scenarios**:

1. **Given** an administrator viewing another user's detail page in the Admin UI, **When** they trigger account deletion and type the user's email address to confirm, **Then** the target user's account and personal data (including external federated identity when configured) are permanently deleted, an account-deletion event is recorded in the audit log, and the administrator returns to the user list with confirmation feedback.
2. **Given** an administrator attempting to delete their own account from the Admin UI, **When** they view or invoke the admin delete control, **Then** admin deletion is blocked and directs them to use their own Profile page.
3. **Given** an administrator attempting to delete the configured bootstrap administrator or the sole remaining administrator account, **When** deletion is requested (either self-service or via admin tools), **Then** deletion is rejected so the instance cannot become unadministered.
4. **Given** a deleted administrator who previously performed audited actions or reviewed invitation requests, **When** another administrator opens the Audit Log or invitation history, **Then** historical audit records remain intact showing `"Deleted administrator"` instead of failing or blocking user deletion, and any reviewed invitation requests remain valid without dangling references.

---

### User Story 5 - Public Documentation and Non-Account Request Handling (Priority: P3)

As any visitor, prospective camper, or instance operator, I want the Privacy Policy, FAQ, user guide, and self-hosting configuration documentation to clearly explain how to delete an account and associated data—including how to request removal of a pending invitation request when no full account exists—so that expectations are transparent and verifiable.

**Why this priority**: Clear, discoverable deletion instructions are essential for user transparency and mobile app store compliance (e.g., Apple App Store and Google Play account-deletion disclosures).

**Independent Test**: Inspect the Privacy Policy, FAQ, User Guide, and Configuration docs to verify clear, accurate instructions matching the implemented behavior, including self-service deletion, manual contact fallback, external provider disclosures, and operator configuration for automated federated identity removal.

**Acceptance Scenarios**:

1. **Given** a user or reviewer opening the Privacy Policy or FAQ, **When** they look for account and data deletion instructions, **Then** they find a dedicated section describing the exact self-service steps in Profile, what data is deleted immediately, what shared/external exceptions apply, and the email contact path for manual requests or standalone invitation requests.
2. **Given** a self-hoster configuring federated sign-in, **When** they read the configuration documentation, **Then** they find exact instructions for optionally enabling automated external identity deletion alongside its required permissions.

---

### Edge Cases

- **Automatic login (`none`) mode**: Self-service deletion is hidden and rejected because there are no individual user accounts—everyone shares the single local administrator account.
- **Bootstrap and last-administrator protection**: Neither self-service nor admin deletion may delete the sole remaining administrator on an instance or the configured bootstrap administrator in password-session mode.
- **Uninvited users on invite-only instances**: An authenticated user who has not yet been approved for campsite scanning MUST still be able to open their profile and delete their account and pending/rejected invitation request.
- **Password change required on first sign-in**: A user forced to change a temporary password can still sign out or change their password first, while account deletion requires verifying their current password in session mode.
- **External push relay and browser subscriptions**: When deleting one's own account on a client device, the client best-effort unsubscribes the local browser push subscription and revokes any native mobile push relay credential; failure of an offline device or unreachable external push relay MUST NOT block deletion of the user's server-side subscription records and account.
- **Standalone vs. distributed runtime**: Immediate deletion MUST work identically on single-process file-backed deployments and multi-process distributed deployments without leaving orphan rows or requiring a background worker to complete erasure.
- **External notification history**: Alerts already delivered to third-party services (such as Pushover, ntfy topics, or device notification centers) reside outside Camply's control and cannot be recalled after delivery.
- **Time-series telemetry aggregates**: Aggregate counts already sampled by monitoring infrastructure remain anonymized historical counters and do not contain personal data.

## Requirements _(mandatory)_

### Functional Requirements

#### Self-Service Account Deletion

- **FR-001**: The system MUST allow an authenticated user in password-session mode or federated sign-in mode to permanently delete their own Camply account from their Profile page, including when the user is uninvited on an invite-only instance.
- **FR-002**: The system MUST NOT offer self-service account deletion when automatic shared-account login (`none` mode) is active, and MUST reject self-deletion requests in that mode with a clear client error.
- **FR-003**: Before accepting self-service deletion, the system MUST require explicit confirmation: typing an email address matching the authenticated user's email (case-insensitive, outer whitespace ignored) and, in password-session mode, verifying the user's current password.
- **FR-004**: On validation failure (mismatched email, incorrect password, or blocked guardrail), the system MUST abort without modifying any account data, sessions, or device registrations, and MUST display the error inside the confirmation dialog.

#### Data Erasure & Referential Integrity

- **FR-005**: Deleting a user account MUST immediately and atomically erase all personal and user-owned records in Camply: the user account record, all saved scans owned by the user, all scan-to-target membership links for those scans, all server-side sessions, all Web/mobile push device registrations, all outbound notification intents tied to the user or their scans, and any invitation/access request tied to the user or their email address.
- **FR-006**: Deleting a user account MUST preserve shared campground/date monitoring targets (`unique_targets`) and cached availability observations (`scan_results`) so other campers monitoring the same campgrounds are unaffected.
- **FR-007**: Deleting a user account who previously reviewed invitation requests or triggered administrative audit events MUST preserve the audit log and unrelated invitation records by clearing the deleted user's actor/reviewer reference rather than failing or deleting historical governance entries.
- **FR-008**: Immediately upon successful deletion, any active session cookies or native bearer credentials for that user MUST be rejected, and cached user-profile claims for the user's federated bearer token MUST be evicted.
- **FR-009**: After a federated-auth user is deleted, the system MUST record a non-PII subject tombstone (cryptographic hash of the federated subject identifier with bounded retention of 24 hours) so that any pre-deletion access token presented before expiry is rejected rather than silently re-provisioning a new account, while a newly issued token from an intentional later signup is permitted to create a fresh account and remove the tombstone.
- **FR-010**: Periodic background cleanup MUST prune expired deleted-identity tombstones once their retention window has elapsed.

#### Federated Identity Integration & Client Sign-Out

- **FR-011**: The system MUST support optional configuration of federated identity-management credentials so that, when enabled in federated sign-in mode, account deletion also deletes the user's external identity at the federated identity provider before erasing local Camply data.
- **FR-012**: If external federated identity deletion fails or the identity provider is unreachable when configured, the system MUST abort deletion with a service-unavailable error and leave all local Camply data intact. If the identity provider reports the external identity no longer exists, deletion MUST proceed cleanly as idempotent success.
- **FR-013**: The public auth configuration MUST expose whether account deletion is enabled and whether external federated identity deletion is configured (without exposing credentials), and the UI MUST accurately inform federated users before and after deletion whether their external login will also be deleted or remain managed by the identity provider.
- **FR-014**: Following successful self-service deletion, the client MUST clear local session state, query caches, and best-effort local browser/native push registrations, sign out (including federated logout without altering allowed logout redirect URLs), and display a one-time deletion confirmation notice.

#### Administrative Deletion & Guardrails

- **FR-015**: Administrators MUST be able to permanently delete another user's account from the Admin User Detail view after explicit email confirmation, with administrator authorization strictly enforced.
- **FR-016**: Both self-service and administrative deletion MUST prevent deleting the sole remaining administrator account or the configured bootstrap administrator in password-session mode, and administrative deletion MUST prevent an administrator from deleting themselves through the admin endpoint.
- **FR-017**: Every successful administrative user deletion MUST record a `user.delete` audit event attributed to the acting administrator, and the Audit Log UI MUST render `"Account deleted"` cleanly for `user.delete` events and `"Deleted administrator"` when an event's actor reference is null.

#### Documentation & Transparency

- **FR-018**: The Privacy Policy MUST include an **Account and Data Deletion** section explaining self-service deletion, immediate erasure scope, external service/shared-target/audit-log exceptions, and manual contact instructions (including for invitation-only requests without an account).
- **FR-019**: The FAQ and User Guide MUST describe how users delete their accounts and link to the profile settings and Privacy Policy deletion section.
- **FR-020**: Self-hosting configuration documentation MUST document the optional federated identity-management settings, required permissions, and custom-domain behavior.

### Key Entities

- **User Account & Owned Records**: The user profile, credentials, notification settings (`pushover_token`, `ntfy_topic`, `ntfy_server_url`, `ntfy_access_token`), saved scans (`user_scans`), scan-target links (`scan_targets`), active sessions (`user_sessions`), push subscriptions (`web_push_subscriptions`), queued alerts (`notification_outbox`), and linked invitation requests (`access_requests`).
- **Deleted Identity Tombstone**: A minimal non-PII record storing a one-way cryptographic hash of a deleted federated subject identifier, deletion timestamp, and automatic expiration timestamp (24 hours) to block ghost re-provisioning by already-issued tokens.
- **Governance Audit Event**: Immutable administrative history record (`admin_audit_events`) whose actor reference becomes nullable so deleting an administrator never corrupts governance history, and which records `user.delete` actions when admins remove user accounts.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: An authenticated user in password-session or federated sign-in mode can locate and complete permanent deletion of their account and all associated data from their Profile page in under 60 seconds with explicit confirmation.
- **SC-002**: 100% of user-owned personal records across accounts, saved scans, scan-target memberships, sessions, push subscriptions, pending outbox notifications, and matching invitation requests are absent immediately after deletion, while 100% of shared monitoring targets and unrelated users' scans remain intact.
- **SC-003**: 100% of previously issued session credentials and pre-deletion federated tokens are rejected immediately after account deletion without recreating a ghost account, while fresh post-deletion federated sign-ins succeed cleanly.
- **SC-004**: 100% of guardrail cases (automatic login mode, mismatched confirmation email, wrong current password, admin self-deletion, bootstrap administrator deletion, and last remaining administrator deletion) reject deletion and preserve 100% of local data.
- **SC-005**: External identity provider deletion failures when federated identity management is enabled leave 100% of local user data untouched and surface an actionable retry message.
- **SC-006**: Administrators can delete eligible user accounts in under 30 seconds from User Management, with 100% of deletions recorded in the Audit Log and historical audit logs continuing to render cleanly after actor deletion.
- **SC-007**: All public Privacy Policy, FAQ, User Guide, and Configuration documentation accurately describes the implemented deletion process and passes automated verification across backend, database migrations, OpenAPI schema contracts, and frontend suites.

## Scope Boundaries

- **Immediate deletion only**: Soft-delete recovery windows, scheduled delayed purges, and self-service data export archives are out of scope.
- **No self-service deletion in automatic (`none`) mode**: Single-user unauthenticated deployments have no individual accounts to delete.
- **No recall of third-party deliveries**: Already-sent notifications in external services (Pushover, ntfy, APNs/FCM) and aggregate Prometheus counters cannot be deleted by Camply.
- **Non-account access requests**: Requesters who submitted `/api/request-access` without ever creating an account use the documented Privacy Policy contact process (or admin removal if their email is later registered and deleted).

## Assumptions

- Both SQLite (standalone) and PostgreSQL (distributed) databases must support the schema updates, cascades, `SET NULL` semantics, and clean Alembic upgrade/downgrade paths.
- Existing Auth0 logout redirect allowlists configured by operators allow only the exact application origin (or mobile callback URL), so post-deletion confirmation cannot rely on appending new query parameters to the Auth0 `returnTo` URL.
- When Auth0 Management API credentials are not supplied, operators retain responsibility for managing or deleting identities directly in their Auth0 tenant if desired, and Camply must disclose that clearly.
