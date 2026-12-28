"""Rate limits for a public site (Wave I-M, IM-3; docs/SECURITY_PUBLIC.md § "Rate limits").

One middleware (``RateLimit``, pure ASGI) in front of every ``/api/`` route but ``/api/health``; the web app's static
files are never limited. Three named buckets per client:

* ``read``  — every GET a screen makes (generous: a person clicking fast never meets it);
* ``heavy`` — what fans out to a provider or re-solves lineups: league setup (``/api/leagues?username= | mfl= |
  sleeper= | espn= | yahoo= …``, a league's rosters), My Week, Waivers, the Trade Finder and the calculator, Team, League,
  the week's odds, the scoring check, ``/api/ros?view=lineup``, Yahoo's sign-in, IM-5's DFS routes;
* ``write`` — every other POST / PUT / PATCH / DELETE (the usage count, sign-in, the account, ESPN connect).

Each bucket is a token bucket — ``per_minute`` tokens a minute, ``burst`` at once — the same rule as the usage and
accounts limiters (``usage.allow``, ``accounts.allow``), held as ONE number per client: the moment its bucket will be
full again (the "theoretical arrival time" of the generic cell rate algorithm, which is that token bucket written
differently). A client whose bucket is full again is the same as a client never seen, so it can be forgotten at no
cost: the memory holds only clients that spent tokens recently, at most ``LEAGUE_LAB_RATE_CLIENTS`` (default 5,000) per
bucket — past it the full ones go first, then the least recently seen (an LRU). Measured: ``api/tests/test_im3.py``.

**Who is "a client"** (``client_address``; the choice is ``LEAGUE_LAB_CLIENT_IP``, default ``auto``). On Render every
request reaches the service through Render's edge, which is Cloudflare (Render's own account: its answers carry
``cf-ray``; the domain's own Cloudflare records are DNS-only, so there is exactly one Cloudflare in the path). Cloudflare
sets ``CF-Connecting-IP`` to the address that connected to it and overwrites a value the client sent, so on Render
(``auto`` = ``edge`` when ``RENDER`` is set) that header comes first; without it, the **last** ``X-Forwarded-For`` entry
(``LEAGUE_LAB_PROXY_HOPS``-th from the right, default 1) — a client writes whatever it likes at the left of that
header, never the entry the proxy appends — so a spoofed ``X-Forwarded-For`` never buys a fresh bucket. Off Render
(local runs, the tests) ``auto`` is the socket's peer and no header is read. ``GET /api/ratelimit`` shows how a request
was keyed (docs/SECURITY_PUBLIC.md has the two curl lines that verify it live). IPv6 addresses
count by their /64 (one subscriber's block). The address itself is never stored: the key is an HMAC of it with a random
per-process key (gone at a restart, like the buckets).

Answer when refused: **429** ``{"error": "Too many requests from this connection. Try again in N seconds.",
"code": "rate_limited", "retry_after_s": N, "bucket": "<name>"}`` with ``Retry-After: N``.

Switches (Render → Environment; read at the first request, ``reset()`` re-reads): ``LEAGUE_LAB_RATE_LIMIT=off``;
``LEAGUE_LAB_RATE_READ`` / ``_HEAVY`` / ``_WRITE`` = ``"<per minute>,<burst>"``; ``LEAGUE_LAB_RATE_CLIENTS``;
``LEAGUE_LAB_CLIENT_IP`` = ``auto`` | ``cf-connecting-ip`` | ``true-client-ip`` | ``x-forwarded-for`` | ``peer``.
"""

from __future__ import annotations

import contextvars  # ---- JB-3
import hashlib
import hmac
import ipaddress
import json
import logging
import math
import os
import re  # ---- JA-6
import secrets
import threading
import time
from collections.abc import Callable
from urllib.parse import parse_qs

from league_lab import provider_share  # ---- IO-4: each client's own share of the providers' budget

log = logging.getLogger(__name__)

SWITCH_ENV = "LEAGUE_LAB_RATE_LIMIT"
CLIENTS_ENV = "LEAGUE_LAB_RATE_CLIENTS"
CLIENT_IP_ENV = "LEAGUE_LAB_CLIENT_IP"
HOPS_ENV = "LEAGUE_LAB_PROXY_HOPS"
# name -> (per minute, burst). read: 5 a second sustained, 150 at once — one screen is 2–8 calls and the web keeps its
# answers, so even a person tapping a new screen every second for a minute stays under it, and ten people behind
# one address (an office, a carrier's shared address) using the app normally do too. heavy: one every 3 seconds after
# 20 at once — every decision screen of four leagues opened in a row. write: one a second after 30 at once.
DEFAULTS: dict[str, tuple[float, float]] = {"read": (300.0, 150.0), "research": (60.0, 40.0), "heavy": (20.0, 20.0),
                                            "write": (60.0, 30.0)}
