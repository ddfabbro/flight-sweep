# Using FlightSweep

## Compare trips

- Search by airport name, city, IATA airport code or a metropolitan area code from the airport catalog. Select multiple airports to compare routes. Each departure and return shows both airports in travel order.
- On first launch, the device locale sets the currency when supported. You can change it in the toolbar. USD is the fallback. Saved currency and weekend choices take priority.
- The calendar uses your device's date format and week order. Check the selected weekend days in **Holidays** before searching.
- Trip length includes the departure and return dates.
- PTO excludes selected weekends and public holidays. An overlapping holiday counts once.
- Efficiency is trip length divided by PTO. A six-day trip using two PTO days scores **3.00×**. Trips requiring no PTO rank first.
- Sort by price, trip length, PTO required or PTO efficiency. Select the same heading again to reverse the order. The lowest visible fares are green. Flight times are local. A +1 arrival is the following day.

Select **Expand results** beside the flight count to hide the search form for that tab. Select **Restore search form** or press **Esc** to bring it back. The progress bar stays visible and you can still stop a running search.

## Control the search size

Shorter windows, longer minimum trips and stricter PTO filters reduce date combinations before querying. Duration filters the available flights. The estimate counts eligible date pairs per search route and omits complete cache hits. Airports searched together count as one route. With **Quick scan** on, it includes the scan and the full check of the cheapest date pairs.

A round trip loads one page of outbound flights, then one page of returns for each outbound flight. A new search first shows the fares that cached pages already contain, then requests the missing pages. A **from** price marks a flight whose returns are still to be checked.

**Max price** cuts the return pages. It is the round-trip total for all travelers in the selected currency. The slider reaches ¥500,000 for economy and ¥1,000,000 for other cabins, or a similar amount in other currencies. Its last position is **Any**. Google prices each outbound flight from its cheapest round trip, so FlightSweep skips the returns of every outbound flight already over the limit, and the table hides dearer fares. It still loads the outbound page for each date pair, because prices are unknown until then, and it still checks outbound flights that Google lists without a price. The time estimate can't predict how many returns the limit skips, so a search can finish sooner than shown. Lowering the limit filters the table at once. Raising it needs a new search, which reuses the cached pages. Changing the currency clears the limit.

Each Google request takes about 2 seconds of spacing, and every date pair needs at least one. Two settings cut the number of requests:

- **Search airports together** is on by default. When you select several airports, such as NRT and HND, one request covers all of them for each date pair. Google prices a search in the departure country's market, so departures from different countries get one request per country. In tests Google kept the cheapest fare for every airport but sometimes left out a pricier alternative. Turn it off to search each airport route separately.
- **Quick scan** loads only the outbound page for every date pair and keeps Google's round-trip price for each outbound flight. FlightSweep then checks returns for the 10, 20 or 50 cheapest date pairs. When date pairs share a price, those needing less PTO are checked first. Unchecked rows show **Return not checked** and a **from** price. That price can be lower than a fare you can book within your duration limit, because the return was not checked. The progress line shows how many date pairs were scanned and how many had their returns checked.

Google can list a flight without its price, which then loads only in a browser. The table shows these flights with their times, trip length and PTO, and **See price** opens them in Google Flights. Price sorting puts them last, **Max price** never hides them, and they don't count toward the lowest fare or the date pairs a quick scan checks. They can cost less than the fares shown.

For some routes and dates Google leaves out the flights as well. The table then shows one row for the date pair with its trip length and PTO, and **See flights** opens those dates in Google Flights. These rows follow the trip length and PTO filters. **Max price** and the flight duration filter can't apply to them, so a flight you open there can be over your limits. When Google leaves out only the returns of an outbound flight, the table keeps that flight as **Return not checked** and **Details** links to its returns.

A return lookup that fails, for example on a timeout, also keeps its outbound flight as **Return not checked** with Google's **from** price. The date pair is marked partial, and searching again retries only the missing returns.

Long result lists show 200 rows at a time. Scroll down or select **Show 200 more** to see more. Sorting and filters still apply to every result.

Progress measures checked searches. Green marks cached results, blue marks new successes, orange marks partial results and red marks failed searches. Search details distinguish successful, cached, partial, failed and remaining lookups. If a request is blocked, check **Details** before retrying. Partial and failed searches remain eligible for retry.

- A provider retry interval takes precedence. Without one, HTTP 403 and HTTP 429 pause requests across tabs for 60 seconds.
- Google's verification page usually clears with fresh cookies. FlightSweep clears them and retries once. A second verification page pauses requests across tabs for 60 seconds.
- A Google error page without flight data is retried once. If it returns, only that lookup fails and the search continues. Its date pair is marked partial or failed so you can retry it later.
- An unsupported browser page stops a search without giving a retry time. FlightSweep shows the reason and waits for you to search again.
- Cached results remain available during a pause. FlightSweep never starts a live retry automatically.

## Data and privacy

- The app contacts Google Flights for fares. Search parameters include dates, airports, travelers, cabin and currency.
- The desktop app starts its own local API on a free loopback port and authenticates requests with a per-launch token. Launching FlightSweep again focuses the existing window.
- A new profile opens with a blank search. FlightSweep saves the active tab, search forms, holiday selections and result views locally. Reopening loads unexpired fares from the cache. Choose **Search flights** to fetch missing or expired fares. Theme, currency and search settings are saved in the webview profile. The SQLite cache stores successful results and flight pages. The default retention is six hours.
- Use **Settings** to clear the fare cache or force a refresh. Clearing cached fares does not erase preferences.
- The fare cache lives in `%LOCALAPPDATA%/FlightSweep` on Windows and `~/Library/Caches/FlightSweep` on macOS. Linux uses `$XDG_CACHE_HOME/FlightSweep` or `~/.cache/FlightSweep`.

## About FlightSweep

Open **Settings → About FlightSweep** for the version, build date, Git revision and release notes. **Open-source libraries** lets you search the bundled notices by name, version or license without going online. The repository and issue links open in your browser.

**Copy system information** copies the version, platform, build timestamp, Git revision and browser engine identification. It excludes your searches, cached fares and preferences.

## Desktop shortcuts

| Keys | Action |
| --- | --- |
| F11 | Toggle fullscreen independently of expanded results |
| Escape | Dismiss the current menu or dialog, leave fullscreen or restore the search form |
| Ctrl+T / Ctrl+W | Add or close a search tab. Closing the only tab quits the app. |
| Ctrl+Tab / Ctrl+Shift+Tab | Next or previous tab |
| Ctrl+1 through Ctrl+8 / Ctrl+9 | Select a tab by position or jump to the last tab |
| Ctrl+, | Search settings |
| Ctrl+plus / Ctrl+minus / Ctrl+0 | Zoom in, zoom out or reset zoom |

Use Command for letter shortcuts on macOS. Drag tabs to reorder them or middle-click to close one. Turn on **Completion notifications** in settings to request a system notification when a search finishes in the background. On Windows, the Tauri notification plugin requires an installed app. The portable EXE does not register for Windows notifications.
