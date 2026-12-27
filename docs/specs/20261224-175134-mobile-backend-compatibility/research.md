# Research for the Server-Hosted Mobile Frontend

## Keep the web release coherent

**Decision** — Use a deployment that serves matching web and API revisions for
mobile core workflows. The unified self-hosted image already packages both.
For hosted production, promote one web/API release as a unit behind the public
origin. Keep Pages preview publication independent of production promotion.

**Rationale** — Today production Pages and the upstream API can advance
independently. A same-origin proxy alone cannot coordinate their revisions.
Standalone already revalidates entry HTML and caches fingerprinted assets.
Existing tabs can still request assets from a prior release.

**Alternatives considered** — A mobile-specific version of core API routes
would reintroduce the compatibility obligation the server-hosted design is
intended to remove. Retaining old assets helps warm pages but still needs
recovery when an old UI and the active backend are incompatible.

## Treat the server base as a web deployment base

**Decision** — Verify page, asset, API, router, and sign-in callback paths
under both root and configured-prefix deployments.

**Rationale** — The existing mobile settings can target a prefixed API, but
the regular web bundle currently defaults to a root API and root build base.
Passing a prefixed URL to a WebView is only part of the change.

**Alternative considered** — A native request rewriting layer would duplicate
browser routing and complicate authentication and cache behavior.

## Give remote web content a separate WebView

**Decision** — Keep the platform WebView for remote content separate from
the existing privileged local Capacitor runtime. Use a narrowly scoped,
versioned message interface with origin and main-frame checks.

**Rationale** — Self-hosted frontend scripts must never receive the general
plugin surface. The local app can still show settings if navigation fails.
Feature detection comes from explicit messages after page load.

**Alternative considered** — A general remote Capacitor bridge would expose
more capabilities than the integrations call for. The documented
`server.url` live-reload setting would not provide this separation.

## Preserve web authentication and native push ownership

**Decision** — Use existing server web sign-in and a selected-site session.
Keep Firebase, key custody, relay revocation, and notification tap handling in
trusted code. Keep authorized subscription CRUD on the server. Gate native push
on support from both sides.

**Rationale** — The current mobile React bundle combines relay requests,
device plugin calls, and server subscription writes. Retain the existing
sender and relay protocol while separating those responsibilities. Use
verified system-browser callbacks where required by the provider. A new shell
can open an older web deployment without push capability negotiation.

**Alternative considered** — Passing refresh credentials, FCM or App Check
tokens, or arbitrary native network access to a remote document would enlarge
the interface and mix authentication and device state.

## References

- [Home Assistant companion WebView](https://contributors.home-assistant.io/companion/mobile-app-api/webview/)
- [Home Assistant external bus](https://contributors.home-assistant.io/frontend/reference/external-bus/)
- [Capacitor configuration](https://capacitorjs.com/docs/v8/config)
- [Android WebView native bridge guidance](https://developer.android.com/privacy-and-security/risks/insecure-webview-native-bridges)
