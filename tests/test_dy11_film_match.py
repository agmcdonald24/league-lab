"""DY-11 (docs/COLLEGE_FILM.md § 2): college film classified (season reel, part of a season, one player's game, a team's
condensed game, unresolved) and resolved to the one game of the athlete's own schedule, or left unresolved with the
reason; the scan's backfill, searches and the report. Fixtures are small inline excerpts of the real cfbfastR schedules
(Ohio State, ESPN team 194, 2025 and 2026; dates are the America/New_York local dates) and real Jeremiah Smith
(athlete 5079720) upload titles. The Postgres tests run when ``LEAGUE_LAB_FILM_TEST_DSN`` names a disposable scratch
database (they drop and recreate the schemas film, prospects and analytics in it — never point it at a real database).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from league_lab import film as F
from tests.test_dy8b_film import DSN, _q, _reset, _scan

pg = pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")

SMITH = F.Target(2027, "5079720", "Jeremiah Smith", (), "WR", "Ohio State")
NAMES = tuple(F.name_forms(SMITH.name))


def _g(gid, season, d, week, opp, phase="regular", rw=None, school="Ohio State"):
    return F.CollegeGame(gid, season, date.fromisoformat(d), week, phase, rw, school, opp, None, True)


OSU_2025 = [
    _g("401752677", 2025, "2025-08-30", 1, "Texas"),
    _g("401752815", 2025, "2025-09-06", 2, "Grambling"),
    _g("401752827", 2025, "2025-09-13", 3, "Ohio"),
    _g("401752852", 2025, "2025-09-27", 5, "Washington"),
    _g("401752859", 2025, "2025-10-04", 6, "Minnesota"),
    _g("401752865", 2025, "2025-10-11", 7, "Illinois"),
    _g("401752877", 2025, "2025-10-18", 8, "Wisconsin"),
    _g("401752889", 2025, "2025-11-01", 10, "Penn State"),
    _g("401752897", 2025, "2025-11-08", 11, "Purdue"),
    _g("401752900", 2025, "2025-11-15", 12, "UCLA"),
    _g("401752912", 2025, "2025-11-22", 13, "Rutgers"),
    _g("401752921", 2025, "2025-11-29", 14, "Michigan"),
    _g("401777353", 2025, "2025-12-06", 15, "Indiana", rw="Big Ten Championship"),
    _g("401769070", 2025, "2025-12-31", 1, "Miami", phase="post", rw="CFP Quarterfinal · Cotton Bowl"),
]
OSU_2026 = [
    _g("401858432", 2026, "2026-09-05", 1, "Ball State"),
    _g("401856682", 2026, "2026-09-12", 2, "Texas"),
    _g("401858454", 2026, "2026-09-19", 3, "Kent State"),
    _g("401858465", 2026, "2026-09-26", 4, "Illinois"),
    _g("401858473", 2026, "2026-10-03", 5, "Iowa"),
    _g("401858483", 2026, "2026-10-10", 6, "Maryland"),
    _g("401858488", 2026, "2026-10-17", 7, "Indiana"),
    _g("401858509", 2026, "2026-10-31", 9, "USC"),
    _g("401858514", 2026, "2026-11-07", 10, "Oregon"),
    _g("401858522", 2026, "2026-11-14", 11, "Northwestern"),
    _g("401858531", 2026, "2026-11-21", 12, "Nebraska"),
    _g("401858540", 2026, "2026-11-28", 13, "Michigan"),
]
OSU = OSU_2025 + OSU_2026
# synthetic: a 2026 Big Ten Championship rematch with Indiana (the real 2026 schedule has none yet)
B1G_2026 = _g("999990001", 2026, "2026-12-05", 15, "Indiana", rw="Big Ten Championship")


def at(y, m, d, h=15):
    return datetime(y, m, d, h, tzinfo=UTC)


def resolve(title, published, games=OSU, names=NAMES):
    clip = F.classify(title, None, published, names)
    return clip, F.resolve_college_game(games, clip, title, published, names)


# ------------------------------------------------------------------------------------------------ the real uploads

@pytest.mark.parametrize("title, published, kind, season, game_id, coverage", [
    ("Jeremiah Smith vs Michigan 2026 🔥 | 8 Catches, 90 Yards & 3 TDs | Ohio State WR", at(2026, 11, 29),
     "player_game", 2026, "401858540", None),
    ("Northwestern vs Ohio State Condensed Game | Jeremiah Smith BREAKS Big Ten Record", at(2026, 11, 15),
     "condensed_game", 2026, "401858522", "other"),
    ("Jeremiah Smith vs Indiana (2026) | Every Target & Run | Record-Tying TD", at(2026, 10, 19),
     "player_game", 2026, "401858488", "every_target"),
    ("Maryland vs #5 Ohio State Condensed Game | Jeremiah Smith DOMINATES! | 2026", at(2026, 10, 11),
     "condensed_game", 2026, "401858483", "other"),
    ("Ohio State vs Iowa Condensed Game | Jeremiah Smith Goes OFF | 2026", at(2026, 10, 4),
     "condensed_game", 2026, "401858473", "other"),
    ("Jeremiah Smith Targets vs Texas | Ohio State 2026", at(2026, 9, 14), "player_game", 2026, "401856682", None),
    ("Jeremiah Smith vs Ball State 2026 | Every play", at(2026, 9, 6), "player_game", 2026, "401858432", "every_snap"),
    ("Jeremiah Smith vs Minnesota 2025", at(2025, 10, 6), "player_game", 2025, "401752859", None),
    ("Jeremiah Smith vs Washington 2025", at(2025, 9, 29), "player_game", 2025, "401752852", None),
])
def test_real_smith_game_uploads_resolve_to_their_game(title, published, kind, season, game_id, coverage):
    clip, res = resolve(title, published)
    assert (clip.kind, clip.season, clip.coverage) == (kind, season, coverage)
    assert res.game is not None and res.game.game_id == game_id, res.reason
    assert res.reason.startswith("unique: opponent ") and "school ohio state" in res.reason


def test_the_real_season_reel():
    t = "Jeremiah Smith 2025 Ohio State Buckeyes Sophomore Season Highlights 🏈 FOX College Football"
    clip = F.classify(t, None, at(2026, 1, 25), NAMES)
    assert (clip.kind, clip.season, clip.season_from, clip.coverage) == ("season_reel", 2025, "title", "highlights")
    assert F.resolve_college_game(OSU, clip, t, at(2026, 1, 25)).game is None      # a reel has no game
    p = F.apply_college(F.Proposal("MhacadRYgpQ", 2027, "5079720", "title: jeremiah smith", 2025, "season",
                                   "highlights"), clip, None)
    d = F.auto_decision(p, t)
    assert (p.clip_kind, d.season, d.scope, d.coverage, d.game_id) == ("season_reel", 2025, "season", "highlights", None)


def test_dates_are_local_and_uploads_find_dates_in_the_east():
    # the Miami quarterfinal kicked off 2026-01-01T00:30Z: Dec 31 in the East, season 2025
    t = "Jeremiah Smith vs Miami Cotton Bowl 2026"                 # the bowl's own year: the 2025 postseason
    clip, res = resolve(t, at(2026, 1, 1, 6))
    assert clip.rounds == ("cotton bowl",) and res.game.game_id == "401769070" and "2025 postseason" in res.reason
    assert F.local_date(datetime(2026, 1, 1, 0, 30, tzinfo=UTC)) == date(2025, 12, 31)


# ------------------------------------------------------------------------------------------------ the season

@pytest.mark.parametrize("published, season", [
    (at(2026, 8, 1), 2026), (at(2026, 12, 19), 2026), (at(2027, 1, 20), 2026), (at(2027, 2, 2), 2026),
    (at(2027, 7, 31), 2026), (datetime(2026, 8, 1, 2, tzinfo=UTC), 2025),        # still July 31 in the East
])
def test_the_upload_date_on_the_college_calendar(published, season):
    assert F.college_season(published) == season


def test_a_title_without_a_year_takes_the_upload_season_and_the_schedule_says_which_game():
    clip, res = resolve("Jeremiah Smith vs Michigan", at(2026, 11, 30))
    assert (clip.season, clip.season_from) == (2026, "upload") and res.game.game_id == "401858540"
    clip, res = resolve("Jeremiah Smith vs Michigan", at(2026, 3, 1))                # Feb–Jul: the season before
    assert clip.season == 2025 and res.game.game_id == "401752921"
    # an archive re-posted next summer before that season's Michigan game: not that game
    clip, res = resolve("Jeremiah Smith vs Michigan", at(2026, 9, 2))
    assert res.game is None and "before the michigan game of 2026-11-28" in res.reason


def test_a_draft_year_is_a_class_never_the_season():
    t = "Jeremiah Smith 2027 NFL Draft Prospect Highlights"
    clip = F.classify(t, None, at(2026, 12, 10), NAMES)
    assert clip.draft_year == 2027 and clip.season == 2026 and clip.season_from == "upload"
    assert F.hints(t)[0] is None                                  # the old hint never takes the class year either
    (p,) = _scan().proposals_for([F.Video("draftyear01", title=t, published_at=at(2026, 12, 10))], [SMITH], [])
    assert p.hint_season != 2027 and p.draft_only and F.auto_decision(p, t) is None      # stays pending
    for t2 in ("Jeremiah Smith | Class of 2027 | Highlights", "Jeremiah Smith 2027 draft prospect film"):
        assert F.classify(t2, None, at(2026, 12, 10), NAMES).season == 2026
    # a draft year beside a season played: the season played counts
    t = "Jeremiah Smith 2025 Season Highlights | 2027 NFL Draft"
    clip = F.classify(t, None, at(2026, 2, 10), NAMES)
    assert (clip.kind, clip.season, clip.season_from) == ("season_reel", 2025, "title")
    # a draft year on a game the schedule resolves: the schedule gives the season
    t = "Jeremiah Smith vs Michigan | 2027 NFL Draft"
    (p,) = _scan().proposals_for([F.Video("draftyear02", title=t, published_at=at(2026, 11, 30))], [SMITH], [],
                                 college_games={(2027, "5079720"): OSU})
    assert p.hint_game_id == "401858540" and not p.draft_only and F.auto_decision(p, t).game_id == "401858540"


def test_two_years_give_no_season():
    clip = F.classify("Jeremiah Smith 2025 vs 2026 comparison", None, at(2026, 12, 1), NAMES)
    assert clip.season is None
    assert F.classify("Jeremiah Smith 2025-26 Season Highlights", None, None, NAMES).season == 2025


# ------------------------------------------------------------------------------------------------ the kinds

@pytest.mark.parametrize("title, kind", [
    ("Jeremiah Smith Season So Far 2026", "partial_season"),
    ("Jeremiah Smith Midseason Highlights 2026", "partial_season"),
    ("Jeremiah Smith first half of the 2026 season", "partial_season"),
    ("Jeremiah Smith Highlights through Week 8 | 2026", "partial_season"),
    ("Jeremiah Smith Full Season 2025", "season_reel"),
    ("Jeremiah Smith 2026 Highlights", "season_reel"),
    ("Jeremiah Smith Freshman Season Highlights", "season_reel"),
    ("Ohio State vs Michigan Full Game Replay 2025", "condensed_game"),
    ("Ohio State vs Michigan Highlights | Jeremiah Smith 3 TDs | 2026", "condensed_game"),   # a team broadcast
    ("Ohio State vs Michigan | Jeremiah Smith Every Target | 2026", "player_game"),           # a player's claim
    ("Jeremiah Smith @ Indiana 2026", "player_game"),
    ("Jeremiah Smith 2026 | Ohio State WR", "unresolved"),
    ("Jeremiah Smith Highlights", "unresolved"),
])
def test_kinds_follow_the_uploaders_words(title, kind):
    assert F.classify(title, None, at(2026, 12, 1), NAMES).kind == kind


def test_a_player_named_in_a_team_broadcast_is_still_a_condensed_game():
    t = "Ohio State vs Michigan Highlights | Jeremiah Smith 3 TDs | 2026"
    clip, res = resolve(t, at(2026, 11, 29))
    assert clip.kind == "condensed_game" and res.game.game_id == "401858540"
    (p,) = _scan().proposals_for([F.Video("teambcast01", title=t, published_at=at(2026, 11, 29))], [SMITH], [],
                                 college_games={(2027, "5079720"): OSU})
    assert (p.clip_kind, p.hint_game_id, p.hint_coverage) == ("condensed_game", "401858540", "highlights")


def test_coverage_claims_stay_only_in_the_uploaders_words():
    assert F.classify("Jeremiah Smith vs Texas 2026", None, None, NAMES).coverage is None
    assert F.classify("Jeremiah Smith vs Texas 2026 | Every Catch", None, None, NAMES).coverage == "every_catch"
    assert F.classify("Jeremiah Smith 2025 Season Highlights | Every Target", None, None, NAMES).coverage == \
        "highlights"                                                # a season reel's coverage is highlights


# ------------------------------------------------------------------------------------------------ opponents

def test_an_opponent_not_on_the_schedule_is_unresolved():
    clip, res = resolve("Jeremiah Smith vs Alabama 2026", at(2026, 12, 10))
    assert clip.kind == "player_game" and res.game is None and "no 2026 opponent of ohio state" in res.reason
    (p,) = _scan().proposals_for([F.Video("unfilmed001", title="Jeremiah Smith vs Alabama 2026",
                                          published_at=at(2026, 12, 10))], [SMITH], [],
                                 college_games={(2027, "5079720"): OSU})
    assert (p.clip_kind, p.hint_game_id) == ("unresolved", None) and p.match_reason.startswith("no 2026 opponent")
    d = F.auto_decision(p, "Jeremiah Smith vs Alabama 2026")       # published under Other film: the title's year
    assert d is not None and d.game_id is None


def test_own_school_and_name_are_never_the_opponent():
    clip, res = resolve("Ohio State vs Ohio | Jeremiah Smith | 2025", at(2025, 9, 14))
    assert res.game.game_id == "401752827"                        # Ohio, not Ohio State
    clip, res = resolve("Jeremiah Smith Buckeyes 2026 vs Wolverines", at(2026, 11, 29))
    assert res.game.game_id == "401858540"                        # nicknames: Buckeyes are his, Wolverines Michigan


def _one(opp, school="Ohio State", season=2026, gid="1"):
    return _g(gid, season, "2026-10-01", 5, opp, school=school)


@pytest.mark.parametrize("title, schedule, expect", [
    ("X Player vs Miami 2026", ["Miami (OH)"], "Miami (OH)"),                     # the schedule disambiguates
    ("X Player vs Miami 2026", ["Miami (OH)", "Miami"], None),                    # two Miamis: ambiguous
    ("X Player vs Miami (OH) 2026", ["Miami (OH)", "Miami"], "Miami (OH)"),
    ("X Player vs Miami (FL) 2026", ["Miami (OH)", "Miami"], "Miami"),
    ("X Player vs Miami Ohio 2026", ["Miami"], None),                             # the other Miami: not his
    ("X Player vs Washington State 2026", ["Washington"], None),
    ("X Player vs Washington 2026", ["Washington State"], None),
    ("X Player vs Washington 2026", ["Washington", "Washington State"], "Washington"),
    ("X Player vs Wazzu 2026", ["Washington", "Washington State"], "Washington State"),
    ("X Player vs Penn St 2026", ["Penn State"], "Penn State"),
    ("X Player vs Ole Miss 2026", ["Ole Miss"], "Ole Miss"),
    ("X Player vs Mississippi 2026", ["Ole Miss"], "Ole Miss"),
    ("X Player vs Mississippi State 2026", ["Ole Miss"], None),
    ("X Player vs UCF 2026", ["UCF"], "UCF"),
    ("X Player vs Central Florida 2026", ["UCF"], "UCF"),
    ("X Player vs South Florida 2026", ["Florida"], None),
    ("X Player vs Southern Cal 2026", ["USC"], "USC"),
    ("X Player vs USC 2026", ["USC"], "USC"),
    ("X Player vs Texas A&M 2026", ["Texas"], None),
    ("X Player vs Texas A&M 2026", ["Texas A&M", "Texas"], "Texas A&M"),
    ("X Player vs Central Michigan 2026", ["Michigan"], None),
    ("X Player vs Hawaii 2026", ["Hawai'i"], "Hawai'i"),
])
def test_school_aliases(title, schedule, expect):
    games = [_one(o, gid=str(i)) for i, o in enumerate(schedule)]
    names = tuple(F.name_forms("X Player"))
    _, res = resolve(title, at(2026, 10, 2), games, names)
    assert (res.game.opponent if res.game else None) == expect, res.reason


def test_normalize_school_keys():
    assert F.normalize_school("Miami (OH)") == "miami (oh)"
    assert F.normalize_school("Penn St.") == "penn state"
    assert F.normalize_school("St. John's (MN)") == "saint johns (mn)"
    assert F.normalize_school("Hawai'i") == "hawaii"
    assert F.normalize_school("Texas A&M") == "texas a and m"
    assert F.normalize_school("San José State") == "san jose state"


def test_several_opponents_are_ambiguous():
    _, res = resolve("Jeremiah Smith vs Michigan and Penn State 2025", at(2025, 12, 1))
    assert res.game is None and res.reason.startswith("several opponents named")


# ------------------------------------------------------------------------------------------------ rematches

REMATCH = OSU_2026 + [B1G_2026]


def test_a_rematch_needs_corroboration():
    # the round words
    _, res = resolve("Jeremiah Smith vs Indiana | Big Ten Championship 2026", at(2026, 12, 20), REMATCH)
    assert res.game.game_id == "999990001" and res.reason.startswith("rematch: indiana, round big ten championship")
    # the week
    _, res = resolve("Jeremiah Smith vs Indiana Week 7 2026", at(2026, 12, 20), REMATCH)
    assert res.game.game_id == "401858488" and "week 7" in res.reason
    # uploaded within three days of one of them
    _, res = resolve("Jeremiah Smith vs Indiana 2026", at(2026, 12, 7), REMATCH)
    assert res.game.game_id == "999990001" and res.reason == "rematch: date 2026-12-05"
    # uploaded before the second game was played: only the first one can be on it
    _, res = resolve("Jeremiah Smith vs Indiana 2026", at(2026, 11, 1), REMATCH)
    assert res.game.game_id == "401858488" and "only one played by the upload" in res.reason
    # nothing tells them apart: unresolved
    _, res = resolve("Jeremiah Smith vs Indiana 2026", at(2026, 12, 20), REMATCH)
    assert res.game is None and res.reason.startswith("rematch: 2 indiana games in 2026")


def test_the_real_2025_indiana_game_is_the_championship_only():
    _, res = resolve("Jeremiah Smith vs Indiana Big Ten Championship 2025", at(2025, 12, 8))
    assert res.game.game_id == "401777353" and res.reason.startswith("unique:")
    # a round the only game was not played in contradicts it
    _, res = resolve("Jeremiah Smith vs Michigan Rose Bowl 2026", at(2026, 12, 20))
    assert res.game is None and "regular-season game" in res.reason


def test_never_by_the_player_name_alone():
    # the name gives the athlete (his proposal), never the game: no opponent → no game, whatever the date
    for t in ("Jeremiah Smith 2026 | Ohio State WR", "Jeremiah Smith Goes OFF"):
        clip, res = resolve(t, at(2026, 11, 29))
        assert res.game is None


# ------------------------------------------------------------------------------------------------ the scan's proposals

def test_proposals_without_a_schedule_wait_for_it():
    t = "Jeremiah Smith vs Michigan 2026"
    (p,) = _scan().proposals_for([F.Video("noschedule1", title=t, published_at=at(2026, 11, 29))], [SMITH], [])
    assert (p.clip_kind, p.match_reason, p.hint_game_id) == ("unresolved", F.NO_SCHEDULE, None)
    (p,) = _scan().proposals_for([F.Video("noschedule1", title=t, published_at=at(2026, 11, 29))], [SMITH], [],
                                 college_games={(2027, "5079720"): OSU})
    d = F.auto_decision(p, t)
    assert (d.game_id, d.opponent, d.week, d.phase, d.game_date, d.team, d.scope) == \
        ("401858540", "Michigan", 13, "regular", date(2026, 11, 28), "Ohio State", "game")


def test_the_scan_sources_name_the_new_columns():
    from pathlib import Path
    sql = (Path(__file__).resolve().parents[1] / "scripts" / "hosted_film.sql").read_text()
    for k in F.CLIP_KINDS:
        assert sql.count(f"'{k}'") >= 2, k                          # film.review and film.pin_check
    view = sql[sql.index("create or replace view film.published_prospect"):sql.index("comment on view film.published_prospect")]
    assert view.index("r.angle, r.tags") < view.index("r.clip_kind, r.match_reason, r.game_date, r.team")


# ------------------------------------------------------------------------------------------------ against Postgres

GAME_LOG_SQL = """
create table if not exists prospects.college_game (game_id text primary key, season int, updated_at timestamptz);
do $$ begin
  if to_regclass('prospects.game_log') is null then
    create table prospects.game_log (class_year int, athlete_id text, season int, game_id text, week int, phase text,
      round_words text, kickoff_at timestamptz, game_date date, team_id text, school text, opponent_id text,
      opponent text, home_away text, team_points int, opp_points int, result text, completed bool, status text);
  end if;
