# Attributions and Dependencies

`camply` is built on open data, Creative Commons media, open-source fonts, and community-maintained libraries. This page credits the map providers, photographers, type designers, and software dependencies that power the application.

For `camply`'s own licensing terms, see [License](license.md).

## Maps and geospatial data

| Component             | Credit                                                                | License / Terms          | Usage in camply                                                   |
| --------------------- | --------------------------------------------------------------------- | ------------------------ | ----------------------------------------------------------------- |
| Map rendering         | [MapLibre GL JS](https://maplibre.org/)                               | BSD-3-Clause             | Interactive Explore map and Provider Coverage map                 |
| Vector tiles & styles | [OpenFreeMap](https://openfreemap.org/)                               | Free public service      | Default `liberty` vector basemap (`VITE_MAP_STYLE_URL`)           |
| Map data              | [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors | ODbL 1.0                 | Underlying roads, parks, terrain, and geographic features         |
| Tile schema           | [OpenMapTiles](https://www.openmaptiles.org/)                         | CC-BY 4.0 / BSD-3-Clause | Vector tile schema used by OpenFreeMap                            |
| IP geolocation        | [ipapi.co](https://ipapi.co/)                                         | Service terms            | Optional rough initial map centering on unfiltered Explore visits |

Self-hosted deployments configured with a custom raster tile server (`VITE_MAP_TILE_URL`) display the instance's configured `VITE_MAP_ATTRIBUTION_TEXT` and `VITE_MAP_ATTRIBUTION_URL` in the map attribution control. See [Environment Variables](operations/CONFIGURATION.md) for details.

## Images, icons, and typography

### Photography

- **Homepage hero photograph:** _Swiftcurrent Lake, Glacier National Park_ by [Christopher Michel](https://commons.wikimedia.org/wiki/File:Swiftcurrent_Lake_Glacier_National_Park.jpg), licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0). The responsive WebP assets served by `camply` (`swiftcurrent-lake-960.webp`, `swiftcurrent-lake-1920.webp`, and `swiftcurrent-lake-3840.webp`) are resized derivatives of this work and remain licensed under CC BY-SA 4.0.

### Icons and brand assets

- **UI icons:** [Lucide](https://lucide.dev/) (`lucide-react`), licensed under the ISC License.
- **Provider logos:** Official agency and booking-system marks for Recreation.gov, ReserveAmerica, UseDirect, and GoingToCamp deployments are included solely to identify supported reservation providers in the campground catalog.
- **`camply` branding:** Custom wordmarks, tent icon, and favicons created for the `camply` project (`AGPL-3.0-or-later`).

### Fonts

- **Bitter:** Copyright 2011 [The Bitter Project Authors](https://github.com/solmatas/BitterPro), licensed under the [SIL Open Font License 1.1](https://openfontlicense.org) (`bitter-OFL.txt`).
- **Source Sans 3:** Copyright 2010–2020 [Adobe](https://github.com/adobe-fonts/source-sans), licensed under the [SIL Open Font License 1.1](https://scripts.sil.org/OFL) (`source-sans-3-OFL.txt`).

## Backend dependencies (Python)

`camply` targets Python 3.11+ and manages dependencies with [`uv`](https://docs.astral.sh/uv/) in [`pyproject.toml`](https://github.com/juftin/camply-web/blob/main/pyproject.toml).

### Core and CLI

| Package                          | Purpose                                               |
| -------------------------------- | ----------------------------------------------------- |
| `aiosqlite`                      | Async SQLite driver for standalone mode               |
| `alembic`                        | Database schema migrations                            |
| `click`                          | Command-line interface framework                      |
| `fake-useragent`                 | User-Agent headers for provider HTTP requests         |
| `httpx2`                         | Async and sync HTTP client                            |
| `ijson`                          | Streaming JSON parser for large provider catalogs     |
| `jiter`                          | Fast JSON parsing                                     |
| `platformdirs`                   | Cross-platform user data and config directories       |
| `pydantic` & `pydantic-settings` | Schema validation and typed environment configuration |
| `pyyaml`                         | YAML configuration file parsing                       |
| `rich`                           | Terminal formatting and tables for the CLI            |
| `sqlalchemy`                     | ORM and async database toolkit                        |
| `structlog`                      | Structured JSON and console logging                   |
| `tzdata` & `tzfpy`               | Timezone database and coordinate-to-timezone lookup   |

### Optional extras (`server`, `distributed`, `postgres`, `sentry`, `push-bridge`)

| Package                      | Extra                   | Purpose                                              |
| ---------------------------- | ----------------------- | ---------------------------------------------------- |
| `fastapi`                    | `server`                | REST API framework and OpenAPI schema generation     |
| `uvicorn` & `uvicorn-worker` | `server`                | ASGI web server and worker class                     |
| `gunicorn`                   | `server`                | Process manager for production server deployments    |
| `cryptography`               | `server`, `distributed` | Cryptographic primitives for Web Push and tokens     |
| `pyjwt`                      | `server`                | JSON Web Token verification and signing              |
| `pywebpush`                  | `server`, `distributed` | VAPID Web Push notification delivery                 |
| `prometheus-client`          | `server`, `distributed` | Prometheus metrics exposition                        |
| `celery`                     | `distributed`           | Distributed background task queue and beat scheduler |
| `redis`                      | `distributed`           | Valkey/Redis broker and cache client                 |
| `msgpack`                    | `distributed`           | Compact binary serialization for task payloads       |
| `psycopg`                    | `postgres`              | PostgreSQL database adapter                          |
| `sentry-sdk`                 | `sentry`                | Error tracking and performance monitoring            |
| `firebase-admin`             | `push-bridge`           | Firebase Cloud Messaging bridge for mobile push      |

## Frontend dependencies (TypeScript and React)

The web and mobile client is built with React, TypeScript, and Vite, managed with [`pnpm`](https://pnpm.io/) in [`package.json`](https://github.com/juftin/camply-web/blob/main/package.json).

### UI, styling, and visualization

| Package                                                                | Purpose                                                                                                                    |
| ---------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `react` & `react-dom`                                                  | UI component runtime                                                                                                       |
| `react-router-dom`                                                     | Client-side routing                                                                                                        |
| `tailwindcss` & `@tailwindcss/typography`                              | Utility-first CSS and prose styling                                                                                        |
| `@radix-ui/react-*`                                                    | Accessible dialog, dropdown, label, slot, and switch primitives (paired with [Shadcn/UI](https://ui.shadcn.com/) patterns) |
| `class-variance-authority`, `clsx`, `tailwind-merge`, `tw-animate-css` | Component variant and animation utilities                                                                                  |
| `lucide-react`                                                         | Icon components                                                                                                            |
| `maplibre-gl`                                                          | Interactive vector and raster maps                                                                                         |
| `recharts`                                                             | Availability and admin trend charts                                                                                        |
| `embla-carousel-react`                                                 | Campground photo carousel                                                                                                  |

### State, forms, authentication, and mobile

| Package                                                                             | Purpose                                        |
| ----------------------------------------------------------------------------------- | ---------------------------------------------- |
| `@tanstack/react-query`                                                             | Server state fetching and caching              |
| `axios`                                                                             | HTTP API client                                |
| `react-hook-form`, `@hookform/resolvers`, `zod`                                     | Form state management and schema validation    |
| `@auth0/auth0-react`                                                                | Optional Auth0 SPA authentication              |
| `dompurify`                                                                         | HTML sanitization                              |
| `@capacitor/core`, `@capacitor/app`, `@capacitor/browser`, `@capacitor/preferences` | Native iOS and Android wrapper and device APIs |

### Build, documentation, and quality tooling

| Tool                                                         | Purpose                                                                       |
| ------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| `vite` & `@vitejs/plugin-react`                              | Frontend dev server and production bundler                                    |
| `vitepress` & `mermaid`                                      | Documentation site generator and diagrams                                     |
| `typescript` & `@typescript/native`                          | Static type checking                                                          |
| `oxlint` & `oxfmt`                                           | JavaScript/TypeScript linting and formatting                                  |
| `vitest`, `@testing-library/react`, `@playwright/test`       | Unit, component, and visual snapshot testing                                  |
| `openapi-typescript` & `@openapitools/openapi-generator-cli` | Typed API client generation from OpenAPI                                      |
| `ruff`, `mypy`, `import-linter`, `pytest`                    | Python formatting, linting, type checking, architecture boundaries, and tests |
| `go-task`                                                    | Unified task runner (`Taskfile.yaml`)                                         |
