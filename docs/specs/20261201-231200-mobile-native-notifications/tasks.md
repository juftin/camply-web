# Tasks

- [x] Host the attested relay in the existing Camply API.
- [x] Bind opaque endpoints to VAPID and implement independent revocation.
- [x] Protect subscription ownership and Web Push egress destinations.
- [x] Reconcile native registration and retry revocation when needed.
- [ ] Verify signed physical-device delivery from hosted and self-hosted instances.

## Release review follow-up

- [x] Fix the Web Push docs anchor and remove opaque endpoints from access logs and metric labels.
- [x] Block IPv6 site-local destinations by default and test approved address fallback.
- [x] Preserve explicit removal intent and durable revocation through native subscription renewal.
- [x] Make the Firebase Admin runtime image extra opt-in.

## Retention follow-up

- [x] Bound native subscription retention in standalone and distributed deployments.
- [x] Cap relay delivery at 24 hours and verify both platform envelopes.
- [x] Publish the privacy notice and hosted retention guidance.

## Onboarding follow-up

- [x] Give new users a direct path from My Scans to browser or phone alerts.
- [x] Verify enrollment, preference saving, and the other provider options.

## Android release configuration follow-up

- [x] Forward and validate Android Firebase configuration and the relay origin in signed release builds.
- [x] Verify valid and invalid release configurations and document operator setup.

## Android-only hosted relay

- [x] Allow one configured platform and reject registrations for an unconfigured platform.
- [x] Provide a release image with the Firebase extra and backend-only credential mounts.
- [x] Verify release and chart behavior and prepare hosted deployment configuration.
- [x] Verify the published release and tag immediately before Google Play upload without blocking GitHub artifacts on failure.
- [x] Verify default Helm installs need no Firebase configuration and publish the standard chart before the optional relay image.
