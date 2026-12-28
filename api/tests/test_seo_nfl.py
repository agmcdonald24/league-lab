"""SEO-1: the NFL player pages (public/nfl_pages.py) — no database: the bulk loader is replaced by hand-built rows."""

from __future__ import annotations

import re
from datetime import date

import pandas as pd
import pytest

from league_lab_api import db
from league_lab_api.public import nfl_pages as N
from league_lab_api.public.page import PageNotFound

BIO = {"latest_team": None, "birth_date": None, "height": None, "weight": None, "college_name": None,
       "draft_year": None, "draft_round": None, "draft_pick": None, "draft_team": None}


def _row(gsis, season, pos, name, gp, **kw):
    through = {2024: (18, date(2025, 1, 5)), 2025: (18, date(2026, 1, 4)), 2026: (15, date(2026, 12, 15))}[season]
    base = {"gsis_id": gsis, "season": season, "position": pos, "player_name": name, "teams": kw.pop("teams", "CIN"),
            "games_played": gp, "last_week": through[0], "through_week": through[0], "through_date": through[1],
            "bio_name": name, "bio_position": pos, **BIO}
    for c in ("attempts", "completions", "completion_rate", "passing_yards", "passing_tds", "passing_interceptions",
              "yards_per_attempt", "carries", "rushing_yards", "rushing_tds", "yards_per_carry", "carry_share",
              "targets", "receptions", "receiving_yards", "receiving_tds", "target_share", "adot",
              "yards_per_route_run", "nflverse_fantasy_points_ppr", "nflverse_ppr_per_game"):
        base[c] = None
    base.update(kw)
    return base


WR1 = "00-0036900"
EVIL = "00-0036901"
QB1 = "00-0034796"
OLD = "00-0030000"           # only 2024: not eligible
VET = "00-0020531"           # a player with no season here (dim_player only)
FEW = "00-0039999"           # 3 games in 2026 and none in 2025: not eligible


def frame() -> pd.DataFrame:
    wr_bio = {"latest_team": "CIN", "birth_date": date(2000, 3, 1), "height": 72.0, "weight": 201.0,
              "college_name": "LSU", "draft_year": 2021, "draft_round": 1, "draft_pick": 5, "draft_team": "CIN"}
    rows = [
        _row(WR1, 2025, "WR", "Ja'Marr Chase", 17, targets=175, receptions=127, receiving_yards=1708, receiving_tds=17,
             target_share=0.281, adot=9.1, yards_per_route_run=None, nflverse_fantasy_points_ppr=403.0,
             nflverse_ppr_per_game=23.71, **wr_bio),
        _row(WR1, 2026, "WR", "Ja'Marr Chase", 14, targets=140, receptions=98, receiving_yards=1250, receiving_tds=10,
             target_share=0.265, adot=8.7, yards_per_route_run=None, nflverse_fantasy_points_ppr=283.0,
             nflverse_ppr_per_game=20.21, **wr_bio),
        _row(EVIL, 2026, "WR", "O'Neil <b>Bold</b>", 12, targets=80, receptions=50, receiving_yards=600,
             receiving_tds=4, target_share=0.18, adot=11.2, yards_per_route_run=1.85,
             nflverse_fantasy_points_ppr=134.0, nflverse_ppr_per_game=11.17, latest_team="LAR"),
        _row(QB1, 2026, "QB", "Lamar Jackson", 14, teams="BAL", attempts=420, completions=280, completion_rate=0.6667,
             passing_yards=3400, passing_tds=28, passing_interceptions=6, yards_per_attempt=8.1, carries=110,
             rushing_yards=700, rushing_tds=4, nflverse_fantasy_points_ppr=340.2, nflverse_ppr_per_game=24.3,
             latest_team="BAL"),
        _row(OLD, 2024, "TE", "Old Timer", 16, targets=60, nflverse_fantasy_points_ppr=120.0,
             nflverse_ppr_per_game=7.5, latest_team="KC"),
        _row(FEW, 2026, "RB", "Few Games", 3, carries=30, rushing_yards=120, nflverse_fantasy_points_ppr=20.0,
             nflverse_ppr_per_game=6.67, latest_team="NYJ"),
    ]
    return pd.DataFrame(rows)


@pytest.fixture
def fed(monkeypatch):
    calls = []
    monkeypatch.setattr(N, "_fetch", lambda: calls.append(1) or frame())
    monkeypatch.setattr(N, "_fetch_known", lambda: pd.DataFrame({"gsis_id": [WR1, EVIL, QB1, OLD, FEW, VET, None, "XYZ"]}))
    N.reset()
    yield calls
    N.reset()


def _all_pages():
    pages = []
    for e in N.entries():
        pages.append(N.resolve(e.path, {}))
    return pages


