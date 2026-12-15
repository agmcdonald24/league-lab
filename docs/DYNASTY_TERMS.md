# DynastyProcess's terms, and what League Lab reads (DY-3, Iteration 39; read 2026-12-15)

Andrew chose DynastyProcess as the dynasty value source on 2026-12-15 ("Use DynastyProcess"). This file holds what
the repository says about itself, quoted with the date and the URL, the way `docs/SLEEPER_TERMS.md` does for Sleeper.
**The reading of these terms for a paid product is Andrew's call, not a developer's**; the facts below are what he
needs to make it.

## What we read

Three files from `https://github.com/DynastyProcess/data` (GitHub raw, `master`), each at most once a day per process
(`src/league_lab/player_ids.py`, `src/league_lab/dynasty_values.py`, `src/league_lab/rookie_board.py`; a failed
download keeps the last copy):

| File | Rows (2026-12-11 build) | What we take |
|---|---|---|
| `files/db_playerids.csv` | ~12,500 players | the id crosswalk (MFL, ESPN, Yahoo, Sleeper, gsis, FantasyPros ids) — in use since Wave I-0 (2026-10-05) |
| `files/values.csv` | 609 players + 85 picks | `value_1qb`, `value_2qb`, `ecr_1qb`, `ecr_2qb`, `ecr_pos`, `age`, `draft_year`, `scrape_date`, `fp_id` |
| `files/db_fpecr_latest.csv` (DY-5, 2026-12-15) | 5,456 rows, every FantasyPros ranking page's latest scrape; we read the 146 `ecr_type = drk` rows (the rookie page) | `player`, `id` (the FantasyPros id), `pos`, `team`, `ecr`, `sd`, `best`, `worst`, `rank_delta`, `player_owned_avg`, `scrape_date` |

Identity goes through `fp_id` ↔ `fantasypros_id`, never a name (AGENTS.md rule 3). Nothing is written back; nothing
is redistributed as a file: the app shows the numbers on a screen with the source's name and scrape date on every
answer (`SOURCE` in `dynasty_values.py`), and the test fixtures hold a 155-player excerpt
(`api/tests/fixtures/ff/values.csv`, with this file named in its generator).

## What the repository says (quoted 2026-12-15)

**The README** (`https://github.com/DynastyProcess/data/blob/master/README.md`):

> This repository contains resources and data for the purpose of supporting apps and developers, and is updated via
> Github Actions on a weekly basis.

> You can buy me a coffee or sponsor this project by donating to help with server costs!

**The LICENSE file** (`https://github.com/DynastyProcess/data/blob/master/LICENSE`) is the GNU General Public License,
version 3 (29 June 2007), in full. Its preamble opens:

> The GNU General Public License is a free, copyleft license for software and other kinds of works.

The file carries no separate data licence and no commercial-use clause; the README states the data is published "for
the purpose of supporting apps and developers". **Correction**: `docs/SOURCES.md` had called the repository
"MIT-licensed" since Phase 1; the LICENSE file read on 2026-12-15 is GPL-3.0. SOURCES.md is corrected in this change.

## Where the numbers come from

The README's workflow badges name the builders: `weekly-fantasypros` and `weekly-playervalues`. The values are
computed from **FantasyPros' dynasty expert consensus ranks** (the `ecr_*` columns are those ranks; `value_*` is the
repository's own transform of them onto a 0 … 10,000 scale). FantasyPros' own terms of use apply to the ranks
underneath, and we have not read them for this change. Every screen says "DynastyProcess, from FantasyPros".

## The questions for Andrew

1. **GPL-3 on data shown by a web app.** The licence's conditions attach to conveying the covered work. Showing a
   value on a screen, with attribution, is the use the README invites; shipping the file itself, or a derived file,
   inside a paid product is the case to decide. We ship neither today (the server downloads the file at run time).
2. **FantasyPros underneath.** If isuckatfantasy takes money (Wave G), the ranks' origin should be read too, as
   `docs/SLEEPER_TERMS.md` § "For Wave G" does for Sleeper.
3. **Attribution.** The name, the URL and the scrape date are on every answer and screen. A link to the project's
   sponsor page is the courtesy the README asks for; put it on About if you agree.

Until these are answered the feature stays in the free, password-gated beta, the same footing as Sleeper's data.
