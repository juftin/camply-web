<div align="center">

# camply

<a href="https://camply.rocks">
  <img src="src/frontend/public/branding/camply-icon.svg" width="400" alt="camply">
</a>
</div>

<p align="center">
  <a href="https://github.com/juftin/camply-web"><img src="https://img.shields.io/github/v/release/juftin/camply-web?color=blue&label=camply-web" alt="Release"></a>
  <a href="https://github.com/fastapi/fastapi"><img src="https://img.shields.io/badge/fastapi-%23009688.svg?label=backend&logo=python" alt="FastAPI"></a>
  <a href="https://github.com/facebook/react"><img src="https://img.shields.io/badge/react-%2320232A.svg?label=frontend&logo=javascript" alt="React"></a>
  <a href="https://github.com/juftin/camply-web"><img src="https://img.shields.io/badge/capacitor-119EFF?label=mobile&logo=capacitor" alt="Capacitor"></a>
  <a href="https://github.com/juftin/camply-web/pkgs/container/camply-web"><img src="https://img.shields.io/github/v/release/juftin/camply-web?color=blue&label=docker&logo=docker" alt="Container Version"></a>
  <a href="https://github.com/juftin/camply-web/blob/main/LICENSE"><img src="https://img.shields.io/github/license/juftin/camply-web?color=blue&label=license" alt="GitHub License"></a>
  <a href="https://github.com/juftin/camply-web/actions/workflows/release.yaml?query=branch%3Amain"><img src="https://img.shields.io/github/actions/workflow/status/juftin/camply-web/release.yaml?branch=main&label=ci" alt="Testing Status"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" alt="uv"></a>
  <a href="https://github.com/pnpm/pnpm"><img src="https://img.shields.io/badge/pnpm---?message=pnpm&logo=pnpm&color=%23F69220&labelColor=grey" alt="pnpm"></a>
  <a href="https://github.com/vitejs/vite"><img src="https://img.shields.io/badge/vite---?message=vite&logo=vite&color=%23646CFF&labelColor=grey" alt="Vite"></a>
  <a href="https://github.com/go-task/task"><img src="https://img.shields.io/badge/task---?message=task&logo=task&color=teal&labelColor=grey" alt="task"></a>
  <a href="https://github.com/pre-commit/pre-commit"><img src="https://img.shields.io/badge/pre--commit-enabled-lightgreen?logo=pre-commit" alt="pre-commit"></a>
  <a href="https://github.com/release-drafter/release-drafter"><img src="https://img.shields.io/badge/release-drafter-orange" alt="Release Drafter"></a>
  <a href="https://gitmoji.dev"><img src="https://img.shields.io/badge/gitmoji-%20😜%20😍-FFDD67.svg" alt="Gitmoji"></a>
</p>

**`camply`**, the campsite finder ⛺️, is a tool to help you book a campsite online. Finding reservations at sold out campgrounds can be tough. That's where camply comes in. It searches thousands of campgrounds across the world via the APIs of booking services like [recreation.gov](https://recreation.gov). It continuously checks for cancellations and availabilities to pop up - once a campsite becomes available, camply sends you a notification to book your spot!

Use it at [camply.rocks](https://camply.rocks), from the command line, or on your own server.

> [!NOTE]
> This repository hosts camply v2 development. When v2 reaches a stable release, it will move back to [github.com/juftin/camply](https://github.com/juftin/camply) and the package will be renamed from `camply-web` to `camply`. Version 2 introduces breaking changes to the CLI and configuration compared to v1.

## Quick start

- **Web app.** Open [camply.rocks](https://camply.rocks) to browse campgrounds, save scans, and receive Pushover or ntfy alerts.
- **Command line.** Install the CLI with [uv](https://docs.astral.sh/uv/) and search without a database or account:

  ```bash
  uv tool install git+https://github.com/juftin/camply-web
  ```

  Search for campgrounds:

  ```bash
  camply recreation-areas --search "Glacier National Park"
  ```

  ```bash
  camply campgrounds --search "Fire Lookout Towers" --state CA
  ```

  ```bash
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

- **Self-hosted.** Install the server package with [uv](https://docs.astral.sh/uv/):

  ```bash
  uv tool install "camply-web[server] @ git+https://github.com/juftin/camply-web"
  ```

  Start the web app locally with SQLite:

  ```bash
  camply serve
  ```

  Open <http://127.0.0.1:8000>, run **Sync Providers** in Admin Operations to load campgrounds, and configure Pushover or ntfy for alerts. Set up authentication before exposing your instance to other people.

## Documentation

Read the full docs at [camply.rocks/docs](https://camply.rocks/docs/), or open `/docs/` on a self-hosted instance:

- **Using camply.** [Web app guide](docs/using-camply.md) and [CLI guide](docs/cli.md).
- **Self-hosting.** [Deployment options](docs/self-hosting/index.md), [standalone setup](docs/self-hosting/standalone.md), [Docker and Kubernetes](docs/self-hosting/containers.md), [configuration](docs/self-hosting/configuration.md), and [maintenance](docs/self-hosting/maintenance.md).
- **Contributing.** [Technical docs](docs/technical/index.md), [technical reference](docs/reference.md), and [contributing guide](docs/CONTRIBUTING.md).
