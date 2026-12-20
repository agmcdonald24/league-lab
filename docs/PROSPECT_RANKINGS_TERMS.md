# Outside rookie rankings: where they came from, and what we may show (DY-9, DY-12)

The 2027 snapshot (`config/prospect_rankings/2027_2026-12-17.csv`) holds the published ranks of five providers. Its
manifest (`2027_2026-12-17.manifest.json`, beside it) records, per provider, the pages, the terms, the analyst, the
provider's own snapshot, and two separate statuses: **provenance** (were the ranks really read from this provider?)
and **permission** (what may we publish?). **A confirmed provenance is not a permission.** Knowing exactly where a
rank came from gives us no right to republish it.

This page is a reading of public terms pages by an engineer, not legal advice. Where a permission matters
commercially, ask the provider in writing.

## Where the snapshot came from

Andrew compiled the CSV on **2026-12-17** using ChatGPT web research. He later located all five providers again and
spot-checked individual ranks against the committed file (2026-12-20). On 2026-12-20 DY-12 checked every row it could
against the providers' live pages, comparing ranks in memory only. No provider's rank is stored anywhere new.

| Provider | Pages | Provider's own snapshot | Row-level check, 2026-12-20 | Provenance |
|---|---|---|---|---|
| Draft Sharks (Shane Hallam) | [1QB](https://www.draftsharks.com/article/2027-rookie-rankings), [Superflex](https://www.draftsharks.com/article/2027-superflex-rookie-rankings) | Articles updated through the season; 75 ranked in each format | 75 / 75 agree in each format (spelling: Connor vs Conner Weigman) | `reconciled` |
| The Big Board ([thebigboard.gg](https://www.thebigboard.gg/dynasty/rookie-rankings-2027); **not** Footballguys) | One page, both formats | Updated Dec 17, 2026; 48 ranked in each | 48 / 48 agree in each format | `reconciled` |
| FantasyTrade Pro | [Superflex](https://fantasytrade.pro/dynasty-rookie-rankings/), [1QB](https://fantasytrade.pro/dynasty-rookie-rankings/1qb/), [methodology](https://fantasytrade.pro/methodology/) | Dated Dec 2, 2026; 60 ranked in each | 60 / 60 agree in each format (names: Ryan Williams = Ryan Coleman-Williams, Tre = Quintrevion Wisner) | `reconciled` |
| FreeGM | [Superflex](https://freegm.com/2027-dynasty-rookie-rankings/) | The Dec 17, 2026 board; 80 ranked (Superflex only) | **Not reproducible**: the board changes daily. The live page is the Dec 20 board, and the public archive keeps the week of Dec 15. Against Dec 20: 77 of 80 present, median difference 1 place. | `spot_checked` (Andrew) |
| Ultimate Big Board | [2027 big board](https://ultimatebigboard.com/nfl/2027/big-board/), [methodology](https://ultimatebigboard.com/nfl/2027/methodology/) | Snapshot 150, Dec 17, 2026: 119 prospects, 39 eligible mock drafts from 27 publications. An **NFL draft consensus**, not a fantasy ranking | 37 / 37 agree (against its own CSV download, still snapshot 150) | `reconciled` |

**Correction to DY-10 (2026-12-18).** The DY-10 notes said that FantasyTrade Pro, FreeGM and Ultimate Big Board
matched "no public site". They also said the CSV "may be mislabelled or invented", and that The Big Board was
"probably Footballguys". All of that was wrong and is withdrawn. Those claims came from a sandbox whose network
refused every provider host. That is an **environmental access limitation, not evidence that a provider does not
exist**. Once the hosts were allowed, all five sites opened, and four of them reconcile row by row.

## What the terms say, and the two statuses

| Provider | Terms | What they say on reuse | Individual ranks | In a public consensus |
|---|---|---|---|---|
| Draft Sharks | **None found.** `/site/terms-of-service` and four other likely paths return 404. The article footer links only About and the privacy policy. | Nothing found either way. Not found is not absent. | `unknown` | `unknown` |
| The Big Board | [/terms](https://www.thebigboard.gg/terms) (The Big Board LLC, Nov 13, 2026) | No clause on reproducing or redistributing content. Silence is not permission. | `unknown` | `unknown` |
| FantasyTrade Pro | [/terms/](https://fantasytrade.pro/terms/) (Nov 15, 2026) | "You may quote values and share trade links anywhere." But: "Do not copy the values in bulk to republish or sell them, or to build a competing set of values." | `restricted` | `restricted` |
| FreeGM | [/terms/](https://freegm.com/terms/) (Dec 7, 2026) | "Please don't scrape or copy the site's data in bulk." Also: "The site's design, code, values and written content belong to FreeGM. You're welcome to share screenshots and links." | `restricted` | `restricted` |
| Ultimate Big Board | No terms page (`/terms` is 404). Its [data guide](https://ultimatebigboard.com/data-guide/) explains how to cite its CSV. | "No license is asserted by this guide; retain attribution and check the applicable rights for your intended use." | `unknown` | `unknown` (not in the consensus) |

Every robots.txt allows crawling. That governs crawlers, not republication.

**Statuses** (columns on `prospects.ranking_sources`, filled from the manifest; the load never overwrites a hand
edit):

* `provenance_status`: `unverified` → `located` → `spot_checked` → `reconciled`, or `disputed`.
* `permission_individual` and `permission_consensus`: `unknown`, `requested`, `granted`, `restricted`, `denied`.
  `restricted` means the terms limit bulk copying or republishing, so ask first.

## The two switches (independent of each other)

**A provider's own ranks**: `ranking_sources.public_ok`, per provider, off for all five. The database refuses
`public_ok = true` unless `permission_individual = 'granted'`. Grant only with the provider's permission in hand:

```sql
update prospects.ranking_sources
   set permission_individual = 'granted', permission_checked_on = current_date,
       permission_note = 'who granted what, in which message, on which date',
       public_ok = true
 where source_id = 'draftsharks';
```

The spread (best rank, worst rank and standard deviation) shows only when every source in that format is public,
because it reveals individual ranks.

**The ISAF consensus**: `prospects.ranking_publication.consensus_public`, per class. A class with no row is public,
as it has been since DY-9. To take the 2027 consensus off the site:

```sql
insert into prospects.ranking_publication (draft_year, consensus_public, note)
values (2027, false, 'off until FantasyTrade Pro and FreeGM answer')
on conflict (draft_year) do update set consensus_public = excluded.consensus_public, note = excluded.note;
```

With it off, the API returns `rankings: {available: false, reason: "not_public"}`. Then no consensus rank, no
provider rank, no spread and no off-board ranked rows reach the page, the board's sort, the profile, or the public
SEO pages. Setting it back to `true` restores everything. Either way the page follows within five minutes (the API
cache). If the switch cannot be read, the rankings are hidden too: a visibility control fails closed.

## The decision this leaves (Andrew's)

**The consensus is public today, and two of its four inputs are `restricted`.** FantasyTrade Pro asks that its values
not be bulk-copied "to build a competing set of values", and an average built from all 60 of its ranks arguably is
one. FreeGM asks against bulk copying its data, and all 80 of its ranks are in the mean. Draft Sharks and The Big
Board say nothing either way. Nothing establishes permission to publish the consensus.

Ways forward, in order of caution:

1. Switch the 2027 consensus off (the SQL above) until FantasyTrade Pro and FreeGM answer.
2. Ask them. Both terms pages give a contact address. Record each answer in `permission_note` and
   `permission_consensus`.
3. If one refuses, take it out of the consensus. That is methodology v2 and a code change, not a switch.

DY-12 left the consensus as it was (public) because switching it off is your decision.

## The snapshot in a public repository

`agmcdonald24/league-lab` is a **public** GitHub repository. These files are therefore publicly downloadable:

* `config/prospect_rankings/2027_2026-12-17.csv`: every provider's ranks, including all of FantasyTrade Pro's and
  FreeGM's.
* `web/fixtures/prospects_ranked.json`: an e2e fixture recorded with Draft Sharks and Ultimate Big Board switched on,
  holding their ranks for 79 players.

This sits badly with "do not copy … in bulk to republish" (FantasyTrade Pro) and "don't … copy the site's data in
bulk" (FreeGM), whatever the site shows. DY-12 did not move or delete either file:

* The snapshot is the immutable research record you asked to keep.
* Removing it from the current tree would not remove it from git history.

**Decide**: make the repository private, or move the snapshot and fixture to private storage. The latter means
rewriting history and changing the tests to use a private copy.

## Overlapping sources: is any analyst counted twice?

Here is what each provider says it is built from:

* **Draft Sharks**: one analyst's ranked list (Shane Hallam), with written notes.
* **The Big Board**: its own weekly NFL board, which weighs college numbers, adjusted for position and format, plus
  its own mock drafts. Its data credit is FantasyCalc, a trade market.
* **FantasyTrade Pro**: its own model. The NFL round is its own estimate, combined with college statistics
  (CollegeFootballData.com) and eleven seasons of real rookie drafts.
* **FreeGM**: **itself an aggregate.** It blends "format-specific expert rookie rankings, NFL mock draft capital, and
  adjusted college yards-per-game production". Its player pages name its top inputs. For Jeremiah Smith on
  2026-12-20 those were Fantasy Amp, RotoBaller, Clutch Dynasty and C.J. Freel, plus 19 NFL mocks such as Draft
  Wire, WalterFootball and Athlon. Each page lists only its top inputs. **Whether Draft Sharks, The Big Board or
  FantasyTrade Pro are among FreeGM's inputs is not established.**
* **Ultimate Big Board**: an aggregate of 39 NFL mock drafts from 27 publications. **Draft Sharks' NFL mock draft is
  one of them**, as are FantasyPros, PFF, RotoBaller, WalterFootball and Athlon Sports. Its method caps repeat mocks
  per analyst and keeps only each analyst's newest mock.

What follows:

1. **The real double-count risk is FreeGM, in Superflex only.** It is one quarter of the Superflex mean while being an
   average of other experts. If its inputs include any of the other three, that analyst counts more than once.
   **Recommendation (methodology v2, not done):** ask FreeGM for its input list, or weight it as a meta-source.
   One option is to replace it with the independent boards it averages.
2. Ultimate Big Board is never in the mean, only a tie-break, so its overlap with Draft Sharks' NFL mock doesn't
   compound. It does mean the tie-break is not independent of one input.
3. The Big Board, FreeGM and FantasyTrade Pro all lean on college production and projected NFL draft capital. That is
   shared evidence, not shared analysts, but it makes the four sources less independent than four separate opinions.
   The spread understates the real uncertainty.

The methodology stays v1 until you decide. Changing it changes the published order.

## Rules for every future ranking import

A snapshot CSV loads only with a manifest beside it (`<file>.manifest.json`). `scripts/prospect_rankings_load.py`
refuses one that lacks any of these, and writes nothing from it:

* the file's **sha256**;
* **collection**: `collected_at` (an ISO date or timestamp; give the time when you have it), and how it was collected;
* the consensus **methodology** version the code builds;
* **permitted usage** (`permitted_usage.summary`);
* **validation evidence** (a list: who checked what, when, and the result);
* for **every** provider:
  * its page (`url`), and its 1QB and Superflex pages where it has them;
  * its `methodology_url` or a `methodology_note`;
  * its `terms_url`, or a `terms_note` saying where you looked;
  * the analyst and the provider's own snapshot date;
  * `provenance_status` and `provenance_note`;
  * `permission_individual`, `permission_consensus` and `permission_note`.

A snapshot is **immutable**. The loader compares the file with the manifest's checksum, and
`tests/test_dy12_provenance.py` pins the 2027 file's checksum. A correction or a newer collection is a new file with a
new manifest.

Collection: FreeGM asks against scraping its data in bulk. Some providers forbid automated collection outright. An
automated feed needs each provider's permission first.
