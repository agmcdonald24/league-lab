"""DY-1 (Iteration 39): the draft intelligence rules (league_lab.draft_intel) on hand-built records — no database, no
Sleeper. The archetype order, the early-round counts (keepers left out, short drafts), first QB / TE rounds, the opener,
repeat picks, returning managers, the chain walk on a fake client, the words."""

from __future__ import annotations

import pytest

from league_lab import draft_intel as DI

U = {i: f"u{i}" for i in range(1, 5)}


def _pick(pick_no: int, rnd: int, slot: int, uid: str, pos: str, pid: str | None = None, keeper: bool = False) -> dict:
    pid = pid or f"{pos}{pick_no}"
    return {"pick_no": pick_no, "round": rnd, "draft_slot": slot, "roster_id": slot, "picked_by": uid, "player_id": pid,
            "is_keeper": True if keeper else None,
            "metadata": {"first_name": pos, "last_name": pid, "position": pos, "team": "KC"}}


def _season(season: int, scripts: dict[str, list[str]], *, rounds: int | None = None, league_type: int = 0,
            owners: dict[int, str] | None = None, prev: str | None = None, keepers: set[tuple[str, int]] = frozenset(),
            same_player: dict[tuple[str, int], str] | None = None) -> dict:
    """One league-season: ``scripts[uid]`` = the position of each round's pick; a 4-team snake."""
    uids = list(scripts)
    owners = owners or {i + 1: u for i, u in enumerate(uids)}
    slot_of = {u: s for s, u in owners.items()}
    n_rounds = rounds or max(len(v) for v in scripts.values())
    picks: list[dict] = []
    n = 0
    for rnd in range(1, n_rounds + 1):
        order = sorted(owners) if rnd % 2 else sorted(owners, reverse=True)
        for slot in order:
            uid = owners[slot]
            if rnd > len(scripts[uid]):
                continue
            n += 1
            pos = scripts[uid][rnd - 1]
            pid = (same_player or {}).get((uid, rnd)) or f"{pos}{season}x{n}"     # a different board every season
            picks.append(_pick(n, rnd, slot_of[uid], uid, pos, pid, keeper=(uid, rnd) in keepers))
    lid = f"L{season}"
    return {"league": {"league_id": lid, "name": "Test", "season": str(season), "previous_league_id": prev,
                       "settings": {"type": league_type}, "total_rosters": len(owners)},
            "users": [{"user_id": u, "display_name": f"Name {u}", "metadata": {"team_name": f"Team {u}"}} for u in uids],
            "rosters": [{"roster_id": s, "owner_id": u} for s, u in owners.items()],
            "drafts": [{"draft_id": f"D{season}", "type": "snake", "status": "complete",
                        "settings": {"rounds": n_rounds, "teams": len(owners)}}],
            "picks": {f"D{season}": picks}}


RB_HEAVY = ["RB", "RB", "RB", "WR", "RB", "QB", "TE", "WR", "WR", "RB"]
EARLY_QB = ["RB", "QB", "WR", "WR", "RB", "TE", "RB", "WR", "WR", "RB"]
LATE_QB = ["RB", "WR", "RB", "WR", "TE", "WR", "RB", "WR", "QB", "WR"]             # 2 RB / 2 WR / 1 TE early; QB R9
BALANCED_LATE_TE = ["WR", "RB", "WR", "RB", "QB", "RB", "WR", "RB", "TE", "WR"]    # 2 WR / 2 RB / 1 QB early; TE R9


def _one(scripts, **kw) -> dict:
    return DI.build([_season(2026, scripts, **kw)])


def by_uid(out: dict) -> dict[str, dict]:
    return {m["user_id"]: m for m in out["managers"]}


def _firsts(m: dict, pos: str) -> dict[int, int | None]:
    return {f["season"]: f[f"{pos}_round"] for f in m["firsts_by_draft"]}


