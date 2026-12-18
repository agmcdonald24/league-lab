"""DY-8b round 3: the player card's film fixtures (web/fixtures/film/card/; served by e2e/fixtures.ts's "card" block
ahead of the older per-player files). Hand-built FilmItems (docs/FILM_ROOM.md "Round 3 contract": source_priority,
playback, angle, tags, group_key). SUT1M56jxsc and WjMnL5Cl3Wc are the real public uploads the owner's brief names;
every other video id is a fixture (fixture…) and every channel id is a fixture (UCfixture…), never a real channel.
    python3 web/fixtures/film/make_card_fixtures.py
Writes:
  card/player_00-0037248.json  James Cook 2026: Week 12 vs KC (2026_12_KC_BUF) — STACKED SUT1M56jxsc + a Curtain Call
                               alternative (priority 10, leads by default); Week 9 (restricted only); Week 5 (two
                               sources, for the playback fallback); a season reel
  card/player_00-0037834.json  Brock Purdy 2026: Week 15 at LAC (2026_15_SF_LAC) — four sources incl. NBC WjMnL5Cl3Wc;
                               Week 2 vs MIA (2026_02_MIA_SF, a game his game-log fixture has)
  card/games_00-0037248.json   Cook's 2026 game rows (bye in Week 7; Week 12's id 2026_12_KC_BUF; a real zero and a null)
  card/card_00-0037248.json    Cook's card in the test league (Derrick Henry's recorded card, renamed: a fixture)
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "card"
FIXTURES = HERE.parent
CH = {
    "Curtain Call Replays": ("UCfixtureCurtainCall0000", 10),
    "STACKED Fantasy | Film Breakdowns": ("UCfixtureSTACKEDfilm0000", 50),
    "NBC Sports": ("UCfixtureNBCSports000000", 50),
    "Fixture Search Uploader": ("UCfixtureSearchUpldr0000", 90),
}
for c, _ in CH.values():
    assert re.fullmatch(r"UC[A-Za-z0-9_-]{22}", c), c


def clock(s):
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def item(vid, *, player, channel, title, section="game", season=2026, week=None, game_id=None, opponent=None, team=None,
         scope="game", coverage=None, coverage_words=None, embed=True, playback=None, markers=(), published="2026-12-01",
         duration_s=600, game_date=None, phase="regular", angle=None, tags=None):
    assert re.fullmatch(r"[A-Za-z0-9_-]{11}", vid), vid
    cid, prio = CH[channel]
    pid = player["gsis_id"]
    group = f"n:{pid}:{season}:{phase}:{game_id}" if game_id else f"s:{pid}:nfl:{season}:{scope}"
    return {
        "video_id": vid, "kind": "film", "section": section, "title": title,
        "channel": channel, "channel_id": cid, "channel_url": f"https://www.youtube.com/channel/{cid}",
        "published": published, "length": clock(duration_s), "duration_s": duration_s,
        "level": "nfl", "player": player, "season": season, "phase": phase, "week": week, "game_id": game_id,
        "game_date": game_date, "opponent": opponent, "team": team, "scope": scope, "coverage": coverage,
        "coverage_words": coverage_words, "verified": False, "embed": embed,
        "embed_url": f"https://www.youtube-nocookie.com/embed/{vid}" if embed else None,
        "watch_url": f"https://www.youtube.com/watch?v={vid}",
        "markers": [{"start_s": s, "label": l, "at": clock(s), "game_id": game_id, "watch_url": f"https://www.youtube.com/watch?v={vid}&t={s}s"} for s, l in markers],
        "source_priority": prio,
        "playback": playback or ("untested" if embed else "restricted"),
        "angle": angle, "tags": tags or [], "group_key": group,
    }


COOK = {"gsis_id": "00-0037248", "class_year": None, "athlete_id": None, "name": "James Cook", "position": "RB", "team": "BUF", "school": None}
PURDY = {"gsis_id": "00-0037834", "class_year": None, "athlete_id": None, "name": "Brock Purdy", "position": "QB", "team": "SF", "school": None}

cook = [
    item("SUT1M56jxsc", player=COOK, channel="STACKED Fantasy | Film Breakdowns", title="James Cook Week 12 film breakdown (fixture title)",
         week=12, game_id="2026_12_KC_BUF", opponent="KC", team="BUF", coverage="every_touch", coverage_words="Every touch, as the uploader describes it",
         markers=[(0, "Reception"), (218, "Touchdown"), (288, "Nullified run")], published="2026-11-25", duration_s=402, game_date="2026-11-23"),
    item("fixtureCC12", player=COOK, channel="Curtain Call Replays", title="Chiefs at Bills, Week 12: every James Cook touch (fixture title)",
         week=12, game_id="2026_12_KC_BUF", opponent="KC", team="BUF", coverage="every_touch", coverage_words="Every touch, as the uploader describes it",
         playback="confirmed", published="2026-11-24", duration_s=731, game_date="2026-11-23"),
    item("fixtureCk09", player=COOK, channel="STACKED Fantasy | Film Breakdowns", title="James Cook vs Dolphins, Week 9 (fixture: embedding off)",
         week=9, game_id="2026_09_MIA_BUF", opponent="MIA", team="BUF", coverage="every_touch", coverage_words="Every touch, as the uploader describes it",
         embed=False, published="2026-11-03", duration_s=380, game_date="2026-11-02"),
    item("fixtureCk05", player=COOK, channel="Curtain Call Replays", title="Bills at Texans, Week 5: James Cook (fixture title)",
         week=5, game_id="2026_05_BUF_HOU", opponent="HOU", team="BUF", coverage="every_touch", coverage_words="Every touch, as the uploader describes it",
         published="2026-10-06", duration_s=640, game_date="2026-10-05"),
    item("fixtureCk5b", player=COOK, channel="STACKED Fantasy | Film Breakdowns", title="James Cook Week 5 film breakdown (fixture title)",
         week=5, game_id="2026_05_BUF_HOU", opponent="HOU", team="BUF", coverage="highlights", coverage_words="Highlights",
         published="2026-10-07", duration_s=300, game_date="2026-10-05"),
    item("fixtureCkS1", player=COOK, channel="STACKED Fantasy | Film Breakdowns", title="James Cook 2026 season so far (fixture title)",
         section="season", scope="season", coverage="highlights", coverage_words="Highlights", published="2026-11-10", duration_s=900),
]
purdy = [
    item("WjMnL5Cl3Wc", player=PURDY, channel="NBC Sports", title="49ers at Chargers, Week 15: Brock Purdy highlights (fixture title)",
         week=15, game_id="2026_15_SF_LAC", opponent="LAC", team="SF", coverage="highlights", coverage_words="Highlights",
         playback="confirmed", published="2026-12-15", duration_s=480, game_date="2026-12-14"),
    item("fixturePu1a", player=PURDY, channel="Curtain Call Replays", title="49ers at Chargers, Week 15: every Purdy dropback (fixture title)",
         week=15, game_id="2026_15_SF_LAC", opponent="LAC", team="SF", coverage="every_dropback", coverage_words="Every dropback, as the uploader describes it",
         published="2026-12-15", duration_s=1260, game_date="2026-12-14"),
    item("fixturePu1b", player=PURDY, channel="STACKED Fantasy | Film Breakdowns", title="Brock Purdy Week 15 film breakdown (fixture title)",
         week=15, game_id="2026_15_SF_LAC", opponent="LAC", team="SF", coverage="every_dropback", coverage_words="Every dropback, as the uploader describes it",
         published="2026-12-16", duration_s=540, game_date="2026-12-14", angle="all22", tags=["qb_concepts"]),
    item("fixturePu1c", player=PURDY, channel="Fixture Search Uploader", title="Purdy vs Chargers every throw (fixture title)",
         week=15, game_id="2026_15_SF_LAC", opponent="LAC", team="SF", coverage="every_throw", coverage_words="Every throw, as the uploader describes it",
         published="2026-12-16", duration_s=700, game_date="2026-12-14"),
    item("fixturePu02", player=PURDY, channel="Curtain Call Replays", title="Dolphins at 49ers, Week 2: Brock Purdy (fixture title)",
         week=2, game_id="2026_02_MIA_SF", opponent="MIA", team="SF", coverage="every_dropback", coverage_words="Every dropback, as the uploader describes it",
         published="2026-09-22", duration_s=1100, game_date="2026-09-21"),
]


def dump(name, obj):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1) + "\n")


for p, mine in ((COOK, cook), (PURDY, purdy)):
    games = {}
    for f in mine:
        if f["game_id"]:
            games.setdefault(f["game_id"], []).append(f["video_id"])
    dump(f"player_{p['gsis_id']}.json", {"available": True, "gsis_id": p["gsis_id"], "season": 2026, "seasons": [2026],
                                         "items": mine, "games": games, "college": None, "words": None})

# Cook's 2026 game rows (the game log's shape): Week 7 a bye; Week 12 his game vs KC (a real 0 targets, no expected points)
SCHED = {1: ("2026_01_BUF_NYJ", "NYJ", False), 2: ("2026_02_NE_BUF", "NE", True), 3: ("2026_03_BUF_MIA", "MIA", False),
         4: ("2026_04_JAX_BUF", "JAX", True), 5: ("2026_05_BUF_HOU", "HOU", False), 6: ("2026_06_BUF_NE", "NE", False),
         8: ("2026_08_CAR_BUF", "CAR", True), 9: ("2026_09_MIA_BUF", "MIA", True), 10: ("2026_10_BUF_DEN", "DEN", False),
         11: ("2026_11_BUF_TB", "TB", False), 12: ("2026_12_KC_BUF", "KC", True), 13: ("2026_13_BUF_PIT", "PIT", False),
         14: ("2026_14_CIN_BUF", "CIN", True)}
rows = []
for wk, (gid, opp, home) in SCHED.items():
    carries = 14 + (wk * 3) % 9
    targets = 0 if wk == 12 else 2 + wk % 4
    rec = 0 if wk == 12 else targets - 1
    rows.append({
        "game_id": gid, "season": 2026, "season_type": "REG", "week": wk, "game_date": None, "team": "BUF", "opponent": opp,
        "is_home": home, "played": True, "roster_status": "ACT", "completions": 0, "attempts": 0, "passing_yards": 0, "passing_tds": 0,
        "passing_interceptions": 0, "sacks_suffered": 0, "carries": carries, "rushing_yards": carries * 5 - wk, "rushing_tds": 1 if wk % 3 == 0 else 0,
        "targets": targets, "receptions": rec, "receiving_yards": rec * 7, "receiving_tds": 0, "target_share": round(targets / 32, 4),
        "offense_snaps": 40 + wk, "offense_snap_pct": round((40 + wk) / 68, 4),
        "points": round(0.1 * (carries * 5 - wk) + (6 if wk % 3 == 0 else 0) + 0.5 * rec + 0.1 * rec * 7, 1),
        "expected_points": None if wk == 12 else round(10 + wk * 0.7, 2),
    })
dump("games_00-0037248.json", rows)

# Cook's card in the test league: Derrick Henry's recorded card, renamed (a fixture, not a real card of Cook)
raw = (FIXTURES / "player" / "9000000000000000001_00-0032764.json").read_text()
for a, b in (("00-0032764", "00-0037248"), ("Derrick Henry", "James Cook"), ("Henry", "Cook"), ("Baltimore", "Buffalo"), ('"BAL"', '"BUF"'), (" BAL", " BUF")):
    raw = raw.replace(a, b)
dump("card_00-0037248.json", json.loads(raw))
