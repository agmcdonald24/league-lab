"""DY-11 — college schedules, per-game box lines and game-time rosters for the prospect game log (docs/COLLEGE_FILM.md § 1).

**Source**: ``sportsdataverse/cfbfastR-cfb-data`` (CC BY 4.0), served by raw.githubusercontent.com:

* ``cfb/cfb_schedules/parquet/cfb_schedules_{season}.parquet`` — every game of every division, upcoming included
  (``completed`` false); ``start_date`` is an ISO UTC string.
* ``cfb/player_box/parquet/player_box_{season}.parquet`` — one row per athlete × category × game. The stat columns are
  camelCase **strings** (``receptions``, ``receivingYards``, ``completions/passingAttempts`` = "9/13", ...); the ids are
  integers. ``interceptions`` is shared with the defensive ``interceptions`` category, so it is read on
  ``category = 'passing'`` only.
* ``cfb/game_rosters/parquet/game_rosters_{season}.parquet`` — one row per rostered athlete per game with ``team_id``.
  ``did_not_play`` is false on every row: roster membership gives the school at game time, never participation.

**Rules**
* Ids are ESPN's, kept as text. Identity is the athlete id, never a name (AGENTS.md rule 3).
* The game date is the **America/New_York** local date of ``start_date`` (a 00:30Z kickoff on Jan 1 is Dec 31).
* One player-game row per (game, athlete) with a passing, rushing or receiving box row; the categories are combined
  once. A category he has no row in stays **null** (unknown is not zero); a 0 in the file stays 0. ``targets`` is not
  in the source: always null.
* ``round_words``: the CFP round (and its bowl) from ``playoff_round_name`` / ``playoff_bowl_name`` (or the notes'
  "College Football Playoff <round> at the ... <X> Bowl" when those are empty), else the notes of a bowl or a
  championship game ("Big Ten Championship", "Cheez-It Citrus Bowl"), else null. Rivalry and kickoff names are not
  rounds.
* ``normalize_school(name)``: the key the film scan matches opponent words against the schedule's school names with.

The loader is ``scripts/college_games_load.py``; the tables and the ``prospects.game_log`` view are in
``scripts/hosted_prospects.sql``.
"""

from __future__ import annotations

import logging
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path

from .sleeper_client import cache_dir

log = logging.getLogger(__name__)

RAW = "https://raw.githubusercontent.com/sportsdataverse/cfbfastR-cfb-data/main/cfb"
URLS = {
    "schedule": RAW + "/cfb_schedules/parquet/cfb_schedules_{season}.parquet",
    "box": RAW + "/player_box/parquet/player_box_{season}.parquet",
    "rosters": RAW + "/game_rosters/parquet/game_rosters_{season}.parquet",
}
# a local file overrides the download; ``{season}`` in the value is replaced by the season
ENVS = {"schedule": "LEAGUE_LAB_CFB_SCHEDULE", "box": "LEAGUE_LAB_CFB_PLAYER_BOX", "rosters": "LEAGUE_LAB_CFB_GAME_ROSTERS"}
CACHE_NAMES = {"schedule": "cfb_schedules_{season}.parquet", "box": "player_box_{season}.parquet",
               "rosters": "game_rosters_{season}.parquet"}
KINDS = tuple(URLS)
IN_SEASON_MAX_AGE_S = 24 * 3600            # Aug–Jan: the files change every week (and late stat corrections land)
OFF_SEASON_MAX_AGE_S = 7 * 24 * 3600
NY = "America/New_York"
SOURCE = {"name": "cfbfastR-cfb-data", "url": "https://github.com/sportsdataverse/cfbfastR-cfb-data",
          "licence": "CC BY 4.0",
          "attribution": "College schedules and box scores from cfbfastR-cfb-data (sportsdataverse), CC BY 4.0"}

GAME_COLS = ["game_id", "season", "week", "season_type", "phase", "kickoff_at", "game_date", "neutral", "completed",
             "status", "home_id", "home_school", "away_id", "away_school", "home_points", "away_points", "round_words"]
STAT_COLS = ["pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td", "rush_long",
             "rec", "rec_yds", "rec_td", "rec_long", "targets"]
