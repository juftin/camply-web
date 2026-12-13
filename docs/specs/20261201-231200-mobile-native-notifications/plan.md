# Implementation plan

1. Integrate the bridge router and its lifespan with the hosted Camply API. Keep Firebase an optional dependency and use hosted Valkey for subscriptions and throttling.
2. Issue opaque endpoint IDs and independent revocation secrets. Verify the sender’s VAPID key, audience, expiry and signature before accepting delivery.
3. Preserve account ownership and enforce public Web Push egress by validating resolved addresses and preserving TLS hostname checks. Allow operator-approved private networks.
4. Renew the active registration after authentication. Revoke old endpoints when the user signs out or changes servers and retry revocation after connectivity failures.
5. Run relay contract, sender, routing and app lifecycle tests. Verify release builds with a hosted bridge and both hosted and self-hosted instances.

The bridge imports Firebase and Valkey only when hosted mode is enabled. Existing Web Push clients retain the standard subscription and delivery contract. Signed-device checks require release builds and provider credentials.

## Release review follow-up

1. Redact relay paths in server and proxy access logs and record a fixed metrics label.
2. Reject site-local destinations by default and retry a connection on another vetted address before any request is written.
3. Retain expired native subscriptions as inactive state so removal survives relay expiry. Replace only subscriptions the authenticated account still owns and has not removed.
4. Resolve the current device registration when removing it. Retain revocation credentials until queued durably or accepted by the relay.
5. Make the Firebase Admin image dependency opt-in and verify docs, API contracts, CI and signed-device acceptance.

## Retention follow-up

Reuse the subscription timestamps and the existing native endpoint format to prune stale registrations. Run the same cleanup from standalone notification maintenance and a daily Celery Beat task. Share the sender's 24-hour TTL with the relay. Verify the cleanup cutoffs and browser isolation against SQLite, verify the distributed schedule, and test Android and iOS delivery TTL through the relay contract.

## Onboarding follow-up

Route dashboard notification setup to Profile and reuse the existing enrollment. Lead with browser notifications and phone instructions. Keep provider-specific setup behind an optional disclosure. Verify permission and preference save behavior, phone guidance, and the dashboard entry.

## Android release configuration follow-up

Pass the Firebase client configuration and HTTPS relay origin through repository secrets to the release workflow. Validate both before writing the ignored Android configuration file or building the release; inject the origin into the mobile bundle. Exercise missing, malformed and mismatched configuration with synthetic inputs, and retain configuration-free PR debug builds. This preserves the existing runtime boundaries and makes release failure explicit (Constitution I, IV and V).

## Android-only hosted relay

Allow at least one configured Firebase App ID and reject absent platform IDs before comparing App Check claims. Publish a distinct Firebase-enabled image without changing the default image. Allow the backend Helm deployment to mount an existing secret as application-default credentials, with access limited to that container. Test disabled-platform registration and render both enabled and default deployments.

Publish the standard image and Helm chart before the optional Firebase image, so an optional image failure cannot block normal chart availability. Test the default chart render and publication order.

Immediately before a Play upload, verify the published release and tag against the triggering commit. Treat verification or upload failure as a warning so GitHub artifacts remain independently publishable; test changed and withdrawn releases with GitHub API doubles.
