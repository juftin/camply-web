# Using the web app

Open [camply.rocks](https://camply.rocks) or your own camply instance and sign in if prompted.

Prefer the terminal? See the [command-line guide](cli.md) for local searches without an account or database.

To try a scan before signing in, open **How It Works** and select the Many Glacier example. Compare sample openings in the calendar, campsite cards, and availability grid. Select **View on provider** to see how to continue to the campground’s listing on Recreation.gov.

## Find a campground

Search from the homepage or open **Explore** to browse the map. Move or zoom the map to filter the results to its visible area. Use **Clear map area and filters** to reset the map and filters, or **Hide map** to focus on the list.

Open a campground to inspect its details, photos, and recent availability, then start a scan from that page.

## Save a scan

Choose your target (a single campground or a recreation area), arrival and departure dates, and minimum stay length.

By default, scans match **Any night**. To watch only specific nights of the week:

- Choose **Weekends** to match Friday and Saturday occupied nights (Sunday checkout for a 2-night stay).
- Choose individual weekdays in any combination (for example, Friday through Sunday) to match only consecutive stays on those nights.

Save the scan to monitor openings from **My Scans**. Select **With openings** to find scans with matches. You can edit dates, stay length, nights of the week, or site filters anytime without recreating the scan.

## Receive alerts

From **My Scans**, select **Set up campsite alerts** or **Settings** to open your alert preferences.

- Choose **Browser notifications**, select **Enable notifications on this device**, and allow notifications when prompted.
- Choose **Get alerts on your phone** for iPhone and Android Home Screen instructions. Open Camply from your Home Screen, sign in, and enable notifications on that device.

Open **Other notification options** to use Pushover or ntfy. Pushover uses your user key and, on self-hosted servers, an application token from your instance maintainer. With ntfy, choose a server and subscribe to your topic in the ntfy app. Enter an access token when your ntfy server requires one.

Use **Send test notification** in account settings to confirm delivery before relying on a scan.

By default, camply sends one summary alert per scan when new matching openings appear, linking directly to your scan results. Campsites disappear quickly—open the provider's booking link in the results to reserve your spot.

## Delete your account

To permanently remove your account and all associated Camply data, open **Profile** and select **Delete Account**. Confirm with your email address (and current password when using in-app password login). Your saved scans, notification preferences, push subscriptions, active sessions, and invitation requests are erased immediately. On instances configured with external Auth0 identity deletion, your Auth0 login is also removed; otherwise your Auth0 login remains managed by your identity provider. Shared campground availability data is unaffected, and you can review full details or request manual removal of standalone invitation requests via the Privacy Policy.

## Fresh self-hosted instances

If you just started your own instance and no campgrounds appear in Explore, open **Admin Operations** and run **Sync Providers**. See the [self-hosting guide](self-hosting/index.md) for setup and configuration.
