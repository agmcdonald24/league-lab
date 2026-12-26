"""SEO-1: the prospect pages (league_lab_api/public/prospect_pages.py) on the DY-7 fixture board
(api/tests/fixtures/ff/prospects_board.csv through test_dy7's FakeDB) — no database, no network."""

from __future__ import annotations

import csv
import importlib.util
import io
from pathlib import Path

import psycopg
import pytest

import league_lab_api.main  # noqa: F401 - the app first: league_lab_api.prospects imports from it
from league_lab_api import db
from league_lab_api import prospects as PR
from league_lab_api.public import prospect_pages as X
from league_lab_api.public.markup import esc
from league_lab_api.public.page import PageNotFound

from .test_dy7 import FakeDB, _rows

GUTIERREZ = "5220473"        # ranked 1, FBS QB, eligible, 12 games
BRUNGARD = "5109518"         # FCS QB, the seed's top producer: on the board, not published
MCGILL = "5165011"           # hidden


def _use(monkeypatch, rows=None, fail=None):
    f = FakeDB(rows=rows, fail=fail)
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    # DY-9's consensus per row (``rk``): the fixture rows' ``rank_1qb`` / ``rank_sf`` stand in for the consensus tables
    ranks = {str(r["athlete_id"]): (r.get("rank_1qb"), r.get("rank_sf")) for r in rows or []
             if r.get("rank_1qb") is not None or r.get("rank_sf") is not None}
    real = PR._rankings

    def rankings(class_year, out):
        block = real(class_year, out)
        if not ranks:
            return block
        for r in out:
            a, b = ranks.get(str(r.get("athlete_id")), (None, None))
            if a is not None or b is not None:
                r["rk"] = {"1qb": {"rank": a} if a is not None else None,
                           "superflex": {"rank": b} if b is not None else None, "nfl": None, "src": {}}
        return {"available": True, "snapshot_date": "2026-12-17", "method_words": ["The mean of four sources."]}

    monkeypatch.setattr(PR, "_rankings", rankings)
    PR.clear()
    return f


@pytest.fixture
def fake(monkeypatch):
    f = _use(monkeypatch)
    yield f
    PR.clear()


@pytest.fixture
def unranked(monkeypatch):
    rows = _rows()
    for r in rows:
        r["our_rank"] = r["tier"] = r["notes"] = None
    f = _use(monkeypatch, rows=rows)
    yield f
    PR.clear()


def _published_rows() -> list[dict]:
    return [r for r in PR.answer(2027)["rows"] if X.published(r)]


def test_eligibility(fake):
    es = X.entries()
    assert es[0].path == "/prospects/2027" and es[0].updated == "2026-12-16"
    profiles = es[1:]
    pub = _published_rows()
    assert len(profiles) == len(pub) == 15
    assert all(e.indexable and e.family == "prospects" for e in es)
    assert len({e.path for e in es}) == len(es)
    for r in pub:
        assert r["eligible"] == "yes" and r["games"] >= X.MIN_GAMES
        assert r["our_rank"] is not None or (r["level"] == "FBS" and r["seed_pos_rank"] <= X.POS_CAP[r["position"]])
    rows = PR.answer(2027)["rows"]
    assert not any(X.published(r) for r in rows if r["eligible"] != "yes")
    assert not any(X.published(r) for r in rows if r["level"] != "FBS" and r["our_rank"] is None)
    assert BRUNGARD not in {r["athlete_id"] for r in pub}
    # a ranked FCS player is published; a ranked "if redshirted" one is not
    assert X.published({"eligible": "yes", "games": 8, "our_rank": 4, "level": "FCS", "position": "QB", "seed_pos_rank": 90})
    assert not X.published({"eligible": "if redshirted", "games": 8, "our_rank": 4, "level": "FBS", "position": "QB"})
    assert not X.published({"eligible": "yes", "games": 5, "our_rank": None, "level": "FBS", "position": "QB",
                            "seed_pos_rank": 1})


