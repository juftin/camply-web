# Tasks for the Server-Hosted Mobile Frontend

## Phase 1 — Setup

- [x] T001 Record the release topology, mobile build entry points, and verification prerequisites in `research.md` and `quickstart.md`.

## Phase 2 — Foundations

- [x] T002 Add a synthetic stale-entry and lazy-chunk recovery regression in `src/frontend/test/entry-recovery.test.ts`.
- [x] T003 Implement explicit document reload recovery before the web bundle starts in `src/frontend/index.html`.
- [x] T004 [P] Cover root and prefixed asset, API, router, and auth callback paths in `tests/server/test_static.py`, `src/frontend/App.test.tsx`, and `src/frontend/lib/api.test.ts`. Align the Vite build and API client with the router and callback's existing deployment base.

## Phase 3 — US1. Ship web changes without a mobile release

- [x] T005 [US1] Test cached entry revalidation for the initial URL and deep links in `tests/server/test_static.py` and `tests/cli/test_nginx_smoke.py`. Preserve revalidation for HTML and immutable caching for fingerprinted assets in `src/camply/server/static.py` and `src/camply/cli/nginx/server.conf`.
- [ ] T006 [US1] Verify a shared immutable source revision for the hosted UI and API before promoting the release in `.github/workflows/publish.yaml`. Preserve the Pages preview workflow and document the actual hosted promotion and matched rollback in `docs/operations/RELEASES.md`.
- [ ] T007 [US1] Exercise stale page recovery and the core workflows across a coordinated upgrade and rollback in `quickstart.md` with the same built iOS and Android shells. This release-level check depends on T011 and T012.

## Phase 4 — US2. Connect and recover without a web page

- [ ] T008 [P] [US2] Add Android platform regression coverage for preference migration, selected-site navigation, external navigation, late results, and recovery in `src/android/app/src/androidTest/java/com/juftin/camply/MainActivityTest.java`.
- [ ] T009 [P] [US2] Add iOS simulator coverage for preference migration, navigation policy, and recovery in `src/ios/App/Tests/`.
- [x] T010 [US2] Build the installed settings and recovery UI through `tasks/mobile.yaml` and a dedicated local entry under `src/frontend/`. Migrate the valid HTTPS address and preserve the path prefix from `camply-mobile-server`.
- [x] T011 [US2] Embed a separate deployment WebView and connect local settings, timeout and TLS recovery, and session isolation in `src/android/app/src/main/java/com/juftin/camply/MainActivity.java` and companion classes.
- [ ] T012 [US2] Embed the deployment WKWebView and equivalent recovery and isolation in `src/ios/App/App/SceneDelegate.swift` and companion classes.
- [ ] T013 [US2] Verify password and hosted Auth0 login on both platforms. Where a provider requires the system browser, implement a one-use, selection-bound handoff to the selected site's web session in `src/frontend/components/MobileAuthCallback.tsx` and the relevant routes in `src/camply/server/routers/`. Preserve the existing native bearer and browser entry points.

## Phase 5 — US3. Keep native alerts optional across releases

- [ ] T014 [P] [US3] Add web capability, abort, reconcile, and incompatibility tests in `src/frontend/lib/native-web-push.test.ts`.
- [ ] T015 [P] [US3] Add native tests in `src/android/app/src/androidTest/` and `src/ios/App/Tests/` for third-party frames, stale documents, rejected messages, enrollment ownership, and stale notification taps.
- [ ] T016 [US3] Implement the origin- and frame-scoped message handlers in the new Android and iOS WebView hosts. Return no bridge capability on devices without a safe message transport.
- [ ] T017 [US3] Route the web side of enrollment, server subscription CRUD, and reconciliation through the versioned interface in `src/frontend/lib/native-web-push.ts` and `src/frontend/components/WebPushSettings.tsx`. Keep relay tokens and durable revocations in trusted app code.
- [ ] T018 [US3] Bind successfully received notifications and pending taps to deployment, account, and registration generation in `src/android/app/src/main/java/com/juftin/camply/WebPushService.kt`, `src/ios/App/App/WebPushCryptoPlugin.swift`, and `src/frontend/components/NativePushNavigation.tsx`. Require current ownership before consuming the route.

## Phase 6 — Release verification

- [ ] T019 Run the native tests and simulator builds through `.github/workflows/mobile-build.yaml`. Verify the two upgrade directions and missing-native-support paths in `quickstart.md`.
- [ ] T020 Verify signed push delivery, permission handling, background delivery, and taps on physical Android and iOS devices using `quickstart.md`.
- [ ] T021 Document the supported shell and native capability versions, one-time upgrade, and deployment guidance in `docs/operations/RELEASES.md` and reflect completed work in `docs/CHECKLIST.md`.

## Dependencies and execution order

Asset recovery can ship independently. T004 and T005 support the deployment
work in T006. Android and iOS test setup can proceed independently, then T011
and T012 share the local shell from T010. Finish T013 before accepting T007 on
the hosted deployment. The bridge depends on the separate WebViews. Native
enrollment and taps depend on the bridge and precede release verification.

## Implementation strategy

Validate the server release and core web workflows first. Add native push
through the scoped interface before replacing the existing store build.

## Verification status

- T002 and T003 passed the fail-then-pass regression, the complete frontend
  suite, frontend lint and type checks, and the standalone production build.
- T005 passed the standalone static-serving tests and the cache checks
  against the packaged Nginx template in a local Nginx process. The
  Docker-based proxy smoke still needs a Docker runtime.
- T004 passed API and app tests under `/camp/trips/` and static-serving and
  packaging tests. A 390 px Chromium run of the built release verified
  prefixed requests for the app, assets, synthetic API, and bundled docs.
- T006 now packages source revision metadata and provides a manually
  dispatched staging verification in `.github/workflows/publish.yaml`.
  Production still needs a paired origin and traffic switch before the
  current Pages publication can be retired.
- The cutover still needs paired hosted promotion, a separate deployment
  WebView on each platform, and native login and push verification. This Linux
  workspace has no Xcode, Java, Android SDK, or usable Docker runtime on PATH.

