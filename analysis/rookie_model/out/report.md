# Rookie-model research — classes 2018–2023, 437 drafted QB/RB/WR/TE with a matched college record

Outcome: best PPR season of the first three NFL seasons; hit = a top-24 finish (WR, RB) or top-12 (QB, TE) in any of them.

## 1. What the draft alone buys (base rates by round)

| position | round_group | n | hit_rate | top12_rate | best_ppr |
|---|---|---|---|---|---|
| QB | R1 | 19 | 0.42 | 0.42 | 225 |
| QB | R2 | 4 | 0.25 | 0.25 | 151 |
| QB | R3 | 7 | 0.00 | 0.00 | 52 |
| QB | R4–7 | 29 | 0.03 | 0.03 | 7 |
| RB | R1 | 9 | 0.78 | 0.67 | 282 |
| RB | R2 | 15 | 0.80 | 0.27 | 202 |
| RB | R3 | 19 | 0.37 | 0.21 | 142 |
| RB | R4–7 | 78 | 0.08 | 0.04 | 32 |
| TE | R1 | 6 | 0.83 | 0.83 | 155 |
| TE | R2 | 12 | 0.50 | 0.50 | 131 |
| TE | R3 | 18 | 0.17 | 0.17 | 46 |
| TE | R4–7 | 49 | 0.04 | 0.04 | 36 |
| WR | R1 | 24 | 0.71 | 0.42 | 229 |
| WR | R2 | 33 | 0.21 | 0.09 | 138 |
| WR | R3 | 22 | 0.23 | 0.14 | 113 |
| WR | R4–7 | 93 | 0.04 | 0.03 | 36 |


## 2. WR: each college feature against the outcome (Spearman; partial = after log draft pick)

| label | n | rho_outcome | rho_hit | rho_with_pick | partial_after_pick |
|---|---|---|---|---|---|
| left before his senior year | 172 | 0.31 | 0.15 | -0.30 | 0.16 |
| career receiving yards | 172 | 0.26 | 0.15 | -0.26 | 0.14 |
| age in the final college season | 172 | -0.32 | -0.16 | 0.38 | -0.13 |
| final school in the FBS | 172 | 0.18 | 0.08 | -0.13 | 0.13 |
| yards per catch | 172 | -0.08 | 0.08 | -0.03 | -0.13 |
| 40-yard dash | 130 | -0.14 | -0.06 | 0.38 | 0.12 |
| receiving touchdowns credited (undercounted) | 172 | -0.07 | 0.09 | -0.04 | -0.12 |
| age at the draft | 172 | -0.31 | -0.14 | 0.37 | -0.11 |
| share of the team's yards from scrimmage | 172 | 0.07 | -0.02 | -0.19 | -0.05 |
| rushing yards per game | 172 | 0.08 | -0.03 | -0.07 | 0.05 |
| receiving yards per game | 172 | 0.13 | 0.12 | -0.28 | -0.05 |
| college seasons with stats | 172 | -0.14 | -0.11 | 0.17 | -0.05 |
| age of first 20% yards-share season (missing = never) | 62 | -0.20 | -0.19 | 0.41 | 0.05 |
| best share of the team's receiving yards | 172 | 0.13 | 0.03 | -0.16 | 0.04 |
| share of the team's receiving yards | 172 | 0.07 | -0.02 | -0.17 | -0.04 |
| best share of the team's yards from scrimmage | 172 | 0.11 | 0.01 | -0.14 | 0.03 |
| height | 172 | -0.09 | 0.03 | 0.11 | -0.03 |
| catches per game | 172 | 0.16 | 0.07 | -0.26 | 0.01 |
| share of the team's catches | 172 | 0.14 | 0.02 | -0.22 | 0.01 |
| weight | 172 | -0.06 | 0.01 | 0.09 | -0.00 |
| log_pick | 172 | -0.60 | -0.49 | — | — |


## 2. TE: each college feature against the outcome (Spearman; partial = after log draft pick)

