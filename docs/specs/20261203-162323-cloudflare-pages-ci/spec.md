# Cloudflare Pages builds in GitHub Actions

## User scenarios

1. A maintainer opens or updates a same-repository pull request. CI builds the Pages frontend, checks the Functions and routes, and publishes a stable pull request preview when Cloudflare is configured.
2. A fork or Dependabot pull request runs the same build and checks without access to deployment credentials.
3. A push to `main` publishes to the existing Cloudflare Pages project after CI passes.

## Requirements

- Keep the Pages check in the existing pull request CI and build with the repository's locked frontend dependencies.
- Publish the root-hosted app, bundled documentation, and Pages Functions to the existing project. Preserve the same-origin `/api` proxy.
- Make the preview link available from the workflow run and a dedicated sticky Cloudflare Pages PR comment. Document the GitHub credentials and the Cloudflare dashboard settings needed to stop duplicate deployments.

## Acceptance criteria

- A failing build or Pages integration check fails CI and stops publication of that build.
- Fork and Dependabot PRs pass through the credential-free build path. Eligible PRs publish to `pr-<number>`, and only successful canonical `main` CI runs can trigger a production upload.
- The Pages comment shows the commit and deployment status, updates in place, and links both the individual deployment and the stable PR preview on success. A failed build or deploy replaces the pending status with a failure and a link to the workflow logs.
