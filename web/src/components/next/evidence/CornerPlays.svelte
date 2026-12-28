<script lang="ts">
  // MX-3: the plays a corner was credited on this season (a pass broken up, an interception), from the play-by-play.
  // Mounted with his sheet, so the request is made when the sheet opens. A credit is not an assignment: the limit says so.
  import { coverageEvidencePath, type CoverageEvidence } from "../../../lib/api";
  import { count, QUIET } from "../../../lib/playEvidence";
  import { Remote } from "../../../lib/remote.svelte";
  import PlayLog from "../PlayLog.svelte";
  import Fold from "./Fold.svelte";
  import Limit from "./Limit.svelte";

  let { id, defense, season = null, week = null, onauth = () => {} }: { id: string; defense: string; season?: number | null; week?: number | null; onauth?: () => void } = $props();
  const ev = new Remote<CoverageEvidence>();
  $effect.pre(() => ev.load(coverageEvidencePath({ season, week, defense, corners: [id] }), onauth));
  const entry = $derived(ev.data?.corners?.[id] ?? null);
  // an entry with no count and no play is "not loaded yet", not a corner with nothing credited
  const c = $derived(entry && (entry.pass_defense_plays != null || entry.interception_plays != null || entry.events?.length) ? entry : null);
  const n = (x: number | null, one: string, many: string) => (x == null ? null : `${count(x)} ${x === 1 ? one : many}`);
  const totals = $derived(c ? [n(c.pass_defense_plays, "play with a pass broken up", "plays with a pass broken up"), n(c.interception_plays, "interception", "interceptions")].filter(Boolean).join(", ") : "");
</script>

<div class="mt-4 border-t border-line pt-1" data-testid="cx-plays" data-ready={ev.data ? "yes" : ev.error ? "failed" : "no"}>
  {#if ev.data?.notice}<p class="nx-callout mt-3" role="status" data-testid="px-notice">{ev.data.notice}</p>{/if}
  {#if c}
    <Fold testid="cx-plays-list" class="">
      {#snippet summary()}His credited plays <span class="font-normal text-ink-3">{(c.events?.length ?? 0) >= 30 ? "the newest " : ""}{count(c.events?.length ?? 0)}</span>{/snippet}
      <PlayLog events={c.events} about="defense" empty="He has no credited play in these games." testid="cx-plays-log" />
    </Fold>
    {#if totals}<p class="text-xs leading-relaxed text-ink-3" data-testid="cx-plays-totals">This season{ev.data?.week != null ? ` before week ${ev.data.week}` : ""}: {totals}.</p>{/if}
    <Limit sent={null} kind="disrupted" />
  {:else if ev.data || ev.error}
    <h4 class="nx-cap mt-3">His credited plays</h4>
    <p class="mt-1.5 text-[13px] text-ink-2" data-testid="px-quiet">{QUIET}</p>
  {:else}
    <p class="sr-only" role="status">Loading his credited plays…</p>
  {/if}
</div>
