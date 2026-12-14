# Implementation plan

1. Replace the locked mypy dependency, task command, and CI matcher with ty. Check both the minimum supported and default Python environments.
2. Use the pinned Release Drafter Gitmoji preset. Move wheel and sdist creation to the published-release workflow. Verify draft and publication triggers, version stamping, and artifact builds with the release test suite.
3. Add the README badge and mark the roadmap items complete. Confirm the badge URL and run repository lint and type checks.
4. Use the same title rules for PR labels and for the commit-based version calculation. Limit the PR workflow to the pinned metadata-only autolabeler. Verify title edits, mixed bump priorities, and ineligible pushes.