def test_eligibility_and_entries(fed):
    paths = {e.path for e in N.entries()}
    assert f"/player/{WR1}" in paths and f"/player/{EVIL}" in paths and f"/player/{QB1}" in paths
    assert f"/player/{OLD}" not in paths and f"/player/{FEW}" not in paths
    assert "/nfl" in paths and "/nfl/2026/wr" in paths and "/nfl/2024/te" in paths
    assert "/nfl/2026/te" not in paths                                 # nobody: no page in the sitemap
    assert all(e.indexable and e.family == "nfl" for e in N.entries())
    assert {e.updated for e in N.entries() if e.path == f"/player/{WR1}"} == {"2026-12-15"}
    # not published here → None: the IP-5 share shell answers, never a 404 for /player
    assert N.resolve(f"/player/{OLD}", {}) is None and N.resolve(f"/player/{FEW}", {}) is None
    assert N.resolve(f"/player/{VET}", {}) is None
    # a team defense's card, an MFL team unit: the web app's own
    assert N.resolve("/player/KC", {}) is None and N.resolve("/player/mfl:0656", {}) is None
    assert len(fed) == 1                                               # one bulk read, then the memo


def test_profile_content(fed):
    p = N.resolve(f"/player/{WR1}", {})
    assert p.path == f"/player/{WR1}" and p.family == "nfl"
    assert p.h1 == "Ja'Marr Chase — WR, CIN"
    assert p.title == "Ja'Marr Chase Stats & Fantasy Profile (WR, CIN) | isuckatfantasy"
    assert p.description.startswith("Ja'Marr Chase (WR, CIN) 2026 through week 15: 14 games, 140 targets")
    assert "26.5% target share" in p.description and "283.0 PPR points (20.2 per game)" in p.description
    assert p.updated == "2026-12-15"
    b = p.body
    assert "<table>" in b and ">2025<" in b and ">2026<" in b and "1,708" in b
    assert "26 (on 2026-12-15)" in b                                    # age on the data date, not the clock
    assert "6 ft 0 in" in b and "201 lb" in b and "LSU" in b and "2021 round 1, pick 5 by CIN" in b
    for href in ("/nfl/2026/wr", "/nfl/2025/wr", "/rankings", "/dynasty/rankings/superflex", "/research"):
        assert f'href="{href}"' in b
    assert "nflverse" in b and 'class="src"' in b and "through week 15 of the 2026 regular season" in b
    person = p.jsonld[0]["mainEntity"]
    assert p.jsonld[0]["@type"] == "ProfilePage" and person == {"@type": "Person", "name": "Ja'Marr Chase",
                                                                "affiliation": {"@type": "SportsTeam", "name": "CIN"}}
    assert p.breadcrumbs[0] == ("Home", "/home") and p.breadcrumbs[-1] == ("Ja'Marr Chase", f"/player/{WR1}")


def test_missing_yprr_and_bio_are_dashes_never_zero(fed):
    p = N.resolve(f"/player/{WR1}", {})
    # the YPRR cell of both seasons: the dash
    rows = re.findall(r"<tr>(.*?)</tr>", p.body.split("<tbody>")[1])
    for r in rows:
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r)
        yprr = cells[2 + [h for h, _, _ in N._cols("WR")].index("YPRR")]
        assert "—" in yprr and "0" not in yprr
    q = N.resolve(f"/player/{QB1}", {})                                # no bio: Age, College, Draft are dashes
    facts = q.body.split("</dl>")[0]
    assert facts.count("—") >= 4 and ">0<" not in facts
    # a QB's table has passing columns, a WR's has YPRR
    head = q.body.split("<thead>")[1].split("</thead>")[0]
    assert "Cmp%" in head and "66.7%" in q.body and "YPRR" not in head


def test_escaping(fed):
    p = N.resolve(f"/player/{EVIL}", {})
    assert "<b>Bold</b>" not in p.body and "&lt;b&gt;Bold&lt;/b&gt;" in p.body
    board = N.resolve("/nfl/2026/wr", {})
    assert "<b>Bold</b>" not in board.body and "O'Neil &lt;b&gt;" in board.body
    assert "1.85" in board.body                                        # his YPRR is real


