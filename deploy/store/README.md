# App Store & Google Play Submission Assets

This directory is the central source of truth for **camply**'s mobile store listings (`com.juftin.camply`).

## Structure

- **`metadata.yaml`** — Canonical store copy, character-limited fields, URLs, categories, Data Safety / App Privacy answers, and App Review notes.
- **`android/en-US/`** — Fastlane `supply`-compatible layout (`title.txt`, `short_description.txt`, `full_description.txt`, and `images/`) ready for direct upload in Google Play Console or automated sync.
- **`generate_assets.py`** — Reproducible script that renders the 512×512 store icon, 1024×500 feature graphic, and 1080×1920 (9:16) phone screenshots using the bundled Bitter and Source Sans 3 fonts, and syncs the `.txt` files from `metadata.yaml`.

## Regenerating Assets

From the repository root:

```sh
task mobile:android:store:assets
```

## Syncing to Google Play with Fastlane

Fastlane is configured in `src/android/fastlane/` (`Appfile`, `Fastfile`, `Gemfile`) and reads directly from `deploy/store/android/` so this directory stays the single source of truth.

### Prerequisites

1. **Google Play service account**: Use the same service account JSON key configured for `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`. In **Play Console → Settings → Users and permissions**, grant the service account **Manage store presence** in addition to release permissions.
2. **Ruby 3.1+ and Bundler**: Run `task mobile:android:store:install` once (or use the **mobile store metadata** GitHub Actions workflow, which installs Ruby/Fastlane automatically).

### Local commands

```sh
export GOOGLE_PLAY_JSON_KEY_FILE=/path/to/play-service-account.json

# Dry-run validation against Google Play
task mobile:android:store:validate

# Upload title, short/full description, icon, feature graphic, and phone screenshots
# (stages changes in Play Console without automatically submitting for review)
task mobile:android:store:upload

# Optionally submit uploaded listing changes for review immediately
GOOGLE_PLAY_CHANGES_NOT_SENT_FOR_REVIEW=false task mobile:android:store:upload
```

You can also run the **mobile store metadata** workflow manually from the GitHub Actions tab using the repository's `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` secret.

> [!NOTE]
> Google Play's Developer API (and Fastlane `supply`) syncs the **Main store listing** text and graphics (`title`, `short_description`, `full_description`, `icon`, `featureGraphic`, `phoneScreenshots`). Store settings such as **Category & tags**, **Contact details**, **Privacy policy**, **Account deletion URL**, **Data Safety**, **Content rating**, and **App access** must be completed once in Play Console using the values in `metadata.yaml`.

## Google Play Console Checklist

| Field                    | Value / File                                                                         | Limit / Spec                             |
| ------------------------ | ------------------------------------------------------------------------------------ | ---------------------------------------- |
| App name                 | `android/en-US/title.txt` (`camply`)                                                 | ≤ 30 chars                               |
| Short description        | `android/en-US/short_description.txt`                                                | ≤ 80 chars                               |
| Full description         | `android/en-US/full_description.txt`                                                 | ≤ 4,000 chars                            |
| App icon                 | `android/en-US/images/icon.png`                                                      | 512×512 PNG (32-bit, no rounded corners) |
| Feature graphic          | `android/en-US/images/featureGraphic.png`                                            | 1024×500 PNG (24-bit RGB)                |
| Phone screenshots        | `android/en-US/images/phoneScreenshots/*.png` (5 files)                              | 2–8 files, 9:16 (`1080×1920`)            |
| Category & tags          | See `metadata.yaml` (`Travel & Local`)                                               | Up to 5 tags                             |
| Contact & Privacy Policy | `camply@juftin.com` · `https://camply.rocks/privacy`                                 | Required                                 |
| Account deletion URL     | `https://camply.rocks/profile`                                                       | Required for apps with account creation  |
| Data Safety form         | See `compliance.data_safety` in `metadata.yaml`                                      | Required before first release            |
| Content rating (IARC)    | Everyone (`4+`)                                                                      | Required                                 |
| App access               | Public search works without login; provide a demo account if testing signed-in scans | Required                                 |
| Signed AAB               | Built by `task mobile:android:release` (see `docs/development/MOBILE.md`)            | `com.juftin.camply`                      |

## Apple App Store Connect Extras

When submitting to iOS App Store Connect, reuse `metadata.yaml` plus:

- **Subtitle** (`<= 30 chars`): `The campsite finder`
- **Promotional Text** (`<= 170 chars`) and **Keywords** (`<= 100 chars`): in `metadata.yaml`
- **App Icon**: `src/ios/App/App/Assets.xcassets/AppIcon.appiconset/AppIcon-512@2x.png` (`1024×1024` RGB, bundled in the Xcode archive)
- **Export Compliance**: `ITSAppUsesNonExemptEncryption = false` (HTTPS/TLS only)
- **iPhone 6.9" Screenshots**: Resize/capture at `1320×2868` or `1290×2796` when preparing the iOS release
