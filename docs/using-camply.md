# Using the web app

Open [camply.rocks](https://camply.rocks) (or your self-hosted instance) and sign in if prompted. To try the results view first without an account, open **How It Works** and select the Many Glacier example scan.

Prefer the terminal? See the [command-line guide](cli.md) for local searches with no account or database.

## Find a campground

Search by name from the homepage or open **Explore** to browse the interactive map.

- Pan or zoom the map to filter results to the visible area. Reset anytime with **Clear map area and filters**, or use **Hide map** to focus on the list.
- Filter by state, electric hookups, pets allowed, ADA accessibility, minimum RV length, or sort order.
- Browse **Providers** (or see [Supported providers](providers.md)) to explore all 26 booking platforms and their coverage map.

Click any campground or recreation area to read its description, photos and visitor details (when reported), location map, and booking-site link.

**Reservable** is on by default for Campgrounds, Wilderness Permits, and Tickets and Tours. A recreation area appears in filtered results when it has a reservable campground. The filter uses published season dates where available. Turn it off to browse all public listings, including walk-up campgrounds and offerings with limited booking options.

On Wilderness Permits and Tickets and Tours, choose **Show map** to see locations that match your search and filters. Select a pin to see its listings. Pins use the recreation area when an individual listing has no coordinates. Entries without a known location are available in the unselected list.

## Create and manage scans

Click **Monitor** on a campground page, **Monitor recreation area** on a recreation area page, or **New Scan** in **My Scans**.

![Create a New Scan dialog showing dates, weekdays, minimum stay, and site filters](assets/web-create-scan.png)

- **Destination:** Watch one campground, or for a recreation area pick all campgrounds or choose up to 500 specific ones.
- **Dates and stay length:** Pick your check-in and check-out dates (or use **Next Weekend** / **In 2 Weeks**). Set a minimum stay to match any consecutive open block at least that long—searching all of July with a 2-night minimum returns a full 4-night opening if one appears.
- **Nights of the week:** By default, any night qualifies. Pick **Weekends** to match Friday and Saturday nights (Sunday checkout; set a 2-night minimum for a full weekend), or toggle individual weekdays.
- **Site filters:** Filter by campsite type (Tent, RV, Cabin, Other), electric hookups, ADA accessibility, or minimum RV/trailer length (1–200 ft). Filters a provider does not report are hidden automatically.

In **My Scans**, select **With openings** to focus on matches, toggle a scan off to pause monitoring, or edit dates and filters anytime without recreating the scan. You can keep up to 5 active scans running at once—pause or delete one to add another. Scans switch to **Expired** automatically once the checkout date arrives in the destination's local timezone.

## Check openings and book

Open a scan from **My Scans** (or tap an alert link) to review **Found campsites**.

![Found campsites view with interactive calendar and site cards](assets/web-scan-results.png)

Click dates on the calendar to filter openings, search by site name or ID, and sort results. Switch to **Grid** to compare open nights across campsites side by side:

![Found campsites grid comparing open nights across campsites](assets/web-results-grid.png)

Select **View on provider** to jump to the booking site and reserve your spot.

## Set up alerts

After creating a new account, camply walks you through setting up alerts right away. Pick a channel and send a test alert, or choose **Skip for now** and finish later.

To update alerts later, open **Notifications** from the bell icon in the top bar, **My Scans**, or **Profile**. You can enable one or more methods—**Browser & phone**, **ntfy**, and **Pushover**—and camply alerts every active channel and device at once. Until at least one method is configured, a slim reminder banner appears across user-facing pages until you finish setup or dismiss it for your session.

- **Browser & phone (recommended):** Click **Enable notifications on this device**, allow permission in your browser, and camply turns on delivery automatically. Repeat on each device you want notified—enrolled devices clearly show whether they use the **Mobile App**, installed **PWA**, or **Browser**, and you can pause delivery or remove old devices anytime.
- **Phone alerts (Home Screen app):** Expand **Get alerts on your phone** for install steps. On iPhone or iPad, open Safari and tap **Share → Add to Home Screen**; on Android, open Chrome and choose **Add to Home screen** or **Install app**. Open Camply from your Home Screen, sign in, and enable alerts in **Notifications**. (The native iOS/Android app is still in testing.)
- **ntfy:** Toggle **ntfy** on (or click **Configure**), then pick the instance's configured server (if shown), `ntfy.sh`, or **Enter your own server**. Copy the server URL and topic (1–64 letters, digits, `_`, or `-`) into the ntfy app, and add an access token if required. Keep public `ntfy.sh` topics private—anyone who knows the topic can subscribe or publish.
- **Pushover:** Toggle **Pushover** on (or click **Configure**) and enter your user key from [pushover.net](https://pushover.net). On self-hosted servers, your instance maintainer supplies the application token.

Each section includes **Send test notification** so you can verify delivery before relying on a scan. By default, camply sends one summary alert per scan when new matching openings appear, linking straight to your results.

## Common questions

- **How often does camply check?** On the instance's configured schedule (typically every few minutes). Open any scan to see when it last checked.
- **Why was a site already gone when I clicked the link?** Popular cancellations get booked in seconds. Camply checks periodically and links you straight to the provider so you can grab it quickly.
- **Why isn't my campground listed or returning matches?** First-come-first-served and non-reservable campgrounds aren't monitored. Restrictive filters (electric, ADA, RV length) only match when the booking system reports that metadata for the site.
- **Do I need to keep the tab open?** No—once browser or phone notifications are enabled, alerts arrive in the background. On desktop browsers, keep the browser app running in the background.

## Account, support, and deletion

- **Active sessions:** On password-login instances, open **Profile → Active Sessions** to view and revoke signed-in devices.
- **Contact admins:** Use **Contact** in the footer to message instance admins while signed in and track replies in **Profile → My messages**, or report bugs on GitHub.
- **Delete your account:** Open **Profile → Delete account**, enter your email address (and current password on password-login instances), and confirm. Camply immediately deletes your account, sessions, saved scans, notification settings, push subscriptions, pending alerts, and invitation requests for your email. Shared campground availability stays unchanged.

On Auth0 instances, Camply deletes your Auth0 login only if the operator configured Auth0 user deletion; otherwise signing in again creates a new empty account. See the Privacy Policy for details or to request manual removal of an invitation request submitted without an account.

> [!TIP]
> Running a fresh self-hosted instance with an empty **Explore** page? Open **Admin Operations** and run **Sync Providers**. See the [self-hosting guide](self-hosting/index.md) for setup details.
