# Docker and Kubernetes

Run camply in containers as a single SQLite container, a Tailscale-private instance, a distributed Compose stack, or a Kubernetes Helm release.

## Choose a Docker Compose flavor

Compose files under `deploy/compose/` pull published `ghcr.io/juftin/camply-web` images with no repository checkout or local build required. The root `docker-compose.yaml` builds from source for development.

| Flavor                    | File                                            | Containers                                                                      | Database   | Auth default | Best for                                                                                                          |
| ------------------------- | ----------------------------------------------- | ------------------------------------------------------------------------------- | ---------- | ------------ | ----------------------------------------------------------------------------------------------------------------- |
| **Distributed (Default)** | `deploy/compose/docker-compose.yaml`            | 7 (`frontend`, `backend`, `worker`, `beat`, `db`, `valkey`, `victoria-metrics`) | PostgreSQL | `none`       | Quick-start distributed self-hosting from published images                                                        |
| **Standalone**            | `deploy/compose/docker-compose.standalone.yaml` | 1 (`camply`)                                                                    | SQLite     | `none`       | Personal or small-group Docker hosts ([guide](standalone.md#run-with-docker-compose))                             |
| **Tailscale**             | `deploy/compose/docker-compose.tailscale.yaml`  | 2 (`tailscale`, `camply`)                                                       | SQLite     | `session`    | Private HTTPS access on your tailnet ([guide](standalone.md#private-access-and-pwa-notifications-with-tailscale)) |
| **Production**            | `deploy/compose/docker-compose.production.yaml` | 7 (`frontend`, `backend`, `worker`, `beat`, `db`, `valkey`, `victoria-metrics`) | PostgreSQL | `session`    | Hardened self-hosted production behind HTTPS                                                                      |
| **Local Development**     | `docker-compose.yaml` (root)                    | 7 (`frontend`, `backend`, `worker`, `beat`, `db`, `valkey`, `victoria-metrics`) | PostgreSQL | `none`       | Building from a checkout ([Developer Guide](../development/DEVELOPER_GUIDE.md))                                   |

See the [Compose deployment reference](https://github.com/juftin/camply-web/blob/main/deploy/compose/README.md) for a quick file summary.

## Distributed quick start

Download the Compose file and run the full distributed stack (PostgreSQL, Valkey, Celery workers, Celery beat, Nginx, and VictoriaMetrics) from published GHCR images:

```bash
curl -LO https://raw.githubusercontent.com/juftin/camply-web/main/deploy/compose/docker-compose.yaml
docker compose -f docker-compose.yaml up -d
```

Open <http://localhost> (port `80` by default, controlled by `FRONTEND_PORT`). Data lives in named volumes (`db_data`, `valkey_data`, `victoria_metrics_data`, `camply_cache`), and VictoriaMetrics configuration is embedded inline. Switch to `docker-compose.production.yaml` (or configure [authentication](configuration.md#authentication), strong credentials, and HTTPS) before exposing the stack beyond a trusted network.

## Production distributed

1. Download the production Compose file and environment template into a deployment directory:

   ```bash
   curl -LO https://raw.githubusercontent.com/juftin/camply-web/main/deploy/compose/docker-compose.production.yaml
   curl -o .env https://raw.githubusercontent.com/juftin/camply-web/main/deploy/compose/production.env.example
   ```

2. Generate a signing secret and edit `.env`:

   ```bash
   openssl rand -hex 32
   ```

   Set strong values for `POSTGRES_PASSWORD`, `CAMPLY_LOGIN_USERNAME`, `CAMPLY_LOGIN_PASSWORD`, and `CAMPLY_SESSION_SECRET` (or set `CAMPLY_AUTH_MODE=auth0`), and set `CAMPLY_APP_URL` and `CAMPLY_CORS_ORIGINS` to your public HTTPS origin (for example `https://camply.example.com`).

3. Start the stack:

   ```bash
   docker compose -f docker-compose.production.yaml up -d
   ```

Production Compose enforces several safeguards by default:

- **Explicit secrets:** Compose refuses to start without `POSTGRES_PASSWORD` and `CAMPLY_APP_URL`, and `session` mode requires explicit credentials plus a 32+ character `CAMPLY_SESSION_SECRET`.
- **Network isolation:** PostgreSQL, Valkey, VictoriaMetrics, and the API publish no host ports. Only `frontend` binds `${FRONTEND_BIND:-127.0.0.1}:${FRONTEND_PORT:-8080}:8080`.
- **Self-contained storage and logs:** Named volumes (`db_data`, `valkey_data`, `victoria_metrics_data`, `camply_cache`), inline VictoriaMetrics config, `restart: unless-stopped`, JSON log rotation (`max-size: 10m`, `max-file: 3`), role-specific health checks, graceful stops, and optional `CAMPLY_SENTRY_DSN`.

The scheduler runs `camply serve beat --sync-providers` after the API applies migrations and passes health checks, importing the catalog automatically on first boot.

## Standalone and Tailscale

- For a single SQLite container without backing services, see [Standalone: Run with Docker Compose](standalone.md#run-with-docker-compose).
- For private HTTPS access and Web Push over a tailnet with zero open ports, see [Standalone: Private access with Tailscale](standalone.md#private-access-and-pwa-notifications-with-tailscale).

## Local development

For source builds and local debugging with the root `docker-compose.yaml`, follow the [Developer Guide](../development/DEVELOPER_GUIDE.md). Do not expose the root development Compose file directly to the internet.

## Reverse proxy and TLS termination

Both `docker-compose.production.yaml` (`127.0.0.1:8080`) and `docker-compose.standalone.yaml` (`127.0.0.1:8000`) bind to loopback by default so a reverse proxy (Caddy, Nginx, Traefik, or Cloudflare Tunnel) can terminate TLS:

```text
camply.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

When serving behind HTTPS:

- Keep `CAMPLY_SESSION_COOKIE_SECURE=true`.
- Set `CAMPLY_APP_URL=https://camply.example.com` so summary notification links open your domain.
- Set `CAMPLY_CORS_ORIGINS='["https://camply.example.com"]'` so password login and CORS trust your origin.
- If your reverse proxy runs in another container or host, override `FRONTEND_BIND` (or `CAMPLY_BIND` for standalone) or attach the container to your proxy's Docker network.

## Lifecycle, backups, and upgrades

```bash
docker compose -f docker-compose.production.yaml ps
docker compose -f docker-compose.production.yaml logs -f
docker compose -f docker-compose.production.yaml pull
docker compose -f docker-compose.production.yaml up -d
docker compose -f docker-compose.production.yaml down
```

`docker compose down` keeps named volumes intact. Pin a specific release tag with `CAMPLY_VERSION=v2.54.0` (or track the `v2` major alias). See [Maintenance](maintenance.md) for backups, restores, and migrations.

## Kubernetes with Helm

The [camply Helm chart](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md) deploys the distributed stack to Kubernetes with migration startup gates, health probes, persistent storage, optional bundled PostgreSQL, Valkey, and VictoriaMetrics, and Ingress or Gateway API routing.

Charts are published to `oci://ghcr.io/juftin/charts/camply-web` using bare SemVer tags (for example `--version 2.54.0`, defaulting to image `v2.54.0`). Follow the chart README for installation and values configuration, and use [Configuration](configuration.md) for authentication, notification, and `CAMPLY_APP_URL` settings.
