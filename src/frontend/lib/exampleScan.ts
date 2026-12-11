import type { ScanDetailResponse } from "@/lib/structs";

export const EXAMPLE_SCAN_PATH = "/how-it-works/example";
export const EXAMPLE_PROVIDER_URL =
  "https://www.recreation.gov/camping/campgrounds/251869";

const destination = {
  provider_id: 1,
  campground_id: "example-many-glacier",
  campground_name: "Many Glacier Campground",
};

export const exampleScan: ScanDetailResponse = {
  ...destination,
  id: "example-many-glacier",
  destination_type: "campground",
  recreation_area_name: "Glacier National Park",
  start_date: "2027-08-13",
  end_date: "2027-08-20",
  status: "active",
  is_active: true,
  min_stay_length: 2,
  preferred_types: [],
  require_electric: false,
  last_checked_at: null,
  found_count: 3,
  created_at: "2027-07-01T00:00:00Z",
  results: [
    {
      ...destination,
      campsite_id: "012",
      campsite_name: "Site 012",
      campsite_type: "Tent",
      available_dates: ["2027-08-13", "2027-08-14", "2027-08-17", "2027-08-18"],
    },
    {
      ...destination,
      campsite_id: "024",
      campsite_name: "Site 024",
      campsite_type: "Standard",
      max_vehicle_length: 25,
      available_dates: ["2027-08-14", "2027-08-15", "2027-08-16"],
    },
    {
      ...destination,
      campsite_id: "037",
      campsite_name: "Site 037",
      campsite_type: "Standard",
      is_accessible: true,
      available_dates: ["2027-08-16", "2027-08-17"],
    },
  ],
};
