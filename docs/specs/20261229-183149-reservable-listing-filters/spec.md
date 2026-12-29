# Reservable listing filters

## User story

A visitor opening Campgrounds, Tickets and Tours, or Wilderness Permits sees
only reservable entries by default. They can turn off the **Reservable** switch
to browse the full public catalog for that inventory.

## Requirements and acceptance

- The switch starts on. Its off setting follows discovery navigation and can
  be restored through browser history. Changing it resets pagination.
- A campground qualifies when its provider publishes it as bookable and its
  published dates, where available, put it in season. A recreation area
  qualifies only if it has a qualifying campground from the same provider.
- Tours and permits qualify when online booking is supported or can be
  verified for chosen dates. Explicitly inactive and known out-of-season
  entries are excluded. Sold-out entries remain discoverable while in season.
- The list, facets, map counts, pins, and map group members use one campground
  filter. Turning the switch off restores browse-only public entries, with
  links to their details or provider pages.
- When a provider supplies no usable schedule, use its catalog booking status.
  Discovery checks cached ReserveAmerica season dates and the Desolation
  Wilderness calendar. UseDirect season dates are available during individual
  availability checks.
