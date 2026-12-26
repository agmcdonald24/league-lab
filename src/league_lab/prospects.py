"""DY-7 (Iteration 39) — our own board for the next NFL draft class, seeded from college production.

No consensus ranking of the 2027 class exists in a readable feed in December 2026 (DynastyProcess's id table has no
2027 prospect; FantasyPros's rookie page flips to the next class between late January and early February). Andrew
wants a board of ours to rank by hand, so this module builds the **seed**: every draft-eligible quarterback, back,
receiver and tight end on a college roster, ordered by what he did in the season just played. The seed is a
production ordering, not an evaluation — the board becomes an opinion only once ``our_rank`` is filled in (by hand, in
the ``prospects.board`` table; scripts/hosted_prospects.sql, scripts/prospects_seed.py).

**Source**: cfbfastR-data (sportsdataverse), CC BY 4.0 — ``rosters/parquet/rosters_<season>.parquet`` (ESPN athlete
id, name, school, class year 1–4, position, height, weight, headshot) and ``player_stats/csv/player_stats_<season>.csv``
(one row per play-level stat: the passer, the receiver, the rusher, the scorer with their yards); and the box scores
and schedule of cfbfastR-cfb-data (``league_lab.college_games``, same licence). Identity is the ESPN athlete id in every
file; never a name.

**Rules**
* Positions QB, RB, WR, TE; class year 3 or 4 (juniors and seniors: eligible) and 2 (sophomores: eligible only if they
  redshirted, which the roster file does not say — kept, marked ``if redshirted``). Rows whose ``year`` is not 1–4
  (the file carries a few season numbers there) are left out.
* **One source and one game window per player-season** (``stats_source``), never a mix inside a row:

  - ``box``: ESPN's box scores (``league_lab.college_games``, the files the game log reads), when every completed game
    of his team(s) has one (``covered``; a game of the newest ``BOX_LAG_DAYS`` days may still be missing and the row
    says so: ``box_games`` of ``team_games``). Every FBS team is covered. ``games`` = games with a box line.
  - ``play``: the play-level file, when the box scores do not cover his team (FCS and below have one only against an
    FBS team). ``games`` = distinct games with a stat row. Its touchdowns are used only when, in the games that have
    both, the file holds at least ``PLAY_TD_FLOOR`` of the box scores' touchdowns; else his touchdowns and points are
    **null** (unknown). A line the file demonstrably misses (``_play_holds``) is null altogether.
  - null: no line in either; every count is null, never 0.
* Production is the season's half-PPR points (``SCORING``) of that line; a prospect needs ``MIN_POINTS`` to be on the
  seed (a role, not a cameo). ``ppg`` is points per game of the same window. ``seed_rank`` orders the ``box`` rows by
  points and ``seed_pos_rank`` within the position; a ``play`` row has no production rank (play-by-play charges no
  sack to the rusher and can miss plays: the two are not ranked against each other).
* The play file names **one** scorer on a touchdown pass, the passer on some rows and the receiver on others: a
  completion with a touchdown credited to either is a touchdown pass and a touchdown catch (``aggregate``). Before
  2026-12-26 only the named one was counted, on both sides about half of them.
* ``play_line`` keeps the play file's own yards, catches and games beside a ``box`` line: the college comparisons'
  historical pool is built from that file, and the comparison must read the same definition on both sides.
* The level (FBS / FCS / other) is the school's conference in the play file; a school with no row has none.
"""

from __future__ import annotations

import logging
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from pathlib import Path

from .sleeper_client import cache_dir

log = logging.getLogger(__name__)

RAW = "https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main"
ROSTERS_URL = RAW + "/rosters/parquet/rosters_{season}.parquet"
STATS_URL = RAW + "/player_stats/csv/player_stats_{season}.csv"
ROSTERS_ENV = "LEAGUE_LAB_CFB_ROSTERS"       # a local rosters file (parquet) overrides the download
STATS_ENV = "LEAGUE_LAB_CFB_STATS"           # a local play-stats file (csv) overrides the download
MAX_AGE_S = 7 * 24 * 3600                    # the files grow weekly during the season, then stop
SOURCE = {"name": "cfbfastR-data", "url": "https://github.com/sportsdataverse/cfbfastR-data", "licence": "CC BY 4.0",
          "attribution": "College rosters and play data from cfbfastR-data, box scores from cfbfastR-cfb-data "
                         "(sportsdataverse), CC BY 4.0",
          "files": ["rosters/parquet/rosters_<season>.parquet", "player_stats/csv/player_stats_<season>.csv"]}
