import { Bell, CalendarDays, MapPin, Tent } from "lucide-react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { ScanCard } from "@/components/ScanCard";
import { exampleScan, EXAMPLE_SCAN_PATH } from "@/lib/exampleScan";

export function HowItWorks() {
  const { hash } = useLocation();
  if (hash === "#ethos" || hash === "#faq") {
    return <Navigate to={`/${hash.slice(1)}`} replace />;
  }

  return (
    <div className="container mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        How <span className="text-brand-heading">camply</span> works
      </h1>
      <p className="mt-3 max-w-[62ch] text-lg leading-snug text-muted-foreground">
        Save the places and dates you can camp. Camply checks for openings that
        fit your plans.
      </p>
      <div className="mt-8 grid items-start gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:gap-12">
        <ol className="divide-y border-y [&>li]:grid [&>li]:grid-cols-[1.25rem_minmax(0,1fr)] [&>li]:gap-3 [&>li]:py-4">
          <li>
            <MapPin aria-hidden="true" className="mt-1 size-5 text-primary" />
            <div>
              <h2 className="text-lg font-semibold">Find a campground</h2>
              <p className="mt-1 text-muted-foreground">
                Search by name or browse the map in{" "}
                <Link to="/search" className="text-primary-ink underline">
                  Explore
                </Link>
                . Watch a single campground, or choose which campgrounds to
                watch in a recreation area like a national park.
              </p>
            </div>
          </li>
          <li>
            <CalendarDays
              aria-hidden="true"
              className="mt-1 size-5 text-primary"
            />
            <div>
              <h2 className="text-lg font-semibold">Save a scan</h2>
              <p className="mt-1 text-muted-foreground">
                Set your date range, which nights you can camp, and the shortest
                stay you’d take. Add filters for campsite type, electric
                hookups, accessibility, or RV length.
              </p>
            </div>
          </li>
          <li>
            <Bell aria-hidden="true" className="mt-1 size-5 text-primary" />
            <div>
              <h2 className="text-lg font-semibold">Set up alerts</h2>
              <p className="mt-1 text-muted-foreground">
                Choose a notification method in{" "}
                <Link
                  to="/notifications"
                  className="text-primary-ink underline"
                >
                  Notification Settings
                </Link>
                . Checks run on this instance's schedule. My Scans shows the
                last check and any matching openings, even if you haven’t set up
                alerts.
              </p>
            </div>
          </li>
          <li>
            <Tent aria-hidden="true" className="mt-1 size-5 text-primary" />
            <div>
              <h2 className="text-lg font-semibold">Check openings and book</h2>
              <p className="mt-1 text-muted-foreground">
                Open a scan to filter the campsite cards by date or compare
                nights across sites in Grid. Select an opening to see the
                check-in and check-out dates. Follow its booking link to reserve
                with the provider. Openings can change before you book.
              </p>
            </div>
          </li>
        </ol>

        <section
          id="example-scan"
          aria-labelledby="example-scan-heading"
          className="scroll-mt-24"
        >
          <h2 id="example-scan-heading" className="text-xl font-semibold">
            See an example scan
          </h2>
          <p className="mt-1 mb-4 text-muted-foreground">
            Open this Many Glacier scan to explore sample campsite openings.
          </p>
          <ScanCard scan={exampleScan} examplePath={EXAMPLE_SCAN_PATH} />
        </section>
      </div>

      <section aria-labelledby="common-questions" className="mt-10">
        <h2
          id="common-questions"
          className="text-2xl font-semibold tracking-tight"
        >
          Common Questions
        </h2>
        <dl className="mt-4 max-w-3xl divide-y border-y [&>div]:py-3">
          <div>
            <dt className="font-semibold">
              How often does camply check for availability?
            </dt>
            <dd className="mt-1 text-muted-foreground">
              Checks run on the schedule set by your instance. Open a scan to
              see when it last checked.
            </dd>
          </div>
          <div>
            <dt className="font-semibold">Do I book through camply?</dt>
            <dd className="mt-1 text-muted-foreground">
              Open a matching campsite and choose View on provider to complete
              your reservation on the booking site.
            </dd>
          </div>
          <div>
            <dt className="font-semibold">How quickly should I book?</dt>
            <dd className="mt-1 text-muted-foreground">
              Another camper can book a site after camply finds it. Check the
              provider as soon as you’re ready to reserve.
            </dd>
          </div>
          <div>
            <dt className="font-semibold">
              Which campgrounds does camply support?
            </dt>
            <dd className="mt-1 text-muted-foreground">
              Camply checks Recreation.gov and other booking services, including
              state and provincial park systems. See{" "}
              <Link to="/providers" className="text-primary-ink underline">
                Providers
              </Link>{" "}
              for the full list.
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
