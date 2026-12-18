"""SEO-1 publication: the IndexNow client (fake transport) and the record's diff (pure). No database, no network."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from league_lab_api.public import config, indexnow, publish

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
HOST = "isuckatfantasy.io"
U = f"https://{HOST}"


@pytest.fixture(autouse=True)
def _origin(monkeypatch):
    monkeypatch.delenv("LEAGUE_LAB_PUBLIC_ORIGIN", raising=False)
    monkeypatch.delenv("LEAGUE_LAB_INDEXNOW_KEY", raising=False)
    monkeypatch.delenv("LEAGUE_LAB_INDEXING", raising=False)


class FakePost:
    """Answers from a script of (status | Exception) per call; records every body."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[dict] = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append({"url": url, "body": json.loads(body), "headers": headers})
        a = self.answers.pop(0) if self.answers else 200
        if isinstance(a, Exception):
            raise a
        return a, f"answer {a}"


def no_sleep(_s):  # pragma: no cover - replaced per test when the delays matter
    pass


def site(status: int = 200, key_status: int = 200, key: str | None = None):
    """A fake GET of the site: the key file answers ``key`` (default the configured key), every page ``status``."""
    seen: list[str] = []

    def get(url, timeout):
        seen.append(url)
        if url.endswith(f"/{config.indexnow_key()}.txt"):
            return key_status, (config.indexnow_key() if key is None else key)
        return status, "<html>"
    get.seen = seen
    return get


# ---- IndexNow ---------------------------------------------------------------------------------------------------------

def test_off_sends_nothing():
    post = FakePost()
    r = indexnow.submit([f"{U}/a"], mode="off", post=post)
    assert post.calls == [] and r.status == "off" and r.urls == []


def test_dry_filters_but_sends_nothing():
    post = FakePost()
    r = indexnow.submit([f"{U}/a", f"{U}/a", "http://isuckatfantasy.io/b", "https://evil.example/c"], mode="dry",
                        post=post)
    assert post.calls == []
    assert r.status == "dry" and r.urls == [f"{U}/a"] and r.dropped == 2 and r.duplicates == 1 and r.batches == 1


def test_payload_shape_and_headers():
    post = FakePost(200)
    r = indexnow.submit([f"{U}/dynasty/rankings/superflex", f"{U}/prospects/2027"], mode="on", post=post, sleep=no_sleep)
    assert r.status == "ok" and r.submitted == 2
    (call,) = post.calls
    assert call["url"] == "https://api.indexnow.org/indexnow"
    assert call["headers"]["Content-Type"] == "application/json; charset=utf-8"
    b = call["body"]
    assert b["host"] == HOST and b["key"] == config.indexnow_key()
    assert b["keyLocation"] == f"{U}/{config.indexnow_key()}.txt"
    assert b["urlList"] == [f"{U}/dynasty/rankings/superflex", f"{U}/prospects/2027"]


def test_host_filter_rejects_lookalikes():
    urls = [f"{U}/ok", "https://isuckatfantasy.io.evil.com/x", "https://www.isuckatfantasy.io/x",
            "https://user:pw@isuckatfantasy.io/x", "ftp://isuckatfantasy.io/x", "", "/relative"]
    kept, dropped, dups = indexnow.clean(urls, HOST)
    assert kept == [f"{U}/ok"] and dropped == 6 and dups == 0


def test_batches_of_at_most_max_urls():
    post = FakePost(200, 202, 200)
    urls = [f"{U}/p/{i}" for i in range(25)]
    r = indexnow.submit(urls, mode="on", post=post, sleep=no_sleep, max_urls=10)
    assert [len(c["body"]["urlList"]) for c in post.calls] == [10, 10, 5]
    assert r.batches == 3 and r.submitted == 25 and r.status == "ok"
    assert indexnow.MAX_URLS == 10_000


@pytest.mark.parametrize("first", [429, 500, 503, OSError("connection reset")])
def test_retries_429_5xx_and_network_errors_with_backoff(first):
    post = FakePost(first, first, 200)
    slept: list[float] = []
    r = indexnow.submit([f"{U}/a"], mode="on", post=post, sleep=slept.append, backoff=2.0)
    assert len(post.calls) == 3 and r.status == "ok" and r.submitted == 1
    assert slept == [2.0, 4.0]
    assert [a.attempt for a in r.attempts] == [1, 2, 3]
    assert r.attempts[0].status == (None if isinstance(first, Exception) else first)


