"""Production data and display defaults must work beyond the demo itinerary."""

import re
import unittest
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import available_timezones

from flightsweep import cache, server
from scripts.package import verify_timezones

ROOT = Path(__file__).resolve().parents[1]


class PortabilityTests(unittest.TestCase):
    def test_airport_timezones_are_self_contained(self):
        verify_timezones(files("tzdata") / "zoneinfo")
        with TemporaryDirectory() as empty, self.assertRaises(FileNotFoundError):
            verify_timezones(Path(empty))

    def test_search_market_tracks_the_departure_airport(self):
        for origin, destination in [("SYD", "SIN"), ("LIS", "GRU"), ("JNB", "CPT")]:
            search = server.Search(
                origin=origin,
                destination=destination,
                outbound="2030-01-01",
                people=1,
                cabin="Economy",
                hours=24,
                force_refresh=True,
            )
            with (
                patch.object(server.SearchFlights, "_fetch_flights", return_value=[]) as fetch,
                patch.object(cache, "put"),
            ):
                server.matched_fares(search, lambda: False, None)
            self.assertEqual(fetch.call_args.kwargs["country"], server.airports[origin]["country"])

    def test_cache_locations(self):
        with TemporaryDirectory() as folder, patch.object(Path, "home", return_value=Path(folder)):
            home = Path(folder)
            with (
                patch.dict(
                    cache.os.environ,
                    {"XDG_CACHE_HOME": str(home / "xdg"), "LOCALAPPDATA": str(home / "local")},
                ),
                patch.object(cache.sys, "platform", "linux"),
            ):
                self.assertEqual(cache.cache_root(), home / "xdg")
                cache.os.environ["XDG_CACHE_HOME"] = "relative"
                self.assertEqual(cache.cache_root(), home / ".cache")
            with patch.object(cache.sys, "platform", "darwin"):
                self.assertEqual(cache.cache_root(), home / "Library" / "Caches")
            with (
                patch.object(cache.sys, "platform", "win32"),
                patch.dict(cache.os.environ, {"LOCALAPPDATA": str(home / "local")}),
            ):
                self.assertEqual(cache.cache_root(), home / "local")

    def test_no_fixed_regions_in_runtime_or_packaging(self):
        zones = {zone for zone in available_timezones() if "/" in zone}
        airport_key = re.compile(r"""(?:^|[,{])\s*["']?([A-Z]{3})["']?\s*:\s*["']""", re.MULTILINE)
        airport_list = re.compile(r"""["']((?:[A-Z]{3} ){2,}[A-Z]{3})["']""")
        fixed_locale = re.compile(
            r"""(?:toLocale\w*|Intl\.\w+)\(\s*\[?["'][a-z]{2,3}-[A-Z]{2}["']"""
        )
        home_path = re.compile(r"""(?:[a-zA-Z]:[\\/]+Users[\\/]+|/(?:Users|home)/)[\w.-]+""")
        for folder in ("src/flightsweep", "frontend/src", "scripts", "src-tauri/src"):
            for path in (ROOT / folder).rglob("*"):
                if path.suffix not in {".py", ".svelte", ".js", ".rs"}:
                    continue
                with self.subTest(path=path.relative_to(ROOT)):
                    source = path.read_text(encoding="utf8")
                    literals = set(re.findall(r"""["']([\w.+/-]+)["']""", source))
                    self.assertFalse(literals & zones, literals & zones)
                    if path.suffix in {".svelte", ".js"}:
                        pinned = set(airport_key.findall(source))
                        for codes in airport_list.findall(source):
                            pinned.update(codes.split())
                        self.assertFalse(pinned.intersection(server.airports))
                    self.assertNotRegex(source, fixed_locale)
                    self.assertNotRegex(source, home_path)