def test_board_with_ranks(fake):
    p = X.resolve("/prospects/2027", {})
    assert p.path == "/prospects/2027" and p.indexable and p.in_sitemap
    assert p.title.endswith(" | isuckatfantasy") and p.breadcrumbs[0] == ("Home", "/home")
    assert 'id="ranked"' in p.body and "College production leaders" in p.body
    assert p.body.index('id="ranked"') < p.body.index("College production leaders")
    assert p.body.count('href="/prospects/2027/') == 15
    for c in PR.answer(2027)["caveats"]:
        assert esc(c) in p.body
    assert "CC BY 4.0" in p.body and "cfbfastR-data" in p.body and 'href="/data/prospects-2027.csv"' in p.body
    for link in ("/dynasty/rookie-rankings", "/research", "/dynasty"):
        assert f'href="{link}"' in p.body
    ds = next(j for j in p.jsonld if j["@type"] == "Dataset")
    assert ds["license"] == X.LICENSE_URL and ds["temporalCoverage"] == "2026"
    assert ds["distribution"][0]["contentUrl"].endswith("/data/prospects-2027.csv")
    assert ds["isBasedOn"] == "https://github.com/sportsdataverse/cfbfastR-data"
    il = next(j for j in p.jsonld if j["@type"] == "ItemList")
    assert il["itemListElement"][0]["name"] == "Jackson Gutierrez"


def test_board_says_plainly_when_nothing_is_ranked(unranked):
    p = X.resolve("/prospects/2027", {})
    assert "No 2027 prospect is ranked yet" in p.body and "college production order" in p.body
    assert 'id="ranked"' not in p.body
    assert "ISAF Scouting Board</th>" not in p.body and "Our rank" not in p.body   # no hand ranks: no column
    assert "Not yet ranked" in p.description and "Rankings" not in p.title
    assert p.h1 == "2027 Rookie Big Board" and p.title.startswith("2027 Rookie Big Board: ")
    assert not any(j["@type"] == "ItemList" for j in p.jsonld)
    assert "not a ranking" in p.body


def test_aliases_and_canonicals(fake):
    assert X.resolve("/prospects", {}).path == "/prospects/2027"
    assert X.resolve("/prospects", {"position": "QB", "level": "FBS"}).path == "/prospects/2027"
    assert X.resolve("/prospects", {"class": "2027"}).path == "/prospects/2027"
    assert X.resolve("/prospects", {"class": "1999"}).path == "/prospects/2027"
    p = X.resolve("/prospects", {"player": GUTIERREZ})
    assert p.path == f"/prospects/2027/{GUTIERREZ}-jackson-gutierrez"
    assert X.resolve("/prospects", {"player": BRUNGARD}).path == "/prospects/2027"      # not published → the board
    assert X.resolve("/prospects", {"player": "nope"}).path == "/prospects/2027"
    stale = X.resolve(f"/prospects/2027/{GUTIERREZ}-someone-else", {})
    bare = X.resolve(f"/prospects/2027/{GUTIERREZ}", {})
    assert stale.path == bare.path == p.path and stale.indexable
    assert X.resolve("/dynasty", {}) is None and X.resolve("/prospectsx", {}) is None


@pytest.mark.parametrize("path", ["/prospects/2031", "/prospects/abc", "/prospects/1850", "/prospects/2027/999999",
                                  f"/prospects/2027/{MCGILL}-kennedy-mcgill", "/prospects/2027/x-y",
                                  f"/prospects/2027/{GUTIERREZ}/more"])
def test_404s(fake, path):
    with pytest.raises(PageNotFound):
        X.resolve(path, {})


def test_known_but_unpublished_is_noindex(fake):
    p = X.resolve(f"/prospects/2027/{BRUNGARD}", {})
    assert p.path == f"/prospects/2027/{BRUNGARD}-beau-brungard"
    assert p.indexable is False and p.in_sitemap is False
    assert p.h1 == "Beau Brungard — QB, Youngstown State"
    assert p.path not in {e.path for e in X.entries()}


