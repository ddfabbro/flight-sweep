"""FlightSweep local server. Each search request checks one itinerary."""

import asyncio
import logging
import math
import sqlite3
import time
from collections import Counter
from datetime import date
from email.utils import parsedate_to_datetime
from threading import BoundedSemaphore, Event, Lock
from typing import Literal
from uuid import UUID, uuid4

import anyio
from babel.numbers import get_territory_currencies
from curl_cffi.requests import exceptions as network
from fastapi import FastAPI, HTTPException, Request, Response
from fli.models import (
    Airport,
    FlightResult,
    FlightSearchFilters,
    FlightSegment,
    PassengerInfo,
    SeatType,
    TripType,
)
from fli.search import SearchFlights
from fli.search._tfs import _blocked_page_reason, build_tfs, extract_payload, page_url
from fli.search.client import Client as Transport
from fli.search.exceptions import SearchConnectionError, SearchParseError, SearchTimeoutError
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import cache, catalog

app = FastAPI(openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
slots = BoundedSemaphore(3)


# Keep the encoded catalog to serve it without encoding it on every request.
airports, airports_json = catalog.load()


@app.middleware("http")
async def same_origin(request: Request, call_next):
    # Browser development is same-origin. The desktop authenticates before reaching this app.
    origin = request.headers.get("origin")
    if not request.scope.get("desktop") and (
        request.headers.get("sec-fetch-site") == "cross-site"
        or (
            request.method not in {"GET", "HEAD"}
            and origin
            and origin != str(request.base_url).rstrip("/")
        )
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; "
        "connect-src 'self'; form-action 'self'"
    )
    return response


@app.get("/airports")
def airport_list():
    return Response(airports_json, media_type="application/json")


# Keep the full currency menu, including codes outside fli’s smaller enum.
DEFAULT_CURRENCY = "USD"
CURRENCIES = frozenset(
    """
AED ALL AMD ARS AUD AWG AZN BAM BGN BHD BMD BRL BSD BYN CAD CHF CLP CNY COP CRC CUP
CZK DKK DOP DZD EGP EUR GBP GEL HKD HUF IDR ILS INR IRR ISK JMD JOD JPY KRW KWD KZT
LBP MAD MDL MKD MXN MYR NOK NZD OMR PAB PEN PHP PKR PLN QAR RON RSD RUB SAR SEK SGD
THB TRY TWD UAH USD VND XPF ZAR
""".split()  # noqa: SIM905
)


@app.get("/currencies")
def currencies(region: str = ""):
    local = get_territory_currencies(region) if len(region) == 2 else []
    default = next((code for code in local if code in CURRENCIES), DEFAULT_CURRENCY)
    return {"default": default, "codes": sorted(CURRENCIES)}


class Search(BaseModel):
    force_refresh: bool = False
    retention: float = Field(default=6, ge=0.25, le=168)
    currency: str = DEFAULT_CURRENCY
    delay: float = Field(default=2, ge=1, le=30)
    timeout: int = Field(default=60, ge=10, le=120)
    # Skip the returns of outbound flights that already cost more than this. 0 checks any price.
    max_price: int = Field(default=0, ge=0, le=10**9)
    # A scan reads only the outbound page and keeps Google's round-trip price for each flight.
    scan: bool = False
    # One airport code, or several separated by commas for one search that covers them all.
    # Departures searched together must share a country, which sets Google's market.
    origin: str
    destination: str
    outbound: date
    inbound: date | None = None
    people: int = Field(ge=1, le=9)
    cabin: Literal["Economy", "Premium economy", "Business", "First"]
    hours: int = Field(ge=1, le=48)

    @field_validator("origin", "destination")
    @classmethod
    def sort_codes(cls, value):
        # Equal airport sets share cache entries whatever order the form sent.
        return ",".join(sorted(set(value.split(","))))

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):
        if value not in CURRENCIES:
            raise ValueError("Unsupported currency")
        return value


def leg(flight):
    start, end = flight.legs[0].departure_datetime, flight.legs[-1].arrival_datetime
    return {
        "depart": start.strftime("%H:%M"),
        "arrive": end.strftime("%H:%M"),
        "shift": (end.date() - start.date()).days,
        "minutes": flight.duration,
        "from": flight.legs[0].departure_airport.name,
        "to": flight.legs[-1].arrival_airport.name,
    }


def offer(out, back, url, currency):
    """Build one result row. Google leaves some prices for the browser to load, so those rows
    have no cost and the user follows the link instead."""
    fare = back or out
    if fare.price and fare.currency != currency:
        return None
    names = dict.fromkeys(l.airline.value for f in (out, back) if f for l in f.legs)
    return {
        "airline": " / ".join(names),
        "out": leg(out),
        "back": leg(back) if back else None,
        "cost": fare.price or None,
        "url": url,
    }


