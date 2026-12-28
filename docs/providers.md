# Supported providers

The web app and the `camply` CLI monitor campsites across 26 booking systems in the United States, Canada, and Australia.

## Recreation.gov permits and tours

In Explore, choose **Wilderness Permits** or **Tickets and Tours** to browse Recreation.gov’s public catalog and follow its booking links. **Monitor availability** appears for supported scheduled tours and permits with public per-person quota. If an offering’s monitoring eligibility depends on the dates, choose **Check monitoring for dates**. Camply verifies the requested dates when you save. Every listing has a Recreation.gov link. For a watch, select one offering, a party size, and up to seven inclusive dates. Saved watches and openings appear in My Scans.

Camply monitors public quota and ticket inventory exposed by Recreation.gov. Lottery, walk-up, and off-season permit inventory are outside monitoring coverage. Self-hosted instances load offerings during the Recreation.gov catalog sync. Permit and tour scans are available in the web app.

## United States

### Federal and multi-state

| Provider                                         | CLI name           | Coverage                                             |
| ------------------------------------------------ | ------------------ | ---------------------------------------------------- |
| [Recreation.gov](https://www.recreation.gov)     | `RecreationDotGov` | Federal lands, National Parks, National Forests      |
| [ReserveAmerica](https://www.reserveamerica.com) | `ReserveAmerica`   | State parks and campgrounds across the United States |

### State and regional parks

| Provider                                                              | CLI name               | Coverage                            |
| --------------------------------------------------------------------- | ---------------------- | ----------------------------------- |
| [Arizona State Parks](https://azstateparks.com/reserve)               | `ArizonaStateParks`    | Arizona                             |
| [Fairfax County Parks](https://fairfax.usedirect.com/FairfaxFCPAWeb)  | `FairfaxCountyParks`   | Fairfax County, Virginia            |
| [Florida State Parks](https://reserve.floridastateparks.org/Web)      | `FloridaStateParks`    | Florida                             |
| [Michigan State Parks](https://midnrreservations.com)                 | `MichiganStateParks`   | Michigan                            |
| [Minnesota State Parks](https://reservemn.usedirect.com/MinnesotaWeb) | `MinnesotaStateParks`  | Minnesota                           |
| [Missouri State Parks](https://icampmo.usedirect.com/MSPWeb)          | `MissouriStateParks`   | Missouri                            |
| [Ohio State Parks](https://reserveohio.com/OhioCampWeb)               | `OhioStateParks`       | Ohio                                |
| [Oregon Metro](https://reservemetro.usedirect.com/MetroWeb)           | `OregonMetro`          | Portland Metro Area, Oregon         |
| [ReserveCalifornia](https://www.reservecalifornia.com)                | `ReserveCalifornia`    | California                          |
| [Tacoma Power Parks](https://tacomapower.goingtocamp.com)             | `TacomaPowerParks`     | Tacoma Power reservoirs, Washington |
| [Virginia State Parks](https://reservevaparks.com/Web)                | `VirginiaStateParks`   | Virginia                            |
| [Washington State Parks](https://washington.goingtocamp.com)          | `WashingtonStateParks` | Washington                          |
| [Wisconsin State Parks](https://wisconsin.goingtocamp.com)            | `WisconsinStateParks`  | Wisconsin                           |

## Canada

| Provider                                                             | CLI name                       | Coverage                                   |
| -------------------------------------------------------------------- | ------------------------------ | ------------------------------------------ |
| [BC Parks](https://camping.bcparks.ca)                               | `BCParks`                      | British Columbia                           |
| [Gatineau Park](https://reservations.ncc-ccn.gc.ca)                  | `GatineauPark`                 | Quebec (National Capital Commission)       |
| [Long Point Region](https://longpoint.goingtocamp.com)               | `LongPointRegion`              | Lake Erie / Ontario                        |
| [Maitland Valley](https://maitlandvalley.goingtocamp.com)            | `MaitlandValley`               | Ontario                                    |
| [Manitoba Parks](https://manitoba.goingtocamp.com)                   | `ManitobaParks`                | Manitoba                                   |
| [Newfoundland & Labrador Provincial Parks](https://www.nlcamping.ca) | `NewfoundlandAndLabradorParks` | Newfoundland and Labrador                  |
| [Nova Scotia Parks](https://novascotia.goingtocamp.com)              | `NovaScotiaParks`              | Nova Scotia                                |
| [Ontario Parks](https://reservations.ontarioparks.ca)                | `OntarioParks`                 | Ontario                                    |
| [Parks Canada](https://reservation.pc.gc.ca)                         | `ParksCanada`                  | Canadian National Parks and historic sites |
| [St. Clair Region](https://stclair.goingtocamp.com)                  | `StClairRegion`                | Southwestern Ontario                       |

## Australia

| Provider                                                 | CLI name            | Coverage                      |
| -------------------------------------------------------- | ------------------- | ----------------------------- |
| [Northern Territory](https://parkbookings.nt.gov.au/Web) | `NorthernTerritory` | Northern Territory, Australia |

## Provider notes

- **CLI selection:** `RecreationDotGov` is the default. Pass `--provider` (case-insensitive canonical name or class alias) or set `CAMPLY_PROVIDER`. Run `camply providers` to list them locally.
- **ReserveAmerica:** Does not expose a recreation-area catalog (`camply recreation-areas` is unsupported). Pass `--state` with `camply campgrounds --provider ReserveAmerica` so camply does not scan every state.
- **Site filters:** All 26 providers support campsite type, electric hookup, ADA accessibility, and minimum RV/trailer length filters. Individual campgrounds only match an attribute filter when the booking system reports that metadata.