PLAYER_GAME_COLS = ["game_id", "athlete_id", "season", "team_id", *STAT_COLS]
ROSTER_COLS = ["game_id", "athlete_id", "season", "team_id"]

SCHEDULE_NEED = ["game_id", "season", "week", "season_type", "start_date", "completed", "neutral_site", "home_id",
                 "home_team", "away_id", "away_team", "home_points", "away_points"]
SCHEDULE_OPTIONAL = ["status", "notes", "playoff_round_name", "playoff_bowl_name"]
BOX_NEED = ["game_id", "season", "athlete_id", "team_id", "category"]
# (category, source column, our column); "completions/passingAttempts" is split separately
BOX_STATS = [
    ("passing", "passingYards", "pass_yds"), ("passing", "passingTouchdowns", "pass_td"),
    ("passing", "interceptions", "pass_int"),
    ("rushing", "rushingAttempts", "rush_att"), ("rushing", "rushingYards", "rush_yds"),
    ("rushing", "rushingTouchdowns", "rush_td"), ("rushing", "longRushing", "rush_long"),
    ("receiving", "receptions", "rec"), ("receiving", "receivingYards", "rec_yds"),
    ("receiving", "receivingTouchdowns", "rec_td"), ("receiving", "longReception", "rec_long"),
]
CMP_ATT = "completions/passingAttempts"
ROSTER_NEED = ["game_id", "season", "athlete_id", "team_id"]


# ---- words ------------------------------------------------------------------------------------------------------
_CFP_NOTES = re.compile(r"College Football Playoff\s+(First Round|Second Round|Quarterfinal|Semifinal|National Championship)",
                        re.I)
_BOWL = re.compile(r"\b([A-Z][A-Za-z'.-]*) Bowl\b")


def _bowl_of(words: str | None) -> str | None:
    """'Capital One Orange Bowl Presented by …' → 'Orange Bowl' (the word before "Bowl")."""
    if not words:
        return None
    m = _BOWL.search(words.split(" at the ", 1)[1] if " at the " in words else words)
    return f"{m.group(1)} Bowl" if m else None


