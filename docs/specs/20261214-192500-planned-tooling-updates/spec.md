# Backend typing, release drafts, and mobile badge

- The existing backend type-check task and required CI job use ty and continue to check the backend and build hook against Python 3.11.
- After CI passes on main, Release Drafter updates a GitHub draft for the verified commit. Publishing the draft produces the existing release artifacts. Successful main commits continue to publish development images and charts.
- The README includes a Capacitor mobile badge alongside the web stack badges.

Release Drafter labels pull requests from their Gitmoji, including title edits on same-repository pull requests. Camply’s vendored Gitmoji rules determine labels, notes, and the proposed version, including its default patch bump. A maintainer publishes the draft, which triggers the existing stable-release artifact workflow.

A published release keeps its place in the artifact queue. Only the current main revision can advance floating latest tags. The publication workflow builds and attaches the versioned wheel and sdist from the release tag.

PR labeling works under GitHub's default Actions policy for public repositories. Automated fork labeling belongs upstream in Release Drafter.
