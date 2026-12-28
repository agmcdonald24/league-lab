<script lang="ts">
  // MR-1: the projection in a matchup's header: the player card's own number and its own rounding of the middle 50 %.
  // Either end missing: no range. Not here yet: a quiet dash, never 0.
  import { rangeHelp, rangeWords } from "../../../lib/player-top";
  import { fmt } from "../../../lib/theme";

  let { proj, p25, p75, pregame = false, loading = false }: { proj: number | null; p25: number | null; p75: number | null; pregame?: boolean; loading?: boolean } = $props();
  const range = $derived(rangeWords({ p25, p75 }));
</script>

<div class="stat" data-testid="head-stat" aria-busy={loading}>
  <p class="nx-cap">{pregame ? "Pregame proj." : "Projected pts"}</p>
  <p class="nx-num big" data-testid="head-proj">{#if proj === null}<span class="sr-only">{loading ? "Loading" : "No projection"}</span><span aria-hidden="true">{loading ? "…" : "—"}</span>{:else}{fmt.pts(proj, 1)}{/if}</p>
  {#if range}<p class="range" title={rangeHelp({ p25, p75 })} data-testid="head-range">Middle 50% · {range}</p>{/if}
</div>

<style>
  .stat {
    text-align: right;
    white-space: nowrap;
  }
  .big {
    margin-top: 0.125rem;
    font-size: 2.125rem;
    color: var(--ll-ink);
  }
  .range {
    margin-top: 0.1875rem;
    font-size: 0.75rem;
    line-height: 1.25;
    color: var(--ll-ink-2);
  }
  @container nx (min-width: 44rem) {
    .big {
      font-size: 2.75rem;
    }
  }
</style>
