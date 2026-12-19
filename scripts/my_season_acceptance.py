"""MS-1: the brief's acceptance numbers, checked on a LOCAL download of the two connected Sleeper leagues.

The download is never committed (AGENTS.md rule 7; the brief: no identifiable league data in fixtures). Fetch it with

    scripts/my_season_acceptance.py --fetch <dir>      (Sleeper's public API: league, rosters, users, weeks 1–17,
                                                        drafts and picks, the winners bracket, the player directory)
    scripts/my_season_acceptance.py <dir>              (checks; exits 1 on the first mismatch)

The leagues are found by name in the download (league.json), not by id: League of Scrubs (redraft) and Forever
Unclean Dynasty. The teams are found by their finish (7–7, fifth) — no manager name is printed.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from league_lab import my_season as MS  # noqa: E402
from league_lab import replay as RP  # noqa: E402
from league_lab import roster_stories as RS  # noqa: E402

API = "https://api.sleeper.app/v1"


def _get(path: str):
    req = urllib.request.Request(f"{API}{path}", headers={"User-Agent": "league-lab/acceptance"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https host
        return json.loads(r.read().decode() or "null")


def fetch(out: Path, league_ids: list[str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "players.json").write_text(json.dumps(_get("/players/nfl")))
    for lid in league_ids:
        d = out / lid
        d.mkdir(exist_ok=True)
        for name, path in (("league", ""), ("rosters", "/rosters"), ("users", "/users"), ("drafts", "/drafts"),
                           ("winners_bracket", "/winners_bracket")):
            (d / f"{name}.json").write_text(json.dumps(_get(f"/league/{lid}{path}")))
        for w in range(1, 18):
            (d / f"w{w}.json").write_text(json.dumps(_get(f"/league/{lid}/matchups/{w}")))
        for dr in json.loads((d / "drafts.json").read_text()):
            (d / f"picks_{dr['draft_id']}.json").write_text(json.dumps(_get(f"/draft/{dr['draft_id']}/picks")))


def load(d: Path) -> dict:
    j = lambda f: json.loads((d / f).read_text())  # noqa: E731
    lg = j("league.json")
    last = int(lg["settings"].get("last_scored_leg") or 0)
    weeks = {w: j(f"w{w}.json") for w in range(1, last + 1) if (d / f"w{w}.json").exists()}
    drafts = j("drafts.json")
    picks = {str(x["draft_id"]): j(f"picks_{x['draft_id']}.json") for x in drafts if (d / f"picks_{x['draft_id']}.json").exists()}
    bracket = j("winners_bracket.json") if (d / "winners_bracket.json").exists() else None
    return {"league": lg, "rosters": j("rosters.json"), "users": j("users.json"), "weeks": weeks, "drafts": drafts,
            "picks": picks, "bracket": bracket}


FAILS: list[str] = []


def check(what: str, got, want) -> None:
    ok = got == want
    print(f"{'ok ' if ok else 'BAD'} {what}: {got!r}" + ("" if ok else f" (want {want!r})"))
    if not ok:
        FAILS.append(what)


def name_of(players: dict, sid: str) -> str:
    return (players.get(str(sid)) or {}).get("full_name") or str(sid)


def by_name(players: dict, full: str) -> str:
    return next(k for k, v in players.items() if v.get("full_name") == full)


def redraft(inp: dict, players: dict) -> None:
    lg = inp["league"]
    base = RP.baseline(lg, inp["rosters"], inp["users"], inp["weeks"], players)
    rows = {r: RP.table_row(base, r) for r in (int(x["roster_id"]) for x in inp["rosters"])}
    me = next(r for r, x in rows.items() if x["standing"] == 5)
    x = rows[me]
    check("redraft 14 weeks", list(base.weeks), list(range(1, 15)))
    check("redraft team record", (x["wins"], x["losses"], x["points_for"], x["standing"]), (7, 7, 1697.12, 5))
    mah = by_name(players, "Patrick Mahomes")
    w8 = (8, by_name(players, "Jacoby Brissett"), mah)
    w10 = (10, by_name(players, "Jordan Love"), mah)
    sw = lambda t: {"week": t[0], "out": t[1], "in": t[2]}  # noqa: E731
    both = RP.replay(base, me, [sw(w8), sw(w10)])
    check("both swaps record", MS.record(both["replay"]), "9–5")
    check("both swaps points", both["replay"]["points_for"], 1741.72)
    check("both swaps standing", (both["replay"]["standing"], both["replay"]["made_playoffs"]), (4, True))
    wk = {w["week"]: w for w in both["weeks"]}
    check("week 8 replay", (wk[8]["actual"]["points"], wk[8]["replay"]["points"], wk[8]["replay"]["opponent_points"],
                            wk[8]["actual"]["result"], wk[8]["replay"]["result"]), (130.66, 151.64, 132.5, "L", "W"))
    check("week 10 replay", (wk[10]["actual"]["points"], wk[10]["replay"]["points"], wk[10]["replay"]["opponent_points"],
                             wk[10]["actual"]["result"], wk[10]["replay"]["result"]), (133.5, 157.12, 141.48, "L", "W"))
    moved = {r["team_name"]: (MS.record(r["actual"]), MS.record(r["replay"])) for r in both["standings"]
             if r["roster_id"] != me and MS.record(r["actual"]) != MS.record(r["replay"])}
    check("opponents' records", sorted(moved.values()), sorted([("9–5", "8–6"), ("6–8", "5–9")]))
    for one in (w8, w10):
        r = RP.replay(base, me, [sw(one)])
        check(f"week {one[0]} alone", (MS.record(r["replay"]), r["replay"]["made_playoffs"]), ("8–6", False))
    none = RP.replay(base, me, [])
    check("no-op replay", (MS.record(none["replay"]), none["replay"]["points_for"], none["replay"]["standing"]), ("7–7", 1697.12, 5))
    found = RP.search(base, me, max_changes=2)
    lead = found["solutions"][0]
    check("search lead", sorted((s["week"], name_of(players, s["out_id"]), name_of(players, s["in_id"])) for s in lead["swaps"]),
          [(8, "Jacoby Brissett", "Patrick Mahomes"), (10, "Jordan Love", "Patrick Mahomes")])
    check("search qualifies, several ways in", (lead["qualifies"], found["n_solutions"] > 1), (True, True))
    print(f"    search: {found['n_solutions']} qualifying solutions; {found.get('scope')}")
    check("postseason", MS.postseason(lg, inp["bracket"], me, x["made_playoffs"]), "out")
    rs = RS.rookie_class(lg, inp["rosters"], inp["users"], inp["weeks"], players, inp["drafts"], inp["picks"], me)
    check("redraft has no rookie draft", (rs["available"], rs.get("reason")), (False, "no_rookie_draft"))
    cw = next(m for m in inp["weeks"][11] for _ in [0] if by_name(players, "Jonah Coleman") in (m.get("players_points") or {}))
    check("Coleman week 11 here", cw["players_points"][by_name(players, "Jonah Coleman")], 32.9)


def dynasty(inp: dict, players: dict) -> None:
    lg = inp["league"]
    base = RP.baseline(lg, inp["rosters"], inp["users"], inp["weeks"], players)
    rows = {r: RP.table_row(base, r) for r in (int(x["roster_id"]) for x in inp["rosters"])}
    me = next(r for r, x in rows.items() if x["standing"] == 5)
    x = rows[me]
    check("dynasty team record", (x["wins"], x["losses"], x["points_for"], x["standing"], x["made_playoffs"]), (7, 7, 1751.5, 5, True))
    pf_rank = 1 + sum(1 for y in rows.values() if y["points_for"] > x["points_for"])
    check("dynasty fourth in scoring", pf_rank, 4)
    check("postseason (fifth of six is not out)", MS.postseason(lg, inp["bracket"], me, True) in ("alive", "eliminated", "champion"), True)
    rs = RS.rookie_class(lg, inp["rosters"], inp["users"], inp["weeks"], players, inp["drafts"], inp["picks"], me)
    got = [(r["pick"], r["name"], r["starts"], r["starting_points"]) for r in rs["rows"]]
    check("rookie class", got, [("1.04", "Makai Lemon", 2, 16.8), ("1.10", "Jonah Coleman", 6, 119.5), ("2.03", "Denzel Boston", 3, 16.3),
                                ("3.03", "Adam Randall", 0, 0.0), ("4.03", "Eli Heidenreich", 0, 0.0)])
    check("rookie totals", (rs["totals"]["selections"], rs["totals"]["starts"], rs["totals"]["starting_points"]), (5, 11, 152.6))
    check("Coleman share", round(Decimal(str(rs["top"]["share"])) * 100, 1), Decimal("78.3"))
    cole = next(r for r in rs["rows"] if r["name"] == "Jonah Coleman")
    print(f"    rostered points: Coleman {cole['rostered_points']}, Boston "
          f"{next(r for r in rs['rows'] if r['name'] == 'Denzel Boston')['rostered_points']} (brief: 143.2, 115.4)")
    w11 = next(w for w in cole["weeks"] if w["week"] == 11)
    check("Coleman week 11 here", w11["points"], 37.9)
    check("own 1.03 elsewhere", [(o["pick"], o["name"]) for o in rs["own_picks_elsewhere"]][:1], [("1.03", "Carnell Tate")])
    ds = RS.depth(lg, inp["rosters"], inp["users"], inp["weeks"], players, me)
    check("depth pair", sorted([ds["pair"]["older"]["name"], ds["pair"]["younger"]["name"]]), ["George Kittle", "Isaiah Likely"])
    check("depth weeks", ds["weeks_together"], [6, 7, 9, 10, 11, 12, 13, 14])
    check("older is Kittle", ds["pair"]["older"]["name"], "George Kittle")
    print(f"    depth: lost {ds['totals']['lost']} across {ds['totals']['weeks']} weeks; week 6: {ds['weeks'][0]['words']}")


def main(argv: list[str]) -> int:
    if argv[:1] == ["--fetch"]:
        fetch(Path(argv[1]), argv[2:] or ["1389709692405551104", "1321941740235550720"])
        return 0
    root = Path(argv[0])
    players = json.loads((root / "players.json").read_text())
    leagues = {json.loads((d / "league.json").read_text())["name"]: d for d in root.iterdir() if (d / "league.json").exists()}
    redraft(load(leagues["League of Scrubs"]), players)
    dynasty(load(leagues["Forever Unclean Dynasty"]), players)
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all acceptance checks pass")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