# ------------------------------------------------------------------------------------------- the archetype order
def test_archetype_rules_in_order():
    early = {"RB": 3, "WR": 2}
    assert DI.archetype(early, [2, 2, 3], [6, 6, 6], 3) == "early_qb"          # most drafts: QB by R3
    assert DI.archetype(early, [2, 9, 9], [6, 6, 6], 3) == "depth"             # one of three is not most; 3 of 5 is not oriented
    assert DI.archetype(early, [6, 6, 6], [3, 4, 4], 3) == "early_te"
    assert DI.archetype({"RB": 11, "WR": 4}, [8, 8, 8], [7, 7, 7], 3) == "rb"   # 73%
    assert DI.archetype({"RB": 9, "WR": 6}, [8, 8, 8], [7, 7, 7], 3) == "depth"  # 60% is not more than 60%
    assert DI.archetype({"RB": 4, "WR": 1}, [8], [7], 1) == "rb"                # one draft: 4 of 5
    assert DI.archetype({"RB": 4, "WR": 11}, [8, 8, 8], [7, 7, 7], 3) == "wr"
    assert DI.archetype({"RB": 8, "WR": 7}, [9, 10, 12], [7, 7, 7], 3) == "late_qb"
    assert DI.archetype({"RB": 8, "WR": 7}, [9, 10, None], [7, 7, 7], 3) == "late_qb"   # never before R9, one skipped
    assert DI.archetype({"RB": 8, "WR": 7}, [6, 6, 6], [11, 12, 9], 3) == "late_te"
    assert DI.archetype({"RB": 8, "WR": 7}, [6, 6, 6], [7, 7, 7], 3) == "depth"
    assert DI.archetype({"RB": 6, "WR": 6, "QB": 1, "TE": 2}, [3, 8, 9], [2, 5, 6], 3) == "flexible"
    assert DI.archetype({}, [], [], 0) == "flexible"                            # no draft at all


def test_the_keys_a_profile_can_carry():
    """No personality labels: the label is the observed action with its sample (``headline``). "flexible" is the
    rule functions' own word for "no rule fits": a profile then leads with the position taken most ("mix"), or says
    "Limited history" under two drafts."""
    assert set(DI.ARCHETYPE_KEYS) == {"early_qb", "early_te", "rb", "wr", "late_qb", "late_te", "depth", "mix", "limited"}
    assert not hasattr(DI, "ARCHETYPES") and not hasattr(DI, "ROOKIE_ARCHETYPES")


# ------------------------------------------------------------------------------------------- counting
def test_early_rounds_are_one_to_five_and_keepers_are_left_out():
    out = _one({U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE}, keepers={(U[1], 1)})
    m = by_uid(out)
    assert m[U[1]]["early"] == {"RB": 3, "WR": 1, "QB": 0, "TE": 0, "other": 0}     # the R1 keeper is not a pick
    assert m[U[1]]["early_total"] == 4 and out["kept"] == 1
    assert m[U[2]]["early"]["QB"] == 1 and _firsts(m[U[2]], "qb") == {2026: 2}
    assert _firsts(m[U[3]], "qb") == {2026: 9} and _firsts(m[U[3]], "te") == {2026: 5}
    assert out["total_picks"] == 39 and out["league_early_total"] == 19
    assert out["drafts"][0]["early_rounds"] == 5 and out["early_rounds"] == 5
    assert abs(sum(v for v in out["league_mix"].values() if v is not None) - 1.0) < 1e-9


def test_a_short_draft_counts_every_round_as_early():
    rookie = {u: ["RB", "WR", "WR"] for u in U.values()}
    out = _one(rookie, league_type=2)
    assert out["drafts"][0]["early_rounds"] == 3
    assert all(m["early_total"] == 3 for m in out["managers"])
    assert out["drafts"][0]["kind"] == "startup"                 # the chain's first season of a dynasty league


