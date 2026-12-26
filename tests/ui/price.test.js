import assert from "node:assert/strict";
import { openBrowser, url } from "./browser.js";
import { priceRange, fitPrice } from "../../frontend/src/price.js";

// The yen range is exact. Other currencies get a similar one, in whole amounts.
assert.deepEqual(priceRange("JPY", "Economy"), { min: 5000, max: 500000, step: 5000 });
for (const cabin of ["Premium economy", "Business", "First"])
  assert.deepEqual(priceRange("JPY", cabin), { min: 5000, max: 1000000, step: 5000 });
const { codes } = await (await fetch(url + "currencies")).json();
const unknown = priceRange("???", "Economy").max;
for (const code of codes) {
  const { max, step } = priceRange(code, "Economy");
  assert.ok(Number.isInteger(step) && Number.isInteger(max / step), code);
  assert.ok(max / step >= 40 && max / step <= 100, code);
  // A currency without its own size would get the dollar range.
  if (!["USD", "BMD", "BSD", "PAB"].includes(code)) assert.notEqual(max, unknown, code);
}
const yen = priceRange("JPY", "Economy");
assert.deepEqual(
  [0, 1, 90000, 90001, 499999, 500000, 800000].map((price) => fitPrice(price, yen)),
  [0, 5000, 90000, 95000, 0, 0, 0],
);

const browser = await openBrowser();
const p = await browser.newPage({ viewport: { width: 1240, height: 840 } });
p.setDefaultTimeout(8000);
const errors = [];
p.on("pageerror", (e) => errors.push(e.message));
try {
  const leg = { depart: "08:00", arrive: "10:00", shift: 0, minutes: 120 };
  let bodies = [];
  await p.route("**/cached*", (r) => r.fulfill({ json: {} }));
  await p.route("**/search", (r) => {
    const body = r.request().postDataJSON();
    bodies.push(body);
    const back = body.scan ? null : leg;
    // Date pairs leaving on the first day cost more than the limit.
    const base = body.outbound === "2027-04-29" ? 900 : 400;
    const rows = [0, 100, 200].map((more) => ({
      cost: base + more,
      airline: "Test Air",
      out: leg,
      back,
      url: "#",
    }));
    r.fulfill({ json: { rows, partial: false, stamp: Date.now() / 1000, requests: 4 } });
  });
  await p.goto(url, { waitUntil: "networkidle" });
  const filter = p.getByRole("button", { name: "Max price filter" });
  const field = p.getByRole("slider", { name: "Maximum price" });
  const search = p.locator(".filters .primary");
  const costs = () =>
    p
      .locator(".fares .amount")
      .evaluateAll((all) => all.map((a) => Number(a.textContent.replace(/\D/g, ""))));
  const again = p.getByText("Search again to apply expanded filters");
  const stored = () =>
    p.evaluate(() => JSON.parse(localStorage.getItem("sweep.workspace.v2")).forms[0].maxPrice);
  async function setPrice(value) {
    await filter.click();
    await field.fill(value);
    await field.press("Enter");
    assert.equal(await field.count(), 0);
  }

  // Any price is the default and sends no limit.
  assert.match(await filter.innerText(), /Any/);
  await search.click();
  await p.getByText("Search complete").waitFor();
  const pairs = bodies.length;
  assert.ok(bodies.every((body) => body.max_price === 0));
  assert.equal((await costs()).length, pairs * 3);

  // The slider starts at its end, which is any price, and filters as it moves.
  await filter.click();
  assert.equal(await field.inputValue(), "3200");
  await field.press("ArrowLeft");
  assert.match(await filter.innerText(), /\$3,150/);
  await field.fill("500");
  await p.locator(".heading h2").click();
  assert.match(await filter.innerText(), /\$500/);
  assert.ok((await costs()).every((cost) => cost <= 500));
  assert.equal(await again.count(), 0);

  // An open field applies when the search starts. A higher or cleared limit needs a new search.
  bodies = [];
  await filter.click();
  await field.fill("600");
  await search.click();
  await p.getByText("Search complete").waitFor();
  assert.equal(bodies.length, pairs);
  assert.ok(bodies.every((body) => body.max_price === 600));
  assert.equal(await again.count(), 0);
  await setPrice("550");
  assert.equal(await again.count(), 0);
  await setPrice("700");
  await again.waitFor();
  await setPrice("3200");
  assert.match(await filter.innerText(), /Any/);
  assert.equal(await stored(), 0);
  await again.waitFor();

  // Other cabins reach twice as high. A price past the economy range becomes any price.
  const cabin = async (to) => {
    await p.getByRole("button", { name: /^Cabin/ }).click();
    await p.getByRole("option", { name: to, exact: true }).click();
  };
  await cabin("Business");
  await setPrice("5000");
  assert.match(await filter.innerText(), /\$5,000/);
  await cabin("Economy");
  assert.match(await filter.innerText(), /Any/);
  await setPrice("500");

  // Every filter shares one line with the calendar and search buttons.
  for (const width of [1200, 1240, 1500]) {
    await p.setViewportSize({ width, height: 840 });
    const tops = await p
      .locator(".filterButton, .filters > button")
      .evaluateAll((all) => all.map((b) => Math.round(b.getBoundingClientRect().top)));
    assert.equal(tops.length, 7);
    assert.equal(new Set(tops).size, 1, `at ${width}px`);
  }
  await p.setViewportSize({ width: 1240, height: 840 });

  // A quick scan spends its full checks only on date pairs within the limit.
  bodies = [];
  await p.getByRole("button", { name: "Search settings" }).click();
  await p.getByLabel(/^Quick scan/).selectOption({ label: "Check the cheapest 50" });
  await p.getByText("Save settings", { exact: true }).click();
  await search.click();
  await p.getByText("Search complete").waitFor();
  const checked = bodies.filter((body) => !body.scan);
  assert.equal(bodies.length - checked.length, pairs);
  assert.ok(checked.length > 0 && checked.length < pairs);
  assert.ok(checked.every((body) => body.outbound !== "2027-04-29"));

  // The limit survives a reload, and a currency change clears it.
  await p.reload({ waitUntil: "networkidle" });
  assert.match(await filter.innerText(), /\$500/);
  await p.getByRole("button", { name: /^Currency/ }).click();
  await p.getByRole("option", { name: /^JPY/ }).click();
  assert.match(await filter.innerText(), /Any/);
  assert.equal(await stored(), 0);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