## Phase 7: Convergence

- [x] T022 CRITICAL: Add a hosted candidate verification task to `tasks/release.yaml` and use it from `.github/workflows/publish.yaml`, with a release-workflow regression test, per Constitution III (missing)
- [ ] T023 Promote the hosted UI and API from one verified immutable release, retire independent production Pages promotion after the traffic switch, and verify matched rollback while preserving PR previews per FR-001 and T006 (contradicts)
- [ ] T024 Build the local settings and recovery entry, migrate the saved HTTPS deployment, and load its path directly in separate Android and iOS WebViews. Cover timeout, certificate, and unusable-page recovery on both platforms per FR-001, FR-003, T008–T012 (missing)
- [ ] T025 Verify browser session and hosted Auth0 sign-in in both WebViews, implement the selection-bound sign-in handoff where required, and test that switching hosts or path prefixes isolates session data and discards late results per FR-004, SC-002, and T013 (partial)
- [x] T026 Distinguish uncertain scan-write outcomes from definite failures, direct users to check the saved scan before retrying, and cover interrupted writes and reload without mutation replay per FR-002 and US1/AC2 (partial)
- [ ] T027 Implement the versioned native interface, gate capability use, and verify denial for wrong origins, third-party frames, stale documents, and invalid commands without blocking ordinary web access per FR-005, FR-006, and T014–T017 (missing)
- [ ] T028 Bind native push enrollment and consumed alert routes to deployment, account, and registration generation, and verify that mismatched or stale taps fall back without navigating or using the active account's credentials per FR-007, SC-003, SC-004, and T018 (partial)
- [ ] T029 Exercise Android and iOS compatibility in CI, including the simulator checks and both app/server upgrade directions, and record signed-device push enrollment, background delivery, and tap verification per FR-008 and T019–T020 (partial)
- [ ] T030 Run and record the core workflow exercise through one server upgrade and rollback using the same installed iOS and Android builds and no store submissions per SC-001 and T007 (missing)
- [x] T031 Verify that the staged HTML entry actually served to clients belongs to the expected API revision, including rejection of a stale entry when the release sidecar is current, per FR-001, FR-002, and T006 (partial)
- [ ] T032 Publish the basic web support window and separate native feature compatibility rules, document the one-time app migration, and update the release checklist per FR-008 and T021 (partial)

The paired-release cutover can now disable independent production Pages
publication while keeping PR previews. T023 stays open until a paired hosted
origin can be verified and production traffic switched. The local HTTPS
verification accepted the built wheel's stamped entry and rejected stale HTML
served alongside the current release files.

## Phase 8: Convergence

- [ ] T033 Build and verify separate Android and iOS deployment WebViews with the local settings and recovery entry, migrated HTTPS preferences, direct path-prefixed startup, and timeout, TLS, and unusable-page recovery per FR-001, FR-003, and T024 (missing)
- [ ] T034 Stage a paired web and API digest, verify the staged and public URLs, complete the authorized production traffic switch, set the paired publication mode, and verify matched rollback with PR previews intact per FR-001 and T023 (partial)
- [ ] T035 Verify password and hosted Auth0 sign-in on both platforms, add the one-use browser handoff where required, and test session isolation and stale callback rejection when switching hosts or prefixes per FR-004, SC-002, and T025 (partial)
- [ ] T036 Implement the versioned native interface with capability negotiation and origin, main-frame, document, and command checks, with tests for denied commands and ordinary web access when the interface is unavailable per FR-005, FR-006, and T027 (missing)
- [ ] T037 Bind push enrollment and pending taps to the selected deployment, account, and registration generation, and test safe handling of stale or mismatched alerts per FR-007, SC-003, SC-004, and T028 (partial)
- [ ] T038 Run the compatibility matrices in both upgrade directions on Android and iOS, restore the iOS simulator checks, and record signed-device push enrollment, background delivery, and tap results per FR-008 and T029 (partial)
- [ ] T039 Record one server upgrade and supported rollback using the same installed Android and iOS builds and verify the core web workflows after each reload per SC-001 and T030 (missing)
- [ ] T040 Publish separate core web and native feature support windows, the one-time mobile migration guide, and the updated release checklist per FR-008 and T032 (partial)

The hosted mobile candidate now has the local settings entry and separate
deployment views on both platforms. Android policy tests and the candidate
APK build passed. Browser tests cover saved address migration and local failure
recovery. The iOS assets synced, but this workspace has no Xcode. The manual
mobile build workflow provides an iOS Simulator build path. Keep T024 and
T033 open until the candidate runs on both platforms and native recovery is
verified there.

## Phase 9: Convergence

- [ ] T041 Build the iOS candidate on macOS and run both native WebViews through saved-address migration, path-prefixed startup, local settings, timeout, TLS, and unusable-page recovery per FR-001, FR-003, SC-002, and T033 (partial)
- [ ] T042 Return to the local recovery screen when the Android deployment WebView renderer exits. Safely discard the terminated view and verify retry creates a fresh view without replaying a write per FR-003 and SC-002 (missing)
- [ ] T043 Verify a live paired deployment digest, complete the authorized hosted traffic switch, confirm production Pages promotion is retired while PR previews continue, and verify matched rollback per FR-001 and T034 (partial)
- [ ] T044 Validate password and hosted Auth0 sign-in in the native candidates, implement the selection-bound browser handoff where required, and test session and callback isolation across host, path, and account changes per FR-004, SC-002, and T035 (partial)
- [ ] T045 Implement capability negotiation and the versioned native command interface, with denial tests for external origins, child frames, stale documents, and invalid commands, plus ordinary web access when the interface is absent per FR-005, FR-006, and T036 (missing)
- [ ] T046 Bind native push enrollment and notification tap delivery to deployment, account, and registration generation. Verify mismatched and stale taps return to a safe screen without consuming an active account's credentials per FR-007, SC-003, SC-004, and T037 (partial)
- [ ] T047 Run the native compatibility matrix in both upgrade directions and record signed iOS and Android push enrollment, background delivery, and tap verification per FR-008 and T038 (partial)
- [ ] T048 Record one coordinated upgrade and rollback and the core workflow results using the same installed iOS and Android binaries without store submissions per SC-001 and T039 (missing)
- [ ] T049 Publish separate web and native capability support windows, one-time migration instructions, and the updated release checklist per FR-008 and T040 (partial)

