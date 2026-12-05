import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { DismissibleBanner } from "@/components/DismissibleBanner";
import { SearchBar } from "@/components/SearchBar";

export function Home() {
  return (
    <>
      <DismissibleBanner
        id="home-development"
        className="border-b bg-muted py-1.5 text-muted-foreground"
        closeButtonClassName="hover:bg-background"
        storageType="session"
      >
        <p className="text-center text-sm">
          camply is in development and isn’t ready for use.{" "}
          <a
            href="https://github.com/juftin/camply-web"
            className="font-semibold text-foreground underline underline-offset-3"
          >
            Follow our progress on GitHub
          </a>
        </p>
      </DismissibleBanner>

      <section className="home-hero relative isolate bg-[#132b25] text-[#fffdf4]">
        <img
          src={`${import.meta.env.BASE_URL}images/yosemite-tunnel-view.jpg`}
          alt=""
          width={1280}
          height={856}
          fetchPriority="high"
          className="absolute inset-0 -z-20 h-full w-full object-cover object-[58%_center] md:object-[center_56%]"
        />
        <div
          aria-hidden="true"
          className="home-hero-shade absolute inset-0 -z-10"
        />

        <div className="container py-10 sm:py-14 lg:pt-16">
          <h1 className="max-w-[19ch] text-[clamp(2.125rem,5.6vw,4.125rem)] leading-[1.06] font-bold tracking-tight text-balance">
            Find Campsites at{" "}
            <span className="whitespace-nowrap text-[#ffbf68]">Sold-Out</span>{" "}
            Campgrounds
          </h1>
          <p className="mt-4 max-w-[44ch] text-lg leading-snug text-[#f3f5eb] lg:text-xl">
            Never miss out on your dream camping spot again. camply monitors
            availability and alerts you when cancellations open up at popular
            campgrounds.
          </p>

          <SearchBar
            className="mt-6 max-w-xl"
            placeholder="Search by name"
            submitLabel="Search"
          />

          <Link
            to="/search"
            className="mt-2 inline-flex min-h-11 items-center gap-2 font-semibold underline underline-offset-4 focus-visible:outline-[#ffbf68]"
          >
            Explore the map <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </div>
      </section>

      <section className="container grid items-start gap-8 py-9 sm:py-11 md:grid-cols-[1.2fr_1fr] md:gap-x-12">
        <div>
          <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
            Scan for the nights you can go
          </h2>
          <p className="mt-3 max-w-[52ch] text-muted-foreground">
            Watch a single campground or several in a recreation area. Set a
            minimum stay, pick which nights to include, and filter for electric
            hookups, accessibility, or RV length.
          </p>
        </div>
        <nav aria-labelledby="home-browse-heading">
          <h2 id="home-browse-heading" className="mb-2 text-xl font-semibold">
            Browse campgrounds
          </h2>
          <ul className="divide-y border-y">
            <li>
              <Link
                to="/search?q=National+Park"
                className="flex min-h-11 items-center justify-between gap-3 py-2 font-semibold text-primary underline-offset-4 hover:underline"
              >
                National parks{" "}
                <ArrowRight aria-hidden="true" className="size-4 shrink-0" />
              </Link>
            </li>
            <li>
              <Link
                to="/search?q=State+Park"
                className="flex min-h-11 items-center justify-between gap-3 py-2 font-semibold text-primary underline-offset-4 hover:underline"
              >
                State parks{" "}
                <ArrowRight aria-hidden="true" className="size-4 shrink-0" />
              </Link>
            </li>
          </ul>
        </nav>
      </section>
    </>
  );
}
