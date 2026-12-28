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
  "alternative": {                                   // MR-1: who to compare him with, locks kept (null: not worked out)
    "status": "found" | "none",                      // none: nobody eligible can take his spot (or he theirs)
    "player": {"gsis_id": "…", "name": "Harrison Wallace III", "proj": 10.06} | null, "slot": "FLEX" | null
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
  "beyond": null | { "metric": "snap_share", "label": "Snap share", "unit": "pct", "earlier": 0.67, "recent": 0.53, "flag": true },
                                              // MR-1: the named change when no row above shows its metric (a back's snap share)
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

## As built (API)

Pass A, 2026-12-20. Logic: `api/league_lab_api/player_decision.py` (pure functions); reads: `player.overview_blocks`
(inside `player.player_card`, both the house and the on-demand path) and `player.decision_block` (the route, after
`roster_line`); tests: `api/tests/test_player_decision.py`. Every block is wrapped: a failure logs and sends `null`.
All old fields (`roster_line`, `reasons`, `why`, …) are unchanged.

Deviations and precisions against the contract above:

* **My Week's actions carry their pairs as data** (additive on `GET /api/my-week` too): each `actions[]` /
  `more_actions[]` item of kind `change` gains `pairs: [{in, out, slot}]` (roster keys; `slot` = where the incoming
  player starts in the final lineup, else the outgoing player's submitted slot; `[]` for `close`). `decision.changes` is
  built from it — never from the sentence. Open-spot and left-the-roster actions have no `pairs`.
* `decision` is `null` for the reference league (no league), when `week` is null, and when the roster context is
  unavailable. `state` is `open` | `locked` (`no_week` is never sent: the block is `null` instead).
* `sleeper` is always an object. Not his team: `{known: false, words: "On Shake & Bake"}`; a free agent: `"Free agent"`;
  not in the pool: `"Not in this league"`. On his team: the slot is the provider's code numbered in the provider's own
  order when the lineup has more than one ("RB2", "FLEX2", "Superflex"); `"BN"` on the bench (`"IR"` / `"Taxi"` for those
  roster spots); a nightly-only copy (who starts, not where): `slot: null`, words `"Sleeper · In your lineup"`.
* `call.kind` usage: `bench` also for a player who cannot play (bye / out / IR: the headline leads with the replacement
  when he is in the submitted lineup — "Start Rattler in his Superflex spot"); `compare` also for a difference My Week
  does not act on (under half a point: "Close call at WR"); `none` for another team's player ("Rostered by X") and a
  player missing from the lineup data. `call.reason` may be `null`.
* `comparison.margin` = other − me (negative: he projects higher). For `start`/`bench` it is the paired player; for a
  bench player the lowest-projected unlocked starter of the suggested lineup in a slot he may fill (`kind` from that
  slot's type). `comparison.slot` is the label without its number ("FLEX", not "FLEX2").
* `chain.moves[].from` / `to` are slot labels without numbers ("FLEX" → "RB"); `"BN"` = the bench. `chain.loss` is the
  stored margin unless a lock since the solve moved it (`cards.chain_cost`, the card's own rule).
  `differs_from_suggestion` = a chain player is in one of My Week's injury-tiebreak swaps. `chain` is sent only on a
  `keep` / unknown-lineup `start` call.
* `action.href`: `review_changes` / `my_week` → `/?league=…&team=…`; `compare` → `/compare?a=<other>&b=<him>&league=…&team=…`.
* `lock` is `null` once locked; for a player in an action it is the action's own lock (its first unlocked kickoff).
* `source.at` = when the submitted lineup was read (else the availability overlay's check time); `source.revision` =
  the roster context's build time (`as_of_build`).
* `forecast.scoring` = the league's `scoring_label`; `proj` is `0.0` with `p25`/`p75` `null` when the availability gate
  says he sits (the card's own `proj_points` rule).
* `evidence` is `null` when `role_change` says too early (thin sample), for K / DEF, and when no row is supported.
  `rows[].recent` / `earlier` are unrounded floats; snap share is a fraction (0–1, `unit: "pct"`). QB rows are rushing
  attempts (`metric: "carries"`), red-zone touches and snap share — pass attempts are not in `role_change` (omitted).
  `stale` (through_week < decision week − 2): `headline: null`, takeaway "Through Week N: no later games of his in the
  feed." Steady: takeaway "His role has held steady over his last two games.", `headline: null`.
* `game.state`: `pre` until the card's lock; then `final` when `dim_game.is_final`, else `live`; `bye` when his team has no
  game that week. `kickoff` is ISO UTC; `kickoff_words` "Sun 1:00 PM ET".
* `matchup_line` = `{words, rank, of, opponent, position, through_week, basis}` from `matchup_evidence.history`
  (`rank_most`); `basis` is the reference league's scoring label + " (reference)", e.g. "League of Scrubs scoring
  (reference)" — not "Half-PPR reference" (the reference league's name is what the data carries). `null` for K / DEF
  or no history.

## Usage: the backfield split (running backs; bs1.0)

`GET /api/player/{gsis}/backfield?season=&mode=team_weeks|appearances|return|split&week=&back=` (docs/METRICS.md § "The
backfield split" has every definition). NFL-wide: no league, no roster in it; the `read` bucket; `private, max-age=120`;
400 for a bad parameter or a split the season cannot make, 404 for an unknown id. Not a back, no team, or no completed
game: 200 with `{available: false, why}`.

```jsonc
{ "available": true, "gsis_id": "…", "player_name": "…", "position": "RB", "season": 2026, "team": "DEN",
  "mode": "return", "choice": {"week": 13, "back": "00-…"}, "through_week": 15, "split_weeks": [2, 3, …],
  "sides": { "before": {"weeks": [8, 9, 11, 12], "team_games": 4, "played": 4, "weeks_played": […],
                        "not_played": [{"week": 9, "status": "inactive", "words": "Inactive"}]}, "after": {…} },
  "metrics": [ {"key": "rush_share", "label": "Rushes", "of": "of team rushes",          // the games he played
                "before": {"num": 67, "den": 110, "share": 0.609, "games": 4, "weeks": […], "unknown_weeks": []},
                "after": {…}, "delta_pp": -9.7, "delta_words": "−9.7 pp", "small": false} ],
  "small": false, "small_words": null, "summary": ["Rushes: 67 of 110 team rushes in Weeks 8, 9, 11, 12, …"],
  "backs": [ {"gsis_id": "…", "player_name": "…", "is_him": true, "before": {…side}, "after": {…side},
              "metrics": […]} ],                                                          // every team game of the range
  "games": [ {"week": 10, "status": "bye", "words": "Bye"}, … ],
  "returns": [ {"gsis_id": "…", "player_name": "…", "week": 13, "previous_week": 7, "missed": 4, "before": […], "after": […]} ],
  "notes": ["…what the ranges leave out, in words"] }
```

Web: `components/card/BackfieldSplit.svelte`, a chunk of its own (`lazy.ts` `backfieldSplit`), on the drawer's Usage tab
(under the ratings) and the page's Usage block (under "His role by week"), for position RB. Order: the ranges to pick → the
two ranges (weeks, "Played 3 of 3", the missed weeks by status) → his table → every back over the same games (one measure
at a time) → "Game by game" and "How to read this", closed. Rules: a change is in the plain ink, never green or red; no
arrow; no word for why; a dash for unknown. The Role section and the usage tiles compare other games (his last 2 against
all earlier; his last 3 against the season): "How to read this" says so. A server without the route (404) shows nothing.