end $$;
"""


def _schedule(games, cy=2027, aid="5079720"):
    """The athlete's schedule: through the pipeline's tables when prospects.game_log is its view (§ 1 merged), else into
    a stand-in table of the view's columns. Every game a played one (a box line)."""
    view = _q("select relkind from pg_class c join pg_namespace n on n.oid = c.relnamespace "
              "where n.nspname = 'prospects' and c.relname = 'game_log'")
    if view and view[0][0] == "v":
        for g in games:
            opp_id = str(abs(hash(g.opponent)) % 100000)
            _q("insert into prospects.college_game (game_id, season, week, season_type, phase, game_date, neutral, "
               "completed, status, home_id, home_school, away_id, away_school, round_words, updated_at) values "
               "(%s, %s, %s, %s, %s, %s, false, true, 'final', '194', %s, %s, %s, %s, now() - interval '1 day') "
               "on conflict do nothing", g.game_id, g.season, g.week, "postseason" if g.phase == "post" else "regular",
               g.phase, g.game_date, g.school, opp_id, g.opponent, g.round_words)
            _q("insert into prospects.college_player_game (game_id, athlete_id, season, team_id, rec) values "
               "(%s, %s, %s, '194', 5) on conflict do nothing", g.game_id, aid, g.season)
        return
    _q(GAME_LOG_SQL)
    for g in games:
        _q("insert into prospects.college_game (game_id, season, updated_at) values (%s, %s, now() - interval '1 day') "
           "on conflict do nothing", g.game_id, g.season)
        _q("insert into prospects.game_log (class_year, athlete_id, season, game_id, week, phase, round_words, game_date, "
           "school, opponent, completed, status) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true, 'played')",
           cy, aid, g.season, g.game_id, g.week, g.phase, g.round_words, g.game_date, g.school, g.opponent)


