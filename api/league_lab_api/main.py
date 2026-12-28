"""League Lab read-only API + the phone web app's static files (plan D7 spike). One process, one deploy.

    uv run uvicorn league_lab_api.main:app --port 8581          # from api/

Endpoints (all GET but login/logout; JSON; read-only role; cached 10 minutes like the app):
    /api/session                         is the gate on, is this browser signed in
    /api/login  /api/logout              the beta password → a signed cookie (or a bearer token)
    /api/leagues                         current-season leagues (ui.current_leagues)
    /api/leagues?username=               a Sleeper user's leagues this season, their team in each (plan F3)
    /api/leagues?mfl=<link or id>        a MyFantasyLeague league: its card and team picker (Wave I-0, key mfl:<id>)
    /api/leagues?sleeper=<link or id>    ---- II-5: a Sleeper league by its link or id: its card and team picker
    /api/providers                       ---- II-5: each provider's capabilities (platforms.capabilities)
                                         ---- IK-3: + espn_private, yahoo_configured
    /api/leagues?espn=<link or id>       ---- IK-3: an ESPN league (`espn:<id>`): its card and team picker
    /api/leagues?yahoo=<link, key or id> ---- IK-3: a Yahoo league (`yahoo:<game>.l.<id>`): its card and team picker
    /api/leagues?yahoo_me=1              ---- IK-3: the signed-in user's Yahoo leagues (IK-2's `ll_yahoo` cookie)
    /api/leagues/{league_id}/rosters     the team picker's options
    /api/my-week?league=&team=           Home's My Week: record line, the cards (numbers + the cards' own text), lineup;
                                         a league the database does not have is served on demand from Sleeper
                                         (plan E3: ondemand.py; `source=sleeper` forces that path for a known league)
    /api/player/{gsis}?league=&team=     the player card's sections (any league: on demand, plan F3) + rest of season
    /api/ros?league=&position=&limit=    rest of season: the mart for a house league, priced on request otherwise (F3)
    /api/record?league=                  our record vs Sleeper's projections (house leagues; F3)
    /api/search?league=&q=               the player card's search box (any league: Sleeper's directory, H1)
    /api/about?league=                   About the numbers: the model, what it leans on most, its grades (H1)
    /api/status                          the freshness line, the stale-injury warning, the injury feed's stamp, the warm-up;
                                         ---- IH-1: `nightly` = the stale state (a missed morning update: 30 hours)
                                         for an operator (operators.py) also the server's own numbers: Sleeper's cache
                                         ages + budget, the pool, the slots, ---- INF-2: `memory` = the RSS and the
                                         caches' byte budget by region
    /api/league/scoring-check?league=&week=  our points vs the league's own for a scored week (Wave I-C, IC-1)
    POST /api/usage, /api/usage/summary  ---- U-1: one count per screen view (its own read-write transaction), the counts (an operator's)
    /api/events?league=&team=&hours=     ---- IG-2: this roster's stored events (status moves, news, briefs; an operator's)
    /api/account/*                       ---- IK-4: accounts (sign-in by an emailed link, saved leagues, preferences)
    /api/account/watchlist?league=&team= ---- IL-5: the saved players in one league (the watchlist screen)
    /api/ratelimit                       ---- IM-3: how this request was keyed by the rate limiter (never the address)
---- IM-3 (Wave I-M): the gate is a switch (LEAGUE_LAB_GATE = open | password; auth.py), every /api/ route but the
health check is rate-limited (ratelimit.py), cross-site writes, oversized bodies and the response headers are the
Guard's (security.py), and `ref:ppr` / `ref:half` / `ref:std` are leagues for browsing without one (refleague.py):
the research routes answer them without ownership, the decision routes with 404 {"code": "needs_league"}.
docs/SECURITY_PUBLIC.md.
Errors are {"error": "<plain words>"} (plus the older "detail"): 404 unknown league / team / player / user,
502 Sleeper did not answer, 503 the numbers are not ready yet / busy (our Sleeper budget).
Everything else is the web app (web/dist): a real file, else index.html (the app routes itself).
"""

from __future__ import annotations

import logging  # ---- IM-3
import math
import mimetypes
import os as _os_env  # ---- IM-3 fix: LEAGUE_LAB_API_DOCS
from contextlib import asynccontextmanager
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse  # IN-1: HTMLResponse
from league_lab import anyleague as A
from league_lab import memo  # ---- INF-2: the memory budget
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import (  # availability: I0-A; news: N1
    auth,
    availability,
    db,
    myweek,
    news,
    ondemand,
    operators,
    player,
    research,
    venues,
)
from .applib import cards, ui
from .db import Busy, DataNotReady, query
from .myweek import NotFound, SeasonOver
from .settings import APP_NAME, web_dist

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    db.close()


# ---- IM-3 fix (the Wave I-M review): the API's own documentation (Swagger UI and the OpenAPI schema) is off unless
# LEAGUE_LAB_API_DOCS=on — a public site does not publish its route map, and the gate does not cover these two paths.
API_DOCS = _os_env.environ.get("LEAGUE_LAB_API_DOCS", "").strip().lower() in ("on", "1", "true", "yes")
app = FastAPI(title=f"{APP_NAME} API (League Lab)", version="0.1.0", lifespan=lifespan,
              docs_url="/api/docs" if API_DOCS else None, openapi_url="/api/openapi.json" if API_DOCS else None,
              redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=500)


@app.middleware("http")
async def _give_memory_back(request: Request, call_next):
    """INF-2 (Wave I-J): after a request, hand the freed heap back to the system when the RSS grew since the last time
    (``memo.relieve``: glibc's malloc_trim, at most every few seconds; a no-op elsewhere)."""
    response = await call_next(request)
    memo.relieve()
    return response

JSON_CACHE = "private, max-age=120"
_log = logging.getLogger("league_lab_api")      # ---- IM-3

from . import ratelimit, refleague, security  # noqa: E402 - ---- IM-3 (Wave I-M): its own block, below

refleague.install()          # ---- IM-3: `ref:` keys answer through the platforms Router (refleague.py)


# errors: {"error": "<plain words>"} (the contract), "detail" kept for the D7 spike's web client
@app.exception_handler(SeasonOver)
async def _season_over(_req: Request, exc: SeasonOver):
    return JSONResponse({"error": str(exc), "detail": str(exc)}, status_code=409, headers={"Cache-Control": "no-store"})


@app.exception_handler(NotFound)
async def _not_found(_req: Request, exc: NotFound):
    extra = {k: getattr(exc, k) for k in ("code", "fix", "provider", "private_form")   # ---- II-5 (IK-3: provider, private_form)
             if getattr(exc, k, None)}
    return JSONResponse({"error": str(exc), "detail": str(exc), **extra}, status_code=404, headers={"Cache-Control": "no-store"})


# a league key nothing answers for ("ref:nope", an id the platform does not have) on a route that did not say so itself:
# 404 in words, never a 500
@app.exception_handler(A.LeagueNotFound)
async def _league_not_found(req: Request, exc: A.LeagueNotFound):
    league = req.query_params.get("league") or req.path_params.get("league_id")
    words = "Not a scoring we know." if refleague.is_reference(league) else str(exc)
    return JSONResponse({"error": words, "detail": words}, status_code=404, headers={"Cache-Control": "no-store"})


@app.exception_handler(ondemand.SleeperDown)
async def _sleeper_down(_req: Request, exc: ondemand.SleeperDown):
    who = "MyFantasyLeague" if "MyFantasyLeague" in str(exc) else "Sleeper"      # I0-B: an MFL league says so
    who = getattr(exc, "who", None) or next((w for w in ("ESPN", "Yahoo") if w in str(exc)), who)   # ---- IK-3
    # ---- IM-3: the cause (a provider's URL, an exception's text) goes to the server's log, not to a public answer
    _log.warning("provider down (%s): %s", who, exc)
    return JSONResponse({"error": f"{who} did not answer", "detail": f"{who} did not answer. Try again in a minute.",
                         "code": "provider_down"}, status_code=502, headers={"Cache-Control": "no-store"})  # II-5: code


@app.exception_handler(A.SleeperBusy)
async def _sleeper_busy(_req: Request, exc: A.SleeperBusy):
    return JSONResponse({"error": "busy, try again in a minute", "detail": "busy, try again in a minute", "code": "busy"}, status_code=503,  # II-5: code
                        headers={"Cache-Control": "no-store", "Retry-After": "60"})


# ---- PO (Wave I-W): every pooled connection busy for db.POOL_WAIT_S -> 503 in words (the web's retry card), not a 500
@app.exception_handler(Busy)
async def _busy(_req: Request, exc: Busy):
    words = "The site is busy right now. Try again in a few seconds."
    return JSONResponse({"error": "busy right now", "detail": words, "code": "busy"}, status_code=503,
                        headers={"Cache-Control": "no-store", "Retry-After": "5"})
# ---- end PO