For T042, the Android renderer callback now detaches and destroys the failed
view before dismissing it. Browser checks confirm the local alert and explicit
retry. The Android instrumentation APK compiles a simulated callback test that
checks the replacement WebView. Keep T042 open until that test runs on an
attached Android device or emulator.

## Phase 10: Convergence

- [ ] T050 Run the compiled Android renderer-recovery instrumentation on a device or emulator. Confirm immediate detachment, actionable local recovery, a fresh view on explicit retry, and no automatic replay of an interrupted scan write per FR-002, FR-003, SC-002, and T042 (partial)
- [ ] T051 Build the iOS candidate on macOS and verify migrated-address startup and timeout, certificate, and unusable-page recovery on both native platforms per FR-001, FR-003, SC-002, and T041 (partial)
- [ ] T052 Verify a live paired deployment revision, perform the authorized hosted cutover, and check rollback of that pair and continued Pages previews per FR-001 and T043 (partial)
- [ ] T053 Complete the hosted Auth0 browser handoff and verify password sign-in, callback ownership, and deployment and account isolation on both native platforms per FR-004, SC-002, and T044 (partial)
- [ ] T054 Implement the versioned native command interface with capability discovery and validation of origin, frame, document, and commands. Run denial and ordinary-browser compatibility tests per FR-005, FR-006, and T045 (partial)
- [ ] T055 Bind push enrollment and tap consumption to the active deployment, account, and registration. Test safe fallback for stale and mismatched alerts per FR-007, SC-003, SC-004, and T046 (partial)
- [ ] T056 Run supported app/server combinations in both upgrade directions and record signed-device push enrollment, background delivery, and notification tap results per FR-008 and T047 (partial)
- [ ] T057 Record a coordinated server upgrade and rollback and core workflow results using the same installed iOS and Android builds with zero store submissions per SC-001 and T048 (missing)
- [ ] T058 Publish separate web and native capability support windows and the one-time mobile migration instructions, then update the release checklist per FR-008 and T049 (partial)

For T016 and T054, the Android and iOS candidate sources implement version 1
capability discovery over their separate deployment WebViews. The shell checks
the selected origin, path, main frame, and document before dispatching a request.
Discovery reports native push unavailable until the enrollment lifecycle is
implemented. Browser tests cover absent transport, missing replies, mismatched
request IDs, and an unsupported version. Android unit tests cover frame,
origin, and prefix decisions. The candidate and instrumentation APKs build
locally. Runtime messaging tests still need an Android device or emulator and
an iOS simulator.

## Phase 11: Convergence

- [ ] T059 CRITICAL: Scope Camply document validation to each main-frame navigation in both deployment WebViews. Give a successfully loaded non-Camply replacement at the selected address actionable local recovery, and deny command access to other documents under the same prefix. Cover replacement after initial success and stale validation callbacks per FR-003, FR-006, US2/AC2, and T051–T054 (contradicts)
- [ ] T060 Verify the staged and public hosted UI and API against one immutable revision, complete the authorized traffic switch, and verify paired rollback and continued Pages previews per FR-001, US1/AC1, and T052 (partial)
- [ ] T061 Complete the selection-bound, one-use hosted Auth0 browser handoff and verify password sign-in, stale callback denial, and host, path, and account isolation on Android and iOS per FR-004, SC-002, and T053 (partial)
- [ ] T062 Run native recovery checks on both platforms for migrated HTTPS addresses, path-prefixed startup, settings, timeout, TLS failure, unusable pages, and renderer exit. Verify explicit retry creates a fresh view and does not replay an interrupted scan write per FR-002, FR-003, SC-002, and T050–T051 (partial)
- [ ] T063 Run real WebView messaging tests on Android and iOS for current-document capability replies, wrong origin and child-frame denial, stale documents, and invalid or unsupported messages. Verify normal web access when discovery is unavailable per FR-005, FR-006, SC-004, and T054 (partial)
- [ ] T064 Connect hosted notification settings to versioned discovery and implement prepare, commit, abort, removal, and reconciliation for eligible signed-in accounts. Keep device credentials and relay operations in trusted app code and test disabled, incompatible, and failed enrollment paths per FR-005, FR-007, SC-003, and T017 (missing)
- [ ] T065 Bind pending native alert taps to the selected deployment, authenticated account, and registration generation. Verify once-only consumption and safe fallback for stale or mismatched alerts without requesting data with the active account’s credentials per FR-004, FR-007, SC-004, and T055 (partial)
- [ ] T066 Record core workflow results after a coordinated server upgrade and supported rollback with the same installed Android and iOS builds and zero store submissions per SC-001, US1/AC1–AC3, and T057 (missing)
- [ ] T067 Run the supported app and server combinations in both upgrade directions, including unavailable native push, and record signed Android and iOS permission, enrollment, background delivery, and tap results per FR-008, SC-003, and T056 (partial)
- [ ] T068 Document the core web support window and separate native capability support combinations, publish one-time app migration instructions, and update the release checklist per FR-008 and T058 (partial)

For T059, both native hosts validate every completed Camply main-frame
document and ignore validation results from superseded navigations. Bundled
documentation stays browsable after connecting, with no native commands.
Android unit tests passed and both the candidate and the instrumentation APK
built. Running the Android replacement and recovery test and verifying the
iOS implementation still require their target runtimes.

For T068, the release guide documents the one-time migration, separate
compatibility criteria, and release gates. Record and publish the exact
supported build combinations after T066 and T067.

## Phase 12: Convergence