def _set_date(game_id, d):
    view = _q("select relkind from pg_class c join pg_namespace n on n.oid = c.relnamespace "
              "where n.nspname = 'prospects' and c.relname = 'game_log'")[0][0] == "v"
    if view:
        _q("update prospects.college_game set game_date = %s, updated_at = now() where game_id = %s", d, game_id)
    else:
        _q("update prospects.game_log set game_date = %s where game_id = %s", d, game_id)
        _q("update prospects.college_game set updated_at = now() where game_id = %s", game_id)


def _cache(vid, title, published, embeddable=True):
    _q("insert into film.video_cache (video_id, channel_id, channel_title, title, description, published_at, duration_s, "
       "privacy, upload_status, embeddable, available, checked_at, expires_at) values (%s, %s, 'Some Channel', %s, '', "
       "%s, 600, 'public', 'processed', %s, true, now(), now() + interval '20 days')",
       vid, "UC" + "z" * 22, title, published, embeddable)
    _q("insert into film.playback (video_id, status) values (%s, %s) on conflict (video_id) do update set "
       "status = excluded.status", vid, "untested" if embeddable else "restricted")


def _review(vid, decision="approved", reviewer="auto", season=None, scope=None, coverage=None, game_id=None,
            clip_kind=None):
    _q("insert into film.review (video_id, proposed_class_year, proposed_athlete_id, class_year, athlete_id, matched_on, "
       "decision, reviewer, season, scope, coverage, game_id, clip_kind) values (%s, 2027, '5079720', 2027, '5079720', "
       "'title: jeremiah smith', %s, %s, %s, %s, %s, %s, %s)",
       vid, decision, reviewer, season, scope, coverage, game_id, clip_kind)


