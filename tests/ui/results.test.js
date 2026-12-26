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
  // Earlier versions could save a limit on return lookups. It no longer applies.
  await p.addInitScript(() => {
    if (localStorage.getItem("sweep.settings")) return;
    const saved = { delay: 3, workers: 2, timeout: 60, retention: 6, return_limit: 5, scan_top: 0 };
    localStorage.setItem("sweep.settings", JSON.stringify(saved));
  });
  await p.goto(url, { waitUntil: "networkidle" });
  await p.locator(".filters .primary").click();
  await p.getByText("Search complete").waitFor();
  assert.ok(bodies.length > 1);
  assert.ok(bodies.every((body) => body.delay === 3 && !("return_limit" in body)));
  const settings = await p.evaluate(() => JSON.parse(localStorage.getItem("sweep.settings")));
  assert.equal(settings.delay, 3);
  assert.ok(!("return_limit" in settings));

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
  const status = p.getByText(`${scans.size} date pairs scanned · returns checked for 10`);
  await status.waitFor();
  await p.getByText(`left the returns of ${scans.size - 10} date pairs unchecked`).waitFor();
  assert.match(await p.locator(".key").innerText(), new RegExp(scans.size + 10 + " successful"));

  // Searching again reuses the checked returns without counting them as new lookups.
  await p.unroute("**/cached");
  await p.route("**/cached", (r) => {
    const hits = r
      .request()
      .postDataJSON()
      .map((body) => {
        const pair = body.outbound + "/" + body.inbound;
        if (!body.scan && !details.includes(pair)) return null;
        const fare = { cost: scans.get(pair), airline: "Test Air", out: leg, url: "#" };
        const rows = [{ ...fare, back: body.scan ? null : leg }];
        return { rows, partial: false, stamp: Date.now() / 1000 };
      });
    r.fulfill({ json: Object.fromEntries(Object.entries(hits).filter(([, hit]) => hit)) });
  });
  await p.locator(".filters .primary").click();
  await p.getByText(scans.size + " cached", { exact: true }).waitFor();
  await p.getByText("Search complete").waitFor();
  await status.waitFor();
  assert.equal(details.length, 10);
  assert.match(await p.locator(".key").innerText(), /(^|\s)0 successful/);
  await p.unroute("**/cached");
  await p.route("**/cached", (r) => r.fulfill({ json: {} }));

  // When every date pair costs the same, the checks go to the trips with the least PTO,
  // whatever the table sort, and checked fares are listed first.
  await p.unroute("**/search");
  await p.route("**/search", (r) => {
    const { scan } = r.request().postDataJSON();
    const rows = [{ cost: 500, airline: "Test Air", out: leg, back: scan ? null : leg, url: "#" }];
    r.fulfill({ json: { rows, partial: false, stamp: Date.now() / 1000, requests: 1 } });
  });
  await p.getByRole("button", { name: /^Trip length/ }).click();
  await p.locator(".filters .primary").click();
  await p.getByText("Search complete").waitFor();
  await p.getByRole("button", { name: /^Price/ }).click();
  const tied = await rows.evaluateAll((list) =>
    list.map((row) => ({
      leave: parseInt(row.querySelector(".required").textContent),
      checked: !row.textContent.includes("Return not checked"),
    })),
  );
  assert.equal(tied.length, scans.size);
  assert.ok(tied.every(({ checked }, i) => checked === i < 10));
  const checked = tied.slice(0, 10).map((row) => row.leave);
  const unchecked = tied.slice(10).map((row) => row.leave);
  assert.ok(Math.max(...unchecked) > Math.min(...checked));
  assert.ok(Math.max(...checked) <= Math.min(...unchecked));

  // A full search shows fares from cached pages before any lookup finishes, then replaces them.
  await p.unroute("**/search");
  let release;
  const held = new Promise((resolve) => (release = resolve));
  const looked = [];
  await p.route("**/cached?pages=true", (r) => {
    const last = r.request().postDataJSON().length - 1;
    const fare = { airline: "Early Air", out: leg, url: "#" };
    const early = {
      0: { rows: [{ ...fare, cost: 300, back: null }], stamp: 1, complete: false },
      [last]: { rows: [{ ...fare, cost: 310, back: leg }], stamp: 1, complete: true },
    };
    r.fulfill({ json: early });
  });
  await p.route("**/search", async (r) => {
    const { outbound, inbound } = r.request().postDataJSON();
    looked.push(outbound + "/" + inbound);
    await held;
    const fare = { airline: "Test Air", out: leg, back: leg, url: "#" };
    const rows = [
      { ...fare, cost: 500 },
      { ...fare, cost: null, airline: "Unpriced Air", url: "#unpriced" },
    ];
    r.fulfill({ json: { rows, partial: false, stamp: Date.now() / 1000, requests: 1 } });
  });
  await p.getByRole("button", { name: "Search settings" }).click();
  await p.getByLabel(/^Quick scan/).selectOption({ label: "Off" });
  await p.getByText("Save settings", { exact: true }).click();
  await p.locator(".filters .primary").click();
  await p.getByText("Early Air").nth(1).waitFor();
  assert.equal(await rows.count(), 2);
  assert.equal(await p.getByText("Return not checked").count(), 1);
  await p.getByText(`0 of ${scans.size} checked`).waitFor();
  release();
  await p.getByText("Search complete").waitFor();
  // The date pair whose pages were all cached goes first.
  assert.equal(looked[0], [...scans.keys()].at(-1));
  assert.equal(looked.length, scans.size);
  assert.equal(await p.getByText("Early Air").count(), 0);
  // Flights without a price are listed without marking their date pairs partial.
  const key = await p.locator(".key").innerText();
  assert.match(key, new RegExp(scans.size + " successful"));
  assert.doesNotMatch(key, /partial/);
  assert.equal(await rows.count(), scans.size * 2);
  const unpriced = rows.filter({ hasText: "Unpriced Air" });
  assert.equal(await unpriced.count(), scans.size);
  assert.match(await unpriced.first().innerText(), /See price/);
  assert.match(await unpriced.first().locator(".efficiency").innerText(), /×|No PTO/);
  assert.equal(await unpriced.first().locator("a.amount").getAttribute("href"), "#unpriced");
  assert.equal(await p.locator("a.unpriced.cheapest").count(), 0);
  // They sort last by price in either direction, and by trip length like any other flight.
  const airlines = () => rows.locator("td:first-child").allInnerTexts();
  const priceLast = [
    ...Array(scans.size).fill("Test Air"),
    ...Array(scans.size).fill("Unpriced Air"),
  ];
  assert.deepEqual(await airlines(), priceLast);
  await p.getByRole("button", { name: /^Price/ }).click();
  assert.deepEqual(await airlines(), priceLast);
  await p.getByRole("button", { name: /^Trip length/ }).click();
  assert.notDeepEqual(await airlines(), priceLast);
  const lengths = (await rows.locator(".tripDays").allInnerTexts()).map((text) => parseInt(text));
  assert.deepEqual(
    lengths,
    [...lengths].sort((a, b) => a - b),
  );
  // A price limit hides dearer fares but can't rule out an unknown price.
  await p.getByRole("button", { name: "Max price filter" }).click();
  await p.getByRole("slider", { name: "Maximum price" }).fill("400");
  await p.keyboard.press("Enter");
  assert.deepEqual(await airlines(), Array(scans.size).fill("Unpriced Air"));
  assert.equal(await p.locator(".tabPrice").count(), 0);

  // A quick scan never spends a full check on a date pair without a price.
  await p.unroute("**/cached?pages=true");
  await p.unroute("**/search");
  const full = [];
  await p.route("**/search", (r) => {
    const { scan, outbound } = r.request().postDataJSON();
    if (!scan) full.push(outbound);
    const cost = outbound === "2027-04-29" ? null : 300;
    // The first full check loses its return, so its outbound flight stays unchecked.
    const partial = !scan && full.length === 1;
    const back = scan || partial ? null : leg;
    const rows = [{ cost, airline: "Test Air", out: leg, back, url: "#" }];
    const issues = partial ? [{ reason: "Return lookup failed.", count: 1 }] : [];
    r.fulfill({ json: { rows, partial, issues, stamp: Date.now() / 1000, requests: 1 } });
  });
  await p.getByRole("button", { name: "Search settings" }).click();
  await p.getByLabel(/^Quick scan/).selectOption({ label: "Check the cheapest 50" });
  await p.getByText("Save settings", { exact: true }).click();
  await p.locator(".filters .primary").click();
  await p.getByText("Search complete").waitFor();
  assert.ok(full.length > 0 && !full.includes("2027-04-29"));
  const skipped = await p.locator("td a.unpriced").count();
  assert.ok(skipped > 0);
  assert.equal(await p.getByText("Return not checked").count(), skipped + 1);
  assert.match(await p.locator(".key").innerText(), /1 partial/);
  await p.getByText(new RegExp(`left the returns of ${skipped} date pairs? unchecked`)).waitFor();
} finally {
  await browser.close();
}