- [x] T069 CRITICAL: Keep rejecting all invalid certificates on Android, and show local certificate recovery for main-frame failures while keeping a usable Camply page open after a failed subresource. Cover the certificate callback and main-frame handshake error paths per FR-003, US2/AC2, SC-002, and T062 (contradicts)
- [ ] T070 Implement the one-use, selection-bound browser sign-in handoff for hosted Auth0 and verify password sign-in, stale callback rejection, and credential isolation across hosts, prefixes, and account switches per FR-004, US2/AC1 and AC3, SC-002, and T061 (partial)
- [ ] T071 Verify the staged and public hosted UI and API against the same immutable revision, complete the authorized traffic switch, and confirm a matched rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T060 (partial)
- [ ] T072 Run the Android document replacement, stale validation, and renderer recovery instrumentation, and add and run iOS Simulator checks for the same behaviors. Verify saved-address migration, path-prefixed startup, timeout and certificate recovery, reachable local settings, and explicit retry without scan-write replay per FR-002, FR-003, SC-002, T059, and T062 (partial)
- [ ] T073 Verify capability discovery through real Android and iOS WebViews and test rejection of wrong origins, child frames, stale documents, and invalid messages. Verify ordinary web access when negotiation is unavailable per FR-005, FR-006, SC-004, and T063 (partial)
- [ ] T074 Wire hosted notification settings to capability discovery and complete the authenticated prepare, commit, abort, removal, and reconciliation flow in trusted app code, including incompatible and failed enrollment coverage per FR-005, FR-007, US3/AC1 and AC2, SC-003, and T064 (missing)
- [ ] T075 Require matching deployment, account, and registration generation before releasing a pending native alert route. Verify once-only consumption and safe fallback for a stale or mismatched alert per FR-004, FR-007, US3/AC3, SC-004, and T065 (partial)
- [ ] T076 Run the same installed Android and iOS builds through a coordinated server upgrade and rollback, recording sign-in, campground search, scan operations, stale-page recovery, and zero new app builds or store submissions per FR-001, FR-002, SC-001, and T066 (missing)
- [ ] T077 Run supported app and server combinations in both upgrade directions and record signed-device permission, enrollment, background delivery, and tap results on both platforms, including successful core workflows without shared native push per FR-008, SC-003, and T067 (partial)
- [ ] T078 Publish the exact verified core web support window and native capability combinations in the existing migration guide and release checklist before enabling the hosted shell in store builds per FR-008, plan phase 4, and T068 (partial)

T069 passed the Android unit tests for pending-page certificate matching and
main-frame handshake errors. The shell rejects every failed certificate and
stops classifying subresource errors as page failures after the document
commits. The candidate and instrumentation APKs built. Run the loopback TLS
handshake test on an Android device or emulator as part of T072.

## Phase 13: Convergence

- [ ] T079 Implement the one-use hosted Auth0 browser handoff bound to the active deployment and sign-in attempt. Verify password sign-in and rejection of stale callbacks and prior-deployment credentials on both native platforms per FR-004, US2/AC1 and AC3, SC-002, and T070 (partial)
- [ ] T080 Verify the staged and public hosted UI and API against one immutable revision, perform the authorized traffic switch, and verify paired rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T071 (partial)
- [ ] T081 Run the Android certificate handshake, blocked-subresource, document replacement, and renderer recovery cases on a device or emulator. Add and run iOS Simulator coverage for migrated-address startup, path-prefixed navigation, TLS, timeout, and unusable-page recovery. Verify explicit retry without scan-write replay per FR-002, FR-003, SC-002, T069, and T072 (partial)
- [ ] T082 Run capability discovery and command denial tests through both native WebViews. Exercise external origins, child frames, stale documents, and malformed commands, and verify ordinary web use when negotiation is unavailable per FR-005, FR-006, SC-004, and T073 (partial)
- [ ] T083 Connect hosted notification settings to capability negotiation and implement authenticated prepare, commit, abort, removal, and reconciliation with credentials and revocation retained in trusted app code. Test incompatible and failed enrollment per FR-005, FR-007, SC-003, and T074 (missing)
- [ ] T084 Require matching deployment, authenticated account, and registration generation before releasing a pending alert route. Test single consumption and safe fallback for stale or mismatched alerts per FR-004, FR-007, SC-004, and T075 (partial)
- [ ] T085 Record one paired server upgrade and supported rollback with the same installed Android and iOS builds, including sign-in, campground search, complete scan workflows, stale page recovery, and zero app builds or store submissions per FR-001, FR-002, SC-001, and T076 (missing)
- [ ] T086 Run supported upgrade pairings in both directions, verify graceful operation without shared push, and record signed-device permission, enrollment, background delivery, and alert tap results per FR-008, SC-003, and T077 (partial)
- [ ] T087 Publish the verified web support window and separate native capability combinations in the existing migration guide and release checklist before enabling the hosted shell in store builds per FR-008, plan phase 4, and T078 (partial)

For T079, the hosted candidates now use the deployment's advertised native
Auth0 client and open the system browser only after checking its URL against
the selected deployment's authentication configuration. A matching
authorization response can return once to the document that initiated the
attempt. The existing password and bundled sign-in paths retain their
runtime entry points. The hosted candidate uses the registered
`com.juftin.camply://auth/callback` scheme. Leave T079 open until live
Auth0 and password sign-in, callback isolation, and account and deployment
switches are verified on both native platforms.

## Phase 14: Convergence