def google_only(url):
    """Build the row for dates whose flights Google shows only in a browser."""
    return {"airline": "", "out": None, "back": None, "cost": None, "url": url}


def cheapest_first(rows):
    return sorted(rows, key=lambda x: (x["cost"] is None, x["cost"] or 0))


class Blocked(Exception):
    """An upstream response or an active pause stopped a lookup."""


class PageError(Exception):
    """Google answered one page without flight data. Other lookups can continue."""


class Withheld(Exception):
    """Google's page names the route's airlines but leaves its itineraries to the browser."""


WITHHELD = (
    "Google Flights left these fares out of its search page. They load only in a browser, "
    "so FlightSweep can't read them yet."
)


def withheld(response):
    """Tell a page whose fares load later in the browser from a route with no flights.

    For some routes and dates Google sends the page with its airline filter filled in but no
    itineraries, and the browser fetches them with a signed request. That page must never
    count as "no flights". Asking again gives the same page.
    """
    try:
        payload = extract_payload(response.text)
        return payload[2] is None and payload[3] is None and bool(payload[7][1][1])
    except (AttributeError, IndexError, TypeError):
        return False


def reason(exc, timeout):
    if isinstance(exc, PageError):
        return str(exc)
    if isinstance(exc, (network.Timeout, SearchTimeoutError, TimeoutError)):
        return f"Timed out after {timeout} seconds waiting for Google Flights."
    if isinstance(exc, network.HTTPError):
        status = getattr(getattr(exc, "response", None), "status_code", None)
        return (
            f"Google Flights returned HTTP {status}."
            if status
            else "Google Flights returned an HTTP error."
        )
    if isinstance(exc, (network.ConnectionError, SearchConnectionError, ConnectionError)):
        return "The connection to Google Flights failed."
    if isinstance(exc, SearchParseError):
        return "Google returned a page without readable flight results."
    if isinstance(exc, sqlite3.Error):
        return "The local fare cache could not be read or updated."
    return "The lookup failed unexpectedly. The server log has more information."


class Cancelled(Exception):
    pass


