# Feature Specification: Server-Hosted Mobile Frontend

**Feature Branch**: `mobile-backend-compatibility`

**Created**: 2026-12-24

**Status**: Draft

**Input**: Follow the Home Assistant companion app model so Camply operators
can update the frontend and backend together without waiting for an app store
release.

The iOS and Android apps display the selected Camply deployment's web frontend
in a WebView. The deployment releases its UI and backend together. The installed
app owns server selection, connection recovery, and device integrations such
as native push. Compatibility between app and server releases is concentrated
in those native integrations.

## User Scenarios & Testing

### User Story 1 - Ship web changes without a mobile release (Priority: P1)

A hosted or self-hosted operator can deploy a web UI change and its corresponding
backend change together. Campers see the new experience when they next load the
deployment in their existing app.

**Why this priority**: Store review and users' app update schedules should
have no bearing on an ordinary Camply web release.

**Independent Test**: Keep the same installed iOS and Android builds throughout
a server upgrade and rollback. Use two deployment releases with different
frontend expectations for a core backend operation.

1. **Given** a working deployment, **when** the operator deploys a new frontend
   and its matching backend, **then** the existing app shows the updated UI on
   the next load after the deployment completes. Campers can sign in if
   required, find and open a campground, and create, view, edit, and delete a
   scan with the new release.
2. **Given** a camper viewing the prior frontend during the upgrade, **when**
   the loaded page can no longer complete an operation, **then** the camper
   can reload into the matching UI. Any interrupted scan change has a clear
   outcome or prompts the camper to check its saved state before retrying.
3. **Given** a rollback supported by the deployment, **when** the same app
   reloads the deployment, **then** it displays the restored UI and can use
   core workflows again.

### User Story 2 - Connect and recover without a working web page (Priority: P1)

A camper can use the hosted default or enter a self-hosted server address.
If that server is unavailable, the camper can retry or change servers from
the installed app.

**Why this priority**: A web page cannot provide recovery when the app
cannot load it.

**Independent Test**: Connect to a hosted deployment, a path-prefixed
self-hosted deployment, and an unreachable server. Switch between two
reachable deployments while signed in.

1. **Given** an HTTPS Camply deployment at the domain root or under a path
   prefix, **when** the camper selects it, **then** the app loads its web
   frontend and uses the deployment's sign-in flow if needed. The app
   remembers the selected address after restart and keeps a valid address
   saved by an earlier bundled build during migration.
2. **Given** a timeout, certificate failure, or a URL that does not serve a
   usable Camply frontend, **when** the page fails to load, **then** the app
   explains the failure and offers retry, a server address change, or return
   to the hosted default.
3. **Given** a signed-in camper, **when** they switch deployments, **then**
   the new deployment opens with its own session and receives none of the
   prior deployment's credentials, account data, or pending navigation.

### User Story 3 - Keep native alerts optional across releases (Priority: P2)

A camper can use the hosted UI with an older app or on an older server.
Native alert controls appear when the two releases and deployment settings
support the relevant feature.

**Why this priority**: Campers should keep access to their scans when a
device integration is unavailable.

**Independent Test**: Use the same app with deployments that differ in
native alert support. Load the newer deployment in an app without support
for the newer integration.

1. **Given** a shared native push capability and an eligible signed-in
   camper, **when** the camper enables native alerts and opens a received
   alert, **then** the app handles device enrollment and opens the intended
   scan in the associated deployment after any required sign-in.
2. **Given** a missing or incompatible push capability, **when** the camper
   opens Camply, **then** the web UI and its available notification channels
   still work. Native push enrollment is unavailable.
3. **Given** an alert for a deployment or account that is no longer active,
   **when** the camper taps it, **then** it does not navigate within the
   current account or send a request using its credentials.

## Requirements

### Functional Requirements

- **FR-001**: The installed app MUST load the selected deployment's web
  frontend for core Camply workflows. Hosted and self-hosted releases MUST
  deploy their web frontend with its compatible backend. Ordinary web
  changes MUST be available to an already-installed supported app without
  a new mobile build or mobile store submission. The app MUST start loading
  the selected deployment without waiting for a separate app-version check
  or for native integrations to initialize.
- **FR-002**: Once a deployment completes an upgrade or supported rollback,
  app reload MUST resolve to the active web release and its matching backend,
  including when the prior release is cached on the device.
  The app and deployment MUST provide a recovery path for stale pages during
  release transitions. Recovery MUST avoid automatically replaying a scan
  write whose outcome is uncertain.
- **FR-003**: The app MUST persist the selected HTTPS deployment, preserve its
  path prefix, and provide local access to server selection, retry, and
  restore-default actions even when the web UI is unavailable. It MUST
  distinguish connection, certificate, and unusable-frontend failures from
  unsupported optional integrations.
- **FR-004**: The web UI MUST use the selected deployment's normal
  authentication and authorization. The app MUST isolate sessions, account
  data, native integration state, and pending navigation by deployment and,
  where applicable, by account. Late results for a previous selection MUST
  have no effect on the current selection.
