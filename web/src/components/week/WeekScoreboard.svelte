<script lang="ts">
  // ---- WK-A (brief § A.2 Scoreboard): one row — your total, the win chance in the centre, the opponent's total and
  // name — per game (a double header: one row each). The totals are the API's (`matchup.mine/theirs`): projections
  // before kickoff, points in plus projections still to play while games are on (the feed has no separate "current
  // points", so only the projected finish shows), final points once every starter has played. The chance is
  // `win.percent`, hidden when the API has none and on a final. The weekly lineup rank is labelled apart from it. The
  // basis, the assumptions and the timestamps sit under "How it's calculated". No sentence repeats the two totals.
  import type { Board } from "../../lib/weekView";
  import Md from "../Md.svelte";
  import type { LinkContext } from "../../lib/md";

  let { board, rankSentence = "", stamps = [], ctx, dim = false, dynasty = false }: { board: Board; rankSentence?: string; dynasty?: boolean; stamps?: { label: string; at: string }[]; ctx: LinkContext; dim?: boolean } =
    $props();

  function pair(a: number | null, b: number | null): [string, string] {
    if (a === null || b === null) return [a === null ? "—" : String(Math.round(a)), b === null ? "—" : String(Math.round(b))];
    const fine = Math.round(a) === Math.round(b) && Math.abs(a - b) >= 0.05;
    return fine ? [a.toFixed(1), b.toFixed(1)] : [String(Math.round(a)), String(Math.round(b))];
  }
  const live = $derived(board.games.some((g) => g.state === "live"));
</script>

<section class="rounded-lg border border-line bg-surface px-inset pt-3 pb-1" style="box-shadow:var(--ll-shadow)" class:opacity-60={dim} data-testid="scoreboard">
  <div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
    <p class="ll-label text-[0.65rem] text-ink-3 sm:text-label" data-testid="score-label">
      {board.label}{#if live}<span class="ml-1.5 rounded-sm bg-accent-soft px-1.5 py-0.5 text-accent" data-testid="score-live">● Live</span>{/if}
    </p>
    {#if board.rank || board.rankWords}
      <p class="text-xs text-ink-3">
        <span class="ll-label mr-1 text-[0.65rem] text-ink-3" data-testid="league-line-label">Weekly lineup rank</span
        ><!-- the compact "8th of 12" only from a structured field (missing: GET /api/my-week lineup_rank / lineup_rank_of);
        until then the API's sentence as-is, never parsed --><span class={board.rank ? "font-semibold text-ink-2" : "text-ink-3"} data-testid="league-line" data-structured={String(!!board.rank)}
          >{#if board.rank}{board.rank}{:else}<Md text={board.rankWords ?? ""} {ctx} />{/if}</span
        >
      </p>
    {/if}
  </div>
  {#each board.games as g, i (i)}
    {@const [a, b] = pair(g.mine, g.theirs)}
    <div class="mt-1.5 grid grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)_minmax(0,1fr)] items-start gap-2 wide:items-center wide:gap-6" data-testid="matchup" data-state={g.state}>
      <div class="min-w-0">
        <p class="tabnum text-[2rem] leading-none font-extrabold text-ink wide:text-num" data-testid="matchup-mine">{a}</p>
        <p class="mt-0.5 text-sm font-semibold text-accent">You</p>
      </div>
      <div class="min-w-0 pt-0.5 text-center">
        {#if g.pct !== null}
          <p class="leading-tight" data-testid="matchup-chance">
            <span class="tabnum text-2xl font-extrabold text-accent">{g.pct}%</span>
            <span class="block text-xs font-semibold text-ink-3">win chance</span>
          </p>
          <div class="mx-auto mt-1.5 h-1.5 max-w-[14rem] overflow-hidden rounded-full bg-sunken" role="img" aria-label={`${g.pct}% chance to win${g.chanceWords ? `: ${g.chanceWords}` : ""}`} data-testid="matchup-bar">
            <div class="h-full rounded-full bg-accent" style="width:{g.pct}%"></div>
          </div>
        {:else}
          <p class="pt-2 text-sm font-semibold text-ink-3" data-testid="matchup-vs">{g.state === "final" ? "Final" : "vs"}</p>
        {/if}
      </div>
      <div class="min-w-0 text-right">
        <p class="tabnum text-[2rem] leading-none font-extrabold text-ink wide:text-num" data-testid="matchup-theirs">{b}</p>
        <p class="mt-0.5 text-sm leading-tight font-semibold break-words text-ink-2" data-testid="matchup-opponent">{g.opponent}</p>
      </div>
    </div>
  {/each}
  <details class="text-sm leading-snug text-ink-3" data-testid="matchup-how">
    <summary class="inline-flex min-h-11 cursor-pointer items-center gap-1 font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>How it's calculated</summary>
    <div class="space-y-1 pb-2">
      {#if board.basis}<p data-testid="matchup-basis">{board.basis}</p>{/if}
      {#if board.assumptions && board.games.some((g) => g.pct !== null)}<p data-testid="matchup-assumptions">The win chance: {board.assumptions}.</p>{/if}
      {#if rankSentence && board.rank}<p data-testid="matchup-rank-words">Weekly lineup rank: <Md text={rankSentence} {ctx} />{#if dynasty}<span> It is not the dynasty market value rank.</span>{/if}</p>
      {:else if rankSentence && dynasty}<p data-testid="matchup-rank-words">The weekly lineup rank is not the dynasty market value rank.</p>{/if}
      {#each stamps as s (s.label)}<p data-testid="matchup-stamp">{s.label} {s.at}.</p>{/each}
    </div>
  </details>
</section>