# ---- IM-3 fix (the Wave I-M review): `research` — the screens that aggregate or price on request (cold 0.3–1.2 s of CPU
# each: Stats and its CSV, Trends, Matchups, Compare, a player's card and games, Receivers, About, the record, Season's
# points views, DFS projections). One a second sustained, 40 at once: a person opening Stats, "Show all", the CSV, a
# dozen player cards (two calls each) and a few filter changes in one minute stays under it; a script asking for a
# cold frame every second does not get more than one core-second a second, and the CPU slots below bound everyone.
# A research request for a league this process has not answered in the last 10 minutes (an on-demand league: the
# provider's league, rosters and users fetched) is charged to `heavy` instead (`SEEN_TTL_S`).
# Coarse keys (IPv6 /48 — a site: 65,536 /64s) for heavy and write, and one ceiling across all clients per bucket.
COARSE: dict[str, tuple[float, float]] = {"heavy": (60.0, 60.0), "write": (180.0, 90.0)}
GLOBAL: dict[str, tuple[float, float]] = {"heavy": (300.0, 150.0), "research": (1200.0, 600.0), "write": (3000.0, 1000.0)}
LINEUP_VIEWS = frozenset({"lineup", "outlook", "upgrades"})     # /api/ros views that solve one roster's lineups
SEEN_TTL_S, SEEN_MAX = 600.0, 5000
SLOTS_ENV, SLOTS_WAIT_ENV = "LEAGUE_LAB_CPU_SLOTS", "LEAGUE_LAB_CPU_WAIT_S"
SLOTS_DEFAULT, SLOTS_WAIT_DEFAULT = 4, 20.0
BUSY = "busy, try again in a minute"
MAX_CLIENTS = 5000
TEST_ADDRESS = "203.0.113.9"          # TEST-NET-3 (RFC 5737): the probe's address, never a real client's
WORDS = "Too many requests from this connection. Try again in {n} seconds."
WORDS_ONE = "Too many requests from this connection. Try again in a second."

# ------------------------------------------------------------------------------ which bucket a request spends
HEAVY_EXACT = frozenset({
    "/api/my-week", "/api/waivers", "/api/trades/evaluate", "/api/trades/partners", "/api/trades/lists", "/api/team",
    "/api/league", "/api/league/week-odds", "/api/league/scoring-check", "/api/yahoo/connect", "/api/yahoo/callback",
    "/api/yahoo/leagues",
    "/api/usage/summary", "/api/events",          # the PO's QA reads: uncached database queries, public with the door open
})
RESEARCH_EXACT = frozenset({
    "/api/players", "/api/players.csv", "/api/trends", "/api/matchups/defense", "/api/matchups/cb", "/api/compare",
    "/api/receivers", "/api/about", "/api/record", "/api/ros", "/api/dfs/projections",
    "/api/compare/weeks",                          # ---- JA-2: Compare over the weeks chosen (prices the Stats frame)
})
RESEARCH_PREFIX = ("/api/player/",)
# ---- IN-2 (Wave I-N): the trade calculator without a league prices two sides on request
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/trade-calc/free"}
# ---- end IN-2
HEAVY_PREFIX = ("/api/dfs/slate", "/api/dfs/lineups")   # IM-5 (dfs.RATE_BUCKETS): the salary file and the lineups solve; /api/dfs/projections is a read
LEAGUE_SETUP = frozenset({"username", "mfl", "mfl_search", "sleeper", "espn", "yahoo", "yahoo_me"})
# ---- IN-6 (Wave I-N): the season outlook simulates up to 10,000 seasons (fewer in a big league; one simulation at a
# time in the process) and, on demand, solves every roster's rest of season
HEAVY_EXACT = HEAVY_EXACT | {"/api/league/outlook"}
# ---- end IN-6
# ---- DY-1 (Iteration 39): the draft history — a few cached Sleeper reads and counting (draft_intel.py)
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/draft-intel"}
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/team/picks"}       # ---- PR 3: a dynasty team's picks (cached Sleeper reads)
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/dynasty", "/api/rookies"}        # ---- DY-3 (Iteration 39): dynasty values
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/prospects", "/api/prospects/classes"}        # ---- DY-7 (Iteration 39): our prospect board (a cached table read)
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/recap"}            # ---- DY-2 (Iteration 39): the season recap (cached Sleeper reads, an hour)
# ---- MS-1: My Season (cached Sleeper reads) and its replay — a POST that only calculates (never writes): research
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/recap/mine", "/api/recap/replay"}
CALCULATION_POSTS = frozenset({"/api/recap/replay"})
# ---- end DY-1
UNLIMITED = frozenset({"/api/health"})
WRITES = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# ---- IN-1 (Wave I-N): the blog's pages the API builds or reads from disk (not web/dist): `read`, like /api/blog
PAGES_READ = frozenset({"/blog/rss.xml", "/sitemap.xml"})
PAGES_READ_PREFIX = ("/blog/img/",)
# ---- end IN-1
# ---- IO-3 (Wave I-O): the blog editor's export zips every post (research: behind the CPU slots); its other routes are
# `write` (POST / PUT / DELETE) and `read` (GET /api/blog/mine, /api/blog/posts/{id}) by the rules below
RESEARCH_EXACT = RESEARCH_EXACT | {"/api/blog/export"}
# ---- end IO-3
# ---- IP-4 (Wave I-P): the player card's /api/player/{gsis}/ratings and /api/player/{gsis}/projections are `read`
# (bucket_for, ahead of RESEARCH_PREFIX; api/tests/test_ip4.py asserts both and that neither marks a league seen)
# ---- end IP-4


def norm(value: str | None) -> str:
    """A parameter as the routes read it: stripped and lower-cased (``LINEUP``, `` lineup``, ``Lineup`` are one view)."""
    return str(value or "").strip().lower()


def params(query: str) -> dict[str, list[str]]:
    """The query string decoded the way the routes see it (``+`` and ``%20`` are spaces, every repeat kept)."""
    return parse_qs(query or "", keep_blank_values=True)


