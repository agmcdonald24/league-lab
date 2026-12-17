"""The one draft classification (league_lab.draft_class): startup | rookie | redraft | auction | unclassified, each
with its evidence — and both consumers (draft intelligence, the recap's rookie-draft grades) counting the same
rookie drafts for the same chain. The mixed startup/rookie first year, a first-year league and the unclassified
cases are the audit's acceptance tests (the 2026-12-16 handoff, "P0 · Draft classification")."""

from __future__ import annotations

from league_lab import draft_class as DC
from league_lab import draft_intel as DI
from league_lab import recap as R

TEAMS = 4
SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX", "BN", "BN", "BN", "BN", "TAXI", "IR"]     # 8 starters


def _picks(did: str, rounds: int, years_exp, *, start_id: int = 0, pos: str = "WR") -> list[dict]:
    """``rounds`` × 4 picks; ``years_exp``: one value for all, a function of the pick number, or None (no such key)."""
    out = []
    for n in range(1, rounds * TEAMS + 1):
        rnd, slot = (n - 1) // TEAMS + 1, (n - 1) % TEAMS + 1
        md = {"first_name": "P", "last_name": f"{did}-{n}", "position": pos}
        ye = years_exp(n) if callable(years_exp) else years_exp
        if ye is not None:
            md["years_exp"] = str(ye)
        out.append({"pick_no": n, "round": rnd, "draft_slot": slot, "roster_id": slot, "picked_by": f"u{slot}",
                    "player_id": str(start_id + n), "is_keeper": None, "metadata": md})
    return out


def _draft(did: str, rounds: int, **kw) -> dict:
    d = {"draft_id": did, "type": kw.pop("type", "snake"), "status": "complete", "settings": {"rounds": rounds, "teams": TEAMS}}
    if "player_type" in kw:
        d["settings"]["player_type"] = kw.pop("player_type")
    if "name" in kw:
        d["metadata"] = {"name": kw.pop("name")}
    return d


def _rec(season: int, drafts: list[tuple[dict, list[dict]]], *, ltype: int = 2, prev: str | None = None,
         slots: list[str] | None = SLOTS) -> dict:
    lg = {"league_id": f"L{season}", "name": "Test Dynasty", "season": str(season), "previous_league_id": prev,
          "settings": {"type": ltype}, "total_rosters": TEAMS}
    if slots is not None:
        lg["roster_positions"] = slots
    return {"league": lg,
            "users": [{"user_id": f"u{i}", "display_name": f"Name u{i}", "metadata": {"team_name": f"Team u{i}"}} for i in range(1, TEAMS + 1)],
            "rosters": [{"roster_id": i, "owner_id": f"u{i}"} for i in range(1, TEAMS + 1)],
            "drafts": [d for d, _p in drafts], "picks": {d["draft_id"]: p for d, p in drafts}}


def veteran(n: int) -> int:
    return 1 + n % 9            # every pick a veteran (1–9 years)


def mixed_first_year(*, years_exp_rookie=0, with_exp: bool = True) -> list[dict]:
    """2024: a 12-round startup of veterans AND a 3-round rookie draft; 2025, 2026: a 3-round rookie draft each."""
    s = _draft("S24", 12), _picks("S24", 12, veteran if with_exp else None)
    r = _draft("R24", 3), _picks("R24", 3, years_exp_rookie if with_exp else None, start_id=1000)
    r25 = _draft("R25", 3), _picks("R25", 3, 0 if with_exp else None, start_id=2000)
    r26 = _draft("R26", 3), _picks("R26", 3, 0 if with_exp else None, start_id=3000)
    return [_rec(2026, [r26], prev="L2025"), _rec(2025, [r25], prev="L2024"), _rec(2024, [s, r])]


# ------------------------------------------------------------------------------------------------ the rules
def test_a_mixed_startup_and_rookie_first_year_is_read_from_the_picks():
    cl = DC.classify_chain(mixed_first_year())
    assert {d: c["kind"] for d, c in cl.items()} == {"S24": "startup", "R24": "rookie", "R25": "rookie", "R26": "rookie"}
    r = cl["R24"]
    assert r["basis"] == "picks" and r["evidence"]["rookie_share"] == 1.0 and r["evidence"]["picks_known"] == 12
    assert r["evidence"]["first_season"] is True and r["evidence"]["drafts_in_season"] == 2
    assert r["reason"] == "12 of the 12 picks that can be read were rookies of 2024."
    s = cl["S24"]
    # the more generous of the two years_exp readings: 6 of the 48 veterans have exactly two years (2026 − 2024)
    assert s["basis"] == "picks" and s["evidence"]["rookie_share"] == 0.125 and "draft of veterans" in s["reason"]
    assert DC.rookie_draft_ids(mixed_first_year()) == ["R24", "R25", "R26"]
    assert DC.kinds(mixed_first_year())["S24"] == "startup"