- **FR-005**: The app and web UI MUST use a small, versioned interface for
  native integrations. They MUST enable an integration only when both sides
  support it and its deployment and account prerequisites are met. Missing
  support, unknown messages, and failed integration setup MUST leave the
  core web workflows available. Basic page load and ordinary web sign-in
  MUST work without this interface.
- **FR-006**: Native commands MUST be limited to explicit, validated actions
  from the selected deployment's top-level Camply frontend. Third-party
  frames, external navigations, and other deployments MUST have no access to
  those commands. Native permissions and app-held refresh credentials MUST
  stay under installed-app control.
- **FR-007**: Native alert enrollment MUST be bound to the selected deployment
  and current account. Alert taps MUST open only supported destinations in
  the associated deployment and account. When the alert can't be opened in
  that context, the app MUST give the camper a safe way back to Camply.
- **FR-008**: Release checks MUST verify that existing supported iOS and
  Android shells can load a new server release and use its core web
  workflows. Native integration checks MUST cover the published support
  combinations in both upgrade directions, including graceful behavior
  when an integration is unavailable. The compatibility policy MUST
  distinguish basic web access from support for each native integration.

### Key Entities

- **Deployment** — The selected hosted or self-hosted installation, with an
  HTTPS address and a coordinated frontend and backend release.
- **Installed app** — The iOS or Android companion that manages connections,
  displays the deployment UI, and handles device integrations.
- **Native interface** — The versioned set of operations and capabilities
  shared by the deployment's frontend and the installed app.
- **Native alert enrollment** — A device registration associated with a
  deployment and account.

## Success Criteria

### Measurable Outcomes

- **SC-001**: The same installed build on each platform uses both the changed
  UI and its matching backend after one server upgrade and one supported
  rollback, with zero mobile builds or store submissions during the exercise.
  The core workflow suite passes after each reload.
- **SC-002**: Every tested connection failure leaves server settings and retry
  available without a rendered web page. Every server switch test shows zero
  requests carrying credentials from the previous deployment.
- **SC-003**: Every tested app/server pairing without shared native push
  support passes the core web workflow suite. Every supported push pairing
  passes enrollment and opens a test alert in the correct deployment and
  account.
- **SC-004**: Every tested third-party frame, external page, and stale server
  selection is denied access to native commands. Every tested stale or
  mismatched alert tap is prevented from opening in the active account.

## Assumptions

- Basic mobile use requires a reachable HTTPS deployment with a usable Camply
  web frontend. Exact native capability versions and the support window will
  be documented before release.
- The first native integration covered by this spec is Camply native push.
  This feature reuses the existing authentication and notification delivery
  designs.
- Switching the existing bundled mobile app to the server-hosted UI requires
  a mobile release. After that transition, ordinary changes to the deployed
  web experience ship with the server. Changes to the installed app or its
  native integrations continue through the stores.
- The browser remains a supported way to use a deployment. An existing
  browser session need not be shared with the installed app.

## References

- [Home Assistant companion WebView](https://contributors.home-assistant.io/companion/mobile-app-api/webview/)
- [Home Assistant native capability interface](https://contributors.home-assistant.io/frontend/reference/external-bus/)
- [Camply standalone web serving](../../architecture/DESIGN_API.md#standalone-static-serving)
- [Camply native notifications](../20261201-231200-mobile-native-notifications/spec.md)

### Mobile sign-in handoff

For session authentication, the system browser MUST offer to continue with its
current Camply account, or let the camper enter credentials for another account.
Approving the handoff MUST create a separate app session without replacing the
browser session. Campers without a browser session can sign in with credentials.
For Auth0, mobile sign-in MUST open the sign-in page directly and request fresh
authentication. The sign-in provider handles account selection.

After explicit Auth0 sign-out, the next sign-in in the same browser tab or app
session requests fresh authentication. A successful Auth0 callback restores
the usual web sign-in behavior.

Mobile session sign-in opens the browser automatically. The app offers a password
form where the deployment supports in-app sign-in. After approval, the browser
opens the app and keeps a return link available if the camper needs it.

When a browser account approves session sign-in, signing out from the browser
or app MUST revoke both linked sessions and pending approvals from that browser.
Independent sessions remain active.

Browser sign-out does not retire a phone's notification registration. After
mobile sign-in, Camply opens a notification setup modal if the current phone supports
push and has no active registration, even if the account already receives
alerts elsewhere. The camper chooses whether to enable notifications.
The modal's enable button starts device enrollment directly and requests system
permission if needed. Successful enrollment closes the modal without navigating
away. Failed enrollment leaves it open with retry guidance.

### In-app browser presentation

On iOS and Android, the hosted shell presents Auth0 and Camply session sign-in
over the app. Completing sign-in returns the camper to the initiating Camply
page. Closing the browser surface lets the camper retry. A callback from an
earlier attempt or a replaced document cannot complete a new sign-in. The
explicit browser-only fallback remains available for Auth0 deployments without
a usable native callback.