def test_profile(fake):
    p = X.resolve(f"/prospects/2027/{GUTIERREZ}-jackson-gutierrez", {})
    assert p.h1 == "Jackson Gutierrez — QB, Navy" and p.indexable and p.og_type == "profile"
    assert "College production rank at QB in this class (not a projection)" in p.body
    assert "Pass yds" in p.body and p.body.index("Pass yds") < p.body.index("Rush yds")     # a QB: passing first
    assert "The one we want" in p.body and "<dt>ISAF Scouting Board rank</dt><dd>1</dd>" in p.body
    assert 'id="ours">ISAF Scouting Board' in p.body and "Our rank" not in p.body
    assert p.breadcrumbs[-2] == ("2027 Rookie Big Board", "/prospects/2027")
    assert "Rank (ISAF Consensus)" not in p.body              # the class has no consensus: no "Unranked" claim
    assert 'href="/prospects/2027"' in p.body and 'href="/research"' in p.body
    near = p.body.split('id="nearby"')[1].split("</section>")[0]
    assert 1 <= near.count("<li>") <= X.NEAREST and GUTIERREZ not in near
    pp = p.jsonld[0]
    assert pp["@type"] == "ProfilePage" and pp["mainEntity"]["name"] == "Jackson Gutierrez"
    assert pp["mainEntity"]["affiliation"] == {"@type": "CollegeOrUniversity", "name": "Navy"}
    assert p.updated == "2026-12-16" and p.breadcrumbs[-1] == ("Jackson Gutierrez", p.path)
    # an unranked published WR/RB has no "take" section
    other = next(r for r in _published_rows() if r["our_rank"] is None and not r["tier"] and not r["notes"])
    q = X.resolve(X.profile_path(2027, other), {})
    assert 'id="ours"' not in q.body


def test_escaping_and_missing_values(monkeypatch):
    rows = _rows()
    g = next(r for r in rows if r["athlete_id"] == GUTIERREZ)
    g.update(name="O'Neil <b>Bold</b>", notes="<script>alert(1)</script> & 'x'", tier="<i>", height_in=None,
             weight_lb=None, school="A&M <u>")
    _use(monkeypatch, rows=rows)
    try:
        p = X.resolve(f"/prospects/2027/{GUTIERREZ}", {})
        assert p.path == f"/prospects/2027/{GUTIERREZ}-oneil-b-bold-b"
        assert "<b>Bold" not in p.body and "<script>" not in p.body and "<i>" not in p.body and "<u>" not in p.body
        assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; 'x'" in p.body
        facts = p.body.split('<dl class="facts">')[1].split("</dl>")[0]
        assert "<dt>Height</dt><dd><span class=\"na\"" in facts and "<dt>Weight</dt><dd><span class=\"na\"" in facts
        assert "0 lb" not in facts
        b = X.resolve("/prospects/2027", {})
        assert "<b>Bold" not in b.body and "O'Neil &lt;b&gt;Bold&lt;/b&gt;" in b.body
    finally:
        PR.clear()


def test_titles_descriptions_unique_and_hash_stable(fake):
    pages = [X.resolve(e.path, {}) for e in X.entries()]
    assert len({p.title for p in pages}) == len(pages)
    assert len({p.description for p in pages}) == len(pages)
    assert all(p.title.endswith(" | isuckatfantasy") and p.description and p.h1 for p in pages)
    h = [p.content_hash() for p in pages]
    PR.clear()
    assert [X.resolve(e.path, {}).content_hash() for e in X.entries()] == h


def test_csv(fake):
    text = X.csv_text(2027)
    rows = list(csv.DictReader(io.StringIO(text)))
    assert tuple(rows[0].keys()) == X.CSV_COLUMNS
    assert not any("headshot" in c for c in X.CSV_COLUMNS) and "espncdn" not in text
    assert len(rows) == len(_published_rows()) == 15
    assert rows[0]["name"] == "Jackson Gutierrez" and rows[0]["our_rank"] == "1"
    assert rows[0]["profile_url"].endswith(f"/prospects/2027/{GUTIERREZ}-jackson-gutierrez")
    assert X.csv_text(2031) is None and X.csv_text("x") is None
    assert X._csv_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and X._csv_cell(None) == ""


