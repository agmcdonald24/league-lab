"""DY-9 (Iteration 39): outside rookie rankings — the snapshot reader, the consensus (methodology v1) against the snapshot's
own columns, the identity proposals, and the load against a real Postgres when ``LEAGUE_LAB_FILM_TEST_DSN`` names a
scratch database (it drops and recreates the `prospects` schema there)."""

from __future__ import annotations

import functools
import importlib.util
import os
import sys
from pathlib import Path

import pytest

from league_lab import prospect_rankings as R

ROOT = Path(__file__).resolve().parents[1]
SNAP = R.snapshot_files()[0]


def test_the_snapshot_reads_blank_as_unranked():
    rows = R.read_snapshot(SNAP)
    assert len(rows) == 127 and rows[0].draft_year == 2027 and str(rows[0].snapshot_date) == "2026-12-17"
    mateer = next(r for r in rows if r.player_name == "John Mateer")
    assert ("draftsharks", "1qb") not in mateer.ranks and mateer.ranks[("bigboard", "superflex")] == 30
    hardy = next(r for r in rows if r.player_name == "Ahmad Hardy")
    assert ("freegm", "superflex") not in hardy.ranks and hardy.ranks[("ultimatebigboard", "nfl_draft")] == 70
    assert sum(len(r.ranks) for r in rows) == 483


def test_the_consensus_reproduces_the_snapshot_in_both_formats():
    rows = R.read_snapshot(SNAP)
    res = {f: R.consensus(rows, f) for f in R.FORMATS}
    assert R.validate(rows, res) == []
    assert sum(1 for c in res["1qb"] if c.rank) == 99 and sum(1 for c in res["superflex"] if c.rank) == 118


def test_the_cap_and_the_missing_rank():
    """A rank past 51 counts 51; an unranked player counts min(51, depth + 1): 49 at The Big Board, 51 elsewhere."""
    rows = R.read_snapshot(SNAP)
    by = {c.key: c for c in R.consensus(rows, "1qb")}
    mateer = by[R.player_key("John Mateer", "QB")]                  # no 1QB source: (51 + 49 + 51) / 3
    assert mateer.rank is None and mateer.source_count == 0 and abs(mateer.score - 151 / 3) < 1e-9
    durham = by[R.player_key("Caden Durham", "RB")]                 # FantasyTrade 45 only: (51 + 49 + 45) / 3
    assert durham.source_count == 1 and abs(durham.score - 145 / 3) < 1e-9 and durham.best == durham.worst == 45


def test_ties_go_to_more_sources_then_the_nfl_rank_then_the_name():
    def row(name, ranks):
        return R.Row(2027, R.date(2026, 12, 17), name, "WR", "X", ranks)
    rows = [row("Zed A", {("draftsharks", "1qb"): 10, ("bigboard", "1qb"): 49, ("fantasytrade", "1qb"): 61}),
            row("Amy B", {("draftsharks", "1qb"): 10, ("fantasytrade", "1qb"): 61}),              # same score, fewer
            row("Cal C", {("draftsharks", "1qb"): 10, ("bigboard", "1qb"): 49, ("fantasytrade", "1qb"): 61,
                          ("ultimatebigboard", "nfl_draft"): 5}),
            row("Bob D", {("draftsharks", "1qb"): 10, ("bigboard", "1qb"): 49, ("fantasytrade", "1qb"): 61})]
    order = [c.key.split("|")[0] for c in sorted(R.consensus(rows, "1qb"), key=lambda c: c.rank)]
    assert order == ["calc", "bobd", "zeda", "amyb"]


def test_a_duplicate_stops_the_read(tmp_path):
    text = SNAP.read_text().splitlines()
    (tmp_path / "dup.csv").write_text("\n".join(text + [text[1]]) + "\n")
    with pytest.raises(ValueError, match="twice"):
        R.read_snapshot(tmp_path / "dup.csv")


