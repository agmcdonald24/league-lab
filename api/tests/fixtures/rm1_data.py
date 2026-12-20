"""rm1.0 (Build B, Run matchup): a synthetic week for the API tests and the web fixtures — 32 made-up teams (T00..T31),
both sides of each, two windows, the marts' columns; numbers invented and spread evenly (team i: more yards before
contact and fewer stuffs as i rises, T31 the friendliest). Never real data, never the design study's sample figures."""

from __future__ import annotations

import pandas as pd

SEASON, WEEK = 2026, 10
TEAMS = [f"T{i:02d}" for i in range(32)]
# this week's games: T31 at T30 (Room to run both ways), T00 at T01 (Tough both ways), T29 at T02 (Mixed), and so on
GAMES = [("T30", "T31"), ("T01", "T00"), ("T02", "T29"), ("T03", "T28")]
LEAGUE = {"league_carries": 6000, "league_stuffs": 1050, "league_epa_carries": 6000, "league_successes": 2000,
          "league_short_yardage_att": 400, "league_short_yardage_conv": 260,
          "league_inside_carries": 3000, "league_inside_stuffs": 600, "league_outside_carries": 2000, "league_outside_stuffs": 300, "league_pfr_carries": 5900,
          "league_pfr_ybc": 12000.0, "league_covered_carries": 5900, "league_team_games": 288,
          "league_rb_receptions": 1150, "league_rb_rec_yards": 8600, "league_rb_rec_tds": 40}


