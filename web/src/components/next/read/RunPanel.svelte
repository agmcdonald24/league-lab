<script lang="ts">
  // MR-1: the run defense against the league and this offense, on one number, with the runs behind each rate. The same
  // window and the same league rate as the full table further down (RunContext).
  import type { Snippet } from "svelte";
  import type { RunRead } from "../../../lib/next/matchupRead";

  let { id, run, children }: { id: string; run: RunRead | null; children?: Snippet } = $props();
  const top = $derived(Math.max(30, ...(run?.stopped ?? []).map((r) => r.pct)));
</script>

<section class="nx-panel p-4" aria-labelledby={id} data-testid="run-panel">
  <p class="nx-cap nx-sky">Run defense{run?.games ? ` · last ${run.games} game${run.games === 1 ? "" : "s"}` : ""}</p>
  <h3 {id} tabindex="-1" class="title mt-1.5 scroll-mt-20 focus-visible:outline-offset-3" data-testid="run-title">{run?.title ?? "Run numbers are not available yet."}</h3>
  {#if run}
    <p class="mt-2.5 text-xs font-bold">Runs stopped for no gain or a loss</p>
    <dl class="mt-1.5 grid gap-2">
      {#each run.stopped as r (r.key)}
        <div class="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-2 text-[13px]" data-testid="run-rate" data-key={r.key}>
          <dt>{r.label}</dt>
          <dd class="tabnum text-right"><b>{Math.round(r.pct)}%</b> <span class="text-xs text-ink-3">{r.n.toLocaleString("en-US")} of {r.of.toLocaleString("en-US")}</span></dd>
          <span class="nx-bar col-span-2 mt-1 h-1.5!" aria-hidden="true"><i style="width:{(100 * r.pct) / top}%;background:{r.key === "defense" ? "var(--nx-sky)" : "#8195a9"}"></i></span>
        </div>
      {/each}
    </dl>
    <p class="mt-2.5 text-[13px] leading-snug text-ink-2" data-testid="run-words">{run.words}</p>
  {/if}
  {@render children?.()}
</section>

<style>
  .title {
    font-family: var(--nx-cond);
    font-size: 1.3125rem;
    font-weight: 700;
    line-height: 1.12;
  }
</style>
