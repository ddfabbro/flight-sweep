"""Serve the same assets embedded by Tauri for local development and UI tests."""

import os
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from flightsweep import cache
from flightsweep.server import app

# scripts/dev.py keeps browser sessions out of the desktop app's fare cache.
if dev_cache := os.environ.get("FLIGHTSWEEP_DEV_CACHE"):
    cache.DB = Path(dev_cache)

app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "build/ui", html=True))