def test_the_kind_is_the_shared_classification():
    """What a draft was is draft_class's answer (tests/test_draft_class.py pins the rules); build carries it, with
    its basis, reason and evidence, on every draft."""
    out = _one({u: ["RB", "WR", "WR"] for u in U.values()}, league_type=2)
    d = out["drafts"][0]
    assert d["kind"] == "startup" and d["kind_basis"] == "structure" and "only draft" in d["kind_reason"]
    assert d["kind_evidence"]["league_type"] == "dynasty" and d["excluded_reason"] is None
    assert not hasattr(DI, "draft_kind")                         # one rule, in one place


def test_opener_repeat_picks_and_returning_across_seasons():
    scripts = {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE}
    s24 = _season(2024, {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, "left": BALANCED_LATE_TE},
                  same_player={(U[2], 4): "WRx"})                      # roster 4 was someone else's in 2024
    s25 = _season(2025, scripts, prev="L2024", same_player={(U[2], 4): "WRx"})
    s26 = _season(2026, scripts, prev="L2025", same_player={(U[2], 4): "WRx"})
    out = DI.build([s26, s25, s24], team=1)
    m = by_uid(out)
    assert out["seasons"] == [2024, 2025, 2026] and out["returning"] == {"n": 3, "of": 4}
    assert m[U[1]]["you"] and out["you"]["user_id"] == U[1]
    assert m[U[1]]["opener"] == "RB-RB" and m[U[1]]["archetype"] == {"key": "rb", "label": "RB · 12 of 15 early"}
    assert m[U[1]]["returning"] and not m[U[4]]["returning"] and m[U[4]]["seasons"] == [2025, 2026]
    assert m[U[2]]["repeat_picks"] == [{"player_name": "WR WRx", "seasons": [2024, 2025, 2026]}]
    assert _firsts(m[U[2]], "qb") == {2024: 2, 2025: 2, 2026: 2} and m[U[2]]["first_qb_median"] == 2.0
    assert m[U[3]]["archetype"]["key"] == "late_qb" and m[U[4]]["archetype"]["key"] == "late_te"
    assert out["drafts"][0]["kind"] == "redraft" and out["total_picks"] == 120
    assert sorted(t["season"] for t in out["timing"]) == [2024] * 4 + [2025] * 4 + [2026] * 4
    # the manager who left is listed after the league's managers and not counted in "of"
    assert [x["user_id"] for x in out["managers"]][-1] == "left"
    assert any(t["key"] == "loyalty" and "WR WRx" in t["words"] for t in out["takeaways"])


def test_a_pick_without_picked_by_belongs_to_the_roster_owner():
    s = _season(2026, {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE})
    for p in s["picks"]["D2026"]:
        p["picked_by"] = None
    out = DI.build([s])
    assert {m["user_id"]: m["picks"] for m in out["managers"]} == {u: 10 for u in U.values()}


def test_no_seasons_raises():
    with pytest.raises(ValueError):
        DI.build([])


# ------------------------------------------------------------------------------------------- the words
def test_tendency_words():
    assert DI.tendency_words({"RB": 12, "WR": 3}, "RB-RB", [8, 8, 8], [7, 7, 7], 3, "rb") == \
        "Opens RB-RB. 12 of 15 early picks are RBs. First QB around R8."
    assert DI.tendency_words({"RB": 6, "WR": 6, "QB": 3}, "RB-QB", [2, 2, 2], [6, 6, 6], 3, "early_qb") == \
        "Opens RB-QB. 6 of 15 early picks are RBs. QB in R2 every year."
    assert DI.tendency_words({"RB": 8, "WR": 7}, None, [10, 11, 12], [8, 7, 8], 3, "late_qb") == \
        "8 of 15 early picks are RBs. QB in R10–12 every year."
    assert DI.tendency_words({"RB": 8, "WR": 7}, None, [10, None, 12], [8, 7, 8], 3, "late_qb") == \
        "8 of 15 early picks are RBs. QB in R10–12. Skipped the QB in 1 draft."
    assert DI.tendency_words({"RB": 6, "WR": 6, "QB": 1, "TE": 2}, None, [3, 8, 9], [2, 5, 6], 3, "flexible") == \
        "6 of 15 early picks are RBs. QB timing varies (R3, R8, R9). TE timing varies (R2, R5, R6)."
    assert DI.tendency_words({"RB": 5}, None, [None], [None], 1, "rb") == "Every early pick is a RB. No QB drafted."


