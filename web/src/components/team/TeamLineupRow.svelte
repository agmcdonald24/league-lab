<script lang="ts">
  // ---- ISAF Week & Team (2026-12-20): a Team roster row in three parts — the slot (its own column; a long slot reads
  // short, the full word for a screen reader and on hover), the face and name with ONE status line (injury / lock /
  // can't play first, else the opponent), and the projection right-aligned under the section's "Proj" heading (a
  // number under "STARTS" read like a count). Acquisition history and margin are the player card's, not the row's.
  import Headshot from "../Headshot.svelte";
  import { slotShort } from "../../lib/week";

  let {
    slot,
    name,
    href = null,
    headshot = null,
    team = null,
    status = null,
    warn = false,
    value,
    testid = "roster-row",
  }: {
    slot: string;
    name: string;
    href?: string | null;
    headshot?: string | null;
    team?: string | null;
    status?: string | null;
    warn?: boolean;
    value: string;
    testid?: string;
  } = $props();
</script>

<div class="grid min-h-14 grid-cols-[3rem_minmax(0,1fr)_auto] items-center gap-x-2.5 px-3 py-2" data-testid={testid}>
  <span class="ll-label overflow-hidden text-ellipsis whitespace-nowrap text-ink-2" title={slot} data-testid="roster-slot"
    ><span class="sr-only">{slot}</span><span aria-hidden="true">{slotShort(slot)}</span></span
  >
  <div class="flex min-w-0 items-center gap-2.5">
    <Headshot url={headshot} {name} {team} size={36} />
    <div class="min-w-0">
      {#if href}<a class="ll-name block truncate text-base font-semibold" {href}>{name}</a>{:else}<span class="block truncate text-base font-semibold">{name}</span>{/if}
      {#if status}<span class="block truncate text-sm {warn ? 'font-semibold text-warn' : 'text-ink-3'}" data-testid="roster-status">{status}</span>{/if}
    </div>
  </div>
  <span class="tabnum w-12 text-right text-lg font-bold text-ink" data-testid="roster-proj">{value}</span>
</div>
