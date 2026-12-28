# Hosted mobile app as the only native build

Android and iOS builds must always package the hosted shell. On launch, the shell opens the selected HTTPS Camply deployment or shows server recovery settings. In-place upgrades retain a saved valid deployment URL, including its path prefix.

Remove the bundled-app build selector and its authentication, settings, and notification implementations. Preserve the hosted sign-in bridge. Enable native push whenever the shell has a relay origin, the native push plugin, and Firebase configuration. Browser and self-hosted web builds continue serving the Camply web frontend.

Password sessions use cookies for web browsers and the hosted shell. The retired mobile bearer transport is removed from the server.