def test_unreadable_board_is_the_plain_shell(monkeypatch):
    _use(monkeypatch, fail=psycopg.OperationalError("down"))
    try:
        assert X.resolve("/prospects", {}) is None
        assert X.resolve("/prospects/2027", {}) is None
        assert X.entries() == [] and X.csv_text(2027) is None
    finally:
        PR.clear()


# ---- format ranks (rank_1qb / rank_sf: DY-9's consensus) ----------------------------------------------------------------------------


def _with_formats(n_1qb: int, n_sf: int) -> list[dict]:
    """Fixture rows with the first ``n_1qb`` visible rows carrying a 1QB rank and the first ``n_sf`` a Superflex rank."""
    rows = _rows()
    i = j = 0
    for r in rows:
        r["rank_1qb"] = r["rank_sf"] = None
        if r["hidden"]:
            continue
        if i < n_1qb:
            i += 1
            r["rank_1qb"] = i
        if j < n_sf:
            j += 1
            r["rank_sf"] = j
    return rows


def _board_html(monkeypatch, rows) -> str:
    _use(monkeypatch, rows=rows)
    try:
        return X.resolve("/prospects/2027", {}).body
    finally:
        PR.clear()


def test_format_rank_columns_only_when_present(monkeypatch):
    rows = _rows()
    for r in rows:
        r["rank_1qb"] = r["rank_sf"] = None
    body = _board_html(monkeypatch, rows)
    assert "1QB rank</th>" not in body and "Superflex rank</th>" not in body
    assert "/dynasty/rookie-rankings/2027/1qb" not in body and "/dynasty/rookie-rankings/2027/superflex" not in body
    body = _board_html(monkeypatch, _with_formats(1, 0))
    head = body.split("<thead>")[1].split("</thead>")[0]
    assert head.index(">Superflex rank</th>") < head.index(">1QB rank</th>") < head.index(">ISAF Scouting Board</th>")
    assert "ISAF Consensus" in body and "Draft Sharks" in body                # the consensus is attributed
    g = next(tr for tr in body.split("<tr>") if f'href="/prospects/2027/{GUTIERREZ}' in tr)
    cells = g.split("</t")
    assert 'class="na"' in cells[0] and 'class="na"' in cells[1]            # no SF / 1QB rank: dashes, never 0
    assert '<th scope="row" class="text"><a href="/prospects/2027/' + GUTIERREZ in g   # the player names the row


def test_format_counts_and_links_at_ten(monkeypatch):
    n_visible = sum(1 for r in _rows() if not r["hidden"])
    assert n_visible >= 10
    _use(monkeypatch, rows=_with_formats(10, 9))
    try:
        assert X.format_counts(2027) == {"1qb": 10, "sf": 9}
        assert X.format_counts(None) == {"1qb": 10, "sf": 9}
        b = X.resolve("/prospects/2027", {}).body
        assert 'href="/dynasty/rookie-rankings/2027/1qb"' in b
        assert "/dynasty/rookie-rankings/2027/superflex" not in b
        p = X.resolve(f"/prospects/2027/{GUTIERREZ}", {}).body
        assert 'href="/dynasty/rookie-rankings/2027/1qb"' in p and "/superflex" not in p
        assert X.format_counts(2031) == {"1qb": 0, "sf": 0}
    finally:
        PR.clear()
    _use(monkeypatch, rows=_with_formats(10, 10))
    try:
        b = X.resolve("/prospects/2027", {}).body
        assert 'href="/dynasty/rookie-rankings/2027/superflex"' in b
    finally:
        PR.clear()
    _use(monkeypatch, fail=psycopg.OperationalError("down"))
    try:
        assert X.format_counts(2027) == {"1qb": 0, "sf": 0}
    finally:
        PR.clear()


