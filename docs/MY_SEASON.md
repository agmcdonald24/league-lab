# My Season — what changed your season? (MS-1, Release 1)

The build brief is Andrew's upload ("ISAF · What changed your season?", 2026-12-19; not in the repository). This file is
the contract the code keeps. Release 1 ships two story families end to end: the **lineup replay** (redraft and dynasty)
and the **rookie contribution** + **lineup depth** stories (dynasty). Grades, trade branches, schedule swaps and
"always start" policies are Release 2/3 and are not built.

## Acceptance examples (verified against live Sleeper on 2026-12-19, never committed)

* League of Scrubs (10 teams, 1QB, half PPR, 4 playoff places), the 7–7 team (roster 2): 7–7, 1,697.12, 5th. Week 8
  Brissett 4.46 → Mahomes 25.44 (130.66–132.50 L → 151.64–132.50 W); week 10 Love 11.80 → Mahomes 35.42
  (133.50–141.48 L → 157.12–141.48 W). Both: 9–5, 1,741.72, 4th; the two opponents 9–5 → 8–6 and 6–8 → 5–9.
  Either alone: 8–6, outside the cut.
* Forever Unclean Dynasty (12 teams, Superflex, full PPR + bonuses, 6 places), the 7–7 team (roster 12): 7–7, 1,751.50,
  5th. 2026 rookie draft, picks made by roster 12: 1.04 Lemon 2/16.8, 1.10 Coleman 6/119.5, 2.03 Boston 3/16.3,
  3.03 Randall 0/0, 4.03 Heidenreich 0/0 → 11 starts, 152.6, Coleman 78.3%. Kittle + Likely started together in
  weeks 6, 7, 9–14 (8).

Fixtures are synthetic (`api/tests/fixtures/make_my_season_fixtures.py`, test leagues `9000000000000000031` redraft and
`9000000000000000041` dynasty). The real numbers are checked by `scripts/my_season_acceptance.py <dir>` against a local
download that is never committed.

## Modules

| Module | Owns |
| --- | --- |
| `src/league_lab/replay.py` | Pure. The immutable regular-season baseline, legal single swaps, a replay of a bounded list of swaps (both sides of each matchup, the whole table, seeds), the one/two-week search. |
| `src/league_lab/roster_stories.py` | Pure. The rookie class by selecting roster, starts and starting points per week; the most-used same-position pair and the removal re-seat (historical ceiling). |
| `src/league_lab/my_season.py` | Pure. Story assembly: lead + up to three links, headlines generated from computed facts, the format label, the postseason state. |
| `api/league_lab_api/my_season.py` | `GET /api/recap/mine`, `POST /api/recap/replay`. Fetches once per baseline (own cache region `my_season`, keyed league + season + revision); the shared `/api/recap` object is untouched. |
| `web/src/routes/Recap.svelte` + `web/src/components/season/*` | The My Season / League switch (`view=mine`), the lead story, the replay, the rookie class, the depth chain, All weeks, How this works, share. |
| `web/src/components/season/SeasonStoryCard.svelte` | The compact reusable story card (My Week and anywhere else): headline, ≤3 figures, one action link. |

## Rules (Release 1)