def lineup_view(values: list[str] | str | None) -> bool:
    """Any of the values (a repeated ``view=``) names a view that solves a roster's lineups."""
    vals = [values] if isinstance(values, str) else list(values or [])
    return any(norm(v) in LINEUP_VIEWS for v in vals)


def bucket_for(method: str, path: str, query: str = "") -> str | None:
    """The bucket a request spends, or None (not limited: static files, the health check)."""
    if path in PAGES_READ or path.startswith(PAGES_READ_PREFIX):     # ---- IN-1: the feed, the sitemap, the pictures
        return "read"
    if not path.startswith("/api/") or path in UNLIMITED:
        return None
    # ---- IN-4: the published DFS slates (GET; priced once and kept) are research, not the upload's heavy prefix
    if path == "/api/dfs/slates" or path.startswith("/api/dfs/slate/"):
        return "research"
    # ---- end IN-4
    if path in HEAVY_EXACT or path.startswith(HEAVY_PREFIX):
        return "heavy"
    if path.startswith("/api/leagues/") and path.endswith("/rosters"):
        return "heavy"
    q = params(query)
    if path == "/api/leagues" and LEAGUE_SETUP & set(q):
        return "heavy"
    if path == "/api/ros" and lineup_view(q.get("view")):
        return "heavy"
    if method.upper() in WRITES and path not in CALCULATION_POSTS:
        return "write"
    # ---- IP-4 (Wave I-P): a player's past projections (one indexed read of at most 18 rows, 5–13 ms) and his ratings
    # (the Stats frame's cached season aggregate, 23 ms warm): `read`, so the card's two extra calls do not spend the
    # research budget — and, outside `research`, a `league=` they carry never marks that league "seen" (fix round, L2)
    if path.startswith("/api/player/") and path.endswith(("/projections", "/ratings", "/backfield")):
        return "read"                    # /backfield: four small reads of one team's season, no league parameter
    # ---- end IP-4
    # ---- DY-8b round 3: a player's film is a cached read of the published view (read); its box score prices the
    # league's scoring (research); the grouped Film Room is a read, research when it names a league (a scope reads it)
    if path.startswith("/api/player/") and path.endswith("/film"):
        return "read"
    if path.startswith("/api/player/") and path.endswith("/film/line"):
        return "research"
    if path == "/api/film/groups":
        return "research" if league_of(query) else "read"
    # ---- end DY-8b round 3
    if path in RESEARCH_EXACT or path.startswith(RESEARCH_PREFIX):
        return "research"
    # ---- IN-3 (Wave I-N): the matchup board prices the week and aggregates (matchup_board.py)
    if path in ("/api/matchups/board", "/api/matchups/rb/story"):      # ---- RB-W: the RB story's evidence
        return "research"
    if path == "/api/matchups/trenches" or path.startswith("/api/matchups/trenches/"):   # ---- TR-1: In the Trenches
        return "research"
    if path.startswith("/api/matchups/evidence/"):                                        # ---- MX-3: the play evidence
        return "research"
    # ---- end IN-3
    # ---- IO-1 (Wave I-O): the context record's grade — a cached read of a ~20-row table (context_record.py)
    if path == "/api/context/record":
        return "read"
    # ---- end IO-1
    # ---- IP-2 (Wave I-P): the rankings price a week (or the season) and rank it; the start answer draws 40,000 weeks
    if path in ("/api/rankings", "/api/rankings/start"):
        return "research"
    # ---- end IP-2
    # ---- IR-3 (Wave I-R): readiness (ready.py) — one cached probe a minute at most, never the pool
    if path == "/api/ready":
        return "read"
    # ---- end IR-3
    # ---- JA-4 (Wave J-A): the claim players' news lines (at most four players, the feed's cache): a cheap read
    if path == "/api/news/players":
        return "read"
    # ---- end JA-4
    return "read"


def league_of(query: str) -> str | None:
    """The league a request names, as the route reads it (the last ``league=``), stripped; None without one."""
    vals = params(query).get("league") or []
    v = str(vals[-1]).strip() if vals else ""
    return v or None