- [x] T088 CRITICAL: Keep a usable sign-in path when an otherwise valid Auth0 deployment omits the optional native client ID. Handle unsupported mobile Auth0 configuration with a clear route to the selected deployment's ordinary browser sign-in, and verify compatibility with existing registered HTTPS mobile callbacks per FR-001, FR-004, FR-005, US2/AC1, and T079 (contradicts)
- [ ] T089 Build the hosted iOS candidate with Xcode and verify the implemented Auth0 handoff and password sign-in on both native platforms. Cover browser cancellation, retry, one-use callbacks, and session isolation during host, prefix, and account switches per FR-004, US2/AC1 and AC3, SC-002, and T079 (partial)
- [ ] T090 Verify staged and public frontend and API revisions, perform the authorized paired production cutover, and confirm matched rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T080 (partial)
- [ ] T091 Run the Android recovery instrumentation on a device or emulator and add and run equivalent iOS Simulator coverage. Verify migrated-address startup, path-prefixed navigation, handshake and subresource failure handling, stale navigation, document replacement, renderer recovery, and retry without scan-write replay per FR-002, FR-003, SC-002, and T081 (partial)
- [ ] T092 Verify capability discovery and command denial in both native WebViews. Cover wrong origins, child frames, stale documents and malformed requests, and verify ordinary web access when discovery is unavailable per FR-005, FR-006, SC-004, and T082 (partial)
- [ ] T093 Implement hosted push enrollment over the versioned interface. Connect notification settings to capability discovery and verify prepare, commit, abort, removal, and reconciliation with eligible authenticated accounts and trusted retention of relay credentials per FR-005, FR-007, SC-003, and T083 (missing)
- [ ] T094 Validate deployment, account, and registration generation before releasing a pending alert route. Verify one-time consumption and safe fallback for stale or mismatched alerts per FR-004, FR-007, SC-004, and T084 (partial)
- [ ] T095 Record one coordinated upgrade and supported rollback with fixed Android and iOS builds, including sign-in, campground search, scan workflows, stale-page recovery, and zero app rebuilds or store submissions per FR-001, FR-002, SC-001, and T085 (missing)
- [ ] T096 Run both upgrade directions and record signed-device push permission, enrollment, background delivery, and tap results. Verify normal workflows when native push is unavailable per FR-008, SC-003, and T086 (partial)
- [ ] T097 Publish the verified core web support window and separate native capability combinations in the existing migration guide and release checklist before enabling the hosted shell in store builds per FR-008, plan phase 4, and T087 (partial)

T088 adds a browser sign-in action for unsupported mobile configurations.
The shell opens `auth` under the selected deployment's base URL. Android
accepts the configured Camply HTTPS App Link only for the matching attempt.
Frontend and Android unit tests passed, and the candidate and instrumentation
APKs built. Verify the actual browser launch and HTTPS callback on an Android
device, and build and verify the iOS browser fallback, under T089.

## Phase 15: Convergence

- [ ] T098 Build the iOS candidate with Xcode and run Auth0 and password sign-in on both native platforms. Verify browser fallback for a prefixed deployment without a mobile client, Android HTTPS App Link delivery, cancellation, and stale callback and session isolation across deployment and account switches per FR-004, US2/AC1 and AC3, SC-002, T088, and T089 (partial)
- [ ] T099 Verify the staged and public web and API revisions, complete the authorized paired cutover, and confirm matched rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T090 (partial)
- [ ] T100 Run Android recovery instrumentation and add and run equivalent iOS Simulator coverage for migrated addresses, path-prefixed navigation, TLS and timeout failures, document replacement, renderer recovery, and retry without write replay per FR-002, FR-003, SC-002, and T091 (partial)
- [ ] T101 Exercise real native WebView capability discovery and verify denial of external origins, child frames, stale documents and invalid requests. Verify ordinary web access when negotiation is unavailable per FR-005, FR-006, SC-004, and T092 (partial)
- [ ] T102 Implement hosted push enrollment through the versioned interface and connect notification settings. Cover authenticated prepare, commit, abort, removal, and reconciliation while retaining relay credentials and durable revocation in trusted app code per FR-005, FR-007, SC-003, and T093 (partial)
- [ ] T103 Bind pending notification taps to the deployment, authenticated account, and registration generation. Verify one-time consumption and safe fallback for stale or mismatched targets per FR-004, FR-007, SC-004, and T094 (partial)
- [ ] T104 Record paired upgrade and supported rollback results with the same Android and iOS binaries, including sign-in, campground search, scan operations, stale-page recovery, and zero app rebuilds or store submissions per FR-001, FR-002, SC-001, and T095 (missing)
- [ ] T105 Exercise supported combinations in both upgrade directions and record signed-device push permission, enrollment, background delivery, and tap results. Confirm core access without shared native push per FR-008, SC-003, and T096 (partial)
- [ ] T106 Publish the verified web support window and separate native capability combinations in the migration guide and release checklist before enabling the hosted shell in store builds per FR-008, plan phase 4, and T097 (partial)

T102 now has the capability-gated web enrollment flow and an authenticated
server guard against account changes during subscription writes and deletion.
Tests exercise prepare, commit, abort, removal, and reconciliation against a
simulated native transport. Both native hosts still report push unavailable.
Implement the native lifecycle, including server-side ownership verification
before commit and durable relay revocation, before advertising support.

## Phase 16: Convergence

- [ ] T107 Implement hosted prepare, commit, abort, remove, and reconcile on Android and iOS, with selected-deployment ownership verification, short-lived preparations, and durable relay revocation. Advertise push capability after the native lifecycle passes per FR-004, FR-005, FR-007, and T102 (partial)
- [x] T108 Keep the prior registration usable while refreshing hosted push and retire it after a confirmed replacement. Test failed commit, confirmed abort, lost replies, and concurrent server removal so retry does not discard a working registration or revive a deleted one per FR-007, SC-003, and T102 (partial)
- [ ] T109 Bind pending alerts to the deployment, authenticated account, and registration generation. Verify once-only consumption and safe fallback for mismatched or stale alerts per FR-004, FR-007, SC-004, and T103 (partial)
- [ ] T110 Build the iOS candidate and verify live Auth0 and password sign-in, browser fallback on prefixed deployments, Android HTTPS callback delivery, and session isolation across host, prefix and account switches per FR-004, SC-002, and T098 (partial)
- [ ] T111 Verify staged and public frontend and API revisions, complete the authorized paired cutover, and confirm matched rollback and continued Pages previews per FR-001 and T099 (partial)
- [ ] T112 Run Android recovery instrumentation and add and run iOS Simulator coverage for preference migration, prefixed navigation, TLS, timeout, unusable and replacement pages, renderer recovery, and retry without replay per FR-002, FR-003, SC-002, and T100 (partial)
- [ ] T113 Exercise native message discovery and denial in both WebViews, including external origins, child frames, stale documents and malformed requests. Verify ordinary web access when negotiation is unavailable per FR-005, FR-006, SC-004, and T101 (partial)
- [ ] T114 Record a coordinated upgrade and supported rollback with the same installed Android and iOS builds, including core workflows, stale-page recovery, and zero app builds or store submissions per FR-001, FR-002, SC-001, and T104 (missing)
- [ ] T115 Run both upgrade directions and record signed-device push permission, enrollment, background delivery, and tap results. Confirm core workflows without shared native push per FR-008, SC-003, and T105 (partial)
- [ ] T116 Publish the verified web support window and separate native capability combinations in the migration guide and release checklist before enabling the hosted shell in store builds per FR-008, plan phase 4, and T106 (partial)

