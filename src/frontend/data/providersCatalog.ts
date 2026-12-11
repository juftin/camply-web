import type { ProviderLogoConfig } from "@/components/ProviderLogo";

export type ProviderScope = "federal" | "multi-state" | "state" | "regional";

export interface ProviderCatalogEntry {
  /** Canonical backend provider ID (`camply.db.data.providers`). */
  providerId: number;
  slug: string;
  name: string;
  description: string;
  website: string;
  logo: ProviderLogoConfig;
  /** Distinct map dot color for this provider on the interactive coverage map. */
  color: string;
  scope: ProviderScope;
  features: string[];
  campgroundCount?: number;
  coverage: string[];
  popular?: boolean;
}

const base = import.meta.env.BASE_URL;

export const PROVIDERS_CATALOG: readonly ProviderCatalogEntry[] = [
  {
    providerId: 1,
    slug: "recreation-gov",
    name: "Recreation.gov",
    description:
      "The official federal recreation portal for reserving campsites at National Parks, National Forests, and other federal recreation areas.",
    website: "https://www.recreation.gov",
    logo: {
      src: `${base}branding/recreation-gov.png`,
      mode: "dark-on-transparent",
      size: "wide",
    },
    color: "#e98f23",
    scope: "federal",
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
  },
  {
    providerId: 2,
    slug: "reserve-california",
    name: "ReserveCalifornia",
    description:
      "Official reservation system for California State Parks offering diverse camping from beaches to deserts to mountains.",
    website: "https://www.reservecalifornia.com",
    logo: {
      src: `${base}branding/providers/reserve-california.png`,
      darkSrc: `${base}branding/providers/reserve-california-dark.png`,
      mode: "dual",
      size: "badge",
    },
    color: "#16a34a",
    scope: "state",
    features: [
      "Beach Camping",
      "Desert Camping",
      "Mountain Camping",
      "Historic Sites",
    ],
    campgroundCount: 280,
    coverage: ["California State Parks"],
    popular: true,
  },
  {
    providerId: 13,
    slug: "reserve-america",
    name: "ReserveAmerica",
    description:
      "Campsite reservations at state parks and other campgrounds across the United States.",
    website: "https://www.reserveamerica.com",
    logo: {
      src: `${base}branding/providers/reserve-america.svg`,
      darkSrc: `${base}branding/providers/reserve-america-dark.svg`,
      mode: "dual",
    },
    color: "#2563eb",
    scope: "multi-state",
    features: ["Tent Camping", "RV Sites", "Cabins & Lodging", "Group Camping"],
    campgroundCount: 1000,
    coverage: ["State Parks", "United States"],
    popular: true,
  },
  {
    providerId: 7,
    slug: "arizona-state-parks",
    name: "Arizona State Parks",
    description:
      "Official booking platform for Arizona's desert state parks and recreation areas.",
    website: "https://azstateparks.com/reserve",
    logo: {
      src: `${base}branding/providers/arizona-state-parks.gif`,
      mode: "dark-on-transparent",
      size: "wide",
    },
    color: "#ea580c",
    scope: "state",
    features: [
      "Desert Camping",
      "Hiking Trails",
      "Lake Recreation",
      "Historic Sites",
    ],
    coverage: ["Arizona State Parks"],
  },
  {
    providerId: 3,
    slug: "florida-state-parks",
    name: "Florida State Parks",
    description:
      "Reservation system for Florida's diverse state parks from beaches to springs to wetlands.",
    website: "https://reserve.floridastateparks.org/Web",
    logo: {
      src: `${base}branding/providers/florida-state-parks.png`,
      mode: "white-on-transparent",
      size: "wide",
    },
    color: "#06b6d4",
    scope: "state",
    features: [
      "Beach Camping",
      "Spring Sites",
      "Wetland Parks",
      "Cabins & Lodges",
    ],
    coverage: ["Florida State Parks"],
  },
  {
    providerId: 5,
    slug: "minnesota-state-parks",
    name: "Minnesota State Parks",
    description:
      "Booking platform for Minnesota's state parks and recreation areas with lakes and forests.",
    website: "https://reservemn.usedirect.com/MinnesotaWeb",
    logo: {
      src: `${base}branding/providers/minnesota-state-parks.svg`,
      darkSrc: `${base}branding/providers/minnesota-state-parks-dark.svg`,
      mode: "dual",
      size: "wide",
    },
    color: "#65a30d",
    scope: "state",
    features: ["Lake Camping", "Forest Sites", "Cabins", "Group Camps"],
    coverage: ["Minnesota State Parks"],
  },
  {
    providerId: 8,
    slug: "missouri-state-parks",
    name: "Missouri State Parks",
    description:
      "Reservation system for Missouri's state parks and historic sites.",
    website: "https://icampmo.usedirect.com/MSPWeb",
    logo: {
      src: `${base}branding/providers/missouri-state-parks.png`,
      darkSrc: `${base}branding/providers/missouri-state-parks-dark.png`,
      mode: "dual",
    },
    color: "#ca8a04",
    scope: "state",
    features: ["Ozark Camping", "Lake Sites", "Historic Parks", "Cabins"],
    coverage: ["Missouri State Parks"],
  },
  {
    providerId: 6,
    slug: "ohio-state-parks",
    name: "Ohio State Parks",
    description:
      "Official booking system for Ohio's state parks and recreation facilities.",
    website: "https://reserveohio.com/OhioCampWeb",
    logo: {
      src: `${base}branding/providers/ohio-state-parks.png`,
      darkSrc: `${base}branding/providers/ohio-state-parks-dark.png`,
      mode: "dual",
      size: "wide",
    },
    color: "#15803d",
    scope: "state",
    features: [
      "Lake Camping",
      "Forest Sites",
      "Cabins & Lodges",
      "Group Facilities",
    ],
    coverage: ["Ohio State Parks"],
  },
  {
    providerId: 4,
    slug: "virginia-state-parks",
    name: "Virginia State Parks",
    description:
      "Reservation platform for Virginia's state parks from mountains to coast.",
    website: "https://reservevaparks.com/Web",
    logo: {
      src: `${base}branding/providers/virginia-state-parks.png`,
      mode: "white-on-transparent",
      size: "wide",
    },
    color: "#7c3aed",
    scope: "state",
    features: ["Mountain Camping", "Coastal Sites", "Historic Parks", "Cabins"],
    coverage: ["Virginia State Parks"],
  },
  {
    providerId: 9,
    slug: "fairfax-county-parks",
    name: "Fairfax County Parks",
    description:
      "Local parks and recreation booking system for Fairfax County, Virginia.",
    website: "https://fairfax.usedirect.com/FairfaxFCPAWeb",
    logo: {
      src: `${base}branding/providers/fairfax-county-parks.png`,
      mode: "white-on-transparent",
      size: "badge",
    },
    color: "#ec4899",
    scope: "regional",
    features: [
      "Local Parks",
      "Recreation Centers",
      "Group Sites",
      "Special Events",
    ],
    coverage: ["Fairfax County, VA"],
  },
  {
    providerId: 10,
    slug: "oregon-metro",
    name: "Oregon Metro",
    description:
      "Regional parks and natural areas in the Portland metropolitan region.",
    website: "https://reservemetro.usedirect.com/MetroWeb",
    logo: {
      src: `${base}branding/providers/oregon-metro.svg`,
      mode: "dark-on-transparent",
    },
    color: "#0ea5e9",
    scope: "regional",
    features: [
      "Regional Parks",
      "Natural Areas",
      "Trail Access",
      "Environmental Programs",
    ],
    coverage: ["Portland Metro Area, OR"],
  },
  {
    providerId: 11,
    slug: "northern-territory",
    name: "Northern Territory",
    description:
      "Australian park booking system for Northern Territory's unique landscapes and wildlife areas.",
    website: "https://parkbookings.nt.gov.au/Web",
    logo: {
      src: `${base}branding/providers/northern-territory.png`,
      darkSrc: `${base}branding/providers/northern-territory-dark.png`,
      mode: "dual",
    },
    color: "#c2410c",
    scope: "state",
    features: [
      "Outback Camping",
      "Wildlife Parks",
      "Cultural Sites",
      "Adventure Tourism",
    ],
    coverage: ["Northern Territory, Australia"],
  },
  {
    providerId: 12,
    slug: "washington-state-parks",
    name: "Washington State Parks",
    description:
      "Reservation system for Washington State Parks campgrounds, cabins, and yurts.",
    website: "https://washington.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/washington-state-parks.png`,
      darkSrc: `${base}branding/providers/washington-state-parks-dark.png`,
      mode: "dual",
      size: "badge",
    },
    color: "#059669",
    scope: "state",
    features: ["Coastal Camping", "Mountain Sites", "Cabins & Yurts"],
    coverage: ["Washington State Parks"],
  },
  {
    providerId: 14,
    slug: "wisconsin-state-parks",
    name: "Wisconsin State Parks",
    description:
      "Reservation portal for Wisconsin State Parks, forests, and trails.",
    website: "https://wisconsin.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/wisconsin-state-parks.png`,
      darkSrc: `${base}branding/providers/wisconsin-state-parks-dark.png`,
      mode: "dual",
      size: "badge",
    },
    color: "#10b981",
    scope: "state",
    features: ["Lake Camping", "Forest Sites", "Group Camps"],
    coverage: ["Wisconsin State Parks"],
  },
  {
    providerId: 15,
    slug: "michigan-state-parks",
    name: "Michigan State Parks",
    description:
      "Michigan Department of Natural Resources reservation portal for state parks and campgrounds.",
    website: "https://midnrreservations.com",
    logo: {
      src: `${base}branding/providers/michigan-state-parks.svg`,
      mode: "dark-on-transparent",
      size: "badge",
    },
    color: "#0284c7",
    scope: "state",
    features: ["Great Lakes Camping", "State Forests", "Cabins & Lodges"],
    coverage: ["Michigan State Parks"],
  },
  {
    providerId: 16,
    slug: "tacoma-power-parks",
    name: "Tacoma Power Parks",
    description:
      "Camping and recreation reservations along Tacoma Power hydroelectric reservoirs.",
    website: "https://tacomapower.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/tacoma-power-parks.svg`,
      mode: "white-on-transparent",
      size: "wide",
    },
    color: "#f59e0b",
    scope: "regional",
    features: ["Lake Camping", "RV Sites", "Tent Sites"],
    coverage: ["Washington"],
  },
  {
    providerId: 17,
    slug: "parks-canada",
    name: "Parks Canada",
    description:
      "Federal reservation portal for Canadian National Parks, National Marine Conservation Areas, and historic sites.",
    website: "https://reservation.pc.gc.ca",
    logo: {
      src: `${base}branding/providers/parks-canada.svg`,
      darkSrc: `${base}branding/providers/parks-canada-dark.svg`,
      mode: "dual",
      size: "wide",
    },
    color: "#dc2626",
    scope: "federal",
    features: ["National Parks", "Backcountry", "oTENTiks & Cabins"],
    coverage: ["Canada"],
  },
  {
    providerId: 18,
    slug: "bc-parks",
    name: "BC Parks",
    description:
      "British Columbia provincial parks reservation portal for frontcountry and backcountry camping.",
    website: "https://camping.bcparks.ca",
    logo: {
      src: `${base}branding/providers/bc-parks.svg`,
      darkSrc: `${base}branding/providers/bc-parks-dark.svg`,
      mode: "dual",
    },
    color: "#0d9488",
    scope: "state",
    features: ["Mountain Camping", "Coastal Sites", "Backcountry"],
    coverage: ["British Columbia, Canada"],
  },
  {
    providerId: 19,
    slug: "ontario-parks",
    name: "Ontario Parks",
    description:
      "Ontario provincial parks reservation system for campsites, backcountry, and roofed accommodations.",
    website: "https://reservations.ontarioparks.ca",
    logo: {
      src: `${base}branding/providers/ontario-parks.svg`,
      darkSrc: `${base}branding/providers/ontario-parks-dark.svg`,
      mode: "dual",
      size: "badge",
    },
    color: "#22c55e",
    scope: "state",
    features: ["Lake Camping", "Backcountry", "Cabins & Yurts"],
    coverage: ["Ontario, Canada"],
  },
  {
    providerId: 20,
    slug: "nova-scotia-parks",
    name: "Nova Scotia Parks",
    description:
      "Provincial park campground and yurt reservations across Nova Scotia.",
    website: "https://novascotia.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/nova-scotia-parks.png`,
      darkSrc: `${base}branding/providers/nova-scotia-parks-dark.png`,
      mode: "dual",
      size: "wide",
    },
    color: "#3b82f6",
    scope: "state",
    features: ["Coastal Camping", "Yurts", "Tent & RV Sites"],
    coverage: ["Nova Scotia, Canada"],
  },
  {
    providerId: 21,
    slug: "manitoba-parks",
    name: "Manitoba Parks",
    description:
      "Manitoba provincial park campground, yurt, and cabin reservations.",
    website: "https://manitoba.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/manitoba-parks.png`,
      darkSrc: `${base}branding/providers/manitoba-parks-dark.png`,
      mode: "dual",
      size: "wide",
    },
    color: "#84cc16",
    scope: "state",
    features: ["Lake Camping", "Yurts & Cabins", "Group Sites"],
    coverage: ["Manitoba, Canada"],
  },
  {
    providerId: 22,
    slug: "newfoundland-labrador-parks",
    name: "Newfoundland & Labrador Provincial Parks",
    description:
      "Camping reservations for Newfoundland and Labrador provincial parks.",
    website: "https://www.nlcamping.ca",
    logo: {
      src: `${base}branding/providers/newfoundland-labrador-parks.svg`,
      darkSrc: `${base}branding/providers/newfoundland-labrador-parks-dark.svg`,
      mode: "dual",
    },
    color: "#f97316",
    scope: "state",
    features: ["Coastal Camping", "RV & Tent Sites", "Group Camping"],
    coverage: ["Newfoundland & Labrador, Canada"],
  },
  {
    providerId: 23,
    slug: "gatineau-park",
    name: "Gatineau Park",
    description:
      "National Capital Commission campsite and cabin reservations in Gatineau Park.",
    website: "https://reservations.ncc-ccn.gc.ca",
    logo: {
      src: `${base}branding/providers/gatineau-park.png`,
      mode: "white-on-transparent",
    },
    color: "#e11d48",
    scope: "regional",
    features: ["Forest Camping", "Cabins & Yurts", "Backcountry"],
    coverage: ["Quebec, Canada"],
  },
  {
    providerId: 24,
    slug: "long-point-region",
    name: "Long Point Region",
    description:
      "Long Point Region Conservation Authority campground reservations along Lake Erie.",
    website: "https://longpoint.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/long-point-region.png`,
      darkSrc: `${base}branding/providers/long-point-region-dark.png`,
      mode: "dual",
      size: "wide",
    },
    color: "#14b8a6",
    scope: "regional",
    features: ["Lake Erie Camping", "Conservation Areas", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
  },
  {
    providerId: 25,
    slug: "maitland-valley",
    name: "Maitland Valley",
    description:
      "Maitland Valley Conservation Authority campground reservations at Falls Reserve.",
    website: "https://maitlandvalley.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/maitland-valley.png`,
      darkSrc: `${base}branding/providers/maitland-valley-dark.png`,
      mode: "dual",
    },
    color: "#8b5cf6",
    scope: "regional",
    features: ["Conservation Areas", "Family Camping", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
  },
  {
    providerId: 26,
    slug: "st-clair-region",
    name: "St. Clair Region",
    description:
      "St. Clair Region Conservation Authority campground reservations in southwestern Ontario.",
    website: "https://stclair.goingtocamp.com",
    logo: {
      src: `${base}branding/providers/st-clair-region.png`,
      darkSrc: `${base}branding/providers/st-clair-region-dark.png`,
      mode: "dual",
      size: "badge",
    },
    color: "#06b6d4",
    scope: "regional",
    features: ["Conservation Areas", "Riverfront Camping", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
  },
];

export const PROVIDER_BY_ID: ReadonlyMap<number, ProviderCatalogEntry> =
  new Map(PROVIDERS_CATALOG.map((p) => [p.providerId, p]));