def _rows():
    return {v: rest for v, *rest in _q(
        "select video_id, decision, reviewer, clip_kind, game_id, coalesce(hint_game_id, game_id), season, scope, "
        "coverage, opponent, game_date, team, match_reason from film.review where athlete_id = '5079720'")}


SMITH_VIDEOS = [  # the production state: nine unidentified uploads and the season reel
    ("jsmichigan1", "Jeremiah Smith vs Michigan 2026 🔥 | 8 Catches, 90 Yards & 3 TDs | Ohio State WR", at(2026, 11, 29)),
    ("nwcondensed", "Northwestern vs Ohio State Condensed Game | Jeremiah Smith BREAKS Big Ten Record", at(2026, 11, 15)),
    ("jsindiana26", "Jeremiah Smith vs Indiana (2026) | Every Target & Run | Record-Tying TD", at(2026, 10, 19)),
    ("mdcondensed", "Maryland vs #5 Ohio State Condensed Game | Jeremiah Smith DOMINATES! | 2026", at(2026, 10, 11)),
    ("iacondensed", "Ohio State vs Iowa Condensed Game | Jeremiah Smith Goes OFF | 2026", at(2026, 10, 4)),
    ("jstexas2026", "Jeremiah Smith Targets vs Texas | Ohio State 2026", at(2026, 9, 14)),
    ("jsballstate", "Jeremiah Smith vs Ball State 2026 | Every play", at(2026, 9, 6)),
    ("jsminnesota", "Jeremiah Smith vs Minnesota 2025", at(2025, 10, 6)),
    ("jswashingtn", "Jeremiah Smith vs Washington 2025", at(2025, 9, 29)),
    ("MhacadRYgpQ", "Jeremiah Smith 2025 Ohio State Buckeyes Sophomore Season Highlights 🏈 FOX College Football",
     at(2026, 1, 25)),
]