T108 stages hosted replacements without mutating or pausing the prior
subscription. Idempotent server confirmation activates the replacement and
retires the prior row in one transaction. Frontend tests cover abort and
ambiguous replies, and backend tests cover delivery while staged and removal
between staging and confirmation. The schema migration passed SQLite
upgrade and downgrade. PostgreSQL and native device verification remain open.

T107 now has an authenticated subscription ownership lookup for staged and
active rows. The native enrollment, confirmed relay retirement, and durable
revocation handlers remain pending. Both shells still report hosted push
unavailable.

## Phase 17: Convergence

- [ ] T117 Implement hosted push preparation, commit, abort, removal, and reconciliation in both native shells. Use the authenticated ownership lookup and bind state to the selected deployment and account. Preserve prior relay credentials until server confirmation, reconcile lost replies, and persist relay revocations before advertising support per FR-004, FR-005, FR-007, and T107 (partial)
- [x] T118 Run the staged push replacement migration and regression on PostgreSQL. Verify upgrade, downgrade, and replacement confirmation competing with prior subscription removal using independent sessions per FR-007, FR-008, and T108
- [ ] T119 Bind pending alerts to deployment, account, and registration generation, and verify one-time consumption and safe fallback for mismatched or stale targets per FR-004, FR-007, SC-004, and T109 (partial)
- [ ] T120 Build the iOS candidate and verify live Auth0 and password sign-in on both platforms, including prefixed browser fallback, Android HTTPS callback delivery, and stale callback and session isolation per FR-004, SC-002, and T110 (partial)
- [ ] T121 Verify staged and public frontend and API revisions, complete the authorized paired cutover, and confirm matched rollback and continued Pages previews per FR-001 and T111 (partial)
- [ ] T122 Run Android recovery instrumentation and add and run equivalent iOS Simulator coverage for saved addresses, path prefixes, TLS, timeout, document and renderer replacement, and retry without replay per FR-002, FR-003, SC-002, and T112 (partial)
- [ ] T123 Verify capability discovery and command denial through both native WebViews, covering external origins, child frames, stale documents, invalid messages, and ordinary web access without negotiation per FR-005, FR-006, SC-004, and T113 (partial)
- [ ] T124 Record a coordinated server upgrade and supported rollback with the same installed Android and iOS builds, covering core workflows and stale-page recovery with zero mobile builds or store submissions per FR-001, FR-002, SC-001, and T114 (missing)
- [ ] T125 Run supported pairings in both upgrade directions and record signed-device permission, enrollment, background delivery, and tap results. Confirm core workflows without shared native push per FR-008, SC-003, and T115 (partial)
- [ ] T126 Publish the verified web support window and separate native capability combinations in the existing migration guide and release checklist before enabling the hosted store builds per FR-008, plan phase 4, and T116 (partial)

T117 wires the enrollment lifecycle into both candidate sources. Native
ownership checks use an isolated HTTPS client and the active WebView's
credentials. The installed shell stores prepared enrollments and revocations
in app-private storage. Reconciliation can resume confirmation after a lost
reply. The frontend suite and Android unit tests passed. The Android debug
and instrumentation APKs built. T117 remains open for the iOS build and
signed-device verification of permission, enrollment, and relay recovery.
Standard hosted builds keep this capability disabled.

T118 passed on PostgreSQL 17.6 with synthetic subscriptions. Independent
sessions contended on the predecessor row in both orders. When removal won,
the staged row stayed inactive. When confirmation won, the replacement stayed
active and the competing predecessor removal returned 404. Downgrading to
`e5a1c2d3f4b5` cleared staged rows, and re-upgrading to `fb4ce8d9ab7f`
preserved the active registration.

## Phase 18: Convergence

