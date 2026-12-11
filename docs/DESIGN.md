---
name: camply
description: The Trailhead Field Guide — warm parchment surfaces, slab-serif signage, and campfire-amber waypoints for campsite discovery and cancellation monitoring.
colors:
  campfire-amber: "#e98f23"
  charred-wood: "#221a13"
  parchment-canvas: "hsl(38 42% 96%)"
  ivory-paper: "hsl(40 60% 99%)"
  pine-ink: "hsl(188 38% 12%)"
  bark-muted: "hsl(30 12% 42%)"
  warm-sand: "hsl(37 26% 90%)"
  soft-linen: "hsl(37 24% 91%)"
  glacier-mist: "hsl(186 24% 90%)"
  lake-teal: "hsl(188 55% 18%)"
  stone-border: "hsl(35 22% 84%)"
  ember-red: "hsl(4 72% 46%)"
  ember-red-ink: "hsl(40 50% 98%)"
  hearth-charcoal: "hsl(28 16% 9%)"
  slate-bark: "hsl(28 14% 12%)"
  twilight-cream: "hsl(38 28% 93%)"
  map-area-teal: "#003d47"
  map-cluster-umber: "#3d342b"
  chart-amber: "#c86d10"
  chart-teal: "#0f6e78"
  chart-pine: "#2a7b4f"
  chart-success: "#1f7a49"
typography:
  display:
    fontFamily: "Bitter, Georgia, serif"
    fontSize: "clamp(2.125rem, 5.6vw, 4.125rem)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Bitter, Georgia, serif"
    fontSize: "1.875rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Bitter, Georgia, serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Source Sans 3, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0em"
  label:
    fontFamily: "Source Sans 3, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.33
    letterSpacing: "0.04em"
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  full: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  2xl: "48px"
components:
  button-primary:
    backgroundColor: "{colors.campfire-amber}"
    textColor: "{colors.charred-wood}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  button-outline:
    backgroundColor: "{colors.parchment-canvas}"
    textColor: "{colors.pine-ink}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  button-secondary:
    backgroundColor: "{colors.warm-sand}"
    textColor: "{colors.pine-ink}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  button-destructive:
    backgroundColor: "{colors.ember-red}"
    textColor: "{colors.ember-red-ink}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  card:
    backgroundColor: "{colors.ivory-paper}"
    textColor: "{colors.pine-ink}"
    rounded: "{rounded.lg}"
    padding: "24px"
  input:
    backgroundColor: "{colors.parchment-canvas}"
    textColor: "{colors.pine-ink}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
    height: "40px"
  badge-brand:
    backgroundColor: "{colors.campfire-amber}"
    textColor: "{colors.charred-wood}"
    rounded: "{rounded.full}"
    padding: "2px 10px"
  badge-secondary:
    backgroundColor: "{colors.warm-sand}"
    textColor: "{colors.pine-ink}"
    rounded: "{rounded.full}"
    padding: "2px 10px"
---

# Design System: camply

## Overview

**Creative North Star: "The Trailhead Field Guide"**

`camply` is built on the **Campfire Tent** theme: a grounded, utilitarian, warm, and unhurried interface modeled after printed public-lands trail guides and wooden park signage. Warm parchment canvases hold crisp ivory cards bordered by 1px stone rules, slab-serif headings anchor every destination and page with sturdy authority, and lantern-bright Campfire Amber calls out the single primary action or active waypoint on screen without shouting.

The system serves both everyday campers checking cancellation alerts on a phone and self-hosters administering their own instance at a desk. Light mode feels like sunlit topo paper; dark mode shifts to deep Hearth Charcoal where amber glows like a tent lantern at dusk. Across both themes, `camply` rejects glossy SaaS gradients, neon startup hype, cluttered travel-aggregator chrome, and dark-pattern urgency badges.

**Key Characteristics:**

- Warm parchment-and-ivory paper hierarchy anchored by deep pine-teal ink instead of cold white and generic gray.
- Bundled Bitter slab-serif headings paired with Source Sans 3 body copy, accented by two-tone page titles that highlight one key phrase in Campfire Amber.
- High-contrast dark wood ink on Campfire Amber primary actions so buttons remain legible outdoors and across both themes.
- Layered bordered paper surfaces with minimal resting shadow, reserving deeper elevation strictly for hover feedback, map markers, and modal overlays.
- Consistent 44px mobile touch targets and 16px phone inputs so search, scan creation, and booking handoffs stay effortless on small screens.

## Colors

The palette balances sunlit paper neutrals and deep pine ink against a single warm campfire-amber signal, supported by cool glacier-teal accents and functional map and chart tones.

### Primary