def test_gives_up_after_three_attempts():
    post = FakePost(503, 503, 503, 200)
    slept: list[float] = []
    r = indexnow.submit([f"{U}/a"], mode="on", post=post, sleep=slept.append)
    assert len(post.calls) == 3 and r.status == "failed" and r.submitted == 0 and len(slept) == 2


@pytest.mark.parametrize("status", [400, 403, 422])
def test_no_retry_on_client_errors(status):
    post = FakePost(status, 200)
    slept: list[float] = []
    r = indexnow.submit([f"{U}/a"], mode="on", post=post, sleep=slept.append)
    assert len(post.calls) == 1 and slept == [] and r.status == "failed"
    assert r.attempts[0].status == status and f"answer {status}" in r.attempts[0].excerpt


def test_partial_when_one_batch_fails():
    post = FakePost(200, 403)
    r = indexnow.submit([f"{U}/p/{i}" for i in range(4)], mode="on", post=post, sleep=no_sleep, max_urls=2)
    assert r.status == "partial" and r.submitted == 2 and not r.accepted


def test_nothing_to_send():
    post = FakePost()
    r = indexnow.submit([], mode="on", post=post)
    assert post.calls == [] and r.status == "nothing"


def test_never_raises_on_a_broken_transport():
    def boom(*_a):
        raise RuntimeError("anything")
    r = indexnow.submit([f"{U}/a"], mode="on", post=boom, sleep=no_sleep)
    assert r.status == "failed" and "RuntimeError" in r.attempts[0].excerpt