def test_years_exp_served_as_of_today_reads_the_same():
    """Whether Sleeper freezes ``years_exp`` at the pick or serves today's number is not established: a 2024 rookie
    reads 0 one way and 2 the other (the chain's newest season is 2026). Both classify alike, and the evidence says
    which reading was used."""
    cl = DC.classify_chain(mixed_first_year(years_exp_rookie=2))
    assert cl["R24"]["kind"] == "rookie" and cl["R24"]["evidence"]["years_exp_reading"] == "today"
    assert DC.classify_chain(mixed_first_year())["R24"]["evidence"]["years_exp_reading"] == "at_draft"


def test_the_short_first_year_draft_is_not_a_rookie_draft_from_its_length_alone():
    """No experience data on the picks: the 12-round event fills the eight-starter lineup (the startup); the
    3-round one could be a rookie draft or a supplemental draft — unclassified, and the reason says so."""
    cl = DC.classify_chain(mixed_first_year(with_exp=False))
    assert cl["S24"]["kind"] == "startup" and cl["S24"]["basis"] == "structure"
    r = cl["R24"]
    assert r["kind"] == "unclassified" and r["basis"] == "none"
    assert "length alone does not say" in r["reason"] and r["evidence"]["picks_known"] == 0
    assert cl["R25"]["kind"] == "rookie" and cl["R25"]["basis"] == "structure"      # a later season: rosters carry over
    assert DC.rookie_draft_ids(mixed_first_year(with_exp=False)) == ["R25", "R26"]


def test_a_lookup_by_player_id_settles_what_the_picks_cannot():
    """The caller's NFL-draft-year lookup (by id) is read before ``years_exp``; it need not know everyone."""
    chain = mixed_first_year(with_exp=False)
    years = {str(1000 + n): 2024 for n in range(1, 8)}                 # 7 of the 12 picks of R24 are known
    cl = DC.classify_chain(chain, rookie_season_of=years.get)
    r = cl["R24"]
    assert r["kind"] == "rookie" and r["basis"] == "picks"
    assert r["evidence"]["picks_by_lookup"] == 7 and r["evidence"]["picks_known"] == 7 and r["evidence"]["rookie_share"] == 1.0


def test_too_few_readable_picks_are_not_evidence():
    chain = mixed_first_year(with_exp=False)
    cl = DC.classify_chain(chain, rookie_season_of={"1001": 2024, "1002": 2024}.get)      # 2 of 12: under four
    assert cl["R24"]["kind"] == "unclassified" and cl["R24"]["evidence"]["picks_sufficient"] is False


def test_a_mixed_draft_is_unclassified():
    half = _draft("X24", 3), _picks("X24", 3, lambda n: 0 if n % 3 else 4, start_id=1000)     # 8 of 12 rookies: 67%
    chain = [_rec(2024, [(_draft("S24", 12), _picks("S24", 12, veteran)), half])]
    c = DC.classify_chain(chain)["X24"]
    assert c["kind"] == "unclassified" and c["basis"] == "picks" and c["evidence"]["rookie_share"] == 0.6667
    assert c["reason"] == "8 of the 12 picks that can be read were rookies of 2024: neither a rookie draft nor a draft of veterans."


def test_a_first_year_league():
    """One draft in the league's first season: the startup, by the picks when they can be read and by its place in
    the league's life when they cannot — whatever its length."""
    with_exp = DC.classify_chain([_rec(2026, [(_draft("S", 12), _picks("S", 12, veteran))])])["S"]
    assert with_exp["kind"] == "startup" and with_exp["basis"] == "picks"
    bare = DC.classify_chain([_rec(2026, [(_draft("S", 3), _picks("S", 3, None))], slots=None)])["S"]
    assert bare["kind"] == "startup" and bare["basis"] == "structure" and "only draft of the league's first season" in bare["reason"]
    none_yet = DC.classify_chain([_rec(2026, [(_draft("S", 12), [])])])["S"]
    assert none_yet["kind"] == "startup" and "no picks yet" in none_yet["reason"]
    assert DC.rookie_draft_ids([_rec(2026, [(_draft("S", 12), _picks("S", 12, veteran))])]) == []


