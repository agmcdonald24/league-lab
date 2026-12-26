"""The backfield split (bs1.0; docs/METRICS.md § "The backfield split"): how a running back's share of his team's work
compares between two stated sets of games. Numbers about the past — no verdict, no cause, no forecast; it changes
nothing in ``roles.role_change``, the Usage tiles or a projection.

Pure functions on frames (the API runs the SQL below). Every share is a **summed count over a summed count** for the
same games, never a mean of weekly percentages, and both counts travel with it. The denominators are separate and named:
the team's rushes, its running backs' rushes, its credited targets, its pass attempts, its red-zone rushes and its
offensive snaps. Team totals come from ``fct_team_game`` (AGENTS rule 4). Two have no column there: the running backs'
rushes (the RB / FB rows' carries, the Stats table's own ``team_rb_carries``) and the team's offensive snaps (the snap
leader's snaps / his snap share, rounded: ``int_pn_team_game``'s rule).

**Unknown is not zero.** ``game_status`` says what the feeds can tell apart for one team game:

* ``played``      an offensive snap, a rush, a target (or a pass, a kick) on record; ``zero`` marks a game he played
  without a rush or a target: a real zero;
* ``dnp``         a game row with 0 offensive snaps: dressed, not used on offense;
* ``inactive``    no game row, on the week's inactive list (weekly roster ``INA``);
* ``reserve``     no game row, on a reserve list (``RES`` / ``PUP`` / ``NON`` / ``SUS``; never said why on the page);
* ``off_roster``  no game row, with the team but not on its active roster (practice squad, released …);
* ``not_on_team`` no game row and not on this team's weekly roster (``other_team`` when a row has him elsewhere);
* ``unavailable`` on the active roster with no game row, a row without a snap count or any count, or no roster for the
  week: whether he took a snap is not known. Never read as a zero.

A bye is a week without a team game: never one of the games.

Two bases, both labelled. **His own rows** (``metrics``) count the games he played, the Player Stats rule, so the same
weeks there give the same share. **The backs' table** (``backs``) counts every team game of the range for every back,
games he missed included, so teammates share one denominator; a game with unknown participation leaves a back's count
unknown unless the feed credits every team rush (or target) of that game to somebody, in which case his is 0.
"""

from __future__ import annotations

import math

import pandas as pd

VERSION = "bs1.0"
BACKFIELD = ("RB", "FB")
RANGE_GAMES = 3                      # the default ranges: the last three team games against the three before
MIN_GAMES = 3                        # fewer games on a side: a small sample
MIN_DEN = 20                         # a smaller denominator on a side: a small sample
MIN_MISSED = 2                       # a return to play follows at least this many missed team games
MODES = ("team_weeks", "appearances", "return", "split")

# key, what he did, out of what; the order on the page
METRICS = (
    ("rush_share", "carries", "team_carries", "Rushes", "of team rushes"),
    ("rb_rush_share", "carries", "rb_carries", "Rushes", "of RB rushes"),
    ("target_share", "targets", "team_targets", "Targets", "of credited targets"),
    ("target_attempt_share", "targets", "team_attempts", "Targets", "of team pass attempts"),
    ("rz_rush_share", "rz_carries", "team_rz_carries", "Red-zone rushes", "of team red-zone rushes"),
    ("snap_share", "snaps", "team_snaps", "Snaps", "of team offensive snaps"),
)
STATUS_WORDS = {
    "played": "Played",
    "dnp": "Did not play (0 offensive snaps)",
    "inactive": "Inactive",
    "reserve": "On a reserve list",
    "off_roster": "Not on the active roster",
    "not_on_team": "Not on this team",
    "other_team": "With another team",
    "unavailable": "Participation unavailable",
}
RESERVE = ("RES", "PUP", "NON", "SUS")
MISSED = ("inactive", "reserve")     # what counts toward a return: the feed says he was not in uniform
ABSENT = ("dnp", "inactive", "reserve", "off_roster", "not_on_team", "other_team")   # known not to have had a snap

