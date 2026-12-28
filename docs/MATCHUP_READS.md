# Matchup reads — contract (MR-1)

The brief (Andrew's upload, 2026-12-28, not in the repository) asks the first screen of In the Trenches and WR vs CB to answer
three questions: what matters, does it change my decision, what should I check. Display only: no projection, call, tone or rank
changes, and no number here is new.

## First screen, in order

1. **Header** (`GameHead`): stadium, player, opponent, kickoff, projection and "Middle 50%" (the card's p25 to p75). An end
   missing: no range. The wider range is lower down, as "Middle 80% of outcomes". Started or final: "Pregame proj.".
2. **Takeaway** (`read/Takeaway`): one sentence, its numbers, one limit.
3. **One next step** (`stepOf`), then the line in one note (In the Trenches), then jumps to the evidence. A jump never
   touches the address.
4. **Two blocks**: his role; the run defense or the corners. Field, depth, backfield, plays, sources stay below.

## Where each thing comes from

| Shown | Source | Rule |
|---|---|---|
| projection, range, usage, roster call | `GET /api/player/{gsis}` | only when season, week and opponent match (`cardFits`); usage only when `through_week` is before this week (`usageOf`) |
| the line, the run rates | `GET /api/matchups/trenches/{game_id}` | drawn without waiting for the card |
| the corners | the board's row | two corners keep two ranks; no rank is "Unranked" |

* `web/src/lib/next/matchupRead.ts` holds every sentence and is pure.
* A lineup call leads only for the manager's own player before kickoff, in the card's words. Everyone else gets a description.
* **Next step**: `decision.comparison`, else `decision.alternative` (eligible, locks kept); `none` says so; not his player: Compare usage;
  after kickoff: nothing to change.
* **The line**: same five is one sentence. A change names both men and the spot, draws the five once, and says it is not a grade.
* **Two sides that disagree** are said so; neither settles it.
* Another week shows the matchup as it stood, never today's projection.

## Display choices, not tested findings

* Within 2 percentage points of the league reads "average"; under 50 runs, no comparison.
* "Two games are a short sample": the usage window is the card's own.
* No model reads the line's changes or who plays corner. Points allowed are in the projection and are marked so.

## Not done

* The example reads in the prototype were written by hand; nothing here writes a start or sit opinion.
* Usage against past matchups of the same kind would need its own test before it is shown.
