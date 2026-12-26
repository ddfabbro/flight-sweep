import { openBrowser, url, mockDesktop } from "./browser.js";
import assert from "node:assert/strict";
const browser = await openBrowser();
const p = await browser.newPage({ viewport: { width: 1240, height: 850 } });
p.setDefaultTimeout(8000);
const errors = [];
p.on("pageerror", (e) => errors.push(e.message));
const active = p.locator("[role=tabpanel]:visible");
const click = (t) => p.getByText(t, { exact: true }).filter({ visible: true }).first().click();
const label = (t) => p.getByLabel(t, { exact: true }).filter({ visible: true }).first();
try {
  await p.addInitScript(mockDesktop);
  await p.goto(url, { waitUntil: "networkidle" });
  const sidebar = p.getByRole("tablist");
  const heading = p.locator("header .drag");
  assert.equal(await heading.innerText(), "Tokyo → Tbilisi");
  assert.equal(await sidebar.getAttribute("aria-orientation"), "vertical");
  assert.equal(await sidebar.locator(".tabDates").innerText(), "Apr 29 – May 5");
  const toggle = label("Toggle sidebar");
  const divider = p.getByRole("separator", { name: "Sidebar width" });
  const rail = p.locator("#searches");
  const railWidth = async () => (await rail.boundingBox()).width;
  const original = await railWidth();
  const handle = await divider.boundingBox();
  await p.mouse.move(handle.x + handle.width / 2, handle.y + 30);
  await p.mouse.down();
  await p.mouse.move(handle.x + handle.width / 2 + 100, handle.y + 30, { steps: 4 });
  await p.mouse.up();
  assert.equal(await railWidth(), original + 100);
  assert.equal((await heading.boundingBox()).x, original + 100);
  await p.reload({ waitUntil: "networkidle" });
  assert.equal(await railWidth(), original + 100);
  await p.setViewportSize({ width: 960, height: 850 });
  await p.waitForFunction(() => document.querySelector("#searches").offsetWidth === 226);
  await p.setViewportSize({ width: 1240, height: 850 });
  // The app reads the viewport width on the resize event, which can arrive after
  // setViewportSize returns. Wait for the saved width before the key changes it.
  await p.waitForFunction(
    (w) => document.querySelector("#searches").offsetWidth === w,
    original + 100,
  );
  await divider.press("ArrowLeft");
  assert.equal(await railWidth(), original + 90);
  await divider.press("End");
  assert.ok(await active.evaluate((el) => el.scrollWidth <= el.clientWidth));
  await divider.dblclick();
  assert.equal(await railWidth(), original);
  // On a wide window the content fills the space beside the sidebar at any sidebar width.
  const fills = (w) =>
    p.waitForFunction((rail) => {
      const box = document
        .querySelector("[role=tabpanel]:not([hidden]) main > form")
        .getBoundingClientRect();
      return Math.abs(box.left - rail - 16) <= 1 && Math.abs(innerWidth - box.right - 16) <= 1;
    }, w);
  await p.setViewportSize({ width: 1920, height: 850 });
  await fills(original);
  await divider.press("End");
  await fills(420);
  await divider.dblclick();
  await fills(original);
  await p.setViewportSize({ width: 1240, height: 850 });
  await fills(original);
  const before = await active.boundingBox();
  await toggle.click();
  assert.ok(await sidebar.isHidden());
  assert.ok((await active.boundingBox()).width > before.width);
  await toggle.click();
  assert.ok(await sidebar.isVisible());
  await label("Search settings").click();
  assert.equal(await p.locator(".marks").count(), 0);
  await click("Save settings");
  await label("Search dates").click();
  await label("Apr 29, 2027").click();
  await label("May 1, 2027").click();
  await click("Apply");
  const calls = [];
  let release;
  const paused = new Promise((r) => (release = r));
  const leg = { depart: "08:00", arrive: "10:00", shift: 0, minutes: 120 };
  const fare = {
    stamp: Date.now() / 1000,
    partial: false,
    rows: [{ cost: 500, airline: "Test", out: leg, back: leg, url: "#" }],
  };
  let reads = 0;
  await p.route("**/cached", async (r) => {
    reads++;
    await r.fulfill({ json: reads > 2 ? { 0: fare } : {} });
  });
  await p.route("**/search", async (r) => {
    const body = r.request().postDataJSON();
    calls.push(body);
    if (calls.length === 1) await paused;
    await r.fulfill({ json: fare });
  });
  await click("Search flights");
  await p.waitForRequest("**/search", { timeout: 400 }).catch(() => {});
  await label("New search tab").click();
  await label("To").fill("LHR");
  await label("To").press("Enter");
  await p.getByRole("tab", { name: /LHR/ }).waitFor();
  assert.equal(await heading.innerText(), "Tokyo → London");
  await p.getByRole("tab", { selected: true }).press("ArrowUp");
  assert.equal(await heading.innerText(), "Tokyo → Tbilisi");
  await p.getByRole("tab", { selected: true }).press("ArrowDown");
  assert.equal(await heading.innerText(), "Tokyo → London");
  await label("Currency").click();
  await label("Find currency").fill("EUR");
  await p.getByRole("option", { name: /EUR · Euro/ }).click();
  await click("Search flights");
  await active.getByText("Search complete").waitFor();
  const prices = p.locator(".tabPrice");
  assert.deepEqual(await prices.allTextContents(), ["€500"]);
  assert.equal(await p.locator(".tabTrack").count(), 1);
  assert.ok(calls[0].grid_id);
  assert.notEqual(calls[0].grid_id, calls[1].grid_id);
  assert.equal(calls[0].destination, "TBS");
  assert.equal(calls[1].destination, "LHR");
  assert.equal(calls[1].currency, "EUR");
  await p.getByRole("tab").first().click();
  assert.equal(await label("Currency").innerText(), "USD");
  await active.getByText("Stop search").waitFor();
  await active.getByLabel("Search details").click();
  await p.evaluate(() => window.dispatchEvent(new Event("desktop-close")));
  await p.getByRole("dialog", { name: "Quit FlightSweep?" }).waitFor();
  await click("Keep searching");
  await p.keyboard.press("Control+w");
  await p.getByRole("dialog", { name: "Close search tab?" }).waitFor();
  await p.keyboard.press("Escape");
  assert.equal(await p.getByRole("tab").count(), 2);
  assert.ok(
    await p.evaluate(() => window.calls.some((c) => c.action === "progress" && c.value === 0)),
  );
  const bar = active.getByRole("progressbar");
  assert(await bar.isVisible());
  assert.equal(await bar.getAttribute("aria-valuenow"), "0");
  assert.match(await active.locator(".eta").innerText(), /left/);
  await p.setViewportSize({ width: 390, height: 844 });
  await p.setViewportSize({ width: 1240, height: 850 });
  release();
  await active.getByText("Search complete").waitFor();
  assert.deepEqual(await prices.allTextContents(), ["$500", "€500"]);
  assert.equal(await p.locator(".tabTrack").count(), 0);
  assert.equal(await bar.getAttribute("aria-valuenow"), "1");
  assert.equal(await active.locator(".eta").count(), 0);
  await label("Search settings").click();
  await label("Force refresh").check();
  await click("Save settings");
  await click("Search flights");
  await active.getByText("Search complete").waitFor();
  assert.equal(calls.length, 3);
  assert.equal(calls[2].force_refresh, true);
  assert.equal(reads, 2);
  await click("Search flights");
  await active.getByText("1 cached", { exact: true }).waitFor();
  assert.equal(calls.length, 3);
  assert.equal(reads, 3);
  await p.reload({ waitUntil: "networkidle" });
  assert.equal(await p.getByRole("tab").count(), 2);
  await p.getByRole("tab").nth(1).click();
  assert.equal(await label("Currency").innerText(), "EUR");
  await label("Search settings").click();
  await click("Save settings");
  await p.setViewportSize({ width: 390, height: 844 });
  assert(await p.evaluate(() => document.body.scrollWidth <= innerWidth));
  await toggle.click();
  await label("Close NRT → TBS").click();
  assert.equal(await p.getByRole("tab").count(), 1);
  assert.deepEqual(errors, []);
  console.log("Concurrent searches, currency, cache bypass, reload and closure passed.");
} finally {
  await browser.close();
}
