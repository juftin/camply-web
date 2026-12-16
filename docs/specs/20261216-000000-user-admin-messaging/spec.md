# User-to-admin messaging

Signed-in users eligible to use the instance can send a subject and message from Contact. Users choose a preset subject or select **Other** and enter a custom subject. The form confirms successful delivery and retains the draft if submission fails. Visitors can sign in from Contact or use the existing public contact options.

Administrators can see the sender, timestamp, subject, and plain-text message in a newest-first inbox. The inbox paginates and can be refreshed. Deleting an account removes its messages.

Acceptance requires server-side access checks, rejection of blank and oversized input, and recovery from a failed submission. See the [conversation spec](../20261216-063000-message-threads/spec.md) for replies and thread history.
