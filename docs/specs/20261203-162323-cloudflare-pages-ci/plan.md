# Cloudflare Pages CI implementation plan

Reuse `frontend:pages:check` in the CI verification matrix. It builds the root-hosted bundle and exercises the local Wrangler project. Deploy eligible pull request builds from that job and publish the stable preview URL in its summary. Upload the verified static bundle on canonical main pushes so the release workflow can deploy it with the matching checked-out Pages Functions and configuration after CI succeeds.

Use the locked Wrangler CLI through a Taskfile target. Pass Cloudflare credentials only to deployment steps and enable uploads when the repository account ID variable is configured. Document how to confirm runtime bindings, validate the first deploys, and disable the dashboard's Git-triggered builds.

Post the Pages comment from the Pages integration job with a dedicated ID in the existing sticky-comment action. Use the same eligibility check for deployment and comment updates. Read the individual deployment URL from Wrangler's structured output and include the stable branch URL on success. Link to the workflow logs for both successful and failed deploys.

Fetch the general CI status table from the current workflow run's GitHub check suite when replacing the failing Actions jobs query. Keep its job counts, durations, and direct log links scoped to that run.

Verify the workflow with actionlint, cover deployment boundaries in the release regression suite, and run the existing Pages check against real local Wrangler. This follows the constitution's Taskfile and automated verification requirements.
