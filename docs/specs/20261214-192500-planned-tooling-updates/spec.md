# Backend typing, release drafts, and mobile badge

- The existing backend type-check task and required CI job use ty and continue to check the backend and build hook against Python 3.11.
- After CI passes on main, Release Drafter updates a GitHub draft for the verified commit. Publishing the draft produces the existing release artifacts. Successful main commits continue to publish development images and charts.
- The README includes a Capacitor mobile badge alongside the web stack badges.
