<script lang="ts">
  // ---- WK-A (brief § A.5 Lineup): the suggested starters (the API's `recommended`: the best lineup with the calls
  // applied), a full view and a focused view of the changes and close calls. Labelled as a suggestion from projections
  // — never "your lineup", never points scored — with the provider's submitted lineup named only where it is known
  // (`recommended.known`); each differing row says who is in that slot in the provider now (LineupTable's own mark).
  // The best lineup on paper is named apart when the suggestion differs from it (an injury tiebreak).
  import type { LineupRow, Recommended } from "../../lib/api";
  import type { LinkContext } from "../../lib/md";
  import type { PaneOptions } from "../../lib/pane.svelte";
  import type { WeekRow } from "../../lib/weekView";
  import LineupTable from "../LineupTable.svelte";

  let {
    rec,
    rows,
    focus,
    week,
    live = false,
    ctx,
    pane,
    view = $bindable("full"),
  }: {
    rec: Recommended | null;
    rows: WeekRow[];
    focus: Set<string>;
    week: number | null;
    live?: boolean;
    ctx: LinkContext;
    pane?: (r: LineupRow) => PaneOptions;
    view?: "full" | "focus";
  } = $props();

  const focusRows = $derived(rows.filter((r) => r.key && focus.has(r.key)));
  const shown = $derived(view === "focus" && focusRows.length ? focusRows : rows);
  const n = $derived(focusRows.length);
  const known = $derived(!!rec?.known);
  const differs = $derived(rec?.total != null && rec.best_total != null && Math.abs(rec.total - rec.best_total) >= 0.05);
</script>

<section class="scroll-mt-24 space-y-2 rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)" id="week-lineup" data-testid="week-lineup" data-view={view}>
  <div>
    <div class="flex flex-wrap items-baseline justify-between gap-2">
      <h2 class="text-xl leading-tight font-bold" data-testid="lineup-head">Suggested starters</h2>
      {#if rec?.total != null}<p class="tabnum text-lg font-bold text-ink"><span data-testid="lineup-total">{rec.total.toFixed(1)}</span> <span class="text-sm font-semibold text-ink-3">proj. pts</span></p>{/if}
    </div>
    <p class="text-sm leading-snug text-ink-3" data-testid="lineup-caption">
      {week ? `Week ${week} · ` : ""}Our projections{live ? ", not points scored" : ""} — tap a name for the player card.
    </p>
    {#if known && rec?.words}
      <p class="mt-0.5 text-sm leading-snug font-semibold {rec.changes ? 'text-warn' : 'text-good'}" data-testid="lineup-vs-provider">{rec.changes ? "≠ " : "✓ "}{rec.words}</p>
    {:else if rec && !known}
      <p class="mt-0.5 text-sm leading-snug text-ink-2" data-testid="lineup-unknown">We can't see the lineup submitted in {rec.platform_name}, so no row is compared with it.</p>
    {/if}
    {#if differs && rec}
      <p class="mt-0.5 text-xs leading-snug text-ink-3" data-testid="lineup-best">The best lineup on paper projects {rec.best_total?.toFixed(1)}; the suggestion follows the calls above.</p>
    {/if}
  </div>
  {#if focusRows.length && rows.length}
    <div class="flex rounded-md border border-line bg-sunken p-0.5" role="group" aria-label="Lineup view" data-testid="lineup-tabs">
      <button type="button" class="min-h-11 flex-1 rounded-sm text-sm font-bold {view === 'full' ? 'bg-surface text-ink shadow-sm' : 'text-ink-3'}" aria-pressed={view === "full"}
        onclick={() => (view = "full")} data-testid="lineup-view-full">Full lineup</button>
      <button type="button" class="min-h-11 flex-1 rounded-sm text-sm font-bold {view === 'focus' ? 'bg-surface text-ink shadow-sm' : 'text-ink-3'}" aria-pressed={view === "focus"}
        onclick={() => (view = "focus")} data-testid="lineup-view-focus">Review {n} {n === 1 ? "call" : "calls"}</button>
    </div>
  {/if}
  {#if rows.length}
    <div aria-live="polite">
      <LineupTable rows={shown} {ctx} testid="lineup" margins {pane} />
    </div>
  {:else}
    <p class="text-sm text-ink-3">No suggested lineup for this week yet.</p>
  {/if}
</section>
