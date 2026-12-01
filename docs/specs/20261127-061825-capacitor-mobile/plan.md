# Implementation plan

Build the React app with Vite into `build/mobile`. Load the selected HTTPS deployment from Capacitor Preferences before the API client sends any requests. Migrate an existing WebView preference on first launch. Replace the WebView document on change, recreating the authentication state and React Query cache. Declare the Preferences API in the iOS privacy manifest. Use Capacitor 8 with Android Gradle and iOS Swift Package Manager projects.

Use Auth0 React's existing Authorization Code with PKCE flow with a separate public native client ID, the Capacitor Browser plugin, and a verified callback route. Surface browser launch errors and retain a retry for system-browser logout after the app session ends.

Record the native browser transaction in session storage alongside the SDK's transaction lifetime. Match the pending OAuth state before forwarding a callback, and consume the match once. Handle a logout return only while a logout browser is pending. A server change clears the web session and its pending callback.

Reuse `/api/login`, `/api/change-password`, and server-side session records. An explicit native login header requests a bearer token from an exact WebView origin. Validate the bearer audience and keep tokens in memory. Retain cookie and CSRF enforcement for ordinary web requests and advertise support in `/api/auth-config`. The API allows the exact mobile origins in addition to configured web origins. There is no database migration. Test issuance, transport isolation, password rotation, revocation, and the unchanged web workflows. Check signed login and alert delivery on physical devices before store distribution.

Run the mobile build tasks on Ubuntu and macOS when a PR changes mobile tooling or the app, and when a GitHub Release is published. Build the event revision in both jobs and upload each output to Actions. A separate release-only job downloads those artifacts from the same run and attaches them to the matching GitHub Release. Give release write access only to that job. Use Gradle debug signing for the APK and disable signing for the Xcode Simulator build. Validate the workflow statically and use the PR jobs to compile both platforms before a release.

Use the release event's ID for asset lookup and upload. Verify the fully qualified tag still resolves to the built commit, and skip already uploaded assets during retries. Exercise these checks with simulated GitHub API responses, including partial uploads and a replaced release.