def unit_row(team: str, side: str, window: str, i: int, **over) -> dict:
    games = 6 if window == "last6" else 9
    carries = 150 if window == "last6" else 225
    r = {"season": SEASON, "target_week": WEEK, "team": team, "side": side, "window_key": window,
         "cutoff": pd.Timestamp("2026-11-13T01:15:00Z"), "games_final": games, "games": games, "games_missing_pbp": 0,
         "games_missing_pfr": 0, "first_week": 10 - games, "last_week": 9, "last_game_id": f"2026_09_{team}_XX",
         "last_game_date": pd.Timestamp("2026-11-09"), "carries": carries,
         "stuffs": (40 - i) * games // 6, "epa_carries": carries, "successes": carries // 3,
         "short_yardage_att": 2 * games, "short_yardage_conv": (7 + i % 5) * games // 6, "inside_carries": carries // 2,
         "inside_stuffs": (20 - i // 2) * games // 6, "outside_carries": carries // 3, "outside_stuffs": (12 - i // 3) * games // 6,
         "rush_yards": carries * 4, "rb_targets": 40, "rb_receptions": 30 + i % 7, "rb_rec_yards": 230 + i, "rb_rec_tds": 1,
         "covered_carries": carries, "pfr_carries": carries, "pfr_ybc": (240.0 + 6.0 * i) * games / 6,
         "pfr_carry_mismatch_player_games": 0, "pfr_coverage": 1.0, **LEAGUE}
    r.update(over)
    return r


def units() -> pd.DataFrame:
    return pd.DataFrame([unit_row(t, s, w, i) for w in ("last6", "season") for i, t in enumerate(TEAMS)
                         for s in ("offense", "defense")])


def matchups(u: pd.DataFrame | None = None) -> pd.DataFrame:
    u = units() if u is None else u
    idx = {(r["team"], r["side"], r["window_key"]): r for r in u.to_dict("records")}
    rows = []
    for home, away in GAMES:
        gid = f"2026_{WEEK:02d}_{away}_{home}"
        for off, de, is_home in ((home, away, True), (away, home, False)):
            for w in ("last6", "season"):
                o, d = idx[(off, "offense", w)], idx[(de, "defense", w)]
                row = {"season": SEASON, "target_week": WEEK, "game_id": gid, "offense": off, "defense": de,
                       "window_key": w, "offense_is_home": is_home, "kickoff_at": pd.Timestamp("2026-11-15T18:00:00Z"),
                       "cutoff": pd.Timestamp("2026-11-13T01:15:00Z"), "pbp_loaded_at": pd.Timestamp("2026-11-11T07:40:00Z"),
                       "pfr_loaded_at": pd.Timestamp("2026-11-11T07:40:00Z"), "pfr_last_week": 9}
                for k, v in o.items():
                    if k not in ("season", "target_week", "team", "side", "window_key", "cutoff") and not k.startswith("league_"):
                        row["off_" + k] = v
                for k, v in d.items():
                    if k not in ("season", "target_week", "team", "side", "window_key", "cutoff") and not k.startswith("league_"):
                        row["def_" + k] = v
                row.update({k: v for k, v in o.items() if k.startswith("league_")})
                rows.append(row)
    return pd.DataFrame(rows)


# two backs of T31 (a lead back and a receiving back), one of T00, one of T29 with a thin role
BACKS = [
    {"gsis_id": "00-0099001", "player_name": "Lead Back", "team": "T31", "proj_carries": 16.4, "proj_targets": 2.1,
     "carries": 92, "short_yardage_carries": 9, "targets": 9},
    {"gsis_id": "00-0099002", "player_name": "Pass Back", "team": "T31", "proj_carries": 5.2, "proj_targets": 4.8,
     "carries": 31, "short_yardage_carries": 1, "targets": 27},
    {"gsis_id": "00-0099003", "player_name": "Grinder Back", "team": "T00", "proj_carries": 13.0, "proj_targets": 1.0,
     "carries": 101, "short_yardage_carries": 10, "targets": 6},
    {"gsis_id": "00-0099004", "player_name": "New Back", "team": "T29", "proj_carries": 9.0, "proj_targets": 1.0,
     "carries": 4, "short_yardage_carries": 0, "targets": 1},
]


def usage() -> pd.DataFrame:
    rows = []
    for w, k in (("last6", 1.0), ("season", 1.5)):
        for b in BACKS:
            c = int(b["carries"] * k)
            rows.append({"season": SEASON, "target_week": WEEK, "team": b["team"], "window_key": w, "gsis_id": b["gsis_id"],
                         "games_with_carry": 6 if w == "last6" else 9, "carries": c,
                         "short_yardage_carries": int(b["short_yardage_carries"] * k), "stuffs": c // 6,
                         "last_week_with_carry": 9, "targets": int(b["targets"] * k),
                         "team_games": 6 if w == "last6" else 9, "team_carries": 150 if w == "last6" else 225,
                         "team_short_yardage_att": int(12 * k), "carry_share": c / (150 if w == "last6" else 225),
                         "short_yardage_share": int(b["short_yardage_carries"] * k) / int(12 * k)})
    return pd.DataFrame(rows)


def projections() -> pd.DataFrame:
    return pd.DataFrame([{"gsis_id": b["gsis_id"], "team": b["team"], "proj_carries": b["proj_carries"],
                          "proj_targets": b["proj_targets"]} for b in BACKS])


def kickoffs() -> pd.DataFrame:
    return pd.DataFrame([{"game_id": f"2026_{WEEK:02d}_{a}_{h}", "home_team": h, "away_team": a,
                          "kickoff_at": pd.Timestamp("2026-11-15T18:00:00Z")} for h, a in GAMES])


def fake_query(sql: str, params=()) -> pd.DataFrame:
    """Stands in for league_lab_api.db.query: answers the run matchup's reads by the relation the SQL names."""
    if "mart_rb_run_unit_window" in sql:
        return units()
    if "mart_rb_run_matchup" in sql:
        return matchups()
    if "mart_rb_run_player_window" in sql:
        return usage()
    if "mart_player_week_projections" in sql:
        return projections()
    if "dim_game" in sql:
        return kickoffs()
    if "dim_player" in sql:
        b = next((x for x in BACKS if x["gsis_id"] == params[0]), None)
        return pd.DataFrame([{"player_name": b["player_name"]}] if b else [], columns=["player_name"])
    if "dim_team" in sql:
        return pd.DataFrame(columns=["team_abbr", "team_name", "team_nick"])
    raise AssertionError(f"unexpected query: {sql[:80]}")
