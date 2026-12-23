# Maintenance

Manage your instance through the Admin UI, back up data, upgrade versions, inspect database state, and troubleshoot common issues.

## Using the Admin UI

Signed-in administrators can open **Admin** from the top bar to monitor health and manage accounts:

| Group          | Page                 | What it does                                                                                            |
| -------------- | -------------------- | ------------------------------------------------------------------------------------------------------- |
| **Monitor**    | **Overview**         | Live system pulse, worker/scheduler health, and pending attention counts.                               |
| **Monitor**    | **Operations**       | Queue and scheduler status, task history, and **Sync Providers** to refresh the campground catalog.     |
| **Monitor**    | **Metrics & Trends** | Historical VictoriaMetrics / Prometheus charts for API, worker, and provider health (distributed mode). |
| **Manage**     | **Users**            | Create local password accounts, reset passwords, suspend scanning, or permanently delete user accounts. |
| **Manage**     | **Messages**         | Start conversations with users and reply to support threads.                                            |
| **Manage**     | **Invitations**      | Approve or reject access requests when `CAMPLY_INVITE_ONLY=true`.                                       |
| **Manage**     | **Scans**            | Inspect active scans and campground polling targets across all users.                                   |
| **Governance** | **Audit Log**        | History of administrative actions across the instance.                                                  |

## Backups and restores

### Standalone (SQLite)

Never copy a live SQLite database file while camply is writing to its WAL journal. Stop camply first or use SQLite's online backup command:

```bash
sqlite3 ~/.local/share/camply/camply.db ".backup /path/to/camply-backup.db"
```

To restore, stop camply, replace the file at `CAMPLY_DB_HOST` (or the default path), remove any stale `-wal` and `-shm` files from the old database, and start camply again.

With standalone Docker Compose (`docker-compose.standalone.yaml`), stop the container before copying `/home/camply/.local/share/camply/camply.db` from `camply_data`:

```bash
docker compose -f docker-compose.standalone.yaml stop camply
docker run --rm -v camply-standalone_camply_data:/data:ro -v "$PWD:/backup" alpine \
  cp /data/camply.db /backup/camply-backup.db
docker compose -f docker-compose.standalone.yaml start camply
```

### Docker Compose (PostgreSQL)

Dump the database from the running `db` container (pass `-f docker-compose.production.yaml` or `-f docker-compose.yaml`, or omit `-f` for the root development file):

```bash
docker compose -f docker-compose.production.yaml exec -T db \
  pg_dump -U camply camply > camply-backup.sql
```

To restore into a fresh database, stop writers first, load the dump, and restart:

```bash
docker compose -f docker-compose.production.yaml stop backend celery-worker celery-beat
docker compose -f docker-compose.production.yaml exec -T db \
  psql -U camply camply < camply-backup.sql
docker compose -f docker-compose.production.yaml start backend celery-worker celery-beat
```

## Upgrades and migrations

- **Standalone (`uv`):** Run `uv tool upgrade camply-web` and restart `camply serve`. Standalone applies pending migrations on startup.
- **Docker Compose (published images):** Pull and recreate containers with `docker compose -f docker-compose.production.yaml pull && docker compose -f docker-compose.production.yaml up -d` (substitute `docker-compose.yaml` or `docker-compose.standalone.yaml` as needed).
- **Docker Compose (local checkout):** Rebuild and restart with `docker compose up -d --build` (or `task compose:up`). In distributed stacks, `backend` applies pending migrations before serving traffic or letting workers start.
- **Manual database tools:** Inspect, migrate, or refresh provider catalogs from the CLI:

```bash
camply db info
camply db migrate
camply db metadata --provider all   # or --provider-id all
```

## Health checks and common issues

- **Health endpoints:** `/api/ping` confirms the API process is alive; `/api/health` checks database connectivity (and standalone background loops) and returns HTTP `503` when unhealthy.
- **Role checks in containers:** Run `camply serve healthcheck <role>` where `<role>` is `backend`, `worker`, or `beat` (omit `<role>` for standalone).
- **Empty catalog after install:** Open **Admin Operations** and click **Sync Providers**, or run `camply db metadata --provider all`.
- **Session login fails over HTTP:** Confirm `CAMPLY_SESSION_COOKIE_SECURE=false` and that `CAMPLY_CORS_ORIGINS` matches the exact scheme, host, and port in your browser address bar.
- **Notification links open `localhost`:** Set `CAMPLY_APP_URL` on both the API and worker to your reachable public URL.
- **Browser notifications unavailable:** Web Push requires HTTPS (or `localhost`). On iPhone and iPad, users must install Camply via Safari **Share → Add to Home Screen** and open it from the Home Screen.
- **Active scan limit reached:** Non-admin users default to 5 active scans. Pause or delete a scan, or raise `CAMPLY_MAX_ACTIVE_SCANS_PER_USER`.
