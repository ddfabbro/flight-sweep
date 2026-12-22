import { chromium } from "playwright-core";

export const url = process.env.FLIGHTSWEEP_TEST_URL;
export async function openBrowser() {
  if (!url) throw Error("Run the browser tests through scripts/test.py");
  const channel = process.env.FLIGHTSWEEP_BROWSER;
  const browser = await chromium.launch({ channel });
  return {
    close: () => browser.close(),
    async newPage(options, seed = true) {
      const context = await browser.newContext({ locale: "en-US", timezoneId: "UTC", ...options });
      const page = await context.newPage();
      // Keep the existing calendar scenarios independent of the blank launch state.
      if (seed)
        await page.addInitScript(() => {
          if (!localStorage.getItem("sweep.workspace.v2"))
            localStorage.setItem(
              "sweep.workspace.v2",
              JSON.stringify({
                active: 0,
                forms: [
                  {
                    from: ["NRT"],
                    to: ["TBS"],
                    start: "2027-04-29",
                    end: "2027-05-05",
                    trip: "Round trip",
                    people: 1,
                    cabin: "Economy",
                    min: 3,
                    max: 24,
                    cap: 31,
                    minEfficiency: 1,
                    holidays: [],
                    weekend: [0, 6],
                    currency: "USD",
                  },
                ],
              }),
            );
        });
      await page.clock.setFixedTime(new Date("2027-03-30T12:00:00Z"));
      return page;
    },
  };
}

export function mockDesktop() {
  window.calls = [];
  let fullscreen = false;
  Object.defineProperty(navigator, "userAgent", { value: "Windows" });
  window.__TAURI__ = {
    core: {
      invoke: async (name, args) => {
        if (name === "session") return [location.origin, "test"];
        window.calls.push(args);
        if (args.action === "fullscreen") return (fullscreen = !fullscreen);
        return false;
      },
    },
  };
}
