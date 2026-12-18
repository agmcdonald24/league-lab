#!/usr/bin/env python3
"""Publish the public pages: record what changed and tell IndexNow — SEO-1 (docs/SEO.md § "Publication and IndexNow").

Renders every public page the API's families publish (api/league_lab_api/public/registry.py), compares each page's
content hash with the record in schema ``publish`` (scripts/hosted_publish.sql) and writes the difference — new,
changed, retired — in one transaction; then sends the added, changed and retired URLs to IndexNow (Bing, Yandex,
Naver, Seznam, ...; not Google, which reads the sitemap). The sitemap's ``lastmod`` is the record's ``last_modified``.

The writer is the database owner (the one writer rule, AGENTS.md rule 2): the nightly runs this after the hosted sync
with LEAGUE_LAB_HOSTED_ADMIN_URL. The families read their data through the API's own loaders, so this script points
the API's read connection (LEAGUE_LAB_APP_DB_URL) at the same database.

Run from the API's environment (its dependencies, not the pipeline's):

    cd api && uv run python ../scripts/publish_pages.py --apply-sql                 # mode from LEAGUE_LAB_INDEXNOW (dry)
    cd api && uv run python ../scripts/publish_pages.py --mode on                    # really submit
    cd api && uv run python ../scripts/publish_pages.py --mode on --resubmit-all     # every eligible URL once (a new key)

Exit codes: 0 the record was written (whatever IndexNow answered) · 1 a database or DDL failure · 2 no database URL.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))


def step_summary(res, sql_applied: bool) -> str:
    c, ix = res.counts, res.indexnow
    lines = ["### Public pages (SEO-1)", "",
             f"Run `{res.run_id}` - {res.pages_seen} pages seen in {res.seconds:.1f} s"
             + (" (scripts/hosted_publish.sql applied)" if sql_applied else ""), "",
             "| added | changed | retired | unchanged | held |", "|---:|---:|---:|---:|---:|",
             f"| {c.get('added', 0)} | {c.get('changed', 0)} | {c.get('retired', 0)} | {c.get('unchanged', 0)} "
             f"| {c.get('held', 0)} |", "",
             f"IndexNow (`{res.mode}`): **{ix.get('status')}** - {ix.get('submitted', 0)} of {ix.get('urls', 0)} URLs "
             f"accepted in {ix.get('batches', 0)} batch(es); {ix.get('dropped', 0)} dropped (not the canonical host); "
             f"{res.notes.get('pending', 0)} pending for the next run."
             + (f" Deferred: {ix['deferred']}." if ix.get("deferred") else "")]
    for a in ix.get("attempts", [])[:10]:
        lines.append(f"- batch {a['batch']} attempt {a['attempt']}: HTTP {a['status']} ({a['url_count']} URLs) "
                     f"{(a['excerpt'] or '')[:120]}")
    for n in res.notes.get("guard", []):
        lines.append(f"- guard: {n}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db-url", default=os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL"),
                    help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL)")
    ap.add_argument("--mode", choices=("off", "dry", "on"),
                    default=(os.environ.get("LEAGUE_LAB_INDEXNOW") or "dry").strip().lower(),
                    help="IndexNow: off, dry (log only) or on (default: LEAGUE_LAB_INDEXNOW, else dry)")
    ap.add_argument("--apply-sql", action="store_true", help="run scripts/hosted_publish.sql first (idempotent)")
    ap.add_argument("--allow-mass-retire", action="store_true",
                    help="let a family lose more than half its pages in one run (normally held live)")
    ap.add_argument("--resubmit-all", action="store_true", help="also submit every eligible live URL")
    ap.add_argument("--no-preflight", action="store_true",
                    help="submit without first checking that the key file and the pages answer on the live site")
    a = ap.parse_args(argv)
    if a.mode not in ("off", "dry", "on"):
        a.mode = "dry"
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if not a.db_url:
        print("publish: no database URL (--db-url or LEAGUE_LAB_HOSTED_ADMIN_URL); nothing done", file=sys.stderr)
        return 2
    # the families' loaders read through the API's pool (settings.app_dsn): the same database
    os.environ["LEAGUE_LAB_APP_DB_URL"] = a.db_url
    os.environ["LEAGUE_LAB_INDEXNOW"] = a.mode

    import psycopg
    from league_lab_api.public import publish

    try:
        with psycopg.connect(a.db_url, connect_timeout=15, application_name="league-lab-publish-pages") as conn:
            if a.apply_sql:
                conn.execute((ROOT / "scripts" / "hosted_publish.sql").read_text())
                conn.commit()
            res = publish.run(conn, mode=a.mode, allow_mass_retire=a.allow_mass_retire, resubmit_all=a.resubmit_all,
                              preflight=not a.no_preflight)
    except psycopg.Error as exc:
        print(f"publish: database error: {type(exc).__name__}: {exc}".splitlines()[0], file=sys.stderr)
        return 1
    print(res.summary())
    for n in res.notes.get("guard", []):
        print(f"  guard: {n}")
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        try:
            with open(out, "a", encoding="utf-8") as fh:
                fh.write(step_summary(res, a.apply_sql))
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
