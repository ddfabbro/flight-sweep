import assert from "node:assert/strict";
import { openBrowser, url, mockDesktop } from "./browser.js";

const browser = await openBrowser();
try {
  const first = await browser.newPage({ viewport: { width: 1240, height: 850 } });
  const context = first.context();
  const leg = { depart: "08:00", arrive: "10:00", shift: 0, minutes: 120 };
  const fare = {
    stamp: Date.now() / 1000,
    rows: [{ cost: 100, airline: "Lufthansa Cargo / Air VIA", out: leg, back: leg, url: "#" }],
  };
  let calls = 0,
    cached = false;
  await context.route("**/search", async (route) => {
    calls++;
    await route.fulfill({ json: fare });
  });
  await context.route("**/cached", async (route) => {
    const batch = route.request().postDataJSON();
    await route.fulfill({ json: cached ? Object.fromEntries(batch.map((_, i) => [i, fare])) : {} });
  });
  await context.addInitScript(mockDesktop);
  await first.goto(url);
  await first.locator(".filters .primary").click();
  await first.getByText("Search complete").waitFor();
  for (const [label, selector] of [
    ["Trip length", ".tripDays"],
    ["PTO required", ".required"],
  ]) {
    const heading = first
      .locator("th")
      .filter({ has: first.getByRole("button", { name: label, exact: true }) });
    for (const direction of ["ascending", "descending"]) {
      await heading.locator("button").click();
      assert.equal(await heading.getAttribute("aria-sort"), direction);
      const days = (await first.locator("tbody " + selector).allTextContents()).map((s) =>
        Number.parseInt(s, 10),
      );
      assert.ok(new Set(days).size > 1);
      assert.deepEqual(
        days,
        [...days].sort((a, b) => (direction === "ascending" ? a - b : b - a)),
      );
    }
  }
  await first.setViewportSize({ width: 390, height: 844 });
  await first.locator(".mobileSort select").selectOption("daysDesc");
  assert.equal(await first.locator(".tripDays").first().innerText(), "7 days");
  await first.locator(".mobileSort select").selectOption("leave");
  assert.equal(await first.locator(".required").first().innerText(), "1 day");
  await first.setViewportSize({ width: 1240, height: 850 });
  await first.locator("th").filter({ hasText: "PTO efficiency" }).locator("button").click();
  await first.getByLabel("Search details").click();
  await first.locator(".fares").evaluate((el) => (el.scrollTop = 160));
  await first.waitForFunction(
    () => JSON.parse(localStorage.getItem("sweep.workspace.v2")).forms[0].view.scrollTop === 160,
  );
  assert.ok(await first.locator(".fares").evaluate((el) => el.scrollWidth <= el.clientWidth));
  const beforeExpand = await first.locator(".fares").boundingBox();
  assert.equal(await first.locator(".desktop .bar").evaluate((el) => el.offsetHeight), 43);
  assert.ok(await first.evaluate(() => document.documentElement.scrollHeight === innerHeight));
  await first.getByRole("button", { name: "Expand results" }).click();
  assert.equal(await first.locator("main > form").isVisible(), false);
  assert.ok((await first.locator(".fares").boundingBox()).height > beforeExpand.height + 140);
  assert.equal(await first.locator(".fares").evaluate((el) => el.scrollTop), 160);
  await first.keyboard.press("Escape");
  assert.ok(await first.locator("main > form").isVisible());
  await first.getByRole("button", { name: "Expand results" }).click();
  await first.getByLabel("New search tab").click();
  assert.ok(await first.getByRole("button", { name: "Search flights", exact: true }).isVisible());
  await first.close();
  cached = true;
  const before = calls;
  const second = await context.newPage();
  await second.clock.setFixedTime(new Date("2027-03-30T12:00:00Z"));
  await second.goto(url, { waitUntil: "networkidle" });
  assert.equal(await second.getByRole("tab").count(), 2);
  assert.match(await second.getByRole("tab", { selected: true }).innerText(), /New search/);
  assert.equal(await second.getByRole("tab").first().locator(".tabPrice").innerText(), "$100");
  assert.equal(await second.getByRole("tab").last().locator(".tabPrice").count(), 0);
  await second.getByRole("tab").first().click();
  assert.equal(await second.locator(".fares tbody tr").count(), 15);
  assert.equal(await second.locator("main > form").first().isVisible(), false);
  await second.getByRole("button", { name: "Restore search form" }).click();
  assert.equal(await second.locator("main > form").first().isVisible(), true);
  assert.equal(await second.locator("th[aria-sort=descending]").count(), 1);
  assert.equal(
    await second.locator("tbody td").first().innerText(),
    "Lufthansa / Lufthansa City Airlines",
  );
  assert.equal(await second.getByLabel("Search details").getAttribute("aria-expanded"), "false");
  assert.equal(await second.locator(".fares").evaluate((el) => el.scrollTop), 160);
  await second.getByLabel("Currency", { exact: true }).click();
  await second.getByLabel("Find currency").fill("EUR");
  await second.getByRole("option", { name: /EUR · Euro/ }).click();
  assert.equal(await second.locator(".tabPrice").count(), 0);
  assert.equal(await second.locator(".amount").first().innerText(), "$100");
  cached = false;
  await second.reload({ waitUntil: "networkidle" });
  assert.equal(await second.locator(".fares").count(), 0);
  assert.equal(await second.locator(".tabPrice").count(), 0);
  assert.equal(calls, before);
  assert.equal(await second.locator(".filters .primary").first().isEnabled(), true);
} finally {
  await browser.close();
}