def test_leaderboard(fed):
    p = N.resolve("/nfl/2026/wr", {})
    assert p.title == "2026 Wide Receiver Stats & Fantasy Leaders | isuckatfantasy"
    names = re.findall(r'<th scope="row" class="text">(.*?)</th>', p.body)
    assert "Chase" in names[0] and "O'Neil" in names[1]                # by PPR points
    assert f'href="/player/{WR1}"' in p.body
    items = p.jsonld[0]["itemListElement"]
    assert p.jsonld[0]["@type"] == "ItemList" and items[0]["position"] == 1
    assert items[0]["url"] == f"https://isuckatfantasy.io/player/{WR1}"
    assert len(p.title) <= 70                                          # a search result shows all of it
    # the words around the count read as a sentence, played or over; no file of ours is named to a reader
    text = re.sub(r"<[^>]+>", "", p.body)
    assert "fantasy points through week 15 of the 2026 regular season" in text
    assert N._in_words(N.Data(seasons=[2025], through={}), 2025) == "in the 2025 regular season"
    assert "METRICS.md" not in p.body
    # the points come first (the first screen of a phone), and the player's column is marked to stay in view
    heads = re.findall(r'<th scope="col" class="([^"]*)">([^<]*)</th>', p.body)
    assert [h for _, h in heads][:6] == ["Rank", "Player", "Team", "G", "PPR pts", "PPR/G"]
    assert [h for c, h in heads if "rh" in c.split()] == ["Player"]
    # the box that scrolls sideways can be reached and named from the keyboard
    assert re.search(r'<div class="tw" role="region" aria-label="2026 [^"]+" tabindex="0"><table>', p.body)
    # 2025 WR: no YPRR anywhere → the title does not promise it
    assert "YPRR" not in N.resolve("/nfl/2025/wr", {}).title
    # a season with only an ineligible player: the name is plain text, no profile link
    te = N.resolve("/nfl/2024/te", {})
    assert "Old Timer" in te.body and f"/player/{OLD}" not in te.body and "url" not in te.jsonld[0]["itemListElement"][0]
    # case alias, canonical lower case; params never change the canonical
    assert N.resolve("/nfl/2026/WR", {"sort": "x"}).path == "/nfl/2026/wr"
    # an empty board (min games): rendered, not indexable
    empty = N.resolve("/nfl/2026/te", {})
    assert empty.indexable is False and empty.in_sitemap is False


@pytest.mark.parametrize("path", ["/nfl/2026/k", "/nfl/2019/wr", "/nfl/abc/wr", "/nfl/2026", "/nfl/2026/wr/x"])
def test_unknown_nfl_paths_are_404(fed, path):
    with pytest.raises(PageNotFound):
        N.resolve(path, {})


def test_not_our_paths(fed):
    assert N.resolve("/dynasty", {}) is None and N.resolve("/nflx", {}) is None


def test_titles_and_descriptions_unique_and_hash_stable(fed):
    pages = _all_pages()
    assert len({p.title for p in pages}) == len(pages)
    assert len({p.description for p in pages}) == len(pages)
    assert all(p.title.endswith(" | isuckatfantasy") and len(p.description) <= 200 for p in pages)
    h1 = {p.path: p.content_hash() for p in pages}
    N.reset()
    assert {p.path: p.content_hash() for p in _all_pages()} == h1


def test_hub(fed):
    p = N.resolve("/nfl", {})
    for href in ("/nfl/2026/qb", "/nfl/2025/rb", "/nfl/2024/te"):
        assert f'href="{href}"' in p.body
    assert p.title.endswith("| isuckatfantasy") and p.updated == "2026-12-15"


def test_database_not_readable_means_no_pages(monkeypatch):
    def boom():
        raise db.DataNotReady("waking")
    monkeypatch.setattr(N, "_fetch", boom)
    N.reset()
    try:
        assert N.entries() == []
        assert N.resolve(f"/player/{WR1}", {}) is None and N.resolve("/nfl/2026/wr", {}) is None
        assert N.resolve("/nfl", {}) is None
    finally:
        N.reset()


# ------------------------------------------------------------------ the HTTP path (the shell from web/index.html)
@pytest.fixture
def dist(tmp_path, monkeypatch):
    from league_lab_api.settings import ROOT
    built = ROOT / "web" / "dist" / "index.html"
    d = tmp_path / "dist"
    d.mkdir()
    (d / "index.html").write_text((built if built.exists() else ROOT / "web" / "index.html").read_text())
    monkeypatch.setenv("LEAGUE_LAB_WEB_DIST", str(d))
    return d


def test_http_profile_is_server_rendered(client, dist, fed):
    from league_lab_api.public import registry
    registry.reset()
    r = client.get(f"/player/{WR1}", headers={"host": "isuckatfantasy.io"})
    assert r.status_code == 200
    t = r.text
    assert re.search(r"<h1>Ja&#x27;Marr Chase — WR, CIN</h1>|<h1>Ja'Marr Chase — WR, CIN</h1>", t)
    assert "<table>" in t and "1,708" in t
    assert f'<link rel="canonical" href="https://isuckatfantasy.io/player/{WR1}"' in t
    assert 'content="noindex' not in t and "x-robots-tag" not in r.headers
    assert '"@type":"ProfilePage"' in t
    # another host: rendered, noindex
    r2 = client.get(f"/player/{WR1}", headers={"host": "league-lab.onrender.com"})
    assert r2.status_code == 200 and r2.headers.get("x-robots-tag") == "noindex"
    # an unknown leaderboard: 404
    assert client.get("/nfl/2026/k", headers={"host": "isuckatfantasy.io"}).status_code == 404
    # a player this family does not publish: not a 404 (the web app may still show him)
    assert client.get(f"/player/{OLD}", headers={"host": "isuckatfantasy.io"}).status_code == 200
    registry.reset()


