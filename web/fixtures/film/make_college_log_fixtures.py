"""DY-11 web fixtures, HAND-WRITTEN by the web worker (docs/COLLEGE_FILM.md § 3 shapes) until the API worker records
the official ones from api/tests (which then replace these files):

  web/fixtures/college_log_2027_5079720.json       GET /api/prospects/2027/5079720/log          (the default: 2025)
  web/fixtures/college_log_2027_5079720_2026.json  GET /api/prospects/2027/5079720/log?season=2026 (an EXCERPT)
  web/fixtures/film_prospects.json                 GET /api/film/prospects

Jeremiah Smith's 2025 rows are the real facts given in the DY-11 brief (CFBStats / cfbfastR-cfb-data: 14 Ohio State
dates, 13 with a receiving row, 87 / 1,243 / 12; Rutgers has no box row) and the real uploads (Football Junkies'
Washington and Minnesota cuts, CFB ON FOX's season reel). Game ids are fixture ids (`fx2025osu..`), not ESPN's. The
2026 file holds only the Texas row of the existing film fixture (fixture title, fixture channel, no box row here) and
the 2026 totals; its schedule is not reproduced. The other prospects of film_prospects.json are the fixture prospects
of film_college.json.

    python3 web/fixtures/film/make_college_log_fixtures.py
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
NOTE = "HAND-WRITTEN by the DY-11 web worker (web/fixtures/film/make_college_log_fixtures.py); replace with the API's recorded fixture"

SMITH = {
    "gsis_id": None,
    "class_year": 2027,
    "athlete_id": "5079720",
    "name": "Jeremiah Smith",
    "position": "WR",
    "team": None,
    "school": "Ohio State",
}


def item(vid, title, channel, channel_id, length, dur, season, clip_kind, coverage, coverage_words, *, game_id=None, game_date=None, opponent=None, week=None, phase="regular", match_reason=None, player=SMITH, published=None):
    section = {"season_reel": "season", "partial_season": "season", "player_game": "game", "condensed_game": "condensed"}.get(clip_kind, "other")
    return {
        "video_id": vid,
        "kind": "film",
        "section": section,
        "title": title,
        "channel": channel,
        "channel_id": channel_id,
        "channel_url": f"https://www.youtube.com/channel/{channel_id}",
        "published": published,
        "length": length,
        "duration_s": dur,
        "level": "college",
        "player": player,
        "season": season,
        "phase": phase,
        "week": week,
        "game_id": game_id,
        "game_date": game_date,
        "opponent": opponent,
        "team": player.get("school"),
        "scope": "season" if clip_kind in ("season_reel", "partial_season") else "game",
        "coverage": coverage,
        "coverage_words": coverage_words,
        "verified": False,
        "embed": True,
        "embed_url": f"https://www.youtube-nocookie.com/embed/{vid}",
        "watch_url": f"https://www.youtube.com/watch?v={vid}",
        "markers": [],
        "source_priority": 50,
        "playback": "untested",
        "angle": None,
        "tags": [],
        "clip_kind": clip_kind,
        "match_reason": match_reason,
    }


REEL = item(
    "MhacadRYgpQ",
    "Jeremiah Smith 2025 Ohio State Buckeyes Sophomore Season Highlights 🏈 FOX College Football",
    "CFB ON FOX",
    "UCpwix-O6ceqMgdxhqIynzFA",
    "11:41",
    701,
    2025,
    "season_reel",
    "highlights",
    "Highlights",
)
FJ = ("Football Junkies", "UCuWgxnaS2jY0Tr0z5PzvQlw")

STATS_KEYS = ["rec", "rec_yds", "rec_td", "rec_long", "targets", "rush_att", "rush_yds", "rush_td", "rush_long", "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int"]


def stats(rec, yds, td):
    s = dict.fromkeys(STATS_KEYS)
    s.update(rec=rec, rec_yds=yds, rec_td=td)
    return s


# date, week, phase, round, home_away, opponent, outcome, team_pts, opp_pts, line (None: no box row)
GAMES_2025 = [
    ("2025-08-30", 1, "regular", None, "home", "Texas", "W", 14, 7, (6, 43, 0)),
    ("2025-09-06", 2, "regular", None, "home", "Grambling", "W", 70, 0, (5, 119, 2)),
    ("2025-09-13", 3, "regular", None, "home", "Ohio", "W", 37, 9, (9, 153, 1)),
    ("2025-09-27", 5, "regular", None, "away", "Washington", "W", 24, 6, (8, 81, 1)),
    ("2025-10-04", 6, "regular", None, "home", "Minnesota", "W", 42, 3, (7, 67, 2)),
    ("2025-10-11", 7, "regular", None, "away", "Illinois", "W", 34, 16, (5, 42, 1)),
    ("2025-10-18", 8, "regular", None, "away", "Wisconsin", "W", 34, 0, (9, 97, 0)),
    ("2025-11-01", 10, "regular", None, "home", "Penn State", "W", 38, 14, (6, 123, 2)),
    ("2025-11-08", 11, "regular", None, "away", "Purdue", "W", 34, 10, (10, 137, 1)),
    ("2025-11-15", 12, "regular", None, "home", "UCLA", "W", 48, 10, (4, 40, 0)),
    ("2025-11-22", 13, "regular", None, "home", "Rutgers", "W", 42, 9, None),
    ("2025-11-29", 14, "regular", None, "away", "Michigan", "W", 27, 9, (3, 40, 1)),
    ("2025-12-06", 15, "regular", "Big Ten Championship", "neutral", "Indiana", "L", 10, 13, (8, 144, 0)),
    ("2025-12-31", 1, "post", "CFP Quarterfinal · Cotton Bowl", "neutral", "Miami", "L", 14, 24, (7, 157, 1)),
]
FILM_2025 = {
    "Washington": item(
        "uhhIivA-4wE", "Jeremiah Smith vs Washington 2025", *FJ, "3:09", 189, 2025, "player_game", "highlights", "Highlights",
        match_reason="unique: opponent washington, season 2025, school ohio state",
    ),
    "Minnesota": item(
        "qokZfHPgVa4", "Jeremiah Smith vs Minnesota 2025", *FJ, "3:59", 239, 2025, "player_game", "every_target", "Every target, as the uploader describes it",
        match_reason="unique: opponent minnesota, season 2025, school ohio state",
    ),
}


def row(i, g, season, film_by_opp, prefix):
    date, week, phase, rnd, ha, opp, out, tp, op, line = g
    gid = f"{prefix}{i + 1:02d}"
    lead = film_by_opp.get(opp)
    if lead:
        lead = {**lead, "game_id": gid, "game_date": date, "opponent": opp, "week": week, "phase": phase}
    completed = out is not None
    return {
        "game_id": gid,
        "date": date,
        "kickoff_at": "2026-01-01T00:30:00Z" if date == "2025-12-31" else None,
        "week": week,
        "phase": phase,
        "round": rnd,
        "home_away": ha,
        "opponent": opp,
        "opponent_id": None,
        "school": "Ohio State",
        "status": ("played" if line else "no_stats") if completed else "upcoming",
        "result": {"outcome": out, "team_points": tp, "opp_points": op} if completed else None,
        "stats": stats(*line) if line else None,
        "film": {
            "lead": lead,
            "sources": [lead] if lead else [],
            "condensed": [],
            "player_videos": 1 if lead else 0,
            "condensed_videos": 0,
        },
    }


SEASONS = [
    {"season": 2026, "schools": ["Ohio State"], "has_reel": False, "games_with_film": 7, "games_with_stats": 12, "schedule_games": 12},
    {"season": 2025, "schools": ["Ohio State"], "has_reel": True, "games_with_film": 2, "games_with_stats": 13, "schedule_games": 14},
]
SOURCE = {"name": "cfbfastR-cfb-data (sportsdataverse)", "url": "https://github.com/sportsdataverse/cfbfastR-cfb-data", "licence": "CC BY 4.0", "words": None}
PLAYER = {"name": "Jeremiah Smith", "position": "WR", "school": "Ohio State", "class_year": 2027, "athlete_id": "5079720", "path": "/prospects/2027/5079720-jeremiah-smith"}


def base(season, explicit):
    return {
        "_fixture": NOTE,
        "available": True,
        "class_year": 2027,
        "athlete_id": "5079720",
        "player": PLAYER,
        "seasons": SEASONS,
        "season": season,
        "season_explicit": explicit,
        "line": ["rec", "rec_yds", "rec_td"],
        "extra": ["targets", "rec_long", "rush_att", "rush_yds", "rush_td"],
        "other_film": [],
        "stats_available": True,
        "film_available": True,
        "words": None,
    }


def log_2025():
    rows = [row(i, g, 2025, FILM_2025, "fx2025osu") for i, g in enumerate(GAMES_2025)]
    d = base(2025, False)
    d.update(
        featured={"season": 2025, "item": REEL, "alternates": []},
        older_reel=None,
        newer_game_log={"season": 2026, "games_with_film": 7},
        totals={"season": 2025, "games_with_stats": 13, "stats": stats(87, 1243, 12), "source": SOURCE},
        rows=rows,
        counts={"schedule_games": 14, "games_with_stats": 13, "games_with_film": 2, "player_uploads": 2, "condensed_uploads": 0, "unresolved": 0},
    )
    return d


def log_2026():
    texas = item(
        "_PMMwjYph0I", "Jeremiah Smith vs Texas, every target (fixture title)", "DF Cutups", "UCfixtureDFCutups0000000", "7:35", 455, 2026,
        "player_game", "every_target", "Every target, as the uploader describes it", match_reason="unique: opponent texas, season 2026, school ohio state (fixture)",
    )
    g = ("2026-09-05", 1, "regular", None, "home", "Texas", "W", None, None, None)
    r = row(0, g, 2026, {"Texas": texas}, "fx_2026_osu_tex")
    r["game_id"] = "fx_2026_osu_tex"
    r["film"]["lead"]["game_id"] = r["film"]["sources"][0]["game_id"] = "fx_2026_osu_tex"
    r["result"] = None  # the fixture has no score for this game
    r["status"] = "no_stats"
    d = base(2026, True)
    d["_fixture"] = NOTE + " — an EXCERPT: one row (the film fixture's Texas game), not the 2026 schedule"
    d.update(
        featured=None,
        older_reel={"season": 2025, "item": REEL},
        newer_game_log=None,
        totals={"season": 2026, "games_with_stats": 12, "stats": stats(94, 1572, 20), "source": SOURCE},
        rows=[r],
        counts={"schedule_games": 12, "games_with_stats": 12, "games_with_film": 1, "player_uploads": 1, "condensed_uploads": 0, "unresolved": 0},
    )
    return d


def film_prospects():
    college = json.loads((HERE / "film_college.json").read_text())
    items = [
        {"player": SMITH, "school": "Ohio State", "season": 2025, "reel": REEL, "games_with_film": 2, "uploads": 3, "log_path": "/api/prospects/2027/5079720/log?season=2025"},
        {"player": SMITH, "school": "Ohio State", "season": 2026, "reel": None, "games_with_film": 7, "uploads": 7, "log_path": "/api/prospects/2027/5079720/log?season=2026"},
    ]
    for f in college["items"]:
        p = f["player"]
        if p["athlete_id"] == "5079720":
            continue
        items.append(
            {
                "player": p,
                "school": p["school"],
                "season": f["season"],
                "reel": None,
                "games_with_film": 1,
                "uploads": 1,
                "log_path": f"/api/prospects/{p['class_year']}/{p['athlete_id']}/log?season={f['season']}",
            }
        )
    return {
        "_fixture": NOTE,
        "available": True,
        "items": items,
        "total": len(items),
        "page": 1,
        "per_page": 20,
        "facets": {
            "class_years": sorted({x["player"]["class_year"] for x in items}, reverse=True),
            "positions": sorted({x["player"]["position"] for x in items}),
            "schools": sorted({x["school"] for x in items}),
            "seasons": sorted({x["season"] for x in items}, reverse=True),
        },
        "words": None,
    }


def write(name, data):
    (OUT / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(name)


if __name__ == "__main__":
    write("college_log_2027_5079720.json", log_2025())
    write("college_log_2027_5079720_2026.json", log_2026())
    write("film_prospects.json", film_prospects())