def test_profile_format_facts_only_when_present(monkeypatch):
    rows = _with_formats(0, 0)
    g = next(r for r in rows if r["athlete_id"] == GUTIERREZ)
    g["rank_sf"] = 3
    _use(monkeypatch, rows=rows)
    try:
        facts = X.resolve(f"/prospects/2027/{GUTIERREZ}", {}).body.split('<dl class="facts">')[1].split("</dl>")[0]
        assert "<dt>Superflex rank (ISAF Consensus)</dt><dd>3</dd>" in facts
        assert "<dt>1QB rank (ISAF Consensus)</dt><dd>Unranked</dd>" in facts   # never a fabricated rank
        assert facts.index("Superflex rank") < facts.index("1QB rank")
    finally:
        PR.clear()


def test_a_format_rank_publishes_like_our_rank(monkeypatch):
    rows = _with_formats(0, 0)
    b = next(r for r in rows if r["athlete_id"] == BRUNGARD)        # FCS, unranked: not published
    assert b["our_rank"] is None
    b["rank_1qb"] = 7
    _use(monkeypatch, rows=rows)
    try:
        p = X.resolve(f"/prospects/2027/{BRUNGARD}", {})
        assert p.indexable and p.in_sitemap and p.path in {e.path for e in X.entries()}
        board = X.resolve("/prospects/2027", {}).body
        ranked = board.split('id="ranked"')[1].split("</section>")[0]
        assert BRUNGARD in ranked
        assert not X.published({"eligible": "if redshirted", "games": 9, "rank_sf": 2, "level": "FBS", "position": "WR"})
    finally:
        PR.clear()


# ---- college production comparisons --------------------------------------------------------------------------------


def _pool() -> dict:
    """A tiny hand-made pool: distances are easy to check by hand."""
    feats = [["rec_pg", "Rec/g", "rec"], ["rec_ypg", "Rec yds/g", "rec_yds"]]

    def pl(gid, name, rec_pg, rec_ypg, rnd=2, pick=40, ppg=12.5, hit=False):
        return {"gsis_id": gid, "name": name, "school": "State U", "final_season": 2019, "games": 12,
                "draft_year": 2020, "draft_round": rnd, "draft_pick": pick, "pg": {"rec_pg": rec_pg, "rec_ypg": rec_ypg},
                "best_ppg_3": ppg, "hit_top12": hit, "best_finish_3": 30}

    players = [pl("00-1", "Near One", 6.0, 80.0, 1, 10, 17.2, True), pl("00-2", "Near Two", 6.0, 70.0),
               pl("00-3", "Far Away", 2.0, 20.0, None, None, None), pl("00-4", "O'Hara <b>X</b>", 5.0, 80.0),
               pl("00-0", "Tie Twin", 6.0, 70.0)]
    return {"classes": [2015, 2023], "min_games": 6, "last_nfl_season": 2025,
            "positions": {"WR": {"features": feats, "mean": {"rec_pg": 5.0, "rec_ypg": 64.0},
                                 "sd": {"rec_pg": 1.0, "rec_ypg": 10.0}, "n": 5, "players": players}}}


WR_LINE = {"position": "WR", "name": "Pat <i>Q</i>", "school": "Tech", "season": 2026, "games": 10, "rec": 60,
           "rec_yds": 780, "rec_td": 2}


def test_comps_nearest_by_z_scored_distance():
    block, me, near = X.nearest_comps(WR_LINE, _pool())
    assert me == {"rec_pg": 6.0, "rec_ypg": 78.0}
    # z distances: 00-1 = |78-80|/10 = 0.2; 00-0 and 00-2 = 0.8 (a tie → gsis_id); 00-4 = sqrt(1 + 0.04) ≈ 1.02
    assert [p["gsis_id"] for _d, p in near] == ["00-1", "00-0", "00-2"]
    assert [round(d, 3) for d, _p in near] == [0.2, 0.8, 0.8]
    assert X.nearest_comps(WR_LINE, _pool(), n=5)[2][3][1]["gsis_id"] == "00-4"


