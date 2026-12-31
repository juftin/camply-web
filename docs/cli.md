# Command line

The `camply` CLI discovers campgrounds and watches live availability directly from your terminal—no web account, database, or server required.

## Install

Install into an isolated environment with [uv](https://docs.astral.sh/uv/), or run one-off commands with `uvx`:

```bash
uv tool install git+https://github.com/juftin/camply-web
camply --help
```

`camply-web` is the pre-release package for **camply v2** and will be renamed to `camply` when v2 is stable. If v1 `camply` is still installed, keep `camply-web` in a separate `uv` tool environment because both provide a `camply` executable.

## Interactive terminal UI

Install the `tui` extra to browse commands, fill in options, and preview and run the resulting command from your terminal:

```bash
uv tool install 'camply-web[tui] @ git+https://github.com/juftin/camply-web'
camply tui
```

![Trogon command tree and campground search form](assets/camply-cli-tui.png)

## Discover locations

List supported providers, search recreation areas, find campground IDs, and inspect individual campsites:

```bash
camply providers
camply recreation-areas --search Yosemite --state CA
camply campgrounds --rec-area 2991 --limit 100
camply list-campsites --campground 232450 --electric --rv-length 28
camply --provider ReserveCalifornia campgrounds --search redwood
```

![Campground discovery output with Rich logging](assets/camply-cli-discovery.png)

> [!TIP]
> On Recreation.gov, the number at the end of a campground URL is its `--campground` ID—for example, `recreation.gov/camping/campgrounds/232450` is `--campground 232450`.

- **Provider selection:** `RecreationDotGov` is the default. Pass `--provider` (case-insensitive, before or after the subcommand) or set `CAMPLY_PROVIDER`. See [Supported providers](providers.md) for all 26 names.
- **Result limits:** Discovery prints up to 50 matches by default; pass `--limit` (`1`–`500`) to show more. Narrow results with `--search`, `--state`, or `--rec-area`.
- **Campsite inspection:** `list-campsites` works across all 26 providers and supports `--search`, `--campsite-type`, `--electric`, `--accessible`, `--rv-length`, `--limit`, and `--json`.
- **ReserveAmerica:** Always include `--state` when searching `ReserveAmerica` so camply does not scan every state.

## Watch for availability

Pass one or more `--campground` or `--rec-area` IDs along with paired `--start-date` and `--end-date` flags:

```bash
camply campsites --campground 232450 \
  --start-date 2027-07-10 --end-date 2027-07-18 --nights 3
```

![Campsite availability monitoring output with Rich logging](assets/camply-cli-campsites.png)

| Run mode          | Behavior                                                                                                                                          |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Default (no flag) | Checks every `--interval` minutes (default `10`, min `5`) until dates pass or `Ctrl-C`; retries transient errors without resetting alert history. |
| `--stop-on-match` | Watches continuously and exits cleanly after the first cycle that finds a stay.                                                                   |
| `--search-once`   | Checks once and exits (cannot be combined with `--stop-on-match` or `--interval`).                                                                |

- **Dates:** `--start-date` is check-in (inclusive) and `--end-date` is checkout (exclusive). Repeat both flags in pairs to watch multiple windows in one command.
- **Stay length:** `--nights` defaults to `1` and matches exact-length consecutive stays at one site (a 4-night opening yields two 3-night options when `--nights 3`).
- **Targets:** Repeat `--rec-area` to combine recreation areas. When `--campground` is also passed, explicit campground IDs win.

## Filter campsites and nights

Filter by site attributes and specific campsites:

```bash
camply campsites --campground 232450 \
  --start-date 2027-07-10 --end-date 2027-07-18 --nights 2 \
  --campsite-type RV --electric --accessible --rv-length 28 \
  --campsite 014
```

- `--campsite-type`: Repeat to allow `TENT`, `RV`, `CABIN`, or `OTHER` sites.
- `--electric`: Require electric hookups.
- `--accessible`: Require ADA-accessible sites.
- `--rv-length`: Minimum compatible RV or trailer length in feet (`1`–`200`).
- `--campsite`: Exact campsite ID or case-insensitive site name within your selected targets.

Use `--weekends` (Friday and Saturday nights) or repeat `--day` to watch specific occupied nights across a longer window:

```bash
camply campsites --campground 232450 \
  --start-date 2027-06-01 --end-date 2027-09-01 \
  --weekends --nights 2
```

Weekday filters apply to every occupied night, not the checkout date. `--weekends --nights 2` matches Friday and Saturday nights with Sunday checkout; add `--day Sunday` to include Saturday–Monday or Sunday nights. In the [web app](using-camply.md), **Weekends** uses the same occupied-night rule while returning full open blocks meeting your minimum stay instead of exact-length windows.

## Watch wilderness permits and tours

Recreation.gov wilderness permits and scheduled tours have dedicated discovery and monitoring commands with no database or server required:

```bash
camply list-permits --search desolation --state CA
camply list-permits --permit 233261
camply permits --permit 233261 --division 291 \
  --start-date 2027-06-01 --end-date 2027-06-07 --party-size 2

camply list-tours --search mammoth
camply tours --tour 92 --start-date 2027-07-10 --party-size 2
```

- **Inclusive dates:** `--start-date` and optional `--end-date` are inclusive dates in each offering's local time zone. Omit `--end-date` to check a single calendar day.
- **Weekends:** On `permits` and `tours`, `--weekends` matches Saturday and Sunday dates (instead of Friday and Saturday campsite nights).
- **Date cap:** Each permit or tour watch allows up to 31 distinct eligible dates; narrow your range or add `--day` / `--weekends` for longer spans.
- **Party size:** `--party-size` filters to dates or departures with enough remaining quota or tickets and fails preflight when it exceeds a published provider limit.
- **Division selectors:** On `permits`, omit `--division` to watch every monitorable division, or repeat `--division` with exact IDs or case-insensitive names.
- **Alerts and scripts:** `permits` and `tours` support the same `--notifications`, `--max-notifications`, `--state-file`, `--search-once`, `--stop-on-match`, `--interval`, `--json` (with `--search-once`), and `--yaml-config` flags as `campsites`.

## Send notifications

Pass `--notifications` (repeatable) with one or more channels to receive alerts for newly opened or reopened stays. Test your credentials first with `camply test-notifications`:

```bash
export PUSHOVER_USER_KEY="your-user-key"
export PUSHOVER_APP_TOKEN="your-app-token"
camply test-notifications --notifications pushover

export NTFY_TOPIC="camply-alerts"
camply test-notifications --notifications ntfy

export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."
camply test-notifications --notifications discord
```

| Channel    | Environment variables                                                                     |
| ---------- | ----------------------------------------------------------------------------------------- |
| `pushover` | `PUSHOVER_USER_KEY`, `PUSHOVER_APP_TOKEN`                                                 |
| `ntfy`     | `NTFY_TOPIC`, optional `NTFY_SERVER_URL` (default `https://ntfy.sh`), `NTFY_ACCESS_TOKEN` |
| `webhook`  | `WEBHOOK_URL`, optional `WEBHOOK_HEADERS` (JSON object of header names and values)        |
| `discord`  | `DISCORD_WEBHOOK_URL`                                                                     |
| `slack`    | `SLACK_WEBHOOK_URL`                                                                       |
| `telegram` | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`                                                  |

All secrets are read from environment variables and are never logged.

camply caps delivery at `--max-notifications` per channel per cycle (default `5`, range `1`–`100`) and collapses overflow into one summary alert; pass `--max-notifications 1` for a single summary per cycle. For `cron` or systemd timers using `--search-once`, pass `--state-file` to persist seen openings across runs:

```text
*/15 * * * * NTFY_TOPIC=camply-alerts camply campsites --campground 232450 --start-date 2027-07-10 --end-date 2027-07-14 --nights 2 --notifications ntfy --search-once --state-file ~/.cache/camply-yosemite.json
```

## Run multiple searches from a YAML file

Define named campsite, permit, and tour searches across multiple providers, date windows, filters, and alert channels in a single `camply.yaml` file (`version: 2`):

```bash
camply campsites --yaml-config camply.yaml
camply permits --yaml-config camply.yaml --stop-on-match
camply tours --yaml-config camply.yaml --search-once --json
```

See [CLI YAML configuration](cli-yaml.md) for examples, the full field reference, inheritance rules, JSON exit codes, editor schema setup, and v1 migration steps.

## Script with JSON and diagnostics

Pass `--json` to `providers`, `recreation-areas`, `campgrounds`, `list-campsites`, `list-permits`, `list-tours`, or `campsites` / `permits` / `tours --search-once` to emit JSON on `stdout` while routing banners and diagnostics to `stderr`. `--json` on watch commands requires `--search-once`.

```json
[
  {
    "provider_id": 1,
    "provider_name": "Recreation.gov",
    "recreation_area_id": "2991",
    "recreation_area_name": "Yosemite National Park",
    "campground_id": "232450",
    "campground_name": "LOWER PINES",
    "campsite_id": "90005",
    "campsite_name": "014",
    "arrival": "2027-07-10",
    "checkout": "2027-07-12",
    "nights": 2,
    "booking_url": "https://www.recreation.gov/camping/campsites/90005?startDate=2027-07-10&endDate=2027-07-12"
  }
]
```

Pipe results straight into `jq`:

```bash
camply campsites --campground 232450 \
  --start-date 2027-07-10 --end-date 2027-07-18 --nights 2 \
  --search-once --json | jq -r '.[] | "\(.arrival) → \(.checkout)  \(.campsite_name)  \(.booking_url)"'
```

Pass `--debug` for safe diagnostic output on `stderr`. To tune request concurrency, pacing, or rate-limit cooldowns, see [Provider rate limiting and pacing](operations/CONFIGURATION.md#provider-rate-limiting-and-pacing).

## Common recipes

- **Yosemite summer weekends with ntfy:**

  ```bash
  NTFY_TOPIC=yosemite-weekends camply campsites --campground 232450 \
    --start-date 2027-06-01 --end-date 2027-09-01 \
    --weekends --nights 2 --notifications ntfy
  ```

- **ReserveCalifornia RV site with electric hookups:**

  ```bash
  camply --provider ReserveCalifornia campsites --campground 327 \
    --start-date 2027-08-06 --end-date 2027-08-09 \
    --nights 2 --campsite-type RV --electric --rv-length 25
  ```

- **Watch multiple parks from one file:**

  ```bash
  camply campsites --yaml-config camply.yaml --stop-on-match
  ```

## Differences from camply v1

- **No `--continuous` or `--search-forever`:** Continuous watching is the default; use `--search-once` for one pass and `--stop-on-match` to stop after the first match.
- **No `--notify-first-try`:** Use `--max-notifications` (default `5`) with automatic overflow summaries.
- **No `configure` or `~/.camply`:** Supply credentials via environment variables and save multi-search configs in `camply.yaml` (`version: 2`).
- **CLI help:** `--help` uses standard Click formatting.
