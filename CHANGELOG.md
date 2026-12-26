# Changelog

## 0.2.0

- Group departure airports by country so each search uses the correct pricing market.
- Start in dark mode unless you have saved a theme preference.
- Find search speed, coverage and cache settings in separate sections, with Save and Cancel always visible.
- Set a maximum price to hide dearer fares and skip the return lookups of outbound flights that already cost more. It replaces the **Return lookups** setting, so every outbound flight within your filters is checked.
- Show how many date pairs a quick scan covered and how many had their returns checked, and stop counting reused return checks as new lookups.
- List flights that Google shows without a price, with a **See price** link to Google Flights.
- Show a row with trip length, PTO and a **See flights** link for dates whose flights Google shows only in a browser, instead of reporting no flights.
- Fill the window with the search form and results, and resize them with the sidebar.
- Keep an outbound flight with its **from** price when its return lookup fails, instead of dropping it from the results.
- Show the main airports first and under **All airports** for cities such as Beijing, London and New York, where smaller airfields used to hide or replace them.

## 0.1.0

- Compare round-trip fares across flexible dates and multiple airports.
- Filter by trip length, flight duration, PTO limit and PTO efficiency.
- Mark weekends and holidays to calculate time off.
- Compare the lowest matching fares and PTO in resizable search tabs.
- Reuse cached fares and restore previous searches.
- Speed up round trips by pairing returns with only the cheapest outbound flights.
- Search several airports in one request and scan date pairs before checking the cheapest.
- View build information and open-source notices in Settings.
- Package FlightSweep for Windows, macOS and Linux.
