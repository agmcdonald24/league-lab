# Interfaces between packages

What one package builds for another to read, in the shape the readers code against. Each section is owned by the
package that builds it; a change to a shape is announced here first.

## IN-3 — matchup context and the matchup board (Wave I-N, 2026-10-06; `api/league_lab_api/matchup_board.py`)

### `matchup_context(season: int, week: int, gsis_ids: list[str] | None = None) -> dict[str, dict]`

Read by DFS (IN-4) and the home (IN-1). Import it lazily and treat any failure as "not available":

```python
try:
    from .matchup_board import matchup_context
    ctx = matchup_context(season, week, ids)      # {} when the marts or the week are missing
except Exception:
    ctx = {}
```

```text
gsis_id -> {"opponent": "KC", "home": bool | None,
            "defense": {"tone": "favorable" | "neutral" | "difficult" | None, "tough_rank": int | None,
                        "n_ranked": int | None, "words": str | None},          # defense vs his position
            "cb": {"tone": None,                     # always None since the Wave I-O fix round: the corner moves nothing
                   "certainty": "likely" | "unclear" | "no call",
                   "corner": str | None, "corner_rank": int | None, "shutdown": bool,
                   "tier": "shutdown" | "solid" | "target" | None,   # his quarter: top / middle half / bottom
                   "words": str | None} | None,               # wide receivers only: the corner's sentence
            "tone": same | None,          # the defense's tone alone
            "words": str | None}          # the defense's sentence, a screen prints it as it is
```

* **Who is in it**: every QB / RB / WR / TE with a game in `week` (the week's projection rows, plus every receiver the
  cornerback mart lists), or only the `gsis_ids` asked for that are among them. A player on a bye, or without a row, is
  absent — say "matchup: not available here", never a neutral read.
* **Scoring-free**: `tough_rank` 1 = the defense that gives up the fewest points to the position (one scale for every
  league, `mart_defense_vs_position_current`); `corner_rank` 1 = the corner hardest to throw on (of `cb_n_ranked`,
  two seasons). `cb` is `None` for TE / RB / QB; for a WR without a call it is `{"certainty": "no call", "tone": None,
  "corner": None, "corner_rank": None, "shutdown": False, "words": "no corner call: …"}` — also when a corner the call
  names is not expected to play (the availability overlay): "no corner call: X, named on his side, is not expected to
  play".
* **`tone`** (changed in the Wave I-O fix round, mb1.1): **the defense's tone alone**. IO-1 graded the corner calls
  (2,190 called receiver-games, as-of ranks): a likely shutdown corner −0.39 points against the rest (−1.39 to +0.72),
  a likely easy corner −0.02 (−1.11 to +1.22) — no measurable effect — so the corner is information (`cb.corner`,
  `corner_rank`, `tier`, `certainty`, `shutdown`, `cb.words`) and colours, filters and words nothing; `cb.tone` is
  always None and `words` is the defense's sentence. No defense read, no tone. DFS's graded corner chip can read the
  quarter from `cb.tier` (it read `cb.tone`). METRICS § "Matchups for everyone".
* **In the projection?** The defense against the position is (the projection's opponent features); the corner is not.
  A screen that shows the corner says "not in the projection" (`matchup_board.projection_words()`: the inputs, then
  IO-1's graded sentence from `context_record.summary()` when the record exists).
* **Cost**: a few cached queries per (season, week), kept 10 minutes in the `matchup_week` memory region (apart from the per-scoring boards' `matchup_board`); ~170 ms
  cold, ~6 ms warm. Each call returns its own copy. Never raises.

### `GET /api/matchups/board`

`?league=&position=WR|TE|RB|QB&q=&game=&tone=&sort=&limit=&offset=&show=to_play|all` (IO-4: `show`, `game_state`, a
real league's own defense rank) (the `research` bucket; a reference key answers
without ownership, a house or on-demand league adds `rostered_by_roster_id` / `rostered_by_team`).

```text
{league_id, league_name, season, week, position, q, game, tone, sort, limit, offset, scoring,
 projection_words, tone_words, position_note, rank_note,
 total,                                  # rows matching the filters (before paging)
 counts: {favorable, neutral, difficult, none},   # at the position, before the game / q / tone filters
 games: [{game_id, home, away, kickoff_at}],
 rows: [{gsis_id, player_name, position, team, headshot_url, report_status, opponent, is_home, kickoff_at, game_id,
         proj_points, p10, p25, p75, p90, [rostered_by_roster_id, rostered_by_team],
         context: <matchup_context's entry>, cb_detail: {n_ranked, certainty_words, history, named: [...]} | null,
         matchup_evidence: <research.matchup_evidence> | null}],   # UH-2: .defense_out = <league_lab.defense_out.line> | null (QB / WR / TE)
 notice?: "The regular season is over." | "This week's matchups arrive with the next data refresh."}
```

Defaults: `position=WR`, `sort=projection` (else `tone`: favorable first; `corner`: the easiest corner first), `limit=25`
(1–100), `offset=0` (0–5,000). `q`: 2–40 characters, a name as text. `game`: a `games[].game_id`. `tone`:
favorable / neutral / difficult / none. A bad parameter is 400 with the words; an unknown league 404. The home's
"Matchups to target this week": `?league=ref:half&sort=tone&tone=favorable&limit=5`.

## The league's rules on the team hub and the trade card (2026-12-16; `api/league_lab_api/decisions.py`)

`league_rules(league_id, is_house, sleeper_league=None)` → `{league_type, trade_deadline (week | None), waiver,
platform ("sleeper" | "mfl")}`; never raises, unknown stays `None` (`ii1_rules(ctx)` wraps it). **`GET /api/team`**
carries it as `rules` (additive; the hub's `week` is the week to compare the deadline with). **`POST
/api/trades/evaluate`**'s `card` carries `rules` with `this_week` added (the same facts `card.legal.notes` put in
words). The web reads them through `lib/decisions.tradeDeadline()`; a recorded answer without `rules` still shows a
passed deadline from the card's legal note. MFL: the deadline is not read (said on the card), never "passed".

## The league screens' additive fields (2026-12-26)

* **`GET /api/ros?view=outlook`** · `no_projection: [{sleeper_id, player_name, position}]`: your rostered players the
  rest-of-season board has no row for (no gsis id yet).
* **`GET /api/league/week-odds`** · `games[].label: string | null`: what a playoff week's game is ("Playoff final",
  "3rd-place game", "Consolation"). Leagues the nightly loads only; `null` for the others and in the regular season.
* **`GET /api/recap`** · `mvp.top[].split: [{roster_id, team_name, points}] | null`: the teams a player scored for, the
  biggest first; `null` when it was one. `roster_id` / `team_name` stay the biggest share's.
* **`GET /api/waivers`** · `free_agents[].game_started: bool`: his game this week has kicked off by the league's clock.
* **After the league's final** (METRICS § "The last week that counts"): `/api/waivers` and `/api/team` answer `week: null`
  with a `notice`; `/api/trades/*` and `/api/ros?view=outlook|upgrades` answer 409 with the sentence as `detail`.
