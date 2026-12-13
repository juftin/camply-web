# Hosted Camply push relay

The relay runs as routes in the hosted Camply API. Only the app distributor enables it. The official native app gets an opaque, VAPID-bound Web Push endpoint from the relay and saves it with whichever Camply server the user selects. That server needs outbound HTTPS for delivery. The selected server and the app must be able to reach each other for registration and notification taps.

## Configure the hosted API

1. Register the release apps you intend to support in your Firebase project. Configure Play Integrity on Android; for iOS, upload the APNs `.p8` key and configure App Attest. Grant the hosted API identity Firebase Cloud Messaging send and Firebase App Check Token Verifier permissions.
2. Use the published `ghcr.io/juftin/camply-web:latest-push-bridge` image, or its versioned `v<version>-push-bridge` equivalent. Standard images omit Firebase Admin. A Python deployment outside the image needs the `camply-web[server,distributed,push-bridge]` extras. Supply these settings only to the hosted API.

| Setting                                                              | Value                                                                                                                                                          |
| -------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `CAMPLY_PUSH_BRIDGE_ORIGIN`                                          | Public HTTPS origin routed to this API, such as `https://camply.rocks`. Setting it enables the relay.                                                          |
| `CAMPLY_PUSH_BRIDGE_IOS_APP_ID`, `CAMPLY_PUSH_BRIDGE_ANDROID_APP_ID` | Allowed Firebase App IDs for signed release builds. Configure at least one; registrations for an unconfigured platform are rejected.                           |
| `CAMPLY_PUSH_BRIDGE_VALKEY_URL`                                      | Optional override for relay storage. Falls back to `CAMPLY_VALKEY_URL`. Use a persistent Valkey database with an eviction policy that preserves subscriptions. |
| Firebase application default credentials                             | Hosted API service identity or securely injected ADC credentials.                                                                                              |

The regular `/api/*` proxy includes these routes. Forward the raw body, request method, `Authorization`, `Content-Encoding`, and `TTL`. On the public ingress, rate-limit registration and enforce an 8 KiB body cap on `/api/push/v1/register` and a 4 KiB cap on `/api/push/v1/push/*`. Keep full endpoint identifiers, authorization headers, and bodies out of access logs and telemetry. The relay also enforces request limits in the API.

For the Helm chart, `backend.firebaseCredentialsSecret` can name an existing Kubernetes Secret with a `credentials.json` key containing the Firebase service-account JSON. The chart mounts it read-only in the backend container and sets `GOOGLE_APPLICATION_CREDENTIALS`. Use a secret manager to create the Secret; do not store credentials in chart values or Git. Workload identity can supply application-default credentials instead, without this setting.

Build the mobile app with `VITE_CAMPLY_PUSH_BRIDGE_URL` set to the public origin above. Users select their own Camply server in the app. See [mobile builds](../../docs/development/MOBILE.md#native-push-builds).

## Wire contract

- `POST /api/push/v1/register` takes the FCM token, platform, one-time App Check token, and the selected server’s VAPID public key. It returns an opaque `endpoint` and a device-only `revoke_token`. The relay stores the provider token in Valkey and expires endpoint records after 180 days.
- `POST /api/push/v1/push/{id}` accepts an RFC 8291 binary ciphertext and verifies the VAPID signature, the configured public origin as audience, expiry, and registered public key. The relay accepts up to 2,900 bytes of ciphertext to fit the FCM/APNs envelope and caps the delivery TTL at 24 hours. Android receives data-only `p`. iOS receives `p` with a generic mutable alert.
- Status 201 means Firebase accepted delivery. Invalid sender authorization returns 403, expired endpoints 410, oversized ciphertext 413, and quotas 429 with `Retry-After`. Delivery quotas apply per FCM device token across its subscriptions. Registration is also rate-limited.
- `GET` and `DELETE` on that endpoint authenticate with `Authorization: Bearer <revoke_token>`. The native app uses them to check or revoke a registration. Self-hosted servers receive only the endpoint and receiver encryption material.

## Data retention

| Data                                       | Retention                                                                                                                                                                                          |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Relay registration in Valkey               | Expires 180 days after issuance. Successful revocation or an upstream unregistered response removes the affected mapping earlier.                                                                  |
| Subscription on the selected Camply server | Daily maintenance deletes native rows 30 days after recorded expiry, or 210 days after enrollment when expiry was never recorded. Removing the device deletes its server subscription immediately. |
| Queued ciphertext                          | The relay forwards ciphertext to the delivery provider without persisting it. The requested provider delivery window is capped at 24 hours.                                                        |
| Rate limits and invalid-token cache        | Registration counters expire after 2 minutes. Delivery quota counters expire after 1 minute or 24 hours. Invalid-token markers expire after 24 hours.                                              |
| Logs and telemetry                         | Camply suppresses sensitive relay request details in its access logs and request telemetry. Apply the same controls at external ingress and document the actual log retention for the deployment.  |
| Valkey backups                             | The live-key expiry does not remove historical backup copies. Document the deployed backup and snapshot expiry separately and restrict access to those copies.                                     |

Run the relay tests with `task mobile:push-bridge:test`. Before enabling the relay for users, exercise the same signed Android and iOS builds against the hosted service and a separate self-hosted instance.
