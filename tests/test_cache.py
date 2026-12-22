"""Offline regression checks for expiration, key isolation and resumption."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fli.models import Airline, FlightLeg, FlightResult

from flightsweep import cache, server


def flight(origin, destination, depart, price=500):
    leg = FlightLeg(
        airline=Airline.NH,
        flight_number=str(depart.hour),
        departure_airport=server.Airport[origin],
        arrival_airport=server.Airport[destination],
        departure_datetime=depart,
        arrival_datetime=depart.replace(hour=depart.hour + 2),
        duration=120,
    )
    return FlightResult(legs=[leg], price=price, currency="USD", duration=120, stops=0)


class CacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = patch.object(cache, "DB", Path(temp.name) / "test.sqlite3")
        db.start()
        self.addCleanup(db.stop)
        self.grid = server.GridSession()
        self.s = server.Search(
            origin="NRT",
            destination="TBS",
            outbound="2027-04-29",
            people=1,
            cabin="Economy",
            hours=24,
        )

    def test_expiry(self):
        key = cache.key(self.s)
        with patch.object(cache.time, "time", return_value=10000):
            cache.put(key, {"rows": []}, 6)
        with patch.object(cache.time, "time", return_value=14000):
            self.assertFalse(cache.read_many([key], 1))
            self.assertTrue(cache.read_many([key], 6))
        with patch.object(cache.time, "time", return_value=32000):
            self.assertFalse(cache.read_many([key], 24))

    def test_summary(self):
        with patch.object(cache.time, "time", return_value=10000):
            cache.put(cache.key(self.s), {"rows": [{"cost": 10}]}, 6)
            shorter = self.s.model_copy(update={"retention": 1})
            other = shorter.model_copy(update={"hours": 12})
            self.assertEqual(
                server.cached([shorter, other], preview=True), {"hits": 1, "expires": 13600}
            )
            self.assertEqual(server.cached([self.s], preview=True), {"hits": 1, "expires": 31600})
        with patch.object(cache.time, "time", return_value=14000):
            self.assertEqual(server.cached([shorter], preview=True), {"hits": 0, "expires": None})
            self.assertEqual(server.cached([self.s], preview=True)["hits"], 1)

    def test_dimensions(self):
        key = cache.key(self.s)
        for field, val in {
            "people": 2,
            "cabin": "First",
            "hours": 10,
            "currency": "EUR",
            "origin": "HND",
            "destination": "CDG",
            "inbound": "2027-05-01",
        }.items():
            other = server.Search(**{**self.s.model_dump(), field: val})
            self.assertNotEqual(key, cache.key(other))
        self.assertEqual(
            key, cache.key(self.s.model_copy(update={"delay": 5, "timeout": 30, "retention": 1}))
        )

    def test_force_refresh(self):
        normal = self.s.model_copy(update={"outbound": server.date.today()})
        force = normal.model_copy(update={"force_refresh": True})
        self.assertEqual(cache.key(normal), cache.key(force))
        old = {"rows": [{"cost": 111}], "partial": False, "stamp": cache.time.time()}
        fresh = {"rows": [{"cost": 222}], "partial": False, "stamp": cache.time.time()}
        cache.put(cache.key(normal), old, 6)
        self.assertEqual(server.cached([force, normal]), {1: old})
        with patch.object(server, "matched_fares", return_value=fresh) as live:
            self.assertEqual(server.search(force, None, self.grid), fresh)
            self.assertEqual(server.search(normal, None, self.grid)["rows"], fresh["rows"])
            self.assertEqual(live.call_count, 1)

    def test_refresh_bypasses_leg_cache(self):
        s = self.s.model_copy(update={"inbound": server.date(2027, 5, 3), "force_refresh": True})
        from types import SimpleNamespace

        leg = SimpleNamespace(
            departure_datetime=datetime(2027, 4, 29, 9),
            departure_airport=server.Airport.NRT,
            arrival_airport=server.Airport.TBS,
        )
        outbound = SimpleNamespace(legs=[leg], duration=965, model_dump_json=lambda **kw: "{}")
        with (
            patch.object(cache, "read_many", side_effect=AssertionError("Unexpected cache read")),
            patch.object(server, "build_tfs", return_value="query"),
            patch.object(
                server.SearchFlights, "_fetch_flights", side_effect=[[outbound], []]
            ) as fetch,
        ):
            server.matched_fares(s, lambda: False, self.grid.client)
            self.assertEqual(fetch.call_count, 2)
            self.assertIs(fetch.call_args.args[0].flight_segments[0].selected_flight, outbound)

    def test_error_page_skips_one_return_lookup(self):
        early = flight("NRT", "TBS", datetime(2027, 4, 29, 8))
        late = flight("NRT", "TBS", datetime(2027, 4, 29, 20))
        back = flight("TBS", "NRT", datetime(2027, 5, 3, 9))
        error = server.PageError("Google returned an error page without flight data.")
        s = self.s.model_copy(update={"inbound": server.date(2027, 5, 3)})
        with (
            patch.object(
                server.SearchFlights, "_fetch_flights", side_effect=[[early, late], error, [back]]
            ),
            self.assertLogs(server.__name__, level="ERROR"),
        ):
            result = server.matched_fares(s, lambda: False, self.grid.client)
        self.assertEqual([row["out"]["depart"] for row in result["rows"]], ["20:00"])
        self.assertTrue(result["partial"])
        self.assertEqual(
            result["issues"],
            [{"reason": f"Return lookup for the 08:00 departure. {error}", "count": 1}],
        )

    def test_return_limit_pairs_cheapest_outbounds(self):
        outbounds = [
            flight("NRT", "TBS", datetime(2027, 4, 29, hour), price)
            for hour, price in [(8, 900), (10, 300), (12, None), (14, 500)]
        ]
        back = flight("TBS", "NRT", datetime(2027, 5, 3, 9))
        full = self.s.model_copy(update={"inbound": server.date(2027, 5, 3)})
        for limit, departures in [(2, ["10:00", "14:00"]), (3, ["08:00", "10:00", "14:00"])]:
            s = full.model_copy(update={"return_limit": limit})
            with patch.object(
                server.SearchFlights, "_fetch_flights", side_effect=[outbounds] + [[back]] * limit
            ) as fetch:
                result = server.matched_fares(s, lambda: False, self.grid.client)
            self.assertEqual(fetch.call_count, 1 + limit)
            self.assertEqual(sorted(row["out"]["depart"] for row in result["rows"]), departures)
            cache.clear()
        # Full searches keep their keys. Pages serve both, and limited results stay apart.
        self.assertNotIn("return_limit", cache.key(full))
        self.assertNotEqual(cache.key(full), cache.key(s))
        self.assertEqual(cache.key(full, "page"), cache.key(s, "page"))

    def test_scan_reads_only_outbound_page(self):
        cheap = flight("NRT", "TBS", datetime(2027, 4, 29, 8), 700)
        dear = flight("NRT", "TBS", datetime(2027, 4, 29, 12), 900)
        full = self.s.model_copy(update={"inbound": server.date(2027, 5, 3)})
        scan = full.model_copy(update={"scan": True})
        with patch.object(
            server.SearchFlights, "_fetch_flights", return_value=[cheap, dear]
        ) as fetch:
            result = server.matched_fares(scan, lambda: False, self.grid.client)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(
            [(r["cost"], r["back"]) for r in result["rows"]], [(700, None), (900, None)]
        )
        # Scans never answer a full search, and both share the cached outbound page.
        self.assertNotEqual(cache.key(full), cache.key(scan))
        self.assertEqual(cache.key(full, "page"), cache.key(scan, "page"))
        self.assertNotIn("scan", cache.key(full))

    def test_airports_searched_together(self):
        s = self.s.model_copy(update={"inbound": server.date(2027, 5, 3)})
        s = server.Search(**{**s.model_dump(), "origin": "NRT,HND", "destination": "TBS"})
        self.assertEqual(s.origin, "HND,NRT")
        legs = server.search_filters(s).flight_segments
        self.assertEqual([a.name for a, _ in legs[0].departure_airport], ["HND", "NRT"])
        self.assertEqual([a.name for a, _ in legs[1].arrival_airport], ["HND", "NRT"])
        outbounds = [
            flight("NRT", "TBS", datetime(2027, 4, 29, 8)),
            flight("HND", "TBS", datetime(2027, 4, 29, 10)),
            flight("KIX", "TBS", datetime(2027, 4, 29, 12)),
        ]
        backs = [
            [flight("TBS", "NRT", datetime(2027, 5, 3, 9))],
            [flight("TBS", "HND", datetime(2027, 5, 3, 9))],
        ]
        with patch.object(server.SearchFlights, "_fetch_flights", side_effect=[outbounds, *backs]):
            rows = server.matched_fares(s, lambda: False, self.grid.client)["rows"]
        self.assertEqual(
            sorted((r["out"]["from"], r["back"]["to"]) for r in rows),
            [("HND", "HND"), ("NRT", "NRT")],
        )
        overlap = s.model_copy(update={"destination": "HND,TBS", "outbound": server.date.today()})
        with self.assertRaises(server.HTTPException):
            server.search(overlap, None, self.grid)
        # One request is priced in one market, so its departures must share a country.
        mixed = s.model_copy(update={"origin": "HND,ICN", "outbound": server.date.today()})
        with self.assertRaises(server.HTTPException) as raised:
            server.search(mixed, None, self.grid)
        self.assertIn("different countries", raised.exception.detail)

    def test_incomplete_retried(self):
        s = self.s.model_copy(update={"outbound": server.date.today()})
        partial = {"rows": [], "partial": True, "stamp": cache.time.time()}
        complete = dict(partial, partial=False)
        with patch.object(
            server, "matched_fares", side_effect=[server.Blocked(), partial, complete]
        ) as fetch:
            with self.assertRaises(server.HTTPException):
                server.search(s, None, self.grid)
            self.assertFalse(server.cached([s]))
            server.search(s, None, self.grid)
            self.assertFalse(server.cached([s]))
            server.search(s, None, self.grid)
            self.assertTrue(server.search(s, None, self.grid)["cached"])
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(server.cached([s])[0], complete)
            cache.clear()
            self.assertFalse(server.cached([s]))


if __name__ == "__main__":
    unittest.main()
