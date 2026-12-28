# The game picture (UH-1): injuries on both sides of the ball, and what they did to fantasy points

2026-12-27. Research only: no projection, lineup or page changes. Definitions: `docs/METRICS.md` § "The game picture".
Evidence files: `docs/evidence/uh1/`. Code: `src/league_lab/game_picture.py`, `scripts/uh/`.

## The questions

Andrew, 2026-12-27: does a running back (or anyone) lose production when his starting line is hurt; is there a boost
when the opposing defense is banged up; does it wash when both are; which lineman; against whom; how much is game
script; and are we leaning on too much history. And: none of it means much in isolation — the whole game has to be on
the table at once.

## The short answers

1. **The defense he faces is where the effect is, and it is a passing-game effect.** With a starting corner missing,
   quarterbacks beat our projection by **1.6 points** (95% interval 0.8 to 2.5), wide receivers by 0.9, tight ends by
   0.6, and the offense outscores its betting total by 1.0. With three or more defensive starters missing: quarterbacks
   +2.4, the team +1.6 over its total. It has the same sign in all three eras (2017–20, 2021–23, 2024–26) and, for
   quarterbacks and team scoring, holds when only players named Out / Doubtful on the pre-game report are counted. The betting line does not fully carry it.
2. **His own line, on its own, still does very little** — the third time this has been tested. One starter out: nothing
   clear for any position (running backs −0.5, interval −1.1 to +0.1). Two or more out: running backs **−1.4** and RB
   run success −2.1 points of rate, on 217 team-games in ten seasons.
3. **Which lineman: the data cannot tell them apart.** Tackle, guard, center, left tackle, right tackle: every interval
   overlaps the others and zero, except one cell (right tackle only, RB −1.3) that sits beside its opposite (left
   tackle only, RB +1.0) and is most likely chance. Runs to the short-handed side were not measurably worse than runs
   to the other side.
4. **Both hobbled: yes, it roughly washes for the passing game.** His line short and their front short: quarterbacks
   +0.1, team +0.1 against the total. Running backs stay a little under (−0.85, not clear of zero).
5. **Who he plays did not change the line's effect.** A short-handed line against a top-third pass rush did no worse
   than against a bottom-third one.
6. **Game script matters, and the model is slightly behind on it.** Players on teams favored by 3.5 or more beat the
   projection (QB +1.3, RB +0.7). The best stack — line whole, their defense two or more short, favored — against the
   worst — line short, their defense whole, underdog — is a gap of **2.5 points for quarterbacks and 1.4 for running
   backs**.
7. **In the model, the whole picture clears the bar at quarterback and nowhere else.** Walk-forward on 2021–2025, added
   to the production model: all 65 inputs improve quarterback ranking in 4 of 5 seasons and error in 5 of 5. Each part
   alone is smaller; his own line alone is a drop again. Running backs, receivers and tight ends: no gain from any
   group. Andrew's point that the parts only work together is what the quarterback numbers show.
8. **It would rarely change a lineup call.** A walk-forward "add 1.4 points per missing corner" adjustment changed 13%
   of close quarterback calls (two starters projected within 2 points) and the changed calls were right 52.8% of the
   time (733 of 1,388). A real 1–2 point effect on an outcome that swings by ±11 points is a small edge, not a rule.
9. **Shorter training history is worse, not better.** See "Is it too much history?" below.

## How to read the tables

One row is one situation compared with its reference situation, over team-games 2017–2026 (4,896 with a published
injury report and a window of earlier games). Every outcome is read against its own season's average. Bold = the 95%
interval excludes zero. 602 comparisons were run and 88 are bold; about 30 would be by chance alone, so a lone bold
cell means little and a row of them in one direction means more.

* **vs total** — the team's points minus its implied total from the closing line (the market's expectation).
* **QB / RB / WR / TE** — fantasy points (reference scoring) minus the production model's out-of-fold projection, for
  players projected as starters (QB 12+, RB 8+, WR 8+, TE 6+), averaged per team-game. The model already saw the
  betting line, the opponent's points allowed, a quarterback change and a missing top teammate.
* **run success / sack rate** — the game's rate minus what the two units' last five games said to expect, in points of
  rate.

A starter is one of the five linemen or eleven defenders with the most snaps over the team's last four games. Missing
= Out or Doubtful on the week's report, on a reserve list, or off the roster.

### His line

