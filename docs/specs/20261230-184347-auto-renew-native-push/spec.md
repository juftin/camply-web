# Automatic native push renewal

A signed-in user with a registered Android or iOS app should continue receiving campsite alerts without having to enable notifications again every 180 days.

- At launch and on return to the foreground, check the device's registration for the signed-in account.
- Renew a registration when it reaches 150 days of age or is marked expired, while the server still retains it.
- Keep the prior registration until its replacement is active. A temporary failure can be retried on the next foreground check.
- Preserve paused notification channels, OS notification permissions, and explicit device removal. Only a user action can enroll a device that lacks an existing registration.
- A device that remains offline or unopened through the relay expiry can have a delivery gap. If the server has cleaned up the old registration, the user must opt in again.
