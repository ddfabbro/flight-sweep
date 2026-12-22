import { openBrowser, url } from "./browser.js";
import assert from "node:assert/strict";
const browser = await openBrowser();
const page = await browser.newPage({ viewport: { width: 1240, height: 850 } });
page.setDefaultTimeout(8000);
const preview = page.locator(".searchPreview");
const button = (name) => page.getByRole("button", { name, exact: true });
// Measure after the sidebar has followed a resize, and take both boxes in the same frame.
const measure = () =>
  page.evaluate(
    () =>
      new Promise((resolve) =>
        requestAnimationFrame(() =>
          requestAnimationFrame(() => {
            const shown = (selector) =>
              [...document.querySelectorAll(selector)].filter((e) => e.getClientRects().length);
            const [action] = shown("button")
              .filter((b) => b.textContent.trim() === "Search flights")
              .map((b) => b.getBoundingClientRect());
            const [estimate] = shown(".searchPreview .countTrigger").map((e) =>
              e.getBoundingClientRect(),
            );
            resolve({
              gap: estimate.top - action.bottom,
              offset: estimate.left + estimate.width / 2 - action.left - action.width / 2,
              overflow: document.body.scrollWidth > innerWidth,
            });
          }),
        ),
      ),
  );
async function checkPlacement() {
  const { gap, offset, overflow } = await measure();
  const where = `at ${page.viewportSize().width}px: gap ${gap}, offset ${offset}`;
  assert(gap >= 0 && gap <= 6, where);
  assert(Math.abs(offset) < 2, where);
  assert(!overflow, where);
}
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
let live = 0,
  batches = [],
  hits = 5;
await page.route("**/search", (r) => {
  live++;
  return r.abort();
});
await page.route("**/cached?preview=true", async (r) => {
  const batch = r.request().postDataJSON();
  batches.push(batch);
  const n = Math.min(hits, batch.length);
  if (n === 3) await new Promise((resolve) => setTimeout(resolve, 700));
  await r.fulfill({ json: { hits: n, expires: null } });
});
try {
  await page.goto(url);
  await preview.getByRole("button", { name: /Estimated time/ }).waitFor();
  assert.equal(batches.at(-1).length, 15);
  assert.match(await preview.innerText(), /2m/);
  await checkPlacement();
  await page.getByLabel("Toggle dark theme").click();
  await checkPlacement();
  for (const width of [320, 375, 768, 1024, 1130, 1200, 1240]) {
    await page.setViewportSize({ width, height: 850 });
    await checkPlacement();
  }
  const breakdown = page.locator(".countTip");
  const counts = () =>
    breakdown
      .locator("div")
      .evaluateAll((rows) => rows.map((row) => Number(row.innerText.match(/[0-9]+/)[0])));
  assert(await breakdown.isHidden());
  await preview.getByRole("button", { name: /Estimated time/ }).hover();
  await breakdown.waitFor();
  assert.deepEqual(await counts(), [28, 13, 0, 0, 15, 1, 15, 5, 10]);
  await page.keyboard.press("Escape");
  assert(await breakdown.isHidden());
  await button("Min trip length filter").click();
  const slider = page.getByRole("slider");
  hits = 3;
  await slider.press("ArrowRight");
  await page.waitForRequest("**/cached?preview=true");
  hits = 100;
  await slider.press("ArrowRight");
  await slider.press("Enter");
  await preview.getByText(/All cached/).waitFor();
  await page.waitForTimeout(750);
  assert.match(await preview.innerText(), /All cached/);
  await checkPlacement();
  await button("All cached").focus();
  await breakdown.waitFor();
  await page.keyboard.press("Escape");
  await button("Search settings").click();
  await page.getByLabel("Force refresh").check();
  // The route counts below are for separate airport routes.
  await page.getByLabel(/^Search airports together/).uncheck();
  await button("Save settings").click();
  assert.match(await breakdown.textContent(), /Cache bypassed/);
  hits = 0;
  await button("Turn off").click();
  await preview.getByRole("button", { name: /Estimated time/ }).waitFor();
  await button("Trip type").click();
  assert.equal(await page.getByRole("option", { name: "One way" }).count(), 0);
  assert.ok(await page.getByRole("option", { name: /Multi-city/ }).isDisabled());
  await page.keyboard.press("Escape");
  assert(batches.at(-1).every((x) => x.inbound));
  await page.getByLabel("From", { exact: true }).fill("HND");
  await page.getByLabel("From", { exact: true }).press("Enter");
  await page.waitForFunction(() => document.querySelector(".countTip").textContent.includes("12"));
  assert.doesNotMatch(await preview.innerText(), /date combinations/);
  await page.setViewportSize({ width: 375, height: 800 });
  await checkPlacement();
  assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await preview.locator(".countTrigger").click();
  await breakdown.waitFor();
  await breakdown.getByText("To check", { exact: false }).first().waitFor();
  assert.deepEqual(await counts(), [28, 22, 0, 0, 6, 2, 12, 0, 12]);
  assert.equal(live, 0);
  assert.deepEqual(errors, []);
  console.log("Preview checked including cache, rapid edits, force refresh and multiple routes");
} finally {
  await browser.close();
}
