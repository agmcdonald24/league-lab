#!/usr/bin/env python3
"""The public layer's crawl check — SEO-1 monitoring and regression guard (docs/SEO.md § "Monitoring").

Reads the site the way a search crawler's first pass does (raw HTML, no JavaScript): robots.txt, the sitemap (XML
valid, ≤ 50,000 URLs, every <loc> on the canonical host, no duplicates), then each sitemap URL (or ``--sample N`` of
them, spread across the list): HTTP 200, exactly one <title>, a meta description, exactly one canonical equal to the
URL, no noindex (meta or X-Robots-Tag), exactly one <h1>, every JSON-LD block valid JSON; and the internal links the
pages carry (``href="/..."``), each fetched once (capped). Reports missing metadata, duplicate titles and
descriptions, broken links and non-200s as JSON and markdown.

    uv run python scripts/seo_check.py --sample 10                         # production, politely (read-only)
    cd api && uv run python ../scripts/seo_check.py --local --strict       # in process: league_lab_api.main.app
    ... --json out.json --markdown out.md --step-summary                   # files; and $GITHUB_STEP_SUMMARY

One request at a time with a small delay (``--delay``), User-Agent ``isaf-seo-check/1.0``. Exit 0, or with
``--strict`` 1 when a hard failure was found (a sitemap URL that is not 200, noindexed or without a title or a
matching canonical; a broken internal link; robots.txt blocking everything; an invalid sitemap or JSON-LD block).
Standard library only for the network mode; ``--local`` needs the API's environment.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE = "https://isuckatfantasy.io"
USER_AGENT = "isaf-seo-check/1.0 (+https://isuckatfantasy.io/robots.txt)"
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
MAX_SITEMAP_URLS = 50_000
MAX_SITEMAP_BYTES = 50 * 1024 * 1024
DEFAULT_INDEXNOW_KEY = "633a51bfc83ccb9c5cc11db702bd09f2"   # api/league_lab_api/public/config.py (stdlib-only here)
CRAWLERS = ("Googlebot", "Bingbot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "GPTBot")


# ---- fetching ---------------------------------------------------------------------------------------------------------

@dataclass
class Resp:
    status: int | None
    headers: dict[str, str]
    text: str
    error: str = ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401 - report redirects, never follow
        return None


class NetFetcher:
    def __init__(self, base: str, delay: float, timeout: float = 30.0):
        self.base, self.delay, self.timeout = base.rstrip("/"), delay, timeout
        self.opener = urllib.request.build_opener(_NoRedirect)
        self.count = 0

    def get(self, url: str) -> Resp:
        if self.count and self.delay:
            time.sleep(self.delay)
        self.count += 1
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                return Resp(r.status, {k.lower(): v for k, v in r.headers.items()},
                            r.read(MAX_SITEMAP_BYTES + 1).decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read(200_000).decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                body = ""
            return Resp(exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, body)
        except Exception as exc:  # noqa: BLE001 - a network failure is a finding
            return Resp(None, {}, "", f"{type(exc).__name__}: {exc}")


class LocalFetcher:
    """league_lab_api.main.app in process, as the canonical host (a TestClient whose base URL is the origin)."""

    def __init__(self, base: str):
        sys.path.insert(0, str(ROOT / "api"))
        os.environ.setdefault("LEAGUE_LAB_RATE_LIMIT", "off")
        from fastapi.testclient import TestClient
        from league_lab_api.main import app
        self.base = base.rstrip("/")
        self.client = TestClient(app, base_url=self.base, follow_redirects=False)
        self.count = 0

    def get(self, url: str) -> Resp:
        self.count += 1
        p = urlparse(url)
        path = (p.path or "/") + (f"?{p.query}" if p.query else "")
        try:
            r = self.client.get(path, headers={"User-Agent": USER_AGENT})
        except Exception as exc:  # noqa: BLE001
            return Resp(None, {}, "", f"{type(exc).__name__}: {exc}")
        return Resp(r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.text)


# ---- parsing ----------------------------------------------------------------------------------------------------------

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titles: list[str] = []
        self.descriptions: list[str] = []
        self.canonicals: list[str] = []
        self.robots: list[str] = []
        self.h1 = 0
        self.jsonld: list[str] = []
        self.hrefs: list[str] = []
        self._in_title = False
        self._in_ld = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title, self._buf = True, []
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "description":
                self.descriptions.append(a.get("content", "").strip())
            elif name in ("robots", "googlebot", "bingbot"):
                self.robots.append(a.get("content", "").lower())
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append(a.get("href", ""))
        elif tag == "h1":
            self.h1 += 1
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in_ld, self._buf = True, []
        elif tag == "a" and a.get("href"):
            self.hrefs.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title = False
            self.titles.append("".join(self._buf).strip())
        elif tag == "script" and self._in_ld:
            self._in_ld = False
            self.jsonld.append("".join(self._buf))

    def handle_data(self, data):
        if self._in_title or self._in_ld:
            self._buf.append(data)


def parse_sitemap(text: str) -> tuple[str, list[str], str]:
    """(kind 'urlset' | 'sitemapindex', locs, error)."""
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as exc:
        return "", [], f"XML parse error: {exc}"
    kind = root.tag.replace(SM_NS, "")
    if kind not in ("urlset", "sitemapindex"):
        return kind, [], f"unexpected root element {root.tag}"
    child = "url" if kind == "urlset" else "sitemap"
    locs = [(e.findtext(f"{SM_NS}loc") or "").strip() for e in root.findall(f"{SM_NS}{child}")]
    return kind, locs, ""


# ---- the check --------------------------------------------------------------------------------------------------------

@dataclass
class Report:
    base: str
    mode: str
    started: str
    robots: dict = field(default_factory=dict)
    sitemap: dict = field(default_factory=dict)
    pages: list[dict] = field(default_factory=list)
    links: dict = field(default_factory=dict)
    duplicates: dict = field(default_factory=dict)
    hard: list[str] = field(default_factory=list)
    warn: list[str] = field(default_factory=list)
    requests: int = 0
    seconds: float = 0.0


def spread(items: list[str], n: int | None) -> list[str]:
    if not n or n >= len(items):
        return list(items)
    if n == 1:
        return [items[0]]
    step = (len(items) - 1) / (n - 1)
    return list(dict.fromkeys(items[round(i * step)] for i in range(n)))


def check_page(url: str, r: Resp, host: str) -> dict:
    out: dict = {"url": url, "status": r.status, "problems": [], "warnings": []}
    if r.status != 200:
        out["problems"].append(f"HTTP {r.status}{' ' + r.error if r.error else ''}"
                               + (f" -> {r.headers.get('location')}" if r.headers.get("location") else ""))
        return out
    p = PageParser()
    try:
        p.feed(r.text)
    except Exception as exc:  # noqa: BLE001
        out["problems"].append(f"HTML parse error: {exc}")
        return out
    out["title"] = p.titles[0] if p.titles else None
    out["description"] = p.descriptions[0] if p.descriptions else None
    out["canonical"] = p.canonicals[0] if p.canonicals else None
    out["h1"] = p.h1
    out["jsonld"] = len(p.jsonld)
    if len(p.titles) != 1 or not (p.titles[0] if p.titles else ""):
        out["problems"].append(f"{len(p.titles)} <title> elements" if len(p.titles) != 1 else "empty <title>")
    if not p.descriptions or not p.descriptions[0]:
        out["warnings"].append("no meta description")
    elif len(p.descriptions) > 1:
        out["warnings"].append(f"{len(p.descriptions)} meta descriptions")
    if len(p.canonicals) != 1:
        out["problems"].append(f"{len(p.canonicals)} canonical links")
    elif p.canonicals[0].rstrip("/") != url.rstrip("/"):
        out["problems"].append(f"canonical {p.canonicals[0]} is not the URL")
    xr = r.headers.get("x-robots-tag", "").lower()
    if "noindex" in xr or any("noindex" in c for c in p.robots):
        out["problems"].append("noindex" + (" (X-Robots-Tag)" if "noindex" in xr else " (meta robots)"))
    if p.h1 != 1:                      # none: a screen the app draws (a warning); two or more: the page is built wrong
        out["problems" if p.h1 > 1 else "warnings"].append(f"{p.h1} <h1> elements in the raw HTML")
    for i, block in enumerate(p.jsonld):
        try:
            json.loads(block)
        except ValueError as exc:
            out["problems"].append(f"JSON-LD block {i} is not JSON: {exc}")
    links = []
    for h in p.hrefs:
        u = urljoin(url, h)
        pu = urlparse(u)
        if pu.scheme in ("http", "https") and (pu.hostname or "").lower() == host and (h.startswith("/") or h.startswith(f"https://{host}")):
            links.append(pu._replace(fragment="").geturl())
    out["links"] = sorted(set(links))
    return out


def run_check(fetch, base: str, *, sample: int | None, max_links: int, mode: str, key: str | None = None) -> Report:
    t0 = time.monotonic()
    base = base.rstrip("/")
    host = (urlparse(base).hostname or "").lower()
    rep = Report(base=base, mode=mode, started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    # robots.txt
    r = fetch.get(base + "/robots.txt")
    rob: dict = {"status": r.status}
    sitemap_urls: list[str] = []
    if r.status != 200:
        rep.hard.append(f"robots.txt answered {r.status} {r.error}".strip())
    else:
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(r.text.splitlines())
        rob["allowed_home"] = {ua: rp.can_fetch(ua, base + "/") for ua in CRAWLERS}
        sitemap_urls = [ln.split(":", 1)[1].strip() for ln in r.text.splitlines() if ln.lower().startswith("sitemap:")]
        rob["sitemaps"] = sitemap_urls
        if not rp.can_fetch("Googlebot", base + "/") or not rp.can_fetch("Bingbot", base + "/"):
            rep.hard.append("robots.txt blocks Googlebot or Bingbot from the home page")
        if not sitemap_urls:
            rep.warn.append("robots.txt names no Sitemap")
    rep.robots = rob

    # a path nothing serves must be a real 404 (a "soft 404" — the shell with 200 — wastes crawl budget and confuses
    # IndexNow's preflight); the IndexNow key file, when a key is given, must answer the key
    r = fetch.get(base + "/isaf-seo-check-no-such-page-7f3c")
    rep.robots["unknown_path_status"] = r.status
    if r.status != 404:
        rep.hard.append(f"an unknown path answered {r.status}, not 404 (soft 404)")
    if key:
        r = fetch.get(f"{base}/{key}.txt")
        rep.robots["indexnow_key_file"] = r.status
        if r.status != 200 or r.text.strip() != key:
            rep.hard.append(f"IndexNow key file /{key}.txt answered {r.status}" + (" without the key" if r.status == 200 else ""))

    # sitemap(s)
    sm: dict = {"files": []}
    todo = list(sitemap_urls) or [base + "/sitemap.xml"]
    locs: list[str] = []
    seen_maps: set[str] = set()
    while todo and len(seen_maps) < 50:
        su = todo.pop(0)
        if su in seen_maps:
            continue
        seen_maps.add(su)
        r = fetch.get(su)
        f = {"url": su, "status": r.status, "bytes": len(r.text.encode("utf-8"))}
        if r.status != 200:
            rep.hard.append(f"sitemap {su} answered {r.status} {r.error}".strip())
            sm["files"].append(f)
            continue
        kind, got, err = parse_sitemap(r.text)
        f.update(kind=kind, urls=len(got))
        if err:
            rep.hard.append(f"sitemap {su}: {err}")
        elif kind == "sitemapindex":
            todo.extend(got)
        else:
            if len(got) > MAX_SITEMAP_URLS:
                rep.hard.append(f"sitemap {su} lists {len(got)} URLs (> {MAX_SITEMAP_URLS})")
            if f["bytes"] > MAX_SITEMAP_BYTES:
                rep.hard.append(f"sitemap {su} is {f['bytes']} bytes (> 50 MB)")
            locs.extend(got)
        sm["files"].append(f)
    dup = [u for u, n in Counter(locs).items() if n > 1]
    off = [u for u in locs if (urlparse(u).hostname or "").lower() != host or urlparse(u).scheme != "https"]
    sm.update(urls=len(locs), unique=len(set(locs)), duplicates=dup[:20], off_host=off[:20])
    if dup:
        rep.hard.append(f"sitemap lists {len(dup)} URL(s) more than once")
    if off:
        rep.hard.append(f"sitemap lists {len(off)} URL(s) not on https://{host}")
    if not locs:
        rep.hard.append("sitemap lists no URL")
    rep.sitemap = sm

    # pages
    targets = spread(list(dict.fromkeys(u for u in locs if u not in off)), sample)
    all_links: dict[str, set[str]] = defaultdict(set)
    for u in targets:
        pg = check_page(u, fetch.get(u), host)
        for link in pg.pop("links", []):
            all_links[link].add(u)
        rep.pages.append(pg)
        for prob in pg["problems"]:
            rep.hard.append(f"{u}: {prob}")
        for w in pg["warnings"]:
            rep.warn.append(f"{u}: {w}")
    for key in ("title", "description"):
        c = Counter(p.get(key) for p in rep.pages if p.get(key))
        d = {v: [p["url"] for p in rep.pages if p.get(key) == v] for v, n in c.items() if n > 1}
        rep.duplicates[key] = d
        for v, urls in d.items():
            rep.warn.append(f"duplicate {key} on {len(urls)} pages: {v[:80]!r}")

    # internal links (those not already fetched as sitemap pages)
    fetched = {p["url"]: p["status"] for p in rep.pages}
    to_check = [link for link in sorted(all_links) if link not in fetched][:max_links]
    broken, redirects = [], []
    for link in to_check:
        lr = fetch.get(link)
        if lr.status is None or lr.status >= 400:
            broken.append({"url": link, "status": lr.status, "from": sorted(all_links[link])[:3]})
        elif 300 <= lr.status < 400:
            redirects.append({"url": link, "status": lr.status, "to": lr.headers.get("location")})
    for link, st in fetched.items():
        if link in all_links and (st is None or st >= 400):
            broken.append({"url": link, "status": st, "from": sorted(all_links[link])[:3]})
    rep.links = {"found": len(all_links), "checked": len(to_check), "capped": max(0, len(all_links) - len(fetched) - len(to_check)),
                 "broken": broken, "redirects": redirects[:50]}
    for b in broken:
        rep.hard.append(f"broken internal link {b['url']} (HTTP {b['status']}) from {b['from'][0] if b['from'] else '?'}")
    for rd in redirects[:20]:
        rep.warn.append(f"internal link {rd['url']} redirects ({rd['status']}) to {rd['to']}")
    rep.requests = fetch.count
    rep.seconds = round(time.monotonic() - t0, 1)
    return rep


def markdown(rep: Report) -> str:
    ok = sum(1 for p in rep.pages if not p["problems"])
    sm = rep.sitemap
    lines = [f"### SEO check: {rep.base} ({rep.mode})", "",
             f"{rep.started} - {rep.requests} requests in {rep.seconds} s. "
             f"**{len(rep.hard)} hard failure(s), {len(rep.warn)} warning(s).**", "",
             f"- unknown path: HTTP {rep.robots.get('unknown_path_status')} (want 404); IndexNow key file: HTTP "
             f"{rep.robots.get('indexnow_key_file', 'not checked')}",
             f"- robots.txt: HTTP {rep.robots.get('status')}; sitemaps named: {len(rep.robots.get('sitemaps', []))}; "
             f"home allowed: " + ", ".join(f"{k} {'yes' if v else 'NO'}" for k, v in rep.robots.get("allowed_home", {}).items()),
             f"- sitemap: {sm.get('urls', 0)} URLs ({sm.get('unique', 0)} unique) in {len(sm.get('files', []))} file(s)",
             f"- pages checked: {len(rep.pages)}, clean: {ok}",
             f"- internal links: {rep.links.get('found', 0)} found, {rep.links.get('checked', 0)} fetched, "
             f"{len(rep.links.get('broken', []))} broken, {rep.links.get('capped', 0)} not fetched (cap)", ""]
    if rep.pages:
        lines += ["| URL | status | title | desc | canonical | h1 | JSON-LD | problems |", "|---|---:|---|---|---|---:|---:|---|"]
        for p in rep.pages:
            path = urlparse(p["url"]).path or "/"
            lines.append(f"| `{path}` | {p['status']} | {'yes' if p.get('title') else 'no'} | "
                         f"{'yes' if p.get('description') else 'no'} | "
                         f"{'ok' if p.get('canonical') and p['canonical'].rstrip('/') == p['url'].rstrip('/') else (p.get('canonical') or 'none')} | "
                         f"{p.get('h1', '')} | {p.get('jsonld', '')} | {'; '.join(p['problems'] + p['warnings'])[:160]} |")
        lines.append("")
    if rep.hard:
        lines += ["**Hard failures**", ""] + [f"- {h}" for h in rep.hard[:60]] + [""]
    if rep.warn:
        lines += ["<details><summary>Warnings</summary>", ""] + [f"- {w}" for w in rep.warn[:100]] + ["", "</details>", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default=DEFAULT_BASE, help=f"the site's origin (default {DEFAULT_BASE})")
    ap.add_argument("--local", action="store_true", help="check league_lab_api.main.app in process (as the base's host)")
    ap.add_argument("--sample", type=int, default=None, help="check N sitemap URLs spread across the list (default all)")
    ap.add_argument("--max-links", type=int, default=150, help="internal links fetched at most (default 150)")
    ap.add_argument("--delay", type=float, default=0.5, help="seconds between requests (network mode; default 0.5)")
    ap.add_argument("--json", type=Path, default=None, help="write the JSON report here")
    ap.add_argument("--markdown", type=Path, default=None, help="write the markdown report here")
    ap.add_argument("--step-summary", action="store_true", help="append the markdown to $GITHUB_STEP_SUMMARY")
    ap.add_argument("--strict", action="store_true", help="exit 1 on a hard failure")
    ap.add_argument("--indexnow-key", default=os.environ.get("LEAGUE_LAB_INDEXNOW_KEY") or DEFAULT_INDEXNOW_KEY,
                    help="check /<key>.txt answers the key ('' to skip; default the committed key)")
    a = ap.parse_args(argv)
    fetch = LocalFetcher(a.base) if a.local else NetFetcher(a.base, a.delay)
    rep = run_check(fetch, a.base, sample=a.sample, max_links=a.max_links, mode="local" if a.local else "network",
                    key=a.indexnow_key or None)
    md = markdown(rep)
    print(md)
    if a.json:
        a.json.write_text(json.dumps(rep.__dict__, indent=2, default=str) + "\n", encoding="utf-8")
    if a.markdown:
        a.markdown.write_text(md + "\n", encoding="utf-8")
    if a.step_summary and os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md + "\n")
    return 1 if a.strict and rep.hard else 0


if __name__ == "__main__":
    sys.exit(main())
