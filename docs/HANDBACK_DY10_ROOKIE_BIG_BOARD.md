# DY-10 handback: the Rookie Big Board — what only the owner can decide

The Prospects screen redesign (DY-10, 2026-12-18) is done in code. This is the one list of what it could not settle
on its own: decisions that need Andrew's call, and facts that need checking outside this sandbox. In order of
importance.

## 1. Where the 2026-12-17 rankings snapshot came from: answered (DY-12, 2026-12-20)

**Corrected.** This section said that FantasyTrade Pro, FreeGM and Ultimate Big Board had "no public site", that the
snapshot "may be mislabelled or invented", and that The Big Board was "probably Footballguys". That was wrong. The
sandbox's network refused every provider host. That was an environmental access limitation, not evidence about the
providers.

Andrew compiled the snapshot on 2026-12-17 using ChatGPT web research, and has since located all five providers and
spot-checked the ranks. With the hosts allowed, DY-12 checked the snapshot row by row against the providers' pages:

* Draft Sharks (Shane Hallam), The Big Board (thebigboard.gg, not Footballguys), FantasyTrade Pro and Ultimate Big
  Board agree **row for row**.
* FreeGM's board moves daily and its Dec 17 version is not archived publicly. It stays Andrew's spot check.

The exact pages are in the snapshot's manifest and in `prospects.ranking_sources`. Details are in
`docs/PROSPECT_RANKINGS_TERMS.md`.

## 2. Whether the ISAF Consensus may stay public: still open, and now sharper

There is now a switch, `prospects.ranking_publication.consensus_public`, independent of each provider's `public_ok`.
The SQL is in `docs/PROSPECT_RANKINGS_TERMS.md`. The consensus is still **public**: DY-12 did not change what the site
shows.

The terms were read on 2026-12-20:

* **FantasyTrade Pro** asks that its values not be copied in bulk "to build a competing set of values".
* **FreeGM** asks against bulk-copying its data.
* **Draft Sharks** has no terms page that could be found.
* **The Big Board**'s terms are silent on redistribution.

Nothing grants permission to publish an average of their ranks. **Decide**: switch the 2027 consensus off until
FantasyTrade Pro and FreeGM answer, or keep it up knowing that.

## 3. Each provider's own ranks (`public_ok`): unchanged, now enforced

All five are still hidden. The database now refuses `public_ok = true` unless `permission_individual = 'granted'`.
Permission statuses on record:

| Provider | Individual ranks | In the consensus |
|---|---|---|
| Draft Sharks | `unknown` | `unknown` |
| The Big Board | `unknown` | `unknown` |
| FantasyTrade Pro | `restricted` | `restricted` |
| FreeGM | `restricted` | `restricted` |
| Ultimate Big Board | `unknown` | not in the consensus |

**New, decide**: the repository is public, so the snapshot CSV, which holds every provider's ranks, is publicly
downloadable from GitHub. So is an e2e fixture with Draft Sharks' and Ultimate Big Board's ranks. See
`docs/PROSPECT_RANKINGS_TERMS.md` § "The snapshot in a public repository".

## 4. College statistics that look wrong: a separate task (DY-13)

Some passing touchdown totals are far too low:

* Drew Mestemaker shows 3,960 passing yards but 5 TD. FantasyTrade Pro's page has 34.
* Kevin Jennings shows 3,626 yards but 12.

The seed's touchdown counting (`src/league_lab/prospects.py`, cfbfastR-data) is now its own data-quality task, DY-13 in
`docs/PROJECT_PLAN.md`. The page still shows the numbers as the seed has them, with a caveat.

## 5. Four identities (unchanged from DY-9)

In DataGrip, `prospects.ranking_identity_todo`: Easton Messer (FIU in the snapshot, Florida Atlantic on the roster),
Brendan Sorsby, Giovanni Lopez, Jambres Dubar (on no 2026 roster), and Kalieb Osborne (the roster calls him a
freshman, so not draft-eligible). They show on the board with their ranks and "No college line in our files".

## 6. The ISAF Scouting Board

The third mode appears only when `our_rank` is set on at least one prospect (none today). It is labelled as the ISAF
editor's board, not the visitor's. **Decide** whether you want it public at all once you start ranking. A private
owner-only view would need sign-in-gated code.

## What was not possible here

* Rank movement over time: one snapshot exists; the profile says so.
* College stats by season: the board holds one season; the profile says so.
* Headshots in screenshots: the sandbox blocks ESPN's image host, so the captures show placeholders. On the live site
  they load.