def test_takeaways_name_their_numbers():
    out = _one({U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE})
    keys = [t["key"] for t in out["takeaways"]]
    assert keys == ["patterns", "build"]
    # one draft each: the counts are shown, and nobody is said to have a tendency (limited history)
    assert out["takeaways"][0]["words"] == ("0 of 4 managers repeat one action in most of their drafts (QB or TE timing, or a "
                                            "position they lean on); 4 have limited history.")
    assert "% of rounds 1–5 picks are backs and receivers" in out["takeaways"][1]["words"]
    s25 = _season(2025, {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE})
    s26 = _season(2026, {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE}, prev="L2025")
    two = DI.build([s26, s25])
    assert two["takeaways"][0]["words"].startswith("4 of 4 managers repeat one action")
    assert "Name u2 takes a QB by Round 3 or a TE by Round 4 in most drafts" in two["takeaways"][2]["words"]
    assert "Name u3 and Name u4 wait until Round 9 or later" in two["takeaways"][2]["words"]
    assert DI.takeaways({"managers": [], "league_early_total": 0, "league_mix": {}, "early_rounds": 5})[0]["key"] == "none"


# ------------------------------------------------------------------------------------------- the chain on a client
class _Client:
    def __init__(self, leagues: dict[str, dict], drafts: dict[str, list], picks: dict[str, list]):
        self.leagues, self._drafts, self._picks = leagues, drafts, picks
        self.calls: list[str] = []

    def league(self, lid):
        self.calls.append(f"league {lid}")
        if lid not in self.leagues:
            raise LookupError(lid)
        return self.leagues[lid]

    def users(self, lid):
        return [{"user_id": "u1", "display_name": "One"}]

    def rosters(self, lid):
        return [{"roster_id": 1, "owner_id": "u1"}]

    def drafts(self, lid):
        return self._drafts.get(lid, [])

    def draft_picks(self, did):
        return self._picks.get(did, [])


def test_fetch_chain_walks_previous_league_id_and_stops_quietly():
    leagues = {"A": {"league_id": "A", "season": "2026", "previous_league_id": "B"},
               "B": {"league_id": "B", "season": "2025", "previous_league_id": "C"}}   # C: Sleeper no longer serves it
    c = _Client(leagues, {"A": [{"draft_id": "dA"}], "B": [{"draft_id": "dB"}]}, {"dA": [_pick(1, 1, 1, "u1", "RB")]})
    out = DI.fetch_chain(c, "A")
    assert [s["league"]["league_id"] for s in out] == ["A", "B"]
    assert out[0]["picks"] == {"dA": [_pick(1, 1, 1, "u1", "RB")]} and out[1]["picks"] == {"dB": []}
    assert c.calls == ["league A", "league B", "league C"]


def test_fetch_chain_bounds_and_loops():
    leagues = {str(i): {"league_id": str(i), "season": str(2030 - i), "previous_league_id": str(i + 1)} for i in range(10)}
    out = DI.fetch_chain(_Client(leagues, {}, {}), "0", max_seasons=3)
    assert [s["league"]["league_id"] for s in out] == ["0", "1", "2"]
    loop = {"X": {"league_id": "X", "season": "2026", "previous_league_id": "X"}}
    assert len(DI.fetch_chain(_Client(loop, {}, {}), "X")) == 1
    with pytest.raises(LookupError):                     # the caller's own league missing is their 404
        DI.fetch_chain(_Client({}, {}, {}), "nope")
