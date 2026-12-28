<script lang="ts">
  // IA-2: the weeks a trade is priced over — This week · Next 4 · Rest of season · Playoffs — as one row of four
  // outlined cells (the picked one on the tinted surface inside the green outline; at 375 px "Rest of season" wraps
  // inside its cell; the row never scrolls sideways), and one line under it saying why those weeks (with the span once
  // the answer names it: "Weeks 4–16: every week left …").
  import type { TradeWindow } from "../../lib/api";
  import { WINDOW_TABS, windowWhy } from "../../lib/decisions";

  import { ui } from "../../lib/ui.svelte"; // ---- UX-1
  let { current, span = null, onpick }: { current: TradeWindow; span?: string | null; onpick: (w: TradeWindow) => void } = $props();
</script>

<section class="space-y-1.5" data-testid="window-control">
  <div class="grid grid-cols-4 gap-1.5" role="group" aria-label="Weeks to count" data-testid="window">
    {#each WINDOW_TABS as t (t.key)}
      <button
        type="button"
        class="min-h-11 rounded-md border px-1.5 text-sm leading-tight font-semibold transition-colors {current === t.key
          ? 'border-accent bg-accent-soft text-ink'
          : 'border-line-strong bg-page text-ink-2 hover:border-accent hover:text-ink'}"
        aria-pressed={current === t.key}
        onclick={() => onpick(t.key)}
        data-testid={`window-${t.key}`}>{t.label}</button
      >
    {/each}
  </div>
  {#if ui.next}
    <details class="text-sm">
      <summary class="inline-flex min-h-11 cursor-pointer items-center gap-2 text-ink-3 hover:text-ink">How far to trust these weeks<span class="chev" aria-hidden="true">›</span></summary>
      <p class="pb-1 text-ink-2" data-testid="window-caption">{windowWhy(current, span)}</p>
    </details>
  {:else}
    <p class="text-sm text-ink-2" data-testid="window-caption">{windowWhy(current, span)}</p>
  {/if}
</section>
