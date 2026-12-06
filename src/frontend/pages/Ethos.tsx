import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function Ethos() {
  return (
    <article className="container mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        Why camply exists
      </h1>
      <div className="mt-4 max-w-[65ch] space-y-3 leading-relaxed text-muted-foreground">
        <p>
          Popular campgrounds can fill the day reservations open. Campers who
          can book right away or check back throughout the day have an
          advantage. If you're planning a trip around work or school, it can be
          hard to do either.
        </p>
        <p>
          When someone cancels, a campsite goes back on the calendar. Camply
          checks for those openings and lets you know when it finds dates you
          can use. You can plan a trip without spending the day refreshing a
          booking page.
        </p>
      </div>

      <section className="mt-8 border-t pt-6 sm:mt-10 sm:pt-8">
        <h2 className="text-2xl font-bold tracking-tight">
          The road trip that started camply
        </h2>
        <div className="mt-4 flex items-center gap-3">
          <img
            src={`${import.meta.env.BASE_URL}branding/justin-flannery.png`}
            alt=""
            width={48}
            height={48}
            loading="lazy"
            className="size-12 rounded-full object-contain"
          />
          <p className="font-semibold">Justin Flannery</p>
        </div>
        <div className="mt-4 max-w-[65ch] space-y-3 leading-relaxed text-muted-foreground">
          <p>
            In 2020, my partner and I planned a trip from Denver through Grand
            Teton and Yellowstone and up to Glacier National Park in Montana. It
            was the middle of the pandemic. Campsites were hard to find, so we
            set out without reservations.
          </p>
          <p>
            I paid for a cancellation alert service, but it didn't cover all the
            campgrounds we wanted. I wrote a monitor that checked the
            reservation sites for openings. We found a campsite at every stop.
          </p>
          <p>
            We got engaged at Iceberg Lake and camped at Many Glacier that
            night, with a view of the mountains from our campsite. I shared
            camply so other campers could find openings the same way, for free.
          </p>
        </div>
      </section>

      <section className="mt-8 border-t pt-6 sm:mt-10 sm:pt-8">
        <h2 className="text-2xl font-bold tracking-tight">
          Free and open source
        </h2>
        <div className="mt-3 max-w-[65ch] space-y-3 leading-relaxed text-muted-foreground">
          <p>
            Camply is free to use. There's no paid tier for earlier alerts. The
            code is open source, so you can see how it works, contribute a
            change, or run camply on your own server.
          </p>
          <p>
            Feedback helps guide which campgrounds and providers we add and
            where we improve availability checks and alerts. If you run into a
            problem or want to suggest a change,{" "}
            <a
              href="https://github.com/juftin/camply-web/issues"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-primary underline underline-offset-4"
            >
              open an issue on GitHub
            </a>
            .
          </p>
        </div>
      </section>

      <Button asChild className="mt-6 min-h-11">
        <Link to="/search">
          Explore campgrounds{" "}
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </Button>
    </article>
  );
}
