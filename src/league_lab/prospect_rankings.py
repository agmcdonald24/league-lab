"""DY-9 (Iteration 39) — outside rookie rankings for the next draft class, and the ISAF consensus built from them.

The input is a **snapshot**: one CSV per draft class and collection date (``config/prospect_rankings/``; the first is
Andrew's 2027 file of 2026-12-17, 127 players). Each row is one player as the sources name him, with each source's
published rank. This module reads it, rebuilds the consensus (methodology v1, below) and checks it against the
snapshot's own consensus columns, and proposes which roster athlete each row is.

**The consensus (methodology ``v1``)**, reproducing the snapshot's: for each format, each applicable source's rank is
capped at ``CAP`` (51); a player a source does not rank gets ``min(CAP, board depth + 1)``; the score is the mean over
the format's sources. Order: lowest score, then more sources ranking him, then the better Ultimate Big Board rank
(none last), then the name. A player no applicable source ranks has no consensus rank in that format. Ranks past 50
are a low-confidence watchlist. The published ranks are kept uncapped beside it; the cap is only for the mean.

**Identity**: the snapshot carries names, never ids. AGENTS.md rule 3 holds: a name is a *proposal*. ``reconcile``
matches a row to a roster athlete (ESPN athlete id) only when the normalised name, the position and the school all
agree on exactly one athlete (``auto``), or when ``LINKS`` names the athlete by ESPN id (a nickname, a school the
snapshot has wrong; each checked by hand against the roster file); anything else is ``school_differs`` / ``ambiguous`` /
``unmatched`` and waits for a hand decision in ``prospects.ranking_identity``, listed by the nightly loader. A row is never dropped: an unmatched player is still ranked,
shown without a board row.

**Not ADP.** These are projected rookie rankings published by others, not observed draft behaviour.
"""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .film import norm

METHODOLOGY = "v1"
CAP = 51
FORMATS = ("1qb", "superflex")
NFL = "nfl_draft"
ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_DIR = ROOT / "config" / "prospect_rankings"


@dataclass(frozen=True)
class Source:
    source_id: str
    name: str
    formats: tuple[str, ...]
    depth: dict[str, int]      # the board depth at collection, by format (the missing-rank penalty)
    columns: dict[str, str]    # the snapshot column, by format
    in_consensus: tuple[str, ...]


SOURCES: tuple[Source, ...] = (
    Source("draftsharks", "Draft Sharks", ("1qb", "superflex"), {"1qb": 75, "superflex": 75},
           {"1qb": "draftsharks_1qb", "superflex": "draftsharks_sf"}, ("1qb", "superflex")),
    Source("bigboard", "The Big Board", ("1qb", "superflex"), {"1qb": 48, "superflex": 48},
           {"1qb": "bigboard_1qb", "superflex": "bigboard_sf"}, ("1qb", "superflex")),
    Source("fantasytrade", "FantasyTrade Pro", ("1qb", "superflex"), {"1qb": 60, "superflex": 60},
           {"1qb": "fantasytrade_1qb", "superflex": "fantasytrade_sf"}, ("1qb", "superflex")),
    Source("freegm", "FreeGM", ("superflex",), {"superflex": 80},
           {"superflex": "freegm_sf"}, ("superflex",)),
    Source("ultimatebigboard", "Ultimate Big Board", (NFL,), {},
           {NFL: "ultimate_big_board_nfl_rank"}, ()),
)
BY_ID = {s.source_id: s for s in SOURCES}
SNAPSHOT_COLUMNS = {"1qb": ("rank_1qb", "mean_rank_1qb_capped", "source_count_1qb"),
                    "superflex": ("rank_superflex", "mean_rank_superflex_capped", "source_count_superflex")}

DISCLOSURE = ("ISAF Consensus aggregates publicly available dynasty rookie rankings from multiple providers. Individual "
              "rankings are attributed to their respective sources. Rankings are preliminary and subject to changes in "
              "draft eligibility, declarations, college performance and NFL draft capital.")