| situation (vs no line starter out) | team-games | vs total | QB | RB | WR | TE | run success | sack rate |
|---|---|---|---|---|---|---|---|---|
| 1 line starter out | 1,195 | +0.03 | −0.15 | −0.53 | +0.12 | +0.31 | −0.2 | **+0.3** |
| 2+ line starters out | 217 | −0.10 | −0.37 | **−1.39** | −0.48 | −0.08 | **−2.1** | +0.4 |
| a starter newly out (played last game) | 911 | −0.01 | −0.18 | −0.57 | −0.11 | +0.24 | −0.7 | **+0.4** |
| starters out, none of them new | 501 | +0.04 | −0.19 | −0.85 | +0.28 | +0.29 | −0.1 | +0.1 |

### Which lineman (exactly one starter out)

| situation (vs no line starter out) | team-games | vs total | QB | RB | WR | TE | run success | sack rate |
|---|---|---|---|---|---|---|---|---|
| a tackle | 478 | −0.03 | +0.02 | −0.18 | +0.06 | +0.24 | +0.4 | +0.3 |
| a guard | 520 | +0.13 | −0.06 | −0.79 | −0.02 | +0.15 | −0.3 | +0.1 |
| the center | 197 | −0.08 | −0.79 | −0.72 | +0.58 | +0.91 | −1.1 | +0.7 |
| the left tackle | 244 | +0.14 | −0.09 | +0.95 | −0.10 | −0.52 | +0.5 | +0.3 |
| the right tackle | 228 | −0.12 | +0.30 | **−1.35** | +0.34 | +1.20 | +0.3 | +0.4 |

Run direction: with the left side short and the right whole (473 team-games), success on runs left minus runs right
moved −1.4 points of rate (interval −4.0 to +1.3); right side short (433): −0.5 (−3.0 to +2.0).

### The defense he faces

| situation (vs its reference) | team-games | vs total | QB | RB | WR | TE | run success | sack rate |
|---|---|---|---|---|---|---|---|---|
| 1 defensive starter out (vs none) | 1,652 | **+0.59** | **+0.83** | +0.15 | +0.41 | +0.27 | **+0.8** | −0.2 |
| 2 out | 580 | +0.46 | +0.92 | −0.12 | −0.01 | +0.42 | +0.0 | **−0.4** |
| 3+ out | 211 | **+1.62** | **+2.37** | −0.30 | +1.02 | +0.85 | +1.0 | **−0.7** |
| a defensive lineman out | 626 | +0.43 | +0.56 | +0.01 | +0.33 | −0.07 | +0.2 | −0.1 |
| a linebacker out | 928 | +0.38 | +0.53 | −0.03 | −0.34 | +0.45 | −0.2 | −0.2 |
| **a starting corner out** | 1,029 | **+0.95** | **+1.62** | −0.07 | **+0.85** | **+0.64** | +0.7 | **−0.4** |
| the top corner out | 194 | **+1.44** | +1.52 | −0.35 | +0.65 | +0.09 | +0.1 | **−0.7** |
| a starting safety out | 581 | −0.02 | −0.08 | −0.28 | −0.49 | −0.11 | +0.7 | −0.0 |
| 2+ of the secondary out | 234 | +0.33 | **+1.78** | **−1.19** | +0.70 | +0.78 | −0.7 | −0.3 |
| the top pass rusher out | 227 | +1.25 | **+1.52** | +0.79 | +0.48 | −0.15 | +0.2 | −0.3 |
| 20%+ of its pressures out | 585 | +0.73 | +0.81 | −0.03 | +0.39 | +0.36 | +0.6 | −0.3 |

By era, a starting corner out: QB +1.49 (2017–20), +1.21 (2021–23), +2.13 (2024–26); team vs total +0.68, +1.35,
+0.88. Same sign every time, but inside one era the interval usually reaches zero: it takes the ten seasons together
to see it. Counting only corners named Out / Doubtful on the injury report: QB +1.66 (0.6 to 2.7), team +0.92 (0.2 to
1.7); the receiver and tight-end gains shrink to +0.65 and +0.19 and are no longer clear (`robustness.csv`).

### Both lines, and who he plays

| situation | team-games | vs total | QB | RB | WR | TE | run success | sack rate |
|---|---|---|---|---|---|---|---|---|
| his line short, their front whole (vs both whole) | 987 | +0.11 | −0.05 | −0.56 | +0.01 | +0.56 | −0.4 | **+0.5** |
| his line whole, their front short | 997 | +0.37 | +0.63 | +0.05 | −0.11 | +0.51 | +0.2 | −0.0 |
| both short | 425 | +0.13 | +0.12 | −0.85 | −0.05 | +0.13 | −0.5 | −0.1 |
| line short vs a top-third pass rush (vs line whole, same tier) | 426 | −0.05 | −0.06 | −0.51 | −0.25 | +0.29 | −0.8 | +0.2 |
| line short vs a middle pass rush | 432 | +0.17 | +0.08 | −0.57 | +0.31 | +0.44 | +0.0 | **+0.5** |
| line short vs a bottom-third pass rush | 413 | −0.08 | −0.56 | −0.89 | +0.04 | +0.05 | −0.9 | +0.2 |