| label | n | rho_outcome | rho_hit | rho_with_pick | partial_after_pick |
|---|---|---|---|---|---|
| career receiving yards | 85 | 0.22 | 0.15 | -0.18 | 0.15 |
| final school in the FBS | 85 | -0.14 | -0.23 | 0.06 | -0.12 |
| yards per catch | 85 | 0.05 | 0.06 | -0.23 | -0.12 |
| age in the final college season | 85 | -0.24 | -0.10 | 0.25 | -0.12 |
| left before his senior year | 85 | 0.10 | 0.05 | -0.30 | -0.12 |
| receiving touchdowns credited (undercounted) | 85 | -0.08 | -0.06 | -0.01 | -0.11 |
| weight | 85 | -0.07 | -0.03 | -0.03 | -0.11 |
| age at the draft | 85 | -0.23 | -0.08 | 0.23 | -0.11 |
| catches per game | 85 | 0.31 | 0.25 | -0.39 | 0.09 |
| share of the team's catches | 85 | 0.28 | 0.29 | -0.36 | 0.08 |
| best share of the team's receiving yards | 85 | 0.19 | 0.22 | -0.25 | 0.05 |
| share of the team's receiving yards | 85 | 0.26 | 0.26 | -0.37 | 0.04 |
| share of the team's yards from scrimmage | 85 | 0.26 | 0.26 | -0.38 | 0.04 |
| best share of the team's yards from scrimmage | 85 | 0.19 | 0.21 | -0.26 | 0.04 |
| height | 85 | -0.04 | 0.06 | 0.02 | -0.03 |
| 40-yard dash | 60 | -0.21 | -0.14 | 0.32 | -0.01 |
| receiving yards per game | 85 | 0.27 | 0.24 | -0.42 | 0.01 |
| college seasons with stats | 85 | -0.13 | -0.19 | 0.21 | 0.01 |
| log_pick | 85 | -0.62 | -0.52 | — | — |


## 2. RB: each college feature against the outcome (Spearman; partial = after log draft pick)

| label | n | rho_outcome | rho_hit | rho_with_pick | partial_after_pick |
|---|---|---|---|---|---|
| receiving yards per game | 121 | 0.22 | 0.19 | -0.12 | 0.19 |
| rushing touchdowns | 121 | 0.42 | 0.33 | -0.46 | 0.17 |
| catches per game | 121 | 0.16 | 0.16 | -0.05 | 0.17 |
| yards from scrimmage per game | 121 | 0.26 | 0.25 | -0.25 | 0.13 |
| share of the team's yards from scrimmage | 121 | 0.22 | 0.16 | -0.20 | 0.12 |
| carries | 121 | 0.27 | 0.22 | -0.29 | 0.12 |
| career rushing yards | 121 | 0.26 | 0.14 | -0.28 | 0.11 |
| yards per carry | 119 | 0.04 | 0.08 | -0.19 | -0.11 |
| left before his senior year | 121 | 0.16 | 0.18 | -0.12 | 0.10 |
| height | 121 | -0.05 | -0.04 | -0.03 | -0.10 |
| best share of the team's yards from scrimmage | 121 | 0.13 | 0.05 | -0.08 | 0.09 |
| 40-yard dash | 90 | -0.15 | -0.16 | 0.13 | -0.09 |
| rushing yards per game | 121 | 0.22 | 0.18 | -0.24 | 0.09 |
| share of the team's rushing yards | 121 | 0.19 | 0.17 | -0.20 | 0.08 |
| college seasons with stats | 121 | -0.07 | -0.18 | 0.19 | 0.07 |
| age at the draft | 121 | -0.18 | -0.16 | 0.35 | 0.06 |
| age of first 20% yards-share season (missing = never) | 91 | -0.18 | -0.05 | 0.22 | -0.06 |
| age in the final college season | 121 | -0.19 | -0.15 | 0.35 | 0.05 |
| final school in the FBS | 121 | -0.02 | 0.08 | -0.01 | -0.04 |
| weight | 121 | 0.10 | 0.11 | -0.19 | -0.03 |
| best share of the team's rushing yards | 121 | 0.09 | 0.06 | -0.10 | 0.03 |
| log_pick | 121 | -0.65 | -0.56 | — | — |


