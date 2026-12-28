"""SEO-1: the blog's and /rankings's bodies for crawlers and readers without JavaScript, as ``home.py`` does for "/".

The head (title, preview, canonical) stays the blog's and the rankings' own; this fills the shell's empty ``<div
id="app">``: the list of posts, one post's text, or this week's highest projections from the board this process already
holds (``player_share.held``: no query, no provider; nothing held = the page without a table). The web app clears
``#app`` when it mounts. A post's markdown is read as plain structure (headings, lists, quotes, tables, links) and
every piece is escaped by ``markup``: no HTML of a post's own is ever passed through.
"""

from __future__ import annotations

import re

import pandas as pd

from .. import blog, blog_store, player_share
from . import markup as M
from . import render, tools
from .page import Page

RANKED = 50
LINK = re.compile(r"!?\[([^\]\n]*)\]\(([^)\s]+)\)")
MARKS = re.compile(r"\*\*|__|`")


def _inline(text: str) -> str:
    """One run of text: links to this site and to https pages as links, a picture as its words, the marks dropped."""
    out, at = [], 0
    for m in LINK.finditer(text):
        out.append(M.esc(MARKS.sub("", text[at:m.start()])))
        words, to = MARKS.sub("", m.group(1)), m.group(2)
        if m.group(0).startswith("!"):
            out.append(M.esc(words))
        elif re.match(r"/(?![/\\])", to):
            out.append(M.link(to, words))
        elif to.startswith("https://"):
            out.append(M.ext_link(to, words))
        else:
            out.append(M.esc(words))
        at = m.end()
    out.append(M.esc(MARKS.sub("", text[at:])))
    return "".join(out)