def test_a_cut_off_chain_has_no_first_season():
    """The oldest record still names a previous league (the fetch limit): its draft is not assumed to be a startup."""
    chain = [_rec(2026, [(_draft("R26", 3), _picks("R26", 3, None))], prev="L2025")]
    c = DC.classify_chain(chain)["R26"]
    assert c["evidence"]["first_season"] is False and c["kind"] == "rookie" and c["basis"] == "structure"


def test_a_later_season_draft_long_enough_to_refill_the_lineup_is_not_called_a_rookie_draft():
    chain = [_rec(2026, [(_draft("Z26", 14), _picks("Z26", 14, None))], prev="L2025")]
    c = DC.classify_chain(chain)["Z26"]
    assert c["kind"] == "unclassified" and c["evidence"]["fills_lineup"] is True
    veterans = [_rec(2026, [(_draft("Z26", 14), _picks("Z26", 14, veteran))], prev="L2025")]
    assert DC.classify_chain(veterans)["Z26"]["kind"] == "startup"            # the picks say it: a draft of veterans


def test_settings_auction_redraft_keeper_and_name():
    rec = _rec(2026, [(_draft("A", 12, type="auction"), _picks("A", 12, 0))])
    assert DC.classify_chain([rec])["A"]["kind"] == "auction"
    redraft = _rec(2026, [(_draft("D", 3), _picks("D", 3, 0))], ltype=0)
    c = DC.classify_chain([redraft])["D"]
    assert c["kind"] == "redraft" and c["basis"] == "league_type"            # rookies or not: a redraft league redrafts
    rookies_only = _rec(2024, [(_draft("S", 12), _picks("S", 12, None)), (_draft("R", 3, player_type=1), _picks("R", 3, None))])
    assert DC.classify_chain([rookies_only])["R"] == {**DC.classify_chain([rookies_only])["R"], "kind": "rookie", "basis": "setting"}
    vets_only = _rec(2024, [(_draft("S", 3, player_type=2), _picks("S", 3, None)), (_draft("R", 3), _picks("R", 3, None))])
    assert DC.classify_chain([vets_only])["S"]["kind"] == "startup"
    named = _rec(2024, [(_draft("S", 12, name="Startup"), _picks("S", 12, None)), (_draft("R", 3, name="2024 Rookie Draft"), _picks("R", 3, None))])
    cl = DC.classify_chain([named])
    assert (cl["S"]["kind"], cl["R"]["kind"], cl["R"]["basis"]) == ("startup", "rookie", "name")
    league_named = _rec(2024, [(_draft("S", 12, name="Test Dynasty"), _picks("S", 12, None)), (_draft("R", 3, name="test dynasty"), _picks("R", 3, None))])
    assert DC.classify_chain([league_named])["R"]["kind"] == "unclassified"   # the league's own name says nothing
    keeper = _rec(2026, [(_draft("K", 12), _picks("K", 12, veteran))], ltype=1, prev="L2025")
    assert DC.classify_chain([keeper])["K"]["kind"] == "redraft"
    keeper_bare = _rec(2026, [(_draft("K", 12), _picks("K", 12, None))], ltype=1, prev="L2025")
    assert DC.classify_chain([keeper_bare])["K"] == {**DC.classify_chain([keeper_bare])["K"], "kind": "redraft", "basis": "structure"}


def test_keeper_slots_are_not_picks_and_empty_input():
    ps = _picks("R", 3, 0)
    for p in ps[:6]:
        p["is_keeper"] = True
        p["metadata"]["years_exp"] = "7"
    ev = DC.pick_evidence(ps, 2026, 2026)
    assert ev["picks"] == 6 and ev["rookies"] == 6 and ev["rookie_share"] == 1.0
    assert DC.classify_chain([]) == {} and DC.starter_slots({}) is None and DC.starter_slots({"roster_positions": SLOTS}) == 8
    assert DC.league_type({"settings": {"type": 2}}) == "dynasty" and DC.league_type({}) == "redraft"


