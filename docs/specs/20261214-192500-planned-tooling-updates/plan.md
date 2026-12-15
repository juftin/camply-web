# Implementation plan

1. Replace the locked mypy dependency, task command, and CI matcher with ty. Check both the minimum supported and default Python environments.
2. Pin the official Release Drafter actions and vendor the Gitmoji rules in the repository. Build and attach wheel and sdist assets after publication. Verify draft and publication triggers, version stamping, and artifact builds with the release test suite.
3. Add the README badge and mark the roadmap items complete. Confirm the badge URL and run repository lint and type checks.
4. Use the same config for labeling and native version resolution. Resolve the version by dry run before packaging assets.
5. Preserve pending publication runs, share the latest-tag decision across image and chart publishers, and verify draft asset retries and publication timing.
6. Run the pinned Autolabeler directly for same-repository pull requests. Leave fork event handling to upstream Release Drafter.
