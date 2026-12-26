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
        # The outbound flight without its return keeps Google's round-trip price.
        self.assertEqual(
            [(row["out"]["depart"], bool(row["back"])) for row in result["rows"]],
            [("08:00", False), ("20:00", True)],
        )
        self.assertTrue(result["partial"])
        self.assertEqual(
            result["issues"],
            [{"reason": f"Return lookup for the 08:00 departure. {error}", "count": 1}],
        )

    def test_max_price_skips_returns_of_dearer_outbounds(self):
        outbounds = [
            flight("NRT", "TBS", datetime(2027, 4, 29, hour), price)
            for hour, price in [(8, 900), (10, 300), (12, None), (14, 500), (16, 501)]
        ]
        back = flight("TBS", "NRT", datetime(2027, 5, 3, 9), 700)
        full = self.s.model_copy(update={"inbound": server.date(2027, 5, 3)})
        capped = full.model_copy(update={"max_price": 500})
        with patch.object(
            server.SearchFlights, "_fetch_flights", side_effect=[outbounds] + [[back]] * 3
        ) as fetch:
            result = server.matched_fares(capped, lambda: False, self.grid.client)
        # The limit itself still qualifies, and an unpriced flight may have a priced return.
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(
            sorted(row["out"]["depart"] for row in result["rows"]), ["10:00", "12:00", "14:00"]
        )
        self.assertFalse(result["partial"])
        self.assertTrue(server.cached([capped], pages=True)[0]["complete"])

        # A lower limit needs no requests, and a higher one requests only the added returns.
        lower = full.model_copy(update={"max_price": 300})
        with patch.object(server.SearchFlights, "_fetch_flights") as fetch:
            server.matched_fares(lower, lambda: False, self.grid.client)
        fetch.assert_not_called()
        higher = full.model_copy(update={"max_price": 501})
        with patch.object(server.SearchFlights, "_fetch_flights", return_value=[back]) as fetch:
            server.matched_fares(higher, lambda: False, self.grid.client)
        self.assertEqual(fetch.call_count, 1)

        # A price in another currency can't be compared with the limit.
        foreign = outbounds[0].model_copy(update={"currency": "JPY"})
        self.assertEqual(server.within_price(capped, [foreign]), [foreign])

        # Capped results stay apart from full ones. Scans and one-way searches ignore the limit.
        self.assertNotIn("max_price", cache.key(full))
        self.assertNotEqual(cache.key(full), cache.key(capped))
        self.assertEqual(cache.key(full, "page"), cache.key(capped, "page"))
        for same in ({"scan": True}, {"inbound": None}):
            self.assertEqual(
                cache.key(full.model_copy(update=same)), cache.key(capped.model_copy(update=same))
            )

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
        # Only an unpriced flight links to its own returns.
        unpriced = flight("NRT", "TBS", datetime(2027, 4, 29, 16), None)
        fresh = scan.model_copy(update={"force_refresh": True})
        with patch.object(
            server.SearchFlights, "_fetch_flights", return_value=[unpriced, cheap, dear]
        ):
            rows = server.matched_fares(fresh, lambda: False, self.grid.client)["rows"]
        self.assertEqual([row["cost"] for row in rows], [700, 900, None])
        self.assertEqual(rows[0]["url"], rows[1]["url"])
        self.assertNotEqual(rows[0]["url"], rows[2]["url"])
        # Scans never answer a full search, and both share the cached outbound page.
        self.assertNotEqual(cache.key(full), cache.key(scan))
        self.assertEqual(cache.key(full, "page"), cache.key(scan, "page"))
        self.assertNotIn("scan", cache.key(full))

    def test_cached_pages_give_other_searches_a_head_start(self):
        early, late, unpriced = (
            flight("NRT", "TBS", datetime(2027, 4, 29, hour), price)
            for hour, price in [(8, 300), (12, 500), (16, None)]
        )
        back = flight("TBS", "NRT", datetime(2027, 5, 3, 9), 320)
        no_price = flight("TBS", "NRT", datetime(2027, 5, 3, 9), None)
        full = self.s.model_copy(update={"inbound": server.date(2027, 5, 3)})
        self.assertEqual(server.cached([full], pages=True), {})

        limited = full.model_copy(update={"max_price": 400})
        with patch.object(
            server.SearchFlights,
            "_fetch_flights",
            side_effect=[[early, late, unpriced], [back], [no_price]],
        ):
            result = server.matched_fares(limited, lambda: False, self.grid.client)
        # The unpriced flight is still checked and listed last, and the search is complete.
        self.assertFalse(result["partial"])
        self.assertEqual(result["issues"], [])
        self.assertEqual([row["cost"] for row in result["rows"]], [320, None])
        start = server.cached([full], pages=True)[0]
        self.assertFalse(start["complete"])
        self.assertEqual(
            [(r["cost"], r["back"] is not None) for r in start["rows"]],
            [(320, True), (500, False), (None, True)],
        )
        self.assertTrue(server.cached([limited], pages=True)[0]["complete"])
        fresh = full.model_copy(update={"force_refresh": True})
        self.assertEqual(server.cached([fresh], pages=True), {})

        # Only the missing return page is requested. Google's unpriced page is cached too.
        with patch.object(server.SearchFlights, "_fetch_flights", return_value=[back]) as fetch:
            result = server.matched_fares(full, lambda: False, self.grid.client)
        self.assertEqual(fetch.call_count, 1)
        self.assertFalse(result["partial"])
        self.assertEqual([row["cost"] for row in result["rows"]], [320, 320, None])
        start = server.cached([full], pages=True)[0]
        self.assertTrue(start["complete"])
        self.assertEqual(start["rows"], result["rows"])
        # A result built only from cached pages counts as cached, and one with requests does not.
        with patch.object(server, "matched_fares", return_value=dict(result, requests=1)):
            other = full.model_copy(update={"hours": 12})
            self.assertNotIn("cached", server.search(other, None, self.grid))
        with patch.object(server.SearchFlights, "_fetch_flights") as fetch:
            self.assertTrue(server.search(full, None, self.grid)["cached"])
        fetch.assert_not_called()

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