# ------------------------------------------------------------------------------------------------ the SQL the API runs
# params: team, team, season, team
GAMES_SQL = """select g.week, g.game_id, g.is_final, g.home_team = %s as is_home, g.home_team, g.away_team,
                      t.game_id is not null as has_stats, t.carries as team_carries, t.targets as team_targets,
                      t.attempts as team_attempts, t.red_zone_carries as team_rz_carries
               from analytics.dim_game as g
               left join analytics.fct_team_game as t on t.game_id = g.game_id and t.team = %s
               where g.season = %s and g.season_type = 'REG' and %s in (g.home_team, g.away_team)
               order by g.week"""
ROW_COLS = ("p.gsis_id, p.player_name, p.position, p.team, p.week, p.game_id, p.played, p.snaps_known, p.offense_snaps, "
            "p.offense_snap_pct, p.carries, p.targets, p.red_zone_carries as rz_carries")
# the team's backs, and every row of his own (an earlier team's games are his, not this backfield's)
ROWS_SQL = f"""select {ROW_COLS} from analytics.fct_player_game as p
               where p.season = %s and p.season_type = 'REG' and p.position = any(%s) and (p.team = %s or p.gsis_id = %s)
               order by p.week"""
# per team game, over every player row: the credited rushes and targets, the backs' rushes, the snap leader's team snaps
SUMS_SQL = """select p.game_id, sum(p.carries) as credited_carries, sum(p.targets) as credited_targets,
                     sum(p.carries) filter (where p.position = any(%s)) as rb_carries,
                     (array_agg(round(p.offense_snaps::numeric / p.offense_snap_pct::numeric)
                                order by p.offense_snaps desc, p.offense_snap_pct desc)
                      filter (where p.offense_snaps > 0 and p.offense_snap_pct > 0))[1] as team_snaps
              from analytics.fct_player_game as p
              where p.season = %s and p.season_type = 'REG' and p.team = %s
              group by p.game_id"""
ROSTER_SQL = """select gsis_id, full_name, week, team, position, roster_status from analytics.player_team_history
                where season = %s and season_type = 'REG' and (gsis_id = %s or (team = %s and position = any(%s)))"""
# the team of his latest roster week or game this season
TEAM_SQL = """select team from (
                select week, team, 1 as pick from analytics.fct_player_game
                where gsis_id = %s and season = %s and season_type = 'REG'
                union all
                select week, team, 0 from analytics.player_team_history
                where gsis_id = %s and season = %s and season_type = 'REG' and team is not null) as x
              order by week desc, pick desc limit 1"""


# ---------------------------------------------------------------------------------------------------------- helpers
class BadSplit(ValueError):
    """A split the season's games cannot make (the API answers 400 with the words)."""


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _count(v) -> int | None:
    f = _num(v)
    return None if f is None else int(round(f))


def _yes(v) -> bool:
    return v is not None and not (isinstance(v, float) and math.isnan(v)) and v is not pd.NA and bool(v)


def _records(df: pd.DataFrame) -> list[dict]:
    return [] if df is None or df.empty else df.to_dict("records")


def weeks_words(weeks: list[int]) -> str:
    """"Weeks 8, 9, 11, 12", "Weeks 13–15", "Week 7": runs of three or more collapse."""
    ws = sorted({int(w) for w in weeks})
    if not ws:
        return "no weeks"
    runs: list[list[int]] = []
    for w in ws:
        if runs and w == runs[-1][-1] + 1:
            runs[-1].append(w)
        else:
            runs.append([w])
    parts = [p for r in runs for p in ([f"{r[0]}–{r[-1]}"] if len(r) > 2 else [str(w) for w in r])]
    return f"Week{'s' if len(ws) > 1 else ''} {', '.join(parts)}"


def pp_words(delta: float | None) -> str:
    """A difference in percentage points, signed: "+4.2 pp", "−8.5 pp", "0.0 pp"."""
    if delta is None:
        return "—"
    r = round(delta, 1)
    return f"{'+' if r > 0 else '−' if r < 0 else ''}{abs(r):.1f} pp"