def round_words(round_name: str | None, bowl_name: str | None, notes: str | None) -> str | None:
    """The postseason round or the special game, in words; null for an ordinary game.

    'CFP Quarterfinal · Cotton Bowl', 'CFP First Round', 'Big Ten Championship', 'Cheez-It Citrus Bowl'."""
    round_name = (round_name or "").strip() or None
    notes = (notes or "").strip() or None
    if round_name is None and notes:
        m = _CFP_NOTES.search(notes)
        if m:
            round_name = m.group(1).title().replace("Of", "of")
    if round_name:
        bowl = (bowl_name or "").strip()
        bowl = bowl if bowl.endswith("Bowl") and not bowl.startswith("College Football Playoff") else _bowl_of(notes)
        return f"CFP {round_name}" + (f" · {bowl}" if bowl else "")
    if notes and re.search(r"\b(Bowl|Championship)\b", notes):
        return notes
    return None


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def _key(name: str) -> str:
    s = _ascii(str(name)).lower().replace("&", " and ")
    s = re.sub(r"[’'ʻ`]", "", s)
    s = re.sub(r"^st\.?\s+", "saint ", s)                 # St. John's, St. Thomas
    s = re.sub(r"\bst\b\.?", "state", s)                   # Michigan St. → michigan state
    s = re.sub(r"[^a-z0-9()]+", " ", s)                   # keep (fl) / (oh) as part of the key
    s = re.sub(r"\(\s*", "(", re.sub(r"\s*\)", ")", s))
    s = re.sub(r"\s*\(", " (", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_school(name: str | None, schools: Iterable[str] | None = None) -> str:
    """The matching key of a school name: lowercase ASCII, '&' → 'and', 'St.' → 'state' ('saint' when it leads),
    punctuation dropped, a parenthesised state kept ('miami (oh)').

    ``schools`` (the schedule's school names, normalised or not) strips a mascot: the longest known school the key starts
    with, on a word boundary, wins ('Ohio State Buckeyes' → 'ohio state'). Without it nothing is stripped."""
    if not name:
        return ""
    k = _key(name)
    if schools:
        best = ""
        for s in schools:
            sk = _key(s)
            if sk and (k == sk or k.startswith(sk + " ")) and len(sk) > len(best):
                best = sk
        if best:
            return best
    return k


# ---- the files ----------------------------------------------------------------------------------------------------
def in_season(now: float | None = None) -> bool:
    return time.gmtime(now if now is not None else time.time()).tm_mon in (8, 9, 10, 11, 12, 1)


def env_path(kind: str, season: int) -> Path | None:
    v = os.environ.get(ENVS[kind])
    return Path(v.replace("{season}", str(season))) if v else None


def file_path(kind: str, season: int) -> Path:
    return env_path(kind, season) or cache_dir() / "cfb" / CACHE_NAMES[kind].format(season=season)


def source_name(kind: str, season: int) -> str:
    p = env_path(kind, season)
    return str(p) if p else URLS[kind].format(season=season)


def _download(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "league-lab/pipeline (college game log, nightly)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        return r.read()


def download_if_stale(kind: str, season: int, *, max_age_s: float | None = None,
                      fetch: Callable[[str, float], bytes] | None = None, wall: Callable[[], float] = time.time,
                      timeout: float = 300.0) -> Path | None:
    """The local copy's path, downloaded first when missing or older than ``max_age_s`` (24 h in season, a week
    otherwise); an environment path as is. A failed download keeps the copy there was (or None)."""
    env = env_path(kind, season)
    if env is not None:
        return env if env.exists() else None
    f = file_path(kind, season)
    age = max_age_s if max_age_s is not None else (IN_SEASON_MAX_AGE_S if in_season(wall()) else OFF_SEASON_MAX_AGE_S)
    if f.exists() and wall() - f.stat().st_mtime < age:
        return f
    url = URLS[kind].format(season=season)
    try:
        body = (fetch or _download)(url, timeout)
        if not body or body[:4] != b"PAR1" or body[-4:] != b"PAR1":
            raise ValueError("not a parquet file")
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f.suffix + ".tmp")
        tmp.write_bytes(body)
        tmp.replace(f)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        log.warning("college games: %s %d not downloaded (%s); %s", kind, season, e,
                    "the kept copy is used" if f.exists() else "no copy")
    return f if f.exists() else None


# ---- the builds -----------------------------------------------------------------------------------------------------
def _need(df, cols: list[str], what: str) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"{what} lacks columns {missing}")


def _int(c: str):
    import polars as pl

    return pl.col(c).cast(pl.Utf8).str.strip_chars().cast(pl.Int64, strict=False)


def build_games(schedule_path: Path, *, season: int | None = None):
    """``prospects.college_game`` rows (polars DataFrame, ``GAME_COLS``) from a cfb_schedules file."""
    import polars as pl

    s = pl.read_parquet(schedule_path)
    _need(s, SCHEDULE_NEED, "schedule file")
    for c in SCHEDULE_OPTIONAL:
        if c not in s.columns:
            s = s.with_columns(pl.lit(None, dtype=pl.Utf8).alias(c))
    if season is not None:
        s = s.filter(pl.col("season") == season)
    kickoff = (pl.col("start_date").str.replace(r"Z$", "+00:00")
               .str.to_datetime("%Y-%m-%dT%H:%M:%S%.f%z", strict=False, time_zone="UTC"))
    out = s.select(
        pl.col("game_id").cast(pl.Utf8),
        pl.col("season").cast(pl.Int32),
        pl.col("week").cast(pl.Int32),
        pl.col("season_type").cast(pl.Utf8),
        pl.when(pl.col("season_type") == "postseason").then(pl.lit("post")).otherwise(pl.lit("regular")).alias("phase"),
        kickoff.alias("kickoff_at"),
        kickoff.dt.convert_time_zone(NY).dt.date().alias("game_date"),
        pl.col("neutral_site").cast(pl.Boolean).fill_null(False).alias("neutral"),
        pl.col("completed").cast(pl.Boolean).fill_null(False),
        pl.col("status").cast(pl.Utf8).alias("_src_status"),
        pl.col("home_id").cast(pl.Utf8), pl.col("home_team").cast(pl.Utf8).alias("home_school"),
        pl.col("away_id").cast(pl.Utf8), pl.col("away_team").cast(pl.Utf8).alias("away_school"),
        pl.col("home_points").cast(pl.Int32), pl.col("away_points").cast(pl.Int32),
        pl.struct(pl.col("playoff_round_name").cast(pl.Utf8), pl.col("playoff_bowl_name").cast(pl.Utf8),
                  pl.col("notes").cast(pl.Utf8))
        .map_elements(lambda r: round_words(r["playoff_round_name"], r["playoff_bowl_name"], r["notes"]),
                      return_dtype=pl.Utf8).alias("round_words"),
    )
    # status: 'final' when the source says completed; else the source's own word (postponed, canceled) or 'scheduled'
    out = out.with_columns(
        pl.when(pl.col("completed")).then(pl.lit("final"))
        .otherwise(pl.col("_src_status").str.replace(r"^STATUS_", "").str.to_lowercase().fill_null("scheduled"))
        .alias("status")
    ).filter(pl.col("game_id").is_not_null() & pl.col("season").is_not_null())
    out = out.unique(subset=["game_id"], keep="first", maintain_order=True)
    return out.select(GAME_COLS)


