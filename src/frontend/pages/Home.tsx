import { ArrowRight, Mountain, Tent, Trees } from "lucide-react";
import { Link } from "react-router-dom";
import { DismissibleBanner } from "@/components/DismissibleBanner";
import { SearchBar } from "@/components/SearchBar";
import { Button } from "@/components/ui/button";

const heroImage = `${import.meta.env.BASE_URL}images/swiftcurrent-lake`;
const browseLinks = [
  { label: "National parks", to: "/search?q=National+Park", icon: Mountain },
  { label: "State parks", to: "/search?q=State+Park", icon: Trees },
  { label: "All campgrounds", to: "/search", icon: Tent },
];

export function Home() {
  return (
    <>
      <DismissibleBanner
        id="home-development"
        className="border-b bg-muted py-2 text-muted-foreground"
        closeButtonClassName="hover:bg-background"
        storageType="session"
      >
        <p className="text-center text-[13px] leading-snug sm:text-sm">
          camply is in development and isn’t ready for use.{" "}
          <a
            href="https://github.com/juftin/camply-web"
            className="whitespace-nowrap font-semibold text-foreground underline underline-offset-3"
          >
            Follow our progress on GitHub
          </a>
        </p>
      </DismissibleBanner>

      <section className="home-hero relative isolate bg-[#132b25] text-[#fffdf4]">
        <img
          src={`${heroImage}-1920.webp`}
          srcSet={`${heroImage}-960.webp 960w, ${heroImage}-1920.webp 1920w, ${heroImage}-3840.webp 3840w`}
          sizes="(max-width: 720px) 720px, 100vw"
          alt=""
          width={1920}
          height={1280}
          fetchPriority="high"
          className="absolute inset-0 -z-20 h-full w-full object-cover object-center"
        />
        <div
          aria-hidden="true"
          className="home-hero-shade absolute inset-0 -z-10"
        />

        <div className="container py-10 text-center sm:py-14 lg:py-20">
          <h1 className="mx-auto max-w-[23ch] text-[clamp(2.125rem,5.6vw,4.125rem)] leading-[1.06] font-bold tracking-tight text-balance">
            Find Campsites at{" "}
            <span className="whitespace-nowrap text-brand">Sold-Out</span>{" "}
            Campgrounds
          </h1>
          <p className="mx-auto mt-4 max-w-[55ch] text-lg leading-snug text-[#f3f5eb] lg:text-xl">
            Never miss out on your dream camping spot again. camply monitors
            availability and alerts you when cancellations open up at popular
            campgrounds.
          </p>

          <SearchBar
            className="mx-auto mt-6 max-w-xl text-left"
            placeholder="Search by name"
            submitLabel="Search"
          />

          <nav aria-label="Browse campgrounds" className="mt-2">
            <ul className="flex flex-wrap justify-center gap-x-4 sm:gap-x-7">
              {browseLinks.map(({ label, to, icon: Icon }) => (
                <li key={to}>
                  <Link
                    to={to}
                    className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium underline-offset-4 hover:underline"
                  >
                    <Icon aria-hidden="true" className="size-4 shrink-0" />
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </section>

      <section className="container max-w-5xl py-10 sm:py-14">
        <h2 className="text-center text-2xl font-bold tracking-tight sm:text-3xl">
          Why Choose camply?
        </h2>
        <ul className="mt-6 grid gap-5 md:grid-cols-3 md:gap-8">
          <li className="border-t pt-3">
            <h3 className="text-lg font-semibold">
              Scan for the nights you can go
            </h3>
            <p className="mt-1 text-muted-foreground">
              Watch one campground or several in a recreation area. Set a
              minimum stay and filter for electric hookups, accessibility, or RV
              length.
            </p>
          </li>
          <li className="border-t pt-3">
            <h3 className="text-lg font-semibold">Book with the campground</h3>
            <p className="mt-1 text-muted-foreground">
              When a scan finds a match, see which sites and nights opened up.
              Follow the link to reserve on the provider’s site.
            </p>
          </li>
          <li className="border-t pt-3">
            <h3 className="text-lg font-semibold">Free and open source</h3>
            <p className="mt-1 text-muted-foreground">
              Camply will always be free. There will never be a subscription
              service or paid features that give some users an advantage. Use
              the hosted app or run camply on your own.
            </p>
          </li>
        </ul>
      </section>

      <section className="border-t bg-muted/40">
        <div className="container py-9 text-center sm:py-12">
          <h2 className="text-2xl font-bold tracking-tight text-balance sm:text-3xl">
            Ready to Find Your Perfect Campsite?
          </h2>
          <Button asChild className="mt-4 min-h-11">
            <Link to="/search">
              Search campgrounds{" "}
              <ArrowRight aria-hidden="true" className="size-4" />
            </Link>
          </Button>
        </div>
      </section>
    </>
  );
}
