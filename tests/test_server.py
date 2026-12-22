"""Local checks with no Google traffic."""

import json
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from flightsweep import catalog, server


class Tests(unittest.TestCase):
    def test_airport_catalog(self):
        metros = 0
        for code, airport in server.airports.items():
            self.assertTrue(airport["city"], code)
            self.assertTrue(airport["name"], code)
            self.assertEqual(len(airport["country"]), 2, code)
            if "metro" in airport:
                metros += 1
                self.assertTrue(airport["metro"]["name"], code)
        self.assertTrue(metros)

    def test_prebuilt_airport_catalog(self):
        # Packaged apps read the file that packaging wrote, never the airport tables.
        with TemporaryDirectory() as tmp:
            prebuilt = Path(tmp) / "airports.json"
            prebuilt.write_bytes(catalog.encode(catalog.build()))
            with (
                patch.object(catalog, "PREBUILT", prebuilt),
                patch.object(catalog, "build", side_effect=AssertionError),
            ):
                self.assertEqual(catalog.load(), (server.airports, server.airports_json))

    def test_round_trip_filters(self):
        search = server.Search(
            origin="HND",
            destination="LHR",
            outbound="2027-04-27",
            inbound="2027-05-03",
            people=2,
            cabin="Premium economy",
            hours=20,
            currency="KWD",
        )
        filters = server.search_filters(search)
        self.assertEqual(filters.passenger_info.adults, 2)
        self.assertEqual(filters.seat_type, server.SeatType.PREMIUM_ECONOMY)
        self.assertEqual(filters.trip_type, server.TripType.ROUND_TRIP)
        self.assertEqual(
            [
                (leg.departure_airport[0][0].name, leg.arrival_airport[0][0].name, leg.travel_date)
                for leg in filters.flight_segments
            ],
            [("HND", "LHR", "2027-04-27"), ("LHR", "HND", "2027-05-03")],
        )

    def test_currency_menu_matches_validation(self):
        params = {
            "origin": "HND",
            "destination": "LHR",
            "outbound": "2027-04-27",
            "people": 1,
            "cabin": "Economy",
            "hours": 20,
        }
        menu = server.currencies()
        self.assertEqual((menu["default"], len(menu["codes"])), ("USD", 71))
        self.assertEqual(server.currencies("JP")["default"], "JPY")
        for currency in menu["codes"]:
            server.Search(**params, currency=currency)
        with self.assertRaisesRegex(ValueError, "Unsupported currency"):
            server.Search(**params, currency="ZZZ")

    def test_spacing(self):
        pace = server.Pacing()
        clock = [100.0]

        def wait(n):
            clock[0] += n

        with (
            patch.object(server.time, "monotonic", lambda: clock[0]),
            patch.object(server.time, "sleep", wait),
        ):
            pace.wait(2, lambda: False)
            pace.wait(2, lambda: False)
            self.assertEqual(clock[0], 102.0)
            pace.pause(60)
            with self.assertRaises(server.Blocked):
                pace.wait(2, lambda: False)
            with self.assertRaises(server.Cancelled):
                pace.wait(2, lambda: True)

    def test_429(self):
        transport = Mock()
        session = transport._session.return_value
        session.get.return_value = SimpleNamespace(status_code=429, headers={"retry-after": "120"})
        client = server.PacedClient(transport, SimpleNamespace(delay=2, timeout=45), lambda: False)
        with patch.object(server, "pace", server.Pacing()):
            with self.assertRaises(server.Blocked):
                client.get("https://example.com")
            with self.assertRaises(server.Blocked):
                client.get("https://example.com")
            self.assertGreater(server.pace.cooldown - server.time.monotonic(), 118)
            session.get.assert_called_once_with("https://example.com", timeout=45)

    def test_diagnostics(self):
        self.assertIn("45 seconds", server.reason(TimeoutError(), 45))
        self.assertIn("connection", server.reason(ConnectionError(), 45))
        self.assertIn("readable", server.reason(server.SearchParseError("parse"), 45))
        self.assertEqual(server.reason(server.PageError("Error page."), 45), "Error page.")

    def test_missing_price(self):
        from datetime import datetime
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as temp, patch.object(server.cache, "DB", Path(temp) / "test.db"):
            s = server.Search(
                origin="NRT",
                destination="TBS",
                outbound="2027-04-29",
                people=1,
                cabin="Economy",
                hours=24,
            )
            segment = SimpleNamespace(
                departure_datetime=datetime(2027, 4, 29, 11),
                departure_airport=server.Airport.NRT,
                arrival_airport=server.Airport.TBS,
            )
            flight = SimpleNamespace(legs=[segment], duration=1020, price=None, currency="USD")
            with patch.object(
                server.SearchFlights, "_fetch_flights", return_value=[flight, flight]
            ):
                result = server.matched_fares(s, lambda: False, None)
                self.assertTrue(result["partial"])
                self.assertEqual(result["issues"][0]["count"], 2)
                self.assertIn("without a price", result["issues"][0]["reason"])

    def test_withheld_page(self):
        def page(rows, airlines):
            payload = [None] * 24
            payload[2] = rows
            payload[7] = [None, [[], airlines]]
            return SimpleNamespace(
                text="<script>AF_initDataCallback({key: 'ds:1', hash: '1', data:"
                + json.dumps(payload)
                + ", sideChannel: {}});</script>"
            )

        # Google names the route's airlines but leaves the itineraries to the browser.
        self.assertTrue(server.withheld(page(None, [["KC", "Air Astana"]])))
        # With no airlines, Google has nothing for the route.
        self.assertFalse(server.withheld(page(None, [])))
        self.assertFalse(server.withheld(page([[]], [["KC", "Air Astana"]])))
        self.assertFalse(server.withheld(SimpleNamespace(text="<html></html>")))
        self.assertFalse(server.withheld(None))

    def test_withheld_fares_are_reported_not_cached(self):
        from datetime import datetime

        s = server.Search(
            origin="HND,NRT",
            destination="NQZ",
            outbound="2027-07-15",
            inbound="2027-07-19",
            people=1,
            cabin="Economy",
            hours=48,
            currency="JPY",
        )
        leg = SimpleNamespace(
            departure_datetime=datetime(2027, 7, 15, 11),
            arrival_datetime=datetime(2027, 7, 15, 21),
            departure_airport=server.Airport.NRT,
            arrival_airport=server.Airport.NQZ,
            airline="KC",
            flight_number="1",
        )
        out = SimpleNamespace(
            legs=[leg],
            duration=900,
            price=90000,
            currency="JPY",
            model_dump_json=lambda **_: "{}",
        )
        with (
            TemporaryDirectory() as temp,
            patch.object(server.cache, "DB", Path(temp) / "test.db"),
            patch.object(server, "withheld", return_value=True),
        ):
            with patch.object(server.SearchFlights, "_fetch_flights", return_value=[]):
                result = server.matched_fares(s, lambda: False, None)
            self.assertTrue(result["withheld"])
            self.assertTrue(result["partial"])
            self.assertEqual(result["rows"], [])
            [issue] = result["issues"]
            self.assertEqual(issue["reason"], server.WITHHELD)
            self.assertTrue(issue["link"].startswith("https://www.google.com/travel/flights?"))
            self.assertIn("curr=JPY", issue["link"])
            # A later search must ask Google again rather than reuse "no flights".
            with closing(server.cache.connect()) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM fares").fetchone()[0], 0)

            # Return pages can be withheld too. The outbound page still answers.
            with (
                patch.object(server.SearchFlights, "_fetch_flights", side_effect=[[out], []]),
                patch.object(server.cache, "put"),
            ):
                result = server.matched_fares(s, lambda: False, None)
            self.assertFalse(result["withheld"])
            self.assertTrue(result["partial"])
            [issue] = result["issues"]
            self.assertTrue(issue["reason"].startswith("Return fares for the 11:00 departure."))
            self.assertIn("/travel/flights?", issue["link"])

    def test_wrong_currency(self):
        self.assertIsNone(server.offer(SimpleNamespace(price=10, currency="USD"), None, "", "EUR"))


if __name__ == "__main__":
    unittest.main()
