<script lang="ts">
  // ---- MS-1 (My Season): lineup depth — the same-position pair started together most often, and what removing the
  // older one does to each of those weeks: the whole eligible lineup re-seated on actual scores (Historical ceiling).
  import type { DepthStory } from "../../lib/api";
  import { withContext } from "../../lib/md";
  import { lastName, pts, slotLabel } from "./format";
  // `lost` > 0: the lineup scores less without him; < 0: the bench would have outscored him (the ceiling is higher)
  const lostWord = (v: number, digits = 2) => (v > 0 ? `−${pts(v, digits)}` : v < 0 ? `+${pts(-v, digits)}` : "±0");

  let { depth, league, team }: { depth: DepthStory; league: string; team: number } = $props();
  const ctx = $derived({ league, team });
  const href = (id: string) => withContext(`/player/${encodeURIComponent(id)}`, ctx);
  const older = $derived(depth.pair?.older ?? null);
  const younger = $derived(depth.pair?.younger ?? null);
  const removed = $derived(older && depth.removed_id === younger?.player_id ? younger : older);
  const chainWords = (c: DepthStory["weeks"][number]["chain"]) =>
    c.map((x) => (x.from_slot && x.from_slot !== "BN" && x.kind !== "enters" ? `${lastName(x.name)} moves ${slotLabel(x.from_slot)} → ${slotLabel(x.to_slot)}` : `${lastName(x.name)} enters ${slotLabel(x.to_slot)}`)).join("; ");
</script>

<section class="space-y-3" data-testid="depth">
  {#if !depth.available || !older || !younger}
    <p class="text-base text-ink-2" data-testid="depth-unavailable">{depth.words ?? "No pair started together often enough (three weeks or more)."}</p>
  {:else}
    <div class="flex flex-wrap items-center gap-2">
      <span class="rounded-sm bg-accent-soft px-2 py-0.5 text-xs font-bold tracking-wide text-insight uppercase" data-testid="depth-label">{depth.label ?? "Historical ceiling"}</span>
      <span class="text-sm text-ink-3">Actual scores; the rest of your lineup re-seated by points.</span>
    </div>
    <p class="text-lg leading-snug font-bold" data-testid="depth-pair">
      <a class="ll-link" href={href(older.player_id)}>{older.name}</a> and <a class="ll-link" href={href(younger.player_id)}>{younger.name}</a> started together in
      {depth.weeks_together.length} weeks.
    </p>
    <p class="text-sm text-ink-2">
      Without {removed?.name ?? "the older player"}:
      <span class="tabnum font-semibold {depth.totals.lost > 0 ? 'text-bad' : 'text-good'}" data-testid="depth-lost">{lostWord(depth.totals.lost, 1)}</span>
      points over {depth.totals.weeks} weeks (weeks {depth.weeks_together.join(", ")}){depth.totals.lost < 0 ? ": your bench outscored him in those weeks" : ""}.
    </p>
    <ul class="divide-y divide-line rounded-lg border border-line bg-surface" data-testid="depth-weeks">
      {#each depth.weeks as w (w.week)}
        <li class="px-4 py-2.5" data-testid="depth-week" data-week={w.week}>
          <div class="flex items-baseline justify-between gap-2">
            <span class="font-bold">Week {w.week}</span>
            <span class="tabnum text-sm"><span class="text-ink-3">{pts(w.actual_points)}</span> → <span class="font-semibold">{pts(w.ceiling_points)}</span> <span class={w.lost > 0 ? "text-bad" : "text-good"}>{lostWord(w.lost)}</span></span>
          </div>
          <p class="mt-0.5 text-sm leading-snug text-ink-2">{w.words || chainWords(w.chain)}</p>
        </li>
      {/each}
    </ul>
  {/if}
</section>
