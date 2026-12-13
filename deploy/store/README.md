# App Store & Google Play Submission Assets

This directory is the central source of truth for **camply**'s mobile store listings (`com.juftin.camply`).

## Structure

- **`metadata.yaml`** — Canonical store copy, character-limited fields, URLs, categories, Data Safety / App Privacy answers, and App Review notes.
- **`android/en-US/`** — Fastlane `supply`-compatible layout (`title.txt`, `short_description.txt`, `full_description.txt`, and `images/`) ready for direct upload in Google Play Console or automated sync.
- **`generate_assets.py`** — Reproducible script that renders the 512×512 store icon, 1024×512 feature graphic, and 1080×1920 (9:16) phone screenshots, and syncs the `.txt` files from `metadata.yaml`.

## Regenerating Assets

From the repository root:

```sh
uv run --with pillow --with resvg-py --with pyyaml python deploy/store/generate_assets.py
```

## Google Play Console Checklist

| Field                    | Value / File                                                                         | Limit / Spec                             |
| ------------------------ | ------------------------------------------------------------------------------------ | ---------------------------------------- |
| App name                 | `android/en-US/title.txt` (`camply`)                                                 | ≤ 30 chars                               |
| Short description        | `android/en-US/short_description.txt`                                                | ≤ 80 chars                               |
| Full description         | `android/en-US/full_description.txt`                                                 | ≤ 4,000 chars                            |
| App icon                 | `android/en-US/images/icon.png`                                                      | 512×512 PNG (32-bit, no rounded corners) |
| Feature graphic          | `android/en-US/images/featureGraphic.png`                                            | 1024×512 PNG (24-bit RGB)                |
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

- **Subtitle** (`<= 30 chars`): `Find sold-out campsites`
- **Promotional Text** (`<= 170 chars`) and **Keywords** (`<= 100 chars`): in `metadata.yaml`
- **App Icon**: `src/ios/App/App/Assets.xcassets/AppIcon.appiconset/AppIcon-512@2x.png` (`1024×1024` RGB, bundled in the Xcode archive)
- **Export Compliance**: `ITSAppUsesNonExemptEncryption = false` (HTTPS/TLS only)
- **iPhone 6.9" Screenshots**: Resize/capture at `1320×2868` or `1290×2796` (optional: extend `generate_assets.py` when preparing the iOS release)

## Asset Attribution

- `featureGraphic.png` incorporates `src/frontend/public/images/swiftcurrent-lake-1920.webp`, derived from Christopher Michel's _Swiftcurrent Lake, Glacier National Park_ photograph under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
