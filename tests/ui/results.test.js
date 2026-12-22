import assert from "node:assert/strict";
import { openBrowser, url } from "./browser.js";

const browser = await openBrowser();
const p = await browser.newPage({ viewport: { width: 1240, height: 840 } });
p.setDefaultTimeout(8000);
p.on("pageerror", (e) => console.log(e.message));
try {
  const leg = { depart: "08:00", arrive: "10:00", shift: 0, minutes: 120 };
  const bodies = [];
  await p.route("**/cached", (r) => r.fulfill({ json: {} }));
  await p.route("**/search", (r) => {
    bodies.push(r.request().postDataJSON());
    const rows = Array.from({ length: 150 }, (_, i) => ({
      cost: 100 + i,
      airline: "Test Air",
      out: leg,
      back: leg,
      url: "#",
    }));
    r.fulfill({ json: { rows, partial: false, stamp: Date.now() / 1000, requests: 6 } });
  });
  await p.goto(url, { waitUntil: "networkidle" });

  await p.getByRole("button", { name: "Search settings" }).click();
  await p.getByLabel(/^Return lookups/).selectOption({ label: "Cheapest 5" });
  await p.getByText("Save settings", { exact: true }).click();
  await p.locator(".filters .primary").click();
  await p.getByText("Search complete").waitFor();
  assert.ok(bodies.length > 1);
  assert.ok(bodies.every((body) => body.return_limit === 5));
  assert.equal(
    JSON.parse(await p.evaluate(() => localStorage.getItem("sweep.settings"))).return_limit,
    5,
  );

  // Long result lists render one page at a time.
  const total = bodies.length * 150;
  const rows = p.locator(".fares tbody tr:not(:has(.showMore))");
  assert.equal(await rows.count(), 200);
  await p.getByText(`200 of ${total} flights shown`).waitFor();
  // Clicking would scroll the button into view, which already loads the next page.
  await p.getByRole("button", { name: "Show 200 more" }).evaluate((button) => button.click());
  assert.equal(await rows.count(), 400);
  await p.locator(".fares").evaluate((el) => (el.scrollTop = el.scrollHeight));
  await p.getByText(`600 of ${total} flights shown`).waitFor();
  assert.equal(await rows.count(), 600);

  // Calendar edits recount leave for rows already on screen.
  const leave = () => p.locator(".fares tbody td.required").allTextContents();
  assert.ok((await leave()).some((text) => text !== "0 days"));
  await p.getByRole("button", { name: "Holiday calendar" }).click();
  const workdays = ["Mon", "Tue", "Wed", "Thu", "Fri"];
  const day = (name) => p.locator("dialog .week button").filter({ hasText: name }).first();
  for (const name of workdays) await day(name).click();
  assert.ok((await leave()).every((text) => text === "0 days"));
  for (const name of workdays) await day(name).click();
  assert.ok((await leave()).some((text) => text !== "0 days"));
  await p.getByText("Done", { exact: true }).click();

  // A quick scan prices every date pair once, then checks returns for the cheapest.
  await p.unroute("**/search");
  const scans = new Map(),
    details = [];
  await p.route("**/search", (r) => {
    const body = r.request().postDataJSON();
    const pair = body.outbound + "/" + body.inbound;
    if (body.scan) scans.set(pair, 1000 - scans.size * 10);
    else details.push(pair);
    const fare = { cost: scans.get(pair), airline: "Test Air", out: leg, url: "#" };
    const rows = [{ ...fare, back: body.scan ? null : leg }];
    r.fulfill({ json: { rows, partial: false, stamp: Date.now() / 1000, requests: 1 } });
  });
  await p.getByRole("button", { name: "Search settings" }).click();
  await p.getByLabel(/^Quick scan/).selectOption({ label: "Check the cheapest 10" });
  await p.getByText("Save settings", { exact: true }).click();
  await p.locator(".filters .primary").click();
  await p.getByText("Search complete").waitFor();
  assert.equal(scans.size, bodies.length);
  const cheapest = [...scans].sort((a, b) => a[1] - b[1]).slice(0, 10);
  assert.deepEqual(details.sort(), cheapest.map(([pair]) => pair).sort());
  assert.equal(await p.getByText("Return not checked").count(), scans.size - 10);
  assert.equal(await p.locator(".fares .amount small").count(), scans.size - 10);
} finally {
  await browser.close();
}