# ------------------------------------------------------------------------------------------ one player, one team game
def game_status(row: dict | None, roster: dict | None, roster_known: bool, team: str) -> str:
    """What is known about a player and one of ``team``'s games (the module's list). ``row``: his game row that week;
    ``roster``: his weekly-roster row; ``roster_known``: this team's roster for the week is loaded."""
    if row is not None:
        if row["team"] != team:
            return "other_team"
        if _yes(row.get("played")):
            return "played"
        return "dnp" if _yes(row.get("snaps_known")) and _count(row.get("offense_snaps")) == 0 else "unavailable"
    if roster is None:
        return "not_on_team" if roster_known else "unavailable"
    if roster.get("team") != team:
        return "other_team"
    code = str(roster.get("roster_status") or "")
    if code == "ACT" or not code:
        return "unavailable"
    return "inactive" if code == "INA" else "reserve" if code in RESERVE else "off_roster"


def _counts(row: dict | None, status: str, game: dict, team_snaps: int | None) -> dict:
    """His counts in the game: null when not on record. A played game with no rush has no red-zone rush either (the
    play-by-play row the count comes from does not exist then)."""
    if status not in ("played", "dnp") or row is None:
        return {"carries": None, "targets": None, "rz_carries": None, "snaps": None, "snap_pct": None}
    carries, rz = _count(row.get("carries")), _count(row.get("rz_carries"))
    known = _yes(row.get("snaps_known"))
    snaps, pct = (_count(row.get("offense_snaps")), _num(row.get("offense_snap_pct"))) if known else (None, None)
    if rz is None and carries == 0 and game["team_rz_carries"] is not None:
        rz = 0
    if snaps and pct and team_snaps and abs(snaps / team_snaps - pct) > 0.02:
        snaps = None                     # the count and the published share disagree: no summed share from it
    return {"carries": carries, "targets": _count(row.get("targets")), "rz_carries": rz, "snaps": snaps, "snap_pct": pct}


