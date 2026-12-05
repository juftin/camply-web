---
aside: false
search: false
---

<script setup>
import { withBase } from "vitepress";
</script>

# Design Mockups

The current homepage repeats the logo above the search field and uses four equally weighted feature cards to explain what Camply does. These mockups bring search closer to the top and show what happens when Camply finds an opening.

- [Trailhead](../mockups/camply.html#trail) pairs a Yosemite photograph with a direct campground search and a sample opening alert.
- [Park Atlas](../mockups/camply.html#atlas) opens on a campground map. Select a pin or a result to preview setting an alert.
- [My Scans](../mockups/camply.html#scans) puts dates and opening status in the scan list. Expand a row for site details or filter to scans with openings.

The campground list, alerts, and scan results use sample data. Photo and map credits appear in the mockups.

<iframe
  :src="withBase('/mockups/camply.html')"
  title="Interactive Camply design mockups"
  loading="lazy"
  width="100%"
  height="850"
  class="mockups"
></iframe>

<style scoped>
.mockups {
  display: block;
  margin-block: 24px;
  border: 0;
  color-scheme: light;
}
</style>
