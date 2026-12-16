# Implementation plan

1. Add a user-linked message table and revision compatible with SQLite and PostgreSQL. Verify migration and account deletion.
2. Add a create endpoint under Me and a paginated list endpoint under Admin. Reuse authentication, invitation, and password guards. Verify access, validation, and persistence with API tests.
3. Use the existing Contact form and admin shell for the composer and inbox. Regenerate OpenAPI types and verify both views with frontend tests.

Message data stays in the database layer. Server contracts are typed and use the existing session dependencies. The frontend uses the shared API client for authenticated requests.
