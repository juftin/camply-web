# CLI YAML configuration

Run multiple campsite, permit, and tour searches across providers, date windows, filters, and alert channels from one `camply.yaml` file.

## Quick start

Save this configuration to `camply.yaml` to watch May at [Lower Pines](https://www.recreation.gov/camping/campgrounds/232450) in Yosemite and February at [Furnace Creek](https://www.recreation.gov/camping/campgrounds/232496) in Death Valley. Quote campground and recreation-area IDs so leading zeros are preserved.

```yaml
version: 2
searches:
  - name: yosemite
    provider: RecreationDotGov
    campgrounds: ["232450"]
    dates:
      - start_date: "2027-05-01"
        end_date: "2027-06-01"
  - name: death-valley
    provider: RecreationDotGov
    campgrounds: ["232496"]
    dates:
      - start_date: "2027-02-01"
        end_date: "2027-03-01"
```

Run continuously, stop after the first matching cycle, or check once and emit JSON (also accepted on `camply permits` and `camply tours`):

```bash
camply campsites --yaml-config camply.yaml
camply permits --yaml-config camply.yaml --stop-on-match
camply tours --yaml-config camply.yaml --search-once --json
```

In YAML mode, only `--search-once`, `--stop-on-match`, `--json` (with `--search-once`), and `--debug` are accepted on the command line. Per-search flags such as `--provider`, `--campground`, or `--start-date` are rejected.

## Full configuration example

[Download the full `camply.yaml` example](https://camply.rocks/docs/examples/camply.yaml) or fetch it with cURL:

```bash
curl --fail --location --output camply.yaml https://camply.rocks/docs/examples/camply.yaml
```

::: details Full configuration example

<<< @/public/examples/camply.yaml

:::

## Field reference

Top-level keys are `version` (required integer `2`), `defaults` (optional shared settings), and `searches` (required non-empty list).

| Field               | Scope                           | Type / values                                                                                                                                                                                            | Default         |
| ------------------- | ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| `name`              | `search` (required)             | Unique non-blank string                                                                                                                                                                                  | —               |
| `type`              | `search`                        | `campsite`, `permit`, or `tour` (omit for `campsite`)                                                                                                                                                    | `campsite`      |
| `provider`          | `search` (required)             | Provider name or alias (see [Supported Providers](providers.md))                                                                                                                                         | —               |
| `campgrounds`       | `campsite`                      | List of string IDs (takes precedence over `recreation_areas`; at least one target list is required)                                                                                                      | `[]`            |
| `recreation_areas`  | `campsite`                      | List of string IDs                                                                                                                                                                                       | `[]`            |
| `campsites`         | `campsite`                      | List of campsite IDs or case-insensitive site names                                                                                                                                                      | `[]`            |
| `permit`            | `permit` (required)             | Exact wilderness permit facility ID                                                                                                                                                                      | —               |
| `divisions`         | `permit`                        | List of permit division IDs or case-insensitive names (`[]` watches every monitorable division)                                                                                                          | `[]`            |
| `tours`             | `tour` (required)               | Non-empty list of scheduled tour IDs                                                                                                                                                                     | —               |
| `dates`             | `search` (required)             | Campsites: `{start_date, end_date}` (inclusive check-in, exclusive checkout). Permits/tours: inclusive `start_date` and optional `end_date` (omitted = single day). Optional `days`/`weekends` per item. | —               |
| `days`              | `defaults`, `search`, `dates[]` | List of English weekday names or abbreviations (for example `[Fri, Sat, Sun]`)                                                                                                                           | `[]` (all days) |
| `weekends`          | `defaults`, `search`, `dates[]` | Boolean; adds Fri/Sat nights for campsites or Sat/Sun dates for permits and tours                                                                                                                        | `false`         |
| `nights`            | `defaults`, `campsite`          | Exact consecutive nights at one site (integer `>= 1`)                                                                                                                                                    | `1`             |
| `party_size`        | `defaults`, `permit`, `tour`    | Minimum available quota or tickets required (integer `>= 1`)                                                                                                                                             | `1`             |
| `campsite_types`    | `defaults`, `campsite`          | List of `TENT`, `RV`, `CABIN`, or `OTHER`                                                                                                                                                                | `[]` (any)      |
| `electric`          | `defaults`, `campsite`          | Boolean; require an electric hookup                                                                                                                                                                      | `false`         |
| `accessible`        | `defaults`, `campsite`          | Boolean; require an ADA-accessible site                                                                                                                                                                  | `false`         |
| `rv_length`         | `defaults`, `campsite`          | Minimum RV/trailer length in whole feet (`1`–`200`); `null` allowed on a campsite search to clear an inherited value                                                                                     | Unset           |
| `interval`          | `defaults`, `search`            | Minutes between checks (integer `>= 5`)                                                                                                                                                                  | `10`            |
| `stop_on_match`     | `defaults`, `search`            | Boolean; stop that search after its first cycle that finds a match                                                                                                                                       | `false`         |
| `notifications`     | `defaults`, `search`            | List of `pushover`, `ntfy`, `webhook`, `discord`, `slack`, or `telegram`                                                                                                                                 | `[]` (console)  |
| `max_notifications` | `defaults`, `search`            | Maximum alerts per channel per cycle (`1`–`100`); overflow collapses into one summary alert                                                                                                              | `5`             |
| `state_file`        | `search`                        | Unique JSON path to persist seen openings across runs (relative paths resolve from the YAML file's directory)                                                                                            | In-memory       |

camply rejects unknown keys, duplicate YAML keys, unquoted numeric IDs, and implicit type coercion (such as numeric strings for integers or strings for booleans).

## Inheritance and overrides

- Searches inherit omitted settings from `defaults`, scoped strictly to fields supported by that search's `type`. Campsite-only defaults (`nights`, `campsite_types`, `electric`, `accessible`, `rv_length`) do not apply to permits or tours, and `party_size` does not apply to campsites. An explicit list replaces the inherited list completely, so `notifications: []` keeps that search console-only.
- Use `rv_length: null` on a search to clear an inherited minimum RV length. No other field accepts `null`.
- `days` and `weekends` inherit independently from `defaults` → search → date range. Set `days: []` to clear inherited weekdays and `weekends: false` to clear inherited weekends. When date ranges overlap, a night/date qualifies if any range covering it allows it.
- Channel credentials and webhook URLs always come from environment variables rather than the YAML file. See [Send notifications](cli.md#send-notifications) for variable names.

## Batch JSON output and exit codes

With `--search-once --json`, camply writes one JSON array to `stdout` in configuration order. Campsite entries contain `name`, canonical `provider`, `status` (`"ok"` or `"error"`), and `stays`. Permit and tour entries contain `name`, `type` (`"permit"` or `"tour"`), canonical `provider`, `status`, and `openings`. Diagnostics go to `stderr`.

| Exit code | Meaning                                                                                          |
| --------- | ------------------------------------------------------------------------------------------------ |
| `0`       | Every search completed (including searches with zero matches).                                   |
| `1`       | One or more searches failed after provider retries; successful search results are still printed. |
| `2`       | Local validation or CLI option error before any network requests or state-file writes ran.       |

## Editor validation

Keep line 1's `# yaml-language-server: $schema=...` comment from the full example so editors with YAML Language Server validate keys and values automatically. For other editors, associate `camply.yaml` with `docs/cli-yaml-config.schema.json` from the repository.

## Migrate from a v1 YAML file

1. Add `version: 2` at the top level.
2. Wrap the search under `searches` with a unique `name` and an explicit `provider`.
3. Convert scalar target and notification values to lists, and rename `recreation_area` to `recreation_areas`.
4. Move each `start_date` / `end_date` pair into `dates`.
5. Use `interval` for check frequency, pass `--search-once` on the CLI for single passes, and replace legacy history settings with a per-search `state_file`.
