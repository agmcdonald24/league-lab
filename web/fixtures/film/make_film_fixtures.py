"""DY-8b: hand-built Film Room fixtures (docs/FILM_ROOM.md's FilmItem). The video ids are real public uploads named in
the owner's design reference; the channel ids are fixtures (UCfixture…), never real channels. Run from anywhere:
    python3 web/fixtures/film/make_film_fixtures.py
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CH = {
    "STACKED Fantasy | Film Breakdowns": "UCfixtureSTACKEDfilm0000",
    "NFL": "UCfixtureNFLofficial0000",
    "Fixture Cutups": "UCfixtureCutups000000000",
    "CFB ON FOX": "UCfixtureCFBonFOX0000000",
    "DF Cutups": "UCfixtureDFCutups0000000",
    # ---- round 3: Curtain Call Replays is the real channel id the contract names (priority 10); the rest are fixtures
    "Curtain Call Replays": "UC_hzY5r_WT4C5gi0Tl2u0yg",
    "NBC Sports": "UCfixtureNBCSports000000",
    "Fixture College Cuts": "UCfixtureCollegeCuts0000",
}
for c in CH.values():
    assert re.fullmatch(r"UC[A-Za-z0-9_-]{22}", c), c


def clock(s):
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def item(vid, *, level, player, channel, title, section, season, week=None, game_id=None, opponent=None, team=None,
         scope="game", coverage=None, coverage_words=None, embed=True, markers=(), published="2026-12-01", duration_s=600, game_date=None, phase="regular"):
    assert re.fullmatch(r"[A-Za-z0-9_-]{11}", vid), vid
    cid = CH[channel]
    return {
        "video_id": vid, "kind": "film", "section": section, "title": title,
        "channel": channel, "channel_id": cid, "channel_url": f"https://www.youtube.com/channel/{cid}",
        "published": published, "length": clock(duration_s), "duration_s": duration_s,
        "level": level, "player": player, "season": season, "phase": phase, "week": week, "game_id": game_id,
        "game_date": game_date, "opponent": opponent, "team": team, "scope": scope, "coverage": coverage,
        "coverage_words": coverage_words, "verified": False, "embed": embed,
        "embed_url": f"https://www.youtube-nocookie.com/embed/{vid}" if embed else None,
        "watch_url": f"https://www.youtube.com/watch?v={vid}",
        "markers": [{"start_s": s, "label": l, "at": clock(s), "game_id": game_id, "watch_url": f"https://www.youtube.com/watch?v={vid}&t={s}s"} for s, l in markers],
    }


COOK = {"gsis_id": "00-0037248", "class_year": None, "athlete_id": None, "name": "James Cook", "position": "RB", "team": "BUF", "school": None}
ALLEN = {"gsis_id": "00-0034857", "class_year": None, "athlete_id": None, "name": "Josh Allen", "position": "QB", "team": "BUF", "school": None}
SMITH = {"gsis_id": None, "class_year": 2027, "athlete_id": "5079720", "name": "Jeremiah Smith", "position": "WR", "team": None, "school": "Ohio State"}

nfl = [
    item("o0asGzaUTO8", level="nfl", player=ALLEN, channel="NFL", title="Josh Allen's best plays from Week 14 (fixture title)",
         section="game", season=2026, week=14, game_id="2026_14_CIN_BUF", opponent="CIN", team="BUF", coverage="passes_and_runs",
         coverage_words="Throws and runs, as the uploader describes it", published="2026-12-08", duration_s=512, game_date="2026-12-07"),
    item("SUT1M56jxsc", level="nfl", player=COOK, channel="STACKED Fantasy | Film Breakdowns", title="James Cook Week 12 film breakdown (fixture title)",
         section="game", season=2026, week=12, game_id="2026_12_BUF_PIT", opponent="PIT", team="BUF", coverage="every_touch",
         coverage_words="Every touch, as the uploader describes it", markers=[(0, "Reception"), (218, "Touchdown"), (288, "Nullified run")],
         published="2026-11-25", duration_s=402, game_date="2026-11-23"),
    item("fixtureLnk1", level="nfl", player=ALLEN, channel="Fixture Cutups", title="Josh Allen vs Lions, every dropback (fixture: embedding off)",
         section="game", season=2026, week=2, game_id="2026_02_DET_BUF", opponent="DET", team="BUF", coverage="every_dropback",
         coverage_words="Every dropback, as the uploader describes it", embed=False, published="2026-09-16", duration_s=1520, game_date="2026-09-14"),
]
college = [
    item("_PMMwjYph0I", level="college", player=SMITH, channel="DF Cutups", title="Jeremiah Smith vs Texas, every target (fixture title)",
         section="game", season=2026, opponent="Texas", team="Ohio State", coverage="every_target",
         coverage_words="Every target, as the uploader describes it", markers=[(28, "Third down"), (231, "Touchdown"), (331, "Deep catch")],
         published="2026-09-02", duration_s=455),
    item("MhacadRYgpQ", level="college", player=SMITH, channel="CFB ON FOX", title="Jeremiah Smith 2025 season highlights (fixture title)",
         section="highlights", season=2025, scope="season", coverage="highlights", coverage_words="Highlights", published="2026-01-20", duration_s=611),
]


def facets(items):
    chans = {}
    for f in items:
        chans[f["channel_id"]] = f["channel"]
    return {
        "seasons": sorted({f["season"] for f in items}, reverse=True),
        "weeks": sorted({f["week"] for f in items if f["week"] is not None}),
        "positions": sorted({f["player"]["position"] for f in items}),
        "channels": [{"channel_id": k, "channel": v} for k, v in sorted(chans.items(), key=lambda kv: kv[1].lower())],
    }


def dump(name, obj):
    (HERE / name).write_text(json.dumps(obj, indent=1) + "\n")


# one NFL player's film (all seasons; the route keeps the asked season)
for p in (COOK, ALLEN):
    mine = [f for f in nfl if f["player"]["gsis_id"] == p["gsis_id"]]
    games = {}
    for f in mine:
        if f["game_id"]:
            games.setdefault(f["game_id"], []).append(f["video_id"])
    dump(f"player_{p['gsis_id']}.json", {"available": True, "gsis_id": p["gsis_id"], "season": 2026, "seasons": sorted({f["season"] for f in mine}, reverse=True),
                                         "items": mine, "games": games, "college": None, "words": None})
# the prospect's own film (the prospects endpoint, FilmItems)
dump("prospect_2027_5079720.json", {"available": True, "class_year": 2027, "athlete_id": "5079720", "items": college, "highlights": 1, "game": 1, "words": None})


# ---- DY-8b round 3: the Film Room's catalog for GET /api/film/groups (and the flat /api/film). Each raw upload gains
# source_priority, playback, angle, tags (docs/FILM_ROOM.md § "Round 3 contract"); e2e/fixtures.ts filters, groups,
# counts and pages it like the API. Purdy's Week 15 has four uploads that sit across the raw page boundary (raw rows
# 18, 19, 20 and 22 of a 20-row page): one group of 4. Curtain Call Replays leads it (priority 10). College: Smith's
# 2026 game vs Texas and his 2025 reel; the only "Texas State" game is raw row 23 (page two of the raw catalog).
PRIORITY = {"UC_hzY5r_WT4C5gi0Tl2u0yg": 10}


def r3(f, *, playback=None, angle=None, tags=None):
    g = dict(f)
    g["source_priority"] = PRIORITY.get(f["channel_id"], 50)
    g["playback"] = playback or ("restricted" if not f["embed"] else "untested")
    g["angle"] = angle
    g["tags"] = tags or []
    return g


PURDY = {"gsis_id": "00-0037834", "class_year": None, "athlete_id": None, "name": "Brock Purdy", "position": "QB", "team": "SF", "school": None}
P15 = dict(level="nfl", player=PURDY, season=2026, week=15, game_id="2026_15_SF_LAC", opponent="LAC", team="SF", game_date="2026-12-14")
purdy = [
    r3(item("fixtStack15", channel="STACKED Fantasy | Film Breakdowns", title="Brock Purdy Week 15 passing concepts vs Chargers, All-22 (fixture title)",
            section="game", coverage="every_dropback", coverage_words="Every dropback, as the uploader describes it", published="2026-12-16", duration_s=1104, **P15),
       angle="all22", tags=["qb_concepts"]),
    r3(item("fixtNFLpd15", channel="NFL", title="Brock Purdy's best throws from Week 15 (fixture title)", section="highlights",
            coverage="highlights", coverage_words="Highlights", published="2026-12-15", duration_s=402, **P15)),
    r3(item("WjMnL5Cl3Wc", channel="NBC Sports", title="49ers vs. Chargers: Brock Purdy every throw, Week 15 (fixture title)", section="game",
            coverage="passes_and_runs", coverage_words="Throws and runs, as the uploader describes it", published="2026-12-15", duration_s=1320, **P15)),
    r3(item("fixtCurtn15", channel="Curtain Call Replays", title="Brock Purdy every snap | Week 15 at Chargers (fixture title)", section="game",
            coverage="every_snap", coverage_words="Every snap, as the uploader describes it", published="2026-12-15", duration_s=2710, **P15),
       playback="confirmed"),
]
POS = ["WR", "RB", "TE", "WR"]
TEAMS = ["NYJ", "DAL", "MIA", "SEA", "KC", "DET", "PHI", "GB"]


def filler(n):
    who = {"gsis_id": f"00-00990{n:02d}", "class_year": None, "athlete_id": None, "name": f"Fixture Player {n:02d}", "position": POS[n % 4],
           "team": TEAMS[n % 8], "school": None}
    return r3(item(f"fixtFill{n:03d}", level="nfl", player=who, channel="Fixture Cutups", title=f"Fixture Player {n:02d} Week 15 every target (fixture title)",
                   section="game", season=2026, week=15, game_id=f"2026_15_FX{n:02d}", opponent=TEAMS[(n + 3) % 8], team=TEAMS[n % 8],
                   coverage="every_target", coverage_words="Every target, as the uploader describes it", published="2026-12-15", duration_s=300 + n))


fill = [filler(n) for n in range(1, 23)]
nfl_raw = fill[:18] + [purdy[0], purdy[1], purdy[2], fill[18], purdy[3]] + fill[19:] + [r3(f) for f in nfl]

PROS = ["QB", "RB", "WR", "TE"]
SCHOOLS = ["Michigan", "Georgia", "Oregon", "LSU", "Alabama", "Penn State"]


def prospect(n):
    who = {"gsis_id": None, "class_year": 2027 + n % 2, "athlete_id": f"99{n:05d}", "name": f"Fixture Prospect {n:02d}", "position": PROS[n % 4],
           "team": None, "school": SCHOOLS[n % 6]}
    opp = "Texas State" if n == 23 else SCHOOLS[(n + 2) % 6]
    return r3(item(f"fixtColl{n:03d}", level="college", player=who, channel="Fixture College Cuts", title=f"Fixture Prospect {n:02d} vs {opp} (fixture title)",
                   section="game", season=2026, game_id=f"fx_2026_{n:02d}", opponent=opp, team=SCHOOLS[n % 6], coverage="every_touch",
                   coverage_words="Every touch, as the uploader describes it", published="2026-10-01", duration_s=400 + n))


SMITH_GAME = dict(college[0], game_id="fx_2026_osu_tex", game_date="2026-09-05")
college_raw = [r3(SMITH_GAME), r3(college[1])] + [prospect(n) for n in range(1, 24)]


def facets3(items):
    f = facets(items)
    f["opponents"] = sorted({i["opponent"] for i in items if i["opponent"]})
    f["schools"] = sorted({i["team"] for i in items if i["level"] == "college" and i["team"]})
    f["class_years"] = sorted({i["player"]["class_year"] for i in items if i["player"]["class_year"]}, reverse=True)
    f["coverages"] = sorted({i["coverage"] for i in items if i["coverage"]})
    return f


dump("film_nfl.json", {"available": True, "level": "nfl", "items": nfl_raw, "facets": facets3(nfl_raw), "latest": {"season": 2026, "week": 15}, "words": None})
dump("film_college.json", {"available": True, "level": "college", "items": college_raw, "facets": facets3(college_raw), "latest": None, "words": None})
