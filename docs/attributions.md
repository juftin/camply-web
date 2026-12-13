# Attributions and Dependencies

`camply` is built on open data, Creative Commons media, open-source fonts, and community-maintained libraries.

For `camply`'s own licensing terms, see [License](license.md).

## Maps and geospatial data

| Component             | Credit                                                                | License / Terms          | Usage in camply                                                   |
| --------------------- | --------------------------------------------------------------------- | ------------------------ | ----------------------------------------------------------------- |
| Map rendering         | [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js)          | BSD-3-Clause             | Interactive Explore map and Provider Coverage map                 |
| Vector tiles & styles | [OpenFreeMap](https://openfreemap.org/)                               | Free public service      | Default `liberty` vector basemap (`VITE_MAP_STYLE_URL`)           |
| Map data              | [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors | ODbL 1.0                 | Underlying roads, parks, terrain, and geographic features         |
| Tile schema           | [OpenMapTiles](https://github.com/openmaptiles/openmaptiles)          | CC-BY 4.0 / BSD-3-Clause | Vector tile schema used by OpenFreeMap                            |
| IP geolocation        | [ipapi.co](https://ipapi.co/)                                         | Service terms            | Optional rough initial map centering on unfiltered Explore visits |

Self-hosted deployments configured with a custom raster tile server (`VITE_MAP_TILE_URL`) display the instance's configured `VITE_MAP_ATTRIBUTION_TEXT` and `VITE_MAP_ATTRIBUTION_URL` in the map attribution control. See [Environment Variables](operations/CONFIGURATION.md) for details.

## Images, icons, and typography

### Photography

- **Homepage hero photograph:** _Swiftcurrent Lake, Glacier National Park_ by [Christopher Michel](https://commons.wikimedia.org/wiki/File:Swiftcurrent_Lake_Glacier_National_Park.jpg), licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0). The responsive WebP assets served by `camply` (`swiftcurrent-lake-960.webp`, `swiftcurrent-lake-1920.webp`, and `swiftcurrent-lake-3840.webp`) are resized derivatives of this work and remain licensed under CC BY-SA 4.0.

### Icons and brand assets

- **UI icons:** [Lucide](https://github.com/lucide-icons/lucide) (`lucide-react`), licensed under the ISC License.
- **Provider logos:** Official agency and booking-system marks for Recreation.gov, ReserveAmerica, UseDirect, and GoingToCamp deployments are included solely to identify supported reservation providers in the campground catalog.
- **`camply` branding:** Custom wordmarks, tent icon, and favicons created for the `camply` project (`AGPL-3.0-or-later`).

### Fonts

- **Bitter:** Copyright 2011 [The Bitter Project Authors](https://github.com/solmatas/BitterPro), licensed under the [SIL Open Font License 1.1](https://openfontlicense.org) (`bitter-OFL.txt`).
- **Source Sans 3:** Copyright 2010–2020 [Adobe](https://github.com/adobe-fonts/source-sans), licensed under the [SIL Open Font License 1.1](https://scripts.sil.org/OFL) (`source-sans-3-OFL.txt`).

## Backend dependencies (Python)

`camply` targets Python 3.11+ and manages dependencies with [`uv`](https://github.com/astral-sh/uv) in [`pyproject.toml`](https://github.com/juftin/camply-web/blob/main/pyproject.toml).

### Core and CLI

| Package                                                                                                                   | Purpose                                               |
| ------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| [`aiosqlite`](https://github.com/omnilib/aiosqlite)                                                                       | Async SQLite driver for standalone mode               |
| [`alembic`](https://github.com/sqlalchemy/alembic)                                                                        | Database schema migrations                            |
| [`click`](https://github.com/pallets/click)                                                                               | Command-line interface framework                      |
| [`fake-useragent`](https://github.com/fake-useragent/fake-useragent)                                                      | User-Agent headers for provider HTTP requests         |
| [`httpx2`](https://github.com/pydantic/httpx2)                                                                            | Async and sync HTTP client                            |
| [`ijson`](https://github.com/ICRAR/ijson)                                                                                 | Streaming JSON parser for large provider catalogs     |
| [`jiter`](https://github.com/pydantic/jiter)                                                                              | Fast JSON parsing                                     |
| [`platformdirs`](https://github.com/tox-dev/platformdirs)                                                                 | Cross-platform user data and config directories       |
| [`pydantic`](https://github.com/pydantic/pydantic) & [`pydantic-settings`](https://github.com/pydantic/pydantic-settings) | Schema validation and typed environment configuration |
| [`pyyaml`](https://github.com/yaml/pyyaml)                                                                                | YAML configuration file parsing                       |
| [`rich`](https://github.com/Textualize/rich)                                                                              | Terminal formatting and tables for the CLI            |
| [`sqlalchemy`](https://github.com/sqlalchemy/sqlalchemy)                                                                  | ORM and async database toolkit                        |
| [`structlog`](https://github.com/hynek/structlog)                                                                         | Structured JSON and console logging                   |
| [`tzdata`](https://github.com/python/tzdata) & [`tzfpy`](https://github.com/ringsaturn/tzfpy)                             | Timezone database and coordinate-to-timezone lookup   |

### Optional extras (`server`, `distributed`, `postgres`, `sentry`, `push-bridge`)

| Package                                                                                                       | Extra                   | Purpose                                              |
| ------------------------------------------------------------------------------------------------------------- | ----------------------- | ---------------------------------------------------- |
| [`fastapi`](https://github.com/fastapi/fastapi)                                                               | `server`                | REST API framework and OpenAPI schema generation     |
| [`uvicorn`](https://github.com/encode/uvicorn) & [`uvicorn-worker`](https://github.com/Kludex/uvicorn-worker) | `server`                | ASGI web server and worker class                     |
| [`gunicorn`](https://github.com/benoitc/gunicorn)                                                             | `server`                | Process manager for production server deployments    |
| [`cryptography`](https://github.com/pyca/cryptography)                                                        | `server`, `distributed` | Cryptographic primitives for Web Push and tokens     |
| [`pyjwt`](https://github.com/jpadilla/pyjwt)                                                                  | `server`                | JSON Web Token verification and signing              |
| [`pywebpush`](https://github.com/web-push-libs/pywebpush)                                                     | `server`, `distributed` | VAPID Web Push notification delivery                 |
| [`prometheus-client`](https://github.com/prometheus/client_python)                                            | `server`, `distributed` | Prometheus metrics exposition                        |
| [`celery`](https://github.com/celery/celery)                                                                  | `distributed`           | Distributed background task queue and beat scheduler |
| [`redis`](https://github.com/redis/redis-py)                                                                  | `distributed`           | Valkey/Redis broker and cache client                 |
| [`msgpack`](https://github.com/msgpack/msgpack-python)                                                        | `distributed`           | Compact binary serialization for task payloads       |
| [`psycopg`](https://github.com/psycopg/psycopg)                                                               | `postgres`              | PostgreSQL database adapter                          |
| [`sentry-sdk`](https://github.com/getsentry/sentry-python)                                                    | `sentry`                | Error tracking and performance monitoring            |
| [`firebase-admin`](https://github.com/firebase/firebase-admin-python)                                         | `push-bridge`           | Firebase Cloud Messaging bridge for mobile push      |

## Frontend dependencies (TypeScript and React)

The web and mobile client is built with React, TypeScript, and Vite, managed with [`pnpm`](https://github.com/pnpm/pnpm) in [`package.json`](https://github.com/juftin/camply-web/blob/main/package.json).

### UI, styling, and visualization

| Package                                                                                                                                                                                                                                   | Purpose                                                                                                                             |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| [`react`](https://github.com/facebook/react) & [`react-dom`](https://github.com/facebook/react)                                                                                                                                           | UI component runtime                                                                                                                |
| [`react-router-dom`](https://github.com/remix-run/react-router)                                                                                                                                                                           | Client-side routing                                                                                                                 |
| [`tailwindcss`](https://github.com/tailwindlabs/tailwindcss) & [`@tailwindcss/typography`](https://github.com/tailwindlabs/tailwindcss-typography)                                                                                        | Utility-first CSS and prose styling                                                                                                 |
| [`@radix-ui/react-*`](https://github.com/radix-ui/primitives)                                                                                                                                                                             | Accessible dialog, dropdown, label, slot, and switch primitives (paired with [Shadcn/UI](https://github.com/shadcn-ui/ui) patterns) |
| [`class-variance-authority`](https://github.com/joe-bell/cva), [`clsx`](https://github.com/lukeed/clsx), [`tailwind-merge`](https://github.com/dcastil/tailwind-merge), [`tw-animate-css`](https://github.com/Wombosvideo/tw-animate-css) | Component variant and animation utilities                                                                                           |
| [`lucide-react`](https://github.com/lucide-icons/lucide)                                                                                                                                                                                  | Icon components                                                                                                                     |
| [`maplibre-gl`](https://github.com/maplibre/maplibre-gl-js)                                                                                                                                                                               | Interactive vector and raster maps                                                                                                  |
| [`recharts`](https://github.com/recharts/recharts)                                                                                                                                                                                        | Availability and admin trend charts                                                                                                 |
| [`embla-carousel-react`](https://github.com/davidjerleke/embla-carousel)                                                                                                                                                                  | Campground photo carousel                                                                                                           |

### State, forms, authentication, and mobile

| Package                                                                                                                                                                                    | Purpose                                        |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------- |
| [`@tanstack/react-query`](https://github.com/TanStack/query)                                                                                                                               | Server state fetching and caching              |
| [`axios`](https://github.com/axios/axios)                                                                                                                                                  | HTTP API client                                |
| [`react-hook-form`](https://github.com/react-hook-form/react-hook-form), [`@hookform/resolvers`](https://github.com/react-hook-form/resolvers), [`zod`](https://github.com/colinhacks/zod) | Form state management and schema validation    |
| [`@auth0/auth0-react`](https://github.com/auth0/auth0-react)                                                                                                                               | Optional Auth0 SPA authentication              |
| [`dompurify`](https://github.com/cure53/DOMPurify)                                                                                                                                         | HTML sanitization                              |
| [`@capacitor/core`](https://github.com/ionic-team/capacitor), `@capacitor/app`, `@capacitor/browser`, `@capacitor/preferences`                                                             | Native iOS and Android wrapper and device APIs |

### Build, documentation, and quality tooling

| Tool                                                                                                                                                                                                       | Purpose                                                                       |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| [`vite`](https://github.com/vitejs/vite) & [`@vitejs/plugin-react`](https://github.com/vitejs/vite-plugin-react)                                                                                           | Frontend dev server and production bundler                                    |
| [`vitepress`](https://github.com/vuejs/vitepress) & [`mermaid`](https://github.com/mermaid-js/mermaid)                                                                                                     | Documentation site generator and diagrams                                     |
| [`typescript`](https://github.com/microsoft/TypeScript) & [`@typescript/native`](https://github.com/microsoft/typescript-go)                                                                               | Static type checking                                                          |
| [`oxlint`](https://github.com/oxc-project/oxc) & [`oxfmt`](https://github.com/oxc-project/oxc)                                                                                                             | JavaScript/TypeScript linting and formatting                                  |
| [`vitest`](https://github.com/vitest-dev/vitest), [`@testing-library/react`](https://github.com/testing-library/react-testing-library), [`@playwright/test`](https://github.com/microsoft/playwright)      | Unit, component, and visual snapshot testing                                  |
| [`openapi-typescript`](https://github.com/openapi-ts/openapi-typescript) & [`@openapitools/openapi-generator-cli`](https://github.com/OpenAPITools/openapi-generator-cli)                                  | Typed API client generation from OpenAPI                                      |
| [`ruff`](https://github.com/astral-sh/ruff), [`mypy`](https://github.com/python/mypy), [`import-linter`](https://github.com/import-linter/import-linter), [`pytest`](https://github.com/pytest-dev/pytest) | Python formatting, linting, type checking, architecture boundaries, and tests |
| [`go-task`](https://github.com/go-task/task)                                                                                                                                                               | Unified task runner (`Taskfile.yaml`)                                         |
