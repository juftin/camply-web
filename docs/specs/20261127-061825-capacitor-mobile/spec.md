# Capacitor mobile client

Campers can install a native Android or iOS build of the existing Camply web app. The mobile client defaults to `https://camply.rocks` and lets campers choose a different HTTPS Camply deployment on the device. The web build remains the primary product and ships through its existing workflows.

## Acceptance criteria

- Generate the mobile web bundle and sync it into versioned Android and iOS projects using repository tasks. Keep the ordinary browser output independent of mobile build settings.
- Persist the HTTPS server URL on the device. Support deployments at the domain root or below a path prefix. Make server settings reachable when the current deployment cannot be reached, and let users restore the hosted default.
- Android system Back follows the deployment’s page history to its home page, closes the app from the home page, and returns to the home page when pressed from **Server settings** opened inside the app.
- Start a fresh app session after switching servers. Keep authentication credentials and cached account data from the previous server out of requests to the new server.
- Auth0 users sign in and out through the system browser and can retry a failed browser launch. The bundled client also supports automatic login and password sign-in on compatible servers. Older password-session deployments offer browser sign-in.
- Accept native Auth0 sign-in callbacks only for the pending OAuth state. A stale or malformed callback leaves the current attempt and its browser intact.
- Native password sessions support expiration, revocation, and password changes. Web password sessions keep their existing cookie and CSRF requirements.
- Keep the app usable around device safe areas and permit links to booking sites to open in the browser.
- Build a debug-signed Android APK and an unsigned iOS Simulator app in CI without distribution signing credentials. Attach both outputs to the GitHub Release for the source tag.
- Build both platforms on pull requests and include their results in the PR's CI status comment. Attach missing assets only to the release ID from the original event, after verifying its tag still points to the built commit. Retries preserve assets that already uploaded successfully.
- Track server-sent push and signed physical-device validation before store distribution. Existing server notifications remain available while the app is closed.