@app.exception_handler(DataNotReady)
async def _not_ready(_req: Request, exc: DataNotReady):
    _log.warning("not ready: %s", exc)          # the table's name is the log's, not the answer's
    return JSONResponse({"error": "the numbers are not ready yet",
                         "detail": "This table is not on this database right now. If the data is being refreshed "
                                   "(nightly), reload in a minute or two."}, status_code=503,
                        headers={"Cache-Control": "no-store"})


@app.exception_handler(operators.NotOperator)
async def _not_operator(_req: Request, _exc: operators.NotOperator):
    return JSONResponse({"error": operators.WORDS, "detail": operators.WORDS, "code": "operator_only"}, status_code=403,
                        headers={"Cache-Control": "no-store"})


@app.exception_handler(StarletteHTTPException)
async def _http(_req: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": str(exc.detail), "detail": exc.detail}, status_code=exc.status_code,
                        headers=getattr(exc, "headers", None))


# ---- IH-1 (Wave I-H): a 500 in the error contract's shape — plain words that name the status page (the web card
# says the same); never the exception's text. Starlette still logs the traceback and re-raises it to the server.
@app.exception_handler(Exception)
async def _server_error(_req: Request, exc: Exception):
    words = "Something broke on our side. /api/status says whether the data is up and when it was last updated."
    # PO (Wave I-W): `kind` is the exception's class name and nothing else (never its text), so a check that meets a
    # 500 can say what kind it was without anyone opening the server's log
    return JSONResponse({"error": words, "detail": words, "status": "/api/status", "kind": type(exc).__name__[:60]},
                        status_code=500, headers={"Cache-Control": "no-store"})
# ---- end IH-1


def require_auth(request: Request) -> None:
    token = auth.token_from(request.cookies.get(auth.COOKIE), request.headers.get("authorization"))
    if not auth.valid(token):
        raise HTTPException(status_code=401, detail="Private beta. Enter the password from your invite.")
    provider_gate(request.query_params.get("league") or request.path_params.get("league_id"))   # ---- IK-3


# ---- IK-3 (Wave I-K): ESPN / Yahoo per request. (1) A league read as one user (a private ESPN league with his cookies,
# any Yahoo league with his session) is never served from a cache to another: before any route (and its memo regions)
# answers for an `espn:` or a `yahoo:` key, the adapter's `require_access` checks this request's own session
# (``provider_gate``, from ``require_auth``, which every data route depends on; the trade POST checks its body's league). (2) STUB only: the stand-in Yahoo adapter's token
# (``ondemand.YAHOO_TOKEN``); the real Yahoo session is IK-2's middleware (``yahoo_connect``, below).
def provider_gate(league: str | None) -> None:
    if not league or not (A.platforms.is_espn(league) or A.platforms.is_yahoo(league)):
        return
    provider = "espn" if A.platforms.is_espn(league) else "yahoo"
    try:
        A.sleeper().serving(A.check_id(league))             # the Router runs the adapter's require_access
    except A.LeagueNotFound as exc:
        raise ondemand.provider_error(provider, league, exc) from exc
    except A.SleeperUnavailable as exc:
        down = ondemand.SleeperDown(str(exc))
        down.who = A.platforms.SHORT[provider]              # type: ignore[attr-defined]
        raise down from exc
    except RuntimeError as exc:                             # the server has no keys for it (…_not_configured)
        if not str(getattr(exc, "code", "") or "").endswith("_not_configured"):
            raise
        raise ondemand.provider_error(provider, league, A.platforms.ProviderNotConfigured(provider)) from exc


@app.middleware("http")
async def _provider_context(request: Request, call_next):
    reset = ondemand.YAHOO_TOKEN.set(ondemand.yahoo_token_from(request.cookies.get("ll_yahoo")))   # STUB only
    try:
        return await call_next(request)
    finally:
        ondemand.YAHOO_TOKEN.reset(reset)
# ---- end IK-3


# ---- IM-3 (Wave I-M): a reference key (`ref:half`) on a decision route — My Week, Waivers, Trades, Team, League and the
# rest that need a roster — is not an error: 404 {"code": "needs_league", "error": "Open your league to see this."},
# which the web turns into an invitation card. A research route answers it without ownership (`_research`).
@app.exception_handler(refleague.NeedsLeague)
async def _needs_league(_req: Request, _exc: refleague.NeedsLeague):
    return refleague.needs_league()


def needs_league(request: Request) -> None:
    league = request.query_params.get("league") or request.path_params.get("league_id")
    if refleague.is_reference(league):
        raise refleague.NeedsLeague()


def _research(data, league: str | None, response: Response):
    """A research route's answer: as before, or — for a reference key — without any ownership field."""
    return _json(refleague.public(data) if refleague.is_reference(league) else data, response)
# ---- end IM-3


def clean(v):
    """JSON-safe: NaN / NaT → null, numpy and pandas scalars → Python (unknown is null, never 0)."""
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [clean(x) for x in v]
    if v is None or isinstance(v, str | bool):
        return v
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(v, int):
        return v
    if hasattr(v, "isoformat"):
        return None if pd.isna(v) else v.isoformat()
    if hasattr(v, "item"):                                  # numpy scalar
        return clean(v.item())
    try:
        return None if pd.isna(v) else v
    except (TypeError, ValueError):
        return v


def _json(data, response: Response):
    response.headers["Cache-Control"] = JSON_CACHE
    return JSONResponse(clean(data), headers={"Cache-Control": JSON_CACHE})


# ---------------------------------------------------------------- session
class Login(BaseModel):
    password: str


# ---- H0 health (plan H0, Wave H): what the host's health check and scripts/smoke.sh read --------------------------
#   GET /api/health (no password) → {"ok": true, "version": "<release stamp or git sha>", "as_of": "<the newest
#   ops.projections.fitted_at>", "board_source": "auto" | "nfl_wide" | "borrow", "database": "ok" | "unreachable: …"}
#   Always 200 while the process runs: the host restarts a process whose health check fails, and a restart does not
#   fix a database that is waking up or down — the database's state is in the body, and the smoke script fails on it.
#   as_of is read on its own short connection at most once an hour (once a minute while it fails): a health check
#   every few seconds must neither keep Neon's compute awake nor wait on the pool. version: LEAGUE_LAB_VERSION (the
#   image's build argument: the commit the GitHub workflow built), else Render's RENDER_GIT_COMMIT, else this
#   checkout's `git rev-parse`, else "dev".
import os as _os  # noqa: E402 - the block stays self-contained
import subprocess as _subprocess  # noqa: E402
import threading as _threading  # noqa: E402
import time as _time  # noqa: E402

import psycopg as _psycopg  # noqa: E402

from .settings import ROOT as _ROOT  # noqa: E402
from .settings import app_dsn as _app_dsn  # noqa: E402

_HEALTH_TTL_S, _HEALTH_RETRY_S = 3600.0, 60.0
_health_state: dict = {"as_of": None, "database": "not checked yet", "next": 0.0, "version": None}
_health_lock = _threading.Lock()


def _version() -> str:
    if _health_state["version"] is None:
        stamp = _os.environ.get("LEAGUE_LAB_VERSION", "").strip()
        if not stamp or stamp == "dev":
            stamp = _os.environ.get("RENDER_GIT_COMMIT", "").strip()[:12]
        if not stamp:
            try:
                stamp = _subprocess.run(["git", "-C", str(_ROOT), "rev-parse", "--short=12", "HEAD"], capture_output=True,
                                        text=True, timeout=2, check=True).stdout.strip()
            except (OSError, _subprocess.SubprocessError):
                stamp = ""
        _health_state["version"] = stamp or "dev"
    return _health_state["version"]


def _refresh_as_of() -> None:
    """The newest fitted_at of the decision record, on a short connection of its own (5 s to connect)."""
    try:
        with _psycopg.connect(_app_dsn(), connect_timeout=5, autocommit=True, prepare_threshold=None) as conn:  # IT-4
            row = conn.execute("select max(fitted_at) from ops.projections").fetchone()
        _health_state.update(as_of=None if row is None or row[0] is None else row[0].isoformat(), database="ok",
                             next=_time.monotonic() + _HEALTH_TTL_S)
    except _psycopg.Error as exc:
        _health_state.update(database=f"unreachable: {exc.__class__.__name__}", next=_time.monotonic() + _HEALTH_RETRY_S)


