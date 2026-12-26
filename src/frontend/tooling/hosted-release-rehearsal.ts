/** Exercise a fixed Chromium instance against two packaged Camply fixture releases. */
import { readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";

const origin = process.env.CAMPLY_REHEARSAL_ORIGIN!;
const directory = process.env.CAMPLY_REHEARSAL_DIR!;
const endpoint = (path: string) => new URL(path, origin).href;
const browser = await chromium.launch();
try {
  const context = await browser.newContext({
    ignoreHTTPSErrors: true,
    serviceWorkers: "block",
    viewport: { width: 390, height: 844 },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(8_000);
  const marker = page.locator("#rehearsal-release");

  async function promote(release: "a" | "b") {
    const next = join(directory, "active-next");
    await writeFile(next, release);
    await rename(next, join(directory, "active"));
    execFileSync("node", ["scripts/verify-hosted-release.mjs"], {
      env: {
        ...process.env,
        CAMPLY_CANDIDATE_URL: origin,
        CAMPLY_EXPECTED_REVISION: (release === "a" ? "1" : "2").repeat(40),
      },
    });
  }

  async function assertRelease(release: "a" | "b") {
    await expect(marker).toHaveText(`Fixture release ${release.toUpperCase()}`);
    const me = await page.request.get(endpoint("api/me"));
    expect(me.ok()).toBeTruthy();
    const search = await page.request.get(
      endpoint("api/search?query=Synthetic"),
    );
    expect(await search.text()).toContain("Synthetic Pines");
    expect(
      (await page.request.get(endpoint("api/campground/1/synthetic-cg"))).ok(),
    ).toBe(true);
  }

  const futureDate = (offset: number) =>
    new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);

  async function createScan() {
    const csrf = (await context.cookies()).find(
      ({ name }) => name === "camply_csrf",
    );
    expect(csrf).toBeTruthy();
    const response = await page.request.post(endpoint("api/scans"), {
      headers: { "X-CSRF-Token": csrf!.value },
      data: {
        provider_id: 1,
        campground_id: "synthetic-cg",
        start_date: futureDate(10),
        end_date: futureDate(14),
      },
    });
    expect(response.ok(), await response.text()).toBeTruthy();
    return (await response.json()).id as string;
  }

  async function scan(id: string) {
    const response = await page.request.get(endpoint(`api/scans/${id}`));
    expect(response.ok()).toBeTruthy();
    return response.json();
  }

  await promote("a");
  await page.goto(endpoint("auth"));
  await page.getByLabel("Username").fill("synthetic-admin");
  await page.getByLabel("Password", { exact: true }).fill("synthetic-password");
  await page
    .locator("form")
    .getByRole("button", { name: "Sign In", exact: true })
    .click();
  await expect(page).not.toHaveURL(/\/auth/);
  await page.getByRole("button", { name: "Skip for now" }).click();
  await assertRelease("a");
  const id = await createScan();
  await page.goto(endpoint("dashboard"));
  await expect(page.getByText("Synthetic Pines").first()).toBeVisible();

  await promote("b");
  await expect(marker).toHaveText("Fixture release A");
  const previousResource = await page.request.get(endpoint("api/rehearsal/a"));
  expect(previousResource.status()).toBe(404);
  const version = (await scan(id)).row_version as number;
  const scanUrl = endpoint(`api/scans/${id}`);
  let writes = 0;
  await page.route(scanUrl, async (route) => {
    if (route.request().method() !== "PATCH") return route.continue();
    writes += 1;
    const response = await route.fetch();
    expect(response.ok(), await response.text()).toBeTruthy();
    await route.abort("internetdisconnected");
  });
  await page.locator("summary").filter({ hasText: "Synthetic Pines" }).click();
  await page.locator(`#active-${id}`).click();
  await expect(
    page.getByText("We couldn't confirm the scan change.", { exact: false }),
  ).toBeVisible();
  const stale = await readFile(join(directory, "a/index.html"), "utf8");
  const staleUrl = endpoint("dashboard");
  // A new tab with a stale entry exercises the missing asset without reusing A's cached JS.
  const stalePage = await context.newPage();
  await stalePage.route(
    staleUrl,
    (route) => route.fulfill({ contentType: "text/html", body: stale }),
    { times: 1 },
  );
  await stalePage.goto(staleUrl);
  await expect(
    stalePage.getByRole("button", { name: "Reload Camply" }),
  ).toBeVisible();
  await stalePage.getByRole("button", { name: "Reload Camply" }).click();
  await expect(stalePage.locator("#rehearsal-release")).toHaveText(
    "Fixture release B",
  );
  await stalePage.close();

  await page.reload();
  await assertRelease("b");
  await expect(page.getByText("Synthetic Pines").first()).toBeVisible();
  await page.reload();
  await assertRelease("b");
  expect((await scan(id)).is_active).toBe(false);
  expect((await scan(id)).row_version).toBe(version + 1);
  expect(writes).toBe(1);

  await promote("a");
  await page.reload();
  await assertRelease("a");
  expect((await scan(id)).is_active).toBe(false);
  await page.locator("summary").filter({ hasText: "Synthetic Pines" }).click();
  await page.getByRole("button", { name: "Delete scan", exact: true }).click();
  await page
    .getByRole("dialog", { name: "Delete Scan" })
    .getByRole("button", { name: /delete/i })
    .click();
  await expect(page.getByText("Synthetic Pines")).toHaveCount(0);
  expect((await page.request.get(scanUrl)).status()).toBe(404);
  console.log(
    "PASS: fixed Chromium, HTTPS /camp/trips/, A → B → A; password sign-in, search, scan CRUD, stale-entry recovery, and one committed write with a dropped response.",
  );
} finally {
  await browser.close();
}
