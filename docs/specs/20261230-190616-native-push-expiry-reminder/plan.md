# Native push expiry reminder implementation

1. Test the reminder window, scan eligibility, delivery alongside other devices and channels, replacement, and concurrent runs using synthetic registrations.
2. Add a nullable attempt timestamp to native subscription storage. Filter by the shared relay lifetime, check current eligibility, and claim the specific registration with a conditional update before calling the existing Web Push sender.
3. Run a daily task in Celery and a supervised daily loop in standalone. Verify the migration on disposable SQLite, test the worker paths, and update notification docs.

The attempt is committed before network delivery so ambiguous delivery failures cannot cause duplicate warnings. The normal registration expiry and delivery cleanup still applies to relay responses. This uses the existing notification route and keeps the worker independent of API code.
