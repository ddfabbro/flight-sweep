"""Serve the same assets embedded by Tauri for local development and UI tests."""

from pathlib import Path

from fastapi.staticfiles import StaticFiles

from flightsweep.server import app

app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "build/ui", html=True))
