<script lang="ts">
  // The age view by position (docs/DYNASTY.md § 9): the value-weighted age of the priced players whose age the source
  // gives, and the share of value in each age band, with the weighting and the coverage said. No future price is
  // modelled and age is not discounted a second time: consensus prices already include it.
  import type { AgeGroup, Dynasty, SheetRoster } from "../../lib/api";
  import { positionColor } from "../../lib/theme";
  import Card from "../Card.svelte";
  import { fmt, pct } from "./fmt";

  let { d, you }: { d: Dynasty; you: SheetRoster } = $props();

  const groups = $derived<(AgeGroup & { position: string })[]>([{ position: "All", ...you.age.overall }, ...you.age.by_position]);
  const BAND_OPACITY = [1, 0.72, 0.46, 0.24];
  const ageWords = (g: AgeGroup) => (g.weighted_age === null ? "—" : g.weighted_age.toFixed(1));
</script>

<div class="space-y-4" data-testid="dynasty-age">
  <Card title="Value-weighted age by position" testid="age-card">
    <p class="mb-3 text-sm text-ink-3" data-testid="age-words">{d.sheet?.age_words}</p>
    <div class="mb-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-3" aria-hidden="true" data-testid="age-legend">
      {#each d.sheet?.age_bands ?? [] as b, i (b.key)}
        <span class="inline-flex items-center gap-1"><span class="inline-block h-2.5 w-2.5 rounded-sm bg-ink" style="opacity:{BAND_OPACITY[i]}"></span>{b.label}</span>
      {/each}
    </div>
    <div class="divide-y divide-line">
      {#each groups as g (g.position)}
        <div class="py-2" data-testid="age-row" data-position={g.position}>
          <div class="flex items-baseline justify-between gap-2">
            <span class="text-sm font-bold" style="color:{g.position === 'All' ? 'var(--ll-ink)' : positionColor(g.position)}">{g.position}</span>
            <span class="text-sm text-ink-2">
              <span class="tabnum text-base font-bold text-ink" data-testid="age-value">{ageWords(g)}</span>
              {g.weighted_age === null ? "no priced player with a known age" : "yrs, weighted by value"}
            </span>
          </div>
          {#if g.weighted_age !== null}
            <div class="mt-1 flex h-3 overflow-hidden rounded-sm bg-sunken" role="img" aria-label="{g.position}: {g.bands.map((b) => `${b.label} ${pct(b.share)}`).join(', ')} of value">
              {#each g.bands as b, i (b.key)}
                {#if b.share}<span class="h-full" style="width:{b.share * 100}%;background:{g.position === 'All' ? 'var(--ll-ink)' : positionColor(g.position)};opacity:{BAND_OPACITY[i]}" title="{b.label}: {pct(b.share)}"></span>{/if}
              {/each}
            </div>
            <div class="mt-1 grid grid-cols-2 gap-x-3 text-xs text-ink-3 sm:grid-cols-4">
              {#each g.bands as b (b.key)}
                <span data-testid="age-band"><span class="text-ink-2">{b.label}</span>: <span class="tabnum font-semibold text-ink">{pct(b.share)}</span> · {fmt(b.value)} · {b.n}</span>
              {/each}
            </div>
          {/if}
          <p class="mt-1 text-xs text-ink-3" data-testid="age-coverage">{g.n_used} of {g.n_priced} priced players have an age{g.n_used < g.n_priced ? `: ${fmt(g.value_priced - g.value_used)} of value is outside this row` : ""}.</p>
        </div>
      {/each}
    </div>
    <p class="mt-3 rounded-md bg-sunken p-2 text-sm text-ink-2" data-testid="age-note">{d.sheet?.age_note}</p>
  </Card>
</div>
