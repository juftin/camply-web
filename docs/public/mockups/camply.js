const tabs = [...document.querySelectorAll("[role=tab]")];
const panels = [...document.querySelectorAll("[role=tabpanel]")];
const atlasForm = document.querySelector("#atlas-search");
const placeButtons = [...document.querySelectorAll("[data-place]")];
const placeSearch = { upper: "Upper Pines Campground", camp4: "Camp 4" };
const placeLabels = { upper: "Upper Pines", camp4: "Camp 4" };
const details = document.querySelector("#scan-list");
const dialog = document.querySelector("#scan-dialog");
const scanForm = document.querySelector("#new-scan");
let selected = "upper";

function show(panel, focus = false) {
  for (const tab of tabs) {
    const active = tab.getAttribute("aria-controls") === panel;
    tab.setAttribute("aria-selected", active);
    tab.tabIndex = active ? 0 : -1;
    if (focus && active) tab.focus();
  }
  for (const section of panels) {
    section.hidden = section.id !== panel;
  }
}

function selectPlace(place) {
  selected = place;
  for (const button of placeButtons) {
    button.setAttribute("aria-pressed", button.dataset.place === place);
  }
  document.querySelector("#place-selection").hidden = !place;
  document.querySelector("#selected-place").textContent = place
    ? "Selected campground: " + placeLabels[place]
    : "";
}

function filterPlaces(search) {
  const query = search.trim().toLowerCase();
  const visible = Object.keys(placeSearch).filter((place) =>
    (placeSearch[place] + " Yosemite Valley National Park")
      .toLowerCase()
      .includes(query),
  );
  for (const button of placeButtons)
    button.hidden = !visible.includes(button.dataset.place);
  document.querySelector("#result-count").textContent = visible.length
    ? visible.length +
      (visible.length === 1 ? " example campground" : " example campgrounds")
    : "No matches in this example. Try “Yosemite”.";
  selectPlace(visible.includes(selected) ? selected : visible[0]);
}

function filterScans(filter) {
  for (const button of document.querySelectorAll("[data-filter]"))
    button.setAttribute("aria-pressed", button.dataset.filter === filter);
  const rows = [...details.querySelectorAll("[data-state]")];
  for (const row of rows)
    row.hidden = filter !== "all" && row.dataset.state !== filter;
  document.querySelector("#scan-empty").hidden = rows.some(
    (row) => !row.hidden,
  );
}

for (const tab of tabs)
  tab.addEventListener("click", () => show(tab.getAttribute("aria-controls")));
document.querySelector(".picker").addEventListener("keydown", (event) => {
  const index = tabs.indexOf(event.target);
  if (index < 0) return;
  const next = {
    ArrowRight: (index + 1) % tabs.length,
    ArrowLeft: (index + tabs.length - 1) % tabs.length,
    Home: 0,
    End: tabs.length - 1,
  }[event.key];
  if (next === undefined) return;
  event.preventDefault();
  show(tabs[next].getAttribute("aria-controls"), true);
});

for (const link of document.querySelectorAll("[data-go]")) {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    if (link.dataset.select) {
      atlasForm.elements.query.value = "Yosemite";
      filterPlaces("Yosemite");
      selectPlace(link.dataset.select);
    }
    if (link.dataset.open) {
      filterScans("all");
      document.getElementById(link.dataset.open).open = true;
    }
    show(link.dataset.go, true);
    if (link.dataset.target)
      document.getElementById(link.dataset.target).scrollIntoView();
  });
}

document.querySelector("#trail-search").addEventListener("submit", (event) => {
  event.preventDefault();
  const query = event.currentTarget.elements.query.value.trim() || "Yosemite";
  atlasForm.elements.query.value = query;
  filterPlaces(query);
  show("atlas", true);
});

atlasForm.addEventListener("submit", (event) => {
  event.preventDefault();
  filterPlaces(atlasForm.elements.query.value);
});
for (const button of placeButtons)
  button.addEventListener("click", () => selectPlace(button.dataset.place));
for (const button of document.querySelectorAll("[data-filter]")) {
  button.addEventListener("click", () => filterScans(button.dataset.filter));
}

for (const button of document.querySelectorAll("[data-new-scan]")) {
  button.addEventListener("click", () => {
    scanForm.elements.campground.value = selected || "upper";
    dialog.showModal();
  });
}
document
  .querySelector("#close-scan")
  .addEventListener("click", () => dialog.close());
scanForm.elements.departure.addEventListener("input", () =>
  scanForm.elements.departure.setCustomValidity(""),
);
scanForm.elements.arrival.addEventListener("input", () =>
  scanForm.elements.departure.setCustomValidity(""),
);
scanForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const form = new FormData(scanForm);
  const arrival = form.get("arrival");
  const departure = form.get("departure");
  if (arrival >= departure) {
    scanForm.elements.departure.setCustomValidity(
      "Choose a check-out date after check-in.",
    );
    scanForm.elements.departure.reportValidity();
    return;
  }
  const place = form.get("campground");
  const formatter = new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
  const dateLabel = formatter.formatRange(
    new Date(arrival),
    new Date(departure),
  );
  document.querySelector("#scan-note").textContent =
    "Scan preview for " +
    placeSearch[place] +
    ", " +
    dateLabel +
    ". Example scans and openings are shown above.";
  dialog.close();
  filterScans("all");
  show("scans", true);
});

const initial = location.hash.slice(1);
if (panels.some((panel) => panel.id === initial)) show(initial);
