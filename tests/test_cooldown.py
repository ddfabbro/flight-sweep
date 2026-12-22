"""Provider signals and shared cooldown behavior without network requests."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse

from flightsweep import server
from flightsweep.desktop import local_server


def paced(*responses):
    """A client over a mock transport that answers with responses in turn."""
    transport = Mock()
    transport._session.return_value.get.side_effect = responses
    # No spacing: these tests check pauses and retries, not pacing.
    return transport, server.PacedClient(
        transport, SimpleNamespace(delay=0, timeout=30), lambda: False
    )


class CooldownTests(unittest.TestCase):
    def request(self, status=200, page=None, after=""):
        response = SimpleNamespace(status_code=status, headers={"retry-after": after})
        # A verification page is fetched twice.
        _, client = paced(response, response)
        pace = server.Pacing()
        with (
            patch.object(server, "pace", pace),
            patch.object(server, "_blocked_page_reason", return_value=page),
            self.assertLogs(server.__name__, level="WARNING"),
            self.assertRaises(server.Blocked),
        ):
            client.get("https://example.com")
        return pace

    def test_transport_respects_provider_interval(self):
        app = FastAPI()

        @app.get("/")
        def limited():
            return Response(status_code=429, headers={"Retry-After": "90"})

        client = server.PacedClient(
            server.Transport(), SimpleNamespace(delay=2, timeout=5), lambda: False
        )
        with local_server(app) as url, patch.object(server, "pace", server.Pacing()):
            with self.assertLogs(server.__name__), self.assertRaises(server.Blocked):
                client.get(url, impersonate="chrome", allow_redirects=True)
            self.assertGreater(server.pace.remaining(), 85)

    def test_verification_retries_once_with_fresh_cookies(self):
        app = FastAPI()
        seen = []

        @app.get("/flights")
        def flights(request: Request, always: bool = False):
            seen.append(dict(request.cookies))
            if always or len(seen) == 1 or "flag" in request.cookies:
                # Like Google's /sgsync check, the cookie keeps this session redirected.
                response = RedirectResponse("/sgsync")
                response.set_cookie("flag", "1")
                return response
            return Response("fares")

        @app.get("/sgsync")
        def verifying():
            return Response("Verifying...")

        transport = server.Transport()
        flagged = []
        reset = transport._reset_cookies

        def reset_cookies():
            flagged.append(transport._session().cookies.get("flag"))
            reset()

        transport._reset_cookies = reset_cookies
        client = server.PacedClient(transport, SimpleNamespace(delay=0, timeout=5), lambda: False)
        with local_server(app) as url, patch.object(server, "pace", server.Pacing()):
            response = client.get(url + "flights", impersonate="chrome", allow_redirects=True)
            self.assertEqual(response.text, "fares")
            self.assertEqual(server.pace.remaining(), 0)
            self.assertEqual((flagged, seen), (["1"], [{}, {}]))
            with (
                self.assertLogs(server.__name__, level="WARNING"),
                self.assertRaisesRegex(server.Blocked, "even with fresh cookies"),
            ):
                client.get(url + "flights?always=1", impersonate="chrome", allow_redirects=True)
            self.assertEqual(server.pace.remaining(), 60)
        self.assertEqual((flagged, client.requests), (["1", "1"], 4))

    def test_fallback_only_for_access_restrictions(self):
        for status, page in [(403, None), (429, None), (200, "verification")]:
            with self.subTest(status=status, page=page):
                self.assertEqual(self.request(status, page).remaining(), 60)
        self.assertEqual(self.request(page="unsupported").remaining(), 0)

    def test_error_page_retries_then_fails_only_this_lookup(self):
        error = SimpleNamespace(status_code=200, headers={})
        fares = Mock(status_code=200, headers={})
        transport, client = paced(error, fares, error, error)
        with patch.object(server, "pace", server.Pacing()):
            with patch.object(server, "_blocked_page_reason", side_effect=["error_response", None]):
                self.assertIs(client.get("https://example.com"), fares)
            with (
                patch.object(server, "_blocked_page_reason", return_value="error_response"),
                self.assertRaisesRegex(server.PageError, "error page without flight data"),
            ):
                client.get("https://example.com")
            self.assertEqual(server.pace.remaining(), 0)
        transport._reset_cookies.assert_not_called()
        self.assertEqual(client.requests, 4)

    def test_explicit_interval_and_shared_reason(self):
        pace = self.request(429, after="17")
        self.assertEqual(pace.remaining(), 17)
        with self.assertRaisesRegex(server.Blocked, "HTTP 429"):
            pace.wait(1, lambda: False)
        self.assertEqual(self.request(503, after="180").remaining(), 180)

    def test_http_date(self):
        with patch.object(server.time, "time", return_value=0):
            self.assertEqual(server.retry_seconds("Thu, 01 Jan 1970 00:01:30 GMT"), 90)
            self.assertIsNone(server.retry_seconds("not a date"))
