# Implementation Plan for the Server-Hosted Mobile Frontend

**Branch**: `mobile-backend-compatibility` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

## Summary

Serve Camply's web UI and API from the selected deployment. Keep a local shell
for server selection, recovery, and device operations. Retain the packaged
Capacitor runtime for trusted local code during migration. Display remote pages
in a separate platform WebView with a narrowly scoped message interface.

## Technical Context

- **Language and platform** — TypeScript/React/Vite, Python/FastAPI, Android
  platform WebView, and iOS WKWebView. Preserve existing app identifiers.
- **Storage** — Migrate the existing server preference. Isolate web sessions
  and device registration state. The design adds no server database tables.
- **Testing** — Vitest and pytest for web and serving contracts. Android
  instrumentation and iOS Simulator tests for navigation and messaging. Signed
  physical devices for push acceptance.
- **Performance** — Load the selected URL directly. Resolve optional
  capabilities after navigation begins. Avoid startup polling or a separate
  compatibility request.

## Constitution Check

- **I** — Deploy matching assets and API together. Recover outdated pages
  without replaying writes. Preserve existing delivery behavior.
- **II** — Validate messages at runtime and type results across web and native.
- **III and V** — Use existing Taskfile and CI entry points. Verify web release
  changes, navigation isolation, and native registration on their target runtimes.
- **IV** — Keep standalone and distributed packaging boundaries. Keep Firebase
  optional on the server and preserve the hosted relay contract.

The design preserves these constraints after review. It adds separate WebView
instances because remote documents and trusted local device operations need
different privileges.

## Implementation Phases

1. **Release behavior** — Keep revalidated HTML and fingerprinted assets.
   Recover a stale document when its entry module or a lazy chunk is missing.
   Coordinate hosted UI and API promotion from a single release deployment
   while keeping Pages preview deployments. Verify API and router paths from
   the same deployment base, including path prefixes. Use the deployment's
   normal browser session and same-origin requests.
2. **App shell** — Reduce the local bundle to settings, recovery, and native
   integration coordination. Migrate the existing server address, discard
   old account session state, and load a separate WebView scoped to the
   selected site. Hold settings outside the remote view. Preserve verified
   external-browser sign-in where required by the deployment's provider,
   with callbacks scoped to the active selection and attempt.
3. **Native push** — Add the [native interface](contracts/native-interface.md).
   Keep device credentials and relay operations in trusted app code. Use the
   web session to register subscriptions on the selected deployment. Reconcile
   enrollment and pending taps against their deployment and account.
4. **Release verification** — Run the [compatibility exercise](quickstart.md)
   before enabling the new shell in the store build. Preserve legacy bundled HTTP
   contracts during the transition. Check new server releases using a fixed
   released shell and new shells against supported older web deployments.

## UI Workflow

Use Impeccable for new or changed UI, including server selection, loading and
connection recovery, and notification entry points. Follow the [Camply design
system](../../DESIGN.md) and platform conventions. Verify the rendered states at
phone sizes, including when the deployment is unreachable and its styles
cannot load.

## Project Structure

- `src/frontend/index.html` and `src/frontend/lib/` own web bootstrap, stale
  asset recovery, and the browser side of the native interface.
- `src/camply/server/static.py`, `src/camply/cli/nginx/server.conf`, and
  `.github/workflows/publish.yaml` own self-hosted serving and hosted promotion.
- `src/android/app/src/main/` and `src/ios/App/App/` own each platform's WebView,
  navigation policy, device operations, and native callback handling.
- `tasks/mobile.yaml` and `.github/workflows/mobile-build.yaml` own native
  build and verification entry points.

## Design Artifacts

- [Research](research.md)
- [State and ownership](data-model.md)
- [Native interface](contracts/native-interface.md)
- [Verification guide](quickstart.md)

### Mobile sign-in handoff

Reuse the existing short-lived, single-use sign-in code. Browser approval requires
a valid cookie session and CSRF validation. Both hosted shells open the selected
deployment's sign-in page and return a state-matched callback to the originating
document. The hosted WebView redeems the code for its own cookie session. Older
shells retain an in-app password form if they cannot open the handoff. For Auth0,
put the choice on Camply's sign-in screen and request fresh authentication through
Universal Login when the camper chooses another account.

Record the approving browser session on the password handoff and issued app
session. Serialize approval and redemption with logout on the browser session
row. Leave existing session rows unlinked. Refresh session authentication when
the web app regains focus so users see revocation from the app.

### In-app browser presentation

Use an iOS web authentication session for sign-in requests with a callback and
Android Custom Tabs for hosted sign-in. Keep the browser's authentication state
so the existing session approval flow can recognize an account. Feed the iOS
session completion and Android intent into the existing state and document
checks. On iOS, cancel the active session when the page or deployment closes.
Verify callback delivery with hosted-shell tests, then exercise success,
cancellation, retry, and deployment switching for both auth modes on devices.