- **Campfire Amber** (`campfire-amber`): Primary brand fill for primary buttons, active switches, active admin navigation pills, campground map pins, underline tab indicators, link underlines, and single-phrase accents inside display and page headings.
- **Charred Wood** (`charred-wood`): Foreground ink placed on Campfire Amber fills (primary buttons, brand badges, campground map pins, checked switch thumbs) to guarantee strong contrast without using white text on amber.

### Secondary

- **Glacier Mist** (`glacier-mist`): Soft cool-teal tint for hover fills on outline and ghost controls, interactive highlights, and secondary callout surfaces (shifts to deep muted teal `hsl(184 26% 20%)` in dark mode).
- **Lake Teal** (`lake-teal`): Deep pine-lake ink paired with Glacier Mist fills (shifts to soft aqua `hsl(176 42% 76%)` in dark mode).
- **Map Area Teal** (`map-area-teal`) and **Map Cluster Umber** (`map-cluster-umber`): Dedicated marker fills distinguishing recreation-area pins and clustered result counts from amber campground pins on Explore maps.

### Tertiary

- **Ember Red** (`ember-red`) with **Ember Red Ink** (`ember-red-ink`): Destructive actions (delete scan, revoke access) and error states.
- **Data & Status Tones** (`chart-amber`, `chart-teal`, `chart-pine`, `chart-success`): Eight-color chart sequence (`--chart-1` through `--chart-8`, with lighter high-legibility dark-mode variants) and status semantics for admin trends, open-night calendar highlights, and "Monitoring" / "with openings" badges.

### Neutral

- **Parchment Canvas** (`parchment-canvas`): Default light-mode page background and input fill; replaced by **Hearth Charcoal** (`hearth-charcoal`) in dark mode.
- **Ivory Paper** (`ivory-paper`): Elevated card, popover, and map-tooltip surface; replaced by **Slate Bark** (`slate-bark`) in dark mode.
- **Pine Ink** (`pine-ink`): Primary text, headings, and light-mode focus rings (`--primary-ink`); replaced by **Twilight Cream** (`twilight-cream`) in dark mode while `--primary-ink` shifts to Campfire Amber.
- **Bark Muted** (`bark-muted`): Secondary descriptions, metadata, timestamps, and inactive navigation links.
- **Warm Sand** (`warm-sand`) and **Soft Linen** (`soft-linen`): Secondary buttons, equipment/stay pills, muted banners, and map loading backdrops.
- **Stone Border** (`stone-border`): 1px structural borders, dividers, and input strokes (shifts to warm dark umber `hsl(28 12% 22%)` in dark mode).

### Named Rules

- **The Dark-Ink-On-Amber Rule.** Never place white text on Campfire Amber (`#e98f23`). Every amber fill pairs with Charred Wood (`#221a13`).
- **The Adaptive Link Ink Rule.** Body links and focus rings use `--primary-ink` (Pine Ink in light mode, Campfire Amber in dark mode) with an amber underline decoration, so light-mode text never drops contrast by turning raw amber on parchment.
- **The Restrained Amber Rule.** Reserve Campfire Amber for the primary CTA, active state, or one accented phrase per page heading—let parchment, ivory, and pine ink carry 90% of the screen.

## Typography

**Display & Heading Font:** Bitter (bundled variable WOFF2, weights 500–700, fallback Georgia, serif)
**Body & UI Font:** Source Sans 3 (bundled variable WOFF2, weights 400–700, fallback system-ui, sans-serif)

**Character:** Bitter brings the sturdy, carved-wood legibility of national park signage to headings and destination names, while Source Sans 3 keeps dense scan schedules, equipment filters, and admin tables calm, open, and effortless to scan.

### Hierarchy

- **Display** (700, fluid `clamp(2.125rem, 5.6vw, 4.125rem)`, line-height 1.06, tight tracking `-0.025em`): Homepage hero headline over photography.
- **Headline** (700, 30px / `1.875rem` up to 36px on wider screens, line-height 1.2): Top-level page titles ("My Scans", "Discover Campgrounds", "Metrics & Trends") with optional Campfire Amber accent span.
- **Title** (600, 16px–24px, line-height 1.25–1.3): Card titles, campground and site names, section headings, and dialog titles.
- **Body** (400–500, 14px–16px, line-height 1.5): Descriptions, FAQ/ethos prose (constrained to `62ch`–`68ch` measure), form labels, and table cells; numeric counts and metrics use tabular numerals (`tabular-nums`).
- **Label** (600, 12px / `0.75rem`, tracking `0.04em` when uppercase): Filter group headers ("POPULAR STATES", "AMENITIES & FEATURES"), status pills, weekday headers, and compact metadata chips.

### Named Rules

