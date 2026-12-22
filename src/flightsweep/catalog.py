"""Airport metadata for the search form.

Packaged apps ship the catalog prebuilt, which saves the CSV parsing at every launch.
"""

import json
from pathlib import Path

PREBUILT = Path(__file__).with_name("airports.json")


def build():
    """Read the airport tables. Only development runs and packaging need them."""
    import airportsdata
    from fli.models import Airport

    metros = {
        code: {"code": metro, "name": group["name"]}
        for metro, group in airportsdata.load_iata_macs().items()
        for code in group["airports"]
    }
    catalog = {}
    for code, airport in airportsdata.load("IATA").items():
        if code in Airport.__members__:
            entry = catalog[code] = {
                "city": airport["city"] or airport["name"],
                "name": airport["name"],
                "country": airport["country"],
            }
            if code in metros:
                entry["metro"] = metros[code]
    return catalog


def encode(catalog):
    return json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode()


def load():
    """Return the catalog and its JSON encoding."""
    data = PREBUILT.read_bytes() if PREBUILT.is_file() else encode(build())
    return json.loads(data), data
