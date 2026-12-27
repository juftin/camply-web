<iframe
  src="./branding/camply-logo-animation.html"
  title="Camply logo animation from day to night"
  loading="lazy"
  style="display: block; width: 100%; aspect-ratio: 800 / 460; border: 0; border-radius: 16px; margin-bottom: 24px"
></iframe>

# Find your next campsite

`camply` monitors cancellations across [26 campground booking providers](providers.md)—including Recreation.gov, ReserveCalifornia, ReserveAmerica, and US, Canadian, and Australian park systems. It alerts you when matching dates open up; you complete the reservation on the booking provider's website.

## Choose how to use camply

| Option                                   | Setup                                            | Best for                                                    | Alerts                                            |
| ---------------------------------------- | ------------------------------------------------ | ----------------------------------------------------------- | ------------------------------------------------- |
| **[Web app](using-camply.md)**           | None — open [camply.rocks](https://camply.rocks) | Saving scans in a browser or on your phone's Home Screen    | Browser/PWA push, Pushover, ntfy                  |
| **[Command line](cli.md)**               | Install with `uv` (no database)                  | Terminal searches, [YAML batches](cli-yaml.md), & scripting | Pushover, ntfy, Webhook, Discord, Slack, Telegram |
| **[Self-hosted](self-hosting/index.md)** | Python/SQLite, Docker, or Kubernetes             | Running a private or shared instance                        | Browser/PWA push, Pushover, ntfy                  |

## Jump right in

- **Try the web app:** Open [camply.rocks](https://camply.rocks) and check **How It Works** to browse the Many Glacier example scan before signing in.
- **Run one terminal search:** Install with `uv tool install git+https://github.com/juftin/camply-web`, then run `camply campgrounds --search Yosemite --state CA` to find IDs.
- **Self-host locally:** Run `uvx --from "camply-web[server] @ git+https://github.com/juftin/camply-web" camply serve` and open <http://127.0.0.1:8000>.

## Technical docs

Contributing code or looking up internal references? See [Technical & Architectural Documentation](technical/index.md) and [Technical Reference](reference.md).