- **The Two-Tone Title Rule.** Primary page headings may highlight a single high-signal word or phrase in Campfire Amber (`Sold-Out`, `Scans`, `Discover`) while keeping the rest of the headline in Pine Ink (or Twilight Cream in dark mode). Never color an entire paragraph or multi-line heading amber.
- **The No-Zoom Input Rule.** Form inputs and native selects stay at least 16px (`1rem`) on phone viewports below 768px to prevent mobile Safari focus zoom.

## Layout

Content lives inside a centered fluid container (`max-width: 1400px` at wide viewports, `32px` horizontal padding on desktop, `16px` on compact screens). Prose-focused pages (Home value props, Ethos, FAQ) constrain width further (`max-w-5xl` / `1024px`, with reading blocks at `62ch`–`68ch`).

- **Sticky top bar:** Full-width translucent parchment bar (`bg-background/95` with backdrop blur) and 1px bottom border; collapses into a Radix navigation drawer (`Sheet`) below `768px` (`md`) and displays inline links from `768px` upward.
- **Explore split view:** Three-column desktop composition pairing a bordered left filter rail, a MapLibre GL JS canvas (`min-height: 240px`), and a right-hand stacked destination list; collapses cleanly to a stacked layout with an optional map toggle on narrower screens.
- **Scan detail split view:** Top summary card followed by a two-column availability workspace pairing the interactive monthly calendar on the left with paginated campsite cards (or a horizontally scrollable Sites × Dates grid) on the right.
- **Admin workspace:** Left sidebar navigation (`Monitor`, `Manage`, `Governance`) with a main content canvas holding KPI strips, tabbed trend panels, and responsive tables that convert to stacked cards below `768px`.
- **Spacing rhythm:** 4px base grid—tight `8px` gaps inside chip clusters and form rows, `16px` between sibling controls, `24px` card padding and section gutters, and `32px`–`48px` vertical cadence between major page bands.

## Elevation & Depth

`camply` uses **layered bordered paper first**: depth comes primarily from warm tonal separation (`parchment-canvas` behind `ivory-paper` in light mode; `hearth-charcoal` behind `slate-bark` in dark mode) reinforced by crisp 1px `stone-border` hairlines. Resting cards carry only a whisper-light ambient shadow (`shadow-sm`), while nested cards, filter rails, and tables stay completely flat. True elevation is reserved for interactive state changes and floating layers.

### Shadow Vocabulary

- **Resting Card (`shadow-sm`)** (`box-shadow: 0 1px 2px 0 rgb(0 0 0 / 0.05)`): Subtle grounding on top-level cards over parchment.
- **Interactive Hover (`shadow-md`)** (`box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)`): Gentle lift when hovering clickable scan cards.
- **Map Pin (`camply-map-pin`)** (`box-shadow: 0 1px 5px rgba(0, 0, 0, 0.4)`): Crisp separation for circular white-ringed pins over terrain and road tiles.
- **Modal & Switch Thumb (`shadow-lg`)** (`box-shadow: 0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)`): Floating dialogs over an 80% black scrim (`bg-black/80`) and tactile switch thumbs.

### Named Rules

- **The Border-Before-Shadow Rule.** Define surface boundaries with a 1px warm border and tonal contrast first; never stack heavy drop shadows on resting cards or nested panels.
- **The Frosted Header Rule.** The sticky header separates from scrolling content via a 1px bottom border and translucent backdrop blur, never a heavy header drop shadow.

## Shapes

The form language is calm, practical, and gently rounded—never sharp brutalist rectangles and never overly bubbly pills for structural containers.

- **Containers & dialogs (`8px` / `0.5rem`):** Cards, modals, map frames, and map tooltips share the base `--radius` corner.
- **Interactive controls (`6px`):** Buttons, text inputs, select boxes, segmented toggles, and filter chips tighten by 2px (`calc(var(--radius) - 2px)`) so nested controls nest visually inside 8px cards.
- **Compact accents (`4px`):** Close buttons and tight inline indicators use `calc(var(--radius) - 4px)`.
- **Pills & markers (`9999px` / `50%`):** Status badges, equipment tags, toggle switches, and circular 34px map pins (with 2px white borders) use full rounding so metadata and map waypoints read immediately apart from clickable cards and inputs.

## Components

Components feel sturdy, legible, and tactile—crisp 6–8px corners, dark-ink-on-amber primary actions, generous 44px mobile touch targets, and zero decorative clutter.

### Buttons

