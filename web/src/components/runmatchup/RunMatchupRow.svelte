<script lang="ts">
  // rm1.0 (Build B): the player card's one expandable row under this week's RB matchup — "Run matchup · Room to run"
  // closed; opened: the same comparison as the board's (GET /api/matchups/run, the shared result and cutoffs), his
  // Player role, "Fantasy points allowed to RBs" named apart, and links to his game log and the film of the games
  // counted (film shows plays; it does not prove blocking quality). Nothing for a non-RB or when there is no game.
  import { withContext } from "../../lib/md";
  import { Remote } from "../../lib/remote.svelte";
  import { FPA_LABEL, RUN_LABEL, runPath, type RunPlayerAnswer, type RunWindow } from "../../lib/runMatchup";
  import RunCallChip from "./RunCallChip.svelte";
  import RunMatchupDetail from "./RunMatchupDetail.svelte";

  let {
    league,
    team,
    gsis,
    position,
    onauth = () => {},
    testid = "card-run",
  }: { league: string; team: number | null; gsis: string; position: string; onauth?: () => void; testid?: string } = $props();

  let open = $state(false);
  let win = $state<RunWindow>("last6");
  const r = new Remote<RunPlayerAnswer>();
  // closed: one small read for the chip; opened or the window toggled: the same route with the window
  $effect(() => r.load(position === "RB" ? runPath(league, gsis, win) : null, onauth, true));
  const ctx = $derived({ league, team });
  const m = $derived(r.data?.run_matchup ?? null);
</script>

{#if position === "RB" && m}
  <div class="rounded-lg border border-line bg-surface" data-testid={testid}>
    <button
      type="button"
      class="flex min-h-12 w-full items-center gap-3 px-inset py-2.5 text-left"
      aria-expanded={open}
      onclick={() => (open = !open)}
      data-testid={`${testid}-toggle`}
    >
      <span class="flex-1">
        <span class="block text-base font-semibold">{RUN_LABEL}</span>
        <span class="block text-xs text-ink-3">vs {m.defense} on the ground · research only</span>
      </span>
      <RunCallChip {m} size="sm" testid={`${testid}-chip`} />
      <span aria-hidden="true" class="text-ink-3 transition-transform {open ? 'rotate-90' : ''}">›</span>
    </button>
    {#if open}
      <div class="space-y-3 border-t border-line px-inset py-3" data-testid={`${testid}-body`}>
        <RunMatchupDetail {m} role={r.data?.player_role ?? null} window={win} onwindow={(w) => (win = w)} receiving={r.data?.receiving_note ?? null} head={false} testid={`${testid}-detail`} />
        {#if r.data?.fpa?.words}
          <p class="text-xs text-ink-3" data-testid={`${testid}-fpa`}>{FPA_LABEL} (reference scoring, a separate read): {r.data.fpa.words}.</p>
        {/if}
        <p class="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <a class="ll-link" href={withContext(`/player/${gsis}?tab=gamelog`, ctx)} data-testid={`${testid}-log`}>His game log ›</a>
          <a class="ll-link" href={withContext(`/player/${gsis}?tab=film`, ctx)} data-testid={`${testid}-film`}>Film of his games ›</a>
        </p>
        <p class="text-xs text-ink-3">Film shows the plays; it does not grade the blocking.</p>
      </div>
    {/if}
  </div>
{/if}
