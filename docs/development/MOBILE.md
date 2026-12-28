# Android and iOS development

Build the Camply mobile client from the repository root. Capacitor packages the React app and connects to `https://camply.rocks` by default. You can build against the hosted service or select another HTTPS Camply deployment when the app runs.

## Shared prerequisites

Install Git, [go-task](https://taskfile.dev/installation/), and [Node.js](https://nodejs.org/en/download) 24 or newer. Use the pnpm version pinned in the root `package.json`. Enable the pnpm shim if you use Corepack, or install the pinned version directly. Then install the locked frontend dependencies from the repository root. [pnpm installation guide](https://pnpm.io/installation)

```sh
corepack enable pnpm
node --version
pnpm --version
task frontend:install
```

The Android and iOS projects are checked in. `task mobile:bundle` compiles the React app to `build/mobile/`. `task mobile:sync -- android` or `task mobile:sync -- ios` builds that bundle, copies it into the selected project, and updates native plugin references. Run sync again after changing React code or Capacitor plugins. Mobile builds use the frontend dependencies and the selected platform SDK. [Capacitor environment setup](https://capacitorjs.com/docs/getting-started/environment-setup)

## Build Android

Install Android Studio 2025.2.1 or newer for emulator and IDE workflows. The terminal build uses JDK 21, Android SDK Platform 36, Android SDK Build-Tools 35.0.0, and Android SDK Platform-Tools. Install these packages in Android Studio’s **Tools → SDK Manager**. For a headless build, install JDK 21 and Android SDK Command-Line Tools, then use `sdkmanager`. The repository Gradle wrapper downloads Gradle and resolves the native dependencies. [Android SDK command-line tools](https://developer.android.com/tools/sdkmanager)

Set `JAVA_HOME` to your JDK 21 directory and `ANDROID_HOME` to the Android SDK directory shown in SDK Manager. The usual SDK paths are `$HOME/Android/Sdk` on Linux and `$HOME/Library/Android/sdk` on macOS. These commands show the headless setup on Linux.

```sh
export JAVA_HOME=/path/to/jdk-21
export ANDROID_HOME="$HOME/Android/Sdk"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
java -version
sdkmanager --licenses
sdkmanager 'platform-tools' 'platforms;android-36' 'build-tools;35.0.0'
```

Build the debug APK from the repository root.

```sh
task mobile:android:debug
```

The APK is written to `src/android/app/build/outputs/apk/debug/app-debug.apk`. To run it, start an emulator in Android Studio’s **Device Manager**, or connect an Android device with USB debugging enabled. Android 7.0 (API 24) is the project’s minimum device version.

```sh
adb devices
task mobile:run -- android
```

You can install an existing debug APK with `adb install -r src/android/app/build/outputs/apk/debug/app-debug.apk`. For the IDE workflow, run `task mobile:sync -- android` followed by `task mobile:open -- android`. On Windows, run the wrapper from PowerShell after sync.

```powershell
.\src\android\gradlew.bat -p src/android :app:assembleDebug
```

### Sign an Android release

The Android application ID is `com.juftin.camply`. Until the move to `camply`, repository v2 release tags map to mobile versions `0.<minor>.<patch>` (preserving `-rc.N` suffixes). Android version codes are `1_000_000 + minor * 10_000 + patch * 100 + stage`, where release candidates use stages 1–98 and the final release uses 99. For example, `v2.43.2` maps to `0.43.2` / `1430299`. Minor versions are limited to 999 and patches to 99; other prerelease formats are rejected. At the move to mobile 2.0.0, replace this temporary mapping and assign codes above 10,999,999 so upgrades remain possible. Gradle defaults to `0.0.0` / `1` for local builds.

Release builds read the keystore from `ANDROID_KEYSTORE_PATH` and expect `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, and `ANDROID_KEY_PASSWORD`. When the keystore path is unset, Gradle builds an unsigned release. Store the keystore and its credentials outside the repository. [Android signing guide](https://developer.android.com/studio/publish/app-signing)

Build a signed APK and AAB from the repository root after exporting those variables:

```sh
export ANDROID_KEYSTORE_PATH=/path/to/camply-release.keystore
export ANDROID_KEYSTORE_PASSWORD=...
export ANDROID_KEY_ALIAS=...
export ANDROID_KEY_PASSWORD=...
export MOBILE_VERSION=0.43.2
export MOBILE_VERSION_CODE=1430299
task mobile:android:release
```

The signed artifacts are written to `src/android/app/build/outputs/apk/release/app-release.apk` and `src/android/app/build/outputs/bundle/release/app-release.aab`. Without a keystore, Gradle writes an unsigned `app-release-unsigned.apk` instead. To build interactively instead, run `task mobile:sync -- android` and `task mobile:open -- android`, then choose **Build → Generate Signed Bundle / APK** in Android Studio and select the `release` variant.

### ClickOps path (Android Studio + Play Console)

If you prefer the UI over the CLI:

1. **Create the upload key in Android Studio.** **Build → Generate Signed Bundle / APK → Android App Bundle → Next → Create new…** Choose the keystore path, password, alias, and validity (25+ years). This keystore is your **upload key**. Back it up and do not commit it.
2. **Build the signed AAB.** Select the `release` variant and finish the wizard. The output is `src/android/app/build/outputs/bundle/release/app-release.aab`.
3. **Create the Play app.** In Play Console, create the app, complete the required app content declarations, and upload the first AAB. The artifact's package must be `com.juftin.camply`.
4. **Accept Play App Signing on the first upload.** Google generates the app signing key and enrolls new apps in quantum-ready hybrid signing. You do not upload or manage that private key.
5. **Read the app signing fingerprints.** **Protected with Play → Play Store distribution → Play app signing → App signing key.** Copy the SHA-1/SHA-256 values (three keys for quantum-ready hybrid) and register them with Firebase/App Check, Google Sign-In, Google Maps, OAuth providers, and any `assetlinks.json`.
6. **Add CI credentials.** Store the upload keystore as `ANDROID_KEYSTORE_BASE64` plus its password/alias secrets, and the Play service account JSON as `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`. The release workflow then signs and uploads to the internal track.

**Key types**

| Key                  | Who holds it                  | What it does                                                                                            |
| -------------------- | ----------------------------- | ------------------------------------------------------------------------------------------------------- |
| Upload key           | You (Java keystore)           | Signs the AAB before upload; Play verifies identity; can be reset. Must be RSA 2048+.                   |
| App signing key      | Google Play                   | Signs the APKs delivered to devices; cannot sign uploads. Register its fingerprints with API providers. |
| Debug key            | Your machine / CI runner      | Local debug builds only; never use it for Play.                                                         |
| Service account JSON | You / CI                      | Authenticates the Play Developer API; not an app signing key.                                           |
| Firebase API key     | Inside `google-services.json` | Identifies the Firebase project to the app; not a signing key.                                          |

Play's auto-generated **app signing key** is the one to use by accepting Play App Signing; you cannot use it to sign uploads because Google holds the private key. You still need an upload key, which Android Studio's **Create new…** dialog or `keytool` can generate.

### Publish to Google Play

Google Play automation starts only after the app exists in Play Console and its first release has been uploaded manually. A stable release automatically builds and publishes an Android update when files under `src/android/`, `src/frontend/mobile-shell/`, `src/frontend/lib/mobile-server.ts`, `capacitor.config.ts`, `tasks/mobile.yaml`, or `.github/workflows/publish.yaml` changed since the previous stable release tag. The release workflow uploads the signed AAB to the **internal** track when `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` is configured. GitHub Release assets are available without that secret.

One-time setup:

1. In **Google Cloud**, create a service account, enable the **Google Play Android Developer API**, and download a JSON key.
2. In **Play Console → Settings → Users and permissions**, invite the service account email and grant app-level **Release to testing tracks** (and **Release to production** if you later move beyond internal).
3. In GitHub, add the JSON key as the `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` repository secret.

Google Play requires a higher `versionCode` for every upload; the release-tag mapping above provides that. The first release of a new app or track still needs a manual console upload. To promote beyond internal testing, change `track` and optionally set `status` or `userFraction` in `.github/workflows/publish.yaml`. [Google Play Developer API](https://developers.google.com/android-publisher)

### Play App Signing

New apps are enrolled automatically in Play App Signing when the first AAB is uploaded. Google generates and holds the **app signing key**, and for new apps it enables quantum-ready hybrid signing: a classical RSA 4096 key plus a post-quantum ML-DSA-65 key, verified with APK signature scheme v3.2 on Android 17 and newer. The keystore this repository signs with is the **upload key**, not the app signing key. Play requires the upload key to be RSA 2048 bits or more; the example above uses RSA 4096.

After the first manual upload, register the Play-held **app signing key** fingerprints with services that authenticate your app:

1. Play Console → **Protected with Play → Play Store distribution → Play app signing**.
2. Copy the SHA-1/SHA-256 fingerprints from the **App signing key** section. With quantum-ready hybrid signing, copy all three keys: the new classical key, the post-quantum key, and the classical key used on Android 16 and lower.
3. Register them with Firebase (App Check and Google Sign-In), Google Maps, OAuth providers, and any `assetlinks.json` used for Android App Links.

Do not register only the upload key: Google re-signs the distributed APKs, so API providers see the app signing key.

If you are migrating an app that was previously self-signed, follow the **for existing apps** flow instead: accept the Play App Signing terms, transfer the original app signing key with the PEPK tool, and create and register a new upload key. Changing the application ID, as this repository now does with `com.juftin.camply`, creates a new Play app, so an existing `com.camply.mobile` listing cannot be migrated in place. [Use Play App Signing](https://support.google.com/googleplay/android-developer/answer/9842756)

## Build iOS

Use macOS with Xcode 26 or newer. Install Xcode’s command-line tools and an iOS Simulator runtime. Open Xcode once to complete its setup, then check that `xcode-select -p` points to the full Xcode installation and `xcodebuild -version` reports Xcode 26 or newer. The project uses Xcode’s Swift Package Manager and targets iOS 15 or newer. [Xcode component and simulator setup](https://developer.apple.com/documentation/xcode/downloading-and-installing-additional-xcode-components)

Build and run on a simulator from the repository root.

```sh
task mobile:run -- ios
```

To compile a simulator `.app` without launching it, use the same unsigned build task as CI.

```sh
task mobile:ios:simulator
```

The simulator app is written to `build/mobile-ios/Build/Products/Debug-iphonesimulator/App.app`. Use `task mobile:open -- ios` to open the synced project in Xcode. To run on a physical iPhone, enable Developer Mode on the device, select it as the destination, and choose your Apple development team under the `App` target’s **Signing & Capabilities**.

### Archive and sign an iOS release

Use an Apple Developer Program team with access to the app’s bundle ID. Sync the bundle and open the project.

```sh
task mobile:sync -- ios
task mobile:open -- ios
```

Set the app’s Version and Build in the `App` target’s **General** tab and choose the team under **Signing & Capabilities**. Select a generic iOS device destination and choose **Product → Archive**. In Organizer, select **Distribute App** to upload to App Store Connect or export an `.ipa` with the appropriate distribution profile. [Apple’s distribution guide](https://developer.apple.com/documentation/xcode/distributing-your-app-for-beta-testing-and-releases)

## CI and GitHub Release assets

Pull request CI builds an Android debug APK and lists it in the CI status comment. Stable releases with the Android opt-in build and attach signed Android artifacts for the release revision. The manual **mobile build** workflow produces hosted-shell test artifacts, including the iOS Simulator app.

Android release signing uses these repository secrets:

- `ANDROID_KEYSTORE_BASE64` — base64-encoded signing keystore (`.jks` or `.keystore`)
- `ANDROID_KEYSTORE_PASSWORD` — keystore password
- `ANDROID_KEY_ALIAS` — key alias inside the keystore
- `ANDROID_KEY_PASSWORD` — password for that key
- `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` — optional Play Developer API service account JSON; when set, release builds upload the AAB to the internal track
- `ANDROID_GOOGLE_SERVICES_JSON` — the complete `google-services.json` downloaded for the Firebase Android app `com.juftin.camply`
- `CAMPLY_PUSH_BRIDGE_URL` — the hosted relay's public HTTPS origin, for example `https://push.example.com`

Create them under **Settings → Secrets and variables → Actions → Repository secrets**. Generate the encoded value locally with `base64 -w0 camply-release.keystore` on Linux or `base64 -i camply-release.keystore` on macOS. Pull request builds do not use signing secrets and continue to produce a debug APK.

The release job requires both `CAMPLY_PUSH_BRIDGE_URL` and `ANDROID_GOOGLE_SERVICES_JSON`; it rejects invalid JSON, a configuration for another package, and a URL with a path, query, or credentials before building. The relay origin is embedded in the app and is public. The Firebase client file contains project identifiers, not service-account credentials. Never put an Admin SDK service-account JSON in this secret.

Publication retries preserve completed assets and upload missing files to the original release while its tag still points to the built commit. If GitHub leaves an incomplete asset after an upload failure, remove that incomplete entry before rerunning the upload job.

- `camply-android-release.apk` is the signed release APK for direct distribution and device testing. Install it with `adb install -r camply-android-release.apk`.
- `camply-android-release.aab` is the signed Android App Bundle for Google Play upload.
- `camply-ios-simulator.zip` contains an unsigned `App.app` for iOS Simulator on Apple silicon. Unzip it, start a simulator, then run `xcrun simctl install booted App.app`. Installing on an iPhone requires a separate signed device build.

## Choose a server

Open **Server settings** in the app and enter the Camply web URL, including any path prefix. The app resolves `/api` beneath that URL. Select **Connect** to save the choice in native device preferences and start a fresh app session. Settings are available from the navigation menu and on connection or sign-in errors. After a connection failure, select **Try again** to reconnect to the current server. To restore the default, select **Use camply.rocks**, then **Connect**.

## Deployment settings

Deploy the updated Camply backend to enable native password sign-in. The API permits the exact WebView origins `https://localhost` (Android) and `capacitor://localhost` (iOS) alongside configured web origins. If a reverse proxy handles CORS, allow both origins and forward the login request and response headers. Older password-session deployments offer browser sign-in. Do not expose an automatic-login backend publicly to enable mobile access.

Password sessions open the configured server's `/auth` page in the system browser (Chrome Custom Tabs on Android / Safari sheet on iOS) so password managers like 1Password match the real server domain, then hand off a single-use PKCE code back to `com.juftin.camply://auth/callback` and exchange it for an in-memory bearer in the app (falling back to the in-app form on older deployments). Sign in again after restarting the app or switching servers. Password changes rotate the app credential, and logout or session revocation invalidates it on the server. See the [API contract](../architecture/DESIGN_API.md#authentication-modes).

For Auth0, create a public **Native** application on the same tenant as the deployment's SPA. Set its token endpoint authentication method to **None** and set both Allowed Callback URLs and Allowed Logout URLs to `com.juftin.camply://auth/callback` (and optionally `https://camply.rocks/auth/callback` when using Android App Links). Add the two WebView origins under Allowed Origins (CORS), then enable refresh token rotation for the native client and offline access for the API audience. Set `CAMPLY_AUTH0_MOBILE_CLIENT_ID` on the backend so `/api/auth-config` advertises the public mobile client ID automatically to fresh app installs (users can still override it under **Server settings → Auth0 options**, and builds can also supply `VITE_MOBILE_AUTH0_CLIENT_ID` for the default `camply.rocks` deployment). To eliminate Auth0's non-verifiable custom-scheme "Authorize App" prompt on Android, also set `CAMPLY_ANDROID_APP_LINK_SHA256` (comma-separated signing SHA-256 fingerprints served at `/.well-known/assetlinks.json`) and `CAMPLY_AUTH0_MOBILE_CALLBACK_URL=https://camply.rocks/auth/callback`. Tokens stay in memory, so reopening the app after the operating system terminates it requires sign-in again. See the [Auth0 Capacitor guide](https://auth0.com/docs/quickstart/native/ionic-react).

<a id="auth0-in-the-hosted-shell-candidate"></a>

### Sign-in in the hosted shell

Advertise the native client with `CAMPLY_AUTH0_MOBILE_CLIENT_ID` and add the
selected deployment's HTTPS origin to that client's **Allowed Origins
(CORS)**. Register `com.juftin.camply://auth/callback` in both callback and
logout URL lists. Leave `CAMPLY_AUTH0_MOBILE_CALLBACK_URL` unset to use this
callback on both platforms. Android can also use
`https://camply.rocks/auth/callback` when the deployment advertises that URL
and the Android App Link is verified. For deployments without a native client
ID or with a callback the installed app cannot receive, **Open browser to
sign in** opens the deployment's normal sign-in page in the system browser.
Continue using Camply in that browser session.

Auth0 and Camply password sign-in open in a system authentication sheet on
iOS and a browser Custom Tab on Android. For Auth0, the app checks the
sign-in URL against the deployment's public authentication configuration
before opening it. The sign-in callback returns to the WebView that initiated
the attempt. You can dismiss the sheet or tab and retry. Switching deployments
or reloading the initiating document ends the attempt.
[Auth0 Capacitor guide](https://auth0.com/docs/quickstart/native/ionic-react)

## Native push builds

Camply-operated signed builds use the [central push bridge](https://github.com/juftin/camply-web/tree/main/deploy/push-bridge). Before running the mobile bundle task, set `VITE_CAMPLY_PUSH_BRIDGE_URL` to its HTTPS origin. The Firebase client configuration belongs in `src/android/app/google-services.json` and `src/ios/App/App/GoogleService-Info.plist`. The iOS build copies its file into the app when present.

To test enrollment in a signed hosted-shell candidate, build with
`CAMPLY_HOSTED_MOBILE_SHELL=1` and `VITE_CAMPLY_HOSTED_PUSH_CANDIDATE=1`,
alongside the relay origin and Firebase configuration. Standard hosted-shell
builds advertise push as unavailable. The candidate checks the selected
deployment and signed-in account before saving an enrollment. Keep the
candidate flag scoped to test builds until the signed-device enrollment,
delivery, and tap checks are complete.

### Connect the Android Firebase app

1. In your existing Firebase project, open **Project settings → Your apps** and add an Android app with package name `com.juftin.camply`, or select it if already registered. Download its `google-services.json` and place it at `src/android/app/google-services.json`. The file is ignored by Git. The project already configures the Google services plugin; it is applied when this file exists. See [Firebase's Android setup](https://firebase.google.com/docs/android/setup).
2. Create the app in Google Play Console if needed. Under **Release → App integrity → Play Integrity API**, link the same Google Cloud project as your Firebase project. In Firebase **Security → App Check → Apps**, register the Android app with the Play Integrity provider and its signing certificate SHA-256. Register the Play app-signing fingerprint for Play-distributed builds and the relevant signing fingerprint for directly installed builds. Follow [Firebase's App Check setup](https://firebase.google.com/docs/app-check/android/play-integrity-provider) for the integrity settings appropriate to each distribution channel.
3. Configure the hosted relay using the [push bridge deployment guide](https://github.com/juftin/camply-web/tree/main/deploy/push-bridge#configure-the-hosted-api). Set `CAMPLY_PUSH_BRIDGE_ANDROID_APP_ID` to the Firebase Android **App ID** from Project settings, not the package name or project ID, and give the hosted API identity the Firebase permissions described there. Set `CAMPLY_PUSH_BRIDGE_ORIGIN` to the relay's public HTTPS origin.
4. For a local signed build, set `VITE_CAMPLY_PUSH_BRIDGE_URL` to that same origin before running `task mobile:android:release`, and provide the Android signing environment variables described above. The URL is embedded at build time; changing it requires rebuilding the app.

For GitHub releases, paste the contents of the downloaded Android `google-services.json` into the `ANDROID_GOOGLE_SERVICES_JSON` repository secret and set the `CAMPLY_PUSH_BRIDGE_URL` repository secret to the relay origin. The release job validates and restores the file and passes the origin to the mobile bundle. These settings do not deploy or configure the hosted relay; complete the relay setup above before testing delivery. The release fails if either setting is missing. Pull request debug builds do not require them.

- Android requires a Play Integrity eligible build and an installation recognized by the configured Firebase app. Configure Play signing and App Check before testing. Debug CI artifacts build without Firebase configuration.
- iOS requires a physical device and signed profiles for both `com.juftin.camply` and `com.juftin.camply.NotificationService`. Set the same team on both targets and enable the shared `com.camply.mobile.web-push` Keychain group. The Info.plists use the team ID as the Keychain prefix. For a legacy provisioning profile with another App ID prefix, set the matching group in both targets before distribution. Enable Push Notifications and App Attest for the app ID. The extension reads the shared Keychain directly.

On the desired server, open **Notification settings**, select **Phone notifications**, and enable the device. Camply saves the preference after enrollment. The app reconciles token rotation after sign-in. **Refresh device registration** is also available in settings. Sign-out and server changes clear the current device keys, revoke the relay registration, and attempt to remove the server subscription. Failed relay revocations are retried on the next sign-in. This version keeps one active native account/server registration per installation.

Use a test alert to verify delivery in the foreground, background, and after the OS terminates the app. Tap the alert and sign in if prompted to open the matching scan. Also verify denied permissions and endpoint removal from another device. The operating system controls delivery after force-stop or before the first device unlock.
