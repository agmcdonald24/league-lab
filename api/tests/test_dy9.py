"""DY-9 (Iteration 39): the outside rookie rankings and the ISAF consensus on ``GET /api/prospects``, through test_dy7's
stand-in for ``db.query`` fed by the real snapshot (config/prospect_rankings/2027_2026-12-17.csv, rebuilt by
``league_lab.prospect_rankings``) and the real seed rows of the ranked players (fixtures/ff/prospects_board_ranked.csv).
The board and its ranks are unchanged; a provider's own ranks appear only once its terms are checked (public_ok);
ranked players without a board row are kept; a hidden prospect stays hidden; a missing table leaves the board."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime

import pandas as pd
import psycopg
import pytest
from league_lab import prospect_rankings as PRK

from league_lab_api import db
from league_lab_api import prospects as PR
from league_lab_api.settings import ROOT

from .test_dy7 import FF, INTS, FakeDB, _rows

SNAP = PRK.read_snapshot(PRK.snapshot_files()[0])
SNAP_DATE = SNAP[0].snapshot_date


def _ranked_rows() -> list[dict]:
    out = []
    with (FF / "prospects_board_ranked.csv").open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d: dict = {}
            for k, v in r.items():
                if v == "":
                    d[k] = None
                elif k in INTS:
                    d[k] = int(v)
                elif k in ("points", "ppg"):
                    d[k] = float(v)
                elif k == "hidden":
                    d[k] = v == "True"
                elif k in ("seeded_at", "updated_at"):
                    d[k] = datetime.fromisoformat(v.replace("+00", "+00:00")).astimezone(UTC)
                else:
                    d[k] = v
            out.append(d)
    return out


class RankedDB(FakeDB):
    """The board with the ranked players' rows, and the ranking tables as the load writes them."""

    def __init__(self, public: frozenset[str] = frozenset(), hide: str | None = None, fail: bool = False,
                 consensus_public: bool | None = None):
        rows = _rows() + _ranked_rows()
        rows.sort(key=lambda r: r["seed_rank"])
        if hide:
            for r in rows:
                if r["name"] == hide:
                    r["hidden"] = True
        super().__init__(rows=rows, film=[])
        self.public = public
        self.rk_fail = fail
        self.consensus_public = consensus_public     # DY-12: None = no switch row for the class
        cands = [PRK.Candidate(r["athlete_id"], r["name"], r["position"], r["school"], r["year"]) for r in rows]
        self.matches = PRK.reconcile(SNAP, cands)
        self.results = {f: PRK.consensus(SNAP, f) for f in PRK.FORMATS}

    def query(self, sql, params=(), *, ttl=None):
        if sql in (PR.RK_PUBLICATION_SQL, PR.RK_CONSENSUS_SQL, PR.RK_SOURCES_SQL, PR.RK_SOURCE_RANKS_SQL,
                   PR.RK_IDENTITY_SQL, PR.RK_HIDDEN_SQL):
            self.calls.append(sql)
            if self.rk_fail:
                raise psycopg.errors.UndefinedTable('relation "prospects.consensus_rankings" does not exist')
        if sql == PR.RK_PUBLICATION_SQL:
            if self.consensus_public is None:
                return pd.DataFrame(columns=["consensus_public"])
            return pd.DataFrame({"consensus_public": [self.consensus_public]})
        if sql == PR.RK_CONSENSUS_SQL:
            return pd.DataFrame([{"player_key": c.key, "ranking_format": c.fmt, "consensus_rank": c.rank,
                                  "consensus_score": round(c.score, 4), "source_count": c.source_count,
                                  "available_source_count": c.available, "best_source_rank": c.best,
                                  "worst_source_rank": c.worst, "rank_standard_deviation": c.sd,
                                  "snapshot_date": SNAP_DATE} for cs in self.results.values() for c in cs])
        if sql == PR.RK_SOURCES_SQL:
            return pd.DataFrame([{"source_id": s.source_id, "source_name": s.name, "source_url": None,
                                  "ranking_type": "x", "formats": list(s.formats), "public_ok": s.source_id in self.public,
                                  "is_active": True} for s in PRK.SOURCES])
        if sql == PR.RK_SOURCE_RANKS_SQL:
            return pd.DataFrame([{"player_key": r.key, "source_id": sid, "ranking_format": fmt, "overall_rank": v}
                                 for r in SNAP for (sid, fmt), v in r.ranks.items()])
        if sql == PR.RK_IDENTITY_SQL:
            return pd.DataFrame([{"player_key": m.key, "player_name": m.player_name, "position": m.position,
                                  "school": m.school, "athlete_id": m.athlete_id, "status": m.status} for m in self.matches])
        if sql == PR.RK_HIDDEN_SQL:
            return pd.DataFrame({"athlete_id": [r["athlete_id"] for r in self.rows if r["hidden"]]})
        return super().query(sql, params, ttl=ttl)