def retry_seconds(value):
    """Retry-After may be a number of seconds or an HTTP date."""
    value = value.strip()
    if value.isascii() and value.isdecimal() and len(value) <= 10:
        return int(value) or None
    try:
        seconds = math.ceil(parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    return seconds if seconds > 0 else None


class Pacing:
    """Share request spacing and backoff across all workers in this process."""

    def __init__(self):
        self.lock = Lock()
        self.last = self.cooldown = 0
        self.previous_delay = 0
        self.reason = ""

    def wait(self, delay, cancelled):
        while True:
            if cancelled():
                raise Cancelled()
            with self.lock:
                now = time.monotonic()
                if now < self.cooldown:
                    raise Blocked(self.reason or "A previous lookup triggered a cooldown.")
                remaining = self.last + max(delay, self.previous_delay) - now
                if remaining <= 0:
                    self.last, self.previous_delay = now, delay
                    return
            time.sleep(min(0.25, remaining))

    def pause(self, seconds, reason=""):
        with self.lock:
            deadline = time.monotonic() + seconds
            if deadline > self.cooldown:
                self.cooldown = deadline
                self.reason = reason

    def remaining(self):
        with self.lock:
            return max(0, math.ceil(self.cooldown - time.monotonic()))


pace = Pacing()


class PacedClient:
    """Pace every page request. A verification or error page gets one paced retry.

    A lasting error page fails only its lookup.
    """

    def __init__(self, client, settings, cancelled):
        self.client, self.settings, self.cancelled = client, settings, cancelled
        self.requests = 0
        self.network_seconds = 0.0
        self.last = None

    def fetch(self, url, **kwargs):
        """Send one paced GET. Return the response, its block page and its retry interval."""
        pace.wait(self.settings.delay, self.cancelled)
        self.requests += 1
        started = time.monotonic()
        try:
            # Call this thread's curl session directly, without fli's retries.
            response = self.client._session().get(url, timeout=self.settings.timeout, **kwargs)
        finally:
            self.network_seconds += time.monotonic() - started
        page = None if response.status_code in (403, 429) else _blocked_page_reason(response)
        return response, page, retry_seconds(response.headers.get("retry-after", ""))

    def get(self, url, **kwargs):
        response, page_reason, after = self.fetch(url, **kwargs)
        first = page_reason
        if first in ("verification", "error_response") and not after:
            # Both pages usually clear on the next request. Google's "Verifying..." redirect
            # (/sgsync) sets a cookie that keeps redirecting this session, so clear the
            # cookies first, as fli does.
            if first == "verification":
                self.client._reset_cookies()
            response, page_reason, after = self.fetch(url, **kwargs)
        problem = {
            403: "Google Flights denied the request (HTTP 403).",
            429: "Google Flights limited request frequency (HTTP 429).",
        }.get(response.status_code) or {
            "verification": "Google showed a verification page instead of fares"
            + (", even with fresh cookies." if first == "verification" else "."),
            "unsupported": "Google redirected to an unsupported browser page.",
            "error_response": "Google returned an error page without flight data.",
        }.get(page_reason)
        if response.status_code == 503 and after:
            problem = "Google Flights is temporarily unavailable (HTTP 503)."
        if page_reason == "error_response" and not after:
            # Fail this lookup only. The search continues, and the date pair stays eligible
            # for a later retry.
            raise PageError(problem)
        if problem:
            # Stop this grid on any known block page. Only an explicit wait or
            # access restriction warrants a timed pause across other tabs.
            if after:
                problem += " Google supplied the retry interval."
                pace.pause(after, problem)
            elif response.status_code in (403, 429) or page_reason == "verification":
                problem += (
                    " No retry interval was provided. FlightSweep paused requests for 60 seconds."
                )
                pace.pause(60, problem)
            logging.getLogger(__name__).warning(
                "Search paused (HTTP %s, %ss remaining). %s",
                response.status_code,
                pace.remaining(),
                problem,
            )
            raise Blocked(problem)
        response.raise_for_status()
        self.last = response
        return response


def search_filters(s: Search):
    def segment(origin, destination, day):
        return FlightSegment(
            departure_airport=[[Airport[code], 0] for code in origin.split(",")],
            arrival_airport=[[Airport[code], 0] for code in destination.split(",")],
            travel_date=day.isoformat(),
        )

    segments = [segment(s.origin, s.destination, s.outbound)]
    if s.inbound:
        segments.append(segment(s.destination, s.origin, s.inbound))
    return FlightSearchFilters(
        passenger_info=PassengerInfo(adults=s.people),
        flight_segments=segments,
        seat_type=SeatType[s.cabin.upper().replace(" ", "_")],
        trip_type=TripType.ROUND_TRIP if s.inbound else TripType.ONE_WAY,
    )


def usable(s: Search, segment, flights):
    """Keep flights that fit the duration limit and match the requested day and airports."""
    return [
        f
        for f in flights
        if f.legs
        and f.duration
        and f.duration <= s.hours * 60
        and f.legs[0].departure_datetime.date().isoformat() == segment.travel_date
        and f.legs[0].departure_airport in {a for a, _ in segment.departure_airport}
        and f.legs[-1].arrival_airport in {a for a, _ in segment.arrival_airport}
    ]


def within_price(s: Search, outbounds):
    """Keep the outbound flights whose returns this search checks."""
    if not s.max_price:
        return outbounds
    # Google prices each outbound flight from its cheapest round trip, so no return can bring
    # one over the price limit back under it. Unpriced flights still need their returns.
    return [
        f for f in outbounds if not f.price or f.currency != s.currency or f.price <= s.max_price
    ]


def connects(out, back):
    return not back or back.legs[0].departure_datetime > out.legs[-1].arrival_datetime


def stored_flights(rows):
    """Read one cached page. A page saved in an older format counts as missing."""
    try:
        return [FlightResult.model_validate_json(row) for row in rows]
    except ValueError:
        return None


def cached_page_fares(batch: list[Search]):
    """Build fares from cached pages alone, so a search can show them before any request.

    Searches with other return settings, scans and partial searches leave pages that answer
    part of this one. An outbound flight without its return page keeps Google's round-trip price.
    """
    ttl = batch[0].retention
    jobs = [(i, s, search_filters(s)) for i, s in enumerate(batch) if not s.force_refresh]
    firsts = cache.read_many([cache.key(s, build_tfs(f)) for _, s, f in jobs], ttl)
    starts, lookups = {}, []
    for n, (i, s, filters) in enumerate(jobs):
        flights = stored_flights(firsts[n][1]) if n in firsts else None
        if flights is None:
            continue
        starts[i] = {"rows": [], "stamp": firsts[n][0], "complete": True}
        outbounds = usable(s, filters.flight_segments[0], flights)
        if s.inbound:
            outbounds = within_price(s, outbounds)
        market = airports[s.origin.split(",")[0]]["country"]
        for out in outbounds:
            if s.inbound:
                filters.flight_segments[0].selected_flight = out
            tfs = build_tfs(filters)
            url = page_url(tfs, s.currency, "en", market)
            lookups.append((i, s, filters.flight_segments[-1], out, url, cache.key(s, tfs)))
    returns = cache.read_many([x[-1] if x[1].inbound else "" for x in lookups], ttl)
    for n, (i, s, segment, out, url, _) in enumerate(lookups):
        start, options = starts[i], [None]
        if s.inbound:
            backs = stored_flights(returns[n][1]) if n in returns else None
            if backs is None:
                start["complete"] = False
            else:
                start["stamp"] = min(start["stamp"], returns[n][0])
                options = usable(s, segment, backs)
        start["rows"] += [
            row
            for back in options
            if connects(out, back) and (row := offer(out, back, url, s.currency))
        ]
    for start in starts.values():
        start["rows"] = cheapest_first(start["rows"])
    return starts


def matched_fares(s: Search, cancelled, transport):
    """Keep selected outbounds and request metrics local to this date pair."""
    market = airports[s.origin.split(",")[0]]["country"]
    filters = search_filters(s)
    segments = filters.flight_segments
    engine = SearchFlights()
    engine.client = PacedClient(transport, s, cancelled)
    oldest = time.time()

    def load(index):
        nonlocal oldest
        segment = segments[index]
        page = cache.key(s, build_tfs(filters))
        ttl = s.retention
        hit = None if s.force_refresh else cache.read_many([page], ttl).get(0)
        flights = None
        if hit:
            flights = stored_flights(hit[1])
            if flights is not None:
                oldest = min(oldest, hit[0])
        if flights is None:
            flights = (
                engine._fetch_flights(
                    filters,
                    currency=s.currency,
                    language="en",
                    country=market,
                    capture_session=False,
                )
                or []
            )
            if not flights and withheld(engine.client.last):
                raise Withheld()
            # Google leaves some fares for the browser to load. Asking again gives the same page,
            # so cache unpriced flights too. Force refresh still requests them.
            if all(
                f.legs
                and f.duration
                and (not index and len(segments) == 2 or not f.price or f.currency == s.currency)
                for f in flights
            ):
                cache.put(
                    page, [f.model_dump_json(exclude={"booking_token"}) for f in flights], ttl
                )
        return usable(s, segment, flights)

    rows = []
    issues = Counter()
    # Pages Google left for the browser to fill in, keyed by issue so the user can open them.
    links = {}

    def result():
        return {
            "rows": cheapest_first(rows),
            "partial": bool(issues),
            "stamp": oldest,
            "requests": engine.client.requests,
            "network_seconds": round(engine.client.network_seconds, 3),
            "issues": [
                {"reason": msg, "count": n, **({"link": links[msg]} if msg in links else {})}
                for msg, n in issues.items()
            ],
        }

    try:
        outbounds = load(0)
    except Withheld:
        rows.append(google_only(page_url(build_tfs(filters), s.currency, "en", market)))
        return result()
    # A scan keeps each outbound flight with Google's round-trip price and skips the returns.
    returns = len(segments) == 2 and not s.scan
    if returns:
        outbounds = within_price(s, outbounds)
    for out in outbounds:
        if returns:
            segments[0].selected_flight = out
            try:
                options = load(1)
            except Blocked as exc:
                raise Blocked(
                    f"Return lookup for the {out.legs[0].departure_datetime:%H:%M} departure. {exc}"
                ) from exc
            except Cancelled:
                raise
            except Withheld:
                message = (
                    f"Return fares for the {out.legs[0].departure_datetime:%H:%M} departure. "
                    + WITHHELD
                )
                issues[message] += 1
                links[message] = page_url(build_tfs(filters), s.currency, "en", market)
                # Keep the outbound flight. Its link opens the returns that Google left out.
                options = [None]
            except Exception as exc:
                logging.getLogger(__name__).exception("Return lookup failed")
                issues[
                    f"Return lookup for the {out.legs[0].departure_datetime:%H:%M} departure. {reason(exc, s.timeout)}"
                ] += 1
                # Google already priced this outbound flight, so keep it until a retry succeeds.
                options = [None]
        else:
            options = [None]
            if s.inbound:
                # Link an unpriced flight to its own returns, where the browser can price it.
                segments[0].selected_flight = None if out.price else out
        url = page_url(build_tfs(filters), s.currency, "en", market)
        for back in options:
            if not connects(out, back):
                continue
            row = offer(out, back, url, s.currency)
            if row:
                rows.append(row)
            elif not (back or out).currency:
                issues["The fare currency could not be verified."] += 1
            else:
                issues[
                    f"Google quoted a fare in {(back or out).currency} instead of {s.currency}."
                ] += 1
    return result()


@app.post("/cached")
def cached(batch: list[Search], preview: bool = False, pages: bool = False):
    if not batch or all(s.force_refresh for s in batch):
        return {}
    if len(batch) > 200 or any(x.retention != batch[0].retention for x in batch):
        raise HTTPException(400, "Invalid cache batch.")
    if preview:
        return cache.summary(
            [cache.key(x) for x in batch if not x.force_refresh], batch[0].retention
        )
    if pages:
        return cached_page_fares(batch)
    hits = cache.read_many([cache.key(x) for x in batch], batch[0].retention)
    return {i: data for i, (_, data) in hits.items() if not batch[i].force_refresh}


@app.delete("/cached")
def empty_cache():
    cache.clear()
    return {"cleared": True}


class GridSearch(Search):
    # A new run can reuse cached fares, never another run's HTTP session.
    grid_id: UUID = Field(exclude=True)


GRID_IDLE_SECONDS = 300


class GridSession:
    def __init__(self, grid_id: UUID | None = None):
        # curl sessions are not thread-safe. fli keeps one per worker thread.
        # Its DNS sockets use OS-assigned ports. A resolver that binds its own ports
        # on all interfaces makes Windows ask to allow the service through the firewall.
        self.client = Transport()
        self.id = grid_id
        self.cancelled = Event()
        self.active = 0
        self.expiry = None

    def expire_when_idle(self):
        if not self.active and not self.cancelled.is_set():
            # A closed browser may never send DELETE. Never expire a busy grid.
            self.expiry = asyncio.get_running_loop().call_later(
                GRID_IDLE_SECONDS, release_grid, self.id
            )


# Only the API event loop manages this registry. Workers share the transport and cancellation event.
grids: dict[UUID, GridSession] = {}


def release_grid(grid_id: UUID):
    grid = grids.pop(grid_id, None)
    if grid:
        grid.cancelled.set()
        if grid.expiry:
            grid.expiry.cancel()


@app.post("/grids")
async def start_grid():
    grid = GridSession(uuid4())
    grids[grid.id] = grid
    grid.expire_when_idle()
    return grid.id


@app.delete("/grids/{grid_id}", status_code=204)
async def end_grid(grid_id: UUID):
    release_grid(grid_id)


@app.post("/search")
async def grid_search(s: GridSearch, request: Request):
    grid = grids.get(s.grid_id)
    if grid is None:
        raise HTTPException(410, "This search session has ended. Start a new search.")
    grid.expiry.cancel()
    grid.active += 1
    try:
        return await anyio.to_thread.run_sync(search, s, request, grid)
    finally:
        grid.active -= 1
        grid.expire_when_idle()


def search(s: Search, request: Request, grid: GridSession):
    origins, destinations = set(s.origin.split(",")), set(s.destination.split(","))
    if not (origins | destinations) <= airports.keys() or origins & destinations:
        raise HTTPException(400, "Select two different airports.")
    # The first departure sets Google's market for the whole search.
    if len({airports[code]["country"] for code in origins}) > 1:
        raise HTTPException(400, "Search departures from different countries separately.")
    if s.outbound < date.today() or (s.inbound and s.inbound < s.outbound):
        raise HTTPException(400, "Check your travel dates.")
    try:
        with slots:
            key = cache.key(s)
            hit = None if s.force_refresh else cache.read_many([key], s.retention).get(0)
            if hit:
                return dict(hit[1], cached=True)

            def cancelled():
                return grid.cancelled.is_set() or anyio.from_thread.run(request.is_disconnected)

            if grid.cancelled.is_set():
                raise Cancelled()
            result = matched_fares(s, cancelled, grid.client)
            if not result["partial"]:
                cache.put(key, result, s.retention, result["stamp"])
                if result.get("requests") == 0:
                    # Cached pages answered everything, so report it like a saved result.
                    return dict(result, cached=True)
            return result
    except Blocked as exc:
        seconds = pace.remaining()
        raise HTTPException(
            429 if seconds else 424,
            str(exc) or "Google Flights paused requests.",
            headers={"Retry-After": str(seconds)} if seconds else None,
        ) from exc
    except Cancelled as exc:
        raise HTTPException(499, "Search cancelled.") from exc
    except Exception as exc:
        logging.getLogger(__name__).exception("Google Flights lookup failed")
        raise HTTPException(502, reason(exc, s.timeout)) from exc