@pg
def test_pg_the_backfill_identifies_the_production_uploads_and_never_overrides_a_person():
    import psycopg
    S = _scan()
    _reset()
    for vid, title, pub in SMITH_VIDEOS:
        _cache(vid, title, pub, embeddable=vid != "jstexas2026")
        _review(vid, season=2025 if vid == "MhacadRYgpQ" else 2026, scope="season" if vid == "MhacadRYgpQ" else "game",
                coverage="highlights")
    # a person's decisions: a link to another game, and a rejection
    _cache("humanlinked", "Jeremiah Smith vs Michigan 2026 | Every Target", at(2026, 11, 30))
    _review("humanlinked", reviewer="andrew", season=2026, scope="game", coverage="every_target", game_id="401858531")
    _cache("humanreject", "Jeremiah Smith vs Nebraska 2026", at(2026, 11, 22))
    _review("humanreject", decision="rejected", reviewer="andrew")
    # a pending row from before (no year: it waited) — the schedule now resolves it, and it approves itself
    _cache("pendingrow1", "Jeremiah Smith vs Oregon | Every Target", at(2026, 11, 8))
    _review("pendingrow1", decision="pending", reviewer=None)
    targets = [SMITH]
    # first: no prospects.game_log yet — classification only, games wait
    with psycopg.connect(DSN) as conn:
        assert not S.load_college_games(conn)                           # None, or {} once § 1 is merged
        S.reconcile_college(conn, targets, None, auto=True)
        conn.commit()
    r = _rows()
    assert r["jsmichigan1"][2:4] == ["unresolved", None] and r["MhacadRYgpQ"][2] == "season_reel"
    assert r["humanlinked"][2:4] == ["player_game", "401858531"]          # a person's link is kept
    assert r["pendingrow1"][0] == "pending"
    # then the schedule arrives
    _schedule(OSU)
    with psycopg.connect(DSN) as conn:
        cg = S.load_college_games(conn)
        assert len(cg[(2027, "5079720")]) == 26
        st = S.reconcile_college(conn, targets, cg, auto=True)
        conn.commit()
    assert st["approved"] == 1
    r = _rows()
    want = {"jsmichigan1": ("player_game", "401858540"), "nwcondensed": ("condensed_game", "401858522"),
            "jsindiana26": ("player_game", "401858488"), "mdcondensed": ("condensed_game", "401858483"),
            "iacondensed": ("condensed_game", "401858473"), "jstexas2026": ("player_game", "401856682"),
            "jsballstate": ("player_game", "401858432"), "jsminnesota": ("player_game", "401752859"),
            "jswashingtn": ("player_game", "401752852"), "MhacadRYgpQ": ("season_reel", None),
            "pendingrow1": ("player_game", "401858514")}
    for vid, (kind, gid) in want.items():
        assert (r[vid][2], r[vid][3]) == (kind, gid), (vid, r[vid])
        assert r[vid][1] == "auto"                                         # the trigger kept the scan's rows the scan's
    assert r["jsmichigan1"][6:12] == ["game", "other", "Michigan", date(2026, 11, 28), "Ohio State",
                                      "unique: opponent michigan, season 2026, school ohio state"]
    assert r["jsminnesota"][5] == 2025 and r["MhacadRYgpQ"][5:7] == [2025, "season"]
    assert r["humanlinked"][1:4] == ["andrew", "player_game", "401858531"]
    assert r["humanreject"][0:3] == ["rejected", "andrew", "unresolved"]          # classified once, link kept
    assert r["humanreject"][3] is None
    # the published view carries the new columns at its end
    cols = [c for (c,) in _q("select column_name from information_schema.columns where table_schema = 'film' "
                             "and table_name = 'published_prospect' order by ordinal_position")]
    assert cols[-4:] == ["clip_kind", "match_reason", "game_date", "team"]
    assert _q("select clip_kind, game_id, game_date, team from film.published_prospect where video_id = 'nwcondensed'") \
        == [("condensed_game", "401858522", date(2026, 11, 14), "Ohio State")]
    pin_cols = [c for (c,) in _q("select column_name from information_schema.columns where table_schema = 'film' "
                                 "and table_name = 'published_pin' order by ordinal_position")]
    assert pin_cols[-1] == "clip_kind"
    # a second pass changes nothing (resolved rows are skipped until the schedule changes)
    before = _q("select review_id, reviewed_at, matched_at from film.review order by 1")
    with psycopg.connect(DSN) as conn:
        assert S.reconcile_college(conn, targets, S.load_college_games(conn), auto=True)["changed"] == 0
        conn.commit()
    after = _q("select review_id, reviewed_at, matched_at from film.review order by 1")
    moved = [a for a, b in zip(before, after, strict=True) if a != b]
    assert all(_q("select game_id from film.review where review_id = %s", m[0])[0][0] is None for m in moved)
    # the schedule changes (a corrected date): resolved rows are resolved again, with the new date
    _set_date("401858540", date(2026, 11, 27))
    with psycopg.connect(DSN) as conn:
        S.reconcile_college(conn, targets, S.load_college_games(conn), auto=True)
        conn.commit()
    assert _rows()["jsmichigan1"][9] == date(2026, 11, 27)
    # a yardage milestone once read as the season 2000: withdrawn, never published again under a season nobody named
    _cache("milestone01", "Jeremiah Smith | 2000 Career Receiving YDs | Ohio State Football", at(2026, 9, 26))
    _review("milestone01", season=2000, scope="multi_game", coverage="other")
    with psycopg.connect(DSN) as conn:
        S.reconcile_college(conn, targets, S.load_college_games(conn), auto=True)
        conn.commit()
    assert _q("select decision, reviewer, hint_season from film.review where video_id = 'milestone01'") == [("pending", None, 2026)]
    # a person editing an auto row through the inbox becomes its reviewer (the scan's flag is per transaction)
    _q("update film.inbox set coverage = 'every_catch' where video_id = 'jsballstate'")
    assert _rows()["jsballstate"][1] not in ("auto", None)


