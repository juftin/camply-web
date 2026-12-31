# Pushover application tokens

Users can provide their own Pushover application token for Camply alerts. Deployments that configure a shared application token also offer that token as a selectable option. Both options require the user's Pushover User Key.

- Existing accounts start with the server token selected.
- Users can switch sources and retain a saved personal token. With no server token configured, the settings form offers personal setup directly.
- Profile responses report the selected source, server availability, and whether a personal token is saved. They never contain either application token.
- Test sends use the selected draft credentials without saving them. Normal sends use the current saved selection and require credentials for that source.
