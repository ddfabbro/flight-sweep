"""Grid lifetime and client sharing without contacting the flight provider."""

import asyncio
import unittest
from datetime import date, timedelta
from threading import Barrier
from unittest.mock import patch

from flightsweep import cache, server


class GridTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.first = await server.start_grid()
        self.addCleanup(server.release_grid, self.first)
        self.second = await server.start_grid()
        self.addCleanup(server.release_grid, self.second)

    def query(self, grid_id, days=1):
        return server.GridSearch(
            grid_id=grid_id,
            origin="HND",
            destination="LHR",
            outbound=date.today() + timedelta(days=days),
            inbound=date.today() + timedelta(days=10),
            people=1,
            cabin="Economy",
            hours=20,
            force_refresh=True,
        )

    async def test_concurrent_jobs_share_one_client_only_inside_a_grid(self):
        jobs = [self.query(self.first), self.query(self.first, 2), self.query(self.second)]
        self.assertEqual(cache.key(jobs[0]), cache.key(jobs[2]))
        self.assertEqual(cache.key(jobs[0]), cache.key(server.Search(**jobs[0].model_dump())))
        ready = Barrier(3, timeout=5)

        def lookup(s, cancelled, transport):
            ready.wait()
            return {"partial": True, "client": transport}

        with patch.object(server, "matched_fares", lookup):
            a, b, c = await asyncio.gather(*(server.grid_search(job, None) for job in jobs))
        self.assertIs(a["client"], b["client"])
        self.assertIsNot(a["client"], c["client"])
        self.assertEqual(server.grids[self.first].active, 0)

    async def test_stop_releases_session_and_rejects_late_jobs(self):
        grid = server.grids[self.first]
        await server.end_grid(self.first)
        self.assertTrue(grid.cancelled.is_set())
        self.assertTrue(grid.expiry.cancelled())
        self.assertFalse(server.grids[self.second].cancelled.is_set())
        with self.assertRaises(server.HTTPException) as error:
            await server.grid_search(self.query(self.first), None)
        self.assertEqual(error.exception.status_code, 410)

    async def test_abandoned_grid_expires_only_after_last_worker(self):
        async def busy(*args):
            await asyncio.sleep(0.02)
            self.assertIn(self.first, server.grids)

        with (
            patch.object(server, "GRID_IDLE_SECONDS", 0.01),
            patch.object(server.anyio.to_thread, "run_sync", busy),
        ):
            await server.grid_search(self.query(self.first), None)
            await asyncio.sleep(0.03)
        self.assertNotIn(self.first, server.grids)