def test_canonical_host_follows_the_origin(monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_PUBLIC_ORIGIN", "https://staging.example.org")
    post = FakePost(200)
    r = indexnow.submit([f"{U}/a", "https://staging.example.org/a"], mode="on", post=post, sleep=no_sleep)
    assert r.urls == ["https://staging.example.org/a"] and post.calls[0]["body"]["host"] == "staging.example.org"


# ---- the record's diff ------------------------------------------------------------------------------------------------

def test_new_pages_are_added_and_submitted_when_eligible():
    plan = publish.diff({}, {"/a": ("h1", True), "/b": ("h2", False)}, NOW)
    assert plan.added == ["/a", "/b"] and plan.submit == ["/a"]
    assert plan.counts()["added"] == 2


def test_changed_unchanged_and_retired():
    prev = {"/a": ("h1", False), "/b": ("h2", False), "/c": ("h3", False)}
    cur = {"/a": ("h1", True), "/b": ("h2-new", True)}
    plan = publish.diff(prev, cur, NOW)
    assert plan.unchanged == ["/a"] and plan.changed == ["/b"] and plan.retired == ["/c"]
    assert plan.submit == ["/b", "/c"]


def test_a_retired_page_that_comes_back():
    plan = publish.diff({"/a": ("h1", True)}, {"/a": ("h1", True)}, NOW)
    assert plan.returned == ["/a"] and plan.added == [] and plan.submit == ["/a"]
    assert plan.counts()["added"] == 1


def test_an_already_retired_page_stays_quiet():
    plan = publish.diff({"/gone": ("h", True, True)}, {}, NOW)
    assert plan.retired == [] and plan.submit == []


def test_non_indexable_pages_are_recorded_not_submitted():
    plan = publish.diff({"/x": ("h", False, False)}, {"/x": ("h2", False), "/y": ("h", False)}, NOW)
    assert plan.changed == ["/x"] and plan.added == ["/y"] and plan.submit == []


def test_turning_noindex_is_submitted_so_engines_drop_it():
    plan = publish.diff({"/x": ("h", False, True)}, {"/x": ("h-noindex", False)}, NOW)
    assert plan.changed == ["/x"] and plan.submit == ["/x"]


def test_retiring_a_never_indexable_page_is_not_submitted():
    plan = publish.diff({"/x": ("h", False, False)}, {}, NOW)
    assert plan.retired == ["/x"] and plan.submit == []


def test_keep_holds_pages_live():
    plan = publish.diff({"/a": ("h", False), "/b": ("h", False)}, {}, NOW, keep={"/a"})
    assert plan.held == ["/a"] and plan.retired == ["/b"] and plan.submit == ["/b"]


def test_idempotent_second_run_changes_nothing():
    cur = {"/a": ("h1", True), "/b": ("h2", False), "/c": ("h3", True)}
    first = publish.diff({"/c": ("old", False), "/d": ("h4", False)}, cur, NOW)
    # the record as the first run leaves it
    after = {p: (cur[p][0], False, cur[p][1]) for p in cur} | {"/d": ("h4", True, True)}
    second = publish.diff(after, cur, NOW)
    assert first.submit == ["/a", "/c", "/d"]
    assert second.unchanged == ["/a", "/b", "/c"] and second.submit == []
    assert second.added == second.changed == second.retired == second.returned == []


# ---- the retirement guard ---------------------------------------------------------------------------------------------

def test_guard_holds_a_family_that_produced_nothing():
    prev = {f"/nfl/p{i}": ("nfl", False) for i in range(3)} | {"/dynasty/x": ("dynasty", False)}
    keep, reasons = publish.retire_guard(prev, {"/dynasty/x": "dynasty"})
    assert keep == {"/nfl/p0", "/nfl/p1", "/nfl/p2"} and "nfl" in reasons[0]


def test_guard_holds_a_mass_retirement_unless_allowed():
    prev = {f"/nfl/p{i}": ("nfl", False) for i in range(100)}
    cur = {f"/nfl/p{i}": "nfl" for i in range(40)}           # 60 of 100 would go
    keep, reasons = publish.retire_guard(prev, cur)
    assert len(keep) == 60 and reasons
    keep2, _ = publish.retire_guard(prev, cur, allow_mass_retire=True)
    assert keep2 == set()


def test_guard_lets_a_small_retirement_through():
    prev = {f"/nfl/p{i}": ("nfl", False) for i in range(10)}
    cur = {f"/nfl/p{i}": "nfl" for i in range(2)}            # 8 of 10, under MASS_RETIRE_MIN
    keep, _ = publish.retire_guard(prev, cur)
    assert keep == set()


def test_guard_keeps_pages_that_failed_to_render():
    prev = {"/a": ("research", False), "/b": ("research", False)}
    keep, reasons = publish.retire_guard(prev, {"/a": "research"}, failed={"/b"})
    assert keep == {"/b"} and any("did not render" in r for r in reasons)


# ---- run() on a fake connection: the statements, the transaction and IndexNow after it ----------------------------

class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._one = None
        self._all: list = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        db = self.db
        db.log.append(sql.split()[0] + " " + sql.split()[1])
        if sql.startswith("select path, family"):
            self._all = [(p, r["family"], r["hash"], r["retired"] is not None, r["indexable"]) for p, r in db.pages.items()]
        elif sql.startswith("select notes -> 'pending'"):
            runs = [r for r in db.runs if "pending" in r["notes"]]
            self._one = (runs[-1]["notes"]["pending"],) if runs else None
        elif sql.startswith("insert into publish.runs"):
            db.runs.append({"id": len(db.runs) + 1, "mode": params[1], "notes": {}})
            self._one = (len(db.runs),)
        elif sql.startswith("update publish.pages set last_seen"):
            for p in params[1]:
                db.pages[p]["seen"] = params[0]
        elif sql.startswith("update publish.pages set retired_at"):
            for p in params[1]:
                db.pages[p]["retired"] = params[0]
        elif sql.startswith("update publish.runs set notes = notes - 'pending'"):
            for r in db.runs:
                if r["id"] != params[0]:
                    r["notes"].pop("pending", None)
        elif sql.startswith("update publish.runs set finished_at"):
            run = db.runs[params[-1] - 1]
            run.update(status=params[5], notes=json.loads(params[6]))

    def executemany(self, sql, rows):
        db = self.db
        for r in rows:
            if sql.startswith("insert into publish.pages"):
                db.pages[r[0]] = {"family": r[1], "hash": r[2], "indexable": r[4], "retired": None, "modified": r[6]}
            elif sql.startswith("update publish.pages set family"):
                db.pages[r[-1]].update(family=r[0], hash=r[1], indexable=r[3], modified=r[4], retired=None)
            elif sql.startswith("insert into publish.indexnow_log"):
                db.log_rows.append(r)

    def fetchall(self):
        return self._all

    def fetchone(self):
        return self._one


class FakeConn:
    def __init__(self):
        self.pages: dict[str, dict] = {}
        self.runs: list[dict] = []
        self.log: list[str] = []
        self.log_rows: list = []
        self.in_tx = 0

    def cursor(self):
        return FakeCursor(self)

    def rollback(self):
        pass

    def transaction(self):
        conn = self

        class Tx:
            def __enter__(self):
                conn.in_tx += 1

            def __exit__(self, *a):
                conn.log.append("commit")
                return False
        return Tx()


def built(**pages):
    return ({p: publish.Built(path=p, family=f, hash=h, title=p, eligible=e) for p, (f, h, e) in pages.items()}, set(), [])


def test_run_records_then_submits_after_commit_and_is_idempotent():
    conn = FakeConn()
    post = FakePost(200, 200)
    pages = built(**{"/dynasty/rankings/1qb": ("dynasty", "a", True), "/dynasty/rankings/superflex": ("dynasty", "b", True),
                     "/hidden": ("dynasty", "c", False)})
    r1 = publish.run(conn, mode="on", now=NOW, post=post, sleep=no_sleep, get=site(), pages=pages)
    assert r1.counts["added"] == 3 and r1.indexnow["status"] == "ok"
    assert post.calls[0]["body"]["urlList"] == [f"{U}/dynasty/rankings/1qb", f"{U}/dynasty/rankings/superflex"]
    assert conn.log.index("commit") < len(conn.log) - 1              # pages committed before the log/run update
    assert conn.runs[0]["status"] == "ok" and "pending" not in conn.runs[0]["notes"]
    r2 = publish.run(conn, mode="on", now=NOW, post=post, sleep=no_sleep, get=site(), pages=pages)
    assert len(post.calls) == 1 and r2.counts["unchanged"] == 3 and r2.indexnow["status"] == "nothing"


def test_run_keeps_unsent_urls_pending_for_the_next_run():
    conn = FakeConn()
    pages = built(**{"/a": ("research", "a", True)})
    r1 = publish.run(conn, mode="dry", now=NOW, post=FakePost(), sleep=no_sleep, pages=pages)
    assert r1.notes["pending"] == 1 and conn.runs[0]["notes"]["pending"] == ["/a"]
    post = FakePost(403)
    r2 = publish.run(conn, mode="on", now=NOW, post=post, sleep=no_sleep, get=site(), pages=pages)   # unchanged, but carried
    assert post.calls[0]["body"]["urlList"] == [f"{U}/a"] and r2.indexnow["status"] == "failed"
    assert conn.runs[1]["notes"]["pending"] == ["/a"] and "pending" not in conn.runs[0]["notes"]
    post3 = FakePost(200)
    publish.run(conn, mode="on", now=NOW, post=post3, sleep=no_sleep, get=site(), pages=pages)
    assert len(post3.calls) == 1 and "pending" not in conn.runs[2]["notes"]
    post4 = FakePost()
    publish.run(conn, mode="on", now=NOW, post=post4, sleep=no_sleep, get=site(), pages=pages)
    assert post4.calls == []


def test_run_with_indexing_off_submits_nothing(monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_INDEXING", "off")
    conn = FakeConn()
    post = FakePost()
    r = publish.run(conn, mode="on", now=NOW, post=post, sleep=no_sleep, pages=built(**{"/a": ("x", "a", True)}))
    assert post.calls == [] and r.mode == "off" and r.counts["added"] == 1


@pytest.mark.parametrize("get", [site(key_status=404), site(key="wrong-key"), site(status=404),
                                 site(key_status=503)])
def test_run_defers_when_the_site_is_not_ready(get):
    conn = FakeConn()
    post = FakePost()
    pages = built(**{"/a": ("research", "a", True)})
    r = publish.run(conn, mode="on", now=NOW, post=post, sleep=no_sleep, get=get, pages=pages)
    assert post.calls == [] and r.indexnow["status"] == "deferred" and r.indexnow["deferred"]
    assert conn.runs[0]["notes"]["pending"] == ["/a"]                 # sent by the next run that finds the site ready
    post2 = FakePost(200)
    publish.run(conn, mode="on", now=NOW, post=post2, sleep=no_sleep, get=site(), pages=pages)
    assert post2.calls[0]["body"]["urlList"] == [f"{U}/a"]


def test_preflight_never_fetches_retired_urls():
    conn = FakeConn()
    publish.run(conn, mode="on", now=NOW, post=FakePost(200), sleep=no_sleep, get=site(),
                pages=built(**{"/a": ("research", "a", True), "/b": ("research", "b", True)}))
    get = site()
    post = FakePost(200)
    publish.run(conn, mode="on", now=NOW, post=post, sleep=no_sleep, get=get,
                pages=built(**{"/a": ("research", "a2", True)}))
    assert post.calls[0]["body"]["urlList"] == [f"{U}/a", f"{U}/b"]   # changed + retired submitted
    assert f"{U}/b" not in get.seen and f"{U}/a" in get.seen


def test_preflight_samples_a_few_urls():
    get = site()
    ok, why = indexnow.preflight(config.indexnow_key(), f"{U}/{config.indexnow_key()}.txt",
                                 [f"{U}/p/{i}" for i in range(100)], get=get)
    assert ok and why == "ok" and len(get.seen) == 4


def test_lastmods_unchanged_without_a_database(monkeypatch):
    from league_lab_api import db

    def fail(*_a, **_k):
        raise RuntimeError("no database")
    monkeypatch.setattr(db, "query", fail)
    publish.reset()
    assert publish.lastmods() == {}
    publish.reset()


# ---- the scripts import and parse ------------------------------------------------------------------------------------

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def test_publish_script_needs_a_database_url(monkeypatch, capsys):
    monkeypatch.delenv("LEAGUE_LAB_HOSTED_ADMIN_URL", raising=False)
    sys.path.insert(0, str(SCRIPTS))
    try:
        import publish_pages
    finally:
        sys.path.remove(str(SCRIPTS))
    assert publish_pages.main([]) == 2
    assert "no database URL" in capsys.readouterr().err


def test_seo_check_parses_a_page_and_a_sitemap():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import seo_check as S
    finally:
        sys.path.remove(str(SCRIPTS))
    html = ('<html><head><title>X | isuckatfantasy</title><meta name="description" content="d">'
            f'<link rel="canonical" href="{U}/x"><script type="application/ld+json">{{"@type":"Thing"}}</script>'
            '</head><body><h1>X</h1><a href="/y">y</a><a href="https://other.example/">o</a></body></html>')
    page = S.check_page(f"{U}/x", S.Resp(200, {}, html), HOST)
    assert page["problems"] == [] and page["warnings"] == [] and page["links"] == [f"{U}/y"]
    bad = S.check_page(f"{U}/x", S.Resp(200, {"x-robots-tag": "noindex"}, html.replace(f"{U}/x", f"{U}/z")), HOST)
    assert any("noindex" in p for p in bad["problems"]) and any("canonical" in p for p in bad["problems"])
    kind, locs, err = S.parse_sitemap('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                      f'<url><loc>{U}/a</loc></url></urlset>')
    assert (kind, locs, err) == ("urlset", [f"{U}/a"], "")
    assert S.parse_sitemap("<urlset")[2].startswith("XML parse error")
    assert S.spread([str(i) for i in range(10)], 3) == ["0", "4", "9"]  # round(4.5) == 4 (banker's rounding)


def test_seo_check_key_matches_the_config():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import seo_check as S
    finally:
        sys.path.remove(str(SCRIPTS))
    assert S.DEFAULT_INDEXNOW_KEY == config.DEFAULT_INDEXNOW_KEY


def test_seo_check_local_strict_on_the_app(monkeypatch, tmp_path):
    """The whole crawl in process: robots, sitemap, every page, a real 404, the key file — no hard failure. No
    database (every query answers "not ready" at once, so the families publish what their files hold)."""
    from league_lab_api import db

    dist = tmp_path / "dist"                     # the shell as a built dist: the gate runs this before the web build
    dist.mkdir()
    (dist / "index.html").write_text((SCRIPTS.parent / "web" / "index.html").read_text())
    monkeypatch.setenv("LEAGUE_LAB_WEB_DIST", str(dist))

    def not_ready(*_a, **_k):
        raise db.DataNotReady("no database in this test")
    for name in ("query", "scalar"):
        if hasattr(db, name):
            monkeypatch.setattr(db, name, not_ready)
    sys.path.insert(0, str(SCRIPTS))
    try:
        import seo_check as S
    finally:
        sys.path.remove(str(SCRIPTS))
    rep = S.run_check(S.LocalFetcher(U), U, sample=8, max_links=20, mode="local", key=config.indexnow_key())
    assert rep.robots["status"] == 200 and rep.robots["unknown_path_status"] == 404
    assert rep.robots["indexnow_key_file"] == 200
    assert rep.sitemap["urls"] > 0 and not rep.sitemap["duplicates"] and not rep.sitemap["off_host"]
    assert rep.hard == [], rep.hard