* **Baseline.** Weeks `< playoff_week_start` with a `matchup_id`, final only (`week ≤ last_scored_leg`, and the season's
  `leg` past it or the league in `post_season`/`complete`). A team score is `custom_points` when Sleeper carries one, else
  `points`. Byes (no `matchup_id`), ties, negative and zero scores are kept. Median game when
  `settings.league_average_match == 1` (each team also plays the week's median). Seeds: wins (ties count ½), then points
  for; divisions or any other seeding rule Sleeper does not let us read → the result carries the named assumption
  "wins, then points for". An exact tie at the cut after both keys → no seed claim (`seed: null`, `reason: "tie_at_cut"`).
  Revision = a hash of every (week, roster, score, starters, players_points) used.
* **Arithmetic.** `Decimal(str(v))` everywhere a score is compared; the JSON carries floats rounded to 2.
  Replayed score = official score + incoming − outgoing. A team score with `custom_points` that differs from the sum
  of its starters' points: an additive adjustment when `custom_points − Σ starters_points` is kept on replay
  (`adjustment`), and the week is marked `adjusted`.
* **Swaps.** One starter out, one player from that week's roster (`players − starters`) in. The new starter set must
  fit the league's slots (`lineup.slot_eligibility`); other starters may move between FLEX/Superflex slots (the
  re-seat is returned). IR/taxi players (`reserve`/`taxi` on the week's roster when known) are excluded. Sleeper keeps no
  history of game locks or availability, so every swap is `availability: "assumed"` ("Assuming the swap was available")
  unless a stored kickoff record verifies it (none do yet). Missing player points → the swap is skipped and the gap named.
* **Search.** For each regular-season loss of the roster, every single swap that turns it into a win (or tie). Then
  singles, then pairs in distinct weeks. Rank: made the playoffs (from out) → wins gained → fewest changes → total points
  gained → earliest weeks → player ids. Every qualifying alternative is returned (`n_solutions`); "one way in" when
  there is more than one. None → "No one- or two-week swap found", with the scope searched.
* **Hindsight only.** Every replay is labelled **Hindsight** (actual scores). "At kickoff" needs forecasts captured
  before lock; Release 1 says "Pregame comparison unavailable".
* **Rookie class.** The season's rookie draft (`draft_intel.draft_kind == "rookie"`); a selection belongs to the
  roster that made it (`picks[].roster_id`), whatever slot it was. Pick label `round.slot` (`1.04`). The original owner
  of the slot from `draft.slot_to_roster_id`; this roster's own original slots that another roster used are listed
  apart. Starts: weeks (regular season, final) where the player is in `starters` for this roster, any slot;
  starting points = `starters_points` at his index; rostered points = his `players_points` while on this roster.
* **Depth.** The same-position pair started together most often (≥ 3 weeks) counting only weeks where at least one of
  the two sat outside his own position's slot (FLEX, Superflex…) — two WRs in the two WR slots are the lineup, not a
  depth question (on the real dynasty roster the plain rule picks a WR pair over Kittle + Likely). Tie → the pair with
  the older member, then ids; older = earlier `birth_date`, then more `years_exp`. Removing the older one: the other
  starters stay and may only slide, the best eligible bench player enters (`lineup.replacement_chain` re-seats):
  **Historical ceiling** = actual − his points + the entrant's. `lost` can be negative (the bench outscored him in
  hindsight), and the copy says so. When Sleeper's `slot_to_roster_id` is null (it is on the real league), the slot's
  original owner comes from `draft_order` through the rosters' owners.

## `GET /api/recap/mine?league=&team=`

Sleeper only (others: `available: false, reason: "provider"`); no team → 400-free `available: false, reason: "no_team"`.

```jsonc
{
  "league_id": "…", "season": 2026, "roster_id": 2, "available": true,
  "team": {"roster_id": 2, "team_name": "…", "avatar": "…|null", "wins": 7, "losses": 7, "ties": 0,
           "points_for": 1697.12, "standing": 5, "seed": null, "made_playoffs": false,
           "postseason": "eliminated" | "alive" | "champion" | "out" | "unknown" | "regular_season"},
  "format": {"teams": 10, "qb": "1QB" | "Superflex", "ppr": 0.5, "bonuses": false, "kind": "redraft" | "dynasty" | "keeper",
             "playoff_teams": 4, "label": "10 teams · 1QB · half PPR · 4 playoff spots"},
  "baseline": {"revision": "sha…", "weeks": [1, …, 14], "through_week": 14, "tiebreak": "wins, then points for",
               "assumptions": ["…"], "coverage": {"weeks_with_lineups": 14, "weeks_missing": []}},
  "lead": Story | null,
  "more": [Story],                        // at most 3
  "lineup": LineupStory,                  // available: false + reason when nothing to say
  "rookies": RookieStory,
  "depth": DepthStory,
  "weeks": [WeekLineup]                   // All weeks: every regular-season week of this roster
}
```

`Story = {key: "lineup" | "rookies" | "depth", headline, figures: [{label, value}] (≤3), tags: [string],
caveat: string | null, action: {label, story}}` — copy generated from computed facts.

`LineupStory = {available, reason?, words?, label: "Hindsight", scope: "…", solution: Solution | null,
alternatives: [Solution] (≤10, ranked), n_solutions, replay: ReplayResult | null}` where
`Solution = {swaps: [{week, out_id, in_id}], qualifies: bool, wins_gained, points_gained, availability}` and `replay` is
the lead solution already replayed (the page needs no POST to open).

