"""DY-7 (Iteration 39) — our own board for the next NFL draft class, seeded from college production.

No consensus ranking of the 2027 class exists in a readable feed in December 2026 (DynastyProcess's id table has no
2027 prospect; FantasyPros's rookie page flips to the next class between late January and early February). Andrew
wants a board of ours to rank by hand, so this module builds the **seed**: every draft-eligible quarterback, back,
receiver and tight end on a college roster, ordered by what he did in the season just played. The seed is a
production ordering, not an evaluation — the board becomes an opinion only once ``our_rank`` is filled in (by hand, in
the ``prospects.board`` table; scripts/hosted_prospects.sql, scripts/prospects_seed.py).

**Source**: cfbfastR-data (sportsdataverse), CC BY 4.0 — ``rosters/parquet/rosters_<season>.parquet`` (ESPN athlete
id, name, school, class year 1–4, position, height, weight, headshot) and ``player_stats/csv/player_stats_<season>.csv``
(one row per play-level stat: the passer, the receiver, the rusher, the scorer with their yards). Identity is the ESPN
athlete id in both files; never a name.

**Rules**
* Positions QB, RB, WR, TE; class year 3 or 4 (juniors and seniors: eligible) and 2 (sophomores: eligible only if they
  redshirted, which the roster file does not say — kept, marked ``if redshirted``). Rows whose ``year`` is not 1–4
  (the file carries a few season numbers there) are left out.
* Production is the season's half-PPR points (``SCORING``) from the play file; a prospect needs ``MIN_POINTS`` to be
  on the seed (a role, not a cameo). ``seed_rank`` orders the whole seed by points, ``seed_pos_rank`` within the
  position; ``ppg`` is points per game played (games = distinct games with a stat row).
* **Touchdown passes** (``td_flags``, ``TD_RULE`` 2): the play file names one scorer per play — the receiver on some
  touchdown passes, the passer on the others — so both the passer and the receiver are credited when the play is a
  completed pass and the scorer is either of them. Receptions and receiving yards are on every completion row,
  scoring or not. Checked against ESPN's play-by-play (``VALIDATION``; scripts/prospects_validate.py): the first rule
  (the scorer only) had kept 36% of receiving and 62% of passing touchdowns.
* Games are the distinct games with a stat row of his (a carry, a catch, a pass): a game he played without one is not
  counted, so ``games`` is a floor and ``ppg`` a ceiling for a player with empty games.
* One roster row per athlete id. The file lists a transfer on both rosters (seven athletes in 2026): the row kept is
  the school his stat rows are for (``stat_team``, the team on most of them); with no such row, the first.
* The level (FBS / FCS / other) is the school's conference in the play file; a school with no row has none.
"""

from __future__ import annotations

import logging
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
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
          "td_rule": 2,                      # = TD_RULE: written to prospects.seed_runs.source, so the page knows the seed's rule
          "attribution": "College rosters and play data from cfbfastR-data (sportsdataverse), CC BY 4.0",
          "files": ["rosters/parquet/rosters_<season>.parquet", "player_stats/csv/player_stats_<season>.csv"]}
POSITIONS = ("QB", "RB", "WR", "TE")
YEAR_WORDS = {1: "FR", 2: "SO", 3: "JR", 4: "SR"}
ELIGIBLE = {2: "if redshirted", 3: "yes", 4: "yes"}     # three seasons out of high school: juniors, seniors, redshirt sophomores
MIN_POINTS = 25.0
SCORING = {"pass_yds": 0.04, "pass_td": 4.0, "pass_int": -2.0, "rush_yds": 0.1, "rush_td": 6.0,
           "rec": 0.5, "rec_yds": 0.1, "rec_td": 6.0}
SCORING_WORDS = "half-PPR: 0.04 per passing yard, 4 per passing touchdown, −2 per interception, 0.1 per rushing or receiving yard, 6 per touchdown, 0.5 per catch"
FBS = frozenset({"ACC", "American Athletic", "Big 12", "Big Ten", "Conference USA", "FBS Independents", "Mid-American",
                 "Mountain West", "Pac-12", "SEC", "Sun Belt"})
FCS = frozenset({"Big Sky", "Coastal Athletic", "FCS Independents", "Ivy", "MEAC", "MVFC", "NEC", "OVC", "Patriot",
                 "Pioneer", "Southern", "Southland", "SWAC", "UAC"})