class Seen:
    """The leagues this process answered recently (any client): a research request for any other league fans out to its
    provider, so it is charged to ``heavy``. Bounded (``SEEN_MAX``, oldest first) and short-lived (``SEEN_TTL_S``)."""

    def __init__(self, ttl: float = SEEN_TTL_S, cap: int = SEEN_MAX, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl, self.cap, self.clock = ttl, cap, clock
        self.at: dict[str, float] = {}
        self._lock = threading.Lock()

    def fresh(self, league: str) -> bool:
        k = league.lower()
        if k.startswith("ref:"):
            return True                                  # no provider behind a reference key
        with self._lock:
            t = self.at.get(k)
            return t is not None and self.clock() - t < self.ttl

    def mark(self, league: str) -> None:
        k = league.lower()
        with self._lock:
            self.at.pop(k, None)
            self.at[k] = self.clock()
            while len(self.at) > self.cap:
                self.at.pop(next(iter(self.at)))


SEEN = Seen()


class Slots:
    """A ceiling on CPU-heavy work in flight across every client (research and heavy requests): ``LEAGUE_LAB_CPU_SLOTS``
    at once (default 4; 0 = off), the rest wait — holding no worker thread — up to ``LEAGUE_LAB_CPU_WAIT_S`` (20 s), then
    503 "busy". A slot is given back when the answer starts (a slow reader never holds one). Loop-agnostic: a counter
    under a lock, polled."""

    def __init__(self, n: int, wait_s: float) -> None:
        self.n, self.wait_s = n, wait_s
        self.busy = 0
        self.refused = 0
        self.waited = 0
        self._lock = threading.Lock()
        # ---- JA-6 (Wave J-A): what the limiter does, visible (status() and one log line); it answers nothing new
        self.waiting = 0
        self.peak = 0
        self.longest_wait = (0.0, None)          # (seconds, route)
        self.longest_hold = (0.0, None)
        self.busy_by_route: dict[str, int] = {}
        # ---- end JA-6
        self.returning = 0              # ---- JB-3: requests taking their slot back after a statement (ahead of new ones)
        self.released_for_statements = 0
        self.longest_retake = (0.0, None)

    def _try(self) -> bool:
        with self._lock:
            if self.busy < self.n and self.returning == 0:      # ---- JB-3: a request coming back from a statement first
                self.busy += 1
                return True
            return False

    # ---- JB-3 (Wave J-B): a request waiting on the database holds no CPU slot. `db.connection()` gives the request's
    # slot back while its statement runs (`Lease.pause`) and takes one again after (`Lease.resume` -> `take_back`): a
    # returning request goes ahead of every new one, and is never refused (past a long safety wait it goes over the
    # ceiling by one rather than answer "busy" mid-request): so no route answers "busy" that did not before. The trade:
    # a request may wait twice - once to start, once after a statement while four others compute.
    def take_back(self, route: str) -> float:
        """Blocking (a worker thread): a slot again for a request that had one; the seconds waited."""
        if self.n <= 0:
            return 0.0
        t0 = time.monotonic()
        deadline = t0 + max(self.wait_s, 1.0) * 3
        with self._lock:
            self.returning += 1
        try:
            while True:
                with self._lock:
                    if self.busy < self.n or time.monotonic() >= deadline:
                        self.busy += 1
                        self.peak = max(self.peak, self.busy)
                        waited = time.monotonic() - t0
                        if waited > self.longest_retake[0]:
                            self.longest_retake = (round(waited, 3), route)
                        in_use = self.busy
                        break
                time.sleep(0.02)
        finally:
            with self._lock:
                self.returning -= 1
        if waited > SLOW_SLOT_WAIT_S:
            log.warning("waited %.1f s for a CPU slot after a statement (%d of %d in use) on %s", waited, in_use, self.n, route)
        return waited

    def given_back(self, route: str) -> None:
        """A slot given back while its request's statement runs (not the end of the request)."""
        if self.n <= 0:
            return
        with self._lock:
            self.busy = max(0, self.busy - 1)
            self.released_for_statements += 1
    # ---- end JB-3

    async def acquire(self, route: str = "-") -> bool:
        if self.n <= 0:
            return True
        if self._try():
            self._note_in(route, 0.0)
            return True
        self.waited += 1
        import asyncio
        t0 = time.monotonic()
        deadline = t0 + self.wait_s
        with self._lock:
            self.waiting += 1
        try:
            while time.monotonic() < deadline:
                await asyncio.sleep(0.05)
                if self._try():
                    self._note_in(route, time.monotonic() - t0)
                    return True
        finally:
            with self._lock:
                self.waiting -= 1
        waited = time.monotonic() - t0
        with self._lock:
            self.refused += 1
            key = route if (route in self.busy_by_route or len(self.busy_by_route) < BUSY_ROUTES_MAX) else "other"
            self.busy_by_route[key] = self.busy_by_route.get(key, 0) + 1
            in_use = self.busy
            if waited > self.longest_wait[0]:
                self.longest_wait = (round(waited, 3), route)
        log.warning("answered busy after %.1f s waiting for a CPU slot (%d of %d in use) on %s", waited, in_use, self.n, route)
        return False

    def release(self, route: str = "-", held_s: float | None = None) -> None:
        if self.n <= 0:
            return
        with self._lock:
            self.busy = max(0, self.busy - 1)
            if held_s is not None and held_s > self.longest_hold[0]:
                self.longest_hold = (round(held_s, 3), route)

    # ---- JA-6 (Wave J-A)
    def _note_in(self, route: str, waited: float) -> None:
        with self._lock:
            self.peak = max(self.peak, self.busy)
            in_use = self.busy
            if waited > self.longest_wait[0]:
                self.longest_wait = (round(waited, 3), route)
        if waited > SLOW_SLOT_WAIT_S:
            log.warning("waited %.1f s for a CPU slot (%d of %d in use) on %s", waited, in_use, self.n, route)

    def status(self) -> dict:
        """/api/status `slots`: size, in use, waiting, and since the process started the longest wait (its route), the
        requests answered busy (by route: the heavy routes' shapes, at most BUSY_ROUTES_MAX, the rest "other") and the
        longest hold (its route). No user data, no query string, no id."""
        with self._lock:
            return {"size": self.n, "wait_limit_s": self.wait_s, "in_use": self.busy, "waiting": self.waiting,
                    "peak_in_use": self.peak, "waited": self.waited,
                    "longest_wait_s": self.longest_wait[0], "longest_wait_route": self.longest_wait[1],
                    "busy_answers": self.refused, "busy_by_route": dict(sorted(self.busy_by_route.items())),
                    "longest_hold_s": self.longest_hold[0], "longest_hold_route": self.longest_hold[1],
                    # ---- JB-3: a hold is CPU time now (a request's statements are not in it)
                    "released_for_statements": self.released_for_statements,
                    "longest_retake_wait_s": self.longest_retake[0], "longest_retake_route": self.longest_retake[1]}
    # ---- end JA-6

    def info(self) -> dict:
        return {"slots": self.n, "busy": self.busy, "waited": self.waited, "refused": self.refused, "wait_s": self.wait_s}


# ---- JA-6: the route a slot is counted under - the path's lower-case words, any other segment (an id, a team, a key)
# `*`: a closed set of shapes (the research / heavy routes), never a value a visitor typed
SLOW_SLOT_WAIT_S = 1.0
BUSY_ROUTES_MAX = 24
_WORD = re.compile(r"[a-z][a-z_.-]{0,30}")


class Lease:
    """JB-3: one request's CPU slot - paused around its statements, ended once when the answer starts or the request ends
    (whichever first); a statement still running when the request ended never takes a slot again (no slot is leaked)."""

    __slots__ = ("gate", "shape", "held", "closed", "t", "cpu_s", "lock")

    def __init__(self, gate: Slots, shape: str) -> None:
        self.gate, self.shape = gate, shape
        self.held, self.closed, self.t, self.cpu_s = True, False, time.monotonic(), 0.0
        self.lock = threading.Lock()

    def pause(self) -> bool:
        with self.lock:
            if not self.held or self.closed:
                return False
            self.held = False
            self.cpu_s += time.monotonic() - self.t
        self.gate.given_back(self.shape)
        return True

    def resume(self) -> None:
        with self.lock:
            if self.closed:
                return
        self.gate.take_back(self.shape)
        with self.lock:
            if self.closed:                                 # the request ended while we waited: give it straight back
                give = True
            else:
                give = False
                self.held, self.t = True, time.monotonic()
        if give:
            self.gate.given_back(self.shape)

    def end(self) -> None:
        with self.lock:
            if self.closed:
                return
            self.closed = True
            held, self.held = self.held, False
            if held:
                self.cpu_s += time.monotonic() - self.t
        if held:
            self.gate.release(self.shape, self.cpu_s)


LEASE: contextvars.ContextVar[Lease | None] = contextvars.ContextVar("league_lab_cpu_lease", default=None)


def route_shape(path: str) -> str:
    return "/".join(seg if (not seg or _WORD.fullmatch(seg)) else "*" for seg in str(path).split("/")[:6])[:80]
# ---- end JA-6


def slots_from_env() -> Slots:
    try:
        n = int(os.environ.get(SLOTS_ENV) or SLOTS_DEFAULT)
    except ValueError:
        n = SLOTS_DEFAULT
    try:
        w = float(os.environ.get(SLOTS_WAIT_ENV) or SLOTS_WAIT_DEFAULT)
    except ValueError:
        w = SLOTS_WAIT_DEFAULT
    return Slots(max(0, n), max(0.0, w))


_slots: Slots | None = None


def slots() -> Slots:
    global _slots
    if _slots is None:
        _slots = slots_from_env()
    return _slots


# ------------------------------------------------------------------------------ who the client is
def _ip(value: str | bytes | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if not value:
        return None
    s = (value.decode("latin-1") if isinstance(value, bytes) else str(value)).strip().strip('"')
    if s.startswith("[") and "]" in s:                  # "[2001:db8::1]:443"
        s = s[1:s.index("]")]
    elif s.count(":") == 1 and "." in s:                # "198.51.100.7:443"
        s = s.split(":", 1)[0]
    try:
        ip = ipaddress.ip_address(s.split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def _network(ip) -> bytes:
    """What one client is: an IPv4 address, an IPv6 /64."""
    if isinstance(ip, ipaddress.IPv6Address):
        return b"6" + ip.packed[:8]
    return b"4" + ip.packed


def _site(ip) -> bytes | None:
    """The coarse key (IM-3 fix): an IPv6 address's /48 (a site; one /48 holds 65,536 /64s). None for IPv4 (the fine key
    is the address already)."""
    if isinstance(ip, ipaddress.IPv6Address):
        return b"S" + ip.packed[:6]
    return None


MODES = ("auto", "edge", "cf-connecting-ip", "true-client-ip", "x-forwarded-for", "peer")


def resolve_mode(mode: str) -> str:
    """``auto`` is ``edge`` on Render (Render sets ``RENDER`` in every service's environment) and ``peer`` elsewhere: off
    Render nothing stands in front of the server to write those headers, so a client could write them itself."""
    if mode != "auto":
        return mode
    return "edge" if os.environ.get("RENDER") else "peer"


def client_address(headers: dict[bytes, bytes], peer: str | None, mode: str = "auto",
                   hops: int = 1) -> tuple[str, object]:
    """(source, address) — the source is named in /api/status; the address is an ipaddress object, or the peer's text
    ("testclient") when that is not an address. ``headers``: lower-cased names -> the last value sent under that name.

    ``edge`` (Render): ``CF-Connecting-IP`` (Cloudflare writes it and overwrites a client's), else the ``hops``-th
    ``X-Forwarded-For`` entry from the right (the one our proxy appended; the client writes only the left part), else
    the peer. The peer is never read from ``X-Forwarded-For``'s left end: the image runs uvicorn with
    ``--proxy-headers --forwarded-allow-ips='*'``, which puts exactly that client-written entry in the scope's client,
    so on Render the peer is used only when no header is there at all."""
    mode = resolve_mode(mode)
    if mode in ("edge", "cf-connecting-ip"):
        ip = _ip(headers.get(b"cf-connecting-ip"))
        if ip is not None:
            return "cf-connecting-ip", ip
    if mode == "true-client-ip":
        ip = _ip(headers.get(b"true-client-ip"))
        if ip is not None:
            return "true-client-ip", ip
    if mode in ("edge", "x-forwarded-for"):
        parts = [p for p in (headers.get(b"x-forwarded-for") or b"").decode("latin-1").split(",") if p.strip()]
        if len(parts) >= hops:
            ip = _ip(parts[-hops])
            if ip is not None:
                return "x-forwarded-for", ip
    peer_ip = _ip(peer)
    return "peer", peer_ip if peer_ip is not None else str(peer or "unknown")


# ------------------------------------------------------------------------------ the limiter
class Bucket:
    """One named token bucket for every client: client key -> the moment its bucket is full again (monotonic s)."""

    def __init__(self, name: str, per_minute: float, burst: float, max_clients: int) -> None:
        self.name = name
        self.per_minute, self.burst = float(per_minute), max(1.0, float(burst))
        self.interval = 60.0 / max(self.per_minute, 1e-9)          # seconds one token takes to come back
        self.tolerance = self.interval * (self.burst - 1.0)        # how far ahead of now a client may run
        self.max_clients = max(10, int(max_clients))
        self.full_at: dict[int, float] = {}                        # insertion order = last-seen order (an LRU)
        self.refused = 0
        self.evicted = 0

    def take(self, key: int, now: float) -> float:
        """0.0 when the request may go ahead (a token spent), else the seconds until one is back."""
        tat = self.full_at.get(key, now)
        if tat < now:
            tat = now
        wait = tat - now - self.tolerance
        if wait > 1e-9:
            self.refused += 1
            return wait
        self.full_at.pop(key, None)                                # move to the end: most recently seen
        self.full_at[key] = tat + self.interval
        if len(self.full_at) > self.max_clients:
            self._sweep(now)
        return 0.0

    def _sweep(self, now: float) -> None:
        """Forget the clients whose bucket is full again (no change in behaviour); if that is not enough (more than
        ``max_clients`` clients in debt at once), the least recently seen until 90% of the bound."""
        d = self.full_at
        for k in [k for k, t in d.items() if t <= now]:
            del d[k]
        target = int(self.max_clients * 0.9)
        if len(d) > target:
            drop = len(d) - target
            for k in list(d)[:drop]:
                del d[k]
            self.evicted += drop
            self.full_at = dict(d)                                 # compact the table after a mass delete

    def clients(self) -> int:
        return len(self.full_at)


class Limiter:
    def __init__(self, buckets: dict[str, tuple[float, float]] | None = None, *, max_clients: int = MAX_CLIENTS,
                 mode: str = "auto", hops: int = 1, enabled: bool = True,
                 clock: Callable[[], float] = time.monotonic, coarse: dict[str, tuple[float, float]] | None = None,
                 global_: dict[str, tuple[float, float]] | None = None) -> None:
        self.enabled = enabled
        self.mode, self.hops = mode, max(1, int(hops))
        self.clock = clock
        self.buckets = {n: Bucket(n, pm, b, max_clients) for n, (pm, b) in (buckets or DEFAULTS).items()}
        # IM-3 fix: an IPv6 /48 per bucket in COARSE, and one ceiling for every client together per bucket in GLOBAL
        self.coarse = {n: Bucket(f"{n}/48", pm, b, max_clients) for n, (pm, b) in (coarse if coarse is not None else COARSE).items()}
        self.globals = {n: Bucket(f"{n}:all", pm, b, 10) for n, (pm, b) in (global_ if global_ is not None else GLOBAL).items()}
        self._key = secrets.token_bytes(32)                        # per process: the address is never stored
        self._lock = threading.Lock()
        self.sources: dict[str, int] = {}

    def key(self, address: object) -> int:
        raw = _network(address) if isinstance(address, ipaddress.IPv4Address | ipaddress.IPv6Address) \
            else b"p" + str(address).encode("utf-8", "replace")
        return int.from_bytes(hmac.new(self._key, raw, hashlib.sha256).digest()[:8], "big") >> 4

    def _hkey(self, raw: bytes) -> int:
        return int.from_bytes(hmac.new(self._key, raw, hashlib.sha256).digest()[:8], "big") >> 4

    def check(self, bucket: str, address: object) -> float:
        """The seconds to wait (0: go ahead) for this client: its own bucket, then its IPv6 /48's for the coarse buckets."""
        b = self.buckets.get(bucket)
        if b is None:
            return 0.0
        k = self.key(address)
        with self._lock:
            now = self.clock()
            wait = b.take(k, now)
            if wait > 0:
                return wait
            c = self.coarse.get(bucket)
            site = _site(address) if c is not None else None
            return c.take(self._hkey(site), now) if site is not None else 0.0

    def check_global(self, bucket: str) -> float:
        """The seconds to wait before every client together may spend this bucket again (0: go ahead)."""
        g = self.globals.get(bucket)
        if g is None:
            return 0.0
        with self._lock:
            return g.take(0, self.clock())

    def info(self) -> dict:
        return {"enabled": self.enabled, "client_ip": self.mode, "proxy_hops": self.hops,
                "buckets": {n: {"per_minute": b.per_minute, "burst": b.burst, "clients": b.clients(),
                                "refused": b.refused, "evicted": b.evicted} for n, b in self.buckets.items()},
                "coarse": {n: {"per_minute": b.per_minute, "burst": b.burst, "sites": b.clients(), "refused": b.refused}
                           for n, b in self.coarse.items()},
                "all_clients": {n: {"per_minute": b.per_minute, "burst": b.burst, "refused": b.refused}
                                for n, b in self.globals.items()},
                "max_clients": next(iter(self.buckets.values())).max_clients if self.buckets else 0,
                "keyed_by": dict(self.sources)}


def _pair(raw: str | None, default: tuple[float, float], name: str) -> tuple[float, float]:
    if not raw:
        return default
    try:
        a, b = (float(x) for x in raw.replace("/", ",").split(",", 1))
        if a > 0 and b >= 1:
            return a, b
    except ValueError:
        pass
    log.warning("LEAGUE_LAB_RATE_%s=%r is not '<per minute>,<burst>': using %s", name.upper(), raw, default)
    return default


def from_env() -> Limiter:
    on = os.environ.get(SWITCH_ENV, "on").strip().lower() not in ("off", "0", "false", "no")
    buckets = {n: _pair(os.environ.get(f"LEAGUE_LAB_RATE_{n.upper()}"), d, n) for n, d in DEFAULTS.items()}
    coarse = {n: _pair(os.environ.get(f"LEAGUE_LAB_RATE_{n.upper()}_48"), d, f"{n}_48") for n, d in COARSE.items()}
    global_ = {n: _pair(os.environ.get(f"LEAGUE_LAB_RATE_{n.upper()}_ALL"), d, f"{n}_all") for n, d in GLOBAL.items()}
    try:
        cap = int(os.environ.get(CLIENTS_ENV) or MAX_CLIENTS)
    except ValueError:
        cap = MAX_CLIENTS
    mode = (os.environ.get(CLIENT_IP_ENV) or "auto").strip().lower()
    if mode not in MODES:
        log.warning("%s=%r is not known: auto", CLIENT_IP_ENV, mode)
        mode = "auto"
    try:
        hops = int(os.environ.get(HOPS_ENV) or 1)
    except ValueError:
        hops = 1
    return Limiter(buckets, max_clients=cap, mode=mode, hops=hops, enabled=on, coarse=coarse, global_=global_)


_limiter: Limiter | None = None


def limiter() -> Limiter:
    global _limiter
    if _limiter is None:
        _limiter = from_env()
    return _limiter


def reset(new: Limiter | None = None) -> Limiter:
    """A fresh limiter (tests; or after changing the environment): ``new`` or one read from the environment."""
    global _limiter, _slots, _usage, SEEN
    _limiter = new if new is not None else from_env()
    _slots = _usage = None                                 # IM-3 fix: the CPU slots, the usage ceiling, the seen leagues
    SEEN = Seen(clock=_limiter.clock)
    return _limiter


def _headers(scope) -> dict[bytes, bytes]:
    out: dict[bytes, bytes] = {}
    for k, v in scope.get("headers") or []:
        k = k.lower()
        out[k] = out[k] + b", " + v if k == b"x-forwarded-for" and k in out else v   # several XFF lines: one list
    return out


def scope_client(scope, lim: Limiter | None = None) -> tuple[str, object]:
    lim = lim or limiter()
    peer = (scope.get("client") or (None, None))[0]
    return client_address(_headers(scope), peer, lim.mode, lim.hops)


def client_group(scope, lim: Limiter | None = None) -> str:
    """PO (the Wave I-M review): the one name of a visitor for every other per-client limit (the accounts' sign-in
    limits) — the limiter's own source, mode and hops, an IPv4 address as it is and an IPv6 address as its /64 (one
    subscriber's block: rotating inside it buys nothing). A text, to be HMAC'd by the caller; never stored as it is."""
    _source, address = scope_client(scope, lim)
    return _group(address)


def _group(address: object) -> str:
    """``client_group`` of an address already resolved (IO-4: the middleware keys the provider share with it)."""
    if isinstance(address, ipaddress.IPv6Address):
        return str(ipaddress.IPv6Network((int(address) >> 64 << 64, 64)))
    return str(address)


class HourlyCeiling:
    """IM-3 fix: at most ``per_hour`` events an hour in all and ``per_client`` per visitor (``client_group``) — the usage
    count's rows. Counts reset on the hour (the process clock); the per-visitor map holds only visitors whose event was
    let through this hour, so it never outgrows ``per_hour``. ``allow(group)`` is True when the event may be written."""

    def __init__(self, per_hour: int, per_client: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_hour, self.per_client, self.clock = per_hour, per_client, clock
        self.hour = -1
        self.n = 0
        self.by: dict[int, int] = {}
        self.refused = 0
        self._key = secrets.token_bytes(32)
        self._lock = threading.Lock()

    def allow(self, group: str) -> bool:
        k = int.from_bytes(hmac.new(self._key, group.encode("utf-8", "replace"), hashlib.sha256).digest()[:8], "big")
        with self._lock:
            h = int(self.clock() // 3600)
            if h != self.hour:
                self.hour, self.n, self.by = h, 0, {}
            mine = self.by.get(k, 0)
            if self.n >= self.per_hour or mine >= self.per_client:
                self.refused += 1
                return False
            self.n += 1
            self.by[k] = mine + 1
            return True

    def info(self) -> dict:
        return {"per_hour": self.per_hour, "per_client": self.per_client, "this_hour": self.n, "visitors": len(self.by),
                "refused": self.refused}


USAGE_PER_HOUR_ENV, USAGE_PER_CLIENT_ENV = "LEAGUE_LAB_USAGE_PER_HOUR", "LEAGUE_LAB_USAGE_PER_CLIENT_HOUR"
USAGE_PER_HOUR, USAGE_PER_CLIENT = 1200, 120
_usage: HourlyCeiling | None = None


def usage_ceiling() -> HourlyCeiling:
    """The usage rows' ceiling: 1,200 an hour in all (≈ 30 times a Sunday's busiest real hour: ~50 managers × 20 screens
    a day), 120 an hour per visitor (a screen every 30 seconds for an hour); env ``LEAGUE_LAB_USAGE_PER_HOUR`` /
    ``LEAGUE_LAB_USAGE_PER_CLIENT_HOUR``."""
    global _usage
    if _usage is None:
        def num(name: str, default: int) -> int:
            try:
                return max(0, int(os.environ.get(name) or default))
            except ValueError:
                return default
        _usage = HourlyCeiling(num(USAGE_PER_HOUR_ENV, USAGE_PER_HOUR), num(USAGE_PER_CLIENT_ENV, USAGE_PER_CLIENT))
    return _usage


def refusal(wait_s: float, bucket: str) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    n = max(1, math.ceil(wait_s))
    words = WORDS_ONE if n == 1 else WORDS.format(n=n)
    body = json.dumps({"error": words, "detail": words, "code": "rate_limited", "retry_after_s": n,
                       "bucket": bucket}).encode()
    return 429, [(b"content-type", b"application/json"), (b"retry-after", str(n).encode()),
                 (b"cache-control", b"no-store"), (b"content-length", str(len(body)).encode())], body


class RateLimit:
    """The middleware (pure ASGI: nothing is buffered, a refused request never reaches a route)."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        lim = limiter()
        query = (scope.get("query_string") or b"").decode("latin-1")
        name = bucket_for(scope.get("method", "GET"), scope.get("path", ""), query)
        if name is None:
            return await self.app(scope, receive, send)
        league = league_of(query) if name == "research" else None
        if league is not None and not SEEN.fresh(league):
            name = "heavy"                                 # IM-3 fix: an on-demand league's first answer fans out
        share = None                                                                     # ---- IO-4
        if lim.enabled:
            source, address = scope_client(scope, lim)
            lim.sources[source] = lim.sources.get(source, 0) + 1
            wait = lim.check(name, address)
            if wait > 0:
                return await _send(send, *refusal(wait, name))
            wait = lim.check_global(name)
            if wait > 0:
                return await _send(send, *busy(wait))
            # ---- IO-4 (Wave I-O): the provider calls this request makes spend its client's own share (provider_share)
            share = provider_share.CLIENT.set(_group(address))
        try:                                                                             # ---- IO-4: share reset
            await self._admitted(scope, receive, send, name, league)
        finally:
            if share is not None:
                provider_share.CLIENT.reset(share)

    async def _admitted(self, scope, receive, send, name: str, league: str | None) -> None:
        gate = slots() if name in ("research", "heavy") else None
        shape = route_shape(scope.get("path") or "") if gate is not None else "-"          # ---- JA-6
        if gate is not None and not await gate.acquire(shape):
            return await _send(send, *busy(30.0))
        lease = Lease(gate, shape) if gate is not None else None                           # ---- JB-3
        token = LEASE.set(lease) if lease is not None else None
        status = 0

        async def send_and_release(message):
            nonlocal status
            if message.get("type") == "http.response.start":
                status = int(message.get("status") or 0)
                if lease is not None:
                    lease.end()                                                            # ---- JB-3 (JA-6's hold: CPU time)
            await send(message)

        try:
            await self.app(scope, receive, send_and_release)
        finally:
            if lease is not None:
                lease.end()
                LEASE.reset(token)
        if league is not None and status == 200:
            SEEN.mark(league)


async def _send(send, status: int, headers: list[tuple[bytes, bytes]], body: bytes) -> None:
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def busy(wait_s: float) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    """Every client together is over a ceiling (or the CPU slots stayed full): 503 "busy" — the words and code the
    Sleeper budget already uses, which the web says as "Busy right now. Try again in a minute."."""
    n = max(1, math.ceil(wait_s))
    body = json.dumps({"error": BUSY, "detail": BUSY, "code": "busy", "retry_after_s": n}).encode()
    return 503, [(b"content-type", b"application/json"), (b"retry-after", str(n).encode()),
                 (b"cache-control", b"no-store"), (b"content-length", str(len(body)).encode())], body


def probe(scope) -> dict:
    """``GET /api/ratelimit``: how this request was keyed — the source's name and whether the address used is the
    documentation address ``203.0.113.9`` (send it in a spoofable header to see whether the edge kept it). Never the
    address itself."""
    lim = limiter()
    source, address = scope_client(scope, lim)
    return {"enabled": lim.enabled, "client_ip": lim.mode, "resolved": resolve_mode(lim.mode), "keyed_by": source,
            "test_address_used": str(address) == TEST_ADDRESS,
            "bucket_tag": format(lim.key(address) & 0xFFFF, "04x"),      # two devices, one tag = one bucket

            "buckets": {n: [b.per_minute, b.burst] for n, b in lim.buckets.items()}}
