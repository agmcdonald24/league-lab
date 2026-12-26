"""SEO-1: the dynasty family of public pages (league_lab_api/public/dynasty_pages.py) on tables built here — no
database, no network, no file: the canonical paths and their aliases, the 404s, the eligibility switch, escaping, the
dash for a missing value, unique titles and descriptions, a stable hash; then the whole HTTP path on the shell."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from league_lab_api.public import dynasty_pages as D
from league_lab_api.public import markup as M
from league_lab_api.public import registry
from league_lab_api.public.page import Page, PageNotFound

DV, RB = D.DV, D.RB
YEAR = 2027
DATE = "2026-12-11"
EVIL = "O'Neil <b>Bold</b>"


def _values(n_class: int = 12) -> DV.ValueTable:
    t = DV.ValueTable(scrape_date=DATE)
    pos = ("QB", "RB", "WR", "TE")
    for i in range(40):
        name = EVIL if i == 3 else f"Vet Player {i}"
        team = None if i == 5 else "SEA"
        p = DV.Player(fp_id=f"fp{i}", name=name, position=pos[i % 4], team=team, age=24.0 + i / 10, draft_year=2020,
                      ecr_1qb=float(i + 1), ecr_sf=float(40 - i), ecr_pos=None, value_1qb=10000 - i * 100,
                      value_sf=6000 + i * 100, scrape_date=DATE, sleeper_id=f"s{i}",
                      gsis_id=None if i == 7 else f"00-00{i:05d}")
        t.players.append(p)
    for i in range(n_class):
        p = DV.Player(fp_id=f"rk{i}", name=f"Rookie Value {i}", position=pos[i % 4], team="DAL", age=21.5,
                      draft_year=YEAR, ecr_1qb=float(50 + i), ecr_sf=float(60 + i), ecr_pos=None,
                      value_1qb=3000 - i * 10, value_sf=2000 + i * 10, scrape_date=DATE, sleeper_id=f"rs{i}",
                      gsis_id=f"00-0099{i:04d}")
        t.players.append(p)
    t.unmapped.append(DV.Player("fpx", "Nobody Known", "WR", None, None, None, None, None, None, 1, 1, DATE))
    for lbl in ("2027 Pick 1.01", "2027 Early 1st", "2028 1st"):
        season, rnd, slot, tier = DV.parse_pick(lbl)
        t.picks.append(DV.Pick(lbl, season, rnd, slot, tier, None, None, 5000 - len(t.picks) * 100,
                               4000 + len(t.picks) * 100 if lbl != "2028 1st" else None, DATE))
    t.by_gsis = {p.gsis_id: p for p in t.players if p.gsis_id}
    return t


def _board(year: int | None = YEAR, stage: str = "pre_draft") -> RB.Board:
    b = RB.Board(scrape_date=DATE, class_year=year, stage=stage)
    counts: dict[str, int] = {}
    for i in range(20):
        pos = ("WR", "RB", "QB", "TE")[i % 4]
        counts[pos] = counts.get(pos, 0) + 1
        r = RB.Rookie(fp_id=f"rk{i}" if i < 12 else f"pr{i}", name=EVIL if i == 2 else f"Rookie Board {i}",
                      position=pos, team=None, ecr=1.0 + i, sd=None if i == 4 else 1.5, best=1 + i, worst=3 + i,
                      rank_delta=None, owned_avg=None, scrape_date=DATE, gsis_id=f"00-0099{i:04d}" if i < 12 else None,
                      mapped=i < 12, rank=i + 1, pos_rank=counts[pos])
        b.rookies.append(r)
    if year is None:
        b.rookies = []
    return b


@pytest.fixture
def data(monkeypatch):
    holder = {"t": _values(), "b": _board(), "isaf": None}
    monkeypatch.setattr(DV, "table", lambda **_: holder["t"])
    monkeypatch.setattr(RB, "table", lambda **_: holder["b"])
    monkeypatch.setattr(D, "_isaf", lambda year=None: holder["isaf"])      # SEO-1: our prospect board (none by default)
    monkeypatch.delenv("LEAGUE_LAB_PUBLIC_THIRD_PARTY", raising=False)
    registry.reset()
    yield holder
    registry.reset()


ALL = ["/dynasty", "/dynasty/rankings/1qb", "/dynasty/rankings/superflex", "/dynasty/draft-picks",
       f"/dynasty/rookie-rankings/{YEAR}", f"/dynasty/rookie-rankings/{YEAR}/1qb", f"/dynasty/rookie-rankings/{YEAR}/superflex"]


def _r(path: str, params: dict | None = None) -> Page:
    p = D.resolve(path, params or {})
    assert p is not None, path
    return p


def test_every_canonical_resolves_to_itself(data):
    for path in ALL:
        pg = _r(path)
        assert pg.path == path and pg.family == "dynasty" and pg.indexable and pg.in_sitemap
        assert pg.title.endswith(" | isuckatfantasy") and pg.h1 and pg.updated == DATE
        assert pg.breadcrumbs[0] == ("Home", "/home") and pg.breadcrumbs[-1][1] == path
        assert 'class="src"' in pg.body and "DynastyProcess, from FantasyPros expert consensus" in pg.body
        assert ".csv" not in pg.body and "download" not in pg.body.replace("No download", "")


def test_entries_are_the_canonicals(data):
    es = D.entries()
    assert [e.path for e in es] == ALL
    assert all(e.indexable and e.updated == DATE and e.family == "dynasty" for e in es)


def test_1qb_and_superflex_are_distinct_pages(data):
    a, b = _r("/dynasty/rankings/1qb"), _r("/dynasty/rankings/superflex")
    assert a.path != b.path and a.url != b.url and a.title != b.title and a.description != b.description
    assert "Dynasty Superflex Rankings — Player Values | isuckatfantasy" == b.title
    # different orderings: the 1QB No. 1 is the superflex last of the veterans
    assert "No. 1: Vet Player 0" in a.description and "No. 1: Vet Player 39" in b.description
    assert 'href="/dynasty/rankings/superflex"' in a.body and 'href="/dynasty/rankings/1qb"' in b.body
    for alias in ("/dynasty/rankings/sf", "/dynasty/rankings/2qb", "/dynasty/rankings/superflex/"):
        assert _r(alias).path == "/dynasty/rankings/superflex"


def test_query_never_changes_the_canonical(data):
    assert _r("/dynasty", {"flavour": "sf"}).path == "/dynasty"
    assert _r("/dynasty/rankings/1qb", {"position": "QB"}).content_hash() == _r("/dynasty/rankings/1qb").content_hash()


def test_rookie_aliases_answer_the_class_page(data):
    canon = _r(f"/dynasty/rookie-rankings/{YEAR}")
    for alias in ("/rookies", "/dynasty/rookie-rankings"):
        pg = _r(alias, {"league": "x"} if alias == "/rookies" else {})
        assert pg.path == f"/dynasty/rookie-rankings/{YEAR}"
        assert pg.content_hash() == canon.content_hash()


def test_unknown_paths_404(data):
    for path in ("/dynasty/rookie-rankings/2026", "/dynasty/rookie-rankings/abcd", "/dynasty/rookie-rankings/2027/half",
                 "/dynasty/rankings", "/dynasty/rankings/3qb", "/dynasty/whatever", "/dynasty/draft-picks/2027"):
        with pytest.raises(PageNotFound):
            D.resolve(path, {})
    assert D.resolve("/rankings", {}) is None and D.resolve("/prospects", {}) is None
    assert D.resolve("/dynastyx", {}) is None


def test_class_value_pages_need_ten_players(data):
    data["t"] = _values(n_class=9)
    for fl in ("1qb", "superflex"):
        with pytest.raises(PageNotFound):
            D.resolve(f"/dynasty/rookie-rankings/{YEAR}/{fl}", {})
    assert [e.path for e in D.entries()] == ALL[:5]
    assert f"/dynasty/rookie-rankings/{YEAR}/1qb" not in _r(f"/dynasty/rookie-rankings/{YEAR}").body


def test_class_value_pages_order_by_value_and_cross_link(data):
    a = _r(f"/dynasty/rookie-rankings/{YEAR}/1qb")
    b = _r(f"/dynasty/rookie-rankings/{YEAR}/superflex")
    c = _r(f"/dynasty/rookie-rankings/{YEAR}")
    assert "No. 1: Rookie Value 0" in a.description and "No. 1: Rookie Value 11" in b.description
    assert "different ordering" in a.body
    for pg, others in ((a, (b, c)), (b, (a, c)), (c, (a, b))):
        for o in others:
            assert f'href="{o.path}"' in pg.body
    assert "Vet Player" not in a.body.split("<table>")[1].split("</table>")[0]   # only the class


def test_no_board(data):
    data["b"] = _board(year=None)
    data["isaf"] = _isaf_board(YEAR + 1)                                 # a later class of ours never stands in for it
    assert _r("/dynasty/rookie-rankings").path == "/dynasty/rookie-rankings"
    data["isaf"] = None
    pg = _r("/dynasty/rookie-rankings")
    assert not pg.indexable and not pg.in_sitemap and "not available right now" in pg.body
    with pytest.raises(PageNotFound):
        D.resolve(f"/dynasty/rookie-rankings/{YEAR}", {})
    assert D.resolve("/rookies", {}) is None
    assert [e.path for e in D.entries()] == ALL[:4]


def test_no_values(data):
    data["t"] = DV.ValueTable()
    pg = _r("/dynasty/rankings/1qb")
    assert not pg.indexable and not pg.in_sitemap
    assert not _r("/dynasty/draft-picks").indexable
    hub = _r("/dynasty")
    assert not hub.indexable and "not available right now" in hub.body
    paths = [e.path for e in D.entries()]
    assert "/dynasty/rankings/1qb" not in paths and f"/dynasty/rookie-rankings/{YEAR}" in paths


def test_noindex_switch(data, monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_PUBLIC_THIRD_PARTY", "noindex")
    assert all(not _r(p).indexable for p in ALL)
    assert all(not e.indexable for e in D.entries())


def test_escaping(data):
    for path in ("/dynasty/rankings/1qb", f"/dynasty/rookie-rankings/{YEAR}"):
        pg = _r(path)
        assert "<b>Bold</b>" not in pg.body and "O'Neil &lt;b&gt;Bold&lt;/b&gt;" in pg.body
        names = [el["name"] for el in pg.jsonld[0]["itemListElement"]]
        assert EVIL in names                                       # JSON-LD holds the text (render escapes '<')


def test_missing_values_are_dashes_not_zero(data):
    body = _r("/dynasty/rankings/1qb").body
    row = next(r for r in body.split("<tr>") if "Vet Player 5<" in r)       # no team
    assert 'title="not available">—' in row
    pre = _r(f"/dynasty/rookie-rankings/{YEAR}").body
    row = next(r for r in pre.split("<tr>") if "Rookie Board 4<" in r)      # no team (pre-draft), no sd
    assert row.count("—") == 2 and ">0<" not in row
    picks = _r("/dynasty/draft-picks").body
    row = next(r for r in picks.split("<tr>") if "2028 1st" in r)           # no superflex value, no rank
    assert row.count("—") == 2


def test_links_by_id_only(data):
    body = _r("/dynasty/rankings/1qb").body
    assert 'href="/player/00-0000000"' in body
    row = next(r for r in body.split("<tr>") if "Vet Player 7<" in r)       # no gsis id → no link
    assert "/player/" not in row
    assert "Nobody Known" not in body                                      # unmapped: shown nowhere
    pg = _r(f"/dynasty/rookie-rankings/{YEAR}")
    els = pg.jsonld[0]["itemListElement"]
    unlinked = {f"Rookie Board {i}" for i in range(12, 20)}
    assert "url" in els[0] and all(("url" in e) == (e["name"] not in unlinked) for e in els)


def test_titles_and_descriptions_unique(data):
    pages = [_r(p) for p in ALL]
    assert len({p.title for p in pages}) == len(pages)
    assert len({p.description for p in pages}) == len(pages)
    assert all(len(p.description) <= 170 for p in pages)


def test_hash_stable(data):
    for path in ALL:
        assert _r(path).content_hash() == _r(path).content_hash()
    before = _r("/dynasty/rankings/1qb").content_hash()
    data["t"].players[0].value_1qb += 1
    assert _r("/dynasty/rankings/1qb").content_hash() != before


def test_rankings_cap_rows(data):
    t = data["t"]
    for i in range(200):
        t.players.append(DV.Player(f"x{i}", f"Deep {i}", "WR", "NYJ", 25.0, 2019, 300.0 + i, 300.0 + i, None, 10, 10, DATE,
                                   sleeper_id=f"x{i}"))
    pg = _r("/dynasty/rankings/1qb")
    tbody = pg.body.split("<tbody>")[1].split("</tbody>")[0]
    assert tbody.count("<tr>") == D.MAX_ROWS and len(pg.jsonld[0]["itemListElement"]) == D.MAX_ROWS
    assert "the full list is in the app" in pg.body


def test_hub_links_everything(data):
    hub = _r("/dynasty")
    for path in ALL[1:] + ["/trade-calc", "/prospects", "/research"]:
        assert f'href="{path}"' in hub.body
    assert hub.body.count("<tbody>") == 2                                   # the two top-10 previews


# ---- the whole HTTP path: the shell with the page in it -------------------------------------------------------------
@pytest.fixture
def shell(tmp_path, monkeypatch):
    """The web app's shell (web/index.html, which carries the ll:seo markers) as a built dist: the gate runs these
    before the web build, and a skip is a gate failure."""
    d = tmp_path / "dist"
    d.mkdir()
    (d / "index.html").write_text((Path(__file__).resolve().parents[2] / "web" / "index.html").read_text())
    monkeypatch.setenv("LEAGUE_LAB_WEB_DIST", str(d))
    return d
HOST = {"host": "isuckatfantasy.io"}


def test_http_rankings_in_raw_html(shell, data, client):
    r = client.get("/dynasty/rankings/superflex", headers=HOST)
    assert r.status_code == 200
    assert "Dynasty Superflex rankings: player values</h1>" in r.text and "Vet Player 39" in r.text
    assert '<link rel="canonical" href="https://isuckatfantasy.io/dynasty/rankings/superflex" />' in r.text
    assert "noindex" not in r.text and "x-robots-tag" not in r.headers
    ld = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', r.text)]
    assert any(d["@type"] == "ItemList" for d in ld) and any(d["@type"] == "BreadcrumbList" for d in ld)
    assert "<b>Bold</b>" not in r.text


def test_http_rookies_alias(shell, data, client):
    r = client.get("/rookies", headers=HOST)
    assert r.status_code == 200 and f"{YEAR} dynasty rookie rankings</h1>" in r.text and "Rookie Board 0" in r.text
    assert f'<link rel="canonical" href="https://isuckatfantasy.io/dynasty/rookie-rankings/{YEAR}" />' in r.text
    r = client.get("/dynasty/rankings/1qb", headers=HOST)
    assert '<link rel="canonical" href="https://isuckatfantasy.io/dynasty/rankings/1qb" />' in r.text


def test_http_404_and_noindex(shell, data, client, monkeypatch):
    r = client.get("/dynasty/rookie-rankings/1999", headers=HOST)
    assert r.status_code == 404 and r.headers.get("x-robots-tag") == "noindex"
    monkeypatch.setenv("LEAGUE_LAB_PUBLIC_THIRD_PARTY", "noindex")
    r = client.get("/dynasty/rankings/1qb", headers=HOST)
    assert r.status_code == 200 and r.headers.get("x-robots-tag") == "noindex" and "Vet Player 0" in r.text



# ---------------------------------------------------------------- the ISAF Consensus rookie rankings per format (DY-9's rk)
def _isaf_board(year: int = 2028, n_1qb: int = 12, n_sf: int = 12) -> dict:
    """Our prospect board as prospects.answer() returns it: the newest class, with format ranks on some rows."""
    rows = []
    for i in range(30):
        pos = ("QB", "RB", "WR", "TE")[i % 4]
        rows.append({"athlete_id": str(5000 + i), "name": EVIL if i == 1 else f"Prospect {i}", "position": pos,
                     "school": "State <U>" if i == 2 else "Ohio State", "level": "FBS", "eligible": "yes", "games": 12,
                     "hidden": False, "our_rank": None, "tier": "1" if i < 3 else None, "seed_rank": i + 1,
                     "seed_pos_rank": i // 4 + 1, "pass_yds": 3000, "pass_td": 25, "pass_int": 5, "rush_att": 100,
                     "rush_yds": 500, "rush_td": 5, "rec": 40, "rec_yds": 600, "rec_td": 4,
                     "rk": {"1qb": {"rank": i + 1} if i < n_1qb else None,
                            "superflex": {"rank": n_sf - i} if i < n_sf else None,   # superflex: a different order
                            "nfl": None, "src": {}}})
    return {"available": True, "class_year": year, "season": year - 1, "rows": rows, "ranked_at": "2026-12-19",
            "seeded_at": "2026-12-18",
            "rankings": {"available": True, "snapshot_date": "2026-12-20", "method_words": ["The mean of the sources."]}}


def test_our_format_rankings_publish_the_next_class_with_distinct_canonicals(data):
    data["isaf"] = _isaf_board(2028)
    one, sf = _r("/dynasty/rookie-rankings/2028/1qb"), _r("/dynasty/rookie-rankings/2028/superflex")
    assert one.path == "/dynasty/rookie-rankings/2028/1qb" and sf.path == "/dynasty/rookie-rankings/2028/superflex"
    assert one.title != sf.title and one.description != sf.description
    assert one.indexable and sf.indexable and one.updated == "2026-12-20"
    # the orders differ: 1QB No. 1 is row 0, superflex No. 1 is row 11
    assert "No. 1: Prospect 0" in one.description and "No. 1: Prospect 11" in sf.description
    assert "O&#x27;Neil" not in one.body and "O'Neil &lt;b&gt;Bold&lt;/b&gt;" in one.body and "State &lt;U&gt;" in one.body
    # the class page: our overview while FantasyPros carries an older class
    hub = _r("/dynasty/rookie-rankings/2028")
    assert hub.path == "/dynasty/rookie-rankings/2028" and 'href="/dynasty/rookie-rankings/2028/superflex"' in hub.body
    # the bare path is the class the Rookies screen shows (the board's), as /rookies: never a later class's page
    assert _r("/dynasty/rookie-rankings").path == _r("/rookies").path == f"/dynasty/rookie-rankings/{YEAR}"
    assert 'href="/dynasty/rookie-rankings/2028' in _r("/dynasty/rookie-rankings").body      # which it links
    # in the sitemap, and linked from the other dynasty pages (no orphan)
    paths = {e.path for e in D.entries()}
    assert {"/dynasty/rookie-rankings/2028", "/dynasty/rookie-rankings/2028/1qb", "/dynasty/rookie-rankings/2028/superflex"} <= paths
    assert 'href="/dynasty/rookie-rankings/2028/1qb"' in _r("/dynasty").body


def test_our_format_rankings_need_ten_ranked(data):
    data["isaf"] = _isaf_board(2028, n_1qb=9, n_sf=12)
    with pytest.raises(PageNotFound):
        _r("/dynasty/rookie-rankings/2028/1qb")
    assert _r("/dynasty/rookie-rankings/2028/superflex").path.endswith("/superflex")
    assert "/dynasty/rookie-rankings/2028/1qb" not in {e.path for e in D.entries()}
    data["isaf"] = _isaf_board(2028, n_1qb=0, n_sf=0)                    # nothing ranked: no 2028 pages at all
    with pytest.raises(PageNotFound):
        _r("/dynasty/rookie-rankings/2028")
    assert not any("/2028" in e.path for e in D.entries())


def test_the_consensus_wins_over_the_values_for_the_same_class_and_follows_the_third_party_switch(data, monkeypatch):
    data["isaf"] = _isaf_board(YEAR)                                     # the same class FantasyPros carries
    page = _r(f"/dynasty/rookie-rankings/{YEAR}/superflex")
    assert "ISAF Consensus" in page.body and "Draft Sharks" in page.body and "Rookie Value" not in page.body
    assert _r(f"/dynasty/rookie-rankings/{YEAR}").title.endswith("Expert Consensus | isuckatfantasy")   # consensus stays
    monkeypatch.setenv("LEAGUE_LAB_PUBLIC_THIRD_PARTY", "noindex")
    registry.reset()
    assert _r(f"/dynasty/rookie-rankings/{YEAR}/superflex").indexable is False   # built from outside rankings
    assert _r(f"/dynasty/rookie-rankings/{YEAR}").indexable is False
    es = {e.path: e for e in D.entries()}
    assert es[f"/dynasty/rookie-rankings/{YEAR}/1qb"].indexable is False and len([p for p in es if p.endswith("/1qb")]) == 2


@pytest.mark.parametrize(("slug", "label", "key"), [("1qb", "1QB", "1qb"), ("superflex", "Superflex", "superflex")])
def test_each_format_page_ranks_and_orders_by_its_own_format(data, slug, label, key):
    data["isaf"] = board = _isaf_board(2028)
    page = _r(f"/dynasty/rookie-rankings/2028/{slug}")
    want = sorted((r for r in board["rows"] if (r["rk"][key] or {}).get("rank") is not None),
                  key=lambda r: r["rk"][key]["rank"])
    assert page.title == f"2028 Dynasty Rookie Rankings — {label} | isuckatfantasy"
    assert page.h1 == f"2028 dynasty rookie rankings — {label}" and f"No. 1: {want[0]['name']}," in page.description
    body = page.body.split("<tbody>")[1].split("</tbody>")[0]
    trs = body.split("<tr>")[1:]
    assert len(trs) == len(want)
    for tr, r in zip(trs, want, strict=True):                           # the rank column is this format's rank
        first = tr.split("</t")[0]
        assert first.endswith(f">{r['rk'][key]['rank']}")
        assert M.esc(r["name"]) in tr                                      # the row is that player
    il = next(j for j in page.jsonld if j["@type"] == "ItemList")
    assert [e["position"] for e in il["itemListElement"]] == list(range(1, len(want) + 1))
    assert [e["name"] for e in il["itemListElement"]] == [r["name"] for r in want]
    assert 'href="/prospects/2028">the 2028 Rookie Big Board</a>' in page.body
