# DY-10 handback: the Rookie Big Board — what only the owner can decide

The Prospects screen redesign (DY-10, 2026-12-18) is done in code. This is the one list of what it could not settle
on its own: decisions that need Andrew's call, and facts that need checking outside this sandbox. In order of
importance.

## 1. Where the 2026-12-17 rankings snapshot came from (blocks everything about the sources)

`config/prospect_rankings/2027_2026-12-17.csv` names five providers. A web check on 2026-12-18 (search only: the
sandbox could not open any provider site) found:

* **Draft Sharks**: real. A search snippet of its 2027 Superflex rookie rankings lists the same top 3 as the snapshot.
* **The Big Board**: probably Footballguys' "2027 Dynasty Rookie Rankings: The Big Board", but not confirmed.
* **FantasyTrade Pro, FreeGM, Ultimate Big Board**: **no public site found under these names.**

If the CSV came from a research tool or an AI summary rather than from the providers' own pages, those three may be
mislabelled or invented. Then the ISAF Consensus, which averages them and is **public on the site right now**, rests
on inputs nobody can cite.

**Decide**: for each provider, the page its ranks were read from, and how they were collected (by hand, an export, a
scraper). Put the URL in `prospects.ranking_sources.source_url` (DataGrip; the page links it within five minutes). If a
provider cannot be traced, say so; it should come out of the consensus (methodology v2, a code change).

## 2. Whether the ISAF Consensus may stay public

It is shown today with the disclosure text and the provider names, as the brief asked. That is a judgement call, not
a cleared right: no provider's terms were read (see `docs/PROSPECT_RANKINGS_TERMS.md`). An average of someone else's
rankings may still need their permission. Whether it does is a legal question. **Decide** whether to keep it up while
the terms are checked. Taking it down needs a switch that does not exist yet; ask for one.

## 3. Each provider's own ranks (`public_ok`)

Every provider is hidden one by one (`public_ok = false`). The redesign shows a "Compare sources" toggle, provider
columns, provider sorting and a source picker only once at least one provider is cleared, so nothing empty is offered
today. **Decide** per provider after reading its terms; record what the terms say in `permission_note`.

## 4. College statistics that look wrong (a data fix, not a design one)

Some passing touchdown totals are far too low: Drew Mestemaker shows 3,960 passing yards but 5 TD, Kevin Jennings
3,626 yards but 12. Receiving yards can also miss scoring catches (a known caveat of the play-by-play source). The page
shows the numbers as the source has them, with a caveat. The seed's touchdown counting (`src/league_lab/prospects.py`,
cfbfastR-data play-by-play) needs a separate fix. **Decide** whether that is next.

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