TD_RULE = 2                                  # the touchdown attribution the seed was written with (td_flags)
# What was checked, when, on what — a dated record, never a default (docs/DYNASTY.md § 4b "Validation").
VALIDATION = {
    "date": "2026-12-17", "season": 2026, "td_rule": TD_RULE,
    "against": "ESPN play-by-play (sportsdataverse-data release espn_cfb_pbp), joined on game id and ESPN athlete id",
    "script": "scripts/prospects_validate.py",
}
CAVEATS = [
    "The seed order is production, not talent: a senior with 1,200 yards at a small school sits above a junior who "
    "shared a backfield at a big one.",
    "Touchdown passes: the play file names one scorer per play (the receiver or the passer), so we credit both on a "
    "completed pass. Checked against ESPN's play-by-play for the games both sources cover; a game ESPN's file does "
    "not have (most lower-division games) could not be checked.",
    "Games are the games with a carry, a catch or a pass of his: a game he played without one is not counted, so "
    "points per game can run high for a part-time player.",
    "Sophomores are on the board only because a redshirt sophomore may declare; the roster file does not say who "
    "redshirted, and nobody's declaration is in the data.",
    "Every division is in: the level column (FBS, FCS, other) is the school's conference.",
]
# the seed as first shipped (TD_RULE 1): shown while the table still holds numbers written with it
CAVEATS_TD_RULE_1 = [
    CAVEATS[0],
    "Touchdown passes are undercounted on this seed, for receivers and for passers: the play file names one scorer "
    "per play, and this seed credited only him. Checked against ESPN's play-by-play, about a third of receiving "
    "touchdowns and two thirds of passing touchdowns are here; catches, yards and rushing touchdowns are complete. "
    "The next seed run credits both.",
    *CAVEATS[2:],
]


def caveats_for(td_rule: int | None) -> list[str]:
    """The caveats that are true of a seed written with ``td_rule`` (None: a run from before the rule was recorded)."""
    return list(CAVEATS if (td_rule or 1) >= TD_RULE else CAVEATS_TD_RULE_1)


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
    games: int
    pass_cmp: int
    pass_att: int
    pass_yds: int
    pass_td: int
    pass_int: int
    rush_att: int
    rush_yds: int
    rush_td: int
    rec: int
    rec_yds: int
    rec_td: int
    points: float
    ppg: float | None
    seed_rank: int = 0
    seed_pos_rank: int = 0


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


def td_flags():
    """(rushing, receiving, passing) touchdown flags of a play row, as polars expressions.

    The play file has ONE ``touchdown_player_id`` per play. On a touchdown pass it names the receiver on some rows and
    the passer on others (2026 file, 17 Dec 2026: of 4,872 touchdown rows with both a completion and a reception, the
    receiver on 1,801, the passer on 3,070, someone else on 1) — so counting a receiving touchdown only where the scorer is the receiver
    (``TD_RULE`` 1, the seed as first shipped) kept about a third of them, and counting a passing touchdown only where
    the scorer is the passer kept about two thirds. ``TD_RULE`` 2: a completed pass (both ids on the row) with a
    touchdown credited to either of the two is a touchdown pass for BOTH. A touchdown credited to anyone else on the
    row (a lateral, a fumble recovered in the end zone) is neither's. scripts/prospects_validate.py checks the rule
    against ESPN's play-by-play, game by game.
    """
    import polars as pl

    td, rush = pl.col("touchdown_player_id"), pl.col("rush_player_id")
    rec, cmp_ = pl.col("reception_player_id"), pl.col("completion_player_id")
    is_td = td.is_not_null()
    both = rec.is_not_null() & cmp_.is_not_null()
    td_pass = is_td & both & ((td == rec) | (td == cmp_)).fill_null(False)
    rec_td = td_pass | (is_td & cmp_.is_null() & (td == rec).fill_null(False))        # the receiver alone on the row
    pass_td = td_pass | (is_td & rec.is_null() & (td == cmp_).fill_null(False))       # the passer alone on the row
    rush_td = is_td & (td == rush).fill_null(False)
    return rush_td, rec_td, pass_td