POSITIONS = ("QB", "RB", "WR", "TE")
YEAR_WORDS = {1: "FR", 2: "SO", 3: "JR", 4: "SR"}
ELIGIBLE = {2: "if redshirted", 3: "yes", 4: "yes"}     # three seasons out of high school: juniors, seniors, redshirt sophomores
MIN_POINTS = 25.0
COUNTS = ("pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds",
          "rec_td")
PLAY_LINE = ("games", "pass_yds", "pass_int", "rush_yds", "rush_td", "rec", "rec_yds")   # what the comparisons read
BOX_LAG_DAYS = 4             # a completed game this close to the newest one may still wait for its box score
PLAY_TD_FLOOR = 0.95         # the play file's touchdowns are used only when it holds this share of the box scores'
PLAY_TOUCH_FLOOR = 0.8       # a play line below this share of his own box-score touches misses plays: unknown
PASS_PAIR_FLOOR = 0.9        # a team's completions naming the passer / the receiver, one against the other
SCORING = {"pass_yds": 0.04, "pass_td": 4.0, "pass_int": -2.0, "rush_yds": 0.1, "rush_td": 6.0,
           "rec": 0.5, "rec_yds": 0.1, "rec_td": 6.0}
SCORING_WORDS = "half-PPR: 0.04 per passing yard, 4 per passing touchdown, −2 per interception, 0.1 per rushing or receiving yard, 6 per touchdown, 0.5 per catch"
FBS = frozenset({"ACC", "American Athletic", "Big 12", "Big Ten", "Conference USA", "FBS Independents", "Mid-American",
                 "Mountain West", "Pac-12", "SEC", "Sun Belt"})
FCS = frozenset({"Big Sky", "Coastal Athletic", "FCS Independents", "Ivy", "MEAC", "MVFC", "NEC", "OVC", "Patriot",
                 "Pioneer", "Southern", "Southland", "SWAC", "UAC"})
CAVEATS = [
    "The seed order is production, not talent: a senior with 1,200 yards at a small school sits above a junior who "
    "shared a backfield at a big one.",
    "Season lines are ESPN's box scores where every game of the team has one, which is every FBS team. Other players' "
    "lines come from play-by-play, which can miss plays and charges no sack to the runner: they have no production "
    "rank. A number we do not have is shown as a dash, never as zero.",
    "Sophomores are on the board only because a redshirt sophomore may declare; the roster file does not say who "
    "redshirted.",
    "Every division is in: the level column (FBS, FCS, other) is the school's conference.",
]


@dataclass
class Prospect:
    athlete_id: str
    first_name: str
    last_name: str
    name: str
    position: str
    school: str
    conference: str | None
    level: str | None
    year: int
    year_word: str
    eligible: str
    height_in: int | None
    weight_lb: int | None
    headshot_url: str | None
    season: int
    games: int | None
    pass_cmp: int | None
    pass_att: int | None
    pass_yds: int | None
    pass_td: int | None
    pass_int: int | None
    rush_att: int | None
    rush_yds: int | None
    rush_td: int | None
    rec: int | None
    rec_yds: int | None
    rec_td: int | None
    points: float | None
    ppg: float | None
    stats_source: str | None = None          # 'box' | 'play' | None (no line)
    team_games: int | None = None            # his team's completed games, and how many of them have a box score
    box_games: int | None = None
    play_line: dict | None = field(default=None)
    seed_rank: int | None = None             # box rows only
    seed_pos_rank: int | None = None


def class_year_for(season: int) -> int:
    """The draft class a college season feeds: the 2026 season → the 2027 class."""
    return season + 1


def season_for(now: float | None = None) -> int:
    """The college season whose play file is the newest: this year from August, else last year."""
    t = time.gmtime(now if now is not None else time.time())
    return t.tm_year if t.tm_mon >= 8 else t.tm_year - 1


def level_of(conference: str | None) -> str | None:
    if conference is None:
        return None
    return "FBS" if conference in FBS else "FCS" if conference in FCS else "other"


def points_of(r: dict) -> float:
    return round(sum(SCORING[k] * float(r.get(k) or 0) for k in SCORING), 2)


def pass_td_expr():
    """A completed pass that scored: the touchdown is credited to its passer or to its receiver (one of them)."""
    import polars as pl

    td = pl.col("touchdown_player_id")
    return ((td == pl.col("completion_player_id")).fill_null(False) | (td == pl.col("reception_player_id")).fill_null(False))