@pg
def test_pg_the_scan_resolves_new_uploads_logs_per_season_and_searches_reels_and_games():
    import psycopg

    from tests.test_film_auto import AutoTube, _it
    S = _scan()
    _reset()
    _q("delete from film.source")
    today = datetime.now(UTC).date()
    recent = today - timedelta(days=3)
    games = [*OSU, _g("888880001", F.season_start(today).year, recent.isoformat(), 14, "Michigan State")]
    _schedule(games)
    _q("update prospects.board set school = 'Ohio State' where athlete_id = '5079720'")
    cat = [_it("jsmichigan1", "Jeremiah Smith vs Michigan 2026 | Ohio State WR", at(2026, 11, 29), "df"),
           _it("jsrestrict1", "Jeremiah Smith vs Alabama 2026", at(2026, 12, 1), "df", embeddable=False)]
    q_game = f"Jeremiah Smith vs Michigan State {F.season_start(today).year}"
    tube = AutoTube(cat, {}, found={q_game: ["jsmichigan1", "jsrestrict1"]})
    lines: list[str] = []
    with psycopg.connect(DSN) as conn:
        tasks = S.college_tasks(conn, today)
        kinds = [(t.kind, t.query) for t in tasks]
        assert ("prospect_game", q_game) in kinds
        reel = [q for k, q in kinds if k == "prospect_reel" and "Jeremiah Smith" in q]
        assert reel == [] or reel[0].startswith("Jeremiah Smith Ohio State ")
        st = S.run(conn, S.YouTube("unused", http=tube), pages=1, backfill_since=None, dry_run=False,
                   log=lines.append, auto=True, search_units=1000, targets=[SMITH], nfl_targets=[])
    assert _q("select decision, reviewer, game_id, clip_kind from film.review where video_id = 'jsmichigan1'") == \
        [("approved", "auto", "401858540", "player_game")]
    assert any(x.startswith("film: college 2026:") and "1 matched game(s)" in x for x in lines), lines
    assert "2026" in {str(k) for k in st["college_seasons"]}
    assert _q("select kind, game_id from film.search_log where kind = 'prospect_game'") == [("prospect_game", "888880001")]


