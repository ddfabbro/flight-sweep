"""Local, versioned cache. No cookies or raw Google pages are stored."""

import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path


def cache_root():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches"
    xdg = Path(os.environ.get("XDG_CACHE_HOME", ""))
    return xdg if xdg.is_absolute() else Path.home() / ".cache"


DB = cache_root() / "FlightSweep" / "fares.sqlite3"


def connect():
    DB.parent.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(DB, timeout=10)
    db.execute(
        "CREATE TABLE IF NOT EXISTS fares (key TEXT PRIMARY KEY, stamp REAL, expires REAL, payload TEXT)"
    )
    db.execute("CREATE INDEX IF NOT EXISTS validity ON fares(expires)")
    return db


def key(s, page=None):
    params = s.model_dump(
        mode="json",
        exclude={
            "delay",
            "timeout",
            "retention",
            "force_refresh",
            "max_price",
            "scan",
        },
    )
    if page is not None:
        params.pop("hours")
    else:
        # Scans and price-limited searches list fewer pairings, so they never answer a full
        # search. Full searches keep their original keys, and pages are the same either way.
        if s.scan:
            params["scan"] = True
        elif s.max_price and s.inbound:
            # A scan checks no returns, so a price limit leaves its fares unchanged.
            params["max_price"] = s.max_price
    # Version 2 uses the departure market for every leg, including the offer link. Version 3
    # results also list flights without a price. They are rebuilt from version 2 pages.
    return json.dumps([3 if page is None else 2, params, page], sort_keys=True)


def summary(keys, ttl):
    """Count fresh results without loading itinerary payloads or changing the cache."""
    now = time.time()
    expiries = []
    with closing(connect()) as db:
        for key in keys:
            row = db.execute("SELECT stamp,expires FROM fares WHERE key=?", (key,)).fetchone()
            if row:
                expiry = min(row[1], row[0] + ttl * 3600)
                if expiry > now:
                    expiries.append(expiry)
    return {"hits": len(expiries), "expires": min(expiries, default=None)}


def read_many(keys, ttl):
    now = time.time()
    hits = {}
    with closing(connect()) as db, db:
        db.execute("DELETE FROM fares WHERE expires<=?", (now,))
        for i, k in enumerate(keys):
            row = db.execute(
                "SELECT stamp,payload FROM fares WHERE key=? AND stamp>?", (k, now - ttl * 3600)
            ).fetchone()
            if row:
                hits[i] = (row[0], json.loads(row[1]))
    return hits


def put(k, data, ttl, stamp=None):
    stamp = stamp or time.time()
    with closing(connect()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO fares VALUES (?,?,?,?)",
            (k, stamp, stamp + ttl * 3600, json.dumps(data)),
        )


def clear():
    with closing(connect()) as db, db:
        db.execute("DELETE FROM fares")