@pytest.mark.parametrize("who", ["00-0000000", "00-9999999", "4046", "doesnotexist", "QQ", "mfl:"])
def test_an_id_that_is_no_players_is_a_404(client, dist, fed, who):
    with pytest.raises(PageNotFound):
        N.resolve(f"/player/{who}", {})
    r = client.get(f"/player/{who}", headers={"host": "isuckatfantasy.io"})
    assert r.status_code == 404 and r.headers["x-robots-tag"] == "noindex" and 'rel="canonical"' not in r.text
    assert len(fed) <= 1                                               # the ids come with the pages' one load, if at all


def test_a_player_is_never_called_unknown_when_the_ids_cannot_be_read(monkeypatch, fed):
    def boom():
        raise RuntimeError("no database")
    monkeypatch.setattr(N, "_fetch_known", boom)
    N.reset()
    assert N.resolve("/player/00-9999999", {}) is None and N.resolve(f"/player/{WR1}", {}) is not None
    monkeypatch.setattr(N, "_fetch", boom)
    N.reset()
    assert N.resolve("/player/00-9999999", {}) is None


def test_a_player_without_a_page_or_a_card_is_not_for_an_index(client, dist, fed):
    r = client.get(f"/player/{OLD}", headers={"host": "isuckatfantasy.io"})
    assert r.status_code == 200 and r.headers["x-robots-tag"] == "noindex"
    assert "x-robots-tag" not in client.get(f"/player/{WR1}", headers={"host": "isuckatfantasy.io"}).headers


def test_a_released_player_has_a_last_team_and_no_affiliation(monkeypatch):
    monkeypatch.setattr(N, "_fetch", lambda: frame().assign(roster_status=lambda d: ["CUT" if g == QB1 else "ACT" for g in d["gsis_id"]]))
    N.reset()
    cut, on = N.resolve(f"/player/{QB1}", {}), N.resolve(f"/player/{EVIL}", {})
    N.reset()
    assert "Last team" in cut.body and cut.h1 == "Lamar Jackson — QB" and "BAL" not in cut.title
    assert "affiliation" not in str(cut.jsonld) and "affiliation" in str(on.jsonld)
    assert "LAR" in on.h1 and "Last team" not in on.body


# ------------------------------------------------------------------ no profile without a link, no empty page listed
def test_every_published_profile_is_linked_from_the_players_page(fed):
    from league_lab_api.public import tools
    body = tools.page("/players").body
    paths = {e.path for e in N.entries() if e.path.startswith("/player/")}
    assert paths and set(re.findall(r'href="(/player/[^"]+)"', body)) == paths
    assert "<b>Bold" not in body and "All wide receivers (2)" in body


def test_the_players_page_stands_without_the_data(monkeypatch):
    from league_lab_api.public import tools
    monkeypatch.setattr(N, "data", lambda: None)
    assert "/player/" not in tools.page("/players").body


def test_a_profile_links_his_teammates_only(monkeypatch):
    mate = "00-0036950"
    df = pd.concat([frame(), pd.DataFrame([_row(mate, 2026, "TE", "Team Mate", 14, latest_team="CIN")])], ignore_index=True)
    monkeypatch.setattr(N, "_fetch", lambda: df)
    monkeypatch.setattr(N, "_fetch_known", lambda: pd.DataFrame({"gsis_id": [WR1, mate]}))
    N.reset()
    body = N.resolve(f"/player/{WR1}", {}).body
    assert "More CIN players" in body and f'href="/player/{mate}"' in body
    assert f'href="/player/{QB1}"' not in body and f'href="/player/{WR1}"' not in body
    assert "More " not in N.resolve(f"/player/{QB1}", {}).body              # nobody else of his team: no empty section
    N.reset()


def test_the_sitemap_leaves_out_a_player_with_a_card_and_no_profile(fed, monkeypatch):
    from league_lab_api import blog, player_share
    monkeypatch.setattr(player_share, "top", lambda: [WR1, FEW])
    text = blog.sitemap()
    assert f"/player/{WR1}<" in text and f"/player/{FEW}<" not in text
    monkeypatch.setattr(N, "data", lambda: None)                            # not known: nobody is dropped
    assert f"/player/{FEW}<" in blog.sitemap()
