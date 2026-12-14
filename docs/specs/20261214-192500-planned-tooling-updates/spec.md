# Backend typing, release drafts, and mobile badge

- The existing backend type-check task and required CI job use ty and continue to check the backend and build hook against Python 3.11.
- After CI passes on main, Release Drafter updates a GitHub draft for the verified commit. Publishing the draft produces the existing release artifacts. Successful main commits continue to publish development images and charts.
- The README includes a Capacitor mobile badge alongside the web stack badges.

Release Drafter labels pull requests from their Gitmoji, including pull requests from forks and title edits. The draft version is calculated from landed commit subjects using the previous release rules. A push containing only non-release changes since the last stable tag does not create a draft. A maintainer publishes the draft, which triggers the existing stable-release artifact workflow.

A published release keeps its place in the artifact queue. Only the current main revision can advance floating latest tags. Each draft has its versioned wheel and sdist attached before it is ready for a maintainer to publish.

PR labeling works under GitHub's default Actions policy for public repositories. Fork PRs can signal a labeling run with a read-only workflow. A trusted workflow reads the live pull request and default-branch configuration before updating the managed labels.