def build_player_games(box_path: Path, *, season: int | None = None):
    """``prospects.college_player_game`` rows: one per (game, athlete) with a passing, rushing or receiving row."""
    import polars as pl

    b = pl.read_parquet(box_path)
    _need(b, BOX_NEED, "player box file")
    if season is not None:
        b = b.filter(pl.col("season") == season)
    b = b.filter(pl.col("athlete_id").is_not_null() & pl.col("game_id").is_not_null()
                 & pl.col("category").is_in(["passing", "rushing", "receiving"]))
    keys = ["game_id", "athlete_id"]
    base = (b.group_by(keys, maintain_order=True)
            .agg(pl.col("season").first(), pl.col("team_id").drop_nulls().first()))
    parts = []
    for cat in ("passing", "rushing", "receiving"):
        rows = b.filter(pl.col("category") == cat)
        cols = [(src, ours) for c, src, ours in BOX_STATS if c == cat]
        exprs = [(_int(src) if src in rows.columns else pl.lit(None, dtype=pl.Int64)).alias(ours) for src, ours in cols]
        if cat == "passing":
            if CMP_ATT in rows.columns:
                split = pl.col(CMP_ATT).cast(pl.Utf8).str.strip_chars().str.split("/")
                exprs += [split.list.get(0, null_on_oob=True).cast(pl.Int64, strict=False).alias("pass_cmp"),
                          split.list.get(1, null_on_oob=True).cast(pl.Int64, strict=False).alias("pass_att")]
            else:
                exprs += [pl.lit(None, dtype=pl.Int64).alias("pass_cmp"), pl.lit(None, dtype=pl.Int64).alias("pass_att")]
        parts.append(rows.select(*keys, *exprs).unique(subset=keys, keep="first", maintain_order=True))
    out = base
    for p in parts:
        out = out.join(p, on=keys, how="left")
    out = out.with_columns(pl.lit(None, dtype=pl.Int64).alias("targets"),
                           pl.col("game_id").cast(pl.Utf8), pl.col("athlete_id").cast(pl.Utf8),
                           pl.col("team_id").cast(pl.Utf8), pl.col("season").cast(pl.Int32))
    return out.select(PLAYER_GAME_COLS)