class Backfield:
    """One team's season: its completed games with numbers, and every back's line and status in each."""

    def __init__(self, gsis: str, team: str, games: pd.DataFrame, rows: pd.DataFrame, sums: pd.DataFrame,
                 roster: pd.DataFrame, through: int | None = None):
        self.gsis, self.team = gsis, team
        per = {r["game_id"]: r for r in _records(sums)}
        sched = sorted(_records(games), key=lambda g: int(g["week"]))
        if through is not None:
            sched = [g for g in sched if int(g["week"]) <= through]
        self.games: list[dict] = []
        self.pending: list[int] = []         # final, and the team's numbers are not in yet
        for g in sched:
            final = g.get("is_final")
            if not _yes(g.get("has_stats")):
                if _yes(final):
                    self.pending.append(int(g["week"]))
                continue
            if final is not None and not pd.isna(final) and not final:
                continue                     # under way: not a completed team week
            s = per.get(g["game_id"], {})
            tc, tt = _count(g.get("team_carries")), _count(g.get("team_targets"))
            home = _yes(g.get("is_home"))
            self.games.append({
                "week": int(g["week"]), "game_id": g["game_id"], "is_home": home,
                "opponent": g["away_team"] if home else g["home_team"],
                "team_carries": tc, "team_targets": tt, "team_attempts": _count(g.get("team_attempts")),
                "team_rz_carries": _count(g.get("team_rz_carries")), "rb_carries": _count(s.get("rb_carries")),
                "team_snaps": _count(s.get("team_snaps")),
                # every team rush / target is credited to a listed player: one not listed had none
                "all_carries": tc is not None and _count(s.get("credited_carries")) == tc,
                "all_targets": tt is not None and _count(s.get("credited_targets")) == tt})
        self.weeks = [g["week"] for g in self.games]
        first, last = (self.weeks[0], self.weeks[-1]) if self.weeks else (0, -1)
        self.byes = [w for w in range(first, last + 1) if w not in {int(g["week"]) for g in sched}]
        rrows, rost = _records(rows), _records(roster)
        self._row = {(r["gsis_id"], int(r["week"])): r for r in rrows}
        self._ros = {(r["gsis_id"], int(r["week"])): r for r in rost}
        self._ros_weeks = {int(r["week"]) for r in rost if r.get("team") == team and r.get("position") in BACKFIELD}
        self.names: dict[str, str] = {r["gsis_id"]: r["full_name"] for r in rost if isinstance(r.get("full_name"), str)}
        for r in rrows:
            if isinstance(r.get("player_name"), str):
                self.names[r["gsis_id"]] = r["player_name"]
        ids = {r["gsis_id"] for r in rrows if r["team"] == team} | {gsis}
        self.log: dict[str, dict[int, dict]] = {i: {g["week"]: self._line(i, g) for g in self.games} for i in ids}

    def _line(self, gid: str, g: dict) -> dict:
        w = g["week"]
        row = self._row.get((gid, w))
        st = game_status(row, self._ros.get((gid, w)), w in self._ros_weeks, self.team)
        c = _counts(row, st, g, g["team_snaps"])
        return {"week": w, "status": st, "zero": st == "played" and c["carries"] == 0 and c["targets"] == 0, **c}

    def played(self, gid: str, weeks: list[int]) -> list[int]:
        return [w for w in weeks if self.log[gid][w]["status"] == "played"]

    # -------------------------------------------------------------------------------------------- the two ranges
    def returns(self) -> list[dict]:
        """Every return to play on the team, the latest first: a back's first game with a snap (or a rush or a target)
        after ``MIN_MISSED`` or more team games the feed lists him inactive or on a reserve list for, on the team
        throughout. ``before``: the team games in between; ``after``: from his return up to his next such absence."""
        out = []
        for gid in self.log:
            mine: list[dict] = []
            gap: list[int] = []
            prev = None
            for w in self.weeks:
                if self.log[gid][w]["status"] != "played":
                    gap.append(w)
                    continue
                st = [self.log[gid][x]["status"] for x in gap]
                if sum(s in MISSED for s in st) >= MIN_MISSED and not {"not_on_team", "other_team"} & set(st):
                    if mine:
                        mine[-1]["after"] = [x for x in mine[-1]["after"] if x < gap[0]]
                    mine.append({"gsis_id": gid, "player_name": self.names.get(gid), "week": w, "previous_week": prev,
                                 "missed": sum(s in MISSED for s in st), "before": list(gap),
                                 "after": [x for x in self.weeks if x >= w]})
                gap, prev = [], w
            out.extend(mine)
        return sorted(out, key=lambda e: (-e["week"], e["gsis_id"] != self.gsis, str(e["player_name"])))

    def ranges(self, mode: str, week: int | None = None, back: str | None = None) -> tuple[list[int], list[int], dict]:
        """(the earlier weeks, the later weeks, what was chosen) for a mode; ``BadSplit`` when the choice is not one.
        ``return`` without a pick is the team's latest (his own when two came back the same week)."""
        ws, n = self.weeks, RANGE_GAMES
        if mode == "team_weeks":
            return ws[-2 * n:-n], ws[-n:], {}
        if mode == "appearances":
            p = self.played(self.gsis, ws)
            return p[-2 * n:-n], p[-n:], {}
        if mode == "split":
            if len(ws) < 2:
                return [], list(ws), {"week": None}
            w = week if week is not None else ws[-n] if len(ws) > n else ws[-1]
            if not ws[0] < w <= ws[-1]:
                raise BadSplit(f"The split week is after Week {ws[0]} and no later than Week {ws[-1]}.")
            return [x for x in ws if x < w], [x for x in ws if x >= w], {"week": int(w)}
        hit = next((e for e in self.returns() if (back is None or e["gsis_id"] == back) and (week is None or e["week"] == week)), None)
        if hit is None:
            raise BadSplit("No return to play like that in this team's season.")
        return hit["before"], hit["after"], {"week": hit["week"], "back": hit["gsis_id"]}

    # ------------------------------------------------------------------------------------------------ the counts
    def _cell(self, gid: str, weeks: list[int], num: str, den: str, every_game: bool) -> dict:
        """The summed count over the summed denominator. ``every_game``: the backs' basis (each game of the range counts,
        a known absence adds 0, an unknown one leaves the count unknown); else the games he played. A game without its
        denominator is in neither; a played game without his count is in neither on his own basis (``unknown`` lists
        both)."""
        gs = {g["week"]: g for g in self.games}
        total_n, total_d, used, unknown = 0, 0, [], []
        blank = False
        for w in weeks:
            line, d = self.log[gid][w], gs[w][den]
            v, st = line[num], line["status"]
            if not every_game and st != "played":
                continue
            if d is None:
                unknown.append(w)
                continue
            if every_game and v is None:
                if st in ABSENT:
                    v = 0
                elif st == "unavailable" and num != "snaps" and gs[w]["all_targets" if num == "targets" else "all_carries"]:
                    v = 0
                else:
                    blank = True
                    unknown.append(w)
            elif v is None:
                unknown.append(w)
                continue
            total_n += v or 0
            total_d += d
            used.append(w)
        n = None if blank or not used else total_n
        den_v = total_d if used else None
        return {"num": n, "den": den_v, "share": n / den_v if n is not None and den_v else None, "games": len(used),
                "weeks": used, "unknown_weeks": unknown}

    def compare(self, gid: str, before: list[int], after: list[int], every_game: bool = False) -> list[dict]:
        out = []
        for key, num, den, label, of in METRICS:
            a, b = (self._cell(gid, w, num, den, every_game) for w in (before, after))
            delta = 100 * (b["share"] - a["share"]) if a["share"] is not None and b["share"] is not None else None
            out.append({"key": key, "label": label, "of": of, "before": a, "after": b, "delta_pp": delta,
                        "delta_words": pp_words(delta),
                        "small": any(c["share"] is not None and (c["games"] < MIN_GAMES or c["den"] < MIN_DEN) for c in (a, b))})
        return out

    def side(self, gid: str, weeks: list[int]) -> dict:
        """The range as one back lived it: the team games, the ones he played, and each other one with its status."""
        p = self.played(gid, weeks)
        return {"weeks": weeks, "team_games": len(weeks), "played": len(p), "weeks_played": p,
                "not_played": [{"week": w, "status": self.log[gid][w]["status"],
                                "words": STATUS_WORDS[self.log[gid][w]["status"]]} for w in weeks if w not in p]}

    def backs(self, before: list[int], after: list[int]) -> list[dict]:
        """Every back who played in either range (and him), over the same team games; the most rushes and targets first."""
        out = []
        for gid in self.log:
            sides = {"before": self.side(gid, before), "after": self.side(gid, after)}
            if gid != self.gsis and not sides["before"]["played"] and not sides["after"]["played"]:
                continue
            ms = self.compare(gid, before, after, every_game=True)
            work = sum((m[s]["num"] or 0) for m in ms if m["key"] in ("rush_share", "target_share") for s in ("before", "after"))
            out.append({"gsis_id": gid, "player_name": self.names.get(gid), "is_him": gid == self.gsis, **sides,
                        "metrics": ms, "_work": work})
        out.sort(key=lambda b: (-b["_work"], str(b["player_name"])))
        return [{k: v for k, v in b.items() if k != "_work"} for b in out]