def test_comps_section_wording_links_and_escaping():
    html = X.comps_section(WR_LINE, _pool())
    assert html.startswith("<section>") and 'id="comps"' in html and "College production comparisons" in html
    assert "These are statistical neighbours in one college season, not projections." in html
    assert "draft capital explains NFL outcomes far better than college production" in html
    assert 'href="/research/college-production-vs-draft-capital"' in html
    assert "Receiving touchdowns are left out" in html and "Euclidean" in html and "z-score" in html
    assert 'href="/player/00-1"' in html and "2020 round 1, pick 10" in html and "17.2" in html
    assert html.count('href="/player/') == X.COMPS
    assert "<i>Q" not in html and "Pat &lt;i&gt;Q&lt;/i&gt; (prospect)" in html
    assert X.comps_section(WR_LINE, _pool()) == html                         # deterministic


def test_comps_escape_names_and_dash_unknown_outcomes():
    pool = _pool()
    line = {**WR_LINE, "rec": 50, "rec_yds": 640}                            # 5.0 / 64.0: nearest are 00-4 and others
    html = X.comps_section(line, pool)
    assert "<b>X" not in html and "O'Hara &lt;b&gt;X&lt;/b&gt;" in html
    pool["positions"]["WR"]["players"] = [p for p in pool["positions"]["WR"]["players"] if p["gsis_id"] == "00-3"]
    far = X.comps_section(line, pool)
    row = far.split('href="/player/00-3"')[1].split("</tr>")[0]
    assert row.count('class="na"') >= 2 and ">0.0<" not in row                # undrafted / no best PPR: dashes


@pytest.mark.parametrize("line", [
    {**WR_LINE, "games": 0}, {**WR_LINE, "games": None}, {**WR_LINE, "rec_yds": None},
    {**WR_LINE, "position": "K"},
])
def test_no_comparable_line_means_no_section(line):
    assert X.nearest_comps(line, _pool()) is None
    assert X.comps_section(line, _pool()) == ""


def test_profile_comps_from_the_shipped_pool(fake):
    p = X.resolve(f"/prospects/2027/{GUTIERREZ}-jackson-gutierrez", {})
    sec = p.body.split('id="comps"')[1].split("</section>")[0]
    assert sec.count('href="/player/') == X.COMPS and "not projections" in sec
    assert p.body.index('id="comps"') < p.body.index('id="more"')
    # an unpublished profile carries no comparisons
    q = X.resolve(f"/prospects/2027/{BRUNGARD}", {})
    assert 'id="comps"' not in q.body


def test_profile_without_a_comparable_pool_has_no_comps_section(fake, monkeypatch):
    """The answer fills counts (0 when absent), so on a page "nothing comparable" means no pool for the position or no
    readable pool file: then no section at all, not an empty table."""
    pool = _pool()                                                          # WR only: a QB has nothing to compare
    monkeypatch.setattr(X, "comps_data", lambda: pool)
    p = X.resolve(f"/prospects/2027/{GUTIERREZ}", {})
    assert 'id="comps"' not in p.body and "College production comparisons" not in p.body
    monkeypatch.setattr(X, "comps_data", lambda: None)
    assert 'id="comps"' not in X.resolve(f"/prospects/2027/{GUTIERREZ}", {}).body


