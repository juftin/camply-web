# Implementation plan

1. Integrate the bridge router and its lifespan with the hosted Camply API. Keep Firebase an optional dependency and use hosted Valkey for subscriptions and throttling.
2. Issue opaque endpoint IDs and independent revocation secrets. Verify the sender’s VAPID key, audience, expiry and signature before accepting delivery.
3. Preserve account ownership and enforce public Web Push egress by validating resolved addresses and preserving TLS hostname checks. Allow operator-approved private networks.
4. Renew the active registration after authentication. Revoke old endpoints when the user signs out or changes servers and retry revocation after connectivity failures.
5. Run relay contract, sender, routing and app lifecycle tests. Verify release builds with a hosted bridge and both hosted and self-hosted instances.

The bridge imports Firebase and Valkey only when hosted mode is enabled. Existing Web Push clients retain the standard subscription and delivery contract. Signed-device checks require release builds and provider credentials.