def test_names_keys_and_schools():
    assert R.name_key("Trey'Dez Green") == "treydezgreen" and R.name_key("Mark Fletcher Jr.") == "markfletcher"
    assert R.name_key("C.J. Carr") == R.name_key("CJ Carr") and R.name_key("Isaiah Sategna III") == "isaiahsategna"
    assert R.school_key("FAU") == R.school_key("Florida Atlantic") and R.school_key("Texas A&M") == "texas a m"


def test_reconcile_proposes_and_never_guesses():
    rows = R.read_snapshot(SNAP)
    pick = {r.player_name: r for r in rows}
    sample = [pick[n] for n in ("Jeremiah Smith", "Caden Veltkamp", "Easton Messer", "Brendan Sorsby", "Nick Marsh")]
    cands = [R.Candidate("1", "Jeremiah Smith", "WR", "Ohio State", 3),
             R.Candidate("2", "Jeremiah Smith", "RB", "Somewhere", 3),                       # another position: ignored
             R.Candidate("3", "Caden Veltkamp", "QB", "Florida Atlantic", 4),                # FAU = Florida Atlantic
             R.Candidate("4", "Easton Messer", "WR", "Florida Atlantic", 4),                  # FIU in the snapshot
             R.Candidate("5", "Nick Marsh", "WR", "Indiana", 3), R.Candidate("6", "Nick Marsh", "WR", "Indiana", 2)]
    m = {x.player_name: x for x in R.reconcile(sample, cands)}
    assert (m["Jeremiah Smith"].status, m["Jeremiah Smith"].athlete_id) == ("auto", "1")
    assert (m["Caden Veltkamp"].status, m["Caden Veltkamp"].athlete_id) == ("auto", "3")
    assert m["Easton Messer"].status == "school_differs" and m["Easton Messer"].athlete_id is None
    assert "4" in m["Easton Messer"].note
    assert m["Brendan Sorsby"].status == "unmatched" and m["Nick Marsh"].status == "ambiguous"


def test_a_decided_link_is_one_id_at_one_position():
    rows = [r for r in R.read_snapshot(SNAP) if r.player_name in ("Giovanni Lopez", "Easton Messer", "Jambres Dubar")]
    cands = [R.Candidate("4920227", "Gio Lopez", "QB", "Wake Forest", 3), R.Candidate("9", "Gio Lopez", "QB", "Wake Forest", 3),
             R.Candidate("4914830", "Easton Messer", "WR", "Florida Atlantic", 4),
             R.Candidate("5383063", "Breezy Dubar", "WR", "Missouri State", 4)]                 # another position now
    m = {x.player_name: x for x in R.reconcile(rows, cands)}
    assert (m["Giovanni Lopez"].status, m["Giovanni Lopez"].athlete_id) == ("auto", "4920227")
    assert (m["Easton Messer"].status, m["Easton Messer"].athlete_id) == ("auto", "4914830")
    assert m["Jambres Dubar"].status == "unmatched"
    # without the link's id on the roster: proposed in words for a person, never linked
    m = {x.player_name: x for x in R.reconcile(rows, cands[1:2])}
    assert m["Giovanni Lopez"].athlete_id is None and "same surname, position and school: 9 (Gio Lopez)" in m["Giovanni Lopez"].note
    assert {k[0] for k in R.LINKS} == {2027} and len(set(R.LINKS.values())) == len(R.LINKS)


# ------------------------------------------------------------------------------------------------ against Postgres

DSN = os.environ.get("LEAGUE_LAB_FILM_TEST_DSN")


