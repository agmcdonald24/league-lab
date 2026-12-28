# Matchup evidence: the contract (MX)

Owner brief: `ISAF-Matchup-Evidence.md` (Andrew's upload, 2026-12-27; not in the repository). Its example numbers are
invented for layout; none ship. This file is the brief read against the repository: what already existed, what MX-1
built, and what each remaining part needs before anyone starts it.

Two questions, never merged: **how does this corner do when thrown at** (PFR charges a target to a primary defender),
and **how much of my receiver's work involves him** (a lean from where his targets go). A strong answer to the first
says little about the second. Projections do not change: the corner call was graded on 2,190 called receiver-games as no
measurable effect (METRICS § "The context record").

## Tasks

| Id | What | State |
| --- | --- | --- |
| MX-1 | The corner's explanation in one tap (brief §1–2) | built (STATUS § "MX-1") |
| MX-2 | One play event model: credited defenders from play-by-play, FTN charting beside it (brief §3) | built: `docs/PLAY_EVIDENCE.md` |
| MX-3 | The play log's six questions on WR vs CB and In the Trenches (brief §4) | built: `docs/PLAY_EVIDENCE.md` |
| MX-4 | The film pilot: 100 dropbacks, two games, a second reviewer on 20 (brief "Pilot") | owner's; needs film access. The queue: `scripts/film_pilot_queue.py` |
| MX-5 | Sample data from SIS or PFF, priced against MX-4's measured minutes per play | owner's; after MX-4 |
| MX-6 | Any projection change: frozen inputs, future weeks, game-clustered intervals | not started; needs its own plan |

Order: MX-1 ships alone. MX-2 before MX-3. MX-4 before any vision software or paid feed: the brief says so, and nothing
in MX-1 to MX-3 depends on film.

## MX-1: what the brief asked and what was there

| Brief | Before | Now |
| --- | --- | --- |
| Name and rank open a detail from the WR row; panel on desktop, sheet on phone; everything kept on close | The corner's sheet existed (`CornerPanel`, `Sheet`): rank and, for your own receivers only, one line | The same sheet, with the explanation for every receiver. One tap from a receiver's matchup (his face in the pairing, or his row); two from the receiver list, whose row selects the receiver |
| Headshot, team, rank of eligible, sample, window; exposure on its own line | Rank and pool size | Rank, pool, games and dates per window; "Who will he see?" apart |
| Three components with value, peer median, rank | Component ranks in the mart, not sent | Sent; medians added to the mart over the ranked pool, before any team filter |
| Throws his way; pass defenses as their own row | Not shown | Shown; pass defenses are the play-by-play's credits since MX-2 (`cbx1.1`) |
| Who will he see: target mix with sample, listed CBs, group when no lean | Target sides on the matchup; the call | In the sheet too: shares with the sample, "where the throw went, not where he lined up", the listed corners, "any of them" when the call is not clear |
| This season / Last 4 / Two seasons; default the board's; dates when four games cross a season; ineligible sample visible | Mart had all three; the app read one | All three; two seasons first; dates on `last_4` and on any window crossing a season; "Too few snaps to rank" with the sample and the minimum |
| Coverage estimate, source, last completed week; mixed windows flagged | In METRICS only | `coverage.method` and words per window; source and "through week N" in the definition |
| Recent against prior on disjoint samples | — | **Not built**: `last_4` sits inside `season`, so no comparison is drawn |
| Past encounters labelled by evidence | "in games X played" / "with X on the field" (`cb_history`) | Unchanged |
| One expandable definition; never average ranks | — | `corner_evidence.DEFINITION` |
| Stable ids, shared nullable block, batched, no name joins | Corner ids on the board since UX-1 | `corner_evidence` on both routes, one query, by gsis id |
| Pre-week reconstruction for past predictions; shadow stays hidden | `context_record.cb_rank_asof`; shadow columns never sent | Unchanged: the block is the current week's and carries no shadow column |

Not in MX-1: the classic design's board (deleted by UX-1c) keeps its text row.

## MX-2: what the data looked like (a local warehouse of 2023–2026, 2026-12-28)

* `raw.nfl_pbp` has `sack_player_id`, `half_sack_1_player_id`, `half_sack_2_player_id`, `interception_player_id`. It does
  **not** have `qb_hit_1_player_id`, `qb_hit_2_player_id`, `pass_defense_1_player_id`, `pass_defense_2_player_id`:
  `ingest/nflverse.py`'s core column list leaves them out. They go in the list first, then every season is replayed from
  the archive (the archive keeps every column), then staging. Verify the names against the loaded release, not this note.
* `raw.nfl_ftn_charting`: 0 duplicate (game, play) keys in each of 2023–2026; 285 games a completed season; 2026 charted
  through week 15 when PFR and the play-by-play were through the Thursday of week 16; 2023 has 1,419 plays with no
  rusher count, later seasons none; QB-fault sacks 514 / 541 / 507 / 187. So a rate needs a charted-play count beside it.
* `bridge_play_actor` is the offense's actors only (passer, receiver, rusher, kicker, scorer). The defense's credited
  roles need a model of their own, one row per game, play, role and player, half credits kept, null players allowed.
* Participation for the season in play arrives after its postseason: anything that needs on-field lists is retrospective.

Regression cases the brief names, all still to write: two half sacks, a defender with two roles on a play, a tipped
interception, an incompletion with nobody credited, a play with no FTN row, a corrected play. None may produce a tackle
charge or a WR–CB assignment.

## MX-3: limits that are part of the feature

Each output of brief §4 ships with its limit printed: a blitz can still send four; pressures overlap across players; an
unflagged sack is not the line's; a run's recorded gap is not the designed hole; a credited breakup is not the primary
assignment; a team's deep-ball numbers are not a defender's. The sack attribution rule (alignment, first pressure,
finisher and reviewed responsibility kept as separate fields; a charge only from a source that charts responsibility)
is the brief's and stands as written.

## MX-4 to MX-6: what code cannot settle

* `scripts/film_pilot_queue.py GAME_A GAME_B` writes the pilot's queue from the two games' own dropbacks: every dropback
  in one of five strata (sack, QB hit, breakup or interception, completion, other), each sampled at random, shuffled, 20
  marked for a second reviewer. `queue.csv` is what a reviewer sees (no stratum, no charted facts); `queue_key.csv` holds
  the stratum and the weight (dropbacks a sampled play stands for). A rate from the review is the weighted one.

* The pilot is a person watching coaches film with rights to do so. It produces minutes per play and agreement between
  two reviewers; without those numbers there is no basis for buying a feed or training anything.
* A sample enriched for highlights debugs the queue; it estimates no rate.
* A projection change is tested on future weeks with inputs frozen before kickoff, against the current baseline.
