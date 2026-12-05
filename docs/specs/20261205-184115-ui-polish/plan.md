# Implementation plan

## Decisions

- Compose the centered homepage from the existing banner, autocomplete, buttons, and brand type. Use small icons for browse shortcuts and plain text for the benefits. Bundle responsive WebP sizes of the Swiftcurrent Lake photograph and record the photographer and license in the frontend architecture docs.
- Put the opening example next to the steps on How It Works. Replace unsupported promises about check frequency and notifications with guidance tied to the instance's settings.
- Reflow the existing Explore map and search results using the current MapLibre component and responsive CSS. Preserve query parameters, filters, map camera, marker selection, and the list-only state.
- Filter dashboard scans before grouping, using the same opening count displayed on scan details. Keep native disclosures, destination grouping, and ScanCard actions.
- Use the existing signed-in navigation and protected routes for Admin. Put links to overdue scans and access requests immediately below Admin navigation.

## Constitution check

Frontend presentation and existing typed application data cover the requirements. Tests exercise the actual route components and existing integrations. Task handles the frontend suite, lint, and build.
