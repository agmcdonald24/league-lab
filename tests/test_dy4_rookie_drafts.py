"""DY-4 (Iteration 39): draft intelligence on a dynasty league's rookie drafts (league_lab.draft_intel): the basis
(rookie drafts counted, the startup listed), the first-half early rounds, the rookie archetype order and labels, the
words, and a first-year dynasty that still reads its startup."""

from __future__ import annotations

from league_lab import draft_intel as DI

from .test_dy1_draft_intel import U, _season, by_uid

STARTUP = {U[1]: ["RB"] * 12, U[2]: ["WR"] * 12, U[3]: ["QB"] * 12, U[4]: ["TE"] * 12}          # 12 rounds: a startup
R_QB_FIRST = ["QB", "RB", "WR", "WR"]
R_RB_HEAVY = ["RB", "RB", "WR", "TE"]
R_WR_ONLY = ["WR", "RB", "WR", "RB"]
R_MIXED = ["TE", "QB", "RB", "WR"]


def _chain(rookie_years=(2025, 2026), rookie=None, startup_year=2024):
    rookie = rookie or {U[1]: R_QB_FIRST, U[2]: R_RB_HEAVY, U[3]: R_WR_ONLY, U[4]: R_MIXED}
    seasons = [_season(startup_year, STARTUP, league_type=2)]
    prev = f"L{startup_year}"
    for y in rookie_years:
        seasons.append(_season(y, rookie, league_type=2, prev=prev))
        prev = f"L{y}"
    return list(reversed(seasons))                                   # newest first, as fetch_chain hands them


def test_rookie_early_is_the_first_half():
    assert [DI.rookie_early(r) for r in (1, 2, 3, 4, 5, 6)] == [1, 1, 2, 2, 3, 3]
    assert DI.rookie_early(0) == 1


def test_a_chain_with_rookie_drafts_counts_them_only():
    out = DI.build(_chain(), team=1)
    assert out["basis"] == "rookie" and out["counted_drafts"] == 2 and out["seasons"] == [2025, 2026]
    kinds = {d["season"]: (d["kind"], d["counted"], d["early_rounds"]) for d in out["drafts"]}
    assert kinds == {2024: ("startup", False, 5), 2025: ("rookie", True, 2), 2026: ("rookie", True, 2)}
    assert out["early_rounds"] == 2 and out["total_picks"] == 48 + 32          # every pick is listed, not every pick counted
    m = by_uid(out)
    assert m[U[1]]["early"] == {"RB": 2, "WR": 0, "QB": 2, "TE": 0, "other": 0}   # R1–2 of two rookie drafts
    assert m[U[1]]["picks"] == 8 and m[U[1]]["seasons"] == [2025, 2026] and m[U[1]]["drafts"] == 2
    assert out["league_early_total"] == 16 and out["returning"] == {"n": 4, "of": 4}
    assert "rookie drafts only" in out["basis_words"]


def test_rookie_archetypes_and_labels():
    out = DI.build(_chain(), team=1)
    m = by_uid(out)
    assert m[U[1]]["archetype"] == {"key": "early_qb", "label": "QB · 2 of 2 firsts"}
    assert m[U[1]]["headline"]["words"] == "QB selected with 2 of 2 firsts, in 2 of 2 years with a first"
    assert m[U[1]]["headline"]["league"]["words"] == "League: QB selected with 2 of 8 firsts"
    assert m[U[2]]["archetype"] == {"key": "rb", "label": "RB · 4 of 4 early"}      # R1–2 of ["RB", "RB", ...] twice
    assert m[U[3]]["archetype"] == {"key": "depth", "label": "RB/WR · 4 of 4 early"}   # 2 WR / 2 RB
    assert m[U[4]]["archetype"] == {"key": "early_te", "label": "TE · 2 of 2 firsts"}
    assert all(m[u]["repeat_picks"] is None for u in U.values())               # a rookie chain shows firsts, not repeat players
    assert all(m[u]["opener"] is None for u in U.values())                    # no opener rule in rookie drafts
    assert m[U[1]]["tendency"] == "2 of 4 early rookie picks are RBs. A rookie QB in R1 in 2 of 2 drafts."   # a tie: RB first
    assert m[U[2]]["tendency"] == "Every early rookie pick is a RB."            # R1–2 of ["RB", "RB", ...] twice
    assert m[U[4]]["tendency"] == "2 of 4 early rookie picks are QBs. A rookie TE in R1 in 2 of 2 drafts."   # TE 2 / QB 2: QB first


