<script lang="ts">
  // UX-1, WR vs CB: where his targets went, left / middle / right as the offense sees it. Counts only when the feed
  // carries counts; no sample is a sentence, never three zeros (a real 0 on one side is drawn as 0).
  import { shareWords, zonesOf, type Locations } from "../../../lib/coverage";

  let { at, called, count, oncount }: { at: Locations; called: boolean; count: boolean; oncount: (on: boolean) => void } = $props();
  const zones = $derived(zonesOf(at));
  const counts = $derived(at.kind === "counts" && count);
  const LABEL = { left: "Left", middle: "Middle", right: "Right" };
</script>

<section aria-label="Target locations" data-testid="target-sides" data-kind={at.kind}>
  {#if at.kind === "none"}
    <div class="border-t border-line p-3 sm:px-4">
      <h3 id="nx-sides-h" tabindex="-1" class="nx-h3 scroll-mt-20">Targets by side</h3>
      <p class="mt-1.5 text-sm text-ink-2" data-testid="sides-none">{at.words}</p>
    </div>
  {:else}
    <div class="flex items-center justify-between gap-3 p-3 sm:px-4">
      <div class="min-w-0">
        <h3 id="nx-sides-h" tabindex="-1" class="nx-h3 scroll-mt-20">Targets by side</h3>
        <p class="mt-1 text-xs leading-snug text-ink-3" data-testid="sides-sample">Offense’s view · {at.located === null ? "" : `${at.located} located target${at.located === 1 ? "" : "s"} · `}{at.words}</p>
      </div>
      {#if at.kind === "counts"}
        <div class="nx-split shrink-0" role="group" aria-label="Show targets as">
          <button type="button" aria-pressed={!count} onclick={() => oncount(false)} data-testid="sides-share">Share</button>
          <button type="button" aria-pressed={count} onclick={() => oncount(true)} data-testid="sides-count">Count</button>
        </div>
      {/if}
    </div>
    <dl class="zones">
      {#each zones as z (z.key)}
        <div class="zone {z.most && called ? 'most' : ''}" data-testid="side-{z.key}">
          <dt class="nx-cap">{LABEL[z.key]}</dt>
          <dd>
            <span class="nx-num big">{counts ? z.count : shareWords(z.share)}</span>
            {#if at.kind === "counts"}<span class="block text-xs">{counts ? shareWords(z.share) : `${z.count} target${z.count === 1 ? "" : "s"}`}</span>{/if}
          </dd>
          <span class="track" aria-hidden="true"><i style="width:{100 * z.share}%"></i></span>
        </div>
      {/each}
    </dl>
    <p class="px-3 py-2.5 text-xs leading-snug text-ink-3 sm:px-4">Where the passes went, not where he lined up. A receiver who starts outside can be thrown to in the middle.</p>
  {/if}
</section>

<style>
  .zones {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    border-top: 1px solid #3c5d5c;
    background: #163635;
    color: #c3dbd6;
    text-align: center;
  }
  .zone {
    position: relative;
    padding: 13px 6px 22px;
  }
  .zone + .zone {
    border-left: 1px dashed #8fb5af70;
  }
  .zone dt {
    color: inherit;
  }
  .big {
    display: block;
    margin: 5px 0;
    font-size: 32px;
    color: var(--ll-ink);
  }
  .most {
    background: #243e32;
  }
  .most .big {
    color: var(--ll-accent);
  }
  .track {
    position: absolute;
    inset: auto 10px 9px;
    height: 5px;
    background: #41615d;
  }
  .track > i {
    display: block;
    height: 100%;
    background: #87bdb8;
  }
  .most .track > i {
    background: var(--ll-accent);
  }
</style>
