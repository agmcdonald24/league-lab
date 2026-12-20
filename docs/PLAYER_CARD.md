# The player card's Overview — contract (ISAF player profiles, revision 2)

The brief (Andrew's upload, 2026-12-19, not in the repository) asks every NFL player's Overview — the drawer and the
full page — to open with: a short identity header, his film (the full embedded player, visible on the first render),
one roster decision, the forecast, one usage comparison with a takeaway, then follow-ups on demand. This file is the
contract between the API (`GET /api/player/{gsis}`) and the web Overview. Old fields stay while consumers migrate.

## New fields on `GET /api/player/{gsis}?league=&team=`

All new fields are optional: the web keeps a fallback when one is missing or `null`. Business logic never parses
display copy; display copy is built from the typed facts below by deterministic templates.

### `decision` — what ISAF says about him for this team this week (null: no league / no week)

```jsonc
{
  "state": "open" | "locked" | "no_week",          // locked: his game has started (swaps closed)
  "ownership": "mine" | "other_team" | "free_agent" | "none",
  "owner_team": "Shake & Bake" | null,               // other_team only
  "sleeper": {                                       // where he is in the SUBMITTED lineup (Sleeper / the platform)
    "known": true,                                   // false: lineup unavailable
    "slot": "WR2" | "BN" | null,                     // the slot label as My Week prints it ("FLEX", "SF", "RB1"); BN = bench
    "platform": "Sleeper",
    "words": "Sleeper · Bench"                       // "Sleeper · WR2", "Sleeper · RB2 · Locked", "Lineup unavailable"
  },
  "call": {
    "kind": "start" | "keep" | "bench" | "locked" | "add" | "compare" | "none",
    "slot": "WR2" | null,                            // the slot ISAF puts him in (null: bench / not his)
    "headline": "Start Washington at WR2",
    "reason": "On your Sleeper bench. Start him over Pat Bryant and review the FLEX change."
  },
  "changes": [                                       // My Week's COMPLETE set of slot changes for the action he is in
    { "slot": "WR2", "in": {"gsis_id": "00-0038606", "name": "Parker Washington"},
                     "out": {"gsis_id": "00-0040134", "name": "Pat Bryant"} },
    { "slot": "FLEX", "in": {"gsis_id": "00-0041368", "name": "Harrison Wallace III"},
                      "out": {"gsis_id": "00-0037838", "name": "Isaiah Likely"} }
  ],
  "gain": 2.04 | null,                               // the whole action's projected gain (never one swap's share)
  "comparison": {                                    // one same-slot comparison (null when none)
    "kind": "same_slot" | "flex" | "superflex",
    "slot": "FLEX",
    "me":    {"gsis_id": "…", "name": "Parker Washington", "proj": 8.62},
    "other": {"gsis_id": "…", "name": "Jonah Coleman", "proj": 13.36},
    "margin": 4.74                                   // other − me, unrounded (positive: the other projects higher)
  },
  "chain": {                                         // projection-only replacement chain (null when it cannot be shown)
    "hypothetical": true,
    "loss": 5.21,                                    // the best lineup's projected loss without him, unrounded
    "moves": [ {"gsis_id": "…", "name": "Ollie Gordon II", "from": "FLEX", "to": "RB"},
               {"gsis_id": "…", "name": "Harrison Wallace III", "from": "BN", "to": "FLEX"} ],
    "differs_from_suggestion": true                  // the availability-aware suggestion differs (e.g. Gordon questionable)
  },
  "action": { "kind": "review_changes" | "compare" | "my_week" | null, "label": "Review both changes",
              "href": "/?league=…&team=…" | null },
  "lock": { "kickoff": "2026-12-20T18:00:00+00:00", "words": "before Sun 1:00 PM ET" } | null,
  "source": { "at": "2026-12-20T01:35:45Z", "revision": "…" | null }
}
```

Rules (the brief § 3, steps 1–2, 5):
* The call is My Week's availability-aware suggestion (`myweek.build_actions` on the same roster context), never
  `MW.lineup`'s projection-only order. `margin_vs` alone never establishes a direct swap.
* `changes` lists every slot change of the one action he belongs to; `gain` is that action's, not one swap's.
* `chain` is the projection-only lineup without him; label it hypothetical. Suppressed when the moves cannot be
  derived. When it differs from the suggestion, the suggestion leads.
* Locked: no swap actions, `call.kind = "locked"`, `headline = "Locked in your RB2 slot"`.
* A free agent: `call.kind = "add"` only when an add was evaluated, else `"compare"`. Another team's player: never
  "start".
* No probability is invented from two projections.

### `forecast` — the three numbers under the call

```jsonc
{ "proj": 11.04 | null, "p25": 5.0 | null, "p75": 16.0 | null,   // the existing 25th / 75th percentiles
  "pregame": false,                                               // true once his game has started (a historical estimate)
  "season_ppg": 16.9 | null, "season_games": 10,                  // this league's scoring, games he played
  "scoring": "PPR" }
```

### `evidence` — one usage comparison and one takeaway (null: nothing supported)

```jsonc
{
  "through_week": 11,                         // the last week in his recent window (say "Through Week 11")
  "games_earlier": 8, "games_recent": 2,
  "weeks_recent": [10, 11],
  "rows": [                                   // 2–3 rows, the position's most relevant supported metrics
    { "metric": "targets", "label": "Targets", "unit": "per_game" | "pct",
      "earlier": 6.9, "recent": 13.0, "flag": true }          // flag: the one change the thresholds call (at most one)
  ],
  "headline": "Fewer chances as a receiver" | null,           // short title when a change is flagged
  "takeaway": "ISAF projects 6.9 targets at Houston, well below his two-game average.",
  "stale": false,                              // true: his latest data ends before last week (no "current" trend)
  "link": { "tab": "usage", "label": "See targets by game" }
}
```

Built from `league_lab.roles.role_change` (its thresholds decide `flag`), the projected stat line and the template
table in the brief § 3. RB: carries, targets, red-zone touches. WR/TE: targets, red-zone touches, snap share.
QB: attempts, rushing attempts, red-zone opportunities where supported. A metric the feed lacks is omitted, never 0.

### `game` — the identity header's kickoff line

```jsonc
{ "week": 15, "opponent": "HOU", "opponent_name": "Houston", "home": false,
  "kickoff": "2026-12-20T18:00:00Z" | null, "kickoff_words": "Sun 1:00 PM ET" | null,
  "state": "pre" | "live" | "final" | "bye" }
```

### `matchup_line` — "Houston allows the 19th-most fantasy points to WRs." + `basis` ("Half-PPR reference")

## Web (Pass B)

* One shared top in the drawer and the full page: identity header (headshot, name, position, team, opponent,
  kickoff with time zone or game state, critical status by the name; league + scoring + week once) → the full film
  embed (FilmLead, no Watch button under it, one credit line: creator · game · YouTube) → the decision (Sleeper slot
  and the ISAF call, one primary action) → forecast (projected · middle 50% · season PPG) → evidence (three-row
  table, one takeaway) → follow-ups (Review both changes / See the replacement chain / Compare with X, Matchup,
  News, Dynasty value) behind expanders. Every existing research section stays reachable (Usage, Game log, Film,
  News tabs; the full page below the top).
* No `decision` from the API (an older deploy, no league): fall back to `roster_line` words, never to "Starts for you".