def disclosure(shown: bool) -> str:
    """The disclosure; the sentence on attributing single ranks only where at least one source's own ranks are shown."""
    return DISCLOSURE if shown else DISCLOSURE.replace("Individual rankings are attributed to their respective sources. ", "")


def consensus_sources(fmt: str) -> list[Source]:
    return [s for s in SOURCES if fmt in s.in_consensus]


# ---------------------------------------------------------------------------------------------- the snapshot

@dataclass
class Row:
    draft_year: int
    snapshot_date: date
    player_name: str
    position: str
    school: str
    ranks: dict[tuple[str, str], int]                 # (source_id, format) -> published rank, uncapped
    given: dict[str, tuple[int | None, float, int]] = field(default_factory=dict)   # the snapshot's consensus columns

    @property
    def key(self) -> str:
        return player_key(self.player_name, self.position)


_SUFFIX = re.compile(r"\s+(jr|sr|ii|iii|iv|v)$")


def name_key(name: str) -> str:
    """'Trey'Dez Green' → 'treydezgreen'; 'Mark Fletcher Jr.' → 'markfletcher'; 'C.J. Carr' → 'cjcarr'."""
    return _SUFFIX.sub("", norm(name)).replace(" ", "")


def player_key(name: str, position: str) -> str:
    """The snapshot's own player key: the normalised name and the position (stable across snapshots and schools)."""
    return f"{name_key(name)}|{position.upper()}"


def _int(v: str | None) -> int | None:
    v = (v or "").strip()
    if not v:
        return None
    n = int(float(v))
    if n < 1:
        raise ValueError(f"a rank below 1: {v!r}")
    return n


def read_snapshot(path: Path) -> list[Row]:
    """One snapshot CSV → rows. Blank is 'not ranked', never zero. Duplicate player keys are an error."""
    rows: list[Row] = []
    seen: set[str] = set()
    with path.open(newline="", encoding="utf-8") as fh:
        for d in csv.DictReader(fh):
            ranks = {}
            for s in SOURCES:
                for fmt, col in s.columns.items():
                    v = _int(d.get(col))
                    if v is not None:
                        ranks[(s.source_id, fmt)] = v
            given = {fmt: (_int(d.get(c[0])), float(d[c[1]]), int(d[c[2]])) for fmt, c in SNAPSHOT_COLUMNS.items()
                     if d.get(c[1])}
            r = Row(int(d["draft_year"]), date.fromisoformat(d["snapshot_date"]), d["player_name"].strip(),
                    d["position"].strip().upper(), d["school"].strip(), ranks, given)
            if r.key in seen:
                raise ValueError(f"{path.name}: {r.player_name} ({r.position}) appears twice")
            seen.add(r.key)
            rows.append(r)
    if not rows:
        raise ValueError(f"{path.name}: no rows")
    if len({(r.draft_year, r.snapshot_date) for r in rows}) != 1:
        raise ValueError(f"{path.name}: more than one draft year or snapshot date in one file")
    return rows


def snapshot_files(directory: Path = SNAPSHOT_DIR) -> list[Path]:
    return sorted(directory.glob("*.csv"))


# ---------------------------------------------------------------------------------------------- the manifest (DY-12)
# Every snapshot CSV has a manifest beside it (``<name>.manifest.json``): the file's checksum, when and how it was
# collected, the consensus methodology, what use of it is permitted, the validation evidence, and per provider its
# pages, terms, analyst, provenance status and permission statuses. A snapshot is immutable: the checksum must match,
# and a correction is a new file. No manifest, a missing field or a changed file: nothing from the snapshot loads.

PROVENANCE = ("unverified", "located", "spot_checked", "reconciled", "disputed")
PERMISSION = ("unknown", "requested", "granted", "restricted", "denied")
SOURCE_URL_FIELDS = ("url", "url_1qb", "url_superflex", "methodology_url", "terms_url")
SOURCE_FIELDS = ("name", *SOURCE_URL_FIELDS, "analyst", "provider_snapshot", "provenance_status", "provenance_note",
                 "provenance_checked_on", "permission_individual", "permission_consensus", "permission_note",
                 "permission_checked_on")