def test_the_profile_shows_the_box_score_and_compares_the_play_file(monkeypatch):
    """One source above (34 touchdowns, never the play file's), the pool's own definition in the comparison."""
    from .test_dy7 import _sourced
    rows = _rows()
    s = _sourced(rows)
    _use(monkeypatch, rows=rows)
    try:
        qb = X.resolve(f"/prospects/2027/{s['qb']['athlete_id']}", {})
        assert "3,926 pass yds, 34 TD, 11 INT; 181 rush yds, 5 TD in 11 games (box scores for 11" in qb.description
        d = PR.answer(2027)
        r = X._find(d, str(s["qb"]["athlete_id"]))
        sec = X.comps_section(r, play=d["play_lines"][r["athlete_id"]])
        assert "Pass TD/g" not in sec and "Passing touchdowns are left out" in sec
        assert f">{3960 / 12:.0f}<" in sec and f">{3926 / 11:.0f}<" not in sec
        assert X.comps_section(r) == ""                       # a box-score line is never compared with the play-file pool
        wr = X.resolve(f"/prospects/2027/{s['wr']['athlete_id']}", {})
        assert "None" not in wr.body and "None" not in wr.description and "half-PPR points" not in wr.description
        assert "touchdowns not known" in wr.description
        rb = X.resolve(f"/prospects/2027/{s['rb']['athlete_id']}", {})
        assert "no stat line on file." in rb.body and "None" not in rb.body and not rb.indexable
    finally:
        PR.clear()


def test_one_heading_and_one_breadcrumb_in_the_page(fake):
    from league_lab_api.public.render import fragment
    for path in ("/prospects/2027", f"/prospects/2027/{GUTIERREZ}"):
        html = fragment(X.resolve(path, {}))
        assert html.count("<h1") == 1 and html.lower().count('aria-label="breadcrumb"') == 1