def _use(monkeypatch, f: FakeDB) -> FakeDB:
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    return f


@pytest.fixture(autouse=True)
def _clear():
    PR.clear()
    yield
    PR.clear()


def _get(client):
    r = client.get("/api/prospects")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_consensus_on_the_board(client, monkeypatch):
    _use(monkeypatch, RankedDB())
    d = _get(client)
    rk = d["rankings"]
    assert rk["available"] is True and rk["snapshot_date"] == "2026-12-17" and rk["methodology"] == "v1"
    assert rk["players"] == 127 and rk["ranked"] == {"1qb": 99, "superflex": 118}
    by = {r["name"]: r for r in d["rows"]}
    js = by["Jeremiah Smith"]
    assert js["on_board"] is True and js["id"] == js["athlete_id"]
    assert js["rk"]["superflex"]["rank"] == 1 and js["rk"]["1qb"]["rank"] == 1 and js["rk"]["superflex"]["n"] == 4
    dm = by["Drew Mestemaker"]
    assert dm["rk"]["superflex"]["rank"] == 3 and dm["rk"]["1qb"]["rank"] == 14
    mt = by["John Mateer"]
    assert mt["rk"]["1qb"]["rank"] is None and mt["rk"]["1qb"]["n"] == 0 and mt["rk"]["superflex"]["rank"] == 43
    # the board is unchanged: our order, the seed, the production
    assert [x["our_rank"] for x in d["rows"][:5]] == [1, 2, 3, 3, 5]
    assert by["Ahmad Hardy"]["points"] == 8.3 and by["Ahmad Hardy"]["on_board"] is True


def test_every_top_50_in_each_format(client, monkeypatch):
    _use(monkeypatch, RankedDB())
    rows = _get(client)["rows"]
    for fmt in ("1qb", "superflex"):
        want = {PRK.name_key(r.player_name): int(r.given[fmt][0]) for r in SNAP if r.given[fmt][0] and r.given[fmt][0] <= 50}
        got = {PRK.name_key(x["name"]): x["rk"][fmt]["rank"] for x in rows if x["rk"] and (x["rk"][fmt] or {}).get("rank") and x["rk"][fmt]["rank"] <= 50}
        assert got == want and len(got) == 50, fmt


def test_no_provider_is_shown_until_its_terms_are_checked(client, monkeypatch):
    _use(monkeypatch, RankedDB())
    d = _get(client)
    assert all(s["shown"] is False for s in d["rankings"]["sources"])
    names = [s["name"] for s in d["rankings"]["sources"]]
    assert names == ["Draft Sharks", "The Big Board", "FantasyTrade Pro", "FreeGM", "Ultimate Big Board"]
    for x in d["rows"]:
        if x["rk"]:
            assert x["rk"]["src"] == {} and x["rk"]["nfl"] is None
            assert "best" not in (x["rk"]["superflex"] or {}) and "sd" not in (x["rk"]["1qb"] or {})


def test_a_checked_provider_is_shown_and_only_it(client, monkeypatch):
    _use(monkeypatch, RankedDB(public=frozenset({"draftsharks", "ultimatebigboard"})))
    d = _get(client)
    js = next(x for x in d["rows"] if x["name"] == "Jeremiah Smith")
    assert js["rk"]["src"] == {"draftsharks": {"1qb": 1, "superflex": 1}} and js["rk"]["nfl"] == 1
    cw = next(x for x in d["rows"] if x["name"] == "Ryan Coleman-Williams")
    assert cw["rk"]["src"]["draftsharks"] == {"1qb": 18, "superflex": 22} and cw["rk"]["nfl"] == 43
    assert "best" not in js["rk"]["superflex"]                              # the spread waits for every source


def test_every_provider_shown_gives_the_spread(client, monkeypatch):
    _use(monkeypatch, RankedDB(public=frozenset(s.source_id for s in PRK.SOURCES)))
    d = _get(client)
    cc = next(x for x in d["rows"] if x["name"] == "Cam Coleman")
    sf = cc["rk"]["superflex"]
    assert (sf["best"], sf["worst"]) == (6, 18) and sf["sd"] is not None    # 6, 11, 6, 18 published
    assert cc["rk"]["src"]["freegm"] == {"superflex": 18} and "1qb" not in cc["rk"]["src"]["freegm"]  # never a 1QB FreeGM


