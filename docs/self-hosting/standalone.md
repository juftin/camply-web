# Standalone hosting

Standalone mode serves the web app, API, and background polling from one Python process backed by SQLite. It needs no Docker, PostgreSQL, Valkey, or VictoriaMetrics.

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

## Run as a systemd service (Linux)

To keep standalone camply running across reboots on Linux or a Raspberry Pi, create `/etc/systemd/system/camply.service` after installing with `uv tool install`:

```ini
[Unit]
Description=camply standalone server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=camply
EnvironmentFile=/etc/camply/camply.env
ExecStart=/home/camply/.local/bin/camply serve --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5
KillMode=mixed
TimeoutStopSec=60

[Install]
WantedBy=multi-user.target
```

Enable and start it with `sudo systemctl daemon-reload && sudo systemctl enable --now camply`. `KillMode=mixed` sends `SIGTERM` for a graceful shutdown before stopping any remaining processes.

## Run with Docker Compose

Download the standalone Compose file and start the container (no repository checkout required):

```bash
curl -LO https://raw.githubusercontent.com/juftin/camply-web/main/deploy/compose/docker-compose.standalone.yaml
docker compose -f docker-compose.standalone.yaml up -d
```

The container binds `127.0.0.1:8000` by default (override with `CAMPLY_BIND` and `CAMPLY_PORT`) and persists `/home/camply/.local/share/camply` in `camply_data`. Configure authentication, `CAMPLY_APP_URL`, and optional notification defaults via a `.env` file beside the Compose file. See [Docker & Kubernetes](containers.md#reverse-proxy-and-tls-termination) for reverse-proxy TLS setup.

## Private access and PWA notifications with Tailscale

[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) gives a self-hosted Camply instance a private HTTPS address on your tailnet. HTTPS also enables Web Push notifications without exposing Camply to the public internet.

1. Enable HTTPS certificates for your tailnet, connect your devices, and restrict node access with your tailnet access policy.
2. Follow the setup comments in the [Tailscale Docker Compose example](https://github.com/juftin/camply-web/blob/main/deploy/compose/docker-compose.tailscale.yaml). Supply a Tailscale auth key, Camply session credentials, and the node's HTTPS URL as `CAMPLY_APP_URL`. Keep credentials out of source control. The example persists Camply data and Tailscale state without publishing a host port.
3. Start the stack and run `tailscale serve --bg 8000` as shown in the example. Open the HTTPS URL from a tailnet device, sign in, and run **Sync Providers** in **Admin Operations**.
4. In **Profile**, select **Browser notifications**, click **Enable notifications on this device**, grant permission, and click **Save notification settings** if switching from another channel. Repeat on each device. On iPhone or iPad, first install Camply via Safari's **Share → Add to Home Screen** and open it from your Home Screen.

Camply generates and stores Web Push keys automatically. The server needs outbound access to the browser's push service, and your device needs tailnet access to open Camply and its alert links. See [Web Push configuration](../operations/CONFIGURATION.md#web-push-notifications-zero-config) for details.

On Kubernetes, the [Camply Helm chart](https://github.com/juftin/camply-web/blob/main/deploy/helm/README.md#ingress-and-gateways) supports the [Tailscale Kubernetes Operator](https://tailscale.com/docs/kubernetes-operator/ingress). Set `ingress.className: tailscale` with the controller's hostname and TLS settings, enable authentication, and set `env.CAMPLY_APP_URL` to the resulting HTTPS URL.

## Expose on your network

By default, standalone camply listens only on `127.0.0.1:8000` and signs every visitor in as a shared administrator. Before sharing the instance, [enable authentication](configuration.md#authentication) and bind to your network interface:

```bash
camply serve --host 0.0.0.0 --port 8000
```

When serving behind an HTTPS reverse proxy, set `CAMPLY_APP_URL` to your public URL (including any path prefix) so alert links open the right address.

## Storage and limits

SQLite stores the catalog, scans, and pending alerts in your platform's user data directory (such as `~/.local/share/camply/camply.db` on Linux). Set `CAMPLY_DB_HOST` to an absolute writable path to store it elsewhere.

Run only one standalone process against a given SQLite file. For multi-worker scaling or historical trend charts, use [Docker Compose or Kubernetes](containers.md). For backups and upgrades, see [Maintenance](maintenance.md).
