# Compatibility Verification

## Prerequisites

Use a pair of test deployments with coordinated web and API builds. Exercise
root and path-prefixed addresses over HTTPS. Use two synthetic accounts.
Build one shell for each platform and keep those binaries fixed during server
upgrade and rollback.

## Local and CI checks

Run the existing Taskfile commands from the repository root.

```sh
task frontend:test
task frontend:check
task backend:test -- tests/server/test_static.py
task mobile:android:test
task mobile:ios:simulator
```

For a self-hosted prefix build, set `VITE_CAMPLY_BASE_PATH=/camp/trips` on
`task standalone:build`. Forward the full prefix to that deployment with
the prefix stripped at the proxy. The previous release can keep a different
artifact digest, but each digest must carry both the web assets and API.

Run Android platform integration tests in the Android CI/device environment.
Use a macOS runner for the iOS simulator. Signed devices and a test push relay
are required for permission, background delivery, and notification tap checks.

Build or run the hosted WebView candidate with the same app ID using
`CAMPLY_HOSTED_MOBILE_SHELL=1 task mobile:run -- android` or
`CAMPLY_HOSTED_MOBILE_SHELL=1 task mobile:run -- ios`. An existing saved
address is reused, including its path prefix. On Android the candidate needs
a system WebView with multiple profile support. If that support is unavailable,
the local settings screen offers to open the deployment in a browser.
The candidate currently covers normal web sessions and local recovery.
Follow the [hosted Auth0 setup](../../development/MOBILE.md#auth0-in-the-hosted-shell-candidate)
and verify hosted Auth0, password sign-in, and native push before the store
cutover. For Auth0, start sign-in, cancel in the browser, and try again.
Then start sign-in and switch the selected deployment before returning from
the browser. Confirm the previous callback has no effect on the new page.
Test a deployment with only its web Auth0 client and confirm the browser
action opens the selected deployment's sign-in page, including its path
prefix. On Android, also exercise the registered HTTPS callback.
Dispatch the **mobile build** workflow to build the Android and iOS candidates
as CI artifacts.

On macOS, select an iPhone simulator from `xcrun simctl list devices available`,
then run `task mobile:ios:hosted:test IOS_SIMULATOR_UDID=<udid>`.
The manual **mobile build** workflow runs this suite in its iOS candidate
job and runs the Android instrumentation against an emulator. The suites
use synthetic documents for prefixed navigation, recovery, and versioned
WebView commands. Live sign-in and signed push delivery are verified
separately.

With an Android emulator or device attached, run the candidate's deployment
recovery tests with `CAMPLY_HOSTED_MOBILE_SHELL=1 task mobile:android:instrumentation`.
The renderer-exit test uses a loopback fixture and simulates the Android
callback. It verifies that the failed view is detached immediately, the local
screen offers retry, and retry opens a different WebView.
The document replacement test loads a Camply page, visits same-deployment
documentation, and reloads the Camply URL with an unusable response. It checks
that the documentation receives no document token, a late validation cannot
publish readiness, and the unusable response returns to the local retry screen.
The handshake test uses a loopback server without a TLS certificate and
checks that a main-page failure returns to local certificate recovery.
Also load a working Camply page with an invalid-certificate subresource and
verify the resource stays blocked while the page remains open.
The command tests verify version 1 discovery and rejection of stale documents,
unsupported versions, unknown operations, and invalid payloads. Discovery
reports native push unavailable in this candidate. Verify real WebView message
delivery from the deployment's main frame on both platforms before release.

## Release exercise

Run `task release:rehearse-hosted` for the local browser rehearsal. It
builds a packaged frontend for `/camp/trips`, serves it over loopback HTTPS,
and switches between two synthetic release pairs on the same origin and
SQLite database. The test covers password sign-in, campground search,
scan CRUD, recovery from a stale HTML entry, and a committed scan write
whose response is dropped. It checks each pair's revision and confirms
that reload does not replay the write. Use the native exercise below for
device and signed-push evidence.

1. Install the fixed apps. Open the test deployment, sign in, search for a
   campground, and create and edit a scan.
2. Deploy a web/API revision pair with a visible UI change and a changed core
   operation contract. Reload on both platforms. Check that cached prior
   assets recover and the complete scan workflow uses the new revision.
3. Attempt the rollback supported by the test deployment and reload. Verify
   the restored UI and core workflows. Repeat while a page is open across
   the release transition and confirm recovery does not replay scan writes.
4. Simulate an unavailable server and switch to a reachable deployment with
   a path prefix. Verify local recovery controls and session isolation.
5. Exercise push enrollment and alert taps on matching releases. Repeat with
   no shared push capability and verify ordinary web access. Switch account
   and deployment before tapping a pending notification. Verify that an
   external page and a third-party frame cannot invoke device commands.