def read_plays(stats_path: Path):
    """The play-level file as text columns (polars)."""
    import polars as pl

    return pl.read_csv(stats_path, infer_schema_length=0, null_values=["NA", ""])


def aggregate(stats_path: Path):
    """One row per athlete id with the season's counting stats and games, from the play-level file (polars)."""
    return aggregate_plays(read_plays(stats_path))


def aggregate_plays(s):
    """``aggregate`` of a play-level frame already read (or a part of one: some games only)."""
    import polars as pl

    need = ["game_id", "team", "conference", "reception_player_id", "reception_yds", "completion_player_id",
            "completion_yds", "incompletion_player_id", "interception_thrown_player_id", "rush_player_id", "rush_yds",
            "touchdown_player_id"]
    missing = [c for c in need if c not in s.columns]
    if missing:
        raise ValueError(f"play file lacks columns {missing}")

    def num(c: str):
        return pl.col(c).cast(pl.Float64, strict=False).fill_null(0.0)

    def per(id_col: str, **aggs) -> pl.DataFrame:
        return (s.filter(pl.col(id_col).is_not_null()).group_by(id_col).agg(**aggs)
                .rename({id_col: "athlete_id"}))

    td_is = pl.col("touchdown_player_id").is_not_null() & (pl.col("touchdown_player_id") == pl.col("rush_player_id"))
    rush = per("rush_player_id", rush_att=pl.len(), rush_yds=num("rush_yds").sum(), rush_td=td_is.sum())
    # a touchdown pass names one scorer, the passer or the receiver: either one makes it a touchdown for both
    td_is = pass_td_expr()
    rec = per("reception_player_id", rec=pl.len(), rec_yds=num("reception_yds").sum(), rec_td=td_is.sum())
    cmp_ = per("completion_player_id", pass_cmp=pl.len(), pass_yds=num("completion_yds").sum(), pass_td=td_is.sum())
    inc = per("incompletion_player_id", pass_inc=pl.len())
    ints = per("interception_thrown_player_id", pass_int=pl.len())
    # games: every game the athlete has any offensive stat row in
    ids = pl.concat([s.select(pl.col(c).alias("athlete_id"), "game_id").filter(pl.col("athlete_id").is_not_null())
                     for c in ("rush_player_id", "reception_player_id", "completion_player_id",
                               "incompletion_player_id", "interception_thrown_player_id")])
    games = ids.group_by("athlete_id").agg(pl.col("game_id").n_unique().alias("games"))
    out = games
    for part in (rush, rec, cmp_, inc, ints):
        out = out.join(part, on="athlete_id", how="left")
    out = out.fill_null(0).with_columns((pl.col("pass_cmp") + pl.col("pass_inc")).alias("pass_att"))
    confs = s.select("team", "conference").unique(subset=["team"], keep="first")
    return out, confs


def _box_lines(games, box):
    """(each athlete's box-score season, {(team id, school): (completed games, of them with a box score, covered)}) from
    ``college_games.build_games`` / ``build_player_games``. Completed games only, on both sides."""
    import polars as pl

    done = games.filter(pl.col("completed"))
    have = set(box["game_id"].unique().to_list())
    newest = done["game_date"].max()
    settled = newest - timedelta(days=BOX_LAG_DAYS) if newest is not None else None
    sides = pl.concat([done.select("game_id", "game_date", pl.col(f"{s}_id").alias("team_id"),
                                   pl.col(f"{s}_school").alias("school")) for s in ("home", "away")])
    sides = sides.with_columns(pl.col("game_id").is_in(list(have)).alias("_b"))
    teams = sides.group_by("team_id", "school").agg(
        pl.len().alias("n"), pl.col("_b").sum().alias("b"),
        ((~pl.col("_b")) & (pl.col("game_date").is_null() | (pl.col("game_date") <= settled))).sum().alias("missing"))
    cover = {(d["team_id"], d["school"]): (d["n"], d["b"], d["missing"] == 0 and d["b"] > 0)
             for d in teams.iter_rows(named=True)}
    lines = (box.join(done.select("game_id"), on="game_id", how="inner").group_by("athlete_id")
             .agg(pl.len().alias("games"), pl.col("team_id").drop_nulls().unique().sort().alias("teams"),
                  *[pl.col(c).sum() for c in COUNTS]))          # a category he has no row in adds nothing
    return {d["athlete_id"]: d for d in lines.iter_rows(named=True)}, cover