# ---------------------------------------------------------------------------------------------------- the answer
def _notes(bf: Backfield, mode: str, before: list[int], after: list[int], sides: dict) -> list[str]:
    """What the ranges leave out, in words: never a silent gap."""
    out = []
    if mode in ("team_weeks", "appearances"):
        what = "team games" if mode == "team_weeks" else "appearances for this team"
        if len(before) + len(after) < 2 * RANGE_GAMES:
            out.append(f"{len(before) + len(after)} completed {what} this season: fewer than {2 * RANGE_GAMES}, so a "
                       "range is short. Nothing was filled in.")
    if mode == "appearances":
        for name, ws in (("last", after), ("earlier", before)):
            gap = [w for w in bf.weeks if ws and ws[0] < w < ws[-1] and w not in ws]
            if gap:
                out.append(f"His {name} {len(ws)} appearances run from Week {ws[0]} to Week {ws[-1]}: his team also "
                           f"played in {weeks_words(gap)}, without him or with his participation unknown.")
        since = [w for w in bf.weeks if after and w > after[-1]]
        if since:
            out.append(f"His team has played since, in {weeks_words(since)}: none of those games counts here.")
    unknown = sorted(x["week"] for s in sides.values() for x in s["not_played"] if x["status"] == "unavailable")
    if unknown:
        out.append(f"{weeks_words(unknown)}: on the roster, no game line in the feed. Whether he played is unknown, so "
                   "it is not counted as a zero.")
    if bf.pending:
        out.append(f"{weeks_words(bf.pending)}: final, and its numbers are not in yet.")
    return out