def test_shipped_pool_is_sane_and_fresh():
    d = X.comps_data()
    assert d is not None and set(d["positions"]) == {"QB", "RB", "WR", "TE"}
    for b in d["positions"].values():
        keys = [k for k, _l, _c in b["features"]]
        assert not {"rec_tdpg", "pass_tdpg"} & set(keys) and b["n"] == len(b["players"]) >= 20
        for pl in b["players"]:
            assert pl["games"] >= d["min_games"] and set(pl["pg"]) == set(keys)
            assert d["classes"][0] <= pl["draft_year"] <= d["classes"][1]
    root = Path(__file__).resolve().parents[2]
    if not (root / "analysis" / "rookie_model" / "out" / "dataset.csv").is_file():
        pytest.skip("analysis/ not in this checkout")
    spec = importlib.util.spec_from_file_location("build_research_data", root / "scripts" / "build_research_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert X.COMPS_DATA.read_text(encoding="utf-8") == mod.dumps(mod.comps()), \
        "stale: run `uv run python scripts/build_research_data.py` and commit the JSON"


def test_the_consensus_follows_the_third_party_switch(monkeypatch):
    _use(monkeypatch, rows=_with_formats(10, 10))
    monkeypatch.setenv("LEAGUE_LAB_PUBLIC_THIRD_PARTY", "noindex")
    try:
        b = X.resolve("/prospects/2027", {}).body
        assert "Consensus 1QB" not in b and "/dynasty/rookie-rankings/2027/1qb" not in b
        assert X.format_counts(2027) == {"1qb": 0, "sf": 0}
    finally:
        PR.clear()


# ---- the Rookie Big Board: the ISAF Consensus leads, Superflex order, 1QB beside it --------------------------------------------


def _with_split_formats(n: int = 12) -> list[dict]:
    """The first ``n`` visible rows ranked in both formats, Superflex in the reverse of the 1QB order; no hand ranks."""
    rows = _rows()
    vis = [r for r in rows if not r["hidden"]][:n]
    for r in rows:
        r["rank_1qb"] = r["rank_sf"] = r["our_rank"] = r["tier"] = r["notes"] = None
    for i, r in enumerate(vis):
        r["rank_1qb"], r["rank_sf"] = i + 1, n - i
    return rows


def test_big_board_leads_with_the_consensus_in_superflex_order(monkeypatch):
    rows = _with_split_formats()
    _use(monkeypatch, rows=rows)
    try:
        p = X.resolve("/prospects/2027", {})
        ranked_pub = [r for r in PR.answer(2027)["rows"] if X.published(r) and r["rank_sf"] is not None]
        assert len(ranked_pub) >= 2
        assert p.h1 == "2027 Rookie Big Board"
        assert p.title == "2027 Rookie Big Board: Dynasty Rookie Rankings, 1QB and Superflex | isuckatfantasy"
        assert f"{len(ranked_pub)} dynasty rookie prospects ranked by the ISAF Consensus" in p.description
        assert "1,9" not in p.description                                   # never the candidate pool as "ranked"
        assert p.path == "/prospects/2027" and p.breadcrumbs[-1] == ("2027 Rookie Big Board", "/prospects/2027")
        sec = p.body.split('id="ranked"')[1].split("</section>")[0]
        head = sec.split("<thead>")[1].split("</thead>")[0]
        assert head.index("Superflex rank") < head.index("1QB rank") < head.index(">Player<")
        assert "ISAF Scouting Board</th>" not in p.body and "Our rank" not in p.body   # no hand ranks: no column
        want = [r["athlete_id"] for r in sorted(ranked_pub, key=lambda r: r["rank_sf"])]
        got = [tr.split('href="/prospects/2027/')[1].split("-")[0].split('"')[0]
               for tr in sec.split("<tr>")[2:]]
        assert got == want                                                  # Superflex order, not 1QB, not production
        first = sec.split("<tr>")[2].split("</t")
        top = min(ranked_pub, key=lambda r: r["rank_sf"])
        assert f">{top['rank_sf']}" in first[0] and f">{top['rank_1qb']}" in first[1]
        il = next(j for j in p.jsonld if j["@type"] == "ItemList")
        assert il["name"] == "2027 Rookie Big Board: ISAF Consensus, Superflex"
        assert [e["position"] for e in il["itemListElement"]] == list(range(1, len(want) + 1))
        assert [e["url"].split("/prospects/2027/")[1].split("-")[0] for e in il["itemListElement"]] == want
        prod = p.body.split('id="production"')[1].split("</section>")[0]
        assert "college production order (not a ranking)" in prod
        # the production table is in seed order
        seeds = [r["seed_rank"] for r in PR.answer(2027)["rows"] if X.published(r) and not X._ranked(r)]
        assert seeds == sorted(seeds)
        # the CSV follows the board's order
        csv_ids = [r["espn_athlete_id"] for r in csv.DictReader(io.StringIO(X.csv_text(2027)))]
        assert csv_ids[:len(want)] == want
    finally:
        PR.clear()


def test_profile_shows_both_consensus_ranks_and_links_both_format_pages(monkeypatch):
    rows = _with_split_formats()
    _use(monkeypatch, rows=rows)
    try:
        X.resolve("/prospects/2027", {})                                    # the loader copies rk into rank_1qb/rank_sf
        r = next(x for x in PR.answer(2027)["rows"] if X.published(x) and x["rank_sf"] is not None)
        p = X.resolve(X.profile_path(2027, r), {})
        facts = p.body.split('<dl class="facts">')[1].split("</dl>")[0]
        assert (f'<dt>Superflex rank (ISAF Consensus)</dt><dd>{r["rank_sf"]} · '
                '<a href="/dynasty/rookie-rankings/2027/superflex">') in facts
        assert (f'<dt>1QB rank (ISAF Consensus)</dt><dd>{r["rank_1qb"]} · '
                '<a href="/dynasty/rookie-rankings/2027/1qb">') in facts
        assert f"ISAF Consensus: Superflex No. {r['rank_sf']}, 1QB No. {r['rank_1qb']}." in p.description
        assert 'href="/prospects/2027">The 2027 Rookie Big Board</a>' in p.body
        assert 'id="stats"' in p.body and 'id="production"' in p.body       # the stats stay
        u = next(x for x in PR.answer(2027)["rows"] if X.published(x) and x["rank_sf"] is None)
        q = X.resolve(X.profile_path(2027, u), {})
        assert "<dt>Superflex rank (ISAF Consensus)</dt><dd>Unranked · " in q.body
        assert "He is not ranked by the ISAF Consensus." in q.body and "ISAF Consensus:" not in q.description
    finally:
        PR.clear()