def manifest_path(csv_path: Path) -> Path:
    return csv_path.with_name(csv_path.stem + ".manifest.json")


def sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _when(v) -> bool:
    from datetime import datetime

    try:
        datetime.fromisoformat(str(v))
        return True
    except ValueError:
        return False


def manifest_problems(m: dict, csv_path: Path, rows: list[Row] | None = None) -> list[str]:
    """Everything a manifest lacks or gets wrong for its snapshot; [] when it may load."""
    bad: list[str] = []
    if m.get("snapshot") != csv_path.name:
        bad.append(f"snapshot is {m.get('snapshot')!r}, the file is {csv_path.name!r}")
    if not m.get("sha256"):
        bad.append("no sha256")
    elif m["sha256"] != sha256(csv_path):
        bad.append("the file's sha256 differs from the manifest's: a snapshot is immutable (a correction is a new file)")
    coll = m.get("collection") or {}
    if not _when(coll.get("collected_at")):
        bad.append("collection.collected_at is not an ISO date or timestamp")
    if not (coll.get("method") or "").strip():
        bad.append("no collection.method")
    meth = m.get("methodology") or {}
    if meth.get("consensus") != METHODOLOGY:
        bad.append(f"methodology.consensus is {meth.get('consensus')!r}, the code builds {METHODOLOGY!r}")
    if not ((m.get("permitted_usage") or {}).get("summary") or "").strip():
        bad.append("no permitted_usage.summary")
    if not m.get("validation"):
        bad.append("no validation evidence")
    srcs = m.get("sources") or {}
    for s in SOURCES:
        d = srcs.get(s.source_id)
        if d is None:
            bad.append(f"no entry for source {s.source_id}")
            continue
        for k in SOURCE_FIELDS:
            if k not in d:
                bad.append(f"{s.source_id}: no {k} (null is allowed where it is unknown, with a note)")
        if not str(d.get("url") or "").startswith("https://"):
            bad.append(f"{s.source_id}: url is not an https:// page")
        for k in SOURCE_URL_FIELDS[1:]:
            if d.get(k) is not None and not str(d[k]).startswith("https://"):
                bad.append(f"{s.source_id}: {k} is not an https:// page")
        if not d.get("methodology_url") and not (d.get("methodology_note") or "").strip():
            bad.append(f"{s.source_id}: no methodology_url or methodology_note")
        if not d.get("terms_url") and not (d.get("terms_note") or "").strip():
            bad.append(f"{s.source_id}: no terms_url or terms_note (say where you looked)")
        if d.get("provenance_status") not in PROVENANCE:
            bad.append(f"{s.source_id}: provenance_status not one of {PROVENANCE}")
        for k in ("permission_individual", "permission_consensus"):
            if d.get(k) not in PERMISSION:
                bad.append(f"{s.source_id}: {k} not one of {PERMISSION}")
        if not (d.get("permission_note") or "").strip():
            bad.append(f"{s.source_id}: no permission_note (what the terms say, or that none were found)")
        for k in ("provenance_checked_on", "permission_checked_on"):
            if d.get(k) is not None and not _when(d[k]):
                bad.append(f"{s.source_id}: {k} is not an ISO date")
    if rows:
        if m.get("draft_year") != rows[0].draft_year or str(m.get("snapshot_date")) != rows[0].snapshot_date.isoformat():
            bad.append("draft_year / snapshot_date differ from the file's")
    return bad


def read_manifest(csv_path: Path, rows: list[Row] | None = None) -> dict:
    """The snapshot's manifest, checked; ValueError naming every problem when it may not load."""
    import json

    mp = manifest_path(csv_path)
    if not mp.exists():
        raise ValueError(f"{csv_path.name}: no manifest ({mp.name}); every snapshot needs one (docs/PROSPECT_RANKINGS_TERMS.md)")
    m = json.loads(mp.read_text(encoding="utf-8"))
    bad = manifest_problems(m, csv_path, rows)
    if bad:
        raise ValueError(f"{mp.name}: " + "; ".join(bad))
    return m


