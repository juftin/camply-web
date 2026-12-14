# Release Operations

CI, GitHub release drafting, container images, Helm charts, and documentation publishing for `camply-web`.

## Flow

Every push to `main` starts `.github/workflows/release.yaml` and runs the full CI suite. After CI succeeds, [Release Drafter](https://github.com/juftin/release-drafter) updates the GitHub draft when the commits since the last stable tag warrant a release. The draft targets the exact verified commit. The same CI run independently calls the publisher to update the SHA images and charts. The publisher updates `latest` when the build is for the current `main` revision. Drafting and publication run in `juftin/camply-web`.

The draft job builds the Python wheel and sdist before updating the draft, then attaches both for the verified commit. After that job succeeds, a maintainer reviews the draft and publishes it from GitHub. The native `release: published` event starts `.github/workflows/publish.yaml`, which checks out the stable full-version tag, stamps the version, publishes versioned images and charts, and builds the mobile releases.

Main runs are serialized without cancelling an active run. Artifact publication shares a queue across both entrypoints. Pending runs stay queued when another run arrives, up to GitHub’s queue limit.

```mermaid
flowchart LR
    Push[Push to main] --> CI[Complete CI suite]
    CI --> Draft[Build and attach Python artifacts to draft]
    CI --> Docs[Publish docs to GitHub Pages]
    CI --> Pages[Publish verified frontend to Cloudflare Pages]
    CI --> Main[Publish SHA and eligible latest tags]
    Draft --> Review[Maintainer publishes release]
    Review --> Tagged[Check out exact release tag]
    Tagged --> Assets[Attach mobile artifacts]
    Tagged --> Versioned[Publish versioned images and charts]
```

## CI test reports

Open the workflow run's **Summary** from the pull request's **Checks** tab or the repository's **Actions** tab. Backend Python, backend packaging, and frontend test jobs publish JUnit test summaries and failure annotations via `mikepenz/action-junit-report`.

The **Artifacts** list provides downloadable JUnit reports for each Python version, backend packaging, and frontend tests, even when tests fail or run on fork pull requests. The frontend artifact includes a browsable HTML coverage report (`coverage/index.html`) alongside Cobertura XML (`coverage/coverage.xml`). On same-repository pull requests, CI posts and updates matching coverage and test-count comments for both backend (Python 3.15) and frontend via `MishaKav/pytest-coverage-comment`, plus a live CI status comment via `actions/github-script` that updates across workflow stages.

Run `CI=true task frontend:test` or `CI=true task backend:test` locally to produce the corresponding reports in `tmp/ci-reports`. The **frontend - cloudflare pages** check builds the frontend and exercises its API proxy locally during full CI runs.

With Cloudflare configured, the Pages check publishes a stable `pr-<number>.camply-81r.pages.dev` preview for same-repository pull requests. A dedicated sticky Cloudflare Pages comment shows the latest commit, deployment status, and workflow logs. On success it links both the individual deployment and the stable PR preview. The stable link also appears in the workflow run summary. Fork and Dependabot PRs run the build and integration checks without deployment credentials. The main-branch release workflow publishes the CI-built bundle and matching Pages Functions after CI succeeds. [Cloudflare Pages cutover](CONFIGURATION.md#switch-the-existing-project-to-github-actions)

Add the `skip-ci` label to a pull request to run only the Cloudflare Pages preview build and deployment. The usual preview eligibility rules apply. Adding or removing a label starts a new CI run and cancels the older run for that pull request. Remove `skip-ci` to run the full suite again. Main-branch release runs and manual CI runs always use the full suite.

The draft job runs `task release:prepare RELEASE_VERSION=1.2.3` and `task dist` at the verified revision. Preparation stamps the `camply-web` distribution, updates `uv.lock`, and sets the frontend package version in the runner. The wheel and sdist carry the commit SHA as their asset label. Retrying the draft job replaces incomplete or stale distributions.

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

The main-branch workflow also publishes a GitHub Pages mirror after CI succeeds. It builds with `task docs:build` and publishes `build/docs` with the repository's `.github/actions/github-pages` action. Pull requests build and verify the site with `task docs:check`.

The mirror is available at <https://juftin.com/camply-web/>. Before its first deployment, a repository administrator must select **Settings → Pages → Build and deployment → Source: GitHub Actions**. Publishing uses the `github-pages` environment and job-scoped `pages: write` / `id-token: write` permissions with the standard `GITHUB_TOKEN`; no extra secret is needed. If setup is missing, enable Pages and rerun the failed documentation job. The app's bundled docs require no Pages configuration.

## Version rules

Release Drafter labels PRs when they open, reopen, receive commits, or have their title edited. It applies `release:major` for 💥, `release:minor` for ✨, `release:patch` for 🐛, 🚑, and 🔒, or `release:none` for other changes. The equivalent Gitmoji shortcodes also work. The workflow updates these four labels on title changes and preserves other PR labels. Same-repository PRs use Release Drafter’s Autolabeler directly. Fork PRs signal a default-branch workflow that reads the current PR title and release rules through the GitHub API. Fork labeling starts after GitHub runs the signal workflow, which may require maintainer approval.

The same Gitmoji rules determine release eligibility from commit subjects on `main` since the last stable tag. The highest bump wins. A commit message with `[skip release]` or `[release skip]` cannot trigger a bump. Other commits appear in release notes when a qualifying change lands. If the repository has no stable tag, the first qualifying version is `1.0.0`. Review the proposed `vMAJOR.MINOR.PATCH` tag and target commit before publishing.

## Images

This repository publishes `ghcr.io/juftin/camply-web`. Reserve `ghcr.io/juftin/camply` for the future migration to `juftin/camply` and its new version series. This image rename retains the current repository's release history and version rules.

| Image                       | Tags for version 1.2.3                                |
| --------------------------- | ----------------------------------------------------- |
| `ghcr.io/juftin/camply-web` | `v1`, `v1.2.3`, `<seven-character-git-sha>`, `latest` |

One image includes Python, Nginx, and every application runtime extra. Compose runs the API, frontend, Celery workers, and beat as separate containers using this same image. The default command is `camply serve backend`; frontend, workers, and beat select `camply serve frontend`, `camply serve worker`, and `camply serve beat`. The frontend launcher renders package-owned Nginx templates at startup and automatically locates and serves the bundled frontend assets, with a same-origin `/api` proxy. The image carries OCI source, source-revision, and version labels and uses one `camply` GitHub Actions build cache.

Each release publishes full-version, major, and SHA tags for that image. The current main revision also publishes `latest`. The SHA tag is the first seven characters of the checked-out release commit, without a prefix (for example `0123456`). Publication requires `GITHUB_SHA`; the workflow supplies the full checked-out revision and retains it in the OCI revision label.

SHA images are published on every successful `main` build, including documentation and CI changes. Main builds carry development package versions and a `sha-<commit>` OCI version label. A main build or published release updates `latest` and `latest-push-bridge` only when its source SHA is the current head of `main` at publication. A moving major tag such as `v1` advances only on stable releases within that major; a `2.0.0` release updates `v2` and leaves `v1` unchanged. Docker Bake maintains the image aliases, while the publish workflow advances the corresponding Git aliases.

Pin a full version or image digest when selecting an exact deployment version. The existing development Compose configuration builds local images; setting `CAMPLY_VERSION` alone does not switch it to pulling released images.

## Helm chart

The publisher uploads `oci://ghcr.io/juftin/charts/camply-web` after the
corresponding images succeed. Each stable release publishes chart tags `vMAJOR`,
`vMAJOR.MINOR.PATCH` and the seven-character checked-out Git SHA. The current main revision also publishes `latest`.
Each chart variant defaults to the identically tagged upstream image, including
`latest` selecting `ghcr.io/juftin/camply-web:latest`. The unprefixed semantic tag
(`1.2.3`) is retained for existing consumers and selects `v1.2.3`. Successful main builds publish the SHA and, for the current main revision, `latest`.

Chart metadata retains a valid semantic version (`1.2.3` for release variants,
`0.0.0-sha-<short-sha>` for main builds), while appVersion records each variant's
image tag. The chart name is `camply-web`; `nameOverride: camply` preserves resource
names and selectors. Explicit `image.tag` and `image.digest` still override the
packaged default. Source metadata is unchanged by packaging.

The publisher installs Helm and ORAS, reuses the Docker login with the runtime
`GITHUB_TOKEN`, and runs `task helm:publish` after image publication. The task
validates `CI=true`, `GITHUB_SHA`, and an optional stable `RELEASE_VERSION`, then
packages separate variants under `dist/helm/TAG/` and uploads them with Helm OCI
config/content media types. ORAS supplies the registry aliases that `helm push`
restricts to semantic versions. Upload failures fail the workflow.

Provision the namespace and database Secret as described in the
[chart guide](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md), then install a published release:

```sh
helm upgrade --install camply oci://ghcr.io/juftin/charts/camply-web \
  --version v1.2.3 --namespace camply --create-namespace \
  -f my-values.yaml --wait --wait-for-jobs --timeout 15m
```

For `latest`, major, or SHA aliases, resolve the exact chart digest to bypass
Helm's semantic version tag filtering:

```sh
helm upgrade --install camply \
  "oci://ghcr.io/juftin/charts/camply-web@$(oras resolve ghcr.io/juftin/charts/camply-web:latest)" \
  --namespace camply --create-namespace \
  -f my-values.yaml --wait --wait-for-jobs --timeout 15m
```

Replace `latest` with another desired chart tag. This fixes chart content; use
`image.digest` to fix a moving image tag as well. See the
[Helm OCI rules](https://docs.helm.sh/docs/v3/topics/registries/) and
[ORAS push reference](https://oras.land/docs/commands/oras_push/).

`task helm:test` verifies real archive metadata/rendered images for every tag,
invalid contexts, upload failure propagation, and workflow ordering. With ORAS
installed, it also publishes to local OCI layouts and installs every alias by
digest through a read-only test registry with Helm 3/4. Tests do not contact GHCR.
`task helm:package` still creates a development archive, or accepts
`-- --version 1.2.3 --app-version v1.2.3` to inspect a release locally. Hosted
publication requires package write access to `juftin/charts/camply-web`; configure
its Actions access and visibility separately from the image package. If chart
publication fails after the image succeeds, rerun the same **publish** workflow
to complete its tags. Do not create or delete release tags to retry an upload.

## Repository setup

- Enable GitHub Actions and allow the pinned actions used by these workflows.
- Release Drafter uses the workflow token with Contents write and Pull requests read permissions. A maintainer publishes the draft to trigger the native release event.
- The draft job and mobile publisher use their workflow tokens to upload release assets. The publisher uses its workflow token to publish GHCR images and Helm charts.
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

After merging, inspect the `release` workflow and draft. After a maintainer publishes the draft, inspect the `publish` workflow, the GitHub release's wheel/sdist pair, the GHCR image tags, the matching version at `ghcr.io/juftin/charts/camply-web`, and the matching Git major alias. The publisher also creates `latest-push-bridge` and, for a release, `v<version>-push-bridge`; these variants include Firebase Admin for the hosted relay. Confirm the OCI revision label and major alias match the released full Git tag. Publishing to GitHub and GHCR is exercised only by the hosted workflow; local checks do not create releases.

If draft preparation or uploads fail, rerun the draft job before publishing. If artifact publication fails, rerun the affected **publish** jobs. They build from the same release tag. A published release can appear in GitHub while its artifacts are still building.
