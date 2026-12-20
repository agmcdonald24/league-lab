<script lang="ts">
  // rm1.0 (Build B): My Week's optional "Matchup to watch" — at most one back of the selected roster (GET
  // /api/matchups/run-watch: a qualified Run matchup, the back playable and his game not started, >= 8 projected
  // carries, a starter first). One line of evidence, "View matchup" (the board's RB view of his game), a small
  // "Research only" label. Renders nothing when there is no qualified card, the request fails or no team is picked: it
  // never blocks the page and never moves a lineup. Not wired into MyWeek.svelte here (Build A inserts it after the
  // lineup actions): <RunMatchupWatch {league} {team} {ctx} {onauth} />.
  import { withContext, type LinkContext } from "../../lib/md";
  import { Remote } from "../../lib/remote.svelte";
  import { RESEARCH_ONLY, runWatchPath, type RunWatchAnswer } from "../../lib/runMatchup";
  import RunCallChip from "../runmatchup/RunCallChip.svelte";

  let {
    league,
    team,
    ctx = null,
    onauth = () => {},
    testid = "run-watch",
  }: { league: string; team: number | null; ctx?: LinkContext | null; onauth?: () => void; testid?: string } = $props();

  const w = new Remote<RunWatchAnswer>();
  $effect(() => w.load(runWatchPath(league, team), onauth));
  const card = $derived(w.data?.card ?? null);
  const link = $derived(
    card ? withContext(`/matchups?view=everyone&bpos=RB&game=${encodeURIComponent(card.game_id ?? "")}`, ctx ?? { league, team }) : "",
  );
  const who = $derived(card?.player_name ?? "your back");
</script>

{#if card}
  <section class="rounded-lg border border-line bg-surface px-inset py-3" style="box-shadow:var(--ll-shadow)" data-testid={testid} data-call={card.call}>
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span class="ll-label">Matchup to watch</span>
      <span class="rounded border border-line px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-ink-3 uppercase" data-testid={`${testid}-research-only`}>{RESEARCH_ONLY}</span>
    </div>
    <p class="mt-1.5 flex flex-wrap items-center gap-2 text-base font-semibold text-ink">
      <RunCallChip m={card.run_matchup} testid={`${testid}-chip`} />
      <span data-testid={`${testid}-head`}>{card.call_words} for {who}</span>
    </p>
    {#if card.words}<p class="mt-1 text-sm leading-snug text-ink-2" data-testid={`${testid}-words`}>{card.words}</p>{/if}
    <p class="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-3">
      <span>{card.window_words} · Research only, not in the projection</span>
      <a class="ll-link text-sm font-semibold" href={link} data-testid={`${testid}-view`}>View matchup ›</a>
    </p>
  </section>
{/if}