# ---------------------------------------------------------------------------------------------- the consensus

@dataclass
class Consensus:
    key: str
    fmt: str
    rank: int | None           # None: no applicable source ranks him
    score: float
    source_count: int
    available: int
    best: int | None
    worst: int | None
    sd: float | None           # population standard deviation of the published ranks that exist (≥ 2 of them)


def consensus(rows: list[Row], fmt: str) -> list[Consensus]:
    srcs = consensus_sources(fmt)
    scored = []
    for r in rows:
        vals, published = [], []
        for s in srcs:
            v = r.ranks.get((s.source_id, fmt))
            if v is None:
                vals.append(min(CAP, s.depth[fmt] + 1))
            else:
                vals.append(min(v, CAP))
                published.append(v)
        ubb = r.ranks.get(("ultimatebigboard", NFL))
        scored.append((sum(vals) / len(vals), -len(published), ubb is None, ubb or 0, r.player_name, r, published))
    scored.sort(key=lambda x: x[:5])
    out, k = [], 0
    for score, _, _, _, _, r, pub in scored:
        rank = None
        if pub:
            k += 1
            rank = k
        sd = None
        if len(pub) >= 2:
            m = sum(pub) / len(pub)
            sd = round(math.sqrt(sum((x - m) ** 2 for x in pub) / len(pub)), 2)
        out.append(Consensus(r.key, fmt, rank, score, len(pub), len(srcs), min(pub) if pub else None,
                             max(pub) if pub else None, sd))
    return out


def validate(rows: list[Row], results: dict[str, list[Consensus]]) -> list[str]:
    """Where the rebuilt consensus differs from the snapshot's own columns (empty: it reproduces them)."""
    bad = []
    by = {r.key: r for r in rows}
    for fmt, cs in results.items():
        for c in cs:
            g = by[c.key].given.get(fmt)
            if g is None:
                continue
            if g[0] != c.rank or abs(g[1] - c.score) > 1e-9 or g[2] != c.source_count:
                bad.append(f"{fmt} {by[c.key].player_name}: rebuilt rank {c.rank}, score {c.score:.4f}, {c.source_count} "
                           f"sources; the snapshot says {g[0]}, {g[1]:.4f}, {g[2]}")
    return bad


# ---------------------------------------------------------------------------------------------- identity

SCHOOL_ALIASES = {
    "fau": "florida atlantic", "fiu": "florida international", "ucf": "ucf", "usc": "usc", "byu": "byu", "lsu": "lsu",
    "smu": "smu", "tcu": "tcu", "utsa": "utsa", "utep": "utep", "uconn": "uconn", "unlv": "unlv", "ole miss": "ole miss",
    "miami": "miami", "miami fl": "miami", "nc state": "nc state", "texas a m": "texas a m",
}


# Decided links: (draft year, player key) → ESPN athlete id. Never a rule about names: one player, one id, and used only
# while the roster still lists that id at the snapshot's position. A decision in prospects.ranking_identity wins.
LINKS: dict[tuple[int, str], str] = {
    (2027, "giovannilopez|QB"): "4920227",      # Gio Lopez, Wake Forest: the snapshot has his full first name
    (2027, "jambresdubar|RB"): "5383063",       # Breezy Dubar, Missouri State: the snapshot has his full first name
    (2027, "eastonmesser|WR"): "4914830",       # Florida Atlantic in 2025 and 2026; the snapshot says FIU
}


def school_key(s: str | None) -> str:
    n = norm(s)
    return SCHOOL_ALIASES.get(n, n)


@dataclass(frozen=True)
class Candidate:
    athlete_id: str
    name: str
    position: str
    school: str
    year: int | None           # the roster's class year (1 FR … 4 SR); the board seeds 2–4


@dataclass
class Match:
    key: str
    player_name: str
    position: str
    school: str
    status: str                # auto | school_differs | ambiguous | unmatched
    athlete_id: str | None
    note: str