def build_roster_games(rosters_path: Path, *, athletes: Iterable[str] | None = None, season: int | None = None,
                       prefer_team: dict[tuple[str, str], str] | None = None):
    """``prospects.college_roster_game`` rows: the school at game time, for ``athletes`` only (None: everyone).
    An athlete listed twice in one game (the file has a few) keeps the team of his box row when ``prefer_team``
    ((game_id, athlete_id) → team_id) names one, else the first."""
    import polars as pl

    cols = pl.read_parquet_schema(rosters_path)
    _need(pl.DataFrame(schema=cols), ROSTER_NEED, "game rosters file")
    r = pl.read_parquet(rosters_path, columns=ROSTER_NEED)
    if season is not None:
        r = r.filter(pl.col("season") == season)
    r = r.filter(pl.col("athlete_id").is_not_null() & pl.col("game_id").is_not_null() & pl.col("team_id").is_not_null())
    r = r.select(pl.col("game_id").cast(pl.Utf8), pl.col("athlete_id").cast(pl.Utf8), pl.col("season").cast(pl.Int32),
                 pl.col("team_id").cast(pl.Utf8))
    if athletes is not None:
        r = r.filter(pl.col("athlete_id").is_in(sorted({str(a) for a in athletes})))
    r = r.unique(maintain_order=True)
    if prefer_team:
        pref = pl.DataFrame([{"game_id": g, "athlete_id": a, "_t": t} for (g, a), t in prefer_team.items()],
                            schema={"game_id": pl.Utf8, "athlete_id": pl.Utf8, "_t": pl.Utf8})
        r = (r.join(pref, on=["game_id", "athlete_id"], how="left")
             .with_columns((pl.col("_t") == pl.col("team_id")).fill_null(False).alias("_p"))
             .sort("_p", descending=True, maintain_order=True).drop("_t", "_p"))
    return r.unique(subset=["game_id", "athlete_id"], keep="first", maintain_order=True).select(ROSTER_COLS)


def game_log(games, player_games, rosters, athletes: Iterable[str]):
    """The ``prospects.game_log`` view's rows for ``athletes`` (without the board's class year), in Python: the same
    rules as the SQL view, for the tests. One row per (athlete, season, game) of every team he was on that season
    (the team(s) with the most game-time roster rows, and the team of each box row), his box row left-joined."""
    import polars as pl

    ids = sorted({str(a) for a in athletes})
    main = (rosters.group_by("athlete_id", "season", "team_id").agg(pl.len().alias("n"))
            .filter(pl.col("n") == pl.col("n").max().over("athlete_id", "season")))
    teams = pl.concat([main.select("athlete_id", "season", "team_id"),
                       player_games.select("athlete_id", "season", "team_id")]).filter(
        pl.col("athlete_id").is_in(ids) & pl.col("team_id").is_not_null()).unique()
    g = pl.concat([games.with_columns(pl.col("home_id").alias("team_id")),
                   games.with_columns(pl.col("away_id").alias("team_id"))])
    j = teams.join(g, on=["season", "team_id"], how="inner")
    pg = player_games.drop("season").rename({"team_id": "_box_team"})
    j = j.join(pg, on=["game_id", "athlete_id"], how="left")
    j = (j.with_columns((pl.col("_box_team") == pl.col("team_id")).fill_null(False).alias("_p"))
         .sort(["athlete_id", "season", "game_id", "_p"], descending=[False, False, False, True])
         .unique(subset=["athlete_id", "season", "game_id"], keep="first"))
    home = pl.col("team_id") == pl.col("home_id")
    tp = pl.when(home).then(pl.col("home_points")).otherwise(pl.col("away_points"))
    op = pl.when(home).then(pl.col("away_points")).otherwise(pl.col("home_points"))
    j = j.with_columns(
        pl.when(home).then(pl.col("home_school")).otherwise(pl.col("away_school")).alias("school"),
        pl.when(home).then(pl.col("away_id")).otherwise(pl.col("home_id")).alias("opponent_id"),
        pl.when(home).then(pl.col("away_school")).otherwise(pl.col("home_school")).alias("opponent"),
        pl.when(pl.col("neutral")).then(pl.lit("neutral")).when(home).then(pl.lit("home")).otherwise(pl.lit("away"))
        .alias("home_away"),
        tp.alias("team_points"), op.alias("opp_points"),
        pl.when(~pl.col("completed") | tp.is_null() | op.is_null()).then(None)
        .when(tp > op).then(pl.lit("W")).when(tp < op).then(pl.lit("L")).otherwise(pl.lit("T")).alias("result"),
        pl.when(~pl.col("completed")).then(pl.lit("upcoming"))
        .when(pl.col("_box_team").is_not_null()).then(pl.lit("played")).otherwise(pl.lit("no_stats")).alias("status"),
    )
    return j.sort(["athlete_id", "season", "kickoff_at", "game_id"]).select(
        "athlete_id", "season", "game_id", "week", "phase", "round_words", "kickoff_at", "game_date", "team_id",
        "school", "opponent_id", "opponent", "home_away", "team_points", "opp_points", "result", "completed", "status",
        *STAT_COLS)
