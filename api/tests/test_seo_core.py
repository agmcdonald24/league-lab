"""SEO-1: the public discovery layer's core — no database. The shell rendering with a stand-in family, robots.txt per
host and per switch, the IndexNow key file, the real 404s, the escaping of every value and of JSON-LD, the content
hash, and the web app's path list kept in step with its router (docs/SEO.md)."""

from __future__ import annotations

import json
import re
import sys
import types
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from league_lab_api.main import app
from league_lab_api.public import config, crawlers, markup, registry, render, spa
from league_lab_api.public.page import Page, PageNotFound
from league_lab_api.settings import ROOT

CANON = {"host": "isuckatfantasy.io"}
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


@pytest.fixture
def dist(tmp_path, monkeypatch):
    d = tmp_path / "dist"
    d.mkdir()
    (d / "index.html").write_text((ROOT / "web" / "index.html").read_text())
    monkeypatch.setenv("LEAGUE_LAB_WEB_DIST", str(d))
    return d


def _page(path="/research/test-page", name="Ja'Marr <b>Chase</b>", **kw) -> Page:
    body = markup.table([("Rank", "num"), ("Player", "text"), ("Value", "num")],
                        [[markup.num(1), markup.link("/player/00-0036900", name), markup.num(None)]], caption="Top")
    base = dict(path=path, family="research", title=f"{name} test | isuckatfantasy", description=f"About {name}.",
                h1=f"{name} heading", body=body, breadcrumbs=[("Home", "/home"), ("Research", "/research"), ("Test", path)],
                jsonld=[{"@type": "ItemList", "name": "</script><script>alert(1)</script>"}], updated="2026-12-11")
    base.update(kw)
    return Page(**base)


@pytest.fixture
def family(monkeypatch):
    """A stand-in family: /research/test-page (and the alias /old-test), /research/missing → 404."""
    mod = types.ModuleType("league_lab_api.public.fake_pages")
    state = {"page": _page(), "indexable": True}

    def resolve(path, params):
        if path in ("/research/test-page", "/old-test"):
            p = state["page"]
            p.indexable = state["indexable"]
            return p
        if path == "/research/missing":
            raise PageNotFound(path)
        return None

    mod.resolve = resolve
    mod.entries = lambda: [registry.Entry("/research/test-page", "research", "2026-12-11", state["indexable"])]
    monkeypatch.setitem(sys.modules, "league_lab_api.public.fake_pages", mod)
    monkeypatch.setattr(registry, "FAMILIES", ("fake_pages",))
    registry.reset()
    from league_lab_api.public import publish
    monkeypatch.setattr(publish, "lastmods", lambda: {})
    yield state
    registry.reset()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


# ------------------------------------------------------------------------------------------------ markup and page
def test_markup_escapes_every_value_and_shows_missing_as_a_dash():
    html = _page().body
    assert "<b>" not in html and "Ja'Marr &lt;b&gt;Chase&lt;/b&gt;" in html
    assert markup.DASH in html and ">0<" not in html                       # unknown is not zero
    assert markup.num(float("nan")) == markup.DASH and markup.num(0) == "0"
    assert markup.attr('"><x') == "&quot;&gt;&lt;x"
    assert markup.slug("Ja'Marr Chase Jr.") == "jamarr-chase-jr" and markup.slug("José Núñez") == "jose-nunez"
    assert '<th scope="row"' in html and '<th scope="col"' in html and "<caption>Top</caption>" in html


def test_content_hash_is_stable_and_follows_the_content():
    a, b = _page(), _page()
    assert a.content_hash() == b.content_hash()
    assert _page(description="Other.").content_hash() != a.content_hash()
    assert _page(indexable=False).content_hash() != a.content_hash()


def test_jsonld_cannot_close_its_script_and_has_breadcrumbs():
    tags = render.head_tags(_page(), indexable=True)
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', tags)
    assert len(blocks) == 2
    data = [json.loads(b) for b in blocks]
    assert data[0]["name"] == "</script><script>alert(1)</script>"            # the value survives, escaped as \u003c
    assert "</script><script>" not in tags.replace("</script>\n", "").split("ld+json")[1][:200]
    crumbs = data[1]
    assert crumbs["@type"] == "BreadcrumbList" and crumbs["itemListElement"][-1]["item"] == "https://isuckatfantasy.io/research/test-page"