def reconcile(rows: list[Row], candidates: list[Candidate]) -> list[Match]:
    """Each snapshot row against the season's roster: ``auto`` only when name, position and school single out one
    athlete, or ``LINKS`` names one; ``school_differs`` (one name + position, another school: a transfer or an abbreviation — proposed, not
    used) ; ``ambiguous`` (several); ``unmatched`` (none)."""
    by_name: dict[str, list[Candidate]] = {}
    for c in candidates:
        by_name.setdefault(name_key(c.name), []).append(c)
    by_id = {c.athlete_id: c for c in candidates}
    out = []
    for r in rows:
        link = by_id.get(LINKS.get((r.draft_year, r.key), ""))
        if link is not None and link.position == r.position:
            out.append(Match(r.key, r.player_name, r.position, r.school, "auto", link.athlete_id,
                             f"linked by id: {link.name}, {link.school} on the roster"))
            continue
        same = by_name.get(name_key(r.player_name), [])
        pos = [c for c in same if c.position == r.position]
        sch = [c for c in pos if school_key(c.school) == school_key(r.school)]
        if len(sch) == 1:
            c = sch[0]
            note = "" if c.year is None or c.year >= 2 else f"the roster says class year {c.year}: not on the board's seed"
            out.append(Match(r.key, r.player_name, r.position, r.school, "auto", c.athlete_id, note))
        elif len(sch) > 1 or len(pos) > 1:
            ids = ", ".join(f"{c.athlete_id} ({c.school})" for c in (sch or pos))
            out.append(Match(r.key, r.player_name, r.position, r.school, "ambiguous", None, f"several athletes: {ids}"))
        elif len(pos) == 1:
            c = pos[0]
            out.append(Match(r.key, r.player_name, r.position, r.school, "school_differs", None,
                             f"proposed {c.athlete_id}: {c.name}, {c.position}, {c.school} on the roster (a transfer?)"))
        else:
            other = ", ".join(f"{c.athlete_id} ({c.position}, {c.school})" for c in same)
            last = name_key(r.player_name.split()[-1] if len(r.player_name.split()) == 2 else r.player_name)
            near = [c for c in candidates if c.position == r.position and school_key(c.school) == school_key(r.school)
                    and last and name_key(c.name).endswith(last)]
            out.append(Match(r.key, r.player_name, r.position, r.school, "unmatched", None,
                             f"same name, other position: {other}" if other else
                             "same surname, position and school: " + ", ".join(f"{c.athlete_id} ({c.name})" for c in near)
                             if near else "not on the season's roster file"))
    return out


def report(rows: list[Row], matches: list[Match], results: dict[str, list[Consensus]]) -> str:
    """The reconciliation report in Markdown: counts, then every row that is not a clean match."""
    by_key = {(c.key, c.fmt): c for cs in results.values() for c in cs}
    counts: dict[str, int] = {}
    for m in matches:
        counts[m.status] = counts.get(m.status, 0) + 1
    r0 = rows[0]
    lines = [f"# Prospect rankings reconciliation — {r0.draft_year} class, snapshot {r0.snapshot_date}", "",
             f"{len(rows)} ranked players in the snapshot; duplicates: none (a duplicate stops the load).", "",
             "| Status | Players |", "|---|---:|"]
    lines += [f"| {k} | {counts.get(k, 0)} |" for k in ("auto", "school_differs", "ambiguous", "unmatched")]
    lines += ["", "## Not matched automatically (decide in `prospects.ranking_identity`)", "",
              "| Player | Pos | School (snapshot) | SF | 1QB | Status | Note |", "|---|---|---|---:|---:|---|---|"]
    for m in matches:
        if m.status == "auto" and not m.note:
            continue
        sf = by_key[(m.key, "superflex")].rank
        q1 = by_key[(m.key, "1qb")].rank
        lines.append(f"| {m.player_name} | {m.position} | {m.school} | {sf or '—'} | {q1 or '—'} | {m.status} | {m.note} |")
    return "\n".join(lines) + "\n"
