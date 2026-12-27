<div align="center">

# camply

<a href="https://camply.rocks">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="src/frontend/public/branding/camply-icon.svg">
    <img src="docs/public/branding/camply-logo-animation.svg" width="400" alt="camply tent in the mountains from day to night">
  </picture>
</a>
</div>

<p align="center">
  <a href="https://github.com/juftin/camply-web"><img src="https://img.shields.io/github/v/release/juftin/camply-web?color=blue&label=camply-web" height="16" alt="Release"></a>
  <a href="https://github.com/fastapi/fastapi"><img src="https://img.shields.io/badge/fastapi-%23009688.svg?label=backend&logo=python" height="16" alt="FastAPI"></a>
  <a href="https://github.com/facebook/react"><img src="https://img.shields.io/badge/react-%2320232A.svg?label=frontend&logo=javascript" height="16" alt="React"></a>
  <a href="https://github.com/ionic-team/capacitor"><img src="https://img.shields.io/badge/capacitor-119EFF?label=mobile&logo=capacitor" height="16" alt="Capacitor"></a>
  <a href="https://github.com/juftin/camply-web/pkgs/container/camply-web"><img src="https://img.shields.io/badge/ghcr-blue?label=docker&logo=docker" height="16" alt="Container Registry"></a>
  <a href="https://github.com/juftin/camply-web/blob/main/LICENSE"><img src="https://img.shields.io/github/license/juftin/camply-web?color=blue&label=license" height="16" alt="GitHub License"></a>
  <a href="https://github.com/juftin/camply-web/actions/workflows/release.yaml?query=branch%3Amain"><img src="https://img.shields.io/github/actions/workflow/status/juftin/camply-web/release.yaml?branch=main&label=ci" height="16" alt="Testing Status"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" height="16" alt="uv"></a>
  <a href="https://github.com/pnpm/pnpm"><img src="https://img.shields.io/badge/pnpm---?message=pnpm&logo=pnpm&color=%23F69220&labelColor=grey" height="16" alt="pnpm"></a>
  <a href="https://github.com/vitejs/vite"><img src="https://img.shields.io/badge/vite---?message=vite&logo=vite&color=%23646CFF&labelColor=grey" height="16" alt="Vite"></a>
  <a href="https://github.com/go-task/task"><img src="https://img.shields.io/badge/task---?message=task&logo=task&color=teal&labelColor=grey" height="16" alt="task"></a>
  <a href="https://github.com/pre-commit/pre-commit"><img src="https://img.shields.io/badge/pre--commit-enabled-lightgreen?logo=pre-commit" height="16" alt="pre-commit"></a>
  <a href="https://github.com/release-drafter/release-drafter"><img src="https://img.shields.io/badge/release-drafter-orange" height="16" alt="Release Drafter"></a>
  <a href="https://gitmoji.dev"><img src="https://img.shields.io/badge/gitmoji-%20😜%20😍-FFDD67.svg" height="16" alt="Gitmoji"></a>
</p>

`camply` monitors campsite cancellations across [26 booking providers](docs/providers.md)—including Recreation.gov, ReserveCalifornia, ReserveAmerica, and US, Canadian, and Australian park systems—and sends alerts when matching dates open up. Use it at [camply.rocks](https://camply.rocks), from the command line, or on your own server.

> [!NOTE]
> This repository hosts camply v2 development. When v2 reaches a stable release, it will move back to [github.com/juftin/camply](https://github.com/juftin/camply) and the package will be renamed from `camply-web` to `camply`. Version 2 introduces breaking changes to the CLI and configuration compared to v1.

## Quick start

- **Web app.** Open [camply.rocks](https://camply.rocks) to browse campgrounds, save scans, and receive browser/PWA push, Pushover, or ntfy alerts.
- **Command line.** Install the CLI with [uv](https://docs.astral.sh/uv/) and search without a database or account:

  ```bash
  uv tool install git+https://github.com/juftin/camply-web
  ```

  Discover campgrounds:

  ```bash
  camply recreation-areas --search "Glacier National Park"
  camply campgrounds --search "Fire Lookout Towers" --state CA
  camply --provider ReserveCalifornia campgrounds --search redwood
  ```

  Watch Glacier National Park continuously for a 3-night stay:

  ```bash
  camply campsites \
    --rec-area 2725 \
    --start-date 2027-07-10 \
    --end-date 2027-07-18 \
    --nights 3
  ```

- **Self-hosted.** Install the server package with [uv](https://docs.astral.sh/uv/) and start the app locally with SQLite:

  ```bash
  uv tool install "camply-web[server] @ git+https://github.com/juftin/camply-web"
  camply serve
  ```

  Open <http://127.0.0.1:8000> and run **Sync Providers** in **Admin Operations** to load campgrounds. Browser/PWA push notifications work over HTTPS automatically; Pushover and ntfy are optional. Set up authentication before exposing your instance to other people.

## Documentation

Read the full docs at [camply.rocks/docs](https://camply.rocks/docs/), or open `/docs/` on a self-hosted instance:

- **Using camply.** [Web app guide](docs/using-camply.md), [CLI guide](docs/cli.md), [CLI YAML configuration](docs/cli-yaml.md), and [supported providers](docs/providers.md).
- **Self-hosting.** [Deployment options](docs/self-hosting/index.md), [standalone setup](docs/self-hosting/standalone.md), [Docker and Kubernetes](docs/self-hosting/containers.md), [configuration](docs/self-hosting/configuration.md), and [maintenance](docs/self-hosting/maintenance.md).
- **Contributing.** [Technical docs](docs/technical/index.md), [technical reference](docs/reference.md), and [contributing guide](docs/CONTRIBUTING.md).