@app.get("/api/health", include_in_schema=False)
def health(response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    if _time.monotonic() >= _health_state["next"] and _health_lock.acquire(blocking=False):
        try:                                # one refresh at a time; the others answer with the last value
            _refresh_as_of()
        finally:
            _health_lock.release()
    out = {"ok": True, "version": _version(), "as_of": _health_state["as_of"], "board_source": A.board_source(),
           "database": _health_state["database"]}
    # ---- IH-1: `stale` (true when as_of is older than 30 hours: a missed nightly; null when as_of is unknown) and
    # `age_hours` - the age at the moment of the answer, so the hour-long cache of as_of never hides a missed morning
    nightly = _freshness.nightly_state(_health_state["as_of"])
    out.update(stale=nightly["stale"], age_hours=nightly["age_hours"])
    # ---- end IH-1
    return out
# ---- end H0 health


# ---- IS-4 (Wave I-S): a new publication refreshes as_of at the next health check (db.watch_publication's callback)
def _publication_changed(_new_id) -> None:
    _health_state["next"] = 0.0


db.on_publication.append(_publication_changed)

# ---- JB-3 (Wave J-B): one warm-up pass of the heavy screens when a new publication is seen (league_lab_api/warm.py)
from . import warm as _warm  # noqa: E402

_warm.install()
# ---- end JB-3
# ---- end IS-4


# ---- IH-1 (Wave I-H): the stale state (league_lab/freshness.py; docs/HOSTING.md § 5 "When the nightly is late or
# fails"). /api/status reads as_of on the pool at every call (it is asked once a screen
# load, not every few seconds like the health check) and hands the newer value to the health state, so the two
# never disagree for long; a failed read falls back to the health state's last value.
from league_lab import freshness as _freshness  # noqa: E402 - the block stays self-contained


def _status_nightly() -> dict:
    try:
        df = query("select max(fitted_at) as t from ops.projections")
        t = None if df.empty or pd.isna(df["t"].iloc[0]) else pd.Timestamp(df["t"].iloc[0])
        if t is not None:
            t = (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).to_pydatetime()
            _health_state["as_of"] = t.isoformat()
        as_of = None if t is None else t.isoformat()
    except Exception:  # noqa: BLE001 - a status line, never a failure
        as_of = _health_state["as_of"]
    try:                                    # the words say injury statuses are live only when the overlay is on
        live = availability.enabled()
    except Exception:  # noqa: BLE001
        live = False
    return _freshness.nightly_state(as_of, live_injuries=live)
# ---- end IH-1


@app.get("/api/session")
def session(request: Request, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    token = auth.token_from(request.cookies.get(auth.COOKIE), request.headers.get("authorization"))
    return {"gate": auth.gate_on(), "signed_in": auth.valid(token)}


@app.post("/api/login")
def login(body: Login, request: Request, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    if not auth.gate_on():
        return {"ok": True, "token": None}
    if not auth.check_password(body.password):
        raise HTTPException(status_code=401, detail="That is not it.")
    token = auth.issue()
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(auth.COOKIE, token, max_age=auth.TOKEN_DAYS * 86400, httponly=True, samesite="lax",
                        secure=secure, path="/")
    return {"ok": True, "token": token}


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


# ---------------------------------------------------------------- data (read-only)
# ---- I0-B (Wave I-0): `?mfl=<league link or id>` = a MyFantasyLeague league (ondemand.mfl_league); league keys may be
# `mfl:<id>` (anyleague.check_id accepts both; known_league is false for them: always served on demand).
# I0-C: `?mfl_search=<link, id or the league's name>` (ondemand.mfl_search): a link or an id answers as `?mfl=`.
@app.get("/api/leagues", dependencies=[Depends(require_auth)])
def leagues(response: Response, username: str | None = None, mfl: str | None = None, mfl_search: str | None = None,
            sleeper: str | None = None, espn: str | None = None, yahoo: str | None = None, yahoo_me: str | None = None):
    # ---- IK-3: ESPN by link or id, Yahoo by link / key / id, the signed-in user's Yahoo leagues (never cached)
    if espn is not None:
        return _json(ondemand.espn_league(espn), response)
    if yahoo is not None:
        return _json(ondemand.yahoo_league(yahoo), response)
    if yahoo_me is not None:
        out = _json(ondemand.yahoo_me(), response)
        out.headers["Cache-Control"] = "no-store"
        return out
    # ---- end IK-3
    if sleeper is not None:                    # ---- II-5: a Sleeper league link or id -> its card and team picker
        return _json(ondemand.sleeper_league(sleeper), response)
    if mfl_search is not None:
        return _json(ondemand.mfl_search(mfl_search), response)
    if mfl is not None:
        return _json(ondemand.mfl_league(mfl), response)
    if username is None:
        return _json(myweek.leagues(), response)
    return _json(ondemand.leagues_for_user(username), response)


# ---- II-5 (Wave I-I): what each provider gives (platforms.capabilities; docs/PROVIDERS.md) — the setup screen's
# "what works on MFL" lines and any screen's "not available for MFL leagues yet". Static: cached like the app's JSON.
@app.get("/api/providers", dependencies=[Depends(require_auth)])
def providers(response: Response):
    return _json({"providers": A.platforms.all_capabilities(), "features": list(A.platforms.FEATURES),
                  **ondemand.provider_flags()}, response)       # ---- IK-3: espn_private, yahoo_configured
# ---- end II-5


@app.get("/api/leagues/{league_id}/rosters", dependencies=[Depends(require_auth), Depends(needs_league)])
def rosters(league_id: str, response: Response, source: str | None = None):
    if source == "sleeper" or not myweek.known_league(league_id):
        return _json(ondemand.rosters_for_league(league_id), response)
    return _json(myweek.rosters(league_id), response)
# ---- end I0-B


# ---- IA-3 (Wave I-A): `market_points` on My Week's lineup rows (Sleeper's number for the week, this league's
# scoring; None where the market mart has no row — why.market_points)
def why_market_rows(out: dict, league: str, *, house: bool) -> dict:
    from . import why
    try:
        rows = [r for k in ("lineup", "lineup_full") for r in (out.get(k) or [])]
        if not rows:
            return out
        if house:
            season, scoring = ondemand._scoring_of(league, None, True)
        else:
            season, scoring = ondemand._scoring_of(league, ondemand.A.sleeper().league(league), False)
        week = out.get("week")
        m = ({} if not ondemand.A.platforms.is_sleeper(league)          # ---- IE-0: Sleeper's number (IK-3: not ESPN / Yahoo)
             else why.market_points(season, week, [r.get("gsis_id") for r in rows], scoring))
    except Exception:  # noqa: BLE001 - My Week never fails for the market line
        m = {}
    for k in ("lineup", "lineup_full"):
        for r in out.get(k) or []:
            r["market_points"] = m.get(str(r.get("gsis_id"))) if r.get("gsis_id") else None
    return out
# ---- end IA-3


@app.get("/api/my-week", dependencies=[Depends(require_auth), Depends(needs_league)])
def my_week(league: str, team: int, response: Response, source: str | None = None):
    from . import league_gate as LG  # ---- IS-2 item 3: provenance + the starter caveats (data)
    from . import (
        sleeper_lean as SL,  # ---- JB-2: a close call says when Sleeper's pre-kickoff numbers lean the other way
    )
    if source == "sleeper" or not myweek.known_league(league):
        return _json(SL.apply(LG.with_lineup(why_market_rows(ondemand.my_week(league, team), league, house=False)), league,  # IA-3
                              house=False), response)
    return _json(SL.apply(LG.with_lineup(why_market_rows(myweek.my_week(league, team), league, house=True)), league,          # IA-3
                          house=True), response)


@app.get("/api/player/{gsis}", dependencies=[Depends(require_auth)])
def player_card(gsis: str, league: str, response: Response, team: int | None = None, source: str | None = None):
    # ---- IP-4 fix round (Wave I-P): a team defense's card (a closed set of team codes; league_lab_api/unitcard.py)
    from . import unitcard as unitcard_mod
    if unitcard_mod.unit_code(gsis) is not None:
        return _research(venues.on_card(unitcard_mod.defense_card(league, gsis, team)), league, response)
    # ---- end IP-4
    if source == "sleeper" or not myweek.known_league(league):
        out = ondemand.player_card(league, gsis)
    else:
        out = player.player_card(league, gsis)
    out["viewer_roster_id"] = team
    # ---- IX-2: who he is and his usage by game situation, the same for every league kind and no league
    out["bio"] = player.bio(gsis)
    out["situations"] = player.situations(gsis, out.get("season")) if out.get("season") is not None else None
    # ---- end IX-2
    if refleague.is_reference(league):                         # ---- IN-2: the scoring in the head, the value, no owner
        out = refleague.card(out, league)                      # ---- end IN-2
    # ---- IZ-3: what he means for this roster (no league: nothing) and at most three reasons
    try:
        out["roster_line"] = (None if refleague.is_reference(league) else
                              player.roster_line(league, gsis, team, out,
                                                 house=not (source == "sleeper" or not myweek.known_league(league))))
    except Exception:  # noqa: BLE001 - a line never costs the card
        out["roster_line"] = None
    out["reasons"] = player.reasons(out)
    # ---- end IZ-3
    # ---- player card Pass A (docs/PLAYER_CARD.md): the roster decision, typed — My Week's suggestion, never the
    # projection-only order; no league (the reference league): null. Never costs the card.
    try:
        out["decision"] = (None if refleague.is_reference(league) else
                           player.decision_block(league, gsis, team, out,
                                                 house=not (source == "sleeper" or not myweek.known_league(league))))
    except Exception:  # noqa: BLE001 - a block never costs the card
        logging.getLogger(__name__).exception("player card: decision block failed for %s", gsis)
        out["decision"] = None
    for k in ("forecast", "game", "matchup_line", "evidence"):
        out.setdefault(k, None)
    # ---- end Pass A
    out = venues.on_card(out)                                              # ---- HF-3: where he plays, and its weather
    # ---- JB-4: points over expected in one sentence (Usage), season to date in this league's scoring; none: no line
    try:
        from . import poe
        out["expected_line"] = poe.card_line(league, gsis, out.get("season"), out.get("position"), source=source)
    except Exception:  # noqa: BLE001 - a line never costs the card
        out["expected_line"] = None
    # ---- end JB-4
    # ---- DY-3 (Iteration 39): his dynasty value from DynastyProcess, both flavours, the league's own first; none: None
    try:
        from . import dynasty as dynasty_mod
        out["dynasty"] = dynasty_mod.card(league, gsis)
    except Exception:  # noqa: BLE001 - a line never costs the card
        out["dynasty"] = None
    # ---- end DY-3
    out = provenance.with_card(out)                                                               # ---- IR-4
    return _research(out, league, response)                                                       # ---- IM-3


@app.get("/api/ros", dependencies=[Depends(require_auth)])
def ros(league: str, response: Response, position: str = "ALL", limit: int = 50,
        view: str = "points", team: int | None = None, who: str = "all"):          # ---- IB-3: view=lineup&team=
    view = ratelimit.norm(view) or "points"           # ---- IM-3 fix: one spelling for the bucket, this rule and ondemand
    if ratelimit.lineup_view(view) and refleague.is_reference(league):                        # ---- IM-3
        raise refleague.NeedsLeague()
    return _research(provenance.with_ros(ondemand.ros(league, position, limit, view=view, team=team, who=who)), league, response)  # ---- IR-4


@app.exception_handler(ondemand.BadView)                                              # ---- IB-3
async def _bad_view(_req: Request, exc: ondemand.BadView):
    return JSONResponse(status_code=400, content={"error": str(exc)})


@app.get("/api/record", dependencies=[Depends(require_auth)])
def record(league: str, response: Response, team: int | None = None):   # ---- V-2: `team` -> decisions.team
    if refleague.is_reference(league):                         # ---- IM-3: the model's record, no lineup record
        return _research(refleague.record(league), league, response)
    return _json(ondemand.record(league, team=team), response)


@app.get("/api/search", dependencies=[Depends(require_auth)])
def search(league: str, q: str, response: Response, source: str | None = None):
    if source == "sleeper" or not myweek.known_league(league):     # H1: any league - Sleeper's directory (research.py)
        return _research(research.search_on_demand(league, q), league, response)                 # ---- IM-3
    return _json(player.search(league, q), response)


# ---- JA-3 (Wave J-A): the route a pooled connection is taken for (db.route: a slow wait's log line names it). The path
# with every segment that carries a digit as `*` — a closed shape, never a player id or a league in the log.
import re as _re_ja3  # noqa: E402


@app.middleware("http")
async def _route_for_pool(request: Request, call_next):
    token = db.route.set("/".join("*" if _re_ja3.search(r"\d", seg) else seg for seg in request.url.path.split("/"))[:60])
    try:
        return await call_next(request)
    finally:
        db.route.reset(token)
# ---- end JA-3


@app.get("/api/status", dependencies=[Depends(require_auth)])
def status(request: Request, response: Response):
    """Everyone: the freshness line, the warnings, the injury feed's stamp, the nightly's age, the warm-up's progress (what
    the screens and scripts/post_deploy_check.py read). An operator (operators.py): the server's own numbers too."""
    operator = operators.is_operator(request)
    out = myweek.status()
    # ---- I0-A: the availability overlay's stamp; the stale-injury warning goes when ESPN was read within the hour
    try:
        av = availability.info()
        out["availability"] = av if operator else {k: av.get(k) for k in PUBLIC_AVAILABILITY if k in av}
        if availability.fresh():
            out["warning"] = None
    except Exception as exc:  # noqa: BLE001 - a status line, never a failure
        out["availability"] = {"enabled": availability.enabled(), **({"error": exc.__class__.__name__} if operator else {})}
    # ---- end I0-A
    out["nightly"] = _status_nightly()      # ---- IH-1: {as_of, age_hours, stale, limit_hours, words}
    out["warm"] = _warm.status()           # ---- JB-3: the warm-up after a publication (enabled, running, the last pass)
    if operator:
        _status_operations(out)
        return JSONResponse(clean(out), headers={"Cache-Control": "no-store"})
    return _json(out, response)


PUBLIC_AVAILABILITY = ("enabled", "checked_at", "source_ages", "n_out", "n_questionable")


def _status_operations(out: dict) -> None:
    """The server's own numbers, added to ``out``: counts, ages, sizes and class names; never a league's id or an
    exception's text."""
    try:                                    # ---- N1: the news line's feed (calls, failures, cached athletes)
        out["news"] = news.info()
    except Exception as exc:  # noqa: BLE001 - a status line, never a failure
        out["news"] = {"enabled": news.enabled(), "error": exc.__class__.__name__}
    try:                                    # ---- IG-2: the event store (rows, the newest, this process's writer)
        from . import events as _events
        out["events"] = _events.info()
    except Exception as exc:  # noqa: BLE001 - a status line, never a failure
        out["events"] = {"enabled": False, "error": exc.__class__.__name__}
    out["sleeper"] = A.sleeper().stats()
    out["board_source"] = A.board_source()
    out["pool"] = db.pool_status()          # ---- JA-3: size, in use, waiting, the longest wait since the process started
    out["slots"] = ratelimit.slots().status()   # ---- JA-6: the CPU-slot limiter beside the pool (a 503 "busy" is its)
    try:                                    # QA: the setting is "auto"; say which board the current week really uses
        season = int(ui.current_season())
        week = cards.decision_week(season)
        out["board_source_in_use"] = None if week is None else A.load_board(query, season, week).source
    except Exception as exc:  # noqa: BLE001 - a status line, never a failure
        out["board_source_in_use"] = f"unknown ({exc.__class__.__name__})"
    out["memory"] = memory_status()          # ---- INF-2: the server's RSS and the caches' budget, region by region
    out["odds_grades"] = _status_odds_grades()   # ---- IL-3: the latest grade of the week's odds and the ranges
    out["ratelimit"] = {**ratelimit.limiter().info(), "cpu": ratelimit.slots().info(),   # ---- IM-3 fix
                        "usage": ratelimit.usage_ceiling().info()}   # ---- IM-3: the buckets, clients held, refusals, how clients were keyed
    out["gate"] = auth.gate()                       # ---- IM-3: open | password


# ---- IL-3 (Wave I-L): the week's win probability and the ranges, graded nightly on the decision record
# (league_lab.odds_grade, `league-lab grade-odds` writes analytics.odds_grades). Read only: the newest season-to-date
# pooled rows, {season, through_week, brier, coverage_50, coverage_80, graded_at}; None when no row (or no table).
def _status_odds_grades() -> dict | None:
    from league_lab import odds_grade as _og
    try:
        return _og.status(query)
    except Exception:  # noqa: BLE001 - a status line, never a failure
        return None
# ---- end IL-3


def memory_status() -> dict:
    """INF-2 (Wave I-J, the memory diet): {rss_mb, cache_mb, budget_mb, regions: {name: MB}, entries, evictions, trims,
    malloc_arena_max, outside_mb} — the process's resident memory (what Render meters against the plan's 512 MB) next to what the
    in-process caches hold in ``league_lab.memo``'s one budget (``LEAGUE_LAB_CACHE_MB``)."""
    import os
    try:
        out = {"rss_mb": memo.rss_mb(), **memo.BUDGET.report(), **memo.relief(),
               "malloc_arena_max": os.environ.get("MALLOC_ARENA_MAX")}
    except Exception as exc:  # noqa: BLE001 - a status line, never a failure
        return {"error": exc.__class__.__name__}
    # outside the budget: the platform clients' own caches (Sleeper's player directory for the day, MFL's payloads)
    try:
        router = A.sleeper()
        mfl = getattr(getattr(router, "_mfl", None), "client", None) or getattr(router, "_mfl_client", None)
        out["outside_mb"] = {name: round(memo.sizeof(c._cache) / 1048576, 1)
                             for name, c in (("sleeper", getattr(router, "sleeper", None)), ("mfl", mfl))
                             if isinstance(getattr(c, "_cache", None), dict)}
    except Exception:  # noqa: BLE001
        out["outside_mb"] = {}
    try:                                    # ---- IL-4: Sleeper's player directory as kept (trimmed at the load)
        sl = getattr(A.sleeper(), "sleeper", None)
        out["directory"] = sl.directory_info() if sl is not None and hasattr(sl, "directory_info") else None
    except Exception:  # noqa: BLE001 - a status line, never a failure
        out["directory"] = None
    return out


# ---- G1 research (plan G1, Wave G: league_lab_api/research.py; README § Research (G1)) ---------------------------
@app.exception_handler(research.BadRequest)
async def _bad_request(_req: Request, exc: research.BadRequest):
    return JSONResponse({"error": str(exc), "detail": str(exc)}, status_code=400, headers={"Cache-Control": "no-store"})


@app.get("/api/trends", dependencies=[Depends(require_auth)])
def trends(league: str, response: Response, position: str = "ALL", limit: int = 50, view: str = "all",
           season: int | None = None, who: str = "all", team: int | None = None, min_games: int = 1,
           sort: str | None = None, dir: str | None = None, metrics: str = "moved", source: str | None = None):
    return _research(research.trends(league, position=position, limit=limit, view=view, season=season, who=who, team=team,
                                     min_games=min_games, sort=sort, dir=dir, metrics=metrics, source=source),
                     league, response)                                                            # ---- IM-3


@app.get("/api/matchups/defense", dependencies=[Depends(require_auth)])
def matchups_defense(league: str, response: Response, position: str = "ALL", source: str | None = None, team: int | None = None,
                     window: str | None = None, weeks: str | None = None, vs: str | None = None):   # ---- JA-2: the weeks
    if window is None and weeks is None and vs is None:
        return _research(research.matchups_defense(league, position=position, source=source, team=team), league, response)
    return _research(research.matchups_defense_weeks(league, position=position, window=window, weeks=weeks, vs=vs,
                                                     source=source, team=team), league, response)   # ---- end JA-2


@app.get("/api/matchups/cb", dependencies=[Depends(require_auth)])
def matchups_cb(league: str, response: Response, team: int | None = None, limit: int = 50, source: str | None = None):
    return _research(research.matchups_cb(league, team=team, limit=limit, source=source), league, response)


@app.get("/api/players", dependencies=[Depends(require_auth)])
def players(league: str, response: Response, season: int | None = None, position: str = "ALL", sort: str | None = None,
            dir: str | None = None, limit: int = 50, offset: int = 0, q: str | None = None, season_type: str = "REG",
            min_games: int = 1, source: str | None = None, window: str | None = None, basis: str | None = None,
            weeks: str | None = None, who: str | None = None, team: int | None = None, nfl: str | None = None,
            situation: str | None = None, vs: str | None = None,
            by: str | None = None):  # ---- II-3; IX-3: situation = all | trailing | close | leading; JA-1: vs, by
    vsort = refleague.is_reference(league) and window is not None and sort == refleague.VALUE_COLUMN      # ---- IN-2
    out = research.players(league, season=season, position=position, sort=None if vsort else sort, dir=dir,
                           limit=1000 if vsort else limit, offset=0 if vsort else offset, q=q, season_type=season_type,
                           min_games=min_games, source=source, window=window, basis=basis, weeks=weeks, who=who,
                           team=team, nfl=nfl, situation=situation, vs=vs, by=by)   # ---- JA-1: vs, by
    if refleague.is_reference(league) and window is not None:                # ---- IN-2: the value column, browsing
        out = refleague.stats_values(out, league, sort, dir, (offset, limit) if vsort else None)   # ---- end IN-2
    out = _situation_only(out)                                                                    # ---- IX-3
    return _research(out, league, response)                                                       # ---- IM-3


# ---- IX-3 (Wave I-X): under a game situation the value column (a forecast, not split by situation) is unknown too
def _situation_only(out: dict) -> dict:
    if isinstance(out, dict) and out.get("situation"):
        for p in out.get("players") or []:
            if "ros_value" in p:
                p["ros_value"] = None
    return out
# ---- end IX-3


# ---- IM-1 (Wave I-M): the Stats table as a CSV — /api/players?window=…'s parameters + the columns (cols= | preset= +
# view=key|full) and per_game=1; every row of the selection (limit up to 1000), a header row of labels, streamed
@app.get("/api/players.csv", dependencies=[Depends(require_auth)])
def players_csv(league: str, season: int | None = None, position: str = "ALL", sort: str | None = None,
                dir: str | None = None, limit: int = 1000, offset: int = 0, q: str | None = None, season_type: str = "REG",
                min_games: int = 1, source: str | None = None, window: str = "season", basis: str | None = None,
                weeks: str | None = None, who: str | None = None, team: int | None = None, nfl: str | None = None,
                preset: str | None = None, cols: str | None = None, view: str | None = None, per_game: int = 0,
                situation: str | None = None, vs: str | None = None):                             # ---- IX-3; JA-1
    from fastapi.responses import StreamingResponse

    from . import stats as stats_mod
    vsort = refleague.is_reference(league) and sort == refleague.VALUE_COLUMN                        # ---- IN-2
    d = research.players(league, season=season, position=position, sort=None if vsort else sort, dir=dir,
                         limit=1000 if vsort else limit, offset=0 if vsort else offset, q=q, season_type=season_type,
                         min_games=min_games, source=source, window=window, basis=basis, weeks=weeks, who=who,
                         team=team, nfl=nfl, situation=situation, vs=vs)                     # ---- IX-3; JA-1: vs
    if refleague.is_reference(league):                                       # ---- IN-2: the value column, no owner
        d = refleague.public(refleague.stats_values(d, league, sort, dir, (offset, limit) if vsort else None))   # ---- end IN-2
    d = _situation_only(d)                                                                        # ---- IX-3
    try:
        columns = stats_mod.csv_columns(d, preset=preset, cols=cols, view=view)
    except ValueError as exc:
        raise research.BadRequest(str(exc)) from exc
    return StreamingResponse(stats_mod.csv_lines(d, columns, per_game=bool(per_game)), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{stats_mod.csv_filename(d)}"',
                                      "Cache-Control": "no-store"})
# ---- end IM-1


@app.get("/api/receivers", dependencies=[Depends(require_auth)])
def receivers(league: str, response: Response, season: int | None = None, limit: int = 50, season_type: str = "REG",
              weeks: str | None = None, players: str | None = None, context: str = "half", source: str | None = None):
    return _research(research.receivers(league, season=season, limit=limit, season_type=season_type, weeks=weeks,
                                        players=players, context_type=context, source=source), league, response)


# ---- JA-2 (Wave J-A): Compare's rows over the weeks chosen with the slider (window, weeks, vs); the forecasts stay on
# /api/compare, which takes no weeks
@app.get("/api/compare/weeks", dependencies=[Depends(require_auth)])
def compare_weeks(league: str, a: str, b: str, response: Response, window: str | None = None, weeks: str | None = None,
                  vs: str | None = None, source: str | None = None):
    return _research(research.compare_weeks(league, a, b, window=window, weeks=weeks, vs=vs, source=source), league,
                     response)
# ---- end JA-2


@app.get("/api/compare", dependencies=[Depends(require_auth)])
def compare(league: str, a: str, b: str, response: Response, source: str | None = None):
    out = research.compare(league, a, b, source=source)
    if refleague.is_reference(league):                         # ---- IN-2: each side's value without a league
        out = refleague.compare_values(out, league)            # ---- end IN-2
    return _research(out, league, response)


@app.get("/api/player/{gsis}/games", dependencies=[Depends(require_auth)])
def player_games(gsis: str, league: str, response: Response, season: int | None = None, season_type: str = "ALL",
                 source: str | None = None):
    return _research(research.player_games(league, gsis, season=season, season_type=season_type, source=source),
                     league, response)
# ---- end G1 research

# ---- G2 decisions (Wave G): waivers, trades, the Team Hub, the league - a house league from the marts, any other on demand
#   /api/waivers?league=&team=&position=&limit=&offset=   the claims that improve a lineup + the priced free agents
#   POST /api/trades/evaluate {league, team, partner, give, get}   both rosters before / after, fit, market, verdict
#   /api/trades/partners?league=&team=&want=              the partner finder (the best trade both lineups gain from)
#   /api/team?league=&team=                               Team Hub: roster value, ranks, slot strength, the horizon
#   /api/league?league=&team=&limit=&offset=              standings, all-play and luck, transactions
from . import decisions  # noqa: E402 - the block stays self-contained (G1 / G2 append to this file in parallel)


class TradeBody(BaseModel):
    league: str
    team: int
    partner: int | None = None
    give: list[str] = []
    get: list[str] = []
    window: str | None = None          # ---- IA-2: week | next4 (default) | ros | playoffs


@app.exception_handler(decisions.BadRequest)
async def _bad_request(_req: Request, exc: decisions.BadRequest):
    extra = {"unavailable": exc.items} if isinstance(exc, decisions.Unavailable) else {}      # ---- IE-0
    return JSONResponse({"error": str(exc), "detail": str(exc), **extra}, status_code=400, headers={"Cache-Control": "no-store"})


@app.get("/api/waivers", dependencies=[Depends(require_auth), Depends(needs_league)])
def waivers(league: str, response: Response, team: int | None = None, position: str | None = None, limit: int = 50,
            offset: int = 0, source: str | None = None):
    from . import league_gate as LG  # ---- IS-2 item 3: provenance + the starter caveats (data)
    return _json(LG.with_waivers(decisions.waivers(league, team, position, limit, offset, source=source)), response)


@app.post("/api/trades/evaluate", dependencies=[Depends(require_auth)])
def trades_evaluate(body: TradeBody, response: Response, source: str | None = None):
    if refleague.is_reference(body.league):                                                      # ---- IM-3
        raise refleague.NeedsLeague()
    provider_gate(body.league)                                                                   # ---- IK-3
    out = db.one_publication(decisions.evaluate, body.league, body.team, body.partner, body.give, body.get,  # IT-4
                             source=source, window=body.window)
    out = provenance.with_trade(out)                          # ---- IR-4: provenance + the starter caveats (data)
    out = provenance.rule_trade(out)                          # ---- PO (Wave I-R): the caveat rule applied to the one decision
    # ---- IZ-4: section 5's news line per player (the feed's newest item about him; nothing reads it)
    from . import decision_news
    out = decision_news.with_trade(out)
    # ---- end IZ-4
    out = decision_news.with_trade_roles(out)                 # ---- JA-4: section 5's role note per player (the card's)
    # ---- DY-4 (Iteration 39): the dynasty market's price of each side, beside the verdict, never in it
    try:
        out["dynasty"] = dynasty_mod.trade_block(body.league, list(body.give), list(body.get))
    except Exception:  # noqa: BLE001 - the verdict stands without the market's long-run price
        out["dynasty"] = None
    response.headers["Cache-Control"] = "no-store"
    return JSONResponse(clean(out), headers={"Cache-Control": "no-store"})


@app.get("/api/trades/partners", dependencies=[Depends(require_auth), Depends(needs_league)])
def trades_partners(league: str, team: int, response: Response, want: str | None = None, source: str | None = None,
                    window: str | None = None):
    return _json(decisions.partners(league, team, want, source=source, window=window), response)


# ---- IA-2 (Wave I-A): buy low / sell high moved from /api/waivers to the Trades screen
#   /api/trades/lists?league=&team=&position=               buy low (other rosters), sell high (yours), the best per position
@app.get("/api/trades/lists", dependencies=[Depends(require_auth), Depends(needs_league)])
def trades_lists(league: str, team: int, response: Response, position: str | None = None, source: str | None = None):
    return _json(decisions.trade_lists(league, team, position, source=source), response)
# ---- end IA-2


@app.get("/api/team", dependencies=[Depends(require_auth), Depends(needs_league)])
def team_hub(league: str, team: int, response: Response, source: str | None = None):
    return _json(decisions.team(league, team, source=source), response)


@app.get("/api/league", dependencies=[Depends(require_auth), Depends(needs_league)])
def league_page(league: str, response: Response, team: int | None = None, limit: int = 50, offset: int = 0,
                source: str | None = None):
    return _json(decisions.league(league, team, limit, offset, source=source), response)


# ---- H1 (Wave H): "About the numbers" - the model, what it leans on most, its grades (league_lab_api/about.py)
#   /api/about?league=          importance (mart_projection_importance) + grades (mart_projection_drift / _backtest)
from . import about as about_mod  # noqa: E402 - the block stays self-contained (Wave H devs append in parallel)


@app.get("/api/about", dependencies=[Depends(require_auth)])
def about(league: str, response: Response, source: str | None = None):
    return _research(about_mod.about(league, source=source), league, response)                    # ---- IM-3
# ---- end H1

# ---- IC-1 (Wave I-C): the scoring check — our points against the league's own for a scored week
#   /api/league/scoring-check?league=&week=     league_lab.scoring_audit.check (default: the last complete week)
SCORING_CHECK_TTL_S = 24 * 3600.0        # a scored week does not change; the stat corrections land overnight
_scoring_checks = memo.region("scoring_checks", ttl=SCORING_CHECK_TTL_S)   # INF-2: in the memory budget (was 200 entries)


@app.get("/api/league/scoring-check", dependencies=[Depends(require_auth), Depends(needs_league)])
def scoring_check(league: str, response: Response, week: int | None = None):
    from league_lab import scoring_audit
    key = (str(league), week)
    hit = _scoring_checks.get(key)
    if hit is not None:
        return _json(hit, response)
    try:
        lid = A.check_id(league)
        lg = A.sleeper().league(lid)
    except A.LeagueNotFound as exc:
        raise NotFound(str(exc)) from exc
    except A.SleeperUnavailable as exc:
        raise ondemand.SleeperDown(str(exc)) from exc
    router = A.sleeper()
    mfl = router.mfl.client if str(lid).startswith("mfl:") else None
    try:
        out = scoring_audit.check(query, lg, week, client=router, mfl_client=mfl)
    except A.SleeperUnavailable as exc:
        raise ondemand.SleeperDown(str(exc)) from exc
    out["name"] = lg.get("name")
    _scoring_checks.put(key, out)
    return _json(out, response)
# ---- end IC-1

# ---- U-1 (Wave I-F): usage tracking (league_lab_api/usage.py; docs/HOSTING.md § "Usage")
#   POST /api/usage {screen, league, roster_id}   one row in usage.events per screen view; always 204. The server adds
#                                                 the time, the platform, the version and the day's session cookie.
#   GET  /api/usage/summary?days=7                views per screen per day, leagues and sessions per day (an operator's)
from . import usage as usage_mod  # noqa: E402 - the block stays self-contained


@app.post("/api/usage", status_code=204, dependencies=[Depends(require_auth)], include_in_schema=False)
async def usage_count(request: Request):
    resp = Response(status_code=204, headers={"Cache-Control": "no-store"})
    if not usage_mod.enabled():
        return resp
    body = await request.body()
    session = usage_mod.session_from(request.cookies.get(usage_mod.COOKIE))
    if session is None:
        session = usage_mod.new_session()
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        resp.set_cookie(usage_mod.COOKIE, session, max_age=usage_mod.seconds_left_today(), httponly=True,
                        samesite="lax", secure=secure, path="/api/usage")
    # ---- IM-3 fix: a fresh cookie per request no longer buys rows — an hourly ceiling in all and per visitor
    # (ratelimit.usage_ceiling, keyed by ratelimit.client_group); a refused count is as silent as an accepted one
    if usage_mod.allow(session) and ratelimit.usage_ceiling().allow(ratelimit.client_group(request.scope)):
        usage_mod.submit(usage_mod.event(usage_mod.parse(body), version=_version(), session=session))   # its own thread
    return resp


@app.get("/api/usage/summary", dependencies=[Depends(require_auth), Depends(operators.required)])
def usage_summary(response: Response, days: int = 7):
    response.headers["Cache-Control"] = "no-store"
    return JSONResponse(clean(usage_mod.summary(days)), headers={"Cache-Control": "no-store"})
# ---- end U-1

# ---- IG-2 (Wave I-G): the event store (league_lab_api/events.py; docs/HOSTING.md § "Events")
#   GET /api/events?league=&team=&hours=72   this roster's players' stored events of the last `hours` (1–720), newest
#                                            first, live and superseded (`live` says which): an operator's QA of the store
from . import events as events_mod  # noqa: E402 - the block stays self-contained


@app.get("/api/events", dependencies=[Depends(require_auth), Depends(needs_league), Depends(operators.required)])
def events_list(league: str, team: int, response: Response, hours: int = 72):
    hours = max(1, min(int(hours), 720))
    out: dict = {"league": league, "team": int(team), "hours": hours, "enabled": events_mod.enabled(), "players": 0,
                 "events": []}
    ctx = availability.roster_context(league, int(team))
    if ctx is None:
        return JSONResponse(clean(out), headers={"Cache-Control": "no-store"})
    rows = ctx.rows[ctx.rows["role"].isin(["starter", "bench", "unplayable"]) & ctx.rows["gsis_id"].map(
        lambda g: isinstance(g, str) and bool(g))]
    names = dict(zip(rows["gsis_id"], rows["player_name"], strict=False))
    out["players"] = len(names)
    evs = events_mod.recent(list(names), hours=hours, live_only=False)
    out["events"] = [{**{k: v for k, v in e.items() if k != "fingerprint"}, "player_name": names.get(e["gsis_id"])}
                     for e in evs]
    out["live"] = sum(1 for e in evs if e["live"])
    return JSONResponse(clean(out), headers={"Cache-Control": "no-store"})
# ---- end IG-2

# ---- IH-3 (Wave I-H): the League screen's odds for this week's games (myweek.week_odds; information, never a pick),
#   /api/league/week-odds?league=      asked by the screen after it shows (on demand: one solve per roster, 1-3 s cold)


@app.get("/api/league/week-odds", dependencies=[Depends(require_auth), Depends(needs_league)])
def league_week_odds(league: str, response: Response, source: str | None = None):
    return _json(myweek.week_odds(league, house=False if source == "sleeper" else None), response)
# ---- end IH-3


# ---- IK-1 (Wave I-K): a private ESPN league read with the manager's own cookies — off unless LEAGUE_LAB_ESPN_PRIVATE=on
# (espn_connect: POST /api/espn/connect | disconnect, GET /api/espn/status; the middleware puts this request's ll_espn
# cookie in espn_client.AUTH for this request only; nothing is stored or logged)
from . import espn_connect  # noqa: E402

app.middleware("http")(espn_connect.auth_middleware)
app.include_router(espn_connect.router, dependencies=[Depends(require_auth)])
# ---- end IK-1

# ---- IK-2 (Wave I-K): Connect with Yahoo — /api/yahoo/* (connect, callback, disconnect, status, leagues) and the
# ll_yahoo session middleware; the routes go ahead of the /api catch-all whatever the line's place
from . import yahoo_connect  # noqa: E402 - the block stays self-contained

yahoo_connect.install(app)
# ---- end IK-2

# ---- IK-4 (Wave I-K): accounts, phase 1 (league_lab_api/accounts.py; docs/ACCOUNTS.md § "Built, phase 1")
#   GET  /api/account/status                {enabled, reason, signed_in, email, mailer}: the web shows sign-in when enabled
#   POST /api/account/login {email}         a single-use sign-in link by email (Resend); the same answer for any address
#   POST /api/account/verify {token}        the link's token (from the page's URL fragment) -> the ll_session cookie
#   POST /api/account/logout {everywhere}   this session, or every session of the account
#   GET  /api/account/me                    the saved leagues, the default, preferences, the watchlist
#   PUT  /api/account/leagues, DELETE /api/account/leagues/{league}, PUT /api/account/default
#   PUT / DELETE /api/account/preferences, PUT / DELETE /api/account/watchlist, DELETE /api/account
# Behind the beta password like every route (the gate stays in front). LEAGUE_LAB_ACCOUNTS=off|auto|on.
from . import accounts as accounts_mod  # noqa: E402 - the block stays self-contained


@app.exception_handler(accounts_mod.AccountError)
async def _account_error(_req: Request, exc: accounts_mod.AccountError):
    return accounts_mod.error_response(exc)


app.include_router(accounts_mod.router, dependencies=[Depends(require_auth)])
# ---- end IK-4

# ---- IL-5 (Wave I-L): accounts phase 2 — GET /api/account/watchlist?league=&team= (the watchlist screen: each saved
# player as the drawer's card has him in that league; league_lab_api/watchlist.py). The connections (Yahoo / ESPN rows
# under an account) ride on the routes above and IK-1's / IK-2's (league_lab_api/connections.py).
from . import watchlist as watchlist_mod  # noqa: E402 - the block stays self-contained

app.include_router(watchlist_mod.router, dependencies=[Depends(require_auth)])
# ---- end IL-5


# ---- IM-5 (Wave I-M): DFS — GET /api/dfs/projections, POST /api/dfs/slate, POST /api/dfs/lineups (league_lab_api/dfs.py)
from . import dfs as dfs_mod  # noqa: E402 - the block stays self-contained

app.include_router(dfs_mod.router, dependencies=[Depends(require_auth)])
# ---- end IM-5

# ---- IN-3 (Wave I-N): matchups for everyone — GET /api/matchups/board (league_lab_api/matchup_board.py; research bucket)
from . import matchup_board as matchup_board_mod  # noqa: E402 - the block stays self-contained

app.include_router(matchup_board_mod.router, dependencies=[Depends(require_auth)])
# ---- RB-W: running back matchups to watch — GET /api/matchups/rb/story (league_lab_api/rb_matchups.py; research bucket)
from . import rb_matchups as rb_matchups_mod  # noqa: E402 - the block stays self-contained

app.include_router(rb_matchups_mod.router, dependencies=[Depends(require_auth)])
# ---- TR-1: In the Trenches — GET /api/matchups/trenches, /mine, /{game_id} (league_lab_api/trenches.py; docs/TRENCHES.md)
from . import trenches as trenches_mod  # noqa: E402 - the block stays self-contained

app.include_router(trenches_mod.router, dependencies=[Depends(require_auth)])
# ---- end TR-1
# ---- MX-3: the play evidence — GET /api/matchups/evidence/trenches/{game_id}, /coverage (league_lab_api/play_evidence.py; docs/PLAY_EVIDENCE.md)
from . import play_evidence as play_evidence_mod  # noqa: E402 - the block stays self-contained

app.include_router(play_evidence_mod.router, dependencies=[Depends(require_auth)])
# ---- end MX-3
# ---- end IN-3


# ---- IN-2 (Wave I-N): the trade calculator without a league — GET /api/trade-calc/free (league_lab_api/freetrade.py)
from . import freetrade as freetrade_mod  # noqa: E402 - the block stays self-contained

app.include_router(freetrade_mod.router, dependencies=[Depends(require_auth)])
# ---- end IN-2


# ---- IN-1 (Wave I-N): the blog — GET /api/blog, /api/blog/{slug}, /blog/rss.xml, /blog/img/{name}, /sitemap.xml
# (league_lab_api/blog.py; docs/BLOG.md). Registered ahead of the web app's catch-all below.
from . import blog as blog_mod  # noqa: E402 - the block stays self-contained

app.include_router(blog_mod.router, dependencies=[Depends(require_auth)])
app.include_router(blog_mod.pages)          # the feed, the pictures, the sitemap: public like the web app's files
# ---- end IN-1


# ---- IN-6 (Wave I-N): the League screen's power rankings and the rest of the season (league_lab_api/outlook.py)
from . import outlook as outlook_mod  # noqa: E402 - the block stays self-contained

app.include_router(outlook_mod.router, dependencies=[Depends(require_auth), Depends(needs_league)])
# ---- end IN-6

# ---- DY-1 (Iteration 39): draft intelligence — the league's draft history and each manager's tendencies, from Sleeper
# on demand (league_lab_api/draft_intel.py; the rules in league_lab.draft_intel)
from . import draft_intel as draft_intel_mod  # noqa: E402 - the block stays self-contained

app.include_router(draft_intel_mod.router, dependencies=[Depends(require_auth), Depends(needs_league)])
# ---- PR 3 (ISAF Mobile Navigation): a dynasty team's draft picks — held, acquired and traded away (team_picks.py)
from . import team_picks as team_picks_mod  # noqa: E402 - the block stays self-contained

app.include_router(team_picks_mod.router, dependencies=[Depends(require_auth), Depends(needs_league)])
# ---- DY-3 (Iteration 39): dynasty values (a reference key answers too: the list in its shape, no owners)
from . import dynasty as dynasty_mod  # noqa: E402

app.include_router(dynasty_mod.router, dependencies=[Depends(require_auth)])
from . import rookies as rookies_mod  # noqa: E402 - DY-5 (Iteration 39): the dynasty rookie board (any league key)

app.include_router(rookies_mod.router, dependencies=[Depends(require_auth)])
from . import prospects as prospects_mod  # noqa: E402 - DY-7 (Iteration 39): our prospect board (no league)

app.include_router(prospects_mod.router, dependencies=[Depends(require_auth)])
from . import film_api as film_api_mod  # noqa: E402 - DY-8b: the Film Room (/api/film, /api/player/{gsis}/film)

app.include_router(film_api_mod.router, dependencies=[Depends(require_auth)])
from . import film_groups as film_groups_mod  # noqa: E402 - round 3: the grouped Film Room (/api/film/groups)
from . import film_line as film_line_mod  # noqa: E402 - round 3: the box score (/api/player/{gsis}/film/line)

app.include_router(film_groups_mod.router, dependencies=[Depends(require_auth)])
app.include_router(film_line_mod.router, dependencies=[Depends(require_auth)])
from . import college_log as college_log_mod  # noqa: E402 - DY-11: the prospect game log and the College Film Room

app.include_router(college_log_mod.router, dependencies=[Depends(require_auth)])
from . import recap as recap_mod  # noqa: E402 - DY-2 (Iteration 39): the season recap, on demand from Sleeper

app.include_router(recap_mod.router, dependencies=[Depends(require_auth), Depends(needs_league)])
from . import my_season as my_season_mod  # noqa: E402 - MS-1: My Season (/api/recap/mine, POST /api/recap/replay)

app.include_router(my_season_mod.router, dependencies=[Depends(require_auth)])
# ---- end DY-1


# ---- IO-1 (Wave I-O): the context record — GET /api/context/record (league_lab_api/context_record.py; read bucket)
from . import context_record as context_record_mod  # noqa: E402 - the block stays self-contained

app.include_router(context_record_mod.router, dependencies=[Depends(require_auth)])
# ---- end IO-1


# ---- IP-2 (Wave I-P): rankings for everyone — GET /api/rankings, GET /api/rankings/start (rankings_api.py; research)
from . import rankings_api as rankings_mod  # noqa: E402 - the block stays self-contained

app.include_router(rankings_mod.router, dependencies=[Depends(require_auth)])
rankings_mod.install_pages(blog_mod)        # /rankings in the sitemap and the shell's fixed previews
# ---- end IP-2


# ---- IP-4 (Wave I-P): the player card's ratings and past projections — GET /api/player/{gsis}/ratings,
# /api/player/{gsis}/projections (league_lab_api/ratings.py; research bucket: the /api/player/ prefix)
from . import ratings as ratings_mod  # noqa: E402 - the block stays self-contained

app.include_router(ratings_mod.router, dependencies=[Depends(require_auth)])
# ---- end IP-4


# ---- the backfield split on a running back's card — GET /api/player/{gsis}/backfield (backfield.py; no league in it;
# the read bucket, like the ratings)
from . import backfield as backfield_mod  # noqa: E402 - the block stays self-contained

app.include_router(backfield_mod.router, dependencies=[Depends(require_auth)])
# ---- end backfield


# ---- IR-3 (Wave I-R): readiness apart from liveness — GET /api/ready (league_lab_api/ready.py; the read bucket, no
# password like /api/health: 200 only when the published numbers can be served, else 503 with the reason in words)
from . import ready as ready_mod  # noqa: E402 - the block stays self-contained

app.include_router(ready_mod.router)
# ---- end IR-3
# ---- JA-4 (Wave J-A): the claim players' news lines, asked by Waivers after its claims show (decision_news.py)
from . import decision_news as decision_news_mod  # noqa: E402 - the block stays self-contained

app.include_router(decision_news_mod.router, dependencies=[Depends(require_auth)])
# ---- end JA-4


# ---- IM-3 (Wave I-M): the public site's doors. The rate limiter (ratelimit.py) inside the Guard (security.py: cross-site
# writes, body sizes, the response headers on every answer, a 429 included); both outermost, ahead of the routes.
#   GET /api/ratelimit   how this request was keyed ({keyed_by, test_address_used, bucket_tag}; never the address)
@app.get("/api/ratelimit", include_in_schema=False)
def ratelimit_probe(request: Request) -> JSONResponse:
    return JSONResponse(ratelimit.probe(request.scope), headers={"Cache-Control": "no-store"})


app.add_middleware(ratelimit.RateLimit)
app.add_middleware(security.Guard)
app.add_middleware(security.Head)
# ---- end IM-3


# ---------------------------------------------------------------- the web app
ASSET_CACHE = "public, max-age=31536000, immutable"     # vite's hashed file names
SHELL_CACHE = "no-cache"                                # index.html, sw.js, manifest: revalidate every load
PICTURE_CACHE = "public, max-age=86400"                 # /icons/*, /og.png: names without a hash, a day
ROOT_ICONS = {"favicon.ico": "icons/favicon-64.png", "apple-touch-icon.png": "icons/apple-touch-icon.png",
              "apple-touch-icon-precomposed.png": "icons/apple-touch-icon.png"}


# ---- SEO-1: the public discovery layer (league_lab_api/public; docs/SEO.md): robots.txt, llms.txt, the IndexNow key
# file, /api/public/page and /api/public/status — ahead of the /api catch-all and the web app's catch-all below
from . import public as _public_pkg  # noqa: E402,F401 - the block stays self-contained
from .public import articles as public_articles  # noqa: E402
from .public import routes as public_routes  # noqa: E402
from .public import spa  # noqa: E402

app.include_router(public_routes.router)
public_routes.install(app)
# ---- end SEO-1


@app.api_route("/api/{rest:path}", methods=["GET", "POST"], include_in_schema=False)
def api_404(rest: str):
    raise HTTPException(status_code=404, detail=f"no endpoint /api/{rest}")


@app.get("/{path:path}", include_in_schema=False)
def web(path: str, request: Request):  # ---- IO-2: the request (a League link's ?league=)
    dist = web_dist().resolve()
    index = dist / "index.html"
    if not index.exists():
        return PlainTextResponse("The web app is not built: cd web && npm ci && npm run build", status_code=404)
    if path:
        f = (dist / path).resolve()
        if f.is_file() and dist in f.parents:
            cache = ASSET_CACHE if Path(path).parts[0] == "assets" else \
                PICTURE_CACHE if Path(path).parts[0] == "icons" or path == "og.png" else SHELL_CACHE
            return FileResponse(f, headers={"Cache-Control": cache})
        if path in ROOT_ICONS and (dist / ROOT_ICONS[path]).is_file():       # where a browser looks without being told
            return FileResponse(dist / ROOT_ICONS[path], headers={"Cache-Control": PICTURE_CACHE})
        if Path(path).suffix and Path(path).parts[0] in ("assets", "icons"):
            raise HTTPException(status_code=404)
        if path.startswith("blog/img/"):            # ---- IN-1: a picture the blog's route did not serve is missing
            raise HTTPException(status_code=404)
    # ---- SEO-1: a public page (dynasty, prospects, NFL players, research) is rendered into the shell — its head and
    # its content, before any JavaScript (public/routes.respond); a family's path with nothing there is a 404
    shaped_public = public_routes.respond(index, path, request.query_params, request.headers.get("host"),
                                          request.headers.get("user-agent"))
    if shaped_public is not None:
        return HTMLResponse(shaped_public[0], status_code=shaped_public[1], headers=shaped_public[2])
    # ---- end SEO-1
    # ---- IO-2 (Wave I-O): a League link (/league?league=<key>) previews the league's power rankings — from what is
    # cached or stored only (outlook.shell; a private league, nothing kept → the default card below)
    if path.strip("/") == "league" and request.query_params.get("league"):
        shaped_league = outlook_mod.shell(index, request.query_params.get("league"))
        if shaped_league is not None:
            from . import player_share  # ---- IP-5: noindex
            return HTMLResponse(player_share.noindex(shaped_league), headers={"Cache-Control": SHELL_CACHE,
                                                                              "X-Robots-Tag": "noindex"})
    # ---- end IO-2
    # ---- IP-5 (Wave I-P): a player's page shares as his card (player_share: from what this process holds, never a
    # query); a page with a league in its query string is not for search engines (noindex)
    from . import player_share
    league_q = bool(request.query_params.get("league"))
    robots = {"X-Robots-Tag": "noindex"} if league_q else {}
    shaped_player = player_share.shell(index, path, league_q)
    if shaped_player is not None:
        return HTMLResponse(shaped_player, headers={"Cache-Control": SHELL_CACHE, **robots})
    # ---- end IP-5
    # ---- IP-2 (Wave I-P): /rankings previews per position and view (a closed set: rankings_api.preview)
    if path.strip("/") == "rankings":
        shaped_rankings = rankings_mod.shell(index, request.query_params)
        if shaped_rankings is not None:
            if not league_q:
                shaped_rankings = public_articles.inject_rankings(shaped_rankings, request.query_params)
            return HTMLResponse(player_share.noindex(shaped_rankings) if league_q else shaped_rankings,
                                headers={"Cache-Control": SHELL_CACHE, **robots})      # PO (I-P merge): IP-5's robots
    # ---- end IP-2
    # ---- IN-1 (Wave I-N): the link preview for this path (title, description, canonical, Open Graph, Twitter) in the
    # shell's head — a shared post or tool unfurls in iMessage / X / Reddit / Discord; an unknown post answers 404
    shaped = None if spa.private(path) else blog_mod.shell(index, path)       # the editor's screens: default_shell, below
    if shaped is not None and shaped[1] == 200 and not path.strip("/") and not league_q:   # ---- SEO-1: the home body
        from .public import home as public_home
        shaped = (public_home.inject(shaped[0]), shaped[1])
    elif shaped is not None and shaped[1] == 200 and not league_q:                         # the blog's list, a post's text
        shaped = (public_articles.inject(shaped[0], path), shaped[1])
    if shaped is not None and shaped[1] == 404:                                 # no such post: not for search engines
        shaped, robots = (public_routes.noindex_shell(shaped[0]), 404), {"X-Robots-Tag": "noindex"}
    if shaped is not None:
        unread = {"Cache-Control": "no-store", "Retry-After": "5"} if shaped[1] == 503 else {}   # ---- IY-3
        return HTMLResponse(player_share.noindex(shaped[0]) if league_q else shaped[0], status_code=shaped[1],
                            headers={"Cache-Control": SHELL_CACHE, **robots, **unread})  # ---- IP-5: robots
    # ---- end IN-1
    if league_q:                                                                       # ---- IP-5
        return HTMLResponse(player_share.noindex(player_share._index_text(index)), headers={"Cache-Control": SHELL_CACHE, **robots})
    # ---- SEO-1: a path the web app does not know answers 404 (the shell, noindex), never a soft 200
    if public_routes.unknown(path):
        return HTMLResponse(public_routes.noindex_shell(player_share._index_text(index)), status_code=404,
                            headers={"Cache-Control": SHELL_CACHE, "X-Robots-Tag": "noindex"})
    # a screen of the web app's own with no preview: its own canonical (never the home page's); a private one noindex
    shell_text, shell_robots = public_routes.default_shell(player_share._index_text(index), path)
    return HTMLResponse(shell_text, headers={"Cache-Control": SHELL_CACHE, **shell_robots})
    # ---- end SEO-1


# ---- IR-4 (Wave I-R): what is verified, with every analysis (league_lab_api/provenance.py; no route of its own)
from . import provenance  # noqa: E402 - the block stays self-contained
# ---- end IR-4
