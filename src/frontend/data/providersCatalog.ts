import type { MapCountry } from "./territoryMapPaths";

export type ProviderScope =
  | "federal"
  | "multi-state"
  | "state"
  | "provincial"
  | "regional"
  | "territory";

export interface ProviderCatalogEntry {
  id: string;
  name: string;
  description: string;
  website: string;
  logo: string;
  logoKind: "wordmark" | "emblem";
  features: string[];
  campgroundCount?: number;
  coverage: string[];
  popular?: boolean;
  scope: ProviderScope;
  /** Specific state/province/territory IDs (e.g., "US-CA", "CA-ON", "AU-NT"). */
  regionIds: string[];
  /** Set when the provider covers an entire country (e.g., Recreation.gov, Parks Canada). */
  countryScope?: MapCountry;
  /** Optional regional pin ID from REGIONAL_MAP_PINS for metro/county/conservation providers. */
  pinId?: string;
}

const base = import.meta.env.BASE_URL;

export const PROVIDERS_CATALOG: readonly ProviderCatalogEntry[] = [
  {
    id: "recreation-gov",
    name: "Recreation.gov",
    description:
      "The official federal recreation portal for reserving campsites at National Parks, National Forests, and other federal recreation areas.",
    website: "https://www.recreation.gov",
    logo: `${base}branding/recreation-gov.png`,
    logoKind: "wordmark",
    features: [
      "National Parks",
      "National Forests",
      "National Wildlife Refuges",
      "Campsites & Tickets",
      "Timed Entries",
    ],
    campgroundCount: 3000,
    coverage: ["Federal Lands", "National Parks"],
    popular: true,
    scope: "federal",
    regionIds: [],
    countryScope: "US",
  },
  {
    id: "reserve-california",
    name: "ReserveCalifornia",
    description:
      "Official reservation system for California State Parks offering diverse camping from beaches to deserts to mountains.",
    website: "https://www.reservecalifornia.com",
    logo: `${base}branding/providers/reserve-california.svg`,
    logoKind: "emblem",
    features: [
      "Beach Camping",
      "Desert Camping",
      "Mountain Camping",
      "Historic Sites",
    ],
    campgroundCount: 280,
    coverage: ["California State Parks"],
    popular: true,
    scope: "state",
    regionIds: ["US-CA"],
  },
  {
    id: "reserve-america",
    name: "ReserveAmerica",
    description:
      "Campsite reservations at state parks and other campgrounds across the United States.",
    website: "https://www.reserveamerica.com",
    logo: `${base}branding/providers/reserve-america.svg`,
    logoKind: "emblem",
    features: ["Tent Camping", "RV Sites", "Cabins & Lodging", "Group Camping"],
    campgroundCount: 1000,
    coverage: ["State Parks", "United States"],
    popular: true,
    scope: "multi-state",
    regionIds: [],
    countryScope: "US",
  },
  {
    id: "arizona-state-parks",
    name: "Arizona State Parks",
    description:
      "Official booking platform for Arizona's desert state parks and recreation areas.",
    website: "https://azstateparks.com/reserve",
    logo: `${base}branding/providers/arizona-state-parks.svg`,
    logoKind: "emblem",
    features: [
      "Desert Camping",
      "Hiking Trails",
      "Lake Recreation",
      "Historic Sites",
    ],
    coverage: ["Arizona State Parks"],
    scope: "state",
    regionIds: ["US-AZ"],
  },
  {
    id: "florida-state-parks",
    name: "Florida State Parks",
    description:
      "Reservation system for Florida's diverse state parks from beaches to springs to wetlands.",
    website: "https://reserve.floridastateparks.org/Web",
    logo: `${base}branding/providers/florida-state-parks.svg`,
    logoKind: "emblem",
    features: [
      "Beach Camping",
      "Spring Sites",
      "Wetland Parks",
      "Cabins & Lodges",
    ],
    coverage: ["Florida State Parks"],
    scope: "state",
    regionIds: ["US-FL"],
  },
  {
    id: "minnesota-state-parks",
    name: "Minnesota State Parks",
    description:
      "Booking platform for Minnesota's state parks and recreation areas with lakes and forests.",
    website: "https://reservemn.usedirect.com/MinnesotaWeb",
    logo: `${base}branding/providers/minnesota-state-parks.svg`,
    logoKind: "emblem",
    features: ["Lake Camping", "Forest Sites", "Cabins", "Group Camps"],
    coverage: ["Minnesota State Parks"],
    scope: "state",
    regionIds: ["US-MN"],
  },
  {
    id: "missouri-state-parks",
    name: "Missouri State Parks",
    description:
      "Reservation system for Missouri's state parks and historic sites.",
    website: "https://icampmo.usedirect.com/MSPWeb",
    logo: `${base}branding/providers/missouri-state-parks.svg`,
    logoKind: "emblem",
    features: ["Ozark Camping", "Lake Sites", "Historic Parks", "Cabins"],
    coverage: ["Missouri State Parks"],
    scope: "state",
    regionIds: ["US-MO"],
  },
  {
    id: "ohio-state-parks",
    name: "Ohio State Parks",
    description:
      "Official booking system for Ohio's state parks and recreation facilities.",
    website: "https://reserveohio.com/OhioCampWeb",
    logo: `${base}branding/providers/ohio-state-parks.svg`,
    logoKind: "emblem",
    features: [
      "Lake Camping",
      "Forest Sites",
      "Cabins & Lodges",
      "Group Facilities",
    ],
    coverage: ["Ohio State Parks"],
    scope: "state",
    regionIds: ["US-OH"],
  },
  {
    id: "virginia-state-parks",
    name: "Virginia State Parks",
    description:
      "Reservation platform for Virginia's state parks from mountains to coast.",
    website: "https://reservevaparks.com/Web",
    logo: `${base}branding/providers/virginia-state-parks.svg`,
    logoKind: "emblem",
    features: ["Mountain Camping", "Coastal Sites", "Historic Parks", "Cabins"],
    coverage: ["Virginia State Parks"],
    scope: "state",
    regionIds: ["US-VA"],
  },
  {
    id: "fairfax-county-parks",
    name: "Fairfax County Parks",
    description:
      "Local parks and recreation booking system for Fairfax County, Virginia.",
    website: "https://fairfax.usedirect.com/FairfaxFCPAWeb",
    logo: `${base}branding/providers/fairfax-county-parks.svg`,
    logoKind: "emblem",
    features: [
      "Local Parks",
      "Recreation Centers",
      "Group Sites",
      "Special Events",
    ],
    coverage: ["Fairfax County, VA"],
    scope: "regional",
    regionIds: ["US-VA"],
    pinId: "fairfax-county",
  },
  {
    id: "oregon-metro",
    name: "Oregon Metro",
    description:
      "Regional parks and natural areas in the Portland metropolitan region.",
    website: "https://reservemetro.usedirect.com/MetroWeb",
    logo: `${base}branding/providers/oregon-metro.svg`,
    logoKind: "emblem",
    features: [
      "Regional Parks",
      "Natural Areas",
      "Trail Access",
      "Environmental Programs",
    ],
    coverage: ["Portland Metro Area, OR"],
    scope: "regional",
    regionIds: ["US-OR"],
    pinId: "oregon-metro",
  },
  {
    id: "northern-territory",
    name: "Northern Territory",
    description:
      "Australian park booking system for Northern Territory's unique landscapes and wildlife areas.",
    website: "https://parkbookings.nt.gov.au/Web",
    logo: `${base}branding/providers/northern-territory.svg`,
    logoKind: "emblem",
    features: [
      "Outback Camping",
      "Wildlife Parks",
      "Cultural Sites",
      "Adventure Tourism",
    ],
    coverage: ["Northern Territory, Australia"],
    scope: "territory",
    regionIds: ["AU-NT"],
  },
  {
    id: "washington-state-parks",
    name: "Washington State Parks",
    description:
      "Reservation system for Washington State Parks campgrounds, cabins, and yurts.",
    website: "https://washington.goingtocamp.com",
    logo: `${base}branding/providers/washington-state-parks.svg`,
    logoKind: "emblem",
    features: ["Coastal Camping", "Mountain Sites", "Cabins & Yurts"],
    coverage: ["Washington State Parks"],
    scope: "state",
    regionIds: ["US-WA"],
  },
  {
    id: "wisconsin-state-parks",
    name: "Wisconsin State Parks",
    description:
      "Reservation portal for Wisconsin State Parks, forests, and trails.",
    website: "https://wisconsin.goingtocamp.com",
    logo: `${base}branding/providers/wisconsin-state-parks.svg`,
    logoKind: "emblem",
    features: ["Lake Camping", "Forest Sites", "Group Camps"],
    coverage: ["Wisconsin State Parks"],
    scope: "state",
    regionIds: ["US-WI"],
  },
  {
    id: "michigan-state-parks",
    name: "Michigan State Parks",
    description:
      "Michigan Department of Natural Resources reservation portal for state parks and campgrounds.",
    website: "https://midnrreservations.com",
    logo: `${base}branding/providers/michigan-state-parks.svg`,
    logoKind: "emblem",
    features: ["Great Lakes Camping", "State Forests", "Cabins & Lodges"],
    coverage: ["Michigan State Parks"],
    scope: "state",
    regionIds: ["US-MI"],
  },
  {
    id: "tacoma-power-parks",
    name: "Tacoma Power Parks",
    description:
      "Camping and recreation reservations along Tacoma Power hydroelectric reservoirs.",
    website: "https://tacomapower.goingtocamp.com",
    logo: `${base}branding/providers/tacoma-power-parks.svg`,
    logoKind: "emblem",
    features: ["Lake Camping", "RV Sites", "Tent Sites"],
    coverage: ["Washington"],
    scope: "regional",
    regionIds: ["US-WA"],
    pinId: "tacoma-power",
  },
  {
    id: "parks-canada",
    name: "Parks Canada",
    description:
      "Federal reservation portal for Canadian National Parks, National Marine Conservation Areas, and historic sites.",
    website: "https://reservation.pc.gc.ca",
    logo: `${base}branding/providers/parks-canada.svg`,
    logoKind: "emblem",
    features: ["National Parks", "Backcountry", "oTENTiks & Cabins"],
    coverage: ["Canada"],
    scope: "federal",
    regionIds: [],
    countryScope: "CA",
  },
  {
    id: "bc-parks",
    name: "BC Parks",
    description:
      "British Columbia provincial parks reservation portal for frontcountry and backcountry camping.",
    website: "https://camping.bcparks.ca",
    logo: `${base}branding/providers/bc-parks.svg`,
    logoKind: "emblem",
    features: ["Mountain Camping", "Coastal Sites", "Backcountry"],
    coverage: ["British Columbia, Canada"],
    scope: "provincial",
    regionIds: ["CA-BC"],
  },
  {
    id: "ontario-parks",
    name: "Ontario Parks",
    description:
      "Ontario provincial parks reservation system for campsites, backcountry, and roofed accommodations.",
    website: "https://reservations.ontarioparks.ca",
    logo: `${base}branding/providers/ontario-parks.svg`,
    logoKind: "emblem",
    features: ["Lake Camping", "Backcountry", "Cabins & Yurts"],
    coverage: ["Ontario, Canada"],
    scope: "provincial",
    regionIds: ["CA-ON"],
  },
  {
    id: "nova-scotia-parks",
    name: "Nova Scotia Parks",
    description:
      "Provincial park campground and yurt reservations across Nova Scotia.",
    website: "https://novascotia.goingtocamp.com",
    logo: `${base}branding/providers/nova-scotia-parks.svg`,
    logoKind: "emblem",
    features: ["Coastal Camping", "Yurts", "Tent & RV Sites"],
    coverage: ["Nova Scotia, Canada"],
    scope: "provincial",
    regionIds: ["CA-NS"],
  },
  {
    id: "manitoba-parks",
    name: "Manitoba Parks",
    description:
      "Manitoba provincial park campground, yurt, and cabin reservations.",
    website: "https://manitoba.goingtocamp.com",
    logo: `${base}branding/providers/manitoba-parks.svg`,
    logoKind: "emblem",
    features: ["Lake Camping", "Yurts & Cabins", "Group Sites"],
    coverage: ["Manitoba, Canada"],
    scope: "provincial",
    regionIds: ["CA-MB"],
  },
  {
    id: "newfoundland-labrador-parks",
    name: "Newfoundland & Labrador Provincial Parks",
    description:
      "Camping reservations for Newfoundland and Labrador provincial parks.",
    website: "https://www.nlcamping.ca",
    logo: `${base}branding/providers/newfoundland-labrador-parks.svg`,
    logoKind: "emblem",
    features: ["Coastal Camping", "RV & Tent Sites", "Group Camping"],
    coverage: ["Newfoundland & Labrador, Canada"],
    scope: "provincial",
    regionIds: ["CA-NL"],
  },
  {
    id: "gatineau-park",
    name: "Gatineau Park",
    description:
      "National Capital Commission campsite and cabin reservations in Gatineau Park.",
    website: "https://reservations.ncc-ccn.gc.ca",
    logo: `${base}branding/providers/gatineau-park.svg`,
    logoKind: "emblem",
    features: ["Forest Camping", "Cabins & Yurts", "Backcountry"],
    coverage: ["Quebec, Canada"],
    scope: "regional",
    regionIds: ["CA-QC"],
    pinId: "gatineau-park",
  },
  {
    id: "long-point-region",
    name: "Long Point Region",
    description:
      "Long Point Region Conservation Authority campground reservations along Lake Erie.",
    website: "https://longpoint.goingtocamp.com",
    logo: `${base}branding/providers/long-point-region.svg`,
    logoKind: "emblem",
    features: ["Lake Erie Camping", "Conservation Areas", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
    scope: "regional",
    regionIds: ["CA-ON"],
    pinId: "long-point-region",
  },
  {
    id: "maitland-valley",
    name: "Maitland Valley",
    description:
      "Maitland Valley Conservation Authority campground reservations at Falls Reserve.",
    website: "https://maitlandvalley.goingtocamp.com",
    logo: `${base}branding/providers/maitland-valley.svg`,
    logoKind: "emblem",
    features: ["Conservation Areas", "Family Camping", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
    scope: "regional",
    regionIds: ["CA-ON"],
    pinId: "maitland-valley",
  },
  {
    id: "st-clair-region",
    name: "St. Clair Region",
    description:
      "St. Clair Region Conservation Authority campground reservations in southwestern Ontario.",
    website: "https://stclair.goingtocamp.com",
    logo: `${base}branding/providers/st-clair-region.svg`,
    logoKind: "emblem",
    features: ["Conservation Areas", "Riverfront Camping", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
    scope: "regional",
    regionIds: ["CA-ON"],
    pinId: "st-clair-region",
  },
];

const SCOPE_ORDER: Record<ProviderScope, number> = {
  state: 0,
  provincial: 0,
  territory: 0,
  regional: 1,
  federal: 2,
  "multi-state": 3,
};

/** Return all providers that cover a given region ID (e.g. "US-CA", "CA-ON", "AU-NT"). */
export function getProvidersForRegion(
  regionId: string,
  country: MapCountry,
): ProviderCatalogEntry[] {
  return PROVIDERS_CATALOG.filter(
    (provider) =>
      provider.regionIds.includes(regionId) ||
      provider.countryScope === country,
  ).sort((a, b) => SCOPE_ORDER[a.scope] - SCOPE_ORDER[b.scope]);
}

/** Return dedicated state, provincial, or territory providers (excluding federal/multi-state and local pins). */
export function getDedicatedProvidersForRegion(
  regionId: string,
): ProviderCatalogEntry[] {
  return PROVIDERS_CATALOG.filter(
    (provider) =>
      provider.regionIds.includes(regionId) &&
      (provider.scope === "state" ||
        provider.scope === "provincial" ||
        provider.scope === "territory"),
  );
}

/** Return regional/local providers located in a given region ID. */
export function getRegionalProvidersForRegion(
  regionId: string,
): ProviderCatalogEntry[] {
  return PROVIDERS_CATALOG.filter(
    (provider) =>
      provider.regionIds.includes(regionId) && provider.scope === "regional",
  );
}

/** Whether a region is covered by a given provider. */
export function providerCoversRegion(
  provider: ProviderCatalogEntry,
  regionId: string,
  country: MapCountry,
): boolean {
  return (
    provider.regionIds.includes(regionId) || provider.countryScope === country
  );
}
