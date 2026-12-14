# Implementation plan

1. Replace the locked mypy dependency, task command, and CI matcher with ty. Check both the minimum supported and default Python environments.
2. Use the pinned Release Drafter actions with Camply’s existing Gitmoji rules. Stage wheel and sdist assets on the draft. Verify draft and publication triggers, version stamping, and artifact builds with the release test suite.
3. Add the README badge and mark the roadmap items complete. Confirm the badge URL and run repository lint and type checks.
4. Use the same title rules for PR labels and for the commit-based version calculation. Limit the PR workflow to the pinned metadata-only autolabeler. Verify title edits, mixed bump priorities, and ineligible pushes.
5. Preserve pending publication runs, share the latest-tag decision across image and chart publishers, and verify draft asset retries and publication timing.
6. Run the pinned Autolabeler directly for same-repository pull requests. Route fork PRs through a metadata-only follow-up on the default branch, using the same release label configuration.