- [x] T127 CRITICAL. Start loading the selected deployment independently of the optional push listener in `src/frontend/mobile-shell/main.tsx`. Verify that a stalled or rejected listener leaves startup, core workflows, and local recovery available per FR-001 and plan: direct startup (contradicts)
- [x] T128 Separate Android mobile build and Google Play publication from ordinary stable paired web releases in `.github/workflows/publish.yaml`. Preserve an explicit mobile release path and test that a web-only release builds and promotes without invoking mobile builds or store submission per FR-001, SC-001, and plan phase 4 (contradicts)
- [ ] T129 Verify the staged and public frontend and API against the same immutable revision, complete the authorized paired cutover, and verify matched rollback with Pages previews intact per FR-001, US1/AC1 and AC3, and T121 (partial)
- [ ] T130 Record one coordinated server upgrade and supported rollback using the same installed Android and iOS binaries. Verify sign-in, campground search, scan CRUD, stale-page recovery without replay, and zero mobile builds or store submissions per FR-001, FR-002, SC-001, and T124 (missing)
- [ ] T131 Run Android recovery instrumentation and add and run equivalent iOS Simulator cases for saved-address migration, path prefixes, TLS, timeout, document and renderer replacement, and retry without scan-write replay per FR-002, FR-003, SC-002, and T122 (partial)
- [ ] T132 Build the iOS candidate and exercise live Auth0 and password login on both native platforms, including prefixed browser fallback, Android HTTPS callback delivery, cancellation, and host, prefix, and account isolation per FR-004, SC-002, and T120 (partial)
- [ ] T133 Exercise discovery and command denial in the actual Android and iOS WebViews. Cover external origins, child frames, stale documents, malformed requests, and ordinary web access with absent or failed negotiation per FR-005, FR-006, SC-004, and T123 (partial)
- [x] T134 Recover an interrupted hosted push enrollment when the deployment saved the subscription before native commit arrived. Reconcile only the matching owned endpoint, preserve a working predecessor, and retry persisted relay revocations when the app next opens without delaying navigation per FR-004, FR-007, and T117 (partial)
- [ ] T135 Bind hosted notification taps to the receiving deployment, authenticated account, and registration generation. Release a supported route once after validating current ownership, and verify safe fallback for mismatched, retired, and stale notifications per FR-004, FR-007, SC-004, and T119 (missing)
- [ ] T136 Run the supported pairings in both upgrade directions and record signed-device permission, enrollment, relay recovery, background delivery, and tap results. Verify core workflows when native push is unavailable per FR-005, FR-008, SC-003, T117, and T125 (partial)
- [ ] T137 Publish the verified core web support window and separate native capability combinations in the migration guide and release checklist before enabling the hosted shell in store builds per FR-008, plan phase 4, and T126 (partial)

The hosted shell starts navigation even if the optional push listener is pending
or fails. Android release publication now requires the Android marker in a stable
release draft. Web-only publication still produces checksums for the Python assets.
The server accepts the shell-prepared subscription ID for interrupted enrollment
recovery. The local shell also retries persisted relay revocations at launch.

The Android instrumentation APK includes a real WebView command test covering
the active main frame, a stale document, an invalid payload, and child frames.
T133 stays open until the device tests and equivalent iOS verification run.

## Phase 19: Convergence

- [x] T138 CRITICAL. Refactor the packaged Nginx smoke test in `tests/cli/test_nginx_smoke.py` to clear Ruff's statement limit while preserving HTTP, TLS/SNI, and cache coverage. Verify `task backend:lint` and the smoke tests per Constitution II, Constitution V, FR-002, and T005 (contradicts)
- [x] T139 Retire hosted relay enrollments for the previous deployment or account when the active selection changes. Persist relay revocations before attempting delivery to the relay, keep the new deployment's navigation independent of cleanup, and test offline retry and late replies per FR-004, FR-007, plan phase 3 and its state-and-ownership design, and T117 (partial)
- [x] T140 Bound the lifetime and cleanup of expired hosted push preparations that were never queued for revocation. Preserve recovered server writes and working predecessors, verify only the matching deployment and account, and test expiration across restart and interrupted enrollment per FR-004, FR-007, T117, and T134 (partial)
- [ ] T141 Verify the staged and public frontend and API against the same immutable revision, complete the authorized paired cutover, and verify matched rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T129 (partial)
- [ ] T142 Record a coordinated server upgrade and supported rollback using the same installed Android and iOS builds. Verify sign-in, campground search, scan CRUD, stale-page recovery without replay, and zero mobile builds or store submissions per FR-001, FR-002, SC-001, and T130 (missing)
- [ ] T143 Run the Android recovery instrumentation and add and run equivalent iOS Simulator cases for migrated addresses, path prefixes, TLS, timeout, replacement documents, renderer failure, and explicit retry without write replay per FR-002, FR-003, SC-002, and T131 (partial)
- [ ] T144 Build the iOS candidate and run live Auth0 and password login on both native platforms. Include a prefixed browser fallback, Android HTTPS callback delivery, cancellation, one-use callbacks, and session and credential isolation per FR-004, SC-002, and T132 (partial)
- [ ] T145 Run the compiled Android WebView command test and exercise equivalent cases in the iOS Simulator. Verify discovery, denied child frames and external origins, stale documents, malformed commands, and ordinary web access when negotiation is unavailable per FR-005, FR-006, SC-004, and T133 (partial)
- [ ] T146 Bind pending hosted notification taps to the deployment, authenticated account, and registration generation, verify current ownership before releasing a supported route once, and exercise safe fallback for stale, replaced, or mismatched taps per FR-004, FR-007, SC-004, and T135 (missing)
- [ ] T147 Run the supported native compatibility pairings in each upgrade direction. Record signed-device permission, enrollment, relay recovery, background delivery, correct-account taps, and core access without shared native push per FR-005, FR-008, SC-003, and T136 (partial)
- [ ] T148 Publish the verified web support window and separate native capability combinations in the migration guide and release checklist before enabling hosted store builds per FR-008, plan phase 4, and T137 (partial)

Backend lint and type checks pass. Both Nginx proxy smoke cases passed with
a local Nginx process and a loopback adapter for the container gateway.
The Docker-backed run requires a Docker daemon.

The hosted shell queues prior relay revocations when opening a different
deployment and after verifying an account change or explicit sign-out.
Navigation does not wait for relay cleanup. Account synchronization checks
unfinished preparations, preserves verified server writes, and retires
expired preparations that have no matching subscription. A scope can have
one outstanding preparation. Tests cover interrupted enrollment, offline
relay cleanup, and replies that arrive after a deployment switch.

Android unit tests passed and both APKs built. Signed-device checks, iOS
execution, and the authorized paired cutover and rollback remain open.

## Phase 20: Convergence

