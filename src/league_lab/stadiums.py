"""The stadium reference (``ingest/reference/stadiums.csv`` and ``stadium_game_venues.csv``) and which one a game was at.

Read by the weather ingest and, for a matchup's place name, by the API, whose environment is smaller: standard library
only here."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

REFERENCE_DIR = Path(__file__).parent / "ingest" / "reference"
STADIUMS_CSV = REFERENCE_DIR / "stadiums.csv"
GAME_VENUES_CSV = REFERENCE_DIR / "stadium_game_venues.csv"


@dataclass(frozen=True)
class Stadium:
    stadium_id: str
    name: str
    names: tuple[str, ...]
    city: str
    country: str
    latitude: float
    longitude: float
    timezone: str
    roof_type: str
    tenants: tuple[tuple[str, int, int], ...]
    in_nflverse: bool
    notes: str


def _tenants(text: str) -> tuple[tuple[str, int, int], ...]:
    out = []
    for part in (text or "").split("|"):
        part = part.strip()
        if not part:
            continue
        team, years = part.split()
        first, last = years.split("-")
        out.append((team, int(first), int(last)))
    return tuple(out)


def load_stadiums(path: Path = STADIUMS_CSV) -> dict[str, Stadium]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out: dict[str, Stadium] = {}
    for r in rows:
        names = (r["name"], *[n.strip() for n in (r["other_names"] or "").split("|") if n.strip()])
        out[r["stadium_id"]] = Stadium(
            stadium_id=r["stadium_id"], name=r["name"], names=names, city=r["city"], country=r["country"],
            latitude=float(r["latitude"]), longitude=float(r["longitude"]), timezone=r["timezone"],
            roof_type=r["roof_type"], tenants=_tenants(r["tenants"]), in_nflverse=r["in_nflverse"].strip().lower() == "true",
            notes=r["notes"] or "",
        )
    return out


def load_game_venues(path: Path = GAME_VENUES_CSV) -> dict[str, str]:
    """game_id -> the stadium_id it was really played at (nflverse records another one)."""
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["game_id"]: r["stadium_id"] for r in csv.DictReader(fh)}


def resolve_venue(game_id: str, stadium_id: str | None, stadium_name: str | None, stadiums: Mapping[str, Stadium],
                  game_venues: Mapping[str, str]) -> tuple[str | None, str]:
    """(venue stadium_id, how it was resolved): a per-game correction, then a stadium name that belongs
    to another venue (2026_05_PHI_JAX: JAX00 'Tottenham Hotspur Stadium'), then the recorded id.
    The dbt twin is ``int_game_weather`` (same order)."""
    if game_id in game_venues:
        return game_venues[game_id], "game_override"
    if stadium_name:
        for s in stadiums.values():
            if stadium_name in s.names:
                if s.stadium_id != stadium_id:
                    return s.stadium_id, "stadium_name"
                break
    if stadium_id and stadium_id in stadiums:
        return stadium_id, "stadium_id"
    return None, "unresolved"