def _play_checks(s, box) -> dict:
    """What the play-level file is worth this season, measured against itself and the box scores: ``td_share`` (its
    touchdowns over the box scores' in the games with both), ``touches`` (each athlete's completions + carries + catches
    in those games) and each team's completions that name the passer / the receiver."""
    import polars as pl

    shared = s.filter(pl.col("game_id").is_in(box["game_id"].unique().to_list()))
    both = box.filter(pl.col("game_id").is_in(shared["game_id"].unique().to_list()))
    agg, _ = aggregate_plays(shared)
    tds = both["pass_td"].sum() + both["rush_td"].sum()
    share = (agg["pass_td"].sum() + agg["rush_td"].sum()) / tds if tds else None
    pair = (s.group_by("team").agg(pl.col("completion_player_id").is_not_null().sum().alias("c"),
                                   pl.col("reception_player_id").is_not_null().sum().alias("r")))
    touch = pl.sum_horizontal(*[pl.col(c).fill_null(0) for c in ("pass_cmp", "rush_att", "rec")])
    return {"td_share": share, "pairs": {d["team"]: (d["c"], d["r"]) for d in pair.iter_rows(named=True)},
            "touches": dict(agg.select("athlete_id", touch).iter_rows()),
            "box_touches": dict(both.group_by("athlete_id").agg(touch.sum()).iter_rows())}


def _play_holds(checks: dict, athlete_id: str, position: str, team: str) -> bool:
    """False when the play file demonstrably misses his plays: his touches in the games with a box score are well under
    the box score's, or his team's completions mostly do not name the passer (a QB) / the receiver (the others)."""
    b = checks["box_touches"].get(athlete_id) or 0
    if b >= 5 and (checks["touches"].get(athlete_id) or 0) < PLAY_TOUCH_FLOOR * b:
        return False
    c, r = checks["pairs"].get(team, (0, 0))
    mine, other = (c, r) if position == "QB" else (r, c)
    return mine >= PASS_PAIR_FLOOR * other