- [x] T149 Make hosted account retirement survive a simultaneous push command on either native bridge. Record revocation durably for the verified account before logout discards its credentials, keep ordinary navigation independent, and test a late enrollment reply and the busy-command case per FR-004, FR-007, and T139 (partial)
- [x] T150 Bind hosted notification taps to the deployment, authenticated account, and registration generation. Verify current ownership before releasing a supported route once, and test safe fallback for missing, stale, or mismatched context per FR-004, FR-007, SC-004, and T146 (missing)
- [ ] T151 Verify staged and public frontend and API revisions, complete the authorized paired cutover, and verify matched rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T141 (partial)
- [ ] T152 Record a coordinated upgrade and supported rollback with the same installed Android and iOS builds. Verify core workflows, stale-page recovery without write replay, and zero mobile builds or store submissions per FR-001, FR-002, SC-001, and T142 (missing)
- [ ] T153 Run Android recovery instrumentation and add and run equivalent iOS Simulator coverage for saved addresses, prefixed navigation, TLS, timeouts, replacement documents, renderer failure, and explicit retry without write replay per FR-002, FR-003, SC-002, and T143 (partial)
- [ ] T154 Build the iOS candidate and exercise live Auth0 and password sign-in on both platforms, including prefixed browser fallback, Android HTTPS callback delivery, cancellation, one-use callbacks, and session isolation per FR-004, SC-002, and T144 (partial)
- [ ] T155 Run the Android WebView command tests and add equivalent iOS Simulator coverage for discovery, external origins, child frames, stale documents, malformed requests, and ordinary web access without negotiation per FR-005, FR-006, SC-004, and T145 (partial)
- [ ] T156 Run both upgrade directions on the supported app and server pairings. Record signed-device permission, enrollment, relay recovery, background delivery, correct-account tap results, and continued core use without shared push per FR-005, FR-008, SC-003, and T147 (partial)
- [ ] T157 Run the packaged Nginx smoke tests in a Docker-enabled environment and verify HTTP and TLS/SNI proxying, Host forwarding, and cache behavior under the container entry point per FR-002, T005, and T138 (partial)
- [ ] T158 Publish the verified web support window and native capability combinations in the migration guide and release checklist before enabling hosted store builds per FR-008, plan phase 4, and T148 (partial)

Both native candidate bridges accept verified retirement while enrollment
is pending. The trusted shell invalidates the earlier operation, persists
revocation before acknowledging retirement, and queues late relay results
for cleanup. Relay retries run outside enrollment state writes.

Native alert payloads carry the subscription and registration IDs. The
shell consumes taps once and checks the selected deployment, authenticated
account, and server-side enrollment before returning a supported route.
Mismatched, expired, and unscoped alerts leave the current page in place.
Android unit tests and both APK builds passed. The shared shell and sender
regression tests passed. iOS build and signed-device execution remain
tracked under T154 through T156.

## Phase 21: Convergence

- [ ] T159 Verify the staged and public frontend and API against the same immutable revision, complete the authorized paired cutover, and verify matched rollback and continued Pages previews per FR-001, US1/AC1 and AC3, and T151 (partial)
- [ ] T160 Record a coordinated server upgrade and supported rollback using the same installed Android and iOS builds. Verify sign-in, campground search, scan CRUD, stale-page recovery without replay, and zero mobile builds or store submissions per FR-001, FR-002, SC-001, and T152 (missing)
- [ ] T161 Run the Android recovery instrumentation and add and run equivalent iOS Simulator coverage. Exercise migrated addresses, path prefixes, TLS, timeouts, replaced documents, renderer failure, and explicit retry without write replay per FR-002, FR-003, SC-002, and T153 (partial)
- [ ] T162 Build the hosted iOS candidate and verify live Auth0 and password sign-in on both platforms, including prefixed browser fallback, Android HTTPS callback delivery, cancellation, and session isolation across hosts, prefixes, and accounts per FR-004, SC-002, and T154 (partial)
- [ ] T163 Run the compiled Android WebView command tests and add and run equivalent iOS Simulator cases for capability discovery, external origins, child frames, stale documents, malformed commands, and normal web access without negotiation per FR-005, FR-006, SC-004, and T155 (partial)
- [ ] T164 Record signed-device results for supported upgrade pairings in both directions. Exercise permission, enrollment, sign-out during enrollment, relay recovery, background delivery, and correct-account, stale, and mismatched taps. Verify core access without native push per FR-005, FR-007, FR-008, SC-003, SC-004, T149, T150, and T156 (partial)
- [ ] T165 Run the packaged Nginx smoke suite against Docker and verify HTTP and TLS/SNI proxying, Host forwarding, entry and asset caching, and documentation routing per FR-002, T005, and T157 (partial)
- [ ] T166 Publish the verified core web support window and separate native capability combinations in the migration guide and release checklist before enabling hosted store builds per FR-008, plan phase 4, and T158 (partial)

The manual mobile candidate workflow now runs the Android instrumentation
on an emulator and the hosted XCTest scheme on an iOS Simulator. The iOS
suite covers prefixed entry, replacement documents, timeout and certificate
recovery callbacks, renderer exit, capability discovery, and command
denial in child frames. The test target and workflow wiring passed static
checks. T161 and T163 stay open for execution on those target runtimes
and for the remaining saved-address and end-to-end recovery cases.

For T159, the release verification task now forwards command-line settings
to the verifier. A local HTTPS run against the existing packaged artifact
accepted the matching entry and API revision at the root and under
`/camp/trips/`, and rejected a different expected revision. The staged
and public cutover and the fixed-build compatibility exercise still need
deployed revisions and native runtime evidence.

### Mobile sign-in handoff

- [x] Add browser account approval and alternate credentials for session authentication.
- [x] Route hosted shell callbacks to the originating document and redeem into a separate cookie session.
- [x] Offer browser sign-in or fresh authentication for mobile Auth0.
- [x] Add Android callback policy tests and an iOS hosted WebView callback test.
- [ ] Verify system-browser return and provider behavior on Android and iOS devices.

- [x] Persist browser approval links and revoke linked sessions and pending approvals on logout.
- [x] Verify logout from either side and preservation of independent sessions.

### In-app browser presentation

- [x] Present hosted Auth0 and Camply session sign-in over the app on both platforms.
- [x] Cover delivery and retry after cancellation from the iOS authentication session with hosted WebView tests.
- [x] Run the Android native unit suite for the hosted shell.
- [ ] Run the hosted iOS XCTest suite on a simulator.
- [ ] Verify both sign-in modes and cancellation on iOS and Android devices.
