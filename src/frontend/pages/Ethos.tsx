import { ArrowRight, Compass, Heart } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { communityPagesEnabled } from "@/lib/features";

const impact = [
  { value: "100%", label: "Free & Open Source" },
  { value: "24/7", label: "Monitoring Coverage" },
  { value: "∞", label: "Opportunities Created" },
  { value: "🏕️", label: "Dreams Fulfilled" },
];

export function Ethos() {
  const { accountPath } = useAuth();

  return (
    <div className="container mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      <header>
        <h1 className="max-w-[26ch] text-3xl font-bold tracking-tight text-balance sm:text-4xl">
          Making the Great Outdoors
          <span className="text-primary"> Accessible to All</span>
        </h1>
        <p className="mt-3 max-w-[62ch] text-lg leading-snug text-muted-foreground">
          At camply, we believe that everyone deserves the chance to experience
          nature. Our mission is to tear down the barriers that keep people from
          accessing the outdoor spaces they love.
        </p>
      </header>

      <div className="mt-8 divide-y border-t [&>section]:py-6 sm:[&>section]:py-8">
        <section aria-labelledby="ethos-problem">
          <h2
            id="ethos-problem"
            className="text-2xl font-semibold tracking-tight"
          >
            The Problem We're Solving
          </h2>
          <div className="mt-4 max-w-[68ch] space-y-5">
            <div className="space-y-2">
              <h3 className="text-lg font-semibold">The Booking Struggle</h3>
              <p className="text-muted-foreground">
                Popular campgrounds book up within minutes of reservations
                opening. Families plan months ahead, only to find their dream
                campsite unavailable. The current system favors those with
                flexible schedules and constant internet access. The result is
                that working families, first-time campers, and those without
                technical know-how are left out in the cold.
              </p>
              <p className="text-muted-foreground">
                This isn't just inconvenient; it's creating an equity problem
                where outdoor recreation becomes a privilege for the few rather
                than a right for everyone.
              </p>
            </div>
            <div className="space-y-2">
              <h3 className="text-lg font-semibold">The Bright Side</h3>
              <p className="text-muted-foreground">
                Online camping reservation providers have generous cancellation
                policies. Even though campgrounds fill up quickly, new
                availabilities pop up all the time. That's where camply comes
                in. We monitor these campgrounds 24/7, so you don't have to. Our
                goal is to level the playing field and give everyone equal
                access to outdoor opportunities.
              </p>
            </div>
          </div>
        </section>

        <section aria-labelledby="ethos-impact">
          <h2
            id="ethos-impact"
            className="text-2xl font-semibold tracking-tight"
          >
            The Impact We're Making
          </h2>
          <p className="mt-2 max-w-[68ch] text-muted-foreground">
            Every successful reservation represents more than just a booking;
            it's a night outside under the stars.
          </p>
          <ul className="mt-5 grid grid-cols-2 gap-x-5 gap-y-4 sm:grid-cols-4">
            {impact.map(({ value, label }) => (
              <li key={label}>
                <p className="text-2xl leading-tight font-semibold text-primary tabular-nums">
                  {value}
                </p>
                <p className="mt-1 text-sm text-muted-foreground">{label}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="ethos-promises">
          <h2
            id="ethos-promises"
            className="text-2xl font-semibold tracking-tight"
          >
            Our Promises to You
          </h2>
          <div className="mt-4 grid gap-5 sm:grid-cols-2 sm:gap-8">
            <div className="space-y-2">
              <h3 className="flex items-start gap-2 text-lg font-semibold">
                <Compass
                  aria-hidden="true"
                  className="mt-1 size-5 shrink-0 text-primary"
                />
                Always Free, Always Open
              </h3>
              <p className="text-muted-foreground">
                camply will never be sold, never charge you, and never advantage
                one user over another. We're committed to keeping outdoor access
                free for everyone.
              </p>
              <p className="text-muted-foreground">
                Our code is open source, our intentions are clear, and our
                decisions are made with the community in mind.
              </p>
            </div>

            <div className="space-y-2">
              <h3 className="flex items-start gap-2 text-lg font-semibold">
                <Heart
                  aria-hidden="true"
                  className="mt-1 size-5 shrink-0 text-primary"
                />
                Continuous Improvement
              </h3>
              <p className="text-muted-foreground">
                We're constantly working to add new campgrounds, improve
                notification speed, and make the service more reliable. Your
                feedback directly shapes our development priorities.
              </p>
              <p className="text-muted-foreground">
                Every feature we build is designed to get more people outside
                and connected with nature.
              </p>
            </div>
          </div>
        </section>

        <section aria-labelledby="ethos-mission">
          <h2
            id="ethos-mission"
            className="text-2xl font-semibold tracking-tight"
          >
            Join Our Mission
          </h2>
          <p className="mt-2 max-w-[68ch] text-muted-foreground">
            Help us make the outdoors accessible to everyone. Whether you're
            looking for your next camping adventure or want to support our
            cause, you're part of building something bigger than just a booking
            tool.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Button asChild className="min-h-11">
              <Link to={accountPath}>
                Start Camping
                <ArrowRight aria-hidden="true" className="size-4" />
              </Link>
            </Button>
            {communityPagesEnabled && (
              <Button variant="outline" asChild className="min-h-11">
                <Link to="/contribute">Support Our Mission</Link>
              </Button>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
