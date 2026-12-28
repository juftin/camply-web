# Native Interface Version 1

The remote page loads as the deployment's standard web UI. It can request
capabilities after it loads. No response or no shared version means the web
UI continues without native commands.

## Messages

Each request has a version, request ID, named operation, and validated
operation payload. Replies echo the request ID and return an operation-specific
result or a stable error code. The app binds requests and replies to the
active document and cancels them upon navigation or server switch.

The hosted shell exchanges JSON strings. A version 1 discovery request has
`version: 1`, a `requestId` of 1–64 ASCII letters, digits, underscores or
hyphens, the current `documentId`, `operation: "capabilities"`, and
`payload: {}`. The shell sets `window.camplyNativeDocument` and dispatches
`camply-native-ready` after the deployment document finishes loading. The
token binds messages to that document and changes on a new document load.

Android uses `window.camplyNative.postMessage` and delivers replies through
its `message` event. iOS uses
`window.webkit.messageHandlers.camplyNative.postMessage` and resolves the
reply through its promise. A successful reply contains `requestId` and
`result: { version: 1, nativePush: boolean }`. The shell advertises native
push when the relay origin, Firebase configuration, and push listener are ready.
The shell returns `STALE_DOCUMENT`, `UNSUPPORTED_VERSION`,
`UNSUPPORTED_OPERATION`, or `INVALID_PAYLOAD` in the reply's `error`
field when it can identify the request. The web client treats an absent
transport, missing reply, or failed negotiation as unavailable. Discovery is
optional and does not gate application startup.

| Operation                      | Behavior                                                                                                                                                                                                                                                                           |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Discover capabilities          | Return the supported version and whether native push can be configured on this installation. This operation needs no user credentials.                                                                                                                                             |
| Prepare push enrollment        | Validate the active account context and a user-initiated request. Obtain permission and prepare a device subscription in trusted code. Return only the public subscription fields required for the selected server's existing authenticated write and a short-lived enrollment ID. |
| Commit or abort enrollment     | Commit after verifying that the current account owns the corresponding server subscription. Revoke prepared relay state on abort or expiry. Reject stale enrollment IDs.                                                                                                           |
| Remove or reconcile enrollment | Match the active deployment and authenticated account to the existing registration. Revoke durably when removed. Preserve the server's removal decision during renewal.                                                                                                            |
| Consume pending tap            | Deliver only a recognized in-deployment scan route for the current account, deployment, and registration generation. Consume it once.                                                                                                                                              |

Reject unsupported versions and operations, invalid payloads, stale requests,
and messages from other origins or frames. Do not expose arbitrary plugin
calls, network requests, preferences, token storage, or navigation. Verify
current account ownership using the authenticated deployment session before
committing enrollment or releasing account-specific navigation. Keep the
relay secret and attestation credentials inside trusted code.

### Hosted push enrollment

The web client enables the hosted controls after version 1 capability
discovery reports `nativePush: true`. The client sends `preparePush` with
the current `accountId` and deployment's `vapidKey`. The prepared reply
provides an `enrollmentId`, `endpoint`, `p256dh`, `auth`, `deviceLabel`,
and, for replacement, `replaceSubscriptionId`. The web client creates a new
subscription through the existing authenticated write or stages a replacement
through `POST /api/me/web-push/subscriptions/stage-replacement`. A staged
replacement stays inactive and the prior subscription keeps delivering.
After the write, the client sends `commitPush` with the account, enrollment,
and resulting `subscriptionId`.

Shells with interrupted-enrollment recovery also provide
`preparedSubscriptionId`. The client sends it as `subscription_id` with
the authenticated subscription write. After a reload the shell can look
up that ID, verify the saved endpoint and account, and resume an enrollment
whose server write succeeded before native commit.

On failure the client sends `abortPush` with the account and enrollment ID.
An abort reply of `{ok: true}` confirms that revocation was recorded by the
app and that the corresponding new server row can be removed. The app
retries a relay revocation that did not complete. An
ambiguous commit reply does not trigger automatic deletion. Subscription
writes and deletions include `expected_account_id` so an account switch
causes the server to reject a pending request.

`GET /api/me/web-push/subscriptions/{id}` with `expected_account_id` is the
authenticated ownership check for a registered or staged subscription.
After native commit, the web client calls
`POST /api/me/web-push/subscriptions/{id}/confirm-replacement` to activate
the staged row and retire its predecessor in one transaction. Confirmation
can be retried if its response is lost. If the prior row was already removed,
the replacement stays inactive. The native implementation retains the prior
relay until it verifies that the predecessor was removed.

`reconcilePush` checks the account's registration and returns its
`subscriptionId`, or null. If confirmation is still pending, it returns
the prior ID and `pendingSubscriptionId` so the web client can retry the
confirmation. After a successful server deletion, the client sends
`removePush` with the account and subscription ID to retire the relay.
Ownership checks use only the selected deployment's HTTPS API with its
WebView session cookie or the current web access token. Native requests
decline redirects and use isolated HTTP clients. The shell enables these
commands when native push capability is available.

The shell queues previous-deployment relay revocations when opening a
different server address. `syncPushAccount` verifies the authenticated
account, retires other account enrollments for that deployment, and checks
its unfinished preparations. `retirePushAccount` queues revocation of the
verified account before sign-out. Revocations retry without the previous
deployment's credentials and without delaying navigation. An expired
preparation is discarded when the ownership lookup confirms it never
became a server subscription. A verified write can still be recovered.

The native bridge accepts account retirement while another push command is
pending. Once the shell verifies the account, it invalidates the older
operation and saves revocations before returning. If the relay later
creates a registration for that older operation, the shell saves it for
revocation without returning it to the web document.

Native alert payloads carry the server subscription ID and relay
registration ID inside the encrypted message. The shell holds the tap
until an authenticated document can call `consumePushTap`. It releases
only a supported route whose IDs match the current deployment and
account's active enrollment. A missing, replaced, or expired registration
leaves the current page in place. The shell consumes each tap once.

## Hosted browser sign-in handoff

The candidate exposes the separate `camplyAuth0` channel for the hosted
Auth0 flow. It accepts the version 1 `openAuth0` operation with the active
document ID and a URL for Auth0 authorization or logout. The shell checks
the HTTPS provider and native client against the selected deployment's
public authentication configuration, using a request that does not follow
redirects. The request uses the registered Camply callback scheme or, on
Android, the registered Camply HTTPS App Link when advertised by the
deployment. A sign-in attempt accepts only the callback URL it started with.

The version 1 `openBrowserSignIn` operation takes an empty payload and opens
`auth` under the selected deployment's base URL in the system browser. It
supports ordinary browser sign-in when the app cannot use the deployment's
mobile Auth0 configuration. The browser owns that session.

The shell delivers a matching sign-in callback once as a
`camply-auth0-callback` event in the initiating document. Once a document
is replaced or a deployment is closed, its callback is discarded. The
deployment's existing Auth0 client validates the response and completes the
exchange. The handoff carries the authorization response between the
browser and the current WebView without transferring an app-held bearer
or refresh token.

For session authentication, version 1 `openSessionSignIn` uses the same
`camplyAuth0` channel and active document ID. Its payload carries `state`
and `challenge`. The shell constructs the browser URL under the selected
deployment's `auth` path. A matching callback is delivered once as a
`camply-session-callback` event to the initiating document, within ten
minutes. Document replacement or deployment closure discards the callback.
The WebView redeems the handoff code for a separate cookie session.
