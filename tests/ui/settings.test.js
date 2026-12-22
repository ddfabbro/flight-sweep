import assert from "node:assert/strict";
import { mockDesktop, openBrowser, url } from "./browser.js";

const browser = await openBrowser();
try {
  const page = await browser.newPage({ viewport: { width: 1240, height: 768 } });
  await page.addInitScript(mockDesktop);
  await page.goto(url);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const open = () => button("Search settings").click();
  const workers = (name) => page.getByRole("radio", { name, exact: true });
  const returns = page.getByLabel(/^Return lookups/);
  const delay = page.getByRole("spinbutton", { name: /Request delay/ });
  await open();
  assert.equal(await returns.inputValue(), "0");
  await button("Increase Request delay").click();
  assert.equal(await delay.inputValue(), "2.5");
  await workers("3").check();
  await returns.selectOption({ label: "Cheapest 10" });
  await button("Decrease Keep cached fares").click();
  await button("Save settings").click();
  const saved = await page.evaluate(() => JSON.parse(localStorage.getItem("sweep.settings")));
  assert.equal(saved.delay, 2.5);
  assert.equal(saved.workers, 3);
  assert.equal(saved.return_limit, 10);
  assert.equal(saved.retention, 5.75);
  await open();
  await delay.fill("1");
  assert.ok(await button("Decrease Request delay").isDisabled());
  await button("Reset defaults").click();
  assert.equal(await delay.inputValue(), "2");
  assert.ok(await workers("1").isChecked());
  await page.keyboard.press("Escape");
  await open();
  assert.equal(await delay.inputValue(), "2.5");
  assert.ok(await workers("3").isChecked());
  await page.setViewportSize({ width: 380, height: 540 });
  const body = page.locator(".settingsBody");
  assert.ok(await body.evaluate((el) => el.scrollWidth <= el.clientWidth));
  await body.evaluate((el) => (el.scrollTop = el.scrollHeight));
  const box = await button("Save settings").boundingBox();
  assert.ok(box.y > 0 && box.y + box.height <= 540);
  await button("Save settings").click();
} finally {
  await browser.close();
}
