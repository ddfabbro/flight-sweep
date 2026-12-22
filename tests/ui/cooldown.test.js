import assert from "node:assert/strict";
import { openBrowser, url } from "./browser.js";
const browser = await openBrowser();
try {
  const p = await browser.newPage({ viewport: { width: 1240, height: 850 } });
  let timed = true;
  await p.route("**/search", async (r) =>
    r.fulfill(
      timed
        ? { status: 429, headers: { "Retry-After": "17" }, json: { detail: "Rate limit" } }
        : { status: 424, json: { detail: "Unsupported browser" } },
    ),
  );
  await p.goto(url);
  const search = p.locator(".filters .primary");
  const cleanup = () =>
    p.waitForResponse((r) => r.request().method() === "DELETE" && r.url().includes("/grids/"));
  const paused = cleanup();
  await search.click();
  await p.getByText("Retry in 17s").waitFor();
  assert.equal((await paused).status(), 204);
  await p.clock.setFixedTime(new Date("2027-03-30T12:00:18Z"));
  await p.getByText("Ready to retry").waitFor({ timeout: 3000 });
  timed = false;
  const unsupported = cleanup();
  await search.click();
  await p.getByText("Unsupported browser").waitFor();
  assert.equal(await p.locator(".progressTitle .eta").count(), 0);
  assert.equal((await unsupported).status(), 204);

  // Stop must release this specific grid even when a worker is awaiting a response.
  await p.unroute("**/search");
  let release;
  const held = new Promise((resolve) => (release = resolve));
  await p.route("**/search", async (route) => {
    await held;
    await route.abort();
  });
  const pending = p.waitForRequest("**/search");
  await search.click();
  const id = (await pending).postDataJSON().grid_id;
  const stopped = cleanup();
  await p.getByRole("button", { name: /Stop search/ }).click();
  const response = await stopped;
  release();
  assert.equal(response.status(), 204);
  assert.equal(new URL(response.url()).pathname, "/grids/" + id);
} finally {
  await browser.close();
}
