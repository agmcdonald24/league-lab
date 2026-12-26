# The rookie model — what college numbers say about NFL fantasy value (research, 2026-12-16)

Andrew's side mission: "analyze college players' statistics … what kind of metrics for each position are indicative
of NFL success … start building out some kind of a model that could be potentially predictive and useful when it
comes to ranking rookies for dynasty." This is the first pass: a dataset, the honest numbers, and what they mean for
the 2027 board (docs/DYNASTY.md § 4b). Code: `analysis/rookie_model/build_dataset.py` and `analyze.py`; the tables:
`analysis/rookie_model/out/report.md`, `correlations.csv`, `models.csv`, `dataset.csv` (one row per drafted player).

## The short version

1. **Draft capital is the model.** For every position, where a player was picked predicts his first three NFL
   seasons far better than anything in his college record. Held out one class at a time, log draft pick alone
   ranks players with Spearman 0.56–0.64 against their best PPR season and tells hits from misses with AUC 0.79–0.86.
2. **College stats on their own are weak** (held-out Spearman 0.15–0.35), and **adding twenty of them to the pick
   makes the model worse** (overfitting on 60–170 players per position). After the pick is known, no college
   feature keeps a partial correlation above 0.2 except a quarterback's age (−0.31: younger is better).
3. **A few features may add a little**, and they are the ones the dynasty community already uses: for WRs leaving
   early and being young, for RBs receiving work, for QBs age and accuracy. "May": the small set was chosen from
   these same classes, so its held-out gain (Spearman 0.56 → 0.61 at WR, 0.60 → 0.67 at QB, nothing at RB and TE)
   is the best case, not a verified one. Six classes is not enough to settle it.
4. **So for ranking rookies**: the first job of any board is to guess draft capital well. Before the draft that
   means the consensus of mock drafts and the FantasyPros board, not our college stats. College production is a
   tie-breaker inside a draft tier, and a reason to doubt a pick, not a replacement for it.

Andrew should read 4 as a brake. A board built from college numbers alone would have ranked the 2018–2023 classes
about as well as a coin with a thumb on it. The analysis people pay for is the judgement inside the tiers, with the
record kept so it can be checked — that is what the `notes` column and this file are for.

## The data

| Piece | Source | What was taken |
|---|---|---|
| College seasons 2014–2026 | cfbfastR-data (sportsdataverse, CC BY 4.0): `rosters/parquet/rosters_<season>.parquet`, `player_stats/csv/player_stats_<season>.csv` | per athlete-season: completions, attempts, passing yards and touchdowns, interceptions thrown, carries, rushing yards and touchdowns, catches, receiving yards, games; the team's totals and the player's **share** of the team's receiving yards, rushing yards, yards from scrimmage, catches, passing yards; class year, position, height, weight, level (FBS / FCS). 54,747 athlete-seasons. |
| NFL players, draft, age | nflverse `players.csv` (ESPN id, gsis id, PFR id, birth date, draft year / round / pick), `draft_picks.csv` (age at the draft) | QB / RB / WR / TE drafted 2015–2026: 958 |
| Combine | nflverse `combine.csv` by PFR id | 40-yard dash, vertical, broad jump, cone, shuttle, bench (missing for many) |
| NFL outcomes 2014–2025 | nflverse `player_stats_season_<season>.csv`, `stats_player_reg_2025.csv` | PPR points and games per regular season; the positional finish each season |