@functools.cache
def _load():
    spec = importlib.util.spec_from_file_location("prospect_rankings_load", ROOT / "scripts" / "prospect_rankings_load.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["prospect_rankings_load"] = m
    spec.loader.exec_module(m)
    return m


@pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")
def test_the_load_against_postgres():
    import psycopg

    L = _load()
    rows = R.read_snapshot(SNAP)
    res = {f: R.consensus(rows, f) for f in R.FORMATS}
    cands = [R.Candidate(str(i), r.player_name, r.position, r.school, 3) for i, r in enumerate(rows, 1)
             if r.player_name not in ("Brendan Sorsby", "Easton Messer")]
    matches = R.reconcile(rows, cands)
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("do $$ begin if not exists (select 1 from pg_roles where rolname = 'league_lab_app') then "
                  "create role league_lab_app; end if; end $$")
        c.execute("drop schema if exists film cascade; drop schema if exists prospects cascade")
        c.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_prospect_rankings.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_prospect_rankings.sql").read_text())
    manifest = R.read_manifest(SNAP, rows)
    with psycopg.connect(DSN) as conn:
        with conn.transaction():
            w1 = L.write(conn, SNAP, rows, res, matches, "r", manifest)
        q = lambda s: conn.execute(s).fetchall()  # noqa: E731
        # DY-12: the manifest fills the provider's pages and statuses; public_ok stays off
        assert q("select url_superflex, analyst, provenance_status, permission_individual, public_ok "
                 "from prospects.ranking_sources where source_id = 'draftsharks'") == \
            [("https://www.draftsharks.com/article/2027-superflex-rookie-rankings", "Shane Hallam", "reconciled",
              "unknown", False)]
        assert q("select permission_individual, permission_consensus from prospects.ranking_sources "
                 "where source_id = 'fantasytrade'") == [("restricted", "restricted")]
        assert conn.execute("select sha256 = %s, manifest->>'snapshot' from prospects.ranking_imports",
                            (manifest["sha256"],)).fetchall() == [(True, SNAP.name)]
        # a provider's ranks cannot go public without its permission on record
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("update prospects.ranking_sources set public_ok = true where source_id = 'bigboard'")
        conn.rollback()
        # Andrew decides Sorsby by hand; a second load inserts nothing and keeps his decision
        conn.execute("update prospects.ranking_identity set athlete_id = '999', status = 'confirmed' "
                     "where player_name = 'Brendan Sorsby'")
        conn.execute("update prospects.ranking_sources set source_url = 'https://example.org/r', public_ok = true, "
                     "permission_individual = 'granted', analyst = 'By hand' where source_id = 'draftsharks'")
        conn.execute("update prospects.ranking_sources set permission_consensus = 'denied' where source_id = 'freegm'")
        conn.commit()
        with conn.transaction():
            w2 = L.write(conn, SNAP, rows, res, matches, "r", manifest)
        assert (w1["observations"], w1["consensus"]) == (483, 254) and (w2["observations"], w2["consensus"]) == (0, 0)
        assert w2["manual_kept"] == 1
        assert q("select athlete_id, status, decided_by is not null from prospects.ranking_identity "
                 "where player_name = 'Brendan Sorsby'") == [("999", "confirmed", True)]
        assert q("select source_url, public_ok, analyst, permission_individual from prospects.ranking_sources "
                 "where source_id = 'draftsharks'") == [("https://example.org/r", True, "By hand", "granted")]
        assert q("select permission_consensus from prospects.ranking_sources where source_id = 'freegm'") == \
            [("denied",)]                                                        # the load never overwrites a hand edit
        conn.execute("insert into prospects.ranking_publication (draft_year, consensus_public) values (2027, false)")
        assert q("select consensus_public, updated_by is not null from prospects.ranking_publication") == [(False, True)]
        assert q("select count(*) from prospects.ranking_imports") == [(1,)]
        assert q("select player_name, status from prospects.ranking_identity_todo") == [("Easton Messer", "unmatched")]
        assert q("select overall_rank from prospects.source_rankings where player_key = 'ahmadhardy|RB' "
                 "and source_id = 'ultimatebigboard'") == [(70,)]                # uncapped, as published
        assert q("select consensus_rank, consensus_score from prospects.consensus_rankings "
                 "where player_key = 'johnmateer|QB' and ranking_format = '1qb'")[0][0] is None
        conn.execute("set role league_lab_app")
        assert q("select count(*) from prospects.consensus_rankings") == [(254,)]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update prospects.ranking_identity set status = 'rejected'")
