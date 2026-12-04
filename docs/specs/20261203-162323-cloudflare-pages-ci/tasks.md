# Cloudflare Pages CI tasks

- [x] T001 Cover the preview and production boundaries in `tests/release.test.mjs`.
- [x] T002 Deploy previews from `.github/workflows/ci.yaml` and pass main builds to `.github/workflows/release.yaml` using the `tasks/frontend.yaml` deploy target.
- [x] T003 Document the cutover in `docs/operations/CONFIGURATION.md` and update the release and running guides.
- [x] T004 Verify workflow syntax, release regressions, and the local Pages build and HTTP checks. Exercise preview and production uploads against a simulated Cloudflare API.
- [x] T005 Give Pages a dedicated sticky PR comment and verify the deployment links, comment ID, and workflow conditions.
- [x] T006 Make the Pages heading plain text beside the logo and verify that the CI status jobs can render the current GitHub check suite.
