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
SMITH = {"gsis_id": None, "class_year": 2027, "athlete_id": "9900001", "name": "Jeremiah Smith", "position": "WR", "team": None, "school": "Ohio State"}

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


# the catalog: e2e/fixtures.ts filters it per request like the API (season, week, position, q, type, channel, page)
dump("film_nfl.json", {"available": True, "level": "nfl", "items": nfl, "facets": facets(nfl), "latest": {"season": 2026, "week": 14},
                       "words": None})
dump("film_college.json", {"available": True, "level": "college", "items": college, "facets": facets(college), "latest": None, "words": None})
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
dump("prospect_2027_9900001.json", {"available": True, "class_year": 2027, "athlete_id": "9900001", "items": college, "highlights": 1, "game": 1, "words": None})
