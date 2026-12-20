<script lang="ts">
  // ISAF player profiles, revision 2 (the build brief § 1 row 5, "Show the role in three rows"): one usage comparison —
  // his earlier games against his latest ones, per game (shares as percentages), the ending week and both sample sizes
  // in the heads, numbers right-aligned and tabular, the ONE change the thresholds flag in the accent colour — then one
  // takeaway sentence and a direct link to the matching games ("See targets by game"). Nothing when the API sends no
  // evidence (an unsupported metric is omitted upstream, never 0).
  import type { CardEvidence } from "../../lib/api";
  import { evidenceHeads, evidenceValue } from "../../lib/player-top";

  let { e, onlink, testid = "card-evidence" }: { e: CardEvidence; onlink?: (tab: "usage" | "gamelog") => void; testid?: string } = $props();

  const heads = $derived(evidenceHeads(e));
</script>

<section aria-labelledby={`${testid}-h`} data-testid={testid}>
  <div class="flex items-baseline justify-between gap-3">
    <h3 id={`${testid}-h`} class="ll-label">Usage per game</h3>
    <span class="text-xs text-ink-3" data-testid={`${testid}-through`}>Through Week {e.through_week}</span>
  </div>
  {#if e.headline}<p class="mt-1 text-base leading-snug font-semibold text-ink" data-testid={`${testid}-headline`}>{e.headline}</p>{/if}
  <table class="mt-1.5 w-full text-sm" aria-label={`Usage per game: ${heads.earlier.toLowerCase()} games against ${heads.recent.toLowerCase()}, through Week ${e.through_week}`}>
    <thead>
      <tr class="border-b border-line text-xs text-ink-3">
        <th scope="col" class="py-1.5 text-left font-normal">Metric</th>
        <th scope="col" class="py-1.5 pl-2 text-right font-normal whitespace-nowrap">{heads.earlier}</th>
        <th scope="col" class="py-1.5 pl-2 text-right font-normal whitespace-nowrap">{heads.recent}</th>
      </tr>
    </thead>
    <tbody>
      {#each e.rows as r (r.metric)}
        <tr class="border-b border-line last:border-b-0" data-testid={`${testid}-row`} data-metric={r.metric} data-flag={r.flag ? "true" : "false"}>
          <th scope="row" class="py-1.5 text-left font-normal text-ink">{r.label}</th>
          <td class="tabnum py-1.5 pl-2 text-right text-ink-2">{evidenceValue(r, r.earlier)}</td>
          <td class="tabnum py-1.5 pl-2 text-right font-semibold {r.flag ? 'text-accent' : 'text-ink'}"
            >{evidenceValue(r, r.recent)}{#if r.flag}<span class="sr-only"> (the change ISAF flags)</span>{/if}</td
          >
        </tr>
      {/each}
    </tbody>
  </table>
  {#if e.stale}<p class="mt-1 text-xs text-ink-3" data-testid={`${testid}-stale`}>His latest numbers end in Week {e.through_week}: an older change, not this week's trend.</p>{/if}
  {#if e.takeaway}<p class="mt-2 text-sm leading-snug text-ink-2" data-testid={`${testid}-takeaway`}>{e.takeaway}</p>{/if}
  {#if e.link && onlink}
    <button
      type="button"
      class="ll-link mt-1 inline-flex min-h-11 items-center text-sm font-semibold"
      onclick={() => onlink(e.link!.tab)}
      data-testid={`${testid}-link`}>{e.link.label}&nbsp;<span aria-hidden="true">›</span></button
    >
  {/if}
</section>