# ------------------------------------------------------------------------------------------------ the consumers
def test_both_screens_count_the_same_rookie_drafts():
    """Draft intelligence and the recap read one classification: the same number of rookie drafts for the same
    chain, the mixed first year included (the audit: five on one screen, six on the other)."""
    for chain in (mixed_first_year(), mixed_first_year(years_exp_rookie=2), mixed_first_year(with_exp=False)):
        want = DC.rookie_draft_ids(chain)
        di = DI.build(chain)
        rd = R.rookie_drafts(chain, {}, {}, value_of=lambda _sid: 100.0)
        assert di["rookie_drafts"] == rd["n_rookie_drafts"] == len(want)
        assert [d["draft_id"] for d in di["drafts"] if d["kind"] == "rookie"] == want
        assert [d["draft_id"] for d in rd["drafts"]] == want
        assert di["included_drafts"] == len(want) and rd["n_drafts"] == len(want)
        assert [u["draft_id"] for u in rd["unclassified"]] == [d["draft_id"] for d in di["drafts"] if d["kind"] == "unclassified"]


def test_draft_intel_says_its_scope_separately():
    out = DI.build(mixed_first_year())
    assert out["basis"] == "rookie" and out["events"] == 4 and out["included_drafts"] == 3
    assert [(x["draft_id"], x["kind"], x["picks"]) for x in out["excluded_drafts"]] == [("S24", "startup", 48)]
    assert out["excluded_drafts"][0]["reason"] == "a startup draft: listed, not counted beside the rookie drafts"
    assert out["total_picks"] == 84 and out["included_picks"] == 36 and out["excluded_picks"] == 48
    assert out["included_picks"] + out["excluded_picks"] == out["total_picks"]
    assert out["early_rounds"] == 2 and out["early_picks"] == out["league_early_total"] == 3 * 2 * TEAMS      # R1–2 of three drafts
    assert out["max_round"] == 3                                                # the rookie drafts' rounds, not the startup's 12
    assert out["seasons"] == [2024, 2025, 2026]
    assert out["scope_words"] == ("3 rookie drafts counted of 4 draft events: 36 picks counted, 48 left out; "
                                  "24 early picks (rounds 1–2) in the position mix. Left out, startup draft: 2024 (12 rounds).")
    t = {x["key"]: x["words"] for x in out["takeaways"]}
    assert "rookie-draft rounds 1–2" in t["build"]


def test_an_unclassified_draft_is_listed_with_its_reason_and_counted_nowhere():
    out = DI.build(mixed_first_year(with_exp=False))
    assert out["unclassified_drafts"] == 1 and out["included_drafts"] == 2 and out["events"] == 4
    un = next(x for x in out["excluded_drafts"] if x["kind"] == "unclassified")
    assert un["draft_id"] == "R24" and un["reason"].startswith("unclassified:") and "length alone" in un["kind_reason"]
    assert out["seasons"] == [2025, 2026] and out["included_picks"] == 24 and out["excluded_picks"] == 60
    assert "Left out, unclassified draft: 2024 (3 rounds)." in out["scope_words"]
    rd = R.rookie_drafts(mixed_first_year(with_exp=False), {}, {}, value_of=lambda _sid: 1.0)
    assert rd["n_graded"] == 2 and rd["unclassified"][0]["draft_id"] == "R24" and "length alone" in rd["unclassified"][0]["reason"]


def test_a_redraft_chain_keeps_its_real_rounds_on_the_axis():
    recs = [_rec(y, [(_draft(f"D{y}", 15), _picks(f"D{y}", 15, veteran, start_id=y * 100))], ltype=0,
                 prev=None if y == 2024 else f"L{y - 1}") for y in (2026, 2025, 2024)]
    out = DI.build(recs)
    assert out["basis"] == "all" and out["events"] == out["included_drafts"] == 3 and out["excluded_drafts"] == []
    assert out["max_round"] == 15 and out["early_rounds"] == 5 and out["early_picks"] == 3 * 5 * TEAMS
    assert out["included_picks"] == out["total_picks"] == 180 and out["excluded_picks"] == 0
    assert out["scope_words"] == "3 drafts counted of 3 draft events: 180 picks counted; 60 early picks (rounds 1–5) in the position mix."


def test_a_first_year_dynasty_reads_its_startup():
    out = DI.build([_rec(2026, [(_draft("S", 12), _picks("S", 12, veteran))])])
    assert out["basis"] == "all" and out["drafts"][0]["kind"] == "startup" and out["included_drafts"] == 1
    assert out["max_round"] == 12 and out["rookie_drafts"] == 0
    rd = R.rookie_drafts([_rec(2026, [(_draft("S", 12), _picks("S", 12, veteran))])], {}, {})
    assert rd["available"] is False and rd["reason"] == "no_rookie_draft" and rd["n_rookie_drafts"] == 0
