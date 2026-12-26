import { openBrowser, url } from "./browser.js";
import assert from "node:assert/strict";
import { ptoColors } from "../../frontend/src/comparison.js";
for (let count = 1; count <= 91; count++) {
  const shades = ptoColors(Array.from({ length: count }, (_, efficiency) => ({ efficiency })));
  for (const mode of ["light", "dark"]) {
    assert.equal(new Set([...shades.values()].map((s) => s[mode])).size, count);
  }
}
const browser = await openBrowser();
const p = await browser.newPage({ viewport: { width: 1230, height: 1140 } });
const errors = [];
p.on("pageerror", (e) => errors.push(e.message));
p.setDefaultTimeout(8000);
const click = (t) => p.getByText(t, { exact: true }).first().click();
const label = (t) => p.getByLabel(t, { exact: true }).first();
let sent = [];
const sample = [
  ["04-29", "05-04", "Emirates / flydubai", 1840, "22:30", "11:35", 1085, "16:35", "13:30", 955],
  ["05-01", "05-03", "Turkish Airlines", 1960, "21:15", "10:05", 1070, "17:30", "19:10", 1240],
  ["04-30", "05-04", "Qatar Airways", 2110, "22:20", "12:30", 1150, "14:10", "12:30", 1040],
  ["04-29", "05-03", "Etihad Airways", 2220, "18:00", "12:35", 1415, "13:25", "12:45", 1100],
  ["05-02", "05-04", "Air Astana", 2315, "10:25", "01:10", 1185, "19:40", "18:10", 1050],
  ["04-30", "05-05", "Turkish Airlines", 2470, "21:15", "10:05", 1070, "21:10", "19:10", 1020],
];
try {
  await p.route("**/cached", (r) => r.fulfill({ json: {} }));
  await p.route("**/search", (r) => {
    const req = r.request().postDataJSON();
    sent.push(req);
    const rows = sample
      .filter(([a, b]) => req.outbound.endsWith(a) && req.inbound.endsWith(b))
      .map(([a, b, airline, cost, d, t, m, e, u, n]) => ({
        airline,
        cost,
        out: { depart: d, arrive: t, minutes: m, shift: 1 },
        back: { depart: e, arrive: u, minutes: n, shift: 1 },
        url: "#",
      }));
    return r.fulfill({ json: { rows, partial: false, requests: 1 } });
  });
  await p.goto(url, { waitUntil: "networkidle" });
  await label("Search dates").click();
  await p.mouse.move(0, 0);
  assert.equal(await label("Apr 28, 2027").evaluate((e) => getComputedStyle(e).opacity), "0.5");
  assert.equal(await label("Apr 29, 2027").evaluate((e) => getComputedStyle(e).opacity), "1");
  await label("Apr 29, 2027").click();
  assert.equal(await p.locator(".dates .outside").count(), 0);
  await label("May 8, 2027").click();
  await click("Apply");
  await click("Search flights");
  await click("Search complete");
  await label("Search details").click();
  await p.mouse.move(10, 10);
  assert.equal(await p.locator(".amount").count(), 6);
  assert.equal(await p.locator(".fares img").count(), 0);
  assert.equal(await p.locator(".tripDays").first().innerText(), "6 days");
  const sortEfficiency = () =>
    p.locator("th .headTip").filter({ hasText: "PTO efficiency" }).click();
  const sortPrice = () => p.locator("th .headTip").filter({ hasText: "Price" }).click();
  const firstPrice = () => p.locator(".amount").first().innerText();
  const requestCount = sent.length;
  await sortEfficiency();
  assert.equal(await firstPrice(), "$1,960");
  assert.equal(await p.locator(".pto").first().innerText(), "3.00×");
  await sortEfficiency();
  assert.equal(await firstPrice(), "$1,840");
  await sortPrice();
  await sortPrice();
  assert.equal(await firstPrice(), "$2,470");
  const tab = p.getByRole("tab", { selected: true });
  const tabPrice = tab.locator(".tabPrice");
  const trip = tab.locator(".tabTrip");
  assert.equal(await tabPrice.innerText(), "$1,840");
  assert.match(await trip.innerText(), /Apr 29 – May 4/);
  assert.match(await trip.innerText(), /6 days · 4 PTO/);
  assert.match(await tab.getAttribute("title"), /Emirates .*flydubai/);
  const divider = p.getByRole("separator", { name: "Sidebar width" });
  await divider.press("Home");
  assert.ok(await trip.isHidden());
  assert.equal(await tabPrice.innerText(), "$1,840");
  await divider.dblclick();
  assert.ok(await trip.isVisible());
  await sortPrice();
  assert.equal(await firstPrice(), "$1,840");
  assert.equal(sent.length, requestCount);
  await sortEfficiency();
  const theme = label("Toggle dark theme");
  for (const mode of ["dark", "light"]) {
    if (mode === "light") await theme.click();
    assert.equal(await theme.getAttribute("aria-pressed"), String(mode === "dark"));
    await p.mouse.move(10, 10);
    assert.equal(await p.locator(".amount.cheapest").count(), 1);
    assert.equal(await p.locator(".amount.cheapest").innerText(), "$1,840");
    assert(
      await p
        .locator(".amount:not(.cheapest)")
        .evaluateAll((els) =>
          els.every(
            (e) =>
              getComputedStyle(e).color === getComputedStyle(e.parentElement).color &&
              getComputedStyle(e).backgroundColor === "rgba(0, 0, 0, 0)",
          ),
        ),
    );
    const values = await p
      .locator(".pto")
      .evaluateAll((els) =>
        els.map((el) => [
          parseFloat(el.innerText),
          getComputedStyle(el).color,
          getComputedStyle(el).backgroundColor,
        ]),
      );
    assert.deepEqual([...new Set(values.map((v) => v[0]))].sort(), [1.5, 1.67, 3]);
    assert.equal(new Set(values.map((v) => v[1])).size, 3);
    assert.equal(new Set(values.map((v) => v[2])).size, 3);
    const expected = ptoColors([1.5, 1.67, 3].map((efficiency) => ({ efficiency })));
    for (const [day, color, background] of values) {
      assert.equal(color, expected.get(day)[mode]);
      assert.equal(background, expected.get(day)[mode + "Bg"]);
    }
  }
  await p.getByRole("button", { name: "Holiday calendar" }).click();
  await p.locator('.calendar [aria-label$="May 3"]').click();
  await click("Done");
  assert.equal(await p.locator(".pto").first().innerText(), "No PTO");
  assert.equal(await p.locator(".amount.cheapest").innerText(), "$1,840");
  await label("PTO efficiency filter").click();
  const efficiency = p.getByRole("slider");
  for (let i = 0; i < 2; i++) await efficiency.press("ArrowRight");
  assert.equal(await efficiency.inputValue(), "2");
  assert.equal(await p.locator(".amount").count(), 6);
  await efficiency.press("ArrowRight");
  assert.equal(await p.locator(".amount").count(), 4);
  await efficiency.press("End");
  assert.equal(await efficiency.inputValue(), "10");
  assert.equal(await p.locator(".amount").count(), 1);
  assert.equal(await p.locator(".pto").innerText(), "No PTO");
  assert.equal(await tabPrice.innerText(), "$1,960");
  assert.match(await trip.innerText(), /3 days · 0 PTO/);
  await click("Done");
  sent = [];
  await click("Search flights");
  await p.getByText("Search complete").waitFor();
  assert.deepEqual(
    sent.map((r) => [r.outbound, r.inbound]),
    [["2027-05-01", "2027-05-03"]],
  );
  await label("PTO efficiency filter").click();
  await click("Reset");
  await click("Done");
  await p.getByText(/Search again to apply/).waitFor();
  await click("Search flights");
  await p.getByText("Search complete").waitFor();
  await p.setViewportSize({ width: 390, height: 850 });
  await p.locator(".mobileSort select").selectOption("price");
  assert.equal(await firstPrice(), "$1,840");
  await p.locator(".mobileSort select").selectOption("efficiency");
  assert.equal(await firstPrice(), "$1,960");
  await p.setViewportSize({ width: 1230, height: 1140 });
  await p.getByRole("button", { name: "Holiday calendar" }).click();
  await p.locator('.calendar [aria-label$="May 3"]').click();
  await click("Done");
  sample[1][3] = 1840;
  await click("Search flights");
  await p.getByText("Search complete").waitFor();
  assert.equal(await p.locator(".amount.cheapest").count(), 2);
  await label("PTO limit filter").click();
  await p.getByRole("slider").press("Home");
  await p.getByRole("slider").press("ArrowRight");
  await click("Done");
  assert.equal(await p.locator(".amount.cheapest").count(), 1);
  await label("PTO limit filter").click();
  await click("Reset");
  await click("Done");
  await label("Min trip length filter").click();
  const min = p.getByRole("slider");
  await min.press("End");
  assert.equal(await min.inputValue(), "90");
  assert.equal(await min.getAttribute("aria-valuetext"), "90 days");
  await click("Done");
  await label("Search dates").click();
  await label("Apr 29, 2027").click();
  await label("Later month").click();
  await label("Later month").click();
  assert(await label("Jul 28, 2027").isDisabled());
  await label("Jul 27, 2027").click();
  await click("Apply");
  await label("PTO limit filter").click();
  const cap = p.getByRole("slider");
  await cap.press("End");
  assert.equal(await cap.getAttribute("aria-valuetext"), "Any");
  await cap.press("ArrowLeft");
  assert.equal(await cap.getAttribute("aria-valuetext"), "30 days");
  await click("Done");
  sent = [];
  await click("Search flights");
  await p.getByText(/No dates fit/).waitFor();
  assert.equal(sent.length, 0);
  await label("PTO limit filter").click();
  await cap.press("ArrowRight");
  await click("Done");
  await click("Search flights");
  await p.getByText("1 of 1 checked", { exact: false }).waitFor();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].inbound, "2027-07-27");
  assert.deepEqual(errors, []);
  console.log("Theme persistence, scale directions, window, 90 days, 30 PTO days and Any passed");
} finally {
  await browser.close();
}
