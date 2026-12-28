<script lang="ts">
  // MX-3: one split of dropbacks (by rushers sent, or by blitz), a team beside the league over the same weeks. The rate is
  // the server's (plays with a recorded QB hit or a sack ÷ dropbacks; a play with both counts once) and stays an em dash
  // when the sample is too small; the counts are always there.
  import { count, DASH, ofCount, pairRush, pct1 } from "../../../lib/playEvidence";
  import type { PxRushRow } from "../../../lib/api";

  let { head, team, rows, league, testid }: { head: string; team: string; rows: PxRushRow[] | null | undefined; league: PxRushRow[] | null | undefined; testid: string } = $props();
  const pairs = $derived(pairRush(rows, league));
</script>

{#snippet cell(r: PxRushRow | null, side: string)}
  <td class="py-2 pl-2 text-right align-top" data-side={side}>
    {#if r}
      <span class="nx-num text-xl {side === 'league' ? 'text-ink-2' : ''}" data-testid="rate">{pct1(r.rate_pct)}</span>
      <span class="mt-0.5 block text-[11px] leading-snug text-ink-3">{ofCount(r.hit_or_sack_plays, r.dropbacks)}{#if r.sack_plays != null}<br />{count(r.sack_plays)} sack{r.sack_plays === 1 ? "" : "s"}{/if}</span>
    {:else}<span class="text-ink-3">{DASH}</span>{/if}
  </td>
{/snippet}

{#if pairs.length}
  <table class="mt-3 w-full table-fixed" data-testid={testid}>
    <thead>
      <tr class="text-xs text-ink-3"><th scope="col" class="w-[36%] py-1.5 text-left font-bold">{head}</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">{team}</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">League</th></tr>
    </thead>
    <tbody class="tabnum">
      {#each pairs as p (p.key)}
        <tr class="border-t border-line" data-key={p.key}>
          <th scope="row" class="py-2.5 text-left align-top text-[13px] font-bold">{p.label}</th>
          {@render cell(p.team, "team")}
          {@render cell(p.league, "league")}
        </tr>
      {/each}
    </tbody>
  </table>
{/if}
