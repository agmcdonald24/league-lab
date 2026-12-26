"""SEO-1: escaped HTML builders for the public pages. A family writes HTML only through these: every value passes
``esc`` (text) or ``attr`` (attribute), so a player name like ``O'Neil <b>`` can never become markup.

The classes are the ``.ssr`` stylesheet's (``render.STYLE``): semantic tables with real ``<th scope>``, ``<caption>``,
a breadcrumb ``<nav>``, the source line. A missing number is shown as "—" with a title saying it is not available,
never as 0 (AGENTS.md rule 5).
"""

from __future__ import annotations

import html
import math
import re
import unicodedata
from collections.abc import Iterable, Sequence
from typing import Any

DASH = '<span class="na" title="not available">—</span>'


def esc(v: Any) -> str:
    return html.escape("" if v is None else str(v), quote=False)


def attr(v: Any) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def slug(text: str) -> str:
    """"Ja'Marr Chase Jr." → "jamarr-chase-jr" (ASCII, lowercase, hyphens)."""
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    s = re.sub(r"['’`.]", "", s.lower())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def num(v: Any, digits: int = 0, *, pct: bool = False, sign: bool = False) -> str:
    """A number for a cell, or the dash. ``pct``: a share 0..1 shown as a percentage."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return DASH
    if math.isnan(f) or math.isinf(f):
        return DASH
    if pct:
        f *= 100
    s = f"{f:+,.{digits}f}" if sign else f"{f:,.{digits}f}"
    return esc(s + ("%" if pct else ""))


def link(path: str, text: str, *, rel: str | None = None) -> str:
    r = f' rel="{attr(rel)}"' if rel else ""
    return f'<a href="{attr(path)}"{r}>{esc(text)}</a>'


def ext_link(url: str, text: str) -> str:
    return f'<a href="{attr(url)}" rel="noopener nofollow">{esc(text)}</a>'


def p(text: str) -> str:
    return f"<p>{esc(text)}</p>"


def p_html(inner: str) -> str:
    """A paragraph from already-escaped pieces (``esc`` / ``link`` output)."""
    return f"<p>{inner}</p>"


def h2(text: str, id_: str | None = None) -> str:
    i = f' id="{attr(id_)}"' if id_ else ""
    return f"<h2{i}>{esc(text)}</h2>"


def ul(items: Iterable[str]) -> str:
    """A list of already-escaped items (``link`` / ``esc`` output)."""
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def dl(pairs: Sequence[tuple[str, str]]) -> str:
    """Facts: (label text, already-escaped value)."""
    return '<dl class="facts">' + "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in pairs) + "</dl>"


def table(columns: Sequence[tuple[str, str]], rows: Iterable[Sequence[str]], *, caption: str | None = None,
          row_header: int | None = 1) -> str:
    """A semantic table. ``columns``: (heading text, "num" | "text"); ``rows``: already-escaped cells.
    ``row_header``: the index of the cell that names the row (``<th scope="row">``), usually the player; its column stays
    in view (``tbody th``, ``thead .rh``) while the rest scrolls sideways on a phone. The scroller is a named region the keyboard reaches."""
    head = "".join(f'<th scope="col" class="{attr(k)}{" rh" if i == row_header else ""}">{esc(h)}</th>'
                   for i, (h, k) in enumerate(columns))
    body = []
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            k = columns[i][1] if i < len(columns) else "text"
            tag = "th" if row_header is not None and i == row_header else "td"
            scope = ' scope="row"' if tag == "th" else ""
            cells.append(f'<{tag}{scope} class="{attr(k)}">{c}</{tag}>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    cap = f"<caption><span>{esc(caption)}</span></caption>" if caption else ""
    region = f'role="region" aria-label="{attr(caption or "Table")}" tabindex="0"'
    return f'<div class="tw" {region}><table>{cap}<thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def breadcrumbs(crumbs: Sequence[tuple[str, str]]) -> str:
    if len(crumbs) < 2:
        return ""
    items = [link(path, name) for name, path in crumbs[:-1]] + [f'<span aria-current="page">{esc(crumbs[-1][0])}</span>']
    return '<nav class="crumbs" aria-label="Breadcrumb"><ol>' + "".join(f"<li>{i}</li>" for i in items) + "</ol></nav>"


def source_line(name: str, url: str | None, *, licence: str | None = None, date: str | None = None,
                note: str | None = None) -> str:
    """"Source: <name> (<licence>), data as of <date>. <note>" — on every page with someone else's numbers."""
    who = ext_link(url, name) if url else esc(name)
    bits = [f"Source: {who}"]
    if licence:
        bits.append(f" ({esc(licence)})")
    if date:
        bits.append(f", data as of <time datetime=\"{attr(date)}\">{esc(date)}</time>")
    bits.append(".")
    if note:
        bits.append(" " + esc(note))
    return '<p class="src">' + "".join(bits) + "</p>"


def section(title: str, inner: str, id_: str | None = None) -> str:
    return f"<section>{h2(title, id_)}{inner}</section>"
