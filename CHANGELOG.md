# Changelog

## Unreleased

- Explain when Google Flights leaves a route's fares out of its search page, link each affected date pair to Google Flights, and check those dates again on the next search instead of caching them as having no flights.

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
