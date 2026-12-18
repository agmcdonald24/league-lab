# Outside rookie rankings: may we show them? (DY-9)

The 2027 snapshot (`config/prospect_rankings/2027_2026-12-17.csv`, collected by Andrew on 2026-12-17) holds the
published ranks of five providers. Naming a source is not permission to republish its ranks. Until a provider's terms
are checked, the site shows **none of its individual ranks**. It shows the ISAF consensus, which is built from all of
them, and the provider's name in the sources list.

**The switch** is per provider, in DataGrip as the owner:

```sql
update prospects.ranking_sources
   set public_ok = true,
       source_url = 'https://…the page the ranks came from…',
       permission_note = 'what the terms say, where, checked on YYYY-MM-DD'
 where source_id = 'draftsharks';
```

The page follows within five minutes. `public_ok = false` takes it off again. The spread (best and worst source rank,
standard deviation) shows only when every source in that format is checked, since it reveals individual ranks.

| Provider | `source_id` | Formats in the snapshot | URL recorded | Terms checked | Shown |
|---|---|---|---|---|---|
| Draft Sharks | `draftsharks` | 1QB, Superflex | no | **no** | no |
| The Big Board | `bigboard` | 1QB, Superflex | no | **no** | no |
| FantasyTrade Pro | `fantasytrade` | 1QB, Superflex | no | **no** | no |
| FreeGM | `freegm` | Superflex (its 1QB board was not imported) | no | **no** | no |
| Ultimate Big Board | `ultimatebigboard` | NFL draft rank (not a fantasy ranking; never in the consensus) | no | **no** | no |

The Big Board and Ultimate Big Board are different providers. First Ballot Fantasy, Fanspeak and DraftClass Insider
were researched for the snapshot but are not in it.

**Open questions for Andrew**
1. The page each provider's ranks were read from (`source_url`). The code holds no URL, and none was guessed.
2. Each provider's terms of use on republishing its rankings, in whole, in part, or as one input to an average.
3. Whether the consensus itself may be shown publicly before those answers. It is shown today, with the disclosure and
   the provider names, as the brief asks. That is a judgement call, not a cleared right. To take it off until the
   terms are checked, ask for a switch: none exists yet.
4. How each snapshot was collected (by hand, an export, a scraper). Some providers' terms forbid automated
   collection, which matters before any automated feed.
