# Implementation plan

1. Select the hosted entry point for all Capacitor builds and verify the generated mobile bundle contains the shell.
2. Delete the bundled runtime branches and dependencies while preserving server preference migration and the hosted bridge. Verify with type checks and focused authentication, notification, and preference tests.
3. Update release automation and current documentation. Run release and frontend checks.

The Python package still contains the browser frontend, preserving the distribution boundary in the project constitution.

Remove bearer issuance and validation for password sessions. Keep hosted cookie handoffs, and verify trusted-origin enforcement, single-use codes, and linked session revocation. Regenerate the OpenAPI types.

Remove the hosted push build flag and verify shell startup with and without push configuration. Keep the native Firebase and listener readiness checks.