def aggregate(stats_path: Path):
    """One row per athlete id with the season's counting stats and games, from the play-level file (polars)."""
    import polars as pl

    s = pl.read_csv(stats_path, infer_schema_length=0, null_values=["NA", ""])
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

    rush_td, rec_td, pass_td = td_flags()
    rush = per("rush_player_id", rush_att=pl.len(), rush_yds=num("rush_yds").sum(), rush_td=rush_td.sum())
    rec = per("reception_player_id", rec=pl.len(), rec_yds=num("reception_yds").sum(), rec_td=rec_td.sum())
    cmp_ = per("completion_player_id", pass_cmp=pl.len(), pass_yds=num("completion_yds").sum(), pass_td=pass_td.sum())
    inc = per("incompletion_player_id", pass_inc=pl.len())
    ints = per("interception_thrown_player_id", pass_int=pl.len())
    # games: every game the athlete has any offensive stat row in
    ids = pl.concat([s.select(pl.col(c).alias("athlete_id"), "game_id", "team").filter(pl.col("athlete_id").is_not_null())
                     for c in ("rush_player_id", "reception_player_id", "completion_player_id",
                               "incompletion_player_id", "interception_thrown_player_id")])
    games = ids.group_by("athlete_id").agg(pl.col("game_id").n_unique().alias("games"))
    # the school his rows are for (a transfer is on two rosters; a stray row carries the opponent's name): the modal team
    stat_team = (ids.group_by("athlete_id", "team").len().sort(["len", "team"], descending=[True, False])
                 .unique(subset=["athlete_id"], keep="first", maintain_order=True)
                 .select("athlete_id", pl.col("team").alias("stat_team")))
    out = games.join(stat_team, on="athlete_id", how="left")
    for part in (rush, rec, cmp_, inc, ints):
        out = out.join(part, on="athlete_id", how="left")
    out = (out.with_columns(pl.exclude("athlete_id", "stat_team").fill_null(0))
           .with_columns((pl.col("pass_cmp") + pl.col("pass_inc")).alias("pass_att")))
    confs = s.select("team", "conference").unique(subset=["team"], keep="first")
    return out, confs


def build(rosters_path: Path, stats_path: Path, *, season: int, min_points: float = MIN_POINTS) -> list[Prospect]:
    """The seed: eligible QB/RB/WR/TE with at least ``min_points``, ranked by points (then yards, then name)."""
    import polars as pl

    r = pl.read_parquet(rosters_path)
    r = (r.filter(pl.col("position").is_in(list(POSITIONS)) & pl.col("year").is_in(list(ELIGIBLE)))
         .with_columns(pl.col("athlete_id").cast(pl.Utf8)).with_row_index("_row"))
    stats, confs = aggregate(stats_path)
    j = (r.join(stats, on="athlete_id", how="inner")
         .with_columns((pl.col("team") != pl.col("stat_team")).fill_null(True).alias("_elsewhere"))
         .sort(["_elsewhere", "_row"]).unique(subset=["athlete_id"], keep="first", maintain_order=True)
         .join(confs, on="team", how="left"))
    out: list[Prospect] = []
    for d in j.iter_rows(named=True):
        counts = {k: int(d.get(k) or 0) for k in ("pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att",
                                                   "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "games")}
        pts = points_of(counts)
        if pts < min_points:
            continue
        first = str(d.get("first_name") or "").strip()
        last = str(d.get("last_name") or "").strip()
        conf = d.get("conference")
        out.append(Prospect(
            athlete_id=str(d["athlete_id"]), first_name=first, last_name=last, name=(first + " " + last).strip(),
            position=str(d["position"]), school=str(d.get("team") or ""), conference=conf, level=level_of(conf),
            year=int(d["year"]), year_word=YEAR_WORDS[int(d["year"])], eligible=ELIGIBLE[int(d["year"])],
            height_in=int(d["height"]) if d.get("height") is not None else None,
            weight_lb=int(d["weight"]) if d.get("weight") is not None else None,
            headshot_url=d.get("headshot_url") or None, season=season, points=pts,
            ppg=round(pts / counts["games"], 2) if counts["games"] else None, **counts))
    out.sort(key=lambda p: (-p.points, -(p.pass_yds + p.rush_yds + p.rec_yds), p.last_name, p.first_name, p.athlete_id))
    by_pos: dict[str, int] = {}
    for i, p in enumerate(out, 1):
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