# ------------------------------------------------------------------------------------------------ the shell
def test_public_page_is_in_the_raw_html_with_its_own_head(dist, family, client):
    r = client.get("/research/test-page", headers=CANON)
    assert r.status_code == 200 and "x-robots-tag" not in r.headers
    t = r.text
    assert t.count("<title>") == 1 and "<title>Ja&#x27;Marr &lt;b&gt;Chase&lt;/b&gt; test | isuckatfantasy</title>" in t
    assert '<link rel="canonical" href="https://isuckatfantasy.io/research/test-page" />' in t
    assert t.count("<h1>") == 1 and "<table>" in t and 'content="noindex' not in t
    assert '<div id="app"><div class="ssr" data-ssr="research">' in t
    for href in ("/dynasty/rankings/superflex", "/prospects", "/research", "/nfl"):     # the site's links, crawlable
        assert f'href="{href}"' in t
    # the inline script the CSP hashes is untouched
    assert t.count("<script>") == (dist / "index.html").read_text().count("<script>")


def test_an_alias_carries_the_canonical_of_its_page(dist, family, client):
    t = client.get("/old-test?position=WR&all=1", headers=CANON).text
    assert '<link rel="canonical" href="https://isuckatfantasy.io/research/test-page" />' in t


def test_noindex_off_the_canonical_host_with_a_league_or_when_the_page_says_so(dist, family, client):
    for headers, path in (({"host": "league-lab.onrender.com"}, "/research/test-page"),
                          (CANON, "/research/test-page?league=123")):
        r = client.get(path, headers=headers)
        assert r.status_code == 200 and r.headers.get("x-robots-tag") == "noindex", path
        assert '<meta name="robots" content="noindex, follow" />' in r.text
    family["indexable"] = False
    r = client.get("/research/test-page", headers=CANON)
    assert r.headers.get("x-robots-tag") == "noindex"


def test_a_familys_missing_page_and_an_unknown_path_answer_404(dist, family, client):
    for path in ("/research/missing", "/nope-xyz", "/players/jahmyr-gibbs-not-a-route", "/favicon.ico"):
        r = client.get(path, headers=CANON)
        assert r.status_code == 404 and r.headers.get("x-robots-tag") == "noindex", path
        assert '<div id="app">' in r.text                                  # the web app still starts
    # the web app's own screens stay 200
    for path in ("/", "/home", "/rankings", "/trade-calc", "/blog", "/player/00-0036900", "/prospects", "/dynasty"):
        assert client.get(path, headers=CANON).status_code == 200, path


