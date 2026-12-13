# End-to-end encrypted native push

A signed-in user can enable campsite alerts on an iOS or Android Camply app pointed at a central or self-hosted server. Both deployments send RFC 8030 Web Push with RFC 8291 encryption through the same sender. The chosen server stores an ordinary endpoint, public key and auth secret. Browser/PWA subscriptions share the same account settings and fan-out.

The release app requests OS permission, provisions a P-256 key and 16-byte auth secret, and obtains an FCM token. It sends only the FCM token, platform and App Check attestation to the Camply-operated bridge. The bridge verifies App Attest or Play Integrity through Firebase App Check and returns an opaque HTTPS endpoint bound to the selected server’s VAPID key and a device-only revocation secret. The app saves that endpoint and its Web Push keys through the authenticated subscriptions API.

The bridge accepts raw aes128gcm, forwards opaque base64url ciphertext as `p`, and returns 201 on FCM acceptance. Invalid VAPID signatures return 403, dead tokens 410, oversized bodies 413 and exhausted per-token quotas 429 with Retry-After. The hard ingress limit is 4,096 bytes and the application limit is 2,900 bytes to accommodate base64url expansion and the APNs alert envelope.

The iOS notification extension decrypts through CryptoKit and the Android FCM service decrypts with platform cryptographic primitives. Both authenticate the single RFC 8291 record and accept only safe in-app tap routes. FCM and APNs receive the ciphertext, delivery metadata and a generic iOS fallback alert.

UnifiedPush is compatible with the backend when a distributor provides a reachable HTTPS endpoint accepting RFC 8030 requests and a client provisions matching RFC 8291 keys. Native distributor selection is outside this implementation.

## Acceptance criteria

- Register and remove native devices from the existing Web Push settings.
- Capture a relay request and show that it contains no notification content or receiver key material.
- Validate RFC 8291 interoperability and reject tampered ciphertext.
- Verify Android background/killed delivery and iOS notification extension delivery on signed physical devices.
- Stop delivery to expired native registrations, renew only while the account still has the registration, and keep browser and PWA expiry cleanup working.

## Registration and delivery

```mermaid
sequenceDiagram
    participant App as Camply app
    participant Native as Native plugin
    participant Relay as Push bridge
    participant Server as Chosen Camply server
    App->>Native: Authorize push, obtain FCM token and App Check token
    App->>Native: getKeys()
    Native-->>App: p256dh and auth
    App->>Relay: POST /api/push/v1/register with FCM token, platform, attestation and VAPID public key
    Relay-->>App: Opaque endpoint and revocation secret
    App->>Server: POST /api/me/web-push/subscriptions with endpoint, p256dh and auth
    Server-->>App: Saved subscription
```

```mermaid
sequenceDiagram
    participant Server as Camply server
    participant Relay as Push bridge
    participant Cloud as FCM / APNs
    participant Native as OS notification handler
    Server->>Relay: POST aes128gcm ciphertext and TTL
    Relay->>Relay: Verify VAPID and Redis quotas
    Relay->>Cloud: Send base64url ciphertext as p
    alt FCM token expired
        Cloud-->>Relay: Unregistered
        Relay-->>Server: 410 Gone
        Server->>Server: Mark native subscription expired
    else FCM accepted
        Relay-->>Server: 201 Created
        Cloud->>Native: Encrypted record
        Native->>Native: Authenticate, decrypt and display
    end
```

Camply reuses the authenticated subscriptions route and its flat key fields. The encrypted JSON contains `title`, `body`, `url`, and optionally `tag`, along with service worker fields. Native taps accept the dashboard and scan paths, and protected routes preserve the destination through sign-in. The app's server selector keeps one active registration per installation. Switching servers removes the old registration where possible, clears keys locally and requires enabling alerts on the newly selected server.

Deployment settings and response details are documented in the [push bridge runbook](https://github.com/juftin/camply-web/tree/main/deploy/push-bridge).

## Hosted relay and subscription ownership

Register, deliver and revoke through the hosted Camply API. The relay is enabled only when the hosted operator configures its public origin and Firebase app IDs. Hosted Valkey with persistence stores opaque endpoint mappings and quotas. The relay holds the FCM token. The mobile app holds a separate revocation credential. A different Camply account cannot reassign an existing Web Push endpoint.

The app reconciles its active subscription after authentication. Renewal atomically replaces a subscription the account still owns. Removing a subscription from settings also prevents automatic renewal after the relay expires. Sign-out and server switching clear the device keys and retain the revocation credential until revocation succeeds or a durable retry is queued.

The sender pins connections to permitted DNS results and tries the next permitted address only after a connection failure. Private and other non-public networks require an explicit operator allowlist. The hosted API omits relay endpoint IDs from access logs and uses a single route label for relay request metrics.

## Retention and privacy

- Standalone and distributed servers prune native registrations daily, 30 days after recorded expiry or 210 days after enrollment when no expiry is recorded. If a device returns after cleanup, it must opt in again. Browser Web Push keeps its existing expiry behavior.
- The hosted relay expires active mappings 180 days after registration and limits the delivery TTL to 24 hours. Publish the distinction between live Valkey keys and operator-managed backup retention.
- The public privacy policy describes the data held by the selected server, the hosted relay and delivery providers, and how users remove a registered device.

## Notification onboarding

From My Scans, users can reach a single alert setup with a browser choice and phone installation guidance. Browser setup asks for permission on the current device and selects the channel after enrollment. Phone guidance offers Home Screen installation while signed app distribution is pending. Pushover and ntfy remain available under other notification options.

## Android release configuration follow-up

Official signed Android releases must include the registered Firebase Android client and hosted relay origin so phone notification enrollment is available. Releases must fail clearly when configuration is missing or belongs to a different Android package; pull request debug builds remain usable without production configuration. Operators configure the Firebase app and hosted relay separately.

## Android-only hosted relay

The relay can be enabled with a Firebase App ID for either platform independently. It rejects registration for an unconfigured platform, including attestations without an app ID. The hosted deployment requires an image containing the opt-in Firebase dependency and a securely mounted application-default-credentials file.

Ordinary self-hosted deployments must continue using the standard image and chart without Firebase configuration. Publishing the optional relay image must not prevent the standard Helm chart from being published.

Before uploading an Android bundle to Google Play, the release must still be published and its tag must still point to the built commit. A failed Play verification or upload must not prevent GitHub release artifacts from being attached.
