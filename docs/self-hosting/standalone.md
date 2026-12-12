# Standalone hosting

Standalone mode serves the web app, API, and background polling from one Python process backed by SQLite. It needs no Docker, PostgreSQL, or Valkey.

## Run with uv

Start camply directly with [uv](https://docs.astral.sh/uv/):

```bash
uvx --from "camply-web[server] @ git+https://github.com/juftin/camply-web" camply serve
```

Or install it as a persistent CLI tool:

```bash
uv tool install "camply-web[server] @ git+https://github.com/juftin/camply-web"
camply serve
```

Open <http://127.0.0.1:8000>. Run **Sync Providers** in **Admin Operations** to import the campground catalog, then create a scan from [Using the web app](../using-camply.md).

## Run with Docker Compose

Prefer a single container without PostgreSQL, Valkey, or Prometheus? Use `deploy/compose/docker-compose.standalone.yaml`, which runs `camply serve` from the published `ghcr.io/juftin/camply-web` image and persists SQLite in a named Docker volume:

```bash
docker compose -f deploy/compose/docker-compose.standalone.yaml up -d
```

The container binds `127.0.0.1:8000` by default (override with `CAMPLY_BIND` and `CAMPLY_PORT`) and persists `/home/camply/.local/share/camply` in the `camply_data` volume. Configure authentication, `CAMPLY_APP_URL`, and notifications via a `.env` file alongside the Compose file; see [Docker & Kubernetes](containers.md) for reverse-proxy TLS setup and distributed Compose options.

## Private access and PWA notifications with Tailscale

[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) gives a self-hosted Camply instance a private HTTPS address on your tailnet. HTTPS also lets supported browsers use Web Push, so you can receive campsite alerts without exposing Camply to the public internet.

1. Enable HTTPS certificates for your tailnet and connect the devices you want to use. Restrict access to the Camply node using your tailnet access policy.
2. Follow the setup comments in the [Tailscale Docker Compose example](https://github.com/juftin/camply-web/blob/main/deploy/compose/docker-compose.tailscale.yaml). Provide a Tailscale auth key, Camply session credentials, and the node's HTTPS URL as `CAMPLY_APP_URL`. Keep credentials out of source control. The example persists both Camply data and Tailscale state and does not publish a host port.
3. Start the stack and run the `tailscale serve --bg 8000` command shown in the example. Open the resulting HTTPS URL from a device connected to your tailnet, sign in, and run **Sync Providers** in **Admin Operations**.
4. In notification settings, select **Browser / PWA notifications**, enable notifications on the device, grant the browser permission, and save the settings. Repeat on each device where you want alerts. On iPhone or iPad, first use Safari's **Share → Add to Home Screen**, then open Camply from the Home Screen to enable notifications.

Camply generates and stores its Web Push keys automatically. The server needs outbound access to the browser's push service to deliver notifications; your device needs tailnet access to open Camply and its alert links. See [Web Push configuration](../operations/CONFIGURATION.md#web-push-notifications-zero-config) for details.

For Kubernetes deployments, the [Camply Helm chart](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md#ingress-and-gateways) also supports the [Tailscale Kubernetes Operator ingress controller](https://tailscale.com/docs/kubernetes-operator/ingress). Install the operator separately, enable the chart's ingress, and set `ingress.className: tailscale` with the controller's required hostname and TLS settings. Configure Camply authentication and set `env.CAMPLY_APP_URL` to the resulting HTTPS URL for notification links.

## Expose on your network

By default, standalone camply listens only on `127.0.0.1:8000` and signs every visitor in as a shared administrator.

Before sharing the instance, [enable authentication](configuration.md#authentication) and bind to your network interface:

```bash
camply serve --host 0.0.0.0 --port 8000
```

When serving behind an HTTPS reverse proxy, set `CAMPLY_APP_URL` to your public URL (including any path prefix) so links inside alert messages open the right address.

## Storage and limits

SQLite stores the catalog, scans, and pending alerts in your platform's user data directory (such as `~/.local/share/camply/camply.db` on Linux). Set `CAMPLY_DB_HOST` to an absolute writable path to store it elsewhere.

Run only one standalone process against a given SQLite file. For multi-worker scaling or historical worker metrics charts, use [Docker Compose or Kubernetes](containers.md). For backups and upgrades, see [Maintenance](maintenance.md).