def test_indexing_off_switch(dist, family, client, monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_INDEXING", "off")
    assert client.get("/research/test-page", headers=CANON).headers.get("x-robots-tag") == "noindex"
    assert "Disallow: /\n" in client.get("/robots.txt", headers=CANON).text


# ------------------------------------------------------------------------------------------------ robots, key, sitemap
def test_robots_on_the_canonical_host(client):
    t = client.get("/robots.txt", headers=CANON).text
    assert "User-agent: *\nAllow: /" in t and "Disallow: /api/" in t and "Disallow: /account" in t
    assert "Sitemap: https://isuckatfantasy.io/sitemap.xml" in t
    # the public families are never disallowed
    for p in ("/dynasty", "/prospects", "/player/", "/nfl", "/research", "/rankings", "/blog"):
        assert not any(line == f"Disallow: {p}" or (line.startswith("Disallow: ") and p.startswith(line[10:]) and line[10:] != "/")
                       for line in t.splitlines() if "User-agent" not in line), p
    groups = t.split("User-agent: ")
    training = {g.splitlines()[0]: g for g in groups[1:]}
    for agent in ("GPTBot", "ClaudeBot", "Google-Extended", "CCBot", "Applebot-Extended"):
        assert "Disallow: /" in training[agent]
    for search in ("OAI-SearchBot", "PerplexityBot", "Googlebot", "Bingbot", "ChatGPT-User", "Claude-SearchBot"):
        assert search not in training                                      # they follow `*`: allowed


def test_robots_training_switch_and_other_hosts(client, monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_AI_TRAINING", "allow")
    assert "GPTBot" not in client.get("/robots.txt", headers=CANON).text
    t = client.get("/robots.txt", headers={"host": "league-lab.onrender.com"}).text
    assert "User-agent: *\nDisallow: /" in t and "Sitemap" not in t


def test_indexnow_key_file(client):
    k = config.indexnow_key()
    assert config.KEY_RE.fullmatch(k)
    r = client.get(f"/{k}.txt")
    assert r.status_code == 200 and r.text == k and r.headers["content-type"].startswith("text/plain")
    assert client.get("/0123456789abcdef.txt").status_code == 404


def test_sitemap_lists_the_published_pages_with_their_dates(family, client):
    root = ET.fromstring(client.get("/sitemap.xml").content)
    got = {u.findtext(f"{SM}loc"): u.findtext(f"{SM}lastmod") for u in root.iter(f"{SM}url")}
    assert got["https://isuckatfantasy.io/research/test-page"] == "2026-12-11"
    assert len(got) == len(list(root.iter(f"{SM}url")))                    # no duplicates
    family["indexable"] = False
    registry.reset()
    assert "test-page" not in client.get("/sitemap.xml").text


def test_status_and_crawler_counts(dist, family, client):
    crawlers.reset()
    client.get("/research/test-page", headers={**CANON, "user-agent": "Mozilla/5.0 (compatible; bingbot/2.0)"})
    s = client.get("/api/public/status", headers=CANON).json()
    assert s["host_indexable"] is True and s["families"]["research"]["pages"] == 1
    assert s["crawlers"]["requests"] == {"Bingbot": 1}
    assert crawlers.family("Mozilla/5.0 (compatible; GPTBot/1.3)") == "GPTBot"


def test_public_page_json_for_the_web_app(family, client):
    j = client.get("/api/public/page", params={"path": "/old-test"}).json()
    assert j["path"] == "/research/test-page" and "<table>" in j["body"]
    assert client.get("/api/public/page", params={"path": "/research/missing"}).status_code == 404


def test_verification_tokens(monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_GOOGLE_SITE_VERIFICATION", "abcDEF123_-xyz")
    monkeypatch.setenv("LEAGUE_LAB_BING_SITE_VERIFICATION", 'bad"><script>')
    tags = render.head_tags(_page(), indexable=True)
    assert '<meta name="google-site-verification" content="abcDEF123_-xyz" />' in tags and "msvalidate" not in tags


# ------------------------------------------------------------------------------------------------ the router in step
def test_spa_paths_match_the_web_apps_router():
    src = (ROOT / "web" / "src" / "lib" / "router.svelte.ts").read_text()
    table = src.split("const NAMED", 1)[1].split("};", 1)[0]
    named = set(re.findall(r'"(/[a-z-]*)"\s*:', table))
    assert named, "router NAMED table not found"
    assert named | {"/"} <= spa.NAMED, f"add to public/spa.py NAMED: {sorted(named - spa.NAMED)}"


def test_the_web_apps_own_screens_carry_their_own_canonical(dist, family, client):
    # before SEO-1 every screen without a preview claimed the home page as its canonical
    t = client.get("/trends", headers=CANON).text
    assert '<link rel="canonical" href="https://isuckatfantasy.io/trends" />' in t
    assert '<meta property="og:url" content="https://isuckatfantasy.io/trends" />' in t
    r = client.get("/account", headers=CANON)
    assert r.headers.get("x-robots-tag") == "noindex" and 'rel="canonical"' not in r.text
    assert 'rel="canonical"' not in client.get("/nope-xyz", headers=CANON).text
    t = client.get("/", headers=CANON).text
    assert '<link rel="canonical" href="https://isuckatfantasy.io/" />' in t


@pytest.mark.parametrize("path", ["/about", "/trends", "/compare", "/receivers", "/film"])
def test_the_public_screens_have_their_own_title_and_description(dist, family, client, path):
    def head(p):
        t = client.get(p, headers=CANON).text
        return re.search(r"<title>([^<]*)</title>", t).group(1), re.search(r'<meta name="description" content="([^"]*)"', t).group(1)
    title, desc = head(path)
    home = head("/")
    assert title != home[0] and desc != home[1]
    assert f'<link rel="canonical" href="https://isuckatfantasy.io{path}" />' in client.get(path, headers=CANON).text


def test_home_is_the_same_page_as_root_for_search_engines(dist, family, client):
    t = client.get("/home", headers=CANON).text
    assert '<link rel="canonical" href="https://isuckatfantasy.io/" />' in t
    assert "https://isuckatfantasy.io/home<" not in client.get("/sitemap.xml").text


def test_the_home_page_carries_links_to_every_section_before_javascript(dist, client):
    t = client.get("/", headers=CANON).text
    assert "<title>isuckatfantasy</title>" in t                       # the image workflow's grep: the head is IN-1's
    app = t.split('<div id="app">', 1)[1]
    assert app.count("<h1>") == 1 and 'data-ssr="home"' in app
    for p in ("/dynasty", "/dynasty/rookie-rankings", "/prospects", "/nfl", "/research", "/trade-calc"):
        assert f'href="{p}"' in app
    assert 'data-ssr="home"' not in client.get("/?league=x", headers=CANON).text      # a league's link: not for search
    assert 'data-ssr="home"' not in client.get("/trends", headers=CANON).text        # the home page only


def test_breadcrumb_structured_data_names_the_canonical_home():
    from league_lab_api.public.page import Page
    p = Page(path="/research", family="research", title="t", description="d", h1="h", body="",
             breadcrumbs=[("Home", "/home"), ("Research", "/research")])
    items = [b for b in p.structured() if b["@type"] == "BreadcrumbList"][0]["itemListElement"]
    assert items[0]["item"] == "https://isuckatfantasy.io/" and items[1]["item"].endswith("/research")