def test_the_seasons_sort_newest_first_with_an_unknown_one_last():
    """2026-12-20 to 27: an upload with no season made the scan compare 'unknown' with a year and stop there."""
    S = _scan()
    assert [k for k, _ in S.newest_first({2025: {}, "unknown": {}, 2026: {}})] == [2026, 2025, "unknown"]
    assert S.newest_first({}) == []


@pg
def test_pg_a_scan_with_an_unknown_season_reaches_its_end():
    """The refresh of approved uploads and the scan's own log come after the per-season lines: both must happen."""
    import psycopg

    from tests.test_film_auto import AutoTube, _it
    S = _scan()
    _reset()
    _q("delete from film.source")
    cat = [_it("jsnoseason1", "Jeremiah Smith Highlights", at(2026, 11, 29), "df"),
           _it("jsmichigan1", "Jeremiah Smith vs Michigan 2026 | Ohio State WR", at(2026, 11, 29), "df")]
    for vid, title in (("jsnoseason1", cat[0]["snippet"]["title"]), ("jsmichigan1", cat[1]["snippet"]["title"])):
        _cache(vid, title, at(2026, 11, 29))
    _review("jsnoseason1", decision="pending", reviewer=None)
    _review("jsmichigan1", season=2026, scope="game", coverage="highlights")
    _q("update film.video_cache set checked_at = now() - interval '25 days', expires_at = now() + interval '5 days'")
    _q("update film.video_cache set published_at = null where video_id = 'jsnoseason1'")      # no year, no upload date
    lines: list[str] = []
    with psycopg.connect(DSN) as conn:
        st = S.run(conn, S.YouTube("unused", http=AutoTube(cat, {})), pages=1, backfill_since=None, dry_run=False,
                   log=lines.append, auto=False, targets=[SMITH], nfl_targets=[])
    assert set(st["college_seasons"]) == {2026, "unknown"}, st["college_seasons"]
    assert [x.split(":")[1] for x in lines if x.startswith("film: college ")] == [" college 2026", " college unknown"]
    assert _q("select count(*) from film.video_cache where video_id like 'js%' and expires_at < now() + interval '20 days'") == [(0,)]
    assert _q("select count(*) from film.scan_log") == [(1,)]


