import { openBrowser, url } from "./browser.js";
import assert from "node:assert/strict";
const browser = await openBrowser();
const p = await browser.newPage({ viewport: { width: 1240, height: 840 } });
p.setDefaultTimeout(8000);
p.on("pageerror", (e) => console.log(e.message));
const click = (s) => p.getByText(s, { exact: true }).first().click();
const label = (s) => p.getByLabel(s, { exact: true }).first();
async function checkDetailsColor() {
  const colors = await p
    .locator(".inlineStatus b, .inlineStatus .more")
    .evaluateAll((els) => els.map((el) => getComputedStyle(el).color));
  assert.equal(colors.length, 2);
  assert.equal(colors[0], colors[1]);
}
try {
  await p.goto(url, { waitUntil: "networkidle" });
  for (const name of ["Search dates", "Min trip length filter", "PTO limit filter"]) {
    await label(name).hover();
    await p.locator(".speedTip:popover-open").waitFor();
    await p.keyboard.press("Escape");
    assert.equal(await p.locator(".speedTip:popover-open").count(), 0);
  }
  // NAY and CXO share a city name with these metros and sort ahead of their airports.
  for (const [city, codes] of [
    ["Beijing", "PEK · PKX"],
    ["Houston", "HOU · IAH"],
  ]) {
    await label("From").fill(city);
    const first = p.getByRole("option").first();
    assert.match(await first.innerText(), /All airports/, city);
    assert.ok((await first.innerText()).includes(codes), city);
  }
  await label("From").fill("Tokyo");
  await p
    .getByRole("option", { name: /All airports/ })
    .first()
    .click();
  for (const name of ["Min trip length", "Duration", "PTO limit"]) {
    await label(name + " filter").click();
    const slider = p.locator(".sliderPop input");
    await slider.press("Home");
    await slider.press("ArrowRight");
    await slider.press("ArrowRight");
    assert.equal(await slider.evaluate((el) => getComputedStyle(el).padding), "0px");
    await click("Reset");
    await click("Done");
  }
  await label("Min trip length filter").click();
  await label("Minimum trip length in days").press("ArrowRight");
  await click("Reset");
  await click("Done");
  await label("Duration filter").click();
  await label("Maximum duration per leg").press("Escape");

  await label("Search dates").click();
  await label("Apr 29, 2027").click();
  await label("May 1, 2027").click();
  await click("Apply");
  await label("Toggle dark theme").click();
  await p.getByRole("button", { name: "Search settings" }).click();
  assert.equal(await p.locator("h1 svg rect").count(), 6);
  const icon = p.locator('link[rel="icon"]');
  assert.equal(await icon.getAttribute("type"), "image/svg+xml");
  assert.equal(
    await p.evaluate(async () => {
      const image = new Image();
      image.src = document.querySelector('link[rel="icon"]').href;
      await image.decode();
      return image.naturalWidth;
    }),
    256,
  );
  // This scenario pauses and resumes between separate airport routes.
  await p.getByLabel(/^Search airports together/).uncheck();
  await click("Save settings");
  const calls = [];
  const grids = [];
  let hit = {};
  await p.route("**/cached", async (r) => {
    const batch = r.request().postDataJSON();
    const response = {};
    batch.forEach((x, i) => {
      if (hit[x.origin]) response[i] = hit[x.origin];
    });
    await r.fulfill({ json: response });
  });
  await p.route("**/search", async (r) => {
    const body = r.request().postDataJSON();
    calls.push(body.origin);
    grids.push(body.grid_id);
    if (calls.length === 2) return r.fulfill({ status: 429, json: {} });
    const leg = { depart: "10:25", arrive: "19:45", shift: 1, minutes: 1210 };
    const data = {
      stamp: Date.now() / 1000,
      partial: false,
      rows: [{ cost: 900, airline: "Test", out: leg, back: leg, url: "#" }],
    };
    hit[body.origin] = data;
    await r.fulfill({ json: data });
  });
  await click("Search flights");
  await p.getByText("Why the search paused").waitFor();
  assert.equal(await p.locator(".tabPrice").innerText(), "$900");
  assert.match(await p.getByRole("tab").getAttribute("title"), /Lowest fare so far/);
  const bar = p.getByRole("progressbar");
  assert.equal(await bar.getAttribute("aria-valuenow"), "1");
  assert.equal(await bar.locator(".fill").evaluate((e) => e.style.width), "50%");
  await checkDetailsColor();
  await p.reload({ waitUntil: "networkidle" });
  assert.equal(await p.getByText("Resume search").count(), 0);
  await click("Search flights");
  await p.getByText(/2 of 2|2\/2 checked/).waitFor();
  assert.equal(calls.length, 3);
  assert.ok(grids[0]);
  assert.equal(grids[0], grids[1]);
  assert.notEqual(grids[1], grids[2]);
  const segment = (name) =>
    bar.locator("." + name).evaluate((el) => el.offsetWidth / el.parentElement.offsetWidth);
  assert.ok(Math.abs((await segment("reused")) - 0.5) < 0.01);
  assert.ok(Math.abs((await segment("fresh")) - 0.5) < 0.01);
  assert.equal(calls[1], calls[2]);
  assert.equal(await p.locator("tbody tr").count(), 2);
  assert.deepEqual((await p.locator(".airportPair").allTextContents()).sort(), [
    "HND → TBS",
    "NRT → TBS",
    "TBS → HND",
    "TBS → NRT",
  ]);
  assert.equal(await bar.locator(".fill").evaluate((e) => e.style.width), "100%");
  await p.locator(".headTip").nth(1).hover();
  await p.locator("th .tipText").nth(1).waitFor();
  await p.mouse.move(2, 2);
  await label("Search details").click();
  assert(await p.getByRole("progressbar").isVisible());
  assert(await p.locator(".progressPanel .key").isHidden());
  await checkDetailsColor();
  await label("Search details").click();
  await checkDetailsColor();
  await p.setViewportSize({ width: 390, height: 844 });
  assert(await p.evaluate(() => document.body.scrollWidth <= innerWidth));
  await click("Column guide");
  await label("PTO limit filter").click();
  await label("PTO limit in days").press("Home");
  await click("Done");
  assert.equal(await p.locator("td a").count(), 0);
  await p.setViewportSize({ width: 1240, height: 840 });
  await label("PTO limit filter").click();
  await click("Reset");
  await click("Done");
  hit = {};
  await p.unroute("**/search");
  await p.route("**/search", async (r) => {
    if (r.request().postDataJSON().origin === "NRT")
      return r.fulfill({
        status: 502,
        json: {
          detail: "Timed out after 60 seconds waiting for Google Flights.",
        },
      });
    await r.fulfill({
      json: {
        partial: true,
        issues: [{ reason: "Google listed an itinerary without a price.", count: 2 }],
        rows: [],
      },
    });
  });
  await click("Search flights");
  await p.getByText("Search issues", { exact: true }).waitFor();
  await p.getByText("Search complete", { exact: true }).waitFor();
  assert.equal(await bar.getAttribute("aria-valuenow"), "2");
  assert.equal(await bar.locator(".fill").evaluate((e) => e.style.width), "100%");
  assert.match(await p.locator(".key").innerText(), /1 partial/);
  assert.match(await p.locator(".key").innerText(), /1 failed/);
  assert.ok(Math.abs((await segment("incomplete")) - 0.5) < 0.01);
  assert.ok(Math.abs((await segment("failure")) - 0.5) < 0.01);
  assert.equal(await segment("fresh"), 0);
  await p.getByText(/without a price/).waitFor();
  assert.equal(await p.locator(".issue").count(), 2);
  await checkDetailsColor();
  assert.equal(await p.locator(".tab.current small").innerText(), "100%");
  await label("Toggle dark theme").click();
  await label("Search details").hover();
  await checkDetailsColor();
  // Google sometimes leaves a route's flights for the browser to load. List each date pair
  // with its PTO and a link to Google Flights.
  const google = "https://www.google.com/travel/flights?tfs=synthetic&hl=en&gl=JP&curr=USD";
  await p.unroute("**/search");
  await p.route("**/search", (r) =>
    r.fulfill({
      json: {
        partial: false,
        issues: [],
        rows: [{ airline: "", out: null, back: null, cost: null, url: google }],
      },
    }),
  );
  await click("Search flights");
  await p.getByText("Search complete", { exact: true }).waitFor();
  const links = p.locator("td a.amount", { hasText: "See flights" });
  const found = await links.count();
  assert.ok(found > 0);
  assert.equal(await p.locator(".issue").count(), 0);
  assert.match(
    await p.locator(".heading").innerText(),
    new RegExp(found + " date pairs? on Google only"),
  );
  const listed = p.locator(".fares tbody tr").first();
  assert.match(await listed.innerText(), /Flights shown only on Google/);
  assert.match(await listed.locator(".efficiency").innerText(), /×|No PTO/);
  assert.equal(await links.first().getAttribute("href"), google);
  assert.equal(await links.first().getAttribute("target"), "_blank");
  console.log("Resume, airport grid, mobile, PTO and withheld fares passed");
} finally {
  await browser.close();
}
