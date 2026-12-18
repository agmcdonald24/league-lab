"""SEO-1: the prospect pages (league_lab_api/public/prospect_pages.py) on the DY-7 fixture board
(api/tests/fixtures/ff/prospects_board.csv through test_dy7's FakeDB) — no database, no network."""

from __future__ import annotations

import csv
import io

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
    assert "Our rankings" in p.body and "College production leaders" in p.body
    assert p.body.index("Our rankings") < p.body.index("College production leaders")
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
    assert "has not ranked the 2027 class yet" in p.body
    assert "Our rankings" not in p.body and "Our rank" in p.body       # the column stays, every cell a dash
    assert "Not yet ranked" in p.description and "Rankings" not in p.title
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
    assert "The one we want" in p.body and "Our rank" in p.body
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
