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

Open **Profile** and select **Delete account** to immediately and permanently delete your Camply account and data. Enter your email address to confirm. If your instance uses in-app password login, enter your current password as well.

Camply immediately deletes your account, active sessions, saved scans, notification settings, push subscriptions, pending alerts, and invitation requests for your email. Shared campground availability data stays unchanged.

On Auth0 instances, Camply deletes your Auth0 login only when the instance operator configures Auth0 user deletion. Otherwise, Camply deletes your Camply data and signs you out, while your Auth0 login stays active in Auth0. Signing in with Auth0 again creates a new empty account.

See the Privacy Policy for full details or to request manual removal of an invitation request submitted without an account.

## Fresh self-hosted instances

If you just started your own instance and no campgrounds appear in Explore, open **Admin Operations** and run **Sync Providers**. See the [self-hosting guide](self-hosting/index.md) for setup and configuration.