def _block(lines: list[str]) -> str:
    first = lines[0]
    if first.startswith("#"):
        head = M.h2(MARKS.sub("", first.lstrip("#").strip()))
        return head + (_block(lines[1:]) if lines[1:] else "")
    if first.startswith("|"):
        rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines if ln.startswith("|")]
        body = [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
        return M.table([(MARKS.sub("", c), "text") for c in rows[0]], [[_inline(c) for c in r] for r in body], row_header=0)
    if re.match(r"([-*]|\d+\.) ", first):
        items: list[str] = []
        for ln in lines:
            m = re.match(r"(?:[-*]|\d+\.) (.*)", ln)
            if m:
                items.append(m.group(1))
            else:
                items[-1] += " " + ln.strip()
        return M.ul(_inline(i) for i in items)
    if re.fullmatch(r"-{3,}|\*{3,}", first.strip()):
        return _block(lines[1:]) if lines[1:] else ""
    return M.p_html(_inline(" ".join(re.sub(r"^>\s?", "", ln).strip() for ln in lines)))


def article_html(markdown: str) -> str:
    """The post's text as headings, paragraphs, lists and tables; a fenced block (a live table, code) is left out."""
    text = re.sub(r"^```.*?^```[ \t]*$", "", markdown.replace("\r\n", "\n"), flags=re.M | re.S)
    return "".join(_block(b.strip("\n").split("\n")) for b in re.split(r"\n\s*\n", text) if b.strip())


def _blog() -> Page:
    items = [M.link(f"/blog/{p['slug']}", p["title"]) + M.esc(f" — {p['date']}. {p['summary']}") for p in blog.posts()
             if not p.get("draft")]
    return Page(path="/blog", family="blog", title="", description="", h1="Blog",
                body=M.p(blog.BLOG_DESCRIPTION) + (M.ul(items) if items else ""), breadcrumbs=[("Home", "/home"), ("Blog", "/blog")])


def _post(slug: str) -> Page | None:
    post = blog.find(slug)
    if post is None:
        return None
    try:
        body = blog_store.published_body(slug) if post.get("source") == "db" else post["markdown"]
    except blog_store.Unread:
        return None
    if not body:
        return None
    url = f"{blog.ORIGIN}/blog/{post['slug']}"
    ld = {"@type": "BlogPosting", "headline": post["title"], "description": blog.short(post["summary"]),
          "datePublished": post["date"], "author": {"@type": "Person" if post["author"] != blog.APP_NAME else "Organization",
                                                    "name": post["author"]},
          "publisher": {"@type": "Organization", "name": blog.APP_NAME}, "mainEntityOfPage": url, "url": url,
          "image": blog.ORIGIN + post["image"] if post["image"] else blog.DEFAULT_IMAGE}
    by = M.p(f"{post['author']}, {post['date']}")
    return Page(path=f"/blog/{post['slug']}", family="blog", title="", description="", h1=post["title"], body=by + article_html(body),
                breadcrumbs=[("Home", "/home"), ("Blog", "/blog"), (post["title"], f"/blog/{post['slug']}")], jsonld=[ld])


def _rankings(h1: str, position: str | None, season: bool) -> Page:
    words = ("Every position ranked by projected points in PPR, Half PPR or Standard scoring, with each player's range and "
             "matchup. Open your league to see them in its own scoring.")
    body = M.p(words)
    got = None if season else player_share.held()
    if got is not None:
        df, year, week = got
        out = player_share._sitting(year, week)                                                 # noqa: SLF001
        d = df.assign(_p=pd.to_numeric(df["proj_points"], errors="coerce"))
        d = d[d["_p"].notna() & d["position"].isin(list(player_share.POSITION_WORDS)) & ~d["gsis_id"].isin(out)
              & d["gsis_id"].map(lambda g: isinstance(g, str) and bool(player_share.GSIS.fullmatch(g)))]
        if position in player_share.POSITION_WORDS:
            d = d[d["position"] == position]
        d = d.sort_values(["_p", "gsis_id"], ascending=[False, True], kind="mergesort").drop_duplicates("gsis_id").head(RANKED)
        rows = [[str(i), M.link(f"/player/{r['gsis_id']}", str(r["player_name"])), M.esc(r["position"]),
                 M.esc(r["team"]) if isinstance(r["team"], str) else "—", M.num(r["_p"], 1)]
                for i, (_, r) in enumerate(d.iterrows(), 1)]
        if rows:
            body += M.table([("Rank", "num"), ("Player", "text"), ("Pos", "text"), ("Team", "text"), ("Projected points", "num")],
                            rows, caption=f"Week {week}, {year}: our highest projections in Half PPR")
    return Page(path="/rankings", family="rankings", title="", description="", h1=h1, body=body,
                breadcrumbs=[("Home", "/home"), ("Weekly rankings", "/rankings")])


def _fill(text: str, page: Page | None) -> str:
    if page is None or render.APP_OPEN not in text:
        return text
    text = text.replace(render.APP_OPEN, '<div id="app">' + render.fragment(page) + "</div>", 1)
    if page.jsonld and "</head>" in text:
        text = text.replace("</head>", "  " + "\n  ".join(render._jsonld(d) for d in page.structured())       # noqa: SLF001
                            + "\n  </head>", 1)
    return text


def inject(text: str, path: str) -> str:
    """The shell of /blog, /blog/<slug> or a public tool (``tools``) with its body; the text as it is for any other path, or
    when it can't be read."""
    p = "/" + path.strip("/")
    try:
        return _fill(text, _blog() if p == "/blog" else _post(p.removeprefix("/blog/")) if p.startswith("/blog/") else tools.page(p))
    except Exception:  # noqa: BLE001 - the shell stands without a body: the web app shows the page
        return text


def inject_rankings(text: str, params) -> str:
    """/rankings's shell with this week's list (one position's with ``?position=``)."""
    from .. import rankings_api
    try:
        pv = rankings_api.preview(params)
        pos = str(params.get("position") or "").strip().upper()
        return _fill(text, _rankings(pv["title"].rsplit(" · ", 1)[0], pos, "view=season" in pv["url"]))
    except Exception:  # noqa: BLE001 - as above
        return text