@pg
def test_pg_the_report_counts_the_top_50_and_the_board_apart():
    import importlib.util
    from pathlib import Path

    import psycopg
    spec = importlib.util.spec_from_file_location("film_report", Path(__file__).resolve().parents[1] / "scripts" /
                                                  "film_report.py")
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    _reset()
    for vid, title, pub in SMITH_VIDEOS[:2] + SMITH_VIDEOS[-1:]:
        _cache(vid, title, pub)
        _review(vid, season=2026, scope="game", coverage="highlights")
    _schedule(OSU)
    S = _scan()
    with psycopg.connect(DSN) as conn:
        S.reconcile_college(conn, [SMITH], S.load_college_games(conn), auto=True)
        conn.commit()
    with psycopg.connect(DSN) as conn:
        r = R.collect(conn)
    c = r["college"]
    assert set(c) == {"top50", "board"}
    assert c["board"]["with_season_reel"] == 1 and c["board"]["with_game_film"] == 1
    assert c["board"]["exact_game_matches"] == 2 and c["board"]["condensed_games"] == 1
    assert c["top50"]["prospects"] == 1                                     # Arch Manning only (consensus-linked)
    assert c["top50"]["with_season_reel"] == 0
    md = R.markdown(r)
    assert "College film (DY-11)" in md and "| Consensus top 50 | Full board |" in md
