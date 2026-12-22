import assert from "node:assert/strict";
import { openBrowser, url } from "./browser.js";

const browser = await openBrowser();
try {
  for (const [locale, timezoneId, currency, first, weekend, today] of [
    ["fr-FR", "Europe/Paris", "EUR", 1, [0, 6], 30],
    ["ar-EG", "Africa/Cairo", "EGP", 6, [5, 6], 30],
    ["en-NZ", "Pacific/Auckland", "NZD", 1, [0, 6], 31],
  ]) {
    const page = await browser.newPage(
      { locale, timezoneId, viewport: { width: 375, height: 810 } },
      false,
    );
    page.setDefaultTimeout(8000);
    await page.goto(url);
    const button = (name) => page.getByRole("button", { name, exact: true });
    await button("Holiday calendar").waitFor();
    assert.equal((await page.getByLabel("Currency", { exact: true }).innerText()).trim(), currency);
    await button("Holiday calendar").click();
    const dayButtons = page.locator(".calendar .week").first().getByRole("button");
    const labels = await dayButtons.allTextContents();
    const expected = Array.from({ length: 7 }, (_, i) =>
      new Date(Date.UTC(2027, 2, 7 + ((i + first) % 7))).toLocaleDateString(locale, {
        weekday: "short",
        timeZone: "UTC",
      }),
    );
    assert.deepEqual(
      labels.map((x) => x.trim()),
      expected,
      locale,
    );
    for (let i = 0; i < 7; i++) {
      assert.equal(
        await dayButtons.nth(i).getAttribute("aria-pressed"),
        String(weekend.includes((i + first) % 7)),
      );
    }
    await button("Done").click();
    await button("Search dates").click();
    const week = page.locator(".months .week").first();
    assert.deepEqual(
      (await week.locator("small").allTextContents()).map((x) => x.trim()),
      expected,
    );
    assert.equal((await week.locator("button:enabled").first().innerText()).trim(), String(today));
    await page.close();
  }
} finally {
  await browser.close();
}