def test_rookie_archetype_order_has_no_late_rules():
    assert DI.rookie_archetype({"RB": 2, "WR": 2}, [1, 1, 3], [2, 2, 2], 3) == "early_qb"    # R1 QB in most drafts
    assert DI.rookie_archetype({"RB": 2, "WR": 2}, [1, 3, 3], [2, 2, 2], 3) == "depth"       # one of three is not most
    assert DI.rookie_archetype({"RB": 2, "WR": 2}, [4, 4, None], [1, 1, 2], 3) == "early_te"
    assert DI.rookie_archetype({"RB": 5, "WR": 1}, [4, 4, 4], [3, 3, 3], 3) == "rb"
    assert DI.rookie_archetype({"RB": 1, "WR": 5}, [4, 4, 4], [3, 3, 3], 3) == "wr"
    assert DI.rookie_archetype({"RB": 3, "WR": 3}, [9, 10, 12], [7, 7, 7], 3) == "depth"      # late QB is not a tell here
    assert DI.rookie_archetype({"RB": 2, "WR": 2, "TE": 1, "QB": 1}, [2, 3, 4], [3, 3, 3], 3) == "flexible"
    assert DI.rookie_archetype({}, [], [], 0) == "flexible"
    assert set(DI.ROOKIE_ARCHETYPE_KEYS) == {"early_qb", "early_te", "rb", "wr", "depth", "mix", "limited"}


def test_rookie_tendency_words():
    assert DI.rookie_tendency_words({"RB": 2, "WR": 2, "TE": 1, "QB": 1}, [2, 3, 1], [3, None, 3], 3, "flexible") == \
        "2 of 6 early rookie picks are RBs. Rookie QB in R1 in 1 of 3 drafts. Never a rookie TE in R1."
    assert DI.rookie_tendency_words({"WR": 4}, [None, None], [None, None], 2, "wr") == "Every early rookie pick is a WR."
    assert DI.rookie_tendency_words({}, [], [], 0, "flexible") == "No rookie picks read."


def test_takeaways_speak_of_rookie_drafts():
    out = DI.build(_chain())
    t = {x["key"]: x["words"] for x in out["takeaways"]}
    assert t["patterns"].endswith("in rookie drafts.")
    assert "rookie-draft rounds 1–2" in t["build"]
    assert "Name u1 and Name u4 use most firsts on a rookie QB or TE" in t["leverage"]


def test_a_first_year_dynasty_reads_its_startup_as_any_draft():
    out = DI.build([_season(2026, STARTUP, league_type=2)])
    assert out["basis"] == "all" and out["drafts"][0]["kind"] == "startup" and out["drafts"][0]["counted"] is True
    assert out["early_rounds"] == 5 and out["counted_drafts"] == 1
    me = by_uid(out)[U[1]]                       # one draft: the counts, and "Limited history" rather than a tendency
    assert me["archetype"] == {"key": "limited", "label": "Limited history"} and me["headline"]["key"] == "rb"
    assert me["headline"]["words"] == "RB with 5 of 5 picks in rounds 1–5" and me["opener"] == "RB-RB"


def test_a_redraft_chain_is_unchanged():
    from .test_dy1_draft_intel import BALANCED_LATE_TE, EARLY_QB, LATE_QB, RB_HEAVY
    out = DI.build([_season(2026, {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE})])
    assert out["basis"] == "all" and out["basis_words"] == "every draft shown"
    assert all(d["counted"] for d in out["drafts"]) and out["counted_drafts"] == 1
