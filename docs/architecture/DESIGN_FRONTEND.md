# Frontend Architecture

The web client lives in `src/frontend/` and uses React 18, TypeScript, Vite 8, Tailwind CSS, Shadcn/UI primitives, TanStack Query, React Hook Form + Zod, and MapLibre GL JS.

## Key application journeys

- **Homepage (`/`):** Centers campground search above shortcuts for national parks, state parks, and all campgrounds. The sections below explain scan preferences, booking, and open-source access, then link to campground search. The hero uses [Christopher Michel’s 5,948 × 3,965 Swiftcurrent Lake, Glacier National Park photograph](https://commons.wikimedia.org/wiki/File:Swiftcurrent_Lake_Glacier_National_Park.jpg) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0), resized and converted to responsive WebP files up to 3,840 pixels wide (those derived WebP files remain licensed under CC BY-SA 4.0).
- **How It Works (`/how-it-works`):** Explains how to find a destination, save a scan, set up alerts, and book through the provider. The public Many Glacier example reuses the My Scans card and scan detail, including the availability calendar, site cards, and grid. The sample results open a dialog that explains the booking handoff and links to the real campground listing. The example has no scan management actions.
- **FAQ (`/faq`) and Ethos (`/ethos`):** The footer links to FAQ, where readers can expand individual answers or all answers at once. The desktop and mobile menus link to Ethos, which explains the reservation problem and the project’s commitments.
- **Explore (`/search`):** Pairs an interactive MapLibre map with paginated results on wide screens and stacks the map above the list on narrower screens. Filters cover amenities, ADA accessibility, and minimum RV length. Panning or zooming debounces viewport bounds (`west`, `south`, `east`, `north`, `zoom`) to filter results. The `Show map` / `Hide map` toggle preserves the camera. Initial unfiltered visits center roughly via `ipapi.co` (coordinates cached in memory, 2.5s timeout) without prompting for browser location.
- **Destination details:** Campground and recreation-area pages display cached photos in an Embla carousel, an overview map, and "Know before you go" practical details without triggering live upstream enrichment requests.
- **Dashboard & scan management (`/dashboard`, `/dashboard/scans/:scanId`):** Groups scans by destination, supports creation/editing (`ScanForm`) with campground or recreation-area coverage (`all` vs. `selected`), site preferences (type, electric, ADA accessibility, minimum RV length `1–200` ft), `Weekends` / individual-night selectors, and presents matching openings in `FoundCampsites` via an interactive availability calendar paired with deduplicated campsite cards (10 sites per page, vehicle-length and equipment badges, inline stay-chip expansion) plus a Sites × Dates availability grid view with inline stay inspection and a consolidated scan detail header with structured recreation-area coverage (`CoverageSummary`).
- **Notification onboarding & configuration (`/onboarding/notifications`, `/notifications`):** Guides newly created eligible accounts once through alert channel selection, setup, optional test delivery, and skip persistence (after any forced password change or invite gate). Houses the standalone `NotificationSettings` component on `/notifications` with an accessible three-channel selector (`web_push`, `ntfy`, `pushover`), single-step browser/phone push activation, and immediate readiness updates. A slim per-account session-dismissible `NotificationBanner` in `Layout` and an indicator dot on the header Notifications button remind eligible unconfigured users across user-facing pages.
- **Profile, invitations & account deletion (`/profile`, `/invite-only`):** Shows a compact Notifications status summary linking to `/notifications` (redirecting legacy `/profile#notifications` links), manages active sessions, and provides permanent self-service account deletion (`DeleteAccountSection`) with mode-aware Auth0 identity disclosures, local push/cache cleanup, and a one-time confirmation banner in `Layout`. Uninvited users on invite-only instances also get a direct Profile link on `/invite-only`.
- **Contact and conversations (`/contact`, `/profile/messages`, `/admin/messages`)** lets eligible users start a private conversation from Contact and reply from **My messages** in Profile. Administrators can start conversations with selected users and reply from the **Messages** tab. Each inbox supports search, sorting, and filtering by who started the conversation.
- **Admin (`/admin/*`):** Uses the shared application header above a full-width `<AdminShell>` with a collapsible grouped sidebar (Monitor / Manage / Governance) and live attention badges on desktop. Below 1024 px, an Admin button in the shared header opens the focus-trapped admin drawer. Separates live **System Pulse** (`/admin`) and focused **Live Operations** (`/admin/operations`, redirecting legacy `?tab=` links) from the dedicated **Metrics & Trends** workspace (`/admin/metrics`) featuring headline `<AdminKpiStrip>` cards, tiered `<AdminChartCard>` plots with theme-aware tooltips, external high-cardinality legends, synchronized cross-chart hover, per-chart Focus modal and accessible Table toggle, collapsible `<AdminSecondaryDiagnostics>` with anomaly badges, and a multi-provider `<AdminProviderHealthTable>`. Standardizes Users, Invitations, Scans, and Audit Log filtering via `<AdminFilterBar>` with DB-resolved provider names everywhere, supports administrator-initiated permanent user deletion from `/admin/users/:userId`, and renders `"Account deleted"` and `"Deleted administrator"` on historical audit log entries.

## Key source layout

| Path                                   | Responsibility                                                                                  |
| -------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `src/frontend/main.tsx`, `App.tsx`     | Root providers (`QueryClientProvider`, `AuthProvider`, `ThemeProvider`) and React Router routes |
| `src/frontend/lib/api/`                | Axios API client, helpers, and OpenAPI-generated TypeScript schema (`task api:generate`)        |
| `src/frontend/hooks/`                  | `useAuth`, `useScans`, `useSearch`, `useProviders`, and admin query hooks                       |
| `src/frontend/components/ScanForm.tsx` | Scan creation/editing dialog with Zod validation and weekday/coverage/equipment pickers         |
| `src/frontend/components/Map*.tsx`     | MapLibre GL JS integration and viewport-driven explore markers                                  |
| `src/frontend/public/branding/`        | Light and dark SVGs of the Camply tent and evergreens (`CamplyLogo`)                            |

## Theme

Campfire Tent is the default theme for the app and docs. Both import the light and dark color tokens from `src/frontend/theme.css` and the bundled Bitter and Source Sans 3 fonts. The app defines Explore map pin styles in `src/frontend/index.css`. The font licenses ship with the frontend assets in `public/fonts/`.

## Build and docs bundling

Production frontend builds (`vite build`) compile VitePress docs under `docs/` and copy them into `dist/docs/` alongside the SPA bundle. In Python distributions, the Hatchling build hook embeds `build/frontend/` into `camply/server/static/` without staging generated files into Git-tracked source.

Public map basemap settings default to OpenFreeMap vector styles (`VITE_MAP_STYLE_URL`) with backwards-compatible custom raster tile overrides (`VITE_MAP_TILE_URL`, `VITE_MAP_ATTRIBUTION_*`, `VITE_MAP_MAX_NATIVE_ZOOM`); all are build-time environment variables documented in [Environment Variables](../operations/CONFIGURATION.md).

## Responsive layout

The sticky header switches from a Radix `Sheet` navigation drawer below 768 px to inline navigation at 768 px. The drawer traps focus, restores it to the menu button, and closes on navigation, Escape, or a backdrop click.

Multi-field dialogs bound their height to the dynamic viewport. `DialogBody` scrolls between the header and actions. Date and campground pickers expand in the form flow on phones so their controls remain reachable inside that scroll area. The date picker limits its width to the available space, and form inputs and native selectors use at least 16 px type on phones to avoid Safari focus zoom.

Admin Users, Invitations, Scans, and Audit Log render stacked cards with 44 px touch targets below 768 px and full-width tables at wider widths. Operational, trend, and detail tables scroll inside their own containers. The Playwright snapshot runner checks document width for mobile capture states and sweeps production routes at 375, 390, and 768 px.
