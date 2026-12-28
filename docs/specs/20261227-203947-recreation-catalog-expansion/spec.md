# Recreation.gov permit and tour catalog expansion

## Goal

Let users find the full public Recreation.gov permit and tour catalog in Explore and open the appropriate Recreation.gov booking page. The [pilot](../20261227-032101-permit-monitoring/spec.md) established saved watches and alerts for Desolation Wilderness and Mammoth Cave’s Broadway Tour.

## Acceptance criteria

- Users can browse and search the paginated Recreation.gov permit and tour catalogs by offering or destination. Results include the listing type, parent destination when supplied, and a provider booking link.
- Permit and tour listings appear in their existing Explore sections. The same provider identifier can be used by distinct inventory types without conflating results.
- An offering can appear in Explore when Camply cannot monitor its availability. The result explains whether monitoring is available and offers the provider link.
- Pagination, malformed records, and temporary upstream errors are tested on representative fixtures. Fixture coverage is organized by response shape and booking model. Adding an ordinary listing does not require a per-listing fixture.
- Existing watches, scan identifiers, and alert behavior continue to work. A catalog omission or transient fetch failure does not withdraw an existing watch.

## Monitoring scope

Camply enables watches for listings with supported booking models and usable public availability. Eligibility comes from provider metadata and observed response shape. Representative fixtures verify each supported model across facilities. Keep other listings browsable and link to Recreation.gov. Keep provider-local dates and party rules, and treat missing or ambiguous availability as unknown.

## Initial provider observations

A read-only search on December 27, 2026 reported 134 permit results, 246 tour results, and 113 ticket facility results. The tour results include a parent facility identifier and name. A full paginated read returned 493 distinct search records. Camply also imports public permit divisions from facility detail, so the number of displayed listings can exceed the search record count. [Recreation.gov data documentation](https://www.recreation.gov/use-our-data)

In the sampled permit detail responses, Inyo had 67 divisions classified as entry points or trailheads, Desolation had 47 destination zones, and Acadia had a single division without a type. Those shapes make a facility-only listing useful even when a permit’s children do not fit the pilot’s zone parser. Broadway and a Whiskeytown kayak tour both advertised the standard tour booking method. That is a candidate for shared monitoring tests once public departure capacity is confirmed.

Recreation.gov indexes standalone timed entry separately from permits and tours. The scope here is permit and tour listings, including the facilities and children needed to browse them.