- **Shape:** Gently rounded (`6px` radius).
- **Primary:** Campfire Amber (`campfire-amber`) fill with Charred Wood (`charred-wood`) medium-weight text, `40px` default height (`44px` on large/mobile CTAs), `8px 16px` padding; dims to 90% opacity on hover.
- **Hover / Focus:** `150ms` color transition; 2px `--primary-ink` focus ring offset by 2px from the background.
- **Secondary / Outline / Ghost / Destructive:** Outline uses `parchment-canvas` fill with 1px `stone-border` and shifts to `glacier-mist` + `lake-teal` on hover; Secondary uses `warm-sand`; Ghost is transparent until `glacier-mist` hover; Destructive uses `ember-red` with `ember-red-ink`.

### Chips & Badges

- **Style:** Full pill (`9999px`), `12px` semibold text, `2px 10px` padding.
- **State:** Brand pills use Campfire Amber + Charred Wood; metadata tags (equipment, stay length, nights) use `warm-sand`; availability/monitoring pills use soft mint (`#dcfce7` / `#166534` in light mode, `#14532d` / `#dcfce7` in dark mode); warning/expired states use soft amber-yellow tint.

### Cards / Containers

- **Corner Style:** `8px` (`0.5rem`).
- **Background:** `ivory-paper` (`slate-bark` in dark mode) over `parchment-canvas` (`hearth-charcoal`).
- **Shadow Strategy:** `shadow-sm` at rest; interactive scan cards transition to `hover:shadow-md`, dim to 60% opacity when paused, and show a subtle yellow ring when expired.
- **Border:** 1px `stone-border`.
- **Internal Padding:** `24px` (`p-6`) on primary cards; compact `12px`–`16px` inside dense nested site cards and admin KPI tiles.

### Inputs / Fields

- **Style:** `6px` radius, 1px `stone-border`, `parchment-canvas` fill (search bar uses bright subtle fill over hero photography for clear separation), `44px` height on phones (`16px` text) and `40px` on desktop (`14px` text).
- **Focus:** 2px `--primary-ink` ring with 2px offset.
- **Disabled:** 50% opacity with `not-allowed` cursor.

### Navigation

- **Top Header:** Sticky, translucent `parchment-canvas` with backdrop blur, Camply horizontal SVG wordmark on the left, centered muted links (`Explore`, `Providers`, `How It Works`, `Ethos`, `Contribute`) shifting to `pine-ink` when active/hovered, and theme toggle + `My Scans` + profile actions on the right. Below `768px`, collapses into a focus-trapped slide-over `Sheet` drawer.
- **Dashboard & Admin Navigation:** Dashboard uses flat underline tabs with a 2px Campfire Amber active bar; Admin uses a left sidebar with uppercase group labels and a solid Campfire Amber active pill.
- **Footer:** 1px top border, single centered row of muted links with 14px icons and 44px minimum touch targets.

### Signature Components

- **Interactive Availability Calendar:** 7-column monthly grid paired with deduplicated campsite cards; highlights Friday/Saturday column headers in warm amber, frames open nights in soft mint with stacked day number and open-site count, and lets campers click a night or date range to filter stays inline.
- **Explore Map & Marker System:** MapLibre GL JS canvas with OpenFreeMap vector tiles, 34px circular white-ringed pins color-coded by entity type (Campfire Amber campground, Map Area Teal recreation area, Map Cluster Umber grouped count), and `ivory-paper` bordered hover tooltips.
- **Campsite Stay Cards:** Nested bordered cards pairing site name, warm-sand equipment badges (`RV`, `Electric hookup`, `Accessible`), inline date-range stay chips (`Sun, Nov 15 → Tue, Nov 17 · 2 nights`), and a direct `View on provider` handoff button.

## Do's and Don'ts

### Do:

- **Do** pair Campfire Amber (`#e98f23`) fills with Charred Wood (`#221a13`) text and icons to maintain crisp contrast in both light and dark modes.
- **Do** use Bitter (`500`–`700`) for headings and destination titles and Source Sans 3 (`400`–`700`) for body copy, form controls, and tabular metrics.
- **Do** separate surfaces with `parchment-canvas` vs. `ivory-paper` tonal layering and 1px `stone-border` rules before reaching for shadows.
- **Do** keep mobile interactive targets at `44px` minimum height and phone inputs at `16px` minimum font size.
- **Do** use `--primary-ink` for text links and focus rings so light mode stays deep pine and dark mode shifts cleanly to Campfire Amber.

### Don't:

- **Don't** put white text on Campfire Amber buttons, badges, or map pins.
- **Don't** introduce cold pure-white (`#ffffff`) page backgrounds, generic SaaS blue accents, or glossy multi-stop gradients.
- **Don't** add fake urgency badges, fabricated review scores, or auto-booking CTAs—always frame openings honestly and link out to the booking provider.
- **Don't** stack heavy drop shadows on resting cards, tables, or the sticky header.
- **Don't** color entire paragraphs or full multi-line headings in Campfire Amber; keep amber accents scoped to primary actions, active indicators, and single headline phrases.
