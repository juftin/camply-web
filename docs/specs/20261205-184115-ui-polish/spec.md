# Camply UI polish

**Feature branch**: `polish-camply-ui`
**Created**: 2026-12-05

## Public homepage

- Preserve the existing headline and introductory paragraph verbatim and highlight “Sold-Out.”
- Give campground search a visible submit action near the top of the homepage on desktop and mobile. Keep autocomplete and keyboard navigation.
- Center the hero over a high-resolution Yosemite photograph with attribution in the frontend architecture docs. Put shortcuts with small icons for national parks, state parks, and all campgrounds below the search. Explain scan preferences, booking, and open-source access in Why Choose camply? and end with a link to campground search.
- Keep How It Works and My Scans in the header. Put setup instructions and the explicitly labeled example opening alert on How It Works.
- Replace repetitive marketing copy with direct descriptions of what Camply does and where users can act.

## Explore

- Put the existing live map and matching results side by side on wide screens, with the map above the list on narrow screens.
- Keep search, filters, details, and monitoring available with the map expanded or hidden. Show only the map locations that the existing data and coordinate rules support.

## My Scans and Admin

- Surface campsite openings in the grouped scan list and let campers filter to matching scans. Keep scan creation, details, settings, and scan management available.
- Keep Admin adjacent to My Scans for authorized users. Put actionable checks and access requests near the top of the existing Admin Overview.

## Acceptance checks

1. Submit a typed search from the homepage, select an autocomplete result, and open Explore directly.
2. Search, filter, pan, and hide the map while results and existing camera behavior stay consistent.
3. Filter a mixed group of scans to openings and clear the filter to restore the full list.
4. Sign in as a camper and an administrator to verify Admin visibility, route access, and links to work that needs attention.