def _sentence(m: dict) -> str | None:
    a, b = m["before"], m["after"]
    if a["share"] is None or b["share"] is None:
        return None
    noun = m["of"].removeprefix("of ")
    return (f"{m['label']}: {a['num']} of {a['den']} {noun} in {weeks_words(a['weeks'])}, {b['num']} of {b['den']} in "
            f"{weeks_words(b['weeks'])} ({m['delta_words']}).")


def backfield(gsis: str, team: str, games: pd.DataFrame, rows: pd.DataFrame, sums: pd.DataFrame, roster: pd.DataFrame, *,
              mode: str = "team_weeks", week: int | None = None, back: str | None = None,
              through: int | None = None) -> dict:
    """The whole answer for one back: the two ranges, his shares, every back's over the same games, the game log, the
    returns to play that can be chosen."""
    if mode not in MODES:
        raise BadSplit(f"mode is one of {', '.join(MODES)}")
    bf = Backfield(gsis, team, games, rows, sums, roster, through)
    before, after, choice = bf.ranges(mode, week, back)
    sides = {"before": bf.side(gsis, before), "after": bf.side(gsis, after)}
    metrics = bf.compare(gsis, before, after)
    thin = [n for n in (sides["before"]["played"], sides["after"]["played"]) if n < MIN_GAMES]
    by_week = {g["week"]: g for g in bf.games}
    log = [{**{k: g[k] for k in ("week", "opponent", "is_home", "team_carries", "rb_carries", "team_targets",
                                 "team_attempts", "team_rz_carries", "team_snaps")},
            **{k: v for k, v in bf.log[gsis][w].items() if k != "week"},
            "words": ("Played, no rush or target" if bf.log[gsis][w]["zero"] else STATUS_WORDS[bf.log[gsis][w]["status"]])}
           for w, g in by_week.items()]
    log += [{"week": w, "status": "bye", "words": "Bye"} for w in bf.byes]
    return {
        "team": team, "mode": mode, "choice": choice, "through_week": bf.weeks[-1] if bf.weeks else None,
        "split_weeks": bf.weeks[1:], "sides": sides, "metrics": metrics,
        "small": bool(thin), "small_words": (f"Small sample: he played {sides['before']['played']} of "
                                             f"{sides['before']['team_games']} and {sides['after']['played']} of "
                                             f"{sides['after']['team_games']} games" if thin else None),
        "summary": [s for s in (_sentence(m) for m in metrics
                                if m["key"] in ("rush_share", "target_share")) if s],
        "backs": bf.backs(before, after), "games": sorted(log, key=lambda g: g["week"]), "returns": bf.returns(),
        "notes": _notes(bf, mode, before, after, sides), "version": VERSION}