def build(rosters_path: Path, stats_path: Path, *, schedule_path: Path, box_path: Path, season: int,
          min_points: float = MIN_POINTS, keep: set[str] | frozenset[str] = frozenset()) -> list[Prospect]:
    """The seed: eligible QB/RB/WR/TE with at least ``min_points``, each with one source's line (the module docstring),
    the box-score rows ranked by points (then yards, then name), the rest after them unranked.

    ``keep`` (DY-9): athlete ids an outside ranking names (``prospects.ranking_identity``), and those already on the
    board (the seed must replace an old line, never leave it). They are seeded whatever their production, even with no
    line at all (an injured season: every count null), so a ranked prospect always has a board row. The position and
    class-year rules still hold."""
    import polars as pl

    from . import college_games as C

    r = pl.read_parquet(rosters_path)
    r = (r.filter(pl.col("position").is_in(list(POSITIONS)) & pl.col("year").is_in(list(ELIGIBLE)))
         .with_columns(pl.col("athlete_id").cast(pl.Utf8))
         .unique(subset=["athlete_id"], keep="first"))
    plays = read_plays(stats_path)
    stats, confs = aggregate_plays(plays)
    games = C.build_games(schedule_path, season=season)
    box = C.build_player_games(box_path, season=season)
    lines, cover = _box_lines(games, box)
    by_school: dict[str, tuple[int, int, bool]] = {}
    by_team: dict[str, tuple[int, int, bool]] = {}
    for (tid, school), v in cover.items():
        by_team[tid] = by_school[school] = v
    checks = _play_checks(plays, box)
    tds_ok = checks["td_share"] is not None and checks["td_share"] >= PLAY_TD_FLOOR
    if not tds_ok:
        log.warning("prospects: the %d play file holds %s of the box scores' touchdowns; its lines carry none", season,
                    "none" if checks["td_share"] is None else f"{100 * checks['td_share']:.0f}%")
    keep = {str(k) for k in keep}
    j = r.join(stats, on="athlete_id", how="left").join(confs, on="team", how="left")
    out: list[Prospect] = []
    for d in j.iter_rows(named=True):
        aid, pos, team = str(d["athlete_id"]), str(d["position"]), str(d.get("team") or "")
        play = {k: int(d.get(k) or 0) for k in (*COUNTS, "games")} if d.get("games") is not None else None
        bx = lines.get(aid)
        cov = [by_team[t] for t in (bx["teams"] if bx else []) if t in by_team] or \
              ([by_school[team]] if team in by_school else [])
        covered = bool(cov) and all(c[2] for c in cov)
        none: dict = dict.fromkeys((*COUNTS, "games"))
        if covered:
            source, counts = ("box", {k: int(bx[k] or 0) for k in (*COUNTS, "games")}) if bx else (None, none)
        elif play is not None and _play_holds(checks, aid, pos, team):
            source, counts = "play", dict(play)
            if not tds_ok:
                counts.update(pass_td=None, rush_td=None, rec_td=None)
        else:
            source, counts = None, none
        floor = points_of(counts if source else play or {})
        if floor < min_points and aid not in keep:
            continue
        pts = points_of(counts) if source and counts["rush_td"] is not None else None
        first = str(d.get("first_name") or "").strip()
        last = str(d.get("last_name") or "").strip()
        conf = d.get("conference")
        out.append(Prospect(
            athlete_id=aid, first_name=first, last_name=last, name=(first + " " + last).strip(),
            position=pos, school=team, conference=conf, level=level_of(conf),
            year=int(d["year"]), year_word=YEAR_WORDS[int(d["year"])], eligible=ELIGIBLE[int(d["year"])],
            height_in=int(d["height"]) if d.get("height") is not None else None,
            weight_lb=int(d["weight"]) if d.get("weight") is not None else None,
            headshot_url=d.get("headshot_url") or None, season=season, points=pts,
            ppg=round(pts / counts["games"], 2) if pts is not None and counts["games"] else None,
            stats_source=source, team_games=sum(c[0] for c in cov) if cov else None,
            box_games=sum(c[1] for c in cov) if cov else None,
            play_line={k: play[k] for k in PLAY_LINE} if play and _play_holds(checks, aid, pos, team) else None, **counts))
    out.sort(key=lambda p: (p.stats_source != "box", -(p.points or 0),
                            -((p.pass_yds or 0) + (p.rush_yds or 0) + (p.rec_yds or 0)), p.last_name, p.first_name,
                            p.athlete_id))
    by_pos: dict[str, int] = {}
    for i, p in enumerate((p for p in out if p.stats_source == "box"), 1):
        p.seed_rank = i
        by_pos[p.position] = by_pos.get(p.position, 0) + 1
        p.seed_pos_rank = by_pos[p.position]
    log.info("prospects: %d on the %d seed from %d eligible roster rows", len(out), class_year_for(season), r.height)
    return out


def prospect_dict(p: Prospect) -> dict:
    return asdict(p)


def height_words(inches: int | None) -> str | None:
    if inches is None:
        return None
    return f"{inches // 12}'{inches % 12}\""


# ---- the files: downloaded into the cache directory weekly, or named by the environment --------------------
def _download(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "league-lab/pipeline (prospect seed, weekly)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        return r.read()


def file_path(kind: str, season: int) -> Path:
    env = os.environ.get(ROSTERS_ENV if kind == "rosters" else STATS_ENV)
    if env:
        return Path(env)
    return cache_dir() / "cfb" / (f"rosters_{season}.parquet" if kind == "rosters" else f"player_stats_{season}.csv")


def download_if_stale(kind: str, season: int, *, max_age_s: float = MAX_AGE_S,
                      fetch: Callable[[str, float], bytes] | None = None, wall: Callable[[], float] = time.time,
                      timeout: float = 300.0) -> Path | None:
    """The local copy's path, downloading it first when missing or ``max_age_s`` old; an environment path as is."""
    env = os.environ.get(ROSTERS_ENV if kind == "rosters" else STATS_ENV)
    if env:
        p = Path(env)
        return p if p.exists() else None
    f = file_path(kind, season)
    if f.exists() and wall() - f.stat().st_mtime < max_age_s:
        return f
    url = (ROSTERS_URL if kind == "rosters" else STATS_URL).format(season=season)
    try:
        body = (fetch or _download)(url, timeout)
        if not body or (kind == "rosters" and body[:4] != b"PAR1") or (kind == "stats" and b"athlete" not in body[:4000]
                                                                          and b"player_id" not in body[:4000]):
            raise ValueError("not the expected file")
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f.suffix + ".tmp")
        tmp.write_bytes(body)
        tmp.replace(f)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        log.warning("prospects: %s for %d not downloaded (%s); %s", kind, season, e,
                    "the kept copy is used" if f.exists() else "no copy")
    return f if f.exists() else None
