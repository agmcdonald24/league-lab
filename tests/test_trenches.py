"""TR-1: In the Trenches (league_lab.trenches; docs/TRENCHES.md). The release checks on a made-up 32-team league: no
database, no network. The real weeks are in api/tests/test_trenches.py and docs/trenches/COVERAGE.md."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

from league_lab import trenches as T
from league_lab.teams import NFL_TEAMS

ROOT = Path(__file__).resolve().parents[1]
TEAMS = sorted(NFL_TEAMS)
SEASON, WEEK = 2026, 7                       # six played weeks, then the target
SUNDAY = pd.Timestamp("2026-10-25T17:00:00Z")
BEFORE = SUNDAY - pd.Timedelta(hours=4)
FRONT = {"LDE": 60, "LDT": 55, "NT": 50, "RDE": 60}
LINE = ("LT", "LG", "C", "RG", "RT")


class League:
    """Every team: a line, a 4-3 front and two backs, all healthy. The tests change rows, then ``build``."""

    def __init__(self, weeks: int = WEEK, bye: str | None = None) -> None:
        self.games, self.players, self.chart, self.week = [], [], [], {}
        for w in range(1, weeks + 1):
            k = SUNDAY + pd.Timedelta(weeks=w - WEEK)
            for i in range(16):
                a, b = TEAMS[i], TEAMS[16 + (i + w) % 16]
                if bye and w == WEEK and bye in (a, b):
                    continue
                for t, o, home in ((a, b, True), (b, a, False)):
                    self.team_game(w, f"{SEASON}_{w:02d}_{b}_{a}", t, o, home, k)
        for t in TEAMS:
            for pos in (*LINE, "OL6", *FRONT, "DT3", "RB1", "RB2"):
                group = "OL" if pos in (*LINE, "OL6") else "RB" if pos.startswith("RB") else "DL"
                self.week[f"{t}-{pos}"] = {
                    "gsis_id": f"{t}-{pos}", "player_name": f"{t} {pos}", "espn_id": f"e-{t}-{pos}", "headshot_url": None,
                    "position": group, "depth_chart_position": "DT" if "T" in pos and group == "DL" else pos, "roster_team": t,
                    "roster_week": WEEK, "roster_status": "ACT", "roster_status_detail": "A01", "on_newest_file": True,
                    "on_report": False, "report_team": None, "report_status": None, "practice_status": None, "injury": None}

    def team_game(self, w, gid, t, o, home, k):
        done = w < WEEK
        self.games.append({
            "season": SEASON, "week": w, "game_id": gid, "team": t, "opponent": o, "is_home": home, "kickoff_at": k, "is_final": done,
            **{f"{p}{c}": (n if done else None) for p in ("", "def_") for c, n in
               (("rush_n", 25), ("rush_epa_n", 24), ("rush_success_n", 10), ("rush_yards_n", 25), ("rush_stuff_n", 5))},
            "rz_rush_n": 4 if done else None, "offense_snaps": 65 if done else None, "def_player_snaps": 230 if done else None,
            "def_player_snaps_unmapped": 0 if done else None, "snaps_fetched_at": k + pd.Timedelta(days=1) if done else None,
            "chart_at": k - pd.Timedelta(hours=10), "report_rows": 6, "report_designations": 2,
            "report_fetched_at": k - pd.Timedelta(hours=8), "roster_fetched_at": k - pd.Timedelta(hours=8)})
        for r, pos in enumerate((*LINE, *FRONT)):
            self.list(gid, w, t, f"{t}-{pos}", f"{pos}:1", k)
            if done:
                self.play(gid, w, t, f"{t}-{pos}", "OL" if r < 5 else "DEF", 65 if r < 5 else None, FRONT.get(pos))
        self.list(gid, w, t, f"{t}-OL6", "LT:2|LG:2|C:2|RG:2|RT:2", k)
        self.list(gid, w, t, f"{t}-DT3", "LDT:2", k)
        if done:
            self.play(gid, w, t, f"{t}-DT3", "DEF", None, 5)
            self.play(gid, w, t, f"{t}-RB1", "RB", 40, None, 15, 3)
            self.play(gid, w, t, f"{t}-RB2", "RB", 25, None, 8, 1)

    def list(self, gid, w, t, key, slots, k):
        self.chart.append({"week": w, "game_id": gid, "team": t, "player_key": key, "player_name": key, "espn_id": f"e-{key}",
                           "chart_at": k - pd.Timedelta(hours=10), "slots": slots, "base": "4-3"})

    def play(self, gid, w, t, key, unit, off, dfn, rushes=0, rz=0):
        pos = {"OL": "OL", "DEF": "DL", "RB": "RB"}[unit]
        self.players.append({"season": SEASON, "week": w, "game_id": gid, "team": t, "gsis_id": key, "player_name": key,
                             "snap_position": pos, "roster_position": pos, "depth_chart_position": pos, "unit": unit,
                             "offense_snaps": off, "defense_snaps": dfn, "rushes": rushes, "rz_rushes": rz})

    def status(self, key, **kw):
        self.week[key].update(kw)

    def report(self, key, status, practice="DNP", injury="Knee"):
        self.status(key, on_report=True, report_team=key.split("-")[0], report_status=status, practice_status=practice, injury=injury)

    def query(self, sql, params=()):
        rows = {T.GAMES_SQL: self.games, T.PLAYERS_SQL: self.players, T.CHART_SQL: self.chart, T.WEEK_SQL: list(self.week.values())}[sql]
        return pd.DataFrame(rows)             # every row, later weeks too: the build itself must not look ahead

    def build(self, now=BEFORE, **kw):
        return T.build(self.query, SEASON, WEEK, now=now, **kw)

    def game(self, team, **kw):
        return next(d for (_g, o), d in self.build(**kw)["details"].items() if o == team)

    def foe(self, team):
        return next(g["opponent"] for g in self.games if g["team"] == team and g["week"] == WEEK)


@pytest.fixture
def lg():
    return League()


# ---- the slate
def test_sixteen_games_both_directions_whatever_the_stories(lg):
    b = lg.build()
    assert len(b["games"]) == 16 and len(b["rows"]) == 32 and len({r["offense"] for r in b["rows"]}) == 32
    for r in b["rows"]:
        d = b["details"][(r["game_id"], r["offense"])]
        assert (d["offense"], d["defense"]) == (r["offense"], r["defense"]) and d["snapshot_id"] == b["snapshot_id"]
    src = (ROOT / "src/league_lab/trenches.py").read_text() + (ROOT / "api/league_lab_api/trenches.py").read_text()
    assert "rb_feature" not in src and "rb_matchups" not in src


def test_a_bye_adds_no_game():
    b = League(bye="DEN").build()
    assert len(b["games"]) == 15 and "DEN" not in {r["offense"] for r in b["rows"]} | {r["defense"] for r in b["rows"]}


# ---- the exposure

@pytest.mark.parametrize("status, out, question", [("questionable", 34.0, 11.0), ("out", 45.0, 0.0), ("active", 34.0, 0.0)])
def test_exposure_counts_are_disjoint_over_one_denominator(status, out, question):
    g = T.exposure([{"snaps": 170, "availability": T.availability("out")}, {"snaps": 55, "availability": T.availability(status)},
                    {"snaps": 275, "availability": T.availability("not_listed")}], 4, [1, 2, 3, 4])
    assert (g["snaps"], g["out_pct"], g["questionable_pct"]) == (500, out, question)
    assert sum(g[b] for b in T.BUCKETS) == 500


def test_no_denominator_is_null_never_zero(lg):
    assert T.pct(0, 0) is None and T.pct(3, None) is None and T.pct(0, 4) == 0
    lg.players = [p for p in lg.players if p["week"] >= WEEK]
    for g in lg.games:
        g["is_final"] = False
    d = lg.game("DEN")
    assert d["front"]["groups"]["interior"]["snaps"] is None and d["front"]["groups"]["interior"]["out_pct"] is None
    assert d["run"]["status"] == "missing" and d["run"]["offense"]["success_pct"] is None and d["line"]["continuity"] is None


# ---- the line
def test_same_five_and_new_absence(lg):
    d = lg.game("DEN")
    assert [p["slot"] for p in d["line"]["projected"]] == list(LINE) and d["line"]["continuity"]["same_five_games"] == 6
    assert d["line"]["opening"]["retained"] == 5 and d["line"]["absent"] == []
    lg.report("DEN-RT", "Out")
    d = lg.game("DEN")
    assert {p["slot"]: p["gsis_id"] for p in d["line"]["projected"]}["RT"] == "DEN-OL6"
    a = d["line"]["absent"][0]
    assert (a["gsis_id"], a["slot"], a["is_new"], a["availability"]["code"]) == ("DEN-RT", "RT", True, "out")
    row = next(r for r in lg.build()["rows"] if r["offense"] == "DEN")
    assert row["has_change"] and row["fact"]["tone"] == "out"


def test_a_lineman_replaced_three_games_ago_is_history_not_news(lg):
    """Weeks 4-6 had OL6 at right tackle; the old one is on injured reserve and no longer listed."""
    for p in lg.players:
        if p["gsis_id"] == "DEN-RT" and p["week"] >= 4:
            p["gsis_id"] = "DEN-OL6"
    lg.chart = [c for c in lg.chart if not (c["player_key"] == "DEN-RT" and c["week"] >= 4)]
    for c in lg.chart:
        if c["player_key"] == "DEN-OL6" and c["week"] >= 4:
            c["slots"] = "RT:1"
    lg.status("DEN-RT", roster_status="RES", roster_status_detail="R01")
    d = lg.game("DEN")
    assert [h["players"][4]["gsis_id"] for h in d["line"]["history"]] == ["DEN-RT", "DEN-OL6", "DEN-OL6", "DEN-OL6"]
    assert d["line"]["continuity"]["same_five_games"] == 3 and d["line"]["absent"] == [] and d["line"]["opening"]["retained"] == 4
    row = next(r for r in lg.build()["rows"] if r["offense"] == "DEN")
    assert not row["has_change"] and row["fact"]["tone"] == "same"


def test_missing_spots_fall_back_to_names(lg):
    lg.chart = [c for c in lg.chart if c["team"] != "DEN"]
    line = lg.game("DEN")["line"]
    assert line["status"] == "names" and line["reason"] and len(line["projected"]) == 5
    assert all(p["slot"] is None for p in line["projected"]) and not any(h["has_slots"] for h in line["history"])


def test_one_player_never_holds_two_spots_and_a_tie_gives_no_spots():
    listed = {"a": {"LT": 1, "RT": 1}, "b": {"LG": 1}, "c": {"C": 1}, "d": {"RG": 1}, "e": {"RT": 2}}
    assert T.assign_slots(list("abcde"), listed)["LT"] == "a" and T.project_five(listed, set())["RT"] == "e"
    tie = {**listed, "e": {"LT": 1, "RT": 1}}
    assert T.assign_slots(list("abcde"), tie) is None
    assert T.project_five({"a": {"LT": 1, "RT": 2}}, set()) == {"LT": "a", "LG": None, "C": None, "RG": None, "RT": None}


# ---- statuses
def _status(row=None, feed=None, report="in", played=False, listed=False, fetched="2026-10-25T09:00:00Z"):
    base = {"roster_team": "DEN", "roster_week": WEEK, "roster_status": "ACT", "on_newest_file": True, "on_report": False}
    return T.resolve_status({**base, **(row or {})}, "DEN", WEEK, {"status": report, "fetched_at": fetched}, listed=listed, played=played,
                            feed=feed, kickoff=SUNDAY)


def test_a_practice_absence_alone_is_never_out(lg):
    dnp = {"on_report": True, "report_team": "DEN", "practice_status": "DNP", "injury": "Ankle"}
    for report in ("in", "practice_only", "pending", "stale"):
        av = _status(dnp, report=report)
        assert not av["confirmed_out"] and av["code"] in ("not_listed", "pending") and av["practice"] == "DNP"


def test_a_missing_report_is_pending_not_healthy(lg):
    assert _status(report="pending")["code"] == "pending" and _status(report="practice_only")["tone"] == "unknown"
    for g in lg.games:
        if g["week"] == WEEK and g["team"] == "DEN":
            g.update(report_rows=0, report_designations=0, report_fetched_at=None)
    d = lg.game("DEN")
    assert d["reports"]["offense"]["status"] == "pending" and d["line"]["projected"][0]["availability"]["tone"] == "unknown"
    assert next(r for r in lg.build()["rows"] if r["offense"] == "DEN")["fact"]["tone"] == "unknown"
    g = next(x for (_i, _t), x in lg.build()["details"].items() if x["defense"] == "DEN")["front"]["groups"]["interior"]
    assert g["unresolved"] == g["snaps"] and g["available"] == 0


def test_roster_moves():
    assert _status({"roster_status": "RES", "roster_status_detail": "R01"})["label"] == "Injured reserve"
    assert _status({"roster_team": "LAC"})["label"] == "Now with LAC" and _status({"roster_team": "LAC"})["confirmed_out"]
    assert _status({"roster_team": "LAC"}, listed=True)["code"] == "not_listed"          # the newer depth chart has him here
    assert _status({"roster_status": "CUT"}, listed=True)["code"] == "left_team"
    dev = _status({"roster_status": "DEV"})
    assert dev["code"] == "practice_squad" and not dev["confirmed_out"] and T.bucket(dev) == "unresolved"


def test_the_inactive_list_counts_only_for_its_own_played_game():
    ina = {"roster_status": "INA"}
    assert _status(ina, played=True)["code"] == "inactive"
    assert _status(ina)["code"] == "not_listed"
    assert _status({**ina, "roster_week": WEEK - 1}, played=True)["code"] == "not_listed"


def _espn(status, at):
    return {"espn_id": "1", "status": status, "team": "DEN", "date": at, "injury": "Knee"}


def test_espn_adds_what_is_newer_and_only_from_this_game_week():
    q = {"on_report": True, "report_team": "DEN", "report_status": "Questionable"}
    assert _status(q, _espn("Out", "2026-10-25T15:30:00Z"))["code"] == "out"                  # a late scratch
    assert _status(q, _espn("Active", "2026-10-25T15:30:00Z"))["code"] == "active"            # cleared after the report
    assert _status(q, _espn("Active", "2026-10-24T15:30:00Z"))["code"] == "questionable"      # older than the report
    assert _status(q, _espn("Out", "2026-10-25T18:30:00Z"))["code"] == "questionable"         # hurt in the game itself
    assert _status(q, _espn("Out", "2026-10-11T15:30:00Z"))["code"] == "questionable"         # two weeks old
    assert _status(None, _espn("Questionable", "2026-10-21T15:30:00Z"))["code"] == "not_listed"   # the final report left him off
    assert _status(None, {**_espn("Out", "2026-10-25T15:30:00Z"), "team": "LAC"})["code"] == "not_listed"


def test_a_stale_report_says_so(lg):
    for g in lg.games:
        if g["week"] == WEEK:
            g["report_fetched_at"] = BEFORE - pd.Timedelta(hours=40)
    d = lg.game("DEN")
    assert d["reports"]["offense"]["status"] == "stale" and any(s["stale"] for s in d["sources"] if s["key"].startswith("report"))


# ---- no lookahead, and the kept copy
def test_later_games_and_charts_cannot_change_a_pregame_row(lg):
    before = lg.build()
    later = League(weeks=WEEK + 2)
    k = SUNDAY + pd.Timedelta(weeks=1)
    for g in later.games:
        if g["week"] >= WEEK:                       # the target week and the ones after it are now played
            g.update(is_final=True, rush_n=99, rush_epa_n=99, rush_success_n=99, rush_yards_n=99, rush_stuff_n=0, def_player_snaps=900,
                     def_player_snaps_unmapped=0, offense_snaps=99, rz_rush_n=9)
            later.play(g["game_id"], g["week"], g["team"], f"{g['team']}-OL6", "OL", 99, None)
            later.play(g["game_id"], g["week"], g["team"], f"{g['team']}-DT3", "DEF", None, 99)
    for c in later.chart:
        if c["week"] > WEEK and c["player_key"].endswith("-OL6"):
            c["slots"] = "LT:1"
    after = later.build(now=k + pd.Timedelta(days=9))
    for key, d in before["details"].items():
        for part in ("line", "front", "backs", "splits", "run"):
            assert T.content(after["details"][key][part]) == T.content(d[part]), (key, part)


def test_after_kickoff_the_copy_from_before_it_is_shown(lg):
    b = lg.build()
    rows = {(r["game_id"], r["offense"]): r for r in b["rows"]}
    kept = {k: {"row": rows[k], "detail": d, "snapshot_at": BEFORE} for k, d in b["details"].items()}
    lg.report("DEN-RT", "Out")                                            # a correction that came after kickoff
    d = lg.game("DEN", now=SUNDAY + pd.Timedelta(hours=1), saved=kept)
    assert d["basis"] == "pregame_snapshot" and d["state"] == "started" and d["line"]["absent"] == []
    assert lg.game("DEN", now=BEFORE, saved=kept)["line"]["absent"]      # before kickoff the correction shows
    assert lg.game("DEN", now=SUNDAY + pd.Timedelta(hours=1))["basis"] == "retrospective"
    assert "where t.kickoff_at > excluded.snapshot_at" in " ".join(T.UPSERT.split())


def test_the_snapshot_id_follows_the_content_not_the_clock(lg):
    a = lg.build()["snapshot_id"]
    assert lg.build(now=BEFORE + pd.Timedelta(hours=1))["snapshot_id"] == a
    lg.report("DEN-RT", "Out")
    assert lg.build()["snapshot_id"] != a


# ---- the front and the backs
@pytest.mark.parametrize("slots, base, pos, depth, want", [
    ("LDE:1", "4-3", "DL", "DE", "edge"), ("LDE:1", "3-4", "DL", "DE", "interior"), ("LDT:1|LDE:2", "4-3", "DL", "DT", "interior"),
    ("WLB:1", "3-4", "LB", "OLB", "edge"), ("WLB:1", "3-4", "LB", "ILB", "off"), ("WLB:1", "4-3", "LB", "OLB", "off"),
    (None, None, "DL", "NT", "interior"), (None, None, "DL", "DE", "unknown"), (None, None, "LB", "OLB", "unknown"), (None, None, "LB", "ILB", "off")])
def test_one_group_per_defender(slots, base, pos, depth, want):
    assert T.classify(slots, base, pos, depth)[0] == want


def test_an_unplaced_front_is_suppressed(lg):
    foe = lg.foe("DEN")
    lg.chart = [c for c in lg.chart if not c["player_key"].startswith(f"{foe}-") or "DE" not in c["player_key"]]
    for r in lg.week.values():
        if r["gsis_id"] in (f"{foe}-LDE", f"{foe}-RDE"):
            r["depth_chart_position"] = "DE"
    f = lg.game("DEN")["front"]
    assert f["status"] == "suppressed" and f["groups"]["edge"]["out_pct"] is None and f["reason"]


def test_backs_and_splits(lg):
    for p in list(lg.players):
        if p["gsis_id"] == "DEN-RB2" and p["week"] in (1, 2):
            lg.players.remove(p)
    d = lg.game("DEN")
    assert [(b["gsis_id"], b["carries"], b["team_rushes"], b["snap_pct"]) for b in d["backs"]] == [("DEN-RB1", 60, 100, 61.5), ("DEN-RB2", 32, 100, 38.5)]
    s = d["splits"]
    assert s["status"] == "ready" and s["together"]["weeks"] == [3, 4, 5, 6] and s["apart"]["weeks"] == [1, 2]
    assert lg.game("KC")["splits"]["status"] == "thin"
    row = next(r for r in lg.build()["rows"] if r["offense"] == "DEN")
    assert row["back_ids"] == ["DEN-RB1", "DEN-RB2"] and [b["gsis_id"] for b in row["backs"]] == row["back_ids"]


def test_the_run_context_uses_the_same_counts_on_both_sides(lg):
    r = lg.game("DEN")["run"]
    for side in ("offense", "defense"):
        assert (r[side]["games"], r[side]["attempts"], r[side]["success_pct"], r[side]["stuff_pct"]) == (6, 150, 41.7, 20.0)


# ---- research only
def test_nothing_that_decides_reads_it_and_it_writes_only_its_own_tables():
    src = (ROOT / "src/league_lab/trenches.py").read_text()
    assert set(re.findall(r"(?:insert into|update|delete from)\s+(ops\.\w+)", src)) == {"ops.trench_snapshots", "ops.trench_status_log"}
    for f in [*ROOT.glob("src/league_lab/**/*.py"), *ROOT.glob("api/league_lab_api/**/*.py"), *ROOT.glob("dbt/models/**/*.sql")]:
        if f.name in ("trenches.py", "cli.py", "db.py", "main.py", "ratelimit.py") or f.name.startswith("mart_trench_"):
            continue
        if f.name == "play_evidence.py":     # MX-3: research only too; "trenches" is its route's name (/api/matchups/evidence/trenches)
            assert "mart_trench" not in f.read_text() and "import trenches" not in f.read_text(), f      # and it reads none of this
            continue
        text = f.read_text().lower()
        if f.name == "game_picture.py":      # UH-1's own word (the feature group gx_trench_form), not this view's: still no reader
            text = text.replace("gx_trench_form", "").replace("the trenches", "").replace("trench = [", "").replace('"columns": trench', "").replace("for c in trench if", "")
        if f.name == "research.py":          # UX-1: a roster's slots by id (who is mine), a helper that lives in the route's file: no evidence read
            text = text.replace("from .trenches import roster_slots", "")
        if f.name == "spa.py":               # the page's own address in the list of the app's pages: a name, not a reader
            text = text.replace('"/trenches"', "")
        assert "trench" not in text, f


def test_migrate_creates_the_tables_and_the_nightly_keeps_them():
    import inspect

    from league_lab import db
    assert "trenches.DDL" in inspect.getsource(db.migrate) and "trenches.LOG_DDL" in inspect.getsource(db.migrate)
    n = (ROOT / "scripts/nightly.sh").read_text()
    assert n.count("ops.trench_snapshots ops.trench_status_log") == 2 and "soft trenches-record uv run league-lab trenches-record" in n
