import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function Ethos() {
  return (
    <div className="container mx-auto max-w-3xl px-4 py-8 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        Why camply exists
      </h1>
      <p className="mt-3 max-w-[65ch] text-muted-foreground">
        Popular campgrounds can fill up when reservations open. Camply checks
        for cancellations so people can find an opening without refreshing
        booking sites throughout the day. The project is free and open source.
      </p>

      <section className="mt-8 border-t pt-6" aria-labelledby="meet-justin">
        <div className="flex items-center gap-4">
          <img
            src={`${import.meta.env.BASE_URL}branding/justin-flannery.png`}
            alt="Justin Flannery"
            width={64}
            height={64}
            loading="lazy"
            className="size-16 rounded-full object-contain"
          />
          <h2 id="meet-justin" className="text-xl font-semibold">
            Meet Justin
          </h2>
        </div>
        <div className="mt-4 space-y-3 text-muted-foreground">
          <p>
            In 2020, my partner and I took a road trip from Denver through Grand
            Teton, Yellowstone, and Glacier National Parks. Campsites were hard
            to come by, and we left without reservations.
          </p>
          <p>
            I paid for a campsite alert service, but it didn't cover all the
            campgrounds we wanted. I built my own monitor and we found a
            campsite at every stop.
          </p>
          <p>
            We got engaged at Iceberg Lake in Glacier National Park and camped
            at Many Glacier that night. I shared camply so other campers could
            use it for free.
          </p>
        </div>
      </section>

      <div className="mt-7 flex flex-wrap gap-3">
        <Button asChild>
          <Link to="/search">Explore campgrounds</Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/contribute">Contribute</Link>
        </Button>
      </div>
    </div>
  );
}