`WeekLineup = {week, opponent: {roster_id, team_name}, points, opponent_points, result, adjusted: bool,
starters: [Slotted], bench: [Slotted]}` with `Slotted = {player_id, name, position, nfl_team, slot | null, points | null,
eligible_slots: [string], reserve: bool}`.

`RookieStory = {available, reason?, season, draft_id, basis, rows: [{pick, round, slot, pick_no, player_id, name,
position, original_roster_id, original_team_name, via_trade, starts, starting_points, rostered_points,
weeks: [{week, on_roster, started, slot, points}]}], totals: {selections, starts, starting_points},
top: {player_id, share} | null, own_picks_elsewhere: [{pick, selected_by_roster_id, team_name, player_id, name}]}`.

`DepthStory = {available, reason?, label: "Historical ceiling", pair: {older: P, younger: P}, weeks_together: [int],
removed_id, weeks: [{week, actual_points, ceiling_points, lost, chain: [{player_id, name, from_slot, to_slot}],
words}], totals: {weeks, lost}}`.

## `POST /api/recap/replay`

Body `{league, team, season, revision, swaps: [{week, out, in}]}` (at most 8 swaps; ids are strings). Read-only: never
writes to Sleeper. Errors: `409 {code: "stale"}` when the revision is not the baseline's; `422 {errors: [{index, code,
words}]}` for a cross-league id, a duplicate week/player, an outgoing non-starter, an incoming non-roster player, an
illegal slot fit, missing points. An empty list reproduces the baseline exactly.

`ReplayResult = {revision, label: "Hindsight", availability: "assumed" | "verified", assumptions: [string],
actual: Line, replay: Line, cut: 4, changed_roster_ids: [int], standings: [{roster_id, team_name, is_you, actual: Line,
replay: Line, moved}], weeks: [{week, opponent: {roster_id, team_name}, actual: {points, opponent_points, result},
replay: {points, opponent_points, result}, changes: [{out: Slotted, in: Slotted, reseat: [{player_id, name, from_slot,
to_slot}]}]}], summary}` with `Line = {wins, losses, ties, points_for, points_against, standing, seed, made_playoffs}`.

## Route

`/recap?league=…&team=…&view=mine&story=lineup|rookies|depth&weeks=8,10` (the toggles in the URL, so Back restores
them). Without `view=mine` the screen is the League recap it always was; `view=mine` with no team falls back to League.
No new navigation item.

## As built (2026-12-19) — differences from the shapes above

* Slot labels are numbered (`RB1`, `WR2`, `FLEX1`, `SUPER_FLEX`, `BN`), in `slot`, `eligible_slots` and re-seats; the
  web strips the number for display.
* `ReplayResult.summary` is `{words, wins_gained, points_gained, made_playoffs_changed}`; `assumptions` names the swap
  count ("Assuming both swaps were available"). `changed_roster_ids` lists every team whose line or standing moved
  (a team can move on standing alone). `moved` = actual standing − replay standing (positive is up).
* Extra fields: top-level `league_name`, `method_version`, `pregame`, `on_demand`; `team.postseason_words`;
  `Solution.line` and `details[]`; `Line.reason` (`tie_at_cut`, `tied`); `WeekLineup.median_result`, `adjustment`,
  `has_lineup`; per replay week `changed`, `median_result`; `rookies.coverage`, `words`, `top.name`,
  `top.starting_points`; `depth.pair.older_basis`, `depth.weeks[].removed_points`, `enters`, `chain[].kind`.
* `P` (depth) = `{player_id, name, position, nfl_team, birth_date, years_exp, age_at}`.
* `lineup.alternatives` = the ranked solutions after the lead (qualifying first), at most ten; `n_solutions` counts the
  qualifying ones. The search covers head-to-head losses only, keeps each loss's 40 biggest flips (`truncated`).
* Standings: exact ties share a place; points for / against are head-to-head games (a bye's points are not counted).
  Median game: the mean of the two middle scores; equal to it is a tie.
* Route parameters beyond `weeks=`: `sol=<index>` (the chosen way in) and `add=week:out:in,…` (the manager's own swaps).
* The depth story is shown for dynasty leagues only (`format.kind == "dynasty"`); the API still returns the block.