### Script

| situation | team-games | vs total | QB | RB | WR | TE | run success | sack rate |
|---|---|---|---|---|---|---|---|---|
| favored 3.5+ (vs a close line) | 1,555 | **+0.98** | **+1.34** | **+0.71** | +0.51 | +0.27 | **+1.8** | **−0.4** |
| underdog 3.5+ (vs a close line) | 1,551 | +0.48 | −0.13 | −0.25 | +0.05 | −0.29 | −0.1 | **+0.6** |
| line short, favored 3.5+ (vs line whole, favored) | 407 | −0.41 | −0.11 | −0.87 | −0.29 | +0.43 | +0.5 | +0.3 |
| line short, underdog 3.5+ (vs line whole, underdog) | 523 | −0.41 | −0.93 | **−1.29** | −0.25 | +0.60 | −1.2 | **+0.5** |
| their defense 2+ short, favored 3.5+ (vs whole, favored) | 306 | **+1.70** | **+2.35** | −0.42 | +0.77 | +0.76 | +0.2 | −0.5 |
| their defense 2+ short, underdog 3.5+ (vs whole, underdog) | 203 | −0.12 | +1.42 | −0.60 | −0.15 | +0.54 | −0.2 | −0.6 |

The line's absence costs a running back most when his team is an underdog; a depleted defense pays a quarterback most
when his team is favored.

### Everything at once

| situation | team-games | vs total | QB | RB | WR | TE | run success | sack rate |
|---|---|---|---|---|---|---|---|---|
| line whole + their defense 2+ short + favored (vs every other game) | 334 | +0.50 | **+1.37** | +0.41 | +0.34 | +0.49 | +0.7 | **−0.6** |
| line short + their defense whole + underdog (vs every other game) | 402 | +0.12 | −1.17 | **−1.02** | −0.48 | +0.22 | **−1.9** | **+0.9** |
| the best case vs the worst case | 334 vs 402 | +0.38 | **+2.54** | **+1.44** | +0.82 | +0.27 | **+2.6** | **−1.5** |

And one least-squares fit per outcome with every unit of both teams, the spread and three interactions in it together
(`joint.csv`; each line read with the rest of the game held where it was). What stays clear of zero:

| held with everything else | vs total | QB | RB | WR | TE |
|---|---|---|---|---|---|
| each starting corner their defense is missing | **+0.66** | **+1.16** | −0.07 | **+0.69** | **+0.55** |
| each 7 points he is favored by | +0.07 | **+0.68** | **+0.65** | +0.22 | +0.28 |
| each starter his own line is missing | +0.09 | +0.07 | −0.46 | −0.02 | +0.34 |
| their defensive line, each starter missing | +0.25 | +0.40 | −0.04 | +0.30 | +0.02 |
| their quarterback changed | −0.18 | **−0.95** | −0.34 | −0.55 | −0.54 |
| his line short and their front short (on top of the two) | −0.52 | −0.65 | −0.44 | −0.01 | −0.67 |

The corner effect is not a stand-in for something else in the game: it is the same size with the rest held.

## In the model (walk-forward, 2021–2025, both leagues' scoring, against production v3.8)

The feature-group harness (`league-lab experiment`, `docs/METRICS.md` § "Feature experiments"): each group is added to
the production inputs; kept only if ranking improves by 0.005 Spearman or error by 0.05 points on average and in at
least 4 of the 5 seasons. Baseline: Spearman QB 0.575, RB 0.671, WR 0.624, TE 0.566; error 6.54 / 4.48 / 4.44 / 3.28
points.

| group (inputs) | QB Δ rank (seasons better) | QB Δ error | RB Δ rank | WR Δ rank | TE Δ rank | verdict |
|---|---|---|---|---|---|---|
| the whole picture (65) | **+0.0124 (4)** | **−0.071 (5)** | −0.0008 | −0.0007 | −0.0048 | keep at QB |
| who is missing, both teams (30) | **+0.0093 (4)** | −0.046 (4) | +0.0005 | +0.0002 | −0.0000 | keep at QB |
| the defense he faces: who is missing (12) | **+0.0055 (4)** | −0.036 (3) | +0.0005 | +0.0006 | +0.0001 | keep at QB |
| his line, by slot (10) | +0.0036 (3) | −0.001 (2) | −0.0002 | +0.0004 | −0.0004 | drop |
| the trenches lately, both sides (25) | +0.0054 (3) | −0.027 (4) | −0.0008 | −0.0005 | −0.0027 | drop |
| game script (10) | −0.0011 (3) | +0.013 (2) | −0.0006 | −0.0006 | +0.0012 | drop |
| the secondary only (6), chosen after the table | +0.0023 (3) | −0.023 (4) | −0.0009 | +0.0006 | −0.0002 | drop |

