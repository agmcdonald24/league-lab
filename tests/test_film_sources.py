"""Round 3, the owner's brief § 5 (2026-12-18): the candidate NFL channels identified by their sample uploads, source
priority, playback, every route / All-22 / QB concepts, preseason, opponents from the schedule, the NFL search queue
judged by playable film, creator discovery and the promotion of search-found uploaders. Fixed fixtures (the brief's
seven samples with made-up answers), so the tests survive the season and the channels. The Postgres tests run when
``LEAGUE_LAB_FILM_TEST_DSN`` names a disposable scratch database (they drop and recreate the schemas film, prospects
and analytics in it — never point it at a real database)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from league_lab import film as F
from tests.test_dy8b_film import DSN, _q, _reset, _scan

ROOT = Path(__file__).resolve().parents[1]
pg = pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")
NOW = datetime.now(UTC)

WILSON = F.NflTarget("00-0037001", "Garrett Wilson", (), "WR", "NYJ")
BROWN = F.NflTarget("00-0035676", "A.J. Brown", (), "WR", "PHI")
ALLAR = F.NflTarget("00-0040001", "Drew Allar", (), "QB", "PIT")
GAMES = [
    F.GameRow(WILSON.gsis_id, 2026, 6, "REG", "REG", "2026_06_NYJ_DEN", "NYJ", "DEN", date(2026, 10, 11)),
    F.GameRow(WILSON.gsis_id, 2026, 7, "REG", "REG", "2026_07_NYJ_CAR", "NYJ", "CAR", date(2026, 10, 18)),
    F.GameRow(BROWN.gsis_id, 2026, 1, "REG", "REG", "2026_01_PHI_DAL", "PHI", "DAL", date(2026, 9, 10)),
    F.GameRow(ALLAR.gsis_id, 2026, 1, "REG", "REG", "2026_01_PIT_ATL", "PIT", "ATL", date(2026, 9, 13)),
]
PRE_GAME = F.GameRow(ALLAR.gsis_id, 2026, 1, "PRE", "PRE", "2026_P1_PIT_GB", "PIT", "GB", date(2026, 8, 14))


def _prop(title: str, target, games, description: str = "", published: datetime | None = None) -> F.Proposal:
    v = F.Video(video_id="abcdefghijk", title=title, description=description, published_at=published)
    (p,) = _scan().proposals_for([v], [target], list(games))
    return p


# ------------------------------------------------------------------------------------------------ the uploader's words

@pytest.mark.parametrize("title, coverage, angle, tags", [
    ("Garrett Wilson Every Route & Target | All-22 | Week 6 2026", "every_route", "all22", ("routes",)),
    ("Garrett Wilson all 22 routes week 7", "every_route", "all22", ("routes",)),
    ("Jets Coaches Film: Garrett Wilson every snap", "every_snap", "all22", ()),
    ("Drew Allar Preseason vs Packers | Passing Concepts", None, None, ("qb_concepts",)),
    ("Romeo Doubs Week 1 Routes vs Lions", "every_route", None, ("routes",)),
    ("James Cook every touch | end zone angle", "every_touch", "endzone", ()),
    ("Josh Allen highlights", "highlights", None, ()),
])
def test_coverage_angle_and_tags_are_separate_claims(title, coverage, angle, tags):
    assert F.hints(title)[2] == coverage
    assert F.labels(title) == (angle, tags)


def test_the_angle_may_come_from_the_description_and_the_lists_match_the_sql():
    assert F.labels("Garrett Wilson Week 6", "Full All-22 tape of every route he ran") == ("all22", ())
    sql = (ROOT / "scripts" / "hosted_film.sql").read_text()
    assert sql.count("'every_route'") >= 2
    for a in F.ANGLES:
        assert f"'{a}'" in sql and a in F.ANGLE_WORDS
    for t in F.TAGS:
        assert f"'{t}'" in sql and t in F.TAG_WORDS
    assert F.COVERAGE_WORDS["every_route"] == "Every route" and F.ANGLE_WORDS["all22"] == "All-22"


def test_a_route_cut_is_every_route_and_all22_and_approves_itself_unverified():
    title = "Garrett Wilson Every Route & Target | All-22 | Week 6 2026"
    p = _prop(title, WILSON, GAMES)
    assert (p.hint_coverage, p.hint_angle, p.hint_game_id, p.hint_opponent) == \
        ("every_route", "all22", "2026_06_NYJ_DEN", "DEN")
    d = F.auto_decision(p, title)
    assert d is not None and (d.coverage, d.angle, d.tags, d.opponent) == ("every_route", "all22", ("routes",), "DEN")


# ------------------------------------------------------------------------------------------------ preseason

def test_preseason_never_resolves_to_the_regular_season_opener():
    assert F.preseason("Drew Allar Preseason Week 1 vs Packers") and F.preseason("Drew Allar PS Week 2")
    assert F.preseason("Drew Allar pre-season debut") and not F.preseason("Drew Allar Week 1 2026")
    title = "Drew Allar Preseason Week 1 vs Packers 2026 | Passing Concepts"
    p = _prop(title, ALLAR, GAMES)
    assert (p.hint_phase, p.hint_game_id, p.hint_week) == ("pre", None, 1)            # never 2026_01_PIT_ATL
    assert F.auto_decision(p, title) is None                                          # no preseason game: pending
    # the same title without a week, uploaded the day after the preseason game: none in the schedule either
    p = _prop("Drew Allar preseason vs Packers", ALLAR, GAMES, published=datetime(2026, 8, 15, tzinfo=UTC))
    assert p.hint_game_id is None and F.auto_decision(p, "Drew Allar preseason vs Packers 2026") is None
    # a real preseason game in the schedule: approved against it, phase pre
    p = _prop(title, ALLAR, [*GAMES, PRE_GAME])
    d = F.auto_decision(p, title)
    assert (p.hint_game_id, p.hint_phase) == ("2026_P1_PIT_GB", "pre")
    assert d is not None and (d.game_id, d.phase, d.opponent, d.tags) == ("2026_P1_PIT_GB", "pre", "GB", ("qb_concepts",))
    # and a regular-season "Week 1" title never takes the preseason game
    p = _prop("Drew Allar Week 1 2026 every throw", ALLAR, [*GAMES, PRE_GAME])
    assert (p.hint_game_id, p.hint_phase) == ("2026_01_PIT_ATL", "regular")


# ------------------------------------------------------------------------------------------------ opponents

def test_the_opponent_comes_from_the_schedule_never_the_text():
    # Dill Productions: the description names another opponent; the schedule's game decides
    t = "A.J. Brown Week 1 2026 | Every Target"
    p = _prop(t, BROWN, GAMES, description="Eagles vs Falcons, every target from the opener")
    d = F.auto_decision(p, t)
    assert d is not None and (d.opponent, d.team, d.game_id) == ("DAL", "PHI", "2026_01_PHI_DAL")
    # the title's own team is not an opponent
    t = "Eagles WR A.J. Brown Week 1 2026 vs Cowboys"
    p = _prop(t, BROWN, GAMES)
    assert p.conflict is None and F.auto_decision(p, t).opponent == "DAL"
    # a title whose opponent contradicts the schedule stays pending and says why (the inbox lists it as ambiguous)
    t = "A.J. Brown Week 1 2026 vs Falcons | Every Target"
    p = _prop(t, BROWN, GAMES)
    assert p.conflict and "ATL" in p.conflict and "DAL" in p.conflict
    assert "contradicts the schedule" in p.matched_on and p.hint_opponent == "DAL"
    assert F.auto_decision(p, t) is None


# ------------------------------------------------------------------------------------------------ playback

def test_playback_from_metadata_is_never_confirmed():
    S = _scan()
    ok = F.Video("aaaaaaaaaaa", privacy="public", upload_status="processed", embeddable=True)
    assert S.playback_status(ok)[0] == "untested"
    assert S.playback_status(F.Video("aaaaaaaaaaa", privacy="public", embeddable=False))[0] == "restricted"
    assert S.playback_status(F.gone("aaaaaaaaaaa"))[0] == "unavailable"
    assert S.playback_status(F.Video("aaaaaaaaaaa", privacy="unlisted", embeddable=True))[0] == "unavailable"
    assert S.playback_status(F.Video("aaaaaaaaaaa", privacy="public", embeddable=True, region_blocked=["US"]))[0] \
        == "unavailable"
    assert S.confirmed_ids() == ["_PMMwjYph0I", "MhacadRYgpQ", "SUT1M56jxsc"]       # the three pilots only


# ------------------------------------------------------------------------------------------------ the candidate channels

CAND_CH = {"The NFL Film Room": "UC" + "p" * 22, "The Highlight Zone": "UC" + "q" * 22, "Hall Highlights": "UC" + "r" * 22,
           "JetNation": "UC" + "s" * 22, "CadenPlayzYT": "UC" + "t" * 22, "Dill Productions": "UC" + "u" * 22,
           "Gridiron Apex (NFL)": "UC" + "v" * 22}
HANDLES = {"UC" + "p" * 22: "@thenflfilmroom", "UC" + "q" * 22: "@TheHighlightZone2023", "UC" + "s" * 22: "@jetnation"}


def _yt(vid: str, title: str, ch: str, published: datetime, description: str = "", **status) -> dict:
    return {"id": vid,
            "snippet": {"publishedAt": published.isoformat().replace("+00:00", "Z"), "channelId": ch, "title": title,
                        "description": description, "channelTitle": "Channel " + ch[2]},
            "status": {"privacyStatus": "public", "uploadStatus": "processed", "embeddable": True, **status},
            "contentDetails": {"duration": "PT9M"}}


D = lambda days: NOW - timedelta(days=days)  # noqa: E731
SAMPLES = [   # the brief's samples (Hall Highlights' is gone: videos.list does not return it)
    _yt("zLHUPrI-gyk", "Makai Lemon Every Route Week 2 2026 vs Titans", CAND_CH["The NFL Film Room"], D(90)),
    _yt("xhQ6_0JQXis", "Jonah Coleman Week 2 Highlights vs Jaguars", CAND_CH["The Highlight Zone"], D(90)),
    _yt("76fdhH_rq1w", "Garrett Wilson Every Route & Target | All-22 | Week 6 2026", CAND_CH["JetNation"], D(60)),
    _yt("4t2_W8RmYA0", "Garrett Wilson All-22 Routes Week 7 2026", CAND_CH["JetNation"], D(55)),
    _yt("o00z05EH64U", "Shedeur Sanders Week 13 2026 vs Bengals | Every Throw", CAND_CH["CadenPlayzYT"], D(15)),
    _yt("1ngHihfjx6g", "A.J. Brown Week 1 2026 | Every Target", CAND_CH["Dill Productions"], D(95),
        description="Eagles vs Falcons: every target"),
    _yt("lu2sR1LywfI", "Drew Allar Preseason Week 1 vs Packers 2026 | Passing Concepts", CAND_CH["Gridiron Apex (NFL)"],
        D(120)),
]
UPLOADS = {   # each channel's uploads (the samples, and one more NFL upload on the Film Room)
    CAND_CH["The NFL Film Room"]: ["zLHUPrI-gyk", "filmroom002"],
    CAND_CH["The Highlight Zone"]: ["xhQ6_0JQXis"],
    CAND_CH["JetNation"]: ["76fdhH_rq1w", "4t2_W8RmYA0"],
    CAND_CH["CadenPlayzYT"]: ["o00z05EH64U"],
    CAND_CH["Dill Productions"]: ["1ngHihfjx6g"],
    CAND_CH["Gridiron Apex (NFL)"]: ["lu2sR1LywfI"],
}
EXTRA = [_yt("filmroom002", "Garrett Wilson Week 7 2026 every target", CAND_CH["The NFL Film Room"], D(50))]


class CandTube:
    """videos / channels (by id, with the uploads playlist and the channel's own handle) / playlistItems (token =
    offset) / search (``found[query]``)."""

    def __init__(self, catalogue: list[dict], uploads: dict[str, list[str]], found: dict | None = None,
                 handles: dict | None = None):
        self.catalogue = {c["id"]: c for c in catalogue}
        self.uploads = {"UU" + ch[2:]: ids for ch, ids in uploads.items()}
        self.channels = set(uploads) | {c["snippet"]["channelId"] for c in catalogue}
        self.found = found or {}
        self.handles = HANDLES if handles is None else handles
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, resource: str, params: dict) -> dict:
        self.calls.append((resource, params))
        assert "key" not in params
        if resource == "videos":
            return {"items": [self.catalogue[v] for v in params["id"].split(",") if v in self.catalogue]}
        if resource == "channels":
            out = []
            for ch in params["id"].split(","):
                if ch in self.channels:
                    sn = {"title": "Channel " + ch[2]}
                    if ch in self.handles:
                        sn["customUrl"] = self.handles[ch]
                    out.append({"id": ch, "snippet": sn,
                                "contentDetails": {"relatedPlaylists": {"uploads": "UU" + ch[2:]}}})
            return {"items": out}
        if resource == "playlistItems":
            ids = self.uploads.get(params["playlistId"], [])
            start = int(params.get("pageToken") or 0)
            out = {"items": [{"contentDetails": {"videoId": v,
                                                 "videoPublishedAt": self.catalogue[v]["snippet"]["publishedAt"]}}
                             for v in ids[start:start + 50]]}
            if start + 50 < len(ids):
                out["nextPageToken"] = str(start + 50)
            return out
        if resource == "search":
            return {"items": [{"id": {"videoId": v}} for v in self.found.get(params["q"], [])]}
        raise AssertionError(resource)


def test_the_manifest_lists_the_seven_channels_highest_tier_first():
    S = _scan()
    cands = S.candidate_channels()
    assert [c.label for c in cands] == ["The NFL Film Room", "The Highlight Zone", "Hall Highlights", "JetNation",
                                        "CadenPlayzYT", "Dill Productions", "Gridiron Apex (NFL)"]
    assert [c.tier for c in cands] == ["highest", "highest", "high", "high", "high", "medium", "medium"]
    seeds = S.candidate_seeds(cands)
    assert len(seeds) == 8 and {s.level for s in seeds} == {"nfl"} and not any(s.gsis_id for s in seeds)
    assert S.promotion_rule() == {"enabled": True, "min_uploads": 5, "min_teams": 2, "days": 30, "priority": 60}
    env = {"LEAGUE_LAB_FILM_PROMOTE_MIN_UPLOADS": "3", "LEAGUE_LAB_FILM_PROMOTE_DAYS": "x"}
    assert S.promotion_rule(env=env)["min_uploads"] == 3 and S.promotion_rule(env=env)["days"] == 30
    assert S.promotion_rule(env={"LEAGUE_LAB_FILM_PROMOTE": "0"})["enabled"] is False


def test_candidates_resolve_by_the_uploader_never_the_handle(tmp_path):
    S = _scan()
    yt = S.YouTube("unused", http=CandTube(SAMPLES + EXTRA, UPLOADS))
    res = {r.label: r for r in S.resolve_candidates(yt, S.candidate_channels())}
    assert yt.units == 2                                                       # one videos.list, one channels.list
    assert res["Hall Highlights"].status == "skipped" and "xcKYlUujPRs" in res["Hall Highlights"].reason
    ok = [r for r in res.values() if r.status == "resolved"]
    assert {r.label: r.channel_id for r in ok} == {k: v for k, v in CAND_CH.items() if k != "Hall Highlights"}
    assert res["JetNation"].uploads == "UU" + "s" * 22 and res["JetNation"].verified_video == "76fdhH_rq1w"
    # a handle that is not the uploader's own, two samples from different uploaders, a missing second sample
    man = json.loads((ROOT / "config" / "film" / "candidate_channels.json").read_text())
    man["candidates"] = [
        {"label": "Wrong Handle", "handle": "@SomeoneElse", "tier": "high", "samples": [{"video_id": "zLHUPrI-gyk"}]},
        {"label": "Two Uploaders", "tier": "high", "samples": [{"video_id": "xhQ6_0JQXis"}, {"video_id": "o00z05EH64U"}]},
        {"label": "One Missing", "tier": "medium", "samples": [{"video_id": "1ngHihfjx6g"}, {"video_id": "missing0001"}]},
        {"label": "Same Channel", "tier": "medium", "samples": [{"video_id": "lu2sR1LywfI"}]},
        {"label": "Same Channel Again", "tier": "medium", "samples": [{"video_id": "lu2sR1LywfI"}]},
    ]
    (tmp_path / "c.json").write_text(json.dumps(man))
    res = {r.label: r for r in S.resolve_candidates(S.YouTube("unused", http=CandTube(SAMPLES, UPLOADS)),
                                                    S.candidate_channels(tmp_path / "c.json"))}
    assert "identities conflict" in res["Wrong Handle"].reason
    assert "different uploaders" in res["Two Uploaders"].reason
    assert res["One Missing"].status == "resolved" and "missing0001" in res["One Missing"].notes[0]
    assert res["Same Channel"].status == "resolved" and "the same channel as Same Channel" in res["Same Channel Again"].reason


def test_film_check_resolve_candidates_reports_each_channel(monkeypatch, tmp_path, capsys):
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("film_check", ROOT / "scripts" / "film_check.py")
    C = importlib.util.module_from_spec(spec)
    sys.modules["film_check"] = C
    spec.loader.exec_module(C)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv(C.KEY_ENV, "SECRET123")
    assert C.main(["resolve-candidates", "--json", str(tmp_path / "r.json")], http=CandTube(SAMPLES, UPLOADS)) == 0
    out = capsys.readouterr().out
    assert "SECRET123" not in out and "SKIPPED: sample not returned" in out and f"`{CAND_CH['JetNation']}`" in out
    rows = json.loads((tmp_path / "r.json").read_text())["candidates"]
    assert len(rows) == 7 and sum(r["status"] == "resolved" for r in rows) == 6
    monkeypatch.delenv(C.KEY_ENV)
    assert C.main(["resolve-candidates"]) == 2


# ------------------------------------------------------------------------------------------------ against Postgres

PLAYERS = [  # gsis, name, position, team
    (WILSON.gsis_id, "Garrett Wilson", "WR", "NYJ"), (BROWN.gsis_id, "A.J. Brown", "WR", "PHI"),
    (ALLAR.gsis_id, "Drew Allar", "QB", "PIT"), ("00-0040002", "Shedeur Sanders", "QB", "CLE"),
]


def _games(rows: list[F.GameRow], position: dict[str, str]) -> None:
    for g in rows:
        _q("insert into analytics.fct_player_game values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
           g.gsis_id, g.game_id, g.season, g.season_type, g.week, g.team, g.opponent, g.game_date, None,
           position[g.gsis_id])
        _q("insert into analytics.dim_game values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
           g.game_id, g.season, g.week, g.season_type, g.game_type, g.game_date, g.team, g.opponent)


def _fresh() -> None:
    _reset()
    _q("delete from film.source")
    for p in PLAYERS:
        _q("insert into analytics.dim_player values (%s, %s, %s, %s)", *p)
    _games(GAMES + [F.GameRow("00-0040002", 2026, 13, "REG", "REG", "2026_13_CLE_CIN", "CLE", "CIN",
                              date(2026, 12, 3))], {p[0]: p[2] for p in PLAYERS})


def _run(tube, *, lines: list | None = None, search_units: int = 0, **kw) -> dict:
    import psycopg
    S = _scan()
    cands = S.candidate_channels()
    with psycopg.connect(DSN) as conn:
        return S.run(conn, S.YouTube("unused", http=tube), pages=3, backfill_since=None, dry_run=False,
                     log=(lines.append if lines is not None else lambda *_: None), auto=True,
                     seeds=kw.pop("seeds", S.candidate_seeds(cands)), candidates=kw.pop("candidates", cands),
                     confirmed=kw.pop("confirmed", []), promotion=kw.pop("promotion", None), search_units=search_units,
                     **kw)


@pg
def test_pg_candidates_register_once_never_re_enable_and_report_the_skip():
    S = _scan()
    _fresh()
    jet = CAND_CH["JetNation"]
    _q("insert into film.source (ref, label, level, enabled, priority) values (%s, 'JetNation (off)', 'nfl', false, 33)",
       jet)
    tube = CandTube(SAMPLES + EXTRA, UPLOADS)
    lines: list[str] = []
    st = _run(tube, lines=lines)
    assert S.failed_line(st) is None
    assert st["candidates_added"] == 5
    byl = {c["label"]: c for c in st["candidates"]}
    assert byl["Hall Highlights"]["status"] == "skipped" and "xcKYlUujPRs" in byl["Hall Highlights"]["reason"]
    assert byl["JetNation"]["source"] == "disabled" and byl["The NFL Film Room"]["source"] == "added"
    assert any("candidate Hall Highlights (high): SKIPPED" in x for x in lines)
    rows = _q("select label, channel_id, enabled, priority, backfill_done_at is not null from film.source "
              "order by source_id")
    assert rows[0] == ("JetNation (off)", None, False, 33, False)               # untouched
    assert [r[0] for r in rows[1:]] == ["The NFL Film Room", "The Highlight Zone", "CadenPlayzYT", "Dill Productions",
                                        "Gridiron Apex (NFL)"]                    # tier order
    assert all(r[2] and r[3] == 50 and r[4] for r in rows[1:])                  # enabled, 50, backfilled this run
    # the disabled source is never read; the new ones are
    read = {c[1]["playlistId"] for c in tube.calls if c[0] == "playlistItems"}
    assert "UU" + jet[2:] not in read and "UU" + "p" * 22 in read
    before = _q("select * from film.review order by review_id")
    _q("update film.source set priority = 5 where channel_id = %s", CAND_CH["Dill Productions"])
    st = _run(tube)                                                             # idempotent
    assert st["candidates_added"] == 0
    assert _q("select count(*), count(distinct coalesce(channel_id, ref)) from film.source") == [(6, 6)]
    assert _q("select enabled from film.source where ref = %s", jet) == [(False,)]
    assert _q("select priority from film.source where channel_id = %s", CAND_CH["Dill Productions"]) == [(5,)]
    assert _q("select * from film.review order by review_id") == before


@pg
def test_pg_route_cut_opponent_and_preseason_end_to_end():
    _fresh()
    _run(CandTube(SAMPLES + EXTRA, UPLOADS))
    rev = {(v, g): (d, r, cov, cv, angle, tags, game, opp, phase, week) for v, g, d, r, cov, cv, angle, tags, game, opp,
           phase, week in _q("select video_id, gsis_id, decision, reviewer, coverage, coverage_verified, angle, tags, "
                             "game_id, opponent, phase, week from film.review where gsis_id is not null")}
    # Wilson's two route cuts: every route AND All-22, the uploader's claim (not verified)
    assert rev[("76fdhH_rq1w", WILSON.gsis_id)] == ("approved", "auto", "every_route", False, "all22", ["routes"],
                                                    "2026_06_NYJ_DEN", "DEN", "regular", 6)
    assert rev[("4t2_W8RmYA0", WILSON.gsis_id)][:8] == ("approved", "auto", "every_route", False, "all22", ["routes"],
                                                        "2026_07_NYJ_CAR", "CAR")
    # Brown: the opponent of the schedule's game, not the description's Falcons
    assert rev[("1ngHihfjx6g", BROWN.gsis_id)][6:] == ("2026_01_PHI_DAL", "DAL", "regular", 1)
    # Allar: preseason, no preseason game in the schedule: pending, never the regular-season opener
    d, r, *_ = rev[("lu2sR1LywfI", ALLAR.gsis_id)]
    assert (d, r) == ("pending", None)
    assert _q("select hint_phase, hint_game_id, tags from film.review where video_id = 'lu2sR1LywfI'") == \
        [("pre", None, ["qb_concepts"])]
    assert not _q("select 1 from film.published_nfl where game_id = '2026_01_PIT_ATL'")
    pub = _q("select video_id, coverage, angle, tags, playback, source_priority from film.published_nfl "
             "where gsis_id = %s order by video_id", WILSON.gsis_id)
    assert pub[0][1:] == ("every_route", "all22", ["routes"], "untested", 50)
    # the preseason game arrives in the schedule: the next run approves it against that game
    _games([PRE_GAME], {ALLAR.gsis_id: "QB"})
    _run(CandTube(SAMPLES + EXTRA, UPLOADS))
    assert _q("select decision, game_id, phase, opponent from film.review where video_id = 'lu2sR1LywfI'") == \
        [("approved", "2026_P1_PIT_GB", "pre", "GB")]


@pg
def test_pg_priority_is_seeded_once_and_a_change_survives():
    import psycopg
    S = _scan()
    _reset()
    cc = "UC_hzY5r_WT4C5gi0Tl2u0yg"
    # an old database: the column did not exist yet
    _q("delete from film.source")
    _q("alter table film.source drop column priority cascade")                 # the views go too; the replay restores them
    _q("insert into film.source (ref, label, level, channel_id) values (%s, 'Curtain Call Replays', 'nfl', %s), "
       "('UCgaRVS9c1T-4rK0bZMs1WUQ', 'STACKED', 'nfl', 'UCgaRVS9c1T-4rK0bZMs1WUQ')", cc, cc)
    sql = (ROOT / "scripts" / "hosted_film.sql").read_text()
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(sql)
    assert _q("select ref, priority from film.source order by ref") == [("UC_hzY5r_WT4C5gi0Tl2u0yg", 10),
                                                                     ("UCgaRVS9c1T-4rK0bZMs1WUQ", 50)]
    _q("update film.source set priority = 70 where ref = %s", cc)
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(sql)
    with psycopg.connect(DSN) as conn:
        S.upsert_sources(conn, S.config_sources())                             # the repository list: rows exist
        conn.commit()
    assert _q("select priority from film.source where ref = %s", cc) == [(70,)]
    # a new database: the repository list seeds Curtain Call at 10, the others 50
    assert _q("select priority from film.source where ref = 'UCDVYQ4Zhbm3S2dlz7P1GBDg'") == [(50,)]
    _q("delete from film.source")
    with psycopg.connect(DSN) as conn:
        S.upsert_sources(conn, S.config_sources())
        conn.commit()
    assert _q("select priority from film.source where ref = %s", cc) == [(10,)]


@pg
def test_pg_source_priority_is_the_lowest_membership_or_90_for_search():
    import psycopg
    S = _scan()
    _fresh()
    a, b, c = "UC" + "a" * 22, "UC" + "b" * 22, "UC" + "c" * 22
    _q("insert into film.source (ref, label, level, channel_id, priority) values "
       "(%s, 'A', 'nfl', %s, 10), (%s, 'B', 'nfl', %s, 50), ('PL' || repeat('z', 20), 'Playlist', 'nfl', null, 30)",
       a, a, b, b)
    vids = [F.video_from_api(_yt(v, f"Garrett Wilson Week {w} 2026 every target", ch, D(3)))
            for v, w, ch in (("twosources1", 6, b), ("uploaderisa", 7, a), ("searchonly1", 6, c))]
    ids = dict(_q("select label, source_id from film.source"))
    _q("insert into film.nfl_player (gsis_id, name, position, team) values (%s, 'Garrett Wilson', 'WR', 'NYJ')",
       WILSON.gsis_id)
    with psycopg.connect(DSN) as conn:
        S.put_cache(conn, vids, None, F.now())
        S.put_memberships(conn, ["twosources1"], ids["B"])
        S.put_memberships(conn, ["twosources1"], ids["Playlist"])               # 30
        props = S.proposals_for(vids, [WILSON], GAMES)
        S.propose(conn, props)
        S.auto_approve(conn, S.auto_decisions(vids, props))
        conn.commit()
    assert dict(_q("select video_id, source_priority from film.published_nfl")) == \
        {"twosources1": 30, "uploaderisa": 10, "searchonly1": 90}


@pg
def test_pg_playback_statuses_and_the_trusted_confirmation():
    import psycopg
    S = _scan()
    _fresh()
    ok = F.Video("pilotvideo1", channel_id="UC" + "a" * 22, title="x", privacy="public", upload_status="processed",
                 embeddable=True)
    restricted = F.Video("noembed0001", channel_id="UC" + "a" * 22, title="x", privacy="public",
                         upload_status="processed", embeddable=False)
    with psycopg.connect(DSN) as conn:
        S.put_cache(conn, [ok, restricted, F.gone("deleted0001")], None, F.now())
        assert S.confirm_playback(conn, ["pilotvideo1", "noembed0001", "deleted0001"]) == 1
        conn.commit()
    assert dict(_q("select video_id, status from film.playback")) == \
        {"pilotvideo1": "confirmed", "noembed0001": "restricted", "deleted0001": "unavailable"}
    with psycopg.connect(DSN) as conn:
        S.put_cache(conn, [ok], None, F.now())                                  # metadata unchanged: stays confirmed
        conn.commit()
    assert _q("select status from film.playback where video_id = 'pilotvideo1'") == [("confirmed",)]
    with psycopg.connect(DSN) as conn:                                          # embedding turned off: restricted
        S.put_cache(conn, [F.Video(**{**ok.__dict__, "embeddable": False})], None, F.now())
        conn.commit()
    assert _q("select status from film.playback where video_id = 'pilotvideo1'") == [("restricted",)]
    # the app role cannot read or write it (no browser report reaches it)
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("set role league_lab_app")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("update film.playback set status = 'unavailable'")
        c.execute("reset role")


def _publish(vid: str, gsis: str, game: str, week: int, team: str, embeddable: bool, ch: str = "UC" + "e" * 22) -> None:
    _q("insert into film.video_cache (video_id, channel_id, channel_title, title, published_at, privacy, upload_status, "
       "embeddable, available, checked_at, expires_at) values (%s, %s, 'E', 't', now(), 'public', 'processed', %s, true, "
       "now(), now() + interval '30 days')", vid, ch, embeddable)
    _q("insert into film.playback (video_id, status) values (%s, %s)", vid, "untested" if embeddable else "restricted")
    _q("insert into film.nfl_player (gsis_id, name, position, team) values (%s, 'P', 'WR', %s) on conflict do nothing",
       gsis, team)
    _q("insert into film.review (video_id, proposed_gsis_id, gsis_id, decision, season, scope, coverage, game_id, week, "
       "team, reviewer) values (%s, %s, %s, 'approved', 2026, 'game', 'highlights', %s, %s, %s, 'auto')",
       vid, gsis, gsis, game, week, team)


@pg
def test_pg_the_search_queue_follows_playable_film_with_a_cooldown():
    import psycopg
    S = _scan()
    _fresh()
    _q("delete from analytics.fct_player_game")
    today = date.today()
    wk = lambda n: today - timedelta(days=7 * n + 1)  # noqa: E731   the latest week is n = 0
    players = [("00-0050001", "No Film"), ("00-0050002", "Only Restricted"), ("00-0050003", "Has Playable"),
               ("00-0050004", "Older Week"), ("00-0050005", "Ancient Week")]
    for g, n in players:
        _q("insert into analytics.dim_player values (%s, %s, 'WR', 'NYJ')", g, n)
    rows = [("00-0050001", 15, 0), ("00-0050002", 15, 0), ("00-0050003", 15, 0), ("00-0050004", 13, 2),
            ("00-0050005", 8, 7)]
    for g, w, n in rows:
        _q("insert into analytics.fct_player_game values (%s, %s, 2026, 'REG', %s, 'NYJ', 'MIA', %s, null, 'WR')",
           g, f"2026_{w:02d}_NYJ_MIA", w, wk(n))
    for w, n in ((14, 1), (12, 3), (11, 4), (10, 5), (9, 6)):                  # other weeks (a kicker: never searched)
        _q("insert into analytics.fct_player_game values ('00-0050009', %s, 2026, 'REG', %s, 'NYJ', 'MIA', %s, null, 'K')",
           f"2026_{w:02d}_NYJ_MIA", w, wk(n))
    _publish("restricted1", "00-0050002", "2026_15_NYJ_MIA", 15, "NYJ", embeddable=False)
    _publish("playable001", "00-0050003", "2026_15_NYJ_MIA", 15, "NYJ", embeddable=True)
    with psycopg.connect(DSN) as conn:
        tasks = S.nfl_game_tasks(conn)
    # no film first, then restricted only, then the retry window; a game with playable film and one older than the
    # window are not searched
    assert [(t.gsis_id, t.age, t.film) for t in tasks] == [("00-0050001", 1, 0), ("00-0050002", 1, 1),
                                                          ("00-0050004", 3, 0)]   # week 8 is past the window
    assert tasks[0].query == "No Film week 15 2026" and tasks[2].repeat_days == S.RETRY_COOLDOWN_DAYS
    # searched: cooldown; three searches in 30 days: no more
    with psycopg.connect(DSN) as conn:
        S.log_search(conn, tasks[0], 0, 0)
        conn.commit()
        assert [t.gsis_id for t in S.nfl_game_tasks(conn)] == ["00-0050002", "00-0050004"]
    _q("update film.search_log set ran_at = now() - interval '3 days'")
    with psycopg.connect(DSN) as conn:
        assert S.nfl_game_tasks(conn)[0].gsis_id == "00-0050001"
        for _ in range(S.GAME_MAX_SEARCHES):
            S.log_search(conn, tasks[2], 0, 0)
        conn.commit()
    _q("update film.search_log set ran_at = now() - interval '5 days'")        # past every cooldown
    with psycopg.connect(DSN) as conn:
        assert [t.gsis_id for t in S.nfl_game_tasks(conn)] == ["00-0050001", "00-0050002"]   # the older game: 3 tries
    # the restricted-only game gets a playable alternative: done
    _publish("alternate01", "00-0050002", "2026_15_NYJ_MIA", 15, "NYJ", embeddable=True, ch="UC" + "f" * 22)
    with psycopg.connect(DSN) as conn:
        assert [t.gsis_id for t in S.nfl_game_tasks(conn)] == ["00-0050001"]


@pg
def test_pg_creator_discovery_rotates_thin_teams_and_records_candidates():
    import psycopg
    S = _scan()
    _fresh()
    _q("delete from analytics.fct_player_game")
    day = date.today() - timedelta(days=2)
    for g, name, pos, team in (("00-0060001", "Thin Receiver", "WR", "NYJ"), ("00-0060002", "Thick Back", "RB", "BUF"),
                               ("00-0060003", "Thick Qb", "QB", "BUF")):
        _q("insert into analytics.dim_player values (%s, %s, %s, %s)", g, name, pos, team)
        _q("insert into analytics.fct_player_game values (%s, %s, 2026, 'REG', 15, %s, 'MIA', %s, null, %s)",
           g, f"2026_15_{team}_MIA", team, day, pos)
    _publish("buffilm0001", "00-0060002", "2026_15_BUF_MIA", 15, "BUF", embeddable=True)
    with psycopg.connect(DSN) as conn:
        tasks = S.discovery_tasks(conn)
    assert [(t.team, t.query) for t in tasks] == [("NYJ", "Thin Receiver every route week 15 2026"),
                                                  ("BUF", "Thick Qb every throw week 15 2026")]
    # the run: the reserved share searches for creators; a found individual upload makes its uploader a candidate
    other = "UC" + "w" * 22
    found = [_yt("creator0001", "Thin Receiver Every Route Week 15 2026", other, D(1)),
             _yt("recap000001", "Jets vs Dolphins Highlights Week 15", other, D(1))]
    tube = CandTube(found, {}, found={"Thin Receiver every route week 15 2026": ["creator0001", "recap000001"]},
                    handles={})
    st = _run(tube, seeds=[], candidates=None, search_units=400)
    assert st["searches_by_kind"].get("nfl_discovery", 0) >= 1
    assert _q("select channel_id, covered_teams, sample_videos, hits from film.candidate_channel") == \
        [(other, ["NYJ"], ["creator0001"], 1)]                                 # the recap names no player
    assert _q("select kind, team from film.search_log where kind = 'nfl_discovery' order by search_id")[0] == \
        ("nfl_discovery", "NYJ")
    with psycopg.connect(DSN) as conn:                                          # the team waits its cooldown
        assert "NYJ" not in [t.team for t in S.discovery_tasks(conn)]
    _q("update film.search_log set ran_at = now() - interval '8 days' where kind = 'nfl_discovery'")
    with psycopg.connect(DSN) as conn:                                          # then the next query form
        assert next(t.query for t in S.discovery_tasks(conn) if t.team == "NYJ") == "Jets all targets week 15 2026"


@pg
def test_pg_a_bounded_share_of_the_nfl_searches_finds_creators(monkeypatch):
    import psycopg
    S = _scan()
    _fresh()
    _q("delete from prospects.board")
    gap = [S.SearchTask("nfl_game", f"gap {i}", "nfl", None, 2) for i in range(10)]
    disc = [S.SearchTask("nfl_discovery", f"disc {i}", "nfl", None, 7, team=t) for i, t in enumerate(("NYJ", "BUF", "MIA"))]
    monkeypatch.setattr(S, "nfl_game_tasks", lambda conn: gap)
    monkeypatch.setattr(S, "discovery_tasks", lambda conn: disc)
    with psycopg.connect(DSN) as conn:
        got = S.search_tasks(conn, 8)
        assert [t.kind for t in got] == ["nfl_game"] * 6 + ["nfl_discovery"] * 2      # 25% of 8
        monkeypatch.setattr(S, "nfl_game_tasks", lambda conn: gap[:1])
        got = S.search_tasks(conn, 8)                                                   # few gaps: creators get the rest
        assert [t.kind for t in got] == ["nfl_game"] + ["nfl_discovery"] * 3


@pg
def test_pg_a_consistent_candidate_becomes_a_source_once():
    import psycopg
    S = _scan()
    _fresh()
    ch, off = "UC" + "x" * 22, "UC" + "y" * 22
    rule = {"enabled": True, "min_uploads": 5, "min_teams": 2, "days": 30, "priority": 60}
    for c in (ch, off):
        _q("insert into film.candidate_channel (channel_id, title, sample_videos, hits) values (%s, 'T', %s, 5)",
           c, [f"{c[2]}sample0001"])
    teams = ["NYJ", "NYJ", "BUF", "BUF", "MIA"]
    for i, t in enumerate(teams):
        for c in (ch, off):
            _publish(f"{c[2]}cand{i:06d}", f"00-00700{i:02d}", f"2026_15_{t}_X", 15, t, True, ch=c)
    _q("insert into film.source (ref, label, level, channel_id, enabled) values (%s, 'Off', 'nfl', %s, false)", off, off)
    with psycopg.connect(DSN) as conn:
        assert S.promote_candidates(conn, {**rule, "min_uploads": 6}) == []    # 5 uploads: not yet
        assert S.promote_candidates(conn, rule) == [ch]
        assert S.promote_candidates(conn, rule) == []                           # once
        conn.commit()
    assert _q("select channel_id, level, enabled, priority from film.source order by source_id") == [
        (off, "nfl", False, 50), (ch, "nfl", True, 60)]                         # the disabled one stays disabled
    assert _q("select count(*) from film.candidate_channel where promoted_at is not null") == [(2,)]
    with psycopg.connect(DSN) as conn:
        assert S.promote_candidates(conn, {**rule, "enabled": False}) == []
    # the 30-day rule for the API's channel title
    _q("update film.candidate_channel set last_checked = now() - interval '31 days'")
    with psycopg.connect(DSN) as conn:
        S.expire(conn)
        conn.commit()
    assert _q("select count(*) from film.candidate_channel where title is not null") == [(0,)]


@pg
def test_pg_the_report_shows_sources_candidates_and_a_grouped_week(tmp_path, capsys, monkeypatch):
    import importlib.util
    import sys
    _fresh()
    st = _run(CandTube(SAMPLES + EXTRA, UPLOADS))
    (tmp_path / "scan.json").write_text(json.dumps(st, default=str))
    spec = importlib.util.spec_from_file_location("film_report", ROOT / "scripts" / "film_report.py")
    R = importlib.util.module_from_spec(spec)
    sys.modules["film_report"] = R
    spec.loader.exec_module(R)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert R.main(["--dsn", DSN, "--scan-stats", str(tmp_path / "scan.json"), "--json", str(tmp_path / "r.json")]) == 0
    out = capsys.readouterr().out
    assert "**Candidate NFL channels**" in out and "skipped: sample not returned" in out
    r = json.loads((tmp_path / "r.json").read_text())["report"]
    cands = {c["label"]: c for c in r["candidates"]}
    assert cands["Hall Highlights"]["channel_id"] is None
    assert cands["The NFL Film Room"]["source"]["backfill"] == "done"
    jet = cands["JetNation"]
    assert jet["channel_id"] == CAND_CH["JetNation"] and jet["published"] == 2 and jet["untested"] == 2
    assert jet["alternate_uploads"] == 1 and jet["new_player_games"] == 1      # week 7 shared, week 6 only theirs
    w = r["multi_source_week"]
    assert (w["week"], w["multi_source_player_games"], w["player_games_after_grouping"]) == (7, 1, 1)
    assert w["rows_before_grouping"] == 2 and w["distinct_videos"] == 2
    assert {x["label"] for x in r["sources"]} >= {"The NFL Film Room", "Gridiron Apex (NFL)"}
    assert r["teams"] and r["playback_published"]


# ------------------------------------------------------------------------------------------------ the NFL calendar

ALLEN = F.NflTarget("00-0034857", "Josh Allen", (), "QB", "BUF")
ALLEN_GAMES = [F.GameRow(ALLEN.gsis_id, 2026, 18, "REG", "REG", "2026_18_BUF_NYJ", "BUF", "NYJ", date(2027, 1, 3)),
               F.GameRow(ALLEN.gsis_id, 2026, 14, "REG", "REG", "2026_14_BUF_CIN", "BUF", "CIN", date(2026, 12, 6))]


def test_an_nfl_title_year_is_read_on_the_football_calendar():
    jan = datetime(2027, 1, 20, tzinfo=UTC)
    # January, "2027": no 2027 NFL games yet, so the 2026 season (a Pro Bowl reel, several games)
    t = "Josh Allen 2027 Pro Bowl highlights"
    p = _prop(t, ALLEN, ALLEN_GAMES, published=jan)
    assert p.hint_season == 2026 and F.auto_decision(p, t).season == 2026
    # Week 18 "2027" posted in January: the 2026 season's week 18
    p = _prop("Josh Allen Week 18 2027 every throw", ALLEN, ALLEN_GAMES, published=datetime(2027, 1, 5, tzinfo=UTC))
    assert (p.hint_season, p.hint_game_id) == (2026, "2026_18_BUF_NYJ")
    # the same year on an upload from August on (a draft class's reel, a new season before its games): pending
    t = "Josh Allen 2027 highlights"
    p = _prop(t, ALLEN, ALLEN_GAMES, published=datetime(2026, 9, 1, tzinfo=UTC))
    assert p.hint_season == 2027 and F.auto_decision(p, t) is None
    # a college "2027" reel on a `both` source that names an NFL target: never an NFL 2027 approval
    t = "Josh Allen 2027 Season Highlights"
    p = _prop(t, ALLEN, ALLEN_GAMES, published=datetime(2026, 12, 1, tzinfo=UTC))
    assert F.auto_decision(p, t) is None
    # a seed with a weekly title that does not resolve is not re-approved as several games of a future season
    S = _scan()
    v = F.Video("seedfuture1", title="Josh Allen Week 3 2027", published_at=datetime(2026, 10, 1, tzinfo=UTC),
                available=True)
    sp = S.seed_proposal(S.Seed("seedfuture1", "nfl", "Josh Allen", None, gsis_id=ALLEN.gsis_id), v, ALLEN_GAMES)
    assert sp.hint_season == 2027 and S.seed_decision(sp, v.title) is None
    # with no schedule at all the current football season bounds it
    p = F.match(F.Video("abcdefghijk", title="Josh Allen 2099 highlights"), [ALLEN])[0]
    assert F.auto_decision(p, "Josh Allen 2099 highlights") is None


@pg
def test_pg_auto_approvals_off_the_nfl_calendar_go_back_to_pending():
    import psycopg
    S = _scan()
    _fresh()                                                                    # analytics: newest season 2026
    _publish("future00001", WILSON.gsis_id, "2026_06_NYJ_DEN", 6, "NYJ", True)
    _q("update film.review set season = 2027, scope = 'multi_game', game_id = null, week = null "
       "where video_id = 'future00001'")
    _q("update film.review set reviewer = 'auto' where video_id = 'future00001'")   # what the old rule wrote
    _publish("mismatch001", WILSON.gsis_id, "2025_06_NYJ_DEN", 6, "NYJ", True)  # game of 2025, season 2026
    _publish("person00001", WILSON.gsis_id, "2026_06_NYJ_DEN", 6, "NYJ", True)
    _q("update film.review set season = 2027, scope = 'multi_game', game_id = null, week = null, reviewer = 'andrew' "
       "where video_id = 'person00001'")
    _publish("fine0000001", WILSON.gsis_id, "2026_07_NYJ_CAR", 7, "NYJ", True)
    with psycopg.connect(DSN) as conn:
        assert S.latest_season(conn) == 2026
        assert S.repair_seasons(conn) == 2
        conn.commit()
    got = dict((v, (d, r)) for v, d, r in _q("select video_id, decision, reviewer from film.review"))
    assert got["future00001"] == ("pending", None) and got["mismatch001"] == ("pending", None)
    assert got["person00001"] == ("approved", "andrew") and got["fine0000001"] == ("approved", "auto")
    assert _q("select video_id from film.published_nfl where season > 2026") == [("person00001",)]   # a person's stays
    # the run does it too, and a repaired row is not approved again under the fixed rules
    st = _run(CandTube([], {}), seeds=[], candidates=None)
    assert st["repaired"] == 0
    assert _q("select decision from film.review where video_id = 'future00001'") == [("pending",)]


@pg
def test_pg_talk_already_approved_is_withdrawn():
    import psycopg
    S = _scan()
    _fresh()
    for vid, title, who in (("talk0000001", "Garrett Wilson on New York's Week 6 Loss vs. Broncos | We Got To Be Better", "auto"),
                            ("talk0000002", "Garrett Wilson press conference", "andrew"),
                            ("film0000001", "Garrett Wilson every target Week 6 2026", "auto")):
        _publish(vid, WILSON.gsis_id, "2026_06_NYJ_DEN", 6, "NYJ", True)
        _q("update film.video_cache set title = %s where video_id = %s", title, vid)
        _q("update film.review set reviewer = %s where video_id = %s", who, vid)
    with psycopg.connect(DSN) as conn:
        assert S.withdraw_not_film(conn) == 1
        conn.commit()
        assert S.withdraw_not_film(conn) == 0
    got = dict((v, (d, r)) for v, d, r in _q("select video_id, decision, reviewer from film.review"))
    assert got["talk0000001"] == ("pending", None) and got["film0000001"] == ("approved", "auto")
    assert got["talk0000002"] == ("approved", "andrew")                              # a person's decision stays
    assert {v for (v,) in _q("select video_id from film.published_nfl")} == {"talk0000002", "film0000001"}


def test_a_college_title_year_ahead_of_the_football_season_stays_pending():
    from tests.test_dy8b_film import SMITH
    cur = F.season_start(F.now().date()).year
    t = f"Jeremiah Smith {cur + 1} Season Highlights"          # the draft class's year, not a season played
    (p,) = _scan().proposals_for([F.Video(video_id="abcdefghijk", title=t)], [SMITH], [])
    assert p.hint_season == cur + 1 and F.auto_decision(p, t) is None
    t = f"Jeremiah Smith {cur} Season Highlights"
    (p,) = _scan().proposals_for([F.Video(video_id="abcdefghijk", title=t)], [SMITH], [])
    assert F.auto_decision(p, t).season == cur


@pg
def test_pg_college_auto_approvals_for_an_unplayed_season_go_back_to_pending():
    import psycopg
    S = _scan()
    _fresh()
    cur = F.season_start(F.now().date()).year
    _q("insert into film.target (class_year, athlete_id) values (2027, '5079720') on conflict do nothing")
    for vid, season, who in (("college0001", cur + 1, "auto"), ("college0002", cur, "auto"),
                             ("college0003", cur + 1, "andrew")):
        _q("insert into film.review (video_id, proposed_class_year, proposed_athlete_id, class_year, athlete_id, "
           "decision, season, scope, coverage, reviewer) values (%s, 2027, '5079720', 2027, '5079720', 'approved', "
           "%s, 'season', 'highlights', %s)", vid, season, who)
    with psycopg.connect(DSN) as conn:
        assert S.repair_seasons(conn) == 1
        conn.commit()
    got = dict((v, (d, r)) for v, d, r in _q("select video_id, decision, reviewer from film.review"))
    assert got["college0001"] == ("pending", None)
    assert got["college0002"] == ("approved", "auto") and got["college0003"] == ("approved", "andrew")
