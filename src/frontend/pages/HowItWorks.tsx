import { ArrowRight, Bell, CalendarDays, MapPin, Tent } from "lucide-react";
import { Link } from "react-router-dom";
import { ScanCard } from "@/components/ScanCard";
import { Button } from "@/components/ui/button";
import { exampleScan, EXAMPLE_SCAN_PATH } from "@/lib/exampleScan";
import { HowItWorksFAQ } from "./HowItWorksFAQ";
import { HowItWorksEthos } from "./HowItWorksEthos";

export function HowItWorks() {
  return (
    <div className="container mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        How camply works
      </h1>
      <p className="mt-3 max-w-[62ch] text-lg leading-snug text-muted-foreground">
        Save the places and dates you can camp. Camply checks for openings that
        fit your plans.
      </p>
      <nav
        aria-label="On this page"
        className="mt-2 flex flex-wrap gap-x-5 text-sm font-semibold text-primary [&>a]:inline-flex [&>a]:min-h-11 [&>a]:items-center [&>a]:underline [&>a]:underline-offset-4"
      >
        <Link to="#faq-alerts">Example scan</Link>
        <Link to="#faq">FAQ</Link>
      </nav>

      <div className="mt-4 grid items-start gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:gap-12">
        <ol className="divide-y border-y [&>li]:grid [&>li]:grid-cols-[1.25rem_minmax(0,1fr)] [&>li]:gap-3 [&>li]:py-4">
          <li>
            <MapPin aria-hidden="true" className="mt-1 size-5 text-primary" />
            <div>
              <h2 className="text-lg font-semibold">Find a campground</h2>
              <p className="mt-1 text-muted-foreground">
                Search by name or browse the map in Explore. Watch a single
                campground, or choose which campgrounds to watch in a recreation
                area like a national park.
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
                Choose a notification method in your profile. Checks run on this
                instance's schedule. My Scans shows the last check and any
                matching openings, even if you haven’t set up alerts.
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
          id="faq-alerts"
          aria-labelledby="example-scan-heading"
          className="scroll-mt-24"
        >
          <h2 id="example-scan-heading" className="text-xl font-semibold">
            Try an example scan
          </h2>
          <p className="mt-1 mb-4 text-muted-foreground">
            Open this Many Glacier scan to explore sample campsite openings.
          </p>
          <ScanCard scan={exampleScan} examplePath={EXAMPLE_SCAN_PATH} />
        </section>
      </div>

      <div className="mt-6 mb-9 sm:mb-12">
        <Button asChild className="min-h-11">
          <Link to="/search">
            Explore campgrounds{" "}
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </Button>
      </div>

      <HowItWorksFAQ />
      <HowItWorksEthos />
    </div>
  );
}
