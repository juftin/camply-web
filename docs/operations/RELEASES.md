# Release Operations

CI, GitHub release drafting, container images, Helm charts, and documentation publishing for `camply-web`.

## Flow

Every push to `main` starts `.github/workflows/release.yaml` and runs the full CI suite. After CI succeeds, [Release Drafter](https://github.com/release-drafter/release-drafter) resolves the next version from Camply’s Gitmoji rules and updates the GitHub draft targeting the exact verified commit, while `.github/workflows/publish.yaml` publishes main-branch assets: the verified frontend bundle to Cloudflare Pages, the documentation mirror to GitHub Pages, and the SHA and eligible `latest` container images and Helm charts.

A maintainer reviews the draft and publishes it from GitHub. The native `release: published` event starts `.github/workflows/publish.yaml`, which checks out the stable full-version tag, stamps the version, builds and attaches the Python wheel and sdist, publishes versioned images and charts, and attaches `manifest.json` checksums.

A stable release automatically builds and attaches the signed Android APK and AAB whenever files under `src/android/`, `src/frontend/mobile-shell/`, `src/frontend/lib/mobile-server.ts`, the shared shell helpers and Vite configuration under `src/frontend/`, `capacitor.config.json`, `tasks/mobile.yaml`, or `.github/workflows/publish.yaml` changed since the previous stable release tag. It also uploads the AAB to the Google Play internal track when the repository has Play credentials. Web-only releases skip Android publication automatically.

Main runs are serialized without cancelling an active run. Artifact publication shares a queue across both entrypoints. Pending runs stay queued when another run arrives, up to GitHub’s queue limit.

```mermaid
flowchart LR
    Push[Push to main] --> CI[Complete CI suite]
    CI --> Draft[Update release draft]
    CI --> Docs[Publish docs to GitHub Pages]
    CI --> Pages[Publish verified frontend to Cloudflare Pages]
    CI --> Main[Publish SHA and eligible latest tags]
    Draft --> Review[Maintainer publishes release]
    Review --> Tagged[Check out exact release tag]
    Tagged --> Assets[Build and attach Python artifacts]
    Tagged --> Android[Build and attach Android artifacts on opt-in]
    Tagged --> Versioned[Publish versioned images and charts]
```

## CI test reports

Open the workflow run's **Summary** from the pull request's **Checks** tab or the repository's **Actions** tab. Backend Python, backend packaging, and frontend test jobs publish JUnit test summaries and failure annotations via `mikepenz/action-junit-report`.

The **Artifacts** list provides downloadable JUnit reports for each Python version, backend packaging, and frontend tests, even when tests fail or run on fork pull requests. The frontend artifact includes a browsable HTML coverage report (`coverage/index.html`) alongside Cobertura XML (`coverage/coverage.xml`). On same-repository pull requests, CI posts and updates matching coverage and test-count comments for both backend (Python 3.15) and frontend via `MishaKav/pytest-coverage-comment`, plus a live CI status comment via `actions/github-script` that updates across workflow stages.

Run `CI=true task frontend:test` or `CI=true task backend:test` locally to produce the corresponding reports in `tmp/ci-reports`. The **frontend - cloudflare pages** check builds the frontend and exercises its API proxy locally during full CI runs.

With Cloudflare configured, the Pages check publishes a stable `pr-<number>.camply-81r.pages.dev` preview for same-repository pull requests. A dedicated sticky Cloudflare Pages comment shows the latest commit, deployment status, and workflow logs. On success it links both the individual deployment and the stable PR preview. The stable link also appears in the workflow run summary. Fork and Dependabot PRs run the build and integration checks without deployment credentials. The main-branch release workflow publishes the CI-built bundle and matching Pages Functions after CI succeeds. [Cloudflare Pages cutover](CONFIGURATION.md#switch-the-existing-project-to-github-actions)

The publisher attaches `manifest.json` with SHA-256 checksums for the wheel and sdist. Android releases also include APK and AAB checksums after both uploads succeed.

The publication job runs `task release:prepare RELEASE_VERSION=1.2.3` and `task dist` at the release tag. Preparation stamps the Python and frontend versions. Retries preserve complete existing assets and report incomplete assets for investigation.

PyPI publishing is intentionally disabled while v2 is developed under
`camply-web` and will be cut back over when migrating to `juftin/camply`. The
standalone sdist includes frontend inputs and prepared UI, its README, license,
typing marker, installed Gunicorn configuration, and the full Alembic migration
graph. Its wheel can be rebuilt without JavaScript tooling or repository siblings.

Checkout/release builds require Node 24 and use the root package-manager pin
(automatically falling back to `npx` when `pnpm` is missing or mismatched);
artifact-building CI jobs install Node and pnpm directly for reproducible builds.
Python metadata supports >=3.11; primary development, CI, Docker, and release
fixtures use 3.15, with explicit 3.11 compatibility verification.

### Deployment of the package migration

The imports change to `camply.server`, `camply.db`, `camply.providers`, and
`camply.worker`; custom ASGI/Celery module commands must change with them.
Select `server,distributed,postgres,sentry` for the existing full deployment.
For rollout, stop beat, drain active tasks, back up the database, and replace
the API, worker, and beat together. Celery JSON wire task names and argument
shapes are preserved. Apply the existing database migration chain before
restarting processes; revision identities are retained. Rollback restores the
previous code/images and does not rewrite database history. Application
hosting, rollout, and database migrations remain separate operator tasks.

## Documentation

Every frontend and Python distribution build includes the documentation in the static bundle under `/docs/`, linked from the app footer. VitePress generates the site during frontend compilation; deployed Python and Nginx instances serve the prepared HTML, search index, and assets without it. The primary documentation URL is <https://camply.rocks/docs/>.

The main-branch workflow also publishes a GitHub Pages mirror after CI succeeds via `.github/workflows/publish.yaml`. It builds with `task docs:build` and publishes `build/docs` with the repository's `.github/actions/github-pages` action. Pull requests build and verify the site with `task docs:check`.

The mirror is available at <https://juftin.com/camply-web/>. Before its first deployment, a repository administrator must select **Settings → Pages → Build and deployment → Source: GitHub Actions**. Publishing uses the `github-pages` environment and job-scoped `pages: write` / `id-token: write` permissions with the standard `GITHUB_TOKEN`; no extra secret is needed. If setup is missing, enable Pages and rerun the failed documentation job. The app's bundled docs require no Pages configuration.

## Version rules

Camply vendors its Gitmoji rules in `.github/release-drafter.yml` for PR labels, changelog categories, and version selection. Autolabeler matches Gitmoji and their shortcodes from PR titles. Autolabeler can apply multiple matching labels. Release Drafter selects the highest matching version increment from merged PRs and defaults to patch when no rule selects another bump. A maintainer publishes the draft.

The Autolabeler syncs its managed labels when PRs open, reopen, receive commits, or are edited. Same-repository PRs use the pinned Autolabeler action directly. Fork PRs can be labeled manually. Automated fork labeling depends on upstream Release Drafter support for GitHub’s default event policy.

Check PR uses the same release categories to validate PRs after labeling. It also reruns when labels are added or removed manually. On a fork PR, add a matching release label if the check fails.

## Images

This repository publishes `ghcr.io/juftin/camply-web`. Reserve `ghcr.io/juftin/camply` for the future migration to `juftin/camply` and its new version series. This image rename retains the current repository's release history and version rules.

| Image                       | Tags for version 1.2.3                                |
| --------------------------- | ----------------------------------------------------- |
| `ghcr.io/juftin/camply-web` | `v1`, `v1.2.3`, `<seven-character-git-sha>`, `latest` |

One image includes Python, Nginx, and every application runtime extra. Compose runs the API, frontend, Celery workers, and beat as separate containers using this same image. The default command is `camply serve backend`; frontend, workers, and beat select `camply serve frontend`, `camply serve worker`, and `camply serve beat`. The frontend launcher renders package-owned Nginx templates at startup and automatically locates and serves the bundled frontend assets, with a same-origin `/api` proxy. The image carries OCI source, source-revision, and version labels and uses one `camply` GitHub Actions build cache.

Each release publishes full-version, major, and SHA tags for that image. The current main revision also publishes `latest`. The SHA tag is the first seven characters of the checked-out release commit, without a prefix (for example `0123456`). Publication requires `GITHUB_SHA`; the workflow supplies the full checked-out revision and retains it in the OCI revision label.

SHA images are published on every successful `main` build, including documentation and CI changes. Main builds carry development package versions and a `sha-<commit>` OCI version label. A main build or published release updates `latest` only when its source SHA is the current head of `main` at publication. A moving major tag such as `v1` advances only on stable releases within that major; a `2.0.0` release updates `v2` and leaves `v1` unchanged. Docker Bake maintains the image aliases, while the publish workflow advances the corresponding Git aliases.

Pin a full version or image digest when selecting an exact deployment version. The existing development Compose configuration builds local images; setting `CAMPLY_VERSION` alone does not switch it to pulling released images.

### Staging a paired web and API release

Push the candidate commit to a `staging/*` branch in `juftin/camply-web`.
The **publish staging image** workflow publishes the seven-character commit tag
and reports its digest in the run summary. The workflow leaves release and
`latest` tags alone. For the home lab, pin this digest in
`juftin/home-ops` under `kubernetes/workloads/apps/camply-dev/values.yaml`.

The mobile WebView migration relies on one public URL serving both the UI and
its API. For staging, select a published application image by digest and verify
its `org.opencontainers.image.revision` matches the intended source commit.
Serve the bundled frontend and API from that digest. In a distributed
deployment, pin both the frontend and backend services to the same digest.
The image includes the full source revision in the HTML entry, web release
file (`release.json`), and API release endpoint (`api/release`).

Before moving production traffic, dispatch the **publish** workflow with the
staged HTTPS URL and full source commit SHA. The verification job checks all
three responses at that URL. To run the same check locally, set
`CAMPLY_CANDIDATE_URL` and `CAMPLY_EXPECTED_REVISION` and run
`task release:verify-hosted`. Then check sign-in, campground search, and a
scan edit through the staged public URL, including the same-origin `/api/` path.
For a supported rollback, restore the prior digest for both services after
checking database migration compatibility. Repeat the smoke checks after the
rollback.

Production currently serves the Pages bundle with a separate API upstream.
At cutover, route the public hostname's web and API traffic to the paired
deployment and verify the public URL with the same check. Set the repository
variable `CAMPLY_HOSTED_RELEASE_MODE=paired` to stop independent production
Pages publication. Pull request previews keep their existing Pages deployment.
Keep the last known-good paired digest available for rollback.

### Hosted mobile compatibility and migration

All native builds use the hosted shell. Make the shell update available before
deploying the server change that retires the bundled app’s API access.
Installing the update over the existing app retains a valid saved HTTPS
server address, including its path prefix. Open Camply and sign in as
needed. If the server address has changed, open **Server settings** and
enter the new deployment URL or restore the hosted default.

| Feature         | Compatibility policy                                                                                                                                                                                                                                                       | Candidate status                                                    |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Core web access | Verify the installed hosted shell against the new paired server release and the prior deployment supported for rollback. Track the tested builds and deployment revisions for both platforms.                                                                              | Native upgrade and rollback exercise pending.                       |
| Native push     | Publish each supported shell and server combination after version negotiation, enrollment, background delivery, and account-bound tap handling pass on both platforms. A pairing without shared push capability uses the deployment's available web notification channels. | Available in builds with a relay origin and Firebase configuration. |

After the migration, ordinary changes to the deployment's UI and API ship
together in the server release. Changes to the installed shell or native
integrations still ship as app updates.

Before publishing the hosted shell to the stores, record the results and exact
supported builds in the [mobile compatibility exercise](../specs/20261224-175134-mobile-backend-compatibility/quickstart.md).
Verify saved-address migration, hosted sign-in, connection recovery, and
server and account isolation on both platforms. Run the upgrade and rollback
with the same installed builds and verify signed-device alerts for each
advertised push combination.

## Helm chart

The publisher uploads `oci://ghcr.io/juftin/charts/camply-web` after the corresponding images succeed, using exact SemVer tags only:

| Build          | Chart tag                | Default `appVersion` / image tag |
| -------------- | ------------------------ | -------------------------------- |
| Stable release | `2.54.0`                 | `v2.54.0`                        |
| Main branch    | `0.0.0-sha-<7-char-sha>` | `<7-char-sha>`                   |

`task helm:publish` validates `CI=true`, `GITHUB_SHA`, and an optional stable `RELEASE_VERSION`, packages one archive at `dist/helm/camply-web-<version>.tgz`, and pushes it with ORAS using Helm OCI config/content media types. Source `Chart.yaml` metadata stays untouched (`0.0.0` placeholders), and explicit `image.tag` or `image.digest` values override the packaged default.

Provision the namespace and database Secret as described in the [chart guide](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md), then install a published release:

```sh
helm upgrade --install camply oci://ghcr.io/juftin/charts/camply-web \
  --version 2.54.0 --namespace camply --create-namespace \
  -f my-values.yaml --wait --wait-for-jobs --timeout 15m
```

For a main build, pass `--version 0.0.0-sha-<short-sha>`. Use `image.digest` when the container image itself must be immutable.

`task helm:test` verifies packaged metadata, rendered images, upload failure propagation, and workflow ordering (with local OCI round trips when ORAS is installed, without contacting GHCR). `task helm:package` builds a development archive or accepts `-- --version 2.54.0 --app-version v2.54.0`. If chart publication fails after images succeed, rerun the **publish** workflow instead of deleting or recreating release tags.

## Repository setup

- Enable GitHub Actions and allow the pinned actions used by these workflows.
- Release Drafter uses the workflow token with Contents write and Pull requests read permissions. A maintainer publishes the draft to trigger the native release event.
- The publication and mobile jobs use their workflow tokens to upload release assets. The publisher uses its workflow token to publish GHCR images and Helm charts.
- Keep the existing [Renovate GitHub App](https://github.com/juftin/renovate/blob/main/.github/workflows/renovate.yaml) installed with Contents and Workflows write permissions for moving Git major aliases. The published-release workflow uses `APP_ID` and `APP_PRIVATE_KEY` for this step.
- For existing GHCR packages, grant `camply-web` write access under each package's **Manage Actions access** settings. Choose package visibility separately if anonymous pulls are desired.
- If repository rules restrict version tags, allow maintainers to create full-version tags and the GitHub App to create or update major aliases.
- Keep existing CI checks required for pull requests. `release.yaml` calls the unchanged CI jobs under a `ci` job; inspect the resulting check names after the first push before changing branch rules.

## Verification and recovery

Run `task release:test` to check exact release/main source selection and malformed-tag rejection, exercise version stamping with a fresh uv cache, inspect source archive metadata and required files, rebuild wheels from the sdists, verify draft and publication wiring, and validate real Docker Bake publication plans in temporary fixtures without pushing images. `task test` includes these checks. They require Node, uv, Task, tar, and Docker Buildx, but no Docker daemon or credentials. Dependency resolution and isolated builds may fetch metadata/build dependencies from the package index. `task dist` builds development-version sdists directly when inspecting the current checkout. Workflow syntax can also be checked with `actionlint`.

To inspect the current checkout's publication plan without building or pushing:

```bash
CI=true RELEASE_VERSION=1.2.3 GITHUB_SHA=$(git rev-parse HEAD) task publish -- --print
CI=true GITHUB_SHA=$(git rev-parse HEAD) task publish:latest -- --print
```

After merging, inspect the `release` workflow and draft. After a maintainer publishes the draft, inspect the `publish` workflow, the GitHub release's wheel/sdist pair, the GHCR image tags, the matching version at `ghcr.io/juftin/charts/camply-web`, and the matching Git major alias. Confirm the OCI revision label and major alias match the released full Git tag. Publishing to GitHub and GHCR is exercised only by the hosted workflow; local checks do not create releases.

If draft preparation fails, rerun the draft job. If artifact publication fails, rerun the affected **publish** jobs. They build from the same release tag. A published release can appear in GitHub while its artifacts are still building.
