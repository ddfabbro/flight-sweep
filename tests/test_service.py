import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from flightsweep.desktop import ORIGINS, local_server, private_api


class ServiceTests(unittest.TestCase):
    def test_private_api(self):
        with local_server(application=private_api("secret")) as url:
            with self.assertRaises(HTTPError) as error:
                urlopen(url + "airports", timeout=5)
            self.assertEqual(error.exception.code, 403)
            # The bundled UI belongs to Tauri. The sidecar exposes only API routes.
            with self.assertRaises(HTTPError) as missing:
                urlopen(Request(url, headers={"Authorization": "Bearer secret"}), timeout=5)
            self.assertEqual(missing.exception.code, 404)
            for origin in ORIGINS:
                headers = {"Origin": origin, "Sec-Fetch-Site": "cross-site"}
                preflight = Request(
                    url + "cached",
                    method="OPTIONS",
                    headers={
                        **headers,
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "authorization,content-type",
                    },
                )
                with urlopen(preflight, timeout=5) as res:
                    self.assertEqual(res.headers["Access-Control-Allow-Origin"], origin)
                headers["Authorization"] = "Bearer secret"
                with urlopen(Request(url + "currencies", headers=headers), timeout=5) as res:
                    self.assertIn(b"USD", res.read())
                    self.assertEqual(res.headers["Access-Control-Allow-Origin"], origin)
