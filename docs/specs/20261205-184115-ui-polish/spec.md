# Camply UI polish

**Feature branch**: `polish-site-mockups`
**Created**: 2026-12-05

## Public homepage

- Preserve the existing headline and introductory paragraph verbatim. Use the same tent gold for the “Sold-Out” text, page-title emphasis, and filled actions. Use readable text and gold decoration for links on light surfaces.
- Give campground search a visible submit action near the top of the homepage on desktop and mobile. Keep autocomplete and keyboard navigation.
- Center the hero over the high-resolution Swiftcurrent Lake photograph with attribution in the frontend architecture docs. Put shortcuts with small icons for national parks, state parks, and all campgrounds below the search. Explain scan preferences, booking, and open-source access in Why Choose camply? and end with a link to campground search.
- Keep How It Works and My Scans in the header. Label the footer’s GitHub link “Built in Public.”
- Replace repetitive marketing copy with direct descriptions of what Camply does and where users can act.
- State that Camply will stay free and never offer a paid tier for extra features or priority alerts.

## Explore

- Put the existing live map and matching results side by side on wide screens, with the map above the list on narrow screens.
- Keep search, filters, details, and monitoring available with the map expanded or hidden. Show only the map locations that the existing data and coordinate rules support.
- Hide the unmapped-place notice and the result count while the map area filter is active.

## How It Works

- Present the full steps for choosing a destination, configuring a scan, setting up notifications, and booking through a provider on one page.
- Include a Common Questions section on check frequency, booking, and campground coverage. Center the introduction on the Providers page.
- Show a Many Glacier Campground example scan card alongside the guide. Open it directly into the same detail, calendar, cards, and availability grid used in My Scans. Identify the scan and openings as examples. Visitors can inspect the data without signing in or making requests for personal scans.
- Show View on provider on the example cards and the selected grid stay. Open a dialog explaining the handoff, with a link to the real campground listing and no sample dates applied.
- Keep Ethos and FAQ on separate pages available in all builds. Link to Ethos from the desktop and mobile menus and to FAQ from the footer. Start with answers collapsed and allow readers to expand or collapse them individually or all at once.
- End FAQ, How It Works, Contact, Providers, and Contribute after their main content. Use shared navigation and links within the content for related pages.
- Center two rows of three footer links on phones and one row on desktop. Put Terms of Service and Privacy Policy last on both layouts. Use small icons for FAQ, Docs, Contact, and Built in Public. Keep the links at least 44 pixels tall.
- Increase the desktop navigation label size and spacing. Use one accent-colored word in the main page titles.
- Use the Ethos page copy from PR #412 and revise the booking section to explain how fast campgrounds fill and how reservation timing affects campers. [PR #412](https://github.com/juftin/camply-web/pull/412)

## Contact and documentation

- Preserve the Contact form and contact options. Simplify the copy and leave form delivery for separate work.
- Use the app’s color tokens and bundled fonts for the light and dark documentation themes.

## My Scans and Admin

- Surface campsite openings in the grouped scan list and let campers filter to matching scans. Keep scan creation, details, settings, and scan management available.
- Keep Admin adjacent to My Scans for authorized users. Put actionable checks and access requests near the top of the existing Admin Overview.

## Acceptance checks

1. Submit a typed search from the homepage, select an autocomplete result, and open Explore directly.
2. Search, filter, pan, and hide the map while results and existing camera behavior stay consistent.
3. Filter a mixed group of scans to openings and clear the filter to restore the full list.
4. Sign in as a camper and an administrator to verify Admin visibility, route access, and links to work that needs attention.
5. Open the Many Glacier example while signed out. Open View on provider from a card and a selected grid stay. Check the dialog links to the Many Glacier campground listing and that the example has no scan management actions.
6. Open Ethos from the desktop and mobile menus and FAQ from the footer. Check their separate routes in both build settings.
7. Build the docs and verify that the app and embedded docs bundle the shared palette and font faces.
