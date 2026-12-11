# Implementation plan

## Decisions

- Compose the centered homepage from the existing banner, autocomplete, buttons, and brand type. Use small icons for browse shortcuts and plain text for the benefits. Bundle responsive WebP sizes of the Swiftcurrent Lake photograph and record the photographer and license in the frontend architecture docs.
- Put the example scan next to the expanded steps on How It Works. Explain check frequency and notifications in terms of the instance’s settings. Reuse the real scan card and extract the scan detail presentation so the public example can provide a typed fixture without mounting live queries or management controls.
- Present the collapsible FAQ and Ethos on separate routes in all builds. Put FAQ in the centered footer and keep Contribute under the community setting.
- Use the logo’s tent gold for the homepage accent and filled controls. Share app colors and fonts with the docs. Rename the footer’s GitHub link to “Built in Public.”
- Reflow the existing Explore map and search results using the current MapLibre component and responsive CSS. Preserve query parameters, filters, map camera, marker selection, and the list-only state.
- Filter dashboard scans before grouping, using the same opening count displayed on scan details. Keep native disclosures, destination grouping, and ScanCard actions.
- Use the existing signed-in navigation and protected routes for Admin. Put links to overdue scans and access requests immediately below Admin navigation.
- Keep the Contact form and direct contact options. Remove secondary link blocks from public pages where site navigation or links in the content cover the same routes.

## Constitution check

Frontend presentation and existing typed application data cover the requirements. Tests exercise the actual route components and existing integrations. Task handles the frontend suite, lint, and build.