What this says:

* The parts add up at quarterback: line alone +0.004, the defense alone +0.006, both teams' health +0.009, everything
  +0.012. No single piece carries it.
* It is a small gain: a fifth of what the starting-quarterback inputs added in v3.0 (+0.045), and it was larger in
  2021–22 (+0.021, +0.028) than in 2023–25 (+0.004, −0.002, +0.011). 65 inputs for +0.012 is a poor trade until it
  repeats on a season this study never saw.
* Running backs, the position the line question was about: no group moves them. The −1.4 with two linemen out is too
  rare (4% of team-games) to move a season's ranking.
* The six-input secondary group, picked after reading the table, fails the test the table's own effect suggested it
  would pass. The trees cannot do much with an event that is present in a fifth of games and worth a point.

## Would it change a lineup?

`scripts/uh/decision_check.py`, walk-forward: the points gained per missing starting corner are estimated on earlier
seasons only (the slope was +1.2 to +1.6 for quarterbacks in every window), then added to the season's projections.

| position | error before → after | close calls changed | changed calls that were right |
|---|---|---|---|
| QB | 8.348 → 8.341 | 13.2% of 10,529 | 52.8% (733 of 1,388) |
| WR | 6.567 → 6.567 | 8.3% of 53,977 | 49.2% (2,207 of 4,486) |
| TE | 5.085 → 5.091 | 7.3% of 14,850 | 46.3% (503 of 1,087) |
| RB | 6.465 → 6.465 | 0.9% of 23,790 | 54.8% (115 of 210) |

A close call is two starters at the position projected within 2 points. For quarterbacks the changed calls were right
slightly more often than a coin; for receivers and tight ends they were not. This is the honest size of the edge.

## Is it too much history?

`scripts/uh/train_window.py`: the production model, same inputs, scored on 2021–2025 trained three ways.

| trained on | QB Δ rank (seasons better of 5) | RB | WR | TE | QB Δ error |
|---|---|---|---|---|---|
| every earlier season (production) | 0 | 0 | 0 | 0 | 0 |
| the newest five seasons | −0.0048 (1) | −0.0023 (1) | −0.0004 (3) | −0.0010 (2) | +0.027 |
| the newest three seasons | −0.0187 (0) | −0.0077 (1) | −0.0083 (0) | −0.0132 (1) | +0.148 |

Shorter is worse everywhere, and three seasons costs quarterbacks more than the whole game picture gains them.

Two different things were meant by "short term" and they come out differently. **Inputs** are already short: a starter
here is the last four games, form is the last five, and E4's long-history quality measures (career starts, draft
capital, last season's snaps) were the ones that failed. **Training rows** are another matter: a 2019 player-week
still teaches the model what a 30% target share is worth, whoever the player was.

## What the data cannot say

* No grades or win rates for individual linemen (PFF, ESPN): "which lineman" here means which slot, not how good.
* Injury reports say who is out, not who plays hurt; Questionable is counted as available.
* The line is the closing line. A Friday designation is in it; the board that freezes on Thursday sees less than this
  study does (D5's serve gap), so live gains would be smaller than these.
* Pressure, coverage and yards-before-contact inputs start in 2018 (PFR).
* The model outcomes are measured against the current model's own projections; a different model would leave
  different residuals.
* 602 comparisons from one data set. The corner effect was not the hypothesis going in; it is the finding to re-test
  on 2027, not to ship.

## What I would do with it

1. Ship nothing to the projection now. The clean candidate is "who is missing, both teams" at quarterback only (30
   inputs, +0.009, 4 of 5); re-run it when 2026 is complete and decide then.
2. Show it, do not model it: a line on the matchup evidence and the quarterback's card — "Their top two corners are
   out; quarterbacks in that spot have beaten projection by about a point and a half" — with the sample. The
   descriptive trenches feature another session is building is the natural home; `ops.gx_team_week` holds both teams'
   units by week for it to read.
3. Do not chase the spread. Favored players beat the projection by about 0.7 per touchdown of spread with the rest of
   the game held, and the model is given the home team's spread with a home flag, not the player's own. But handing it
   the team's own spread and win probability (the game-script group) did not improve it at any position, so this is a
   pattern in the misses, not a fix waiting to be made.