**Identity is the ESPN athlete id**: the same id in the college roster file and in nflverse's `players.csv`
(checked: Ja'Marr Chase 4362628, Bijan Robinson 4430807, Brock Bowers 4432665 on both sides). No name join
anywhere (AGENTS.md rule 3). 708 of the 958 drafted players have a matched college record; the misses are the
2016–2017 classes (the 2012–2015 college files carry few of their ids) and a handful of transfers. **Classes
2018–2023** (437 players: 172 WR, 121 RB, 85 TE, 59 QB) have three NFL seasons each and are the analysis set;
2024–2026 are in the dataset with partial or no outcomes.

**Outcome**: the best PPR season of the first three NFL seasons (`best_ppr_3`), and a hit flag — a top-24 PPR
finish at WR or RB, top-12 at QB or TE, in any of the three. A player with no stat row scored nothing (he is in
`players.csv`, so he existed). Undrafted players are not in the set (next pass).

**Features at the draft**: the final college season (per game, rates, shares), career totals, the best share
season, the age of the first season with 20% of the team's yards from scrimmage ("breakout age"; missing = never),
age in the final season and at the draft (from the NFL birth date — **we have no birth dates for current college
players**, so a 2027 prospect's age is unknown to us until he is in nflverse), "left before his senior year" (class
year < 4 in the final season), seasons with stats, height, weight, 40 time, FBS or not.

**Caveats that are the data's, not ours**: redshirts are unknown; the 2020 season is short; the combine covers about
two thirds of the players.

**Touchdowns in the committed numbers are undercounted.** A touchdown-pass row of the college play file names one
scorer, the passer on some rows and the receiver on others; the counts here gave the touchdown to that one player only.
Against box scores (2016, 2019, 2022) that finds about half of the passing and receiving touchdowns. The dataset builder
now credits both players (75–85% of them; rushing touchdowns and yards are about 90%), but **`out/` has not been
rebuilt or refit**: its touchdown columns are the old count, and its yards are the play file's, not box scores'. The
2027 board is on box scores (docs/DYNASTY.md § 4b), so a board line must not be put into a rate fitted here without
refitting; the site's comparisons therefore use a play-file line on both sides and leave touchdowns out.

## The numbers (classes 2018–2023; `out/report.md` has every table)

**What the draft alone buys** — hit rate (a top-24 / top-12 season in the first three) by round:

| | R1 | R2 | R3 | R4–7 |
|---|---|---|---|---|
| WR | 0.71 (n 24) | 0.21 (33) | 0.23 (22) | 0.04 (93) |
| RB | 0.78 (9) | 0.80 (15) | 0.37 (19) | 0.08 (78) |
| TE | 0.83 (6) | 0.50 (12) | 0.17 (18) | 0.04 (49) |
| QB | 0.42 (19) | 0.25 (4) | 0.00 (7) | 0.03 (29) |

A day-three WR hits one time in twenty-five. A first- or second-round RB hits four times in five. That is the
scale of what the draft knows and a college box score does not.

**College features after the pick** — the partial Spearman correlation with the best PPR season once log draft
pick is taken out (the raw correlation in brackets; everything else is between −0.1 and 0.1):

| Position | Still says something after the pick | Says nothing new |
|---|---|---|
| WR | left early +0.16 (raw +0.31), career receiving yards +0.14 (+0.26), younger in the final season +0.13 (−0.32), FBS +0.13 | yards per game, catches per game, every share, breakout age (n 62), height, weight, the 40 |
| RB | receiving yards per game +0.19 (+0.22), rushing touchdowns +0.17 (+0.42), catches per game +0.17, scrimmage yards per game +0.13, scrimmage share +0.12 | yards per carry (−0.11), age, weight, the 40, best shares |
| TE | career receiving yards +0.15, younger −0.12; FBS **−0.12** (small-school tight ends did fine once drafted) | per-game production and shares (raw +0.26 to +0.31, all of it already in the pick) |
| QB | **younger at the draft −0.31** (raw −0.53), completion rate +0.21, passing yards per game +0.15, yards per attempt +0.14, rushing yards per game +0.14 | touchdown and interception rates, attempts, career yards, height |

Read the right-hand column carefully: a WR's receiving yards per game correlate +0.13 with his NFL outcome and
−0.28 with his draft pick. The scouts saw the yards. After the pick, the yards add nothing.

**Held-out models** — leave one class out, predict it from the other five (Spearman of the prediction against the
best PPR season; AUC for the hit):

| Position | pick only | college only (20 features) | pick + college | pick + a few (chosen in-sample) |
|---|---|---|---|---|
| WR | 0.56 / 0.85 | 0.28 / 0.56 | 0.56 / 0.77 | 0.61 / 0.82 |
| RB | 0.64 / 0.85 | 0.35 / 0.69 | 0.55 / 0.82 | 0.64 / 0.85 |
| TE | 0.57 / 0.86 | 0.15 / 0.55 | 0.34 / 0.69 | 0.55 / 0.84 |
| QB | 0.60 / 0.79 | 0.31 / 0.72 | 0.48 / 0.78 | 0.67 / 0.83 |

## What this means for the 2027 board

* **The seed order on `/prospects` is production, and production is the weakest of the three things above.**
  Keep it as a list of who exists, not as a ranking. Andrew's ranks should start from expected draft capital.
* **Columns to add to the seed when the data allows**: the player's share of his team's yards from scrimmage and
  receiving yards (computable now from the same play file — `analysis/rookie_model/build_dataset.py` does it),
  "left early" (class year), seasons with stats. Age cannot be computed for a current college player from what we
  read (no birth dates); the combine arrives in March.
* **The link to draft capital**: before the draft, a consensus mock-draft position; after it, the pick. nflverse
  publishes the picks the night of the draft (`draft_picks.csv`); a mock consensus is not in a feed we read today.
* **A model worth shipping would be**: log(expected pick) plus two or three position features with the
  coefficients fixed from these six classes and **frozen**, scored on the 2024 and 2025 classes first (they are in
  the dataset with one and two seasons of outcome) before it touches a page. Its claim would be modest: "a rookie's
  expected first-three-season PPR given where he was taken, nudged by age and usage". Not before February.

## How to run it again

```bash
# the inputs (about 900 MB, mostly the college play files; nothing is committed)
export ROOKIE_DATA_DIR=data/rookie_model
mkdir -p $ROOKIE_DATA_DIR/cfb $ROOKIE_DATA_DIR/nfl
for y in $(seq 2014 2026); do
  curl -sLo $ROOKIE_DATA_DIR/cfb/rosters_$y.parquet https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/rosters/parquet/rosters_$y.parquet
  curl -sLo $ROOKIE_DATA_DIR/cfb/player_stats_$y.csv https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/player_stats/csv/player_stats_$y.csv
done
for a in players/players.csv draft_picks/draft_picks.csv combine/combine.csv stats_player/stats_player_reg_2025.csv; do
  curl -sLo $ROOKIE_DATA_DIR/nfl/$(basename $a) https://github.com/nflverse/nflverse-data/releases/download/$a
done
for y in $(seq 2014 2024); do
  curl -sLo $ROOKIE_DATA_DIR/nfl/player_stats_season_$y.csv https://github.com/nflverse/nflverse-data/releases/download/player_stats/player_stats_season_$y.csv
done
uv run python analysis/rookie_model/build_dataset.py
uv run python analysis/rookie_model/analyze.py
```

## What would make it better (in order of expected gain)

1. **More classes.** Six is thin; a RB first round is nine players. The 2012–2015 college files use other ids for
   most players; DynastyProcess's `db_playerids.csv` (`espn_id`, `cfbref_id`, `gsis_id`) or PFR's college ids could
   reach the 2016–2017 classes and earlier.
2. **A pre-draft stand-in for the pick** (mock consensus or the FantasyPros rookie board's February order), so the
   model can be scored as it would be used: before the draft.
3. **Undrafted players** in the set (the base rate for "went undrafted" is near zero and belongs in the table).
4. **Athletic testing with full coverage** (pro-day numbers, a RAS-style score) and **birth dates for college
   players** (age was the one feature that held up at QB and WR).
5. **A refit on box-score seasons**, so touchdowns and yards are whole and are the board's own definition.
