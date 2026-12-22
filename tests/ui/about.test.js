import assert from "node:assert/strict";
import { openBrowser, url } from "./browser.js";

const browser = await openBrowser();
try {
  const page = await browser.newPage({ viewport: { width: 1240, height: 850 } });
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: async (text) => (window.copied = text) },
    });
  });
  await page.goto(url);
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Search settings").click();
  const delay = page.getByRole("spinbutton", { name: /Request delay/ });
  await delay.fill("7");
  const info = await (await page.request.get(url + "about.json")).json();
  await page.getByText("Version " + info.version, { exact: true }).waitFor();
  await button("About FlightSweep").click();
  const about = page.locator(".about");
  await about.getByText("What’s new").click();
  assert.ok(await about.locator(".changes p").first().isVisible());
  assert.equal(
    await about.getByText("Report an issue").getAttribute("href"),
    "https://github.com/ddfabbro/flight-sweep/issues/new",
  );
  await button("Copy system information").click();
  await about.getByText("Copied", { exact: true }).waitFor();
  const copied = await page.evaluate(() => window.copied);
  assert.ok(copied.includes(info.version) && copied.includes(info.platform));
  assert.doesNotMatch(copied, /NRT|TBS|workspace|token/i);
  await button("Open-source libraries").click();
  const search = page.getByRole("searchbox", { name: "Search libraries" });
  await search.fill("fastapi");
  const entry = about
    .locator("details")
    .filter({ hasText: /fastapi/i })
    .first();
  await entry.locator("summary").click();
  assert.match(await entry.locator("pre").innerText(), /MIT License|permission is hereby granted/i);
  await search.fill("zz-no-match");
  await about.getByText("No matching libraries.").waitFor();
  await search.fill("svelte");
  await about
    .locator("summary")
    .filter({ hasText: /^svelte /i })
    .waitFor();
  await page.setViewportSize({ width: 390, height: 650 });
  assert.ok(await about.evaluate((el) => el.scrollWidth <= el.clientWidth));
  await button("Back to About").click();
  await page.keyboard.press("Escape");
  assert.equal(await delay.inputValue(), "7");
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
