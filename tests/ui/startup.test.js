import assert from "node:assert/strict";
import { openBrowser, url, mockDesktop } from "./browser.js";
const browser = await openBrowser();
try {
  const page = await browser.newPage({ viewport: { width: 1240, height: 850 } }, false);
  await page.addInitScript(() => {
    localStorage.setItem(
      "sweep.workspace",
      JSON.stringify({ forms: [{ from: ["NRT"], to: ["TBS"], start: "2027-04-29" }] }),
    );
  });
  const home = await page.goto(url);
  assert.equal(await page.locator("script[src='app.js']").count(), 1);
  assert.equal(await page.locator("link[rel=icon]").getAttribute("href"), "mark.svg");
  assert.match(home.headers()["content-security-policy"], /frame-ancestors 'none'/);
  assert.equal(home.headers()["cache-control"], "no-store");
  const crossSite = await page.request.delete(url + "cached", {
    headers: { Origin: "https://example.com" },
  });
  assert.equal(crossSite.status(), 403);
  const embedded = await page.request.get(url + "airports", {
    headers: { "Sec-Fetch-Site": "cross-site" },
  });
  assert.equal(embedded.status(), 403);
  const submit = page.locator(".filters .primary");
  await submit.waitFor();
  assert.ok(await submit.isDisabled());
  assert.equal(await page.locator(".station input[placeholder='City or IATA']").count(), 2);
  assert.match(await page.locator(".rangeBtn").innerText(), /Start date/);
  assert.equal(await page.locator(".caption").count(), 0);
  await page.addInitScript(mockDesktop);
  await page.reload({ waitUntil: "networkidle" });
  await page.locator(".caption").waitFor({ timeout: 3000 });
  assert.equal(await page.evaluate(() => document.activeElement.tagName), "HEADER");
  assert.equal(
    await page.getByTitle("Minimize").evaluate((el) => el.matches(":focus-visible")),
    false,
  );
  const controls = await page.locator(".caption").boundingBox();
  assert.equal(controls.x + controls.width, 1240);
  await page.getByTitle("Minimize").click({ timeout: 3000 });
  assert.ok(await page.evaluate(() => window.calls.some((c) => c.action === "minimize")));
  await page.keyboard.press("F11");
  await page.locator("header").waitFor({ state: "hidden" });
  await page.keyboard.press("Escape");
  await page.locator(".caption").waitFor();
  await page.keyboard.press("Control+t");
  await page.keyboard.press("Control+t");
  assert.equal(await page.getByRole("tab").count(), 3);
  await page.locator("#tab3").dragTo(page.locator("#tab1"));
  assert.equal(await page.getByRole("tab").first().getAttribute("id"), "tab3");
  await page.locator("#tab3").dragTo(page.locator("#tab2"));
  await page.keyboard.press("Control+1");
  assert.equal(await page.getByRole("tab", { selected: true }).getAttribute("id"), "tab1");
  await page.keyboard.press("Control+Tab");
  assert.equal(await page.getByRole("tab", { selected: true }).getAttribute("id"), "tab2");
  await page.keyboard.press("Control+w");
  await page.getByRole("tab").last().click({ button: "middle" });
  assert.equal(await page.getByRole("tab").count(), 1);
  await page.keyboard.press("Control+,");
  await page.getByRole("dialog").waitFor();
  await page.keyboard.press("Escape");
  await page.getByLabel("Search dates").click();
  for (const day of [2, 6]) await page.getByLabel("Apr " + day + ", 2027", { exact: true }).click();
  await page.getByRole("button", { name: "Apply" }).click();
  assert.match(await page.locator(".rangeBtn").innerText(), /Apr 6, 2027/);
  assert.ok(await submit.isDisabled());
} finally {
  await browser.close();
}