def test_ranked_players_without_a_board_row_are_kept(client, monkeypatch):
    _use(monkeypatch, RankedDB())
    d = _get(client)
    off = [x for x in d["rows"] if not x["on_board"]]
    assert d["rankings"]["off_board"] == len(off) == 4                       # Lopez is linked by id (PRK.LINKS)
    names = {x["name"] for x in off}
    assert names == {"Brendan Sorsby", "Easton Messer", "Jambres Dubar", "Kalieb Osborne"}
    lopez = next(x for x in d["rows"] if x["name"] == "Gio Lopez")             # the snapshot's "Giovanni Lopez"
    assert lopez["on_board"] and lopez["rk"]["superflex"]["rank"] == 67
    sorsby = next(x for x in off if x["name"] == "Brendan Sorsby")
    assert sorsby["id"].startswith("rk:") and sorsby["athlete_id"] is None and sorsby["rk"]["superflex"]["rank"] == 55
    assert sorsby["points"] is None and sorsby["our_rank"] is None and sorsby["ranked"] is False
    assert len({x["id"] for x in d["rows"]}) == len(d["rows"])                # every row has its own id
    assert sum(1 for x in d["rows"] if x["rk"]) == 127                         # every ranked player accounted for


def test_a_hidden_prospect_stays_hidden(client, monkeypatch):
    _use(monkeypatch, RankedDB(hide="Charlie Becker"))
    d = _get(client)
    assert not any(x["name"] == "Charlie Becker" for x in d["rows"])
    assert sum(1 for x in d["rows"] if x["rk"]) == 126


def test_no_rankings_tables_leave_the_board(client, monkeypatch):
    _use(monkeypatch, RankedDB(fail=True))
    d = _get(client)
    assert d["available"] is True and d["rankings"]["available"] is False
    assert all(x["rk"] is None and x["on_board"] for x in d["rows"])


# ---- DY-12: the consensus has its own public switch, independent of each provider's

def test_the_consensus_switched_off_shows_nothing_ranked(client, monkeypatch):
    every = frozenset(s.source_id for s in PRK.SOURCES)
    f = _use(monkeypatch, RankedDB(public=every, consensus_public=False))   # even with every provider public
    d = _get(client)
    assert d["available"] is True
    assert d["rankings"] == {"available": False, "reason": "not_public",
                             "words": "The ISAF consensus for this class is not published."}
    assert all(x["rk"] is None and x["on_board"] for x in d["rows"])        # no consensus, no provider rank, no spread
    assert not any(x["id"].startswith("rk:") for x in d["rows"])            # and no off-board ranked rows
    rk_sql = {PR.RK_CONSENSUS_SQL, PR.RK_SOURCES_SQL, PR.RK_SOURCE_RANKS_SQL, PR.RK_IDENTITY_SQL, PR.RK_HIDDEN_SQL}
    assert PR.RK_PUBLICATION_SQL in f.calls and not rk_sql & set(f.calls)    # nothing else of the rankings was read


def test_the_consensus_switched_on_is_as_before(client, monkeypatch):
    _use(monkeypatch, RankedDB(consensus_public=True))
    on = _get(client)
    PR.clear()
    _use(monkeypatch, RankedDB())                                            # no row: public, as before the switch
    before = _get(client)
    on.pop("on_demand", None)
    before.pop("on_demand", None)                                            # the timing differs, nothing else
    assert before == on
    assert on["rankings"]["available"] is True and all(s["shown"] is False for s in on["rankings"]["sources"])


def test_the_consensus_switch_does_not_publish_a_provider(client, monkeypatch):
    _use(monkeypatch, RankedDB(consensus_public=True))
    d = _get(client)
    assert all(x["rk"]["src"] == {} and x["rk"]["nfl"] is None for x in d["rows"] if x["rk"])


def test_the_switch_also_takes_the_public_format_pages_down(client, monkeypatch):
    from league_lab_api.public import prospect_pages as X

    monkeypatch.setenv("LEAGUE_LAB_PUBLIC_THIRD_PARTY", "index")
    _use(monkeypatch, RankedDB())
    on = X.format_counts(2027)
    assert on["1qb"] >= 50 and on["sf"] >= 50
    PR.clear()
    _use(monkeypatch, RankedDB(consensus_public=False))
    assert X.format_counts(2027) == {"1qb": 0, "sf": 0}                      # no 1QB / Superflex ranking pages
    assert "Superflex rank</th>" not in X.resolve("/prospects/2027", {}).body


def test_an_unreadable_switch_hides_the_rankings(client, monkeypatch):
    _use(monkeypatch, RankedDB(fail=True, consensus_public=True))
    d = _get(client)
    assert d["rankings"]["available"] is False and all(x["rk"] is None for x in d["rows"])


def test_record_e2e_answer(client, monkeypatch):
    """The answer web/e2e replays for the rankings on the Prospects screen (web/fixtures/prospects_ranked.json): two
    providers checked, the rest not."""
    _use(monkeypatch, RankedDB(public=frozenset({"draftsharks", "ultimatebigboard"})))
    d = _get(client)
    f = ROOT / "web" / "fixtures" / "prospects_ranked.json"
    f.write_text(json.dumps(d, separators=(",", ":")) + "\n")
    assert d["rankings"]["available"]
