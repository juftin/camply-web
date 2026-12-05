import { ArrowRight, Bell } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function HowItWorks() {
  return (
    <div className="container mx-auto max-w-5xl px-4 py-8 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        How camply works
      </h1>

      <div className="mt-6 grid items-start gap-6 md:grid-cols-[1.2fr_1fr] md:gap-10">
        <ol className="list-decimal space-y-5 pl-6 marker:font-semibold marker:text-primary">
          <li className="pl-2">
            <h2 className="text-lg font-semibold">Find a campground</h2>
            <p className="mt-1 text-muted-foreground">
              Search by name or use the map in Explore.
            </p>
          </li>
          <li className="pl-2">
            <h2 className="text-lg font-semibold">Save a scan</h2>
            <p className="mt-1 text-muted-foreground">
              Choose your dates and campsite preferences. Camply checks for
              openings on this instance's schedule. Set up notifications in your
              profile to receive alerts.
            </p>
          </li>
          <li className="pl-2">
            <h2 className="text-lg font-semibold">
              Review matches in My Scans
            </h2>
            <p className="mt-1 text-muted-foreground">
              Open a scan to see which sites and nights are available. Book on
              the campground's reservation site.
            </p>
          </li>
        </ol>

        <section
          id="faq-alerts"
          aria-labelledby="example-opening-alert"
          className="scroll-mt-24 rounded-lg border bg-card p-5"
        >
          <h2
            id="example-opening-alert"
            className="flex items-center gap-2 text-sm font-semibold text-primary"
          >
            <Bell aria-hidden="true" className="size-4" /> Example opening alert
          </h2>
          <p className="mt-3 text-xl font-semibold">Upper Pines Campground</p>
          <p className="mt-1 text-sm text-muted-foreground">
            Yosemite National Park
          </p>
          <dl className="mt-4 divide-y border-t text-sm [&>div]:flex [&>div]:flex-wrap [&>div]:justify-between [&>div]:gap-x-3 [&>div]:py-2 [&_dt]:text-muted-foreground [&_dd]:font-semibold">
            <div>
              <dt>Stay</dt>
              <dd>Jun 12–14 · 2 nights</dd>
            </div>
            <div>
              <dt>Reservation provider</dt>
              <dd>Recreation.gov</dd>
            </div>
          </dl>
        </section>
      </div>

      <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 border-t pt-5">
        <Button asChild>
          <Link to="/search">
            Explore campgrounds{" "}
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </Button>
        <Link
          to="/faq"
          className="inline-flex min-h-11 items-center text-muted-foreground underline underline-offset-4"
        >
          FAQ
        </Link>
      </div>
    </div>
  );
}