## 2. QB: each college feature against the outcome (Spearman; partial = after log draft pick)

| label | n | rho_outcome | rho_hit | rho_with_pick | partial_after_pick |
|---|---|---|---|---|---|
| age at the draft | 59 | -0.53 | -0.38 | 0.54 | -0.31 |
| age in the final college season | 59 | -0.44 | -0.34 | 0.45 | -0.23 |
| completion rate | 59 | 0.32 | 0.31 | -0.27 | 0.21 |
| share of the team's passing yards | 59 | -0.28 | -0.06 | 0.19 | -0.21 |
| final school in the FBS | 59 | 0.26 | 0.08 | -0.22 | 0.17 |
| passing yards per game | 59 | 0.38 | 0.20 | -0.44 | 0.15 |
| yards per attempt | 59 | 0.40 | 0.37 | -0.49 | 0.14 |
| rushing yards per game | 59 | 0.13 | 0.26 | -0.04 | 0.14 |
| best share of the team's yards from scrimmage | 59 | 0.11 | 0.20 | -0.01 | 0.13 |
| weight | 59 | 0.18 | 0.06 | -0.16 | 0.11 |
| college seasons with stats | 59 | -0.29 | -0.15 | 0.36 | -0.09 |
| height | 59 | 0.07 | 0.06 | -0.22 | -0.09 |
| touchdown rate | 59 | 0.06 | 0.22 | 0.02 | 0.09 |
| career passing yards | 59 | -0.01 | 0.02 | 0.11 | 0.08 |
| rushing touchdowns | 59 | 0.13 | 0.10 | -0.13 | 0.07 |
| interception rate | 59 | 0.08 | 0.08 | -0.06 | 0.06 |
| pass attempts | 59 | -0.01 | -0.10 | -0.05 | -0.05 |
| left before his senior year | 59 | 0.19 | 0.04 | -0.34 | -0.03 |
| 40-yard dash | 34 | -0.06 | -0.23 | 0.08 | -0.02 |
| log_pick | 59 | -0.61 | -0.40 | — | — |


## 3. Leave-one-class-out models (held out: each class predicted from the other five)

| position | model | n | spearman_heldout | auc_hit_heldout | top5_hit_rate | top5_median_best_ppr |
|---|---|---|---|---|---|---|
| WR | draft pick only | 172 | 0.56 | 0.85 | 0.63 | 224 |
| WR | college only | 172 | 0.28 | 0.56 | 0.30 | 153 |
| WR | pick + college | 172 | 0.56 | 0.77 | 0.57 | 222 |
| WR | pick + a few (chosen in-sample) | 172 | 0.61 | 0.82 | 0.63 | 224 |
| TE | draft pick only | 85 | 0.57 | 0.86 | 0.40 | 88 |
| TE | college only | 85 | 0.15 | 0.55 | 0.30 | 74 |
| TE | pick + college | 85 | 0.34 | 0.69 | 0.40 | 81 |
| TE | pick + a few (chosen in-sample) | 85 | 0.55 | 0.84 | 0.40 | 81 |
| RB | draft pick only | 121 | 0.64 | 0.85 | 0.70 | 204 |
| RB | college only | 121 | 0.35 | 0.69 | 0.40 | 132 |
| RB | pick + college | 121 | 0.55 | 0.82 | 0.60 | 191 |
| RB | pick + a few (chosen in-sample) | 121 | 0.64 | 0.85 | 0.73 | 207 |
| QB | draft pick only | 59 | 0.60 | 0.79 | 0.30 | 181 |
| QB | college only | 59 | 0.31 | 0.72 | 0.23 | 158 |
| QB | pick + college | 59 | 0.48 | 0.78 | 0.33 | 203 |
| QB | pick + a few (chosen in-sample) | 59 | 0.67 | 0.83 | 0.33 | 218 |

