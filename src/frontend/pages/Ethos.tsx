export function Ethos() {
  return (
    <section
      aria-labelledby="ethos-heading"
      className="container mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-12"
    >
      <h1
        id="ethos-heading"
        className="text-3xl font-bold tracking-tight sm:text-4xl"
      >
        Why camply exists
      </h1>
      <div className="mt-4 max-w-[65ch]">
        <div className="flex items-center gap-3">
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
        <div className="mt-4 space-y-3 text-muted-foreground">
          <p>
            In 2020, my partner and I left Denver for Grand Teton, Yellowstone,
            and Glacier without campsite reservations. I paid for cancellation
            alerts, but the service didn't cover all the campgrounds we wanted.
          </p>
          <p>
            I wrote a monitor to check reservation sites for openings. We found
            a campsite at every stop. At Glacier, we got engaged at Iceberg Lake
            and camped at Many Glacier that night.
          </p>
          <p>
            I shared camply on GitHub so other campers could use it for free.
          </p>
        </div>
      </div>
    </section>
  );
}
