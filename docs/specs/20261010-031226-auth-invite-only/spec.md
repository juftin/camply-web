# Authentication and optional invitations

## Requirements

- The owner selects `none` (automatic login), `session` (in-app password form and cookie session), or `auth0`. Never use HTTP Basic authentication.
- Authentication is independent of the environment. Automatic login is the default and uses the single admin without login, signup, or logout UI.
- Password session login requires configured credentials and a signing secret; use HTTP-only expiring cookies and CSRF protection. Signup is unavailable for shared-account modes.
- Invite-only access is optional and disabled by default. When enabled, every scan operation requires an invited user. Profile and public browsing stay accessible.
- Expose the API audience and auth capabilities to the frontend. Request that audience from Auth0. Show configuration failures explicitly.
- Signup appears only in Auth0 mode. Marketing links follow login capabilities.
- Rename the public access flag to `is_invited`; preserve its existing database column.
- Invitation approval, revocation, and zero-email notification delivery (admin ntfy/Pushover alerts and in-app `/invite-only` requester status) are implemented; explicit password+Auth0 account linking is deferred/out of scope (identities are never auto-merged by email).

## Acceptance

Test enabled/disabled invite policy, all scan operations, owner-selected auto-login, cookie login/logout, expiry/tampering/CSRF checks, rejection of Basic credentials, audience propagation, signup visibility, protected routes, and configuration failures.

### Automatic early-access requests

Invite-only Auth0 signup explains the invitation requirement before opening Auth0. The first verified sign-in creates a linked pending request when no request exists, and honors any existing request status. New requests follow the existing admin notification policy. Returning accounts and open signup retain their existing behavior.
