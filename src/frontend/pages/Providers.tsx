import { ExternalLink } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  ProviderLogo,
  type ProviderLogoConfig,
} from "@/components/ProviderLogo";
import { SearchBar } from "@/components/SearchBar.tsx";

interface Provider {
  name: string;
  description: string;
  website: string;
  logo?: ProviderLogoConfig;
  features: string[];
  campgroundCount?: number;
  coverage: string[];
  popular?: boolean;
}

const base = import.meta.env.BASE_URL;

const providers: Provider[] = [
  {
    name: "Recreation.gov",
    description:
      "The official federal recreation portal for reserving campsites at National Parks, National Forests, and other federal recreation areas.",
    website: "https://www.recreation.gov",
    logo: {
      src: `${base}branding/recreation-gov.png`,
      mode: "dark-on-transparent",
      size: "wide",
    },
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
    name: "ReserveCalifornia",
    logo: {
      src: `${base}branding/providers/reserve-california.png`,
      darkSrc: `${base}branding/providers/reserve-california-dark.png`,
      mode: "dual",
      size: "badge",
    },
    description:
      "Official reservation system for California State Parks offering diverse camping from beaches to deserts to mountains.",
    website: "https://www.reservecalifornia.com",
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
    name: "ReserveAmerica",
    logo: {
      src: `${base}branding/providers/reserve-america.svg`,
      darkSrc: `${base}branding/providers/reserve-america-dark.svg`,
      mode: "dual",
    },
    description:
      "Campsite reservations at state parks and other campgrounds across the United States.",
    website: "https://www.reserveamerica.com",
    features: ["Tent Camping", "RV Sites", "Cabins & Lodging", "Group Camping"],
    campgroundCount: 1000,
    coverage: ["State Parks", "United States"],
    popular: true,
  },
  {
    name: "Arizona State Parks",
    logo: {
      src: `${base}branding/providers/arizona-state-parks.gif`,
      mode: "dark-on-transparent",
      size: "wide",
    },
    description:
      "Official booking platform for Arizona's desert state parks and recreation areas.",
    website: "https://azstateparks.com/reserve",
    features: [
      "Desert Camping",
      "Hiking Trails",
      "Lake Recreation",
      "Historic Sites",
    ],
    coverage: ["Arizona State Parks"],
  },
  {
    name: "Florida State Parks",
    logo: {
      src: `${base}branding/providers/florida-state-parks.png`,
      mode: "white-on-transparent",
      size: "wide",
    },
    description:
      "Reservation system for Florida's diverse state parks from beaches to springs to wetlands.",
    website: "https://reserve.floridastateparks.org/Web",
    features: [
      "Beach Camping",
      "Spring Sites",
      "Wetland Parks",
      "Cabins & Lodges",
    ],
    coverage: ["Florida State Parks"],
  },
  {
    name: "Minnesota State Parks",
    logo: {
      src: `${base}branding/providers/minnesota-state-parks.svg`,
      darkSrc: `${base}branding/providers/minnesota-state-parks-dark.svg`,
      mode: "dual",
      size: "wide",
    },
    description:
      "Booking platform for Minnesota's state parks and recreation areas with lakes and forests.",
    website: "https://reservemn.usedirect.com/MinnesotaWeb",
    features: ["Lake Camping", "Forest Sites", "Cabins", "Group Camps"],
    coverage: ["Minnesota State Parks"],
  },
  {
    name: "Missouri State Parks",
    logo: {
      src: `${base}branding/providers/missouri-state-parks.png`,
      darkSrc: `${base}branding/providers/missouri-state-parks-dark.png`,
      mode: "dual",
    },
    description:
      "Reservation system for Missouri's state parks and historic sites.",
    website: "https://icampmo.usedirect.com/MSPWeb",
    features: ["Ozark Camping", "Lake Sites", "Historic Parks", "Cabins"],
    coverage: ["Missouri State Parks"],
  },
  {
    name: "Ohio State Parks",
    logo: {
      src: `${base}branding/providers/ohio-state-parks.png`,
      darkSrc: `${base}branding/providers/ohio-state-parks-dark.png`,
      mode: "dual",
      size: "wide",
    },
    description:
      "Official booking system for Ohio's state parks and recreation facilities.",
    website: "https://reserveohio.com/OhioCampWeb",
    features: [
      "Lake Camping",
      "Forest Sites",
      "Cabins & Lodges",
      "Group Facilities",
    ],
    coverage: ["Ohio State Parks"],
  },
  {
    name: "Virginia State Parks",
    logo: {
      src: `${base}branding/providers/virginia-state-parks.png`,
      mode: "white-on-transparent",
      size: "wide",
    },
    description:
      "Reservation platform for Virginia's state parks from mountains to coast.",
    website: "https://reservevaparks.com/Web",
    features: ["Mountain Camping", "Coastal Sites", "Historic Parks", "Cabins"],
    coverage: ["Virginia State Parks"],
  },
  {
    name: "Fairfax County Parks",
    logo: {
      src: `${base}branding/providers/fairfax-county-parks.png`,
      mode: "white-on-transparent",
      size: "badge",
    },
    description:
      "Local parks and recreation booking system for Fairfax County, Virginia.",
    website: "https://fairfax.usedirect.com/FairfaxFCPAWeb",
    features: [
      "Local Parks",
      "Recreation Centers",
      "Group Sites",
      "Special Events",
    ],
    coverage: ["Fairfax County, VA"],
  },
  {
    name: "Oregon Metro",
    logo: {
      src: `${base}branding/providers/oregon-metro.svg`,
      mode: "dark-on-transparent",
    },
    description:
      "Regional parks and natural areas in the Portland metropolitan region.",
    website: "https://reservemetro.usedirect.com/MetroWeb",
    features: [
      "Regional Parks",
      "Natural Areas",
      "Trail Access",
      "Environmental Programs",
    ],
    coverage: ["Portland Metro Area, OR"],
  },
  {
    name: "Northern Territory",
    logo: {
      src: `${base}branding/providers/northern-territory.png`,
      darkSrc: `${base}branding/providers/northern-territory-dark.png`,
      mode: "dual",
    },
    description:
      "Australian park booking system for Northern Territory's unique landscapes and wildlife areas.",
    website: "https://parkbookings.nt.gov.au/Web",
    features: [
      "Outback Camping",
      "Wildlife Parks",
      "Cultural Sites",
      "Adventure Tourism",
    ],
    coverage: ["Northern Territory, Australia"],
  },
  {
    name: "Washington State Parks",
    logo: {
      src: `${base}branding/providers/washington-state-parks.png`,
      darkSrc: `${base}branding/providers/washington-state-parks-dark.png`,
      mode: "dual",
      size: "badge",
    },
    description:
      "Reservation system for Washington State Parks campgrounds, cabins, and yurts.",
    website: "https://washington.goingtocamp.com",
    features: ["Coastal Camping", "Mountain Sites", "Cabins & Yurts"],
    coverage: ["Washington State Parks"],
  },
  {
    name: "Wisconsin State Parks",
    logo: {
      src: `${base}branding/providers/wisconsin-state-parks.png`,
      darkSrc: `${base}branding/providers/wisconsin-state-parks-dark.png`,
      mode: "dual",
      size: "badge",
    },
    description:
      "Reservation portal for Wisconsin State Parks, forests, and trails.",
    website: "https://wisconsin.goingtocamp.com",
    features: ["Lake Camping", "Forest Sites", "Group Camps"],
    coverage: ["Wisconsin State Parks"],
  },
  {
    name: "Michigan State Parks",
    logo: {
      src: `${base}branding/providers/michigan-state-parks.svg`,
      mode: "dark-on-transparent",
      size: "badge",
    },
    description:
      "Michigan Department of Natural Resources reservation portal for state parks and campgrounds.",
    website: "https://midnrreservations.com",
    features: ["Great Lakes Camping", "State Forests", "Cabins & Lodges"],
    coverage: ["Michigan State Parks"],
  },
  {
    name: "Tacoma Power Parks",
    logo: {
      src: `${base}branding/providers/tacoma-power-parks.svg`,
      mode: "white-on-transparent",
      size: "wide",
    },
    description:
      "Camping and recreation reservations along Tacoma Power hydroelectric reservoirs.",
    website: "https://tacomapower.goingtocamp.com",
    features: ["Lake Camping", "RV Sites", "Tent Sites"],
    coverage: ["Washington"],
  },
  {
    name: "Parks Canada",
    logo: {
      src: `${base}branding/providers/parks-canada.svg`,
      darkSrc: `${base}branding/providers/parks-canada-dark.svg`,
      mode: "dual",
      size: "wide",
    },
    description:
      "Federal reservation portal for Canadian National Parks, National Marine Conservation Areas, and historic sites.",
    website: "https://reservation.pc.gc.ca",
    features: ["National Parks", "Backcountry", "oTENTiks & Cabins"],
    coverage: ["Canada"],
  },
  {
    name: "BC Parks",
    logo: {
      src: `${base}branding/providers/bc-parks.svg`,
      darkSrc: `${base}branding/providers/bc-parks-dark.svg`,
      mode: "dual",
    },
    description:
      "British Columbia provincial parks reservation portal for frontcountry and backcountry camping.",
    website: "https://camping.bcparks.ca",
    features: ["Mountain Camping", "Coastal Sites", "Backcountry"],
    coverage: ["British Columbia, Canada"],
  },
  {
    name: "Ontario Parks",
    logo: {
      src: `${base}branding/providers/ontario-parks.svg`,
      darkSrc: `${base}branding/providers/ontario-parks-dark.svg`,
      mode: "dual",
      size: "badge",
    },
    description:
      "Ontario provincial parks reservation system for campsites, backcountry, and roofed accommodations.",
    website: "https://reservations.ontarioparks.ca",
    features: ["Lake Camping", "Backcountry", "Cabins & Yurts"],
    coverage: ["Ontario, Canada"],
  },
  {
    name: "Nova Scotia Parks",
    logo: {
      src: `${base}branding/providers/nova-scotia-parks.png`,
      darkSrc: `${base}branding/providers/nova-scotia-parks-dark.png`,
      mode: "dual",
      size: "wide",
    },
    description:
      "Provincial park campground and yurt reservations across Nova Scotia.",
    website: "https://novascotia.goingtocamp.com",
    features: ["Coastal Camping", "Yurts", "Tent & RV Sites"],
    coverage: ["Nova Scotia, Canada"],
  },
  {
    name: "Manitoba Parks",
    logo: {
      src: `${base}branding/providers/manitoba-parks.png`,
      darkSrc: `${base}branding/providers/manitoba-parks-dark.png`,
      mode: "dual",
      size: "wide",
    },
    description:
      "Manitoba provincial park campground, yurt, and cabin reservations.",
    website: "https://manitoba.goingtocamp.com",
    features: ["Lake Camping", "Yurts & Cabins", "Group Sites"],
    coverage: ["Manitoba, Canada"],
  },
  {
    name: "Newfoundland & Labrador Provincial Parks",
    logo: {
      src: `${base}branding/providers/newfoundland-labrador-parks.svg`,
      darkSrc: `${base}branding/providers/newfoundland-labrador-parks-dark.svg`,
      mode: "dual",
    },
    description:
      "Camping reservations for Newfoundland and Labrador provincial parks.",
    website: "https://www.nlcamping.ca",
    features: ["Coastal Camping", "RV & Tent Sites", "Group Camping"],
    coverage: ["Newfoundland & Labrador, Canada"],
  },
  {
    name: "Gatineau Park",
    logo: {
      src: `${base}branding/providers/gatineau-park.png`,
      mode: "white-on-transparent",
    },
    description:
      "National Capital Commission campsite and cabin reservations in Gatineau Park.",
    website: "https://reservations.ncc-ccn.gc.ca",
    features: ["Forest Camping", "Cabins & Yurts", "Backcountry"],
    coverage: ["Quebec, Canada"],
  },
  {
    name: "Long Point Region",
    logo: {
      src: `${base}branding/providers/long-point-region.png`,
      darkSrc: `${base}branding/providers/long-point-region-dark.png`,
      mode: "dual",
      size: "wide",
    },
    description:
      "Long Point Region Conservation Authority campground reservations along Lake Erie.",
    website: "https://longpoint.goingtocamp.com",
    features: ["Lake Erie Camping", "Conservation Areas", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
  },
  {
    name: "Maitland Valley",
    logo: {
      src: `${base}branding/providers/maitland-valley.png`,
      darkSrc: `${base}branding/providers/maitland-valley-dark.png`,
      mode: "dual",
    },
    description:
      "Maitland Valley Conservation Authority campground reservations at Falls Reserve.",
    website: "https://maitlandvalley.goingtocamp.com",
    features: ["Conservation Areas", "Family Camping", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
  },
  {
    name: "St. Clair Region",
    logo: {
      src: `${base}branding/providers/st-clair-region.png`,
      darkSrc: `${base}branding/providers/st-clair-region-dark.png`,
      mode: "dual",
      size: "badge",
    },
    description:
      "St. Clair Region Conservation Authority campground reservations in southwestern Ontario.",
    website: "https://stclair.goingtocamp.com",
    features: ["Conservation Areas", "Riverfront Camping", "RV & Tent Sites"],
    coverage: ["Ontario, Canada"],
  },
];

export function Providers() {
  return (
    <div className="container mx-auto py-12 px-4 max-w-6xl">
      <div className="mb-8 text-center">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
          Supported <span className="text-brand-heading">Providers</span>
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-lg leading-snug text-muted-foreground">
          camply monitors availability across major booking platforms and
          recreation systems. Find campsites from thousands of campgrounds
          across the world.
        </p>
      </div>

      <div className="mb-8">
        <SearchBar
          placeholder="Search campgrounds..."
          className="max-w-3xl mx-auto"
        />
      </div>

      <section className="mb-16">
        <h2 className="text-3xl font-bold text-center mb-4">
          Featured providers
        </h2>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 mb-12">
          {providers
            .filter((p) => p.popular)
            .map((provider) => (
              <Card key={provider.name} className="flex flex-col">
                <CardHeader>
                  <CardTitle className="flex items-center justify-between max-sm:flex-wrap max-sm:gap-2">
                    {provider.name}
                    <a
                      href={provider.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </CardTitle>
                  <CardDescription>{provider.description}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col">
                  <div className="space-y-4">
                    <div>
                      <h4 className="font-semibold text-sm mb-2">Coverage:</h4>
                      <div className="flex flex-wrap gap-1">
                        {provider.coverage.map((area) => (
                          <span
                            key={area}
                            className="bg-secondary text-secondary-foreground px-2 py-1 rounded-md text-xs"
                          >
                            {area}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h4 className="font-semibold text-sm mb-2">Features:</h4>
                      <ul className="text-sm text-muted-foreground space-y-1">
                        {provider.features.slice(0, 3).map((feature) => (
                          <li key={feature} className="flex items-center gap-2">
                            <div className="w-1 h-1 bg-brand rounded-full"></div>
                            {feature}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>

                  <div className="mt-auto flex items-end justify-between gap-3 pt-4">
                    {provider.campgroundCount ? (
                      <div className="text-sm">
                        <span className="font-semibold">
                          {provider.campgroundCount.toLocaleString()}+
                        </span>
                        <span className="text-muted-foreground">
                          {" "}
                          campgrounds
                        </span>
                      </div>
                    ) : (
                      <span />
                    )}
                    <ProviderLogo name={provider.name} logo={provider.logo} />
                  </div>
                </CardContent>
              </Card>
            ))}
        </div>
      </section>

      {/* All Providers */}
      <section>
        <h2 className="text-3xl font-bold text-center mb-4">
          All Supported Providers
        </h2>
        <p className="text-muted-foreground text-center mb-12 max-w-2xl mx-auto">
          Complete list of booking platforms and reservation systems that camply
          monitors for availability.
        </p>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {providers.map((provider) => (
            <Card key={provider.name} className="flex flex-col">
              <CardHeader>
                <CardTitle className="flex items-center justify-between max-sm:flex-wrap max-sm:gap-2">
                  {provider.name}
                  <a
                    href={provider.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-muted-foreground hover:text-foreground transition-colors"
                  >
                    <ExternalLink className="h-4 w-4" />
                  </a>
                </CardTitle>
                <CardDescription>{provider.description}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-1 flex-col">
                <div>
                  <div className="flex flex-wrap gap-1">
                    {provider.coverage.map((area) => (
                      <span
                        key={area}
                        className="bg-secondary text-secondary-foreground px-2 py-1 rounded-md text-xs"
                      >
                        {area}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-auto flex items-end justify-between gap-3 pt-4">
                  {provider.campgroundCount ? (
                    <div className="text-sm">
                      <span className="font-semibold">
                        {provider.campgroundCount.toLocaleString()}+
                      </span>
                      <span className="text-muted-foreground">
                        {" "}
                        campgrounds
                      </span>
                    </div>
                  ) : (
                    <span />
                  )}
                  <ProviderLogo name={provider.name} logo={provider.logo} />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
