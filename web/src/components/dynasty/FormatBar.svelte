<script lang="ts">
  // The valuation format and date, on every subview of the Dynasty screen: which format the numbers are in, the day
  // the source published them, and — when the reader picked another format than the league's — a marked manual
  // override with the way back ("Use league settings"). One format and one date for everything below it.
  import type { Dynasty, DynastyFlavour } from "../../lib/api";
  import Chips from "../Chips.svelte";
  import { FORMAT_LABEL } from "./fmt";

  let { d, onformat }: { d: Dynasty; onformat: (f: DynastyFlavour | null) => void } = $props();

  const FORMATS = [
    { key: "1qb", label: "One QB" },
    { key: "sf", label: "Superflex" },
  ];
  const flavour = $derived(d.flavour ?? "1qb");
  const override = $derived(!!d.flavour_override);
</script>

<div class="flex flex-col gap-x-5 gap-y-2 rounded-lg border sm:flex-row sm:items-end {override ? 'border-warn' : 'border-line'} bg-surface p-inset" data-testid="dynasty-format-bar" data-override={override || undefined}>
  <div>
    <div class="ll-label mb-1">Valuation format</div>
    <Chips items={FORMATS} current={flavour} label="Valuation format" testid="dynasty-format" onpick={(k) => onformat(k === d.league_flavour ? null : (k as DynastyFlavour))} />
  </div>
  <p class="min-w-0 text-sm text-ink-2 sm:flex-1" data-testid="dynasty-format-line">
    {#if override}
      <span class="mr-1 inline-block rounded-sm bg-warn-soft px-1.5 py-0.5 text-xs font-bold tracking-wide text-ink uppercase" data-testid="dynasty-override">Manual format</span>
      Every number below is in <span class="font-semibold text-ink">{FORMAT_LABEL[flavour]}</span>, not this league's own format ({FORMAT_LABEL[d.league_flavour ?? "1qb"]}: {d.flavour_reason}).
      <button type="button" class="ll-link font-semibold" data-testid="dynasty-use-league" onclick={() => onformat(null)}>Use league settings</button>
    {:else}
      <span class="font-semibold text-ink">{FORMAT_LABEL[flavour]}</span>{d.ownership ? `, this league's own format (${d.flavour_reason})` : ` (${d.flavour_reason})`}.
    {/if}
    <span class="block text-ink-3" data-testid="dynasty-format-date">{d.scale?.name ?? `${d.source.name} value`} · values of {d.source.date_words ?? "an unknown date"}</span>
  </p>
</div>
