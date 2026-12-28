<script lang="ts">
  // UX-1: the week's score and the one thing to know about the lineup. The totals say what they are (projected, a
  // projected finish while games are on, final); a double header is one line each.
  import type { MyWeek } from "../../../lib/api";
  import type { Verdict } from "../../../lib/next/team";
  import type { Board, WeekState } from "../../../lib/weekView";
  import { withContext } from "../../../lib/md";
  import Icon from "../Icon.svelte";

  let { d, board, state, verdict, record, onwhy }: { d: MyWeek; board: Board | null; state: WeekState; verdict: Verdict; record: string | null; onwhy: () => void } = $props();
  const TONE = { coral: "text-bad", amber: "text-warn", lime: "text-accent", plain: "text-ink" };
  const cap = $derived(state === "final" ? "Final" : state === "live" ? "Projected finish" : "Projected");
  const num = (v: number | null, final: boolean) => (v === null ? "—" : final ? v.toFixed(2) : String(Math.round(v)));
  const edit = $derived(verdict.act ? d.edit_link : null);
</script>

<section class="board min-w-0 rounded-lg" data-testid="team-score" data-state={state} aria-label="This week's matchup">
  <div class="games">
    {#each board?.games ?? [] as g, i (i)}
      {@const final = g.state === "final"}
      <div data-testid="score-game">
        <p class="flex justify-between gap-4 font-bold"><span class="line-clamp-2 min-w-0 leading-tight break-words" title={d.team_name}>{d.team_name}</span><span class="line-clamp-2 min-w-0 text-right leading-tight break-words" title={g.opponent}>{g.opponent}</span></p>
        <div class="line">
          <div>
            <p class="nx-num score" data-testid="score-mine">{num(g.mine, final)}</p>
            <p class="text-xs text-ink-3"><span data-testid="score-cap">{final ? "Final" : cap}</span>{#if record}<span class={cap === "Projected finish" ? "rec" : ""}>&nbsp;· {record}</span>{/if}</p>
          </div>
          <div class="text-center text-xs text-ink-3" data-testid="score-chance">
            {#if g.pct !== null}
              <b class="text-ink">{#if g.state === "live"}<span class="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-bad align-middle" aria-hidden="true"></span>Live ·&nbsp;{/if}{g.pct}%</b>
              <span class="nx-bar my-1.5 !h-1.5" aria-hidden="true"><i style="width:{g.pct}%"></i></span>
              Win chance
            {:else if !final}<span data-testid="no-chance">{g.state === "live" ? "Live. " : ""}No win chance yet</span>{/if}
          </div>
          <div class="text-right">
            <p class="nx-num score text-ink-3" data-testid="score-theirs">{num(g.theirs, final)}</p>
            <p class="text-xs text-ink-3">{final ? "Final" : cap}</p>
          </div>
        </div>
      </div>
    {:else}
      <p class="font-bold">{d.team_name}</p>
      <p class="mt-1 text-xs text-ink-3" data-testid="no-game">{[state === "nomatch" ? "This week's opponent isn't available yet." : null, record].filter(Boolean).join(" · ")}</p>
    {/each}
  </div>
  <div class="verdict" data-testid="verdict" data-kind={verdict.kind}>
    <div class="min-w-0 flex-1">
      <h2 class="text-[15px] leading-snug font-bold {TONE[verdict.tone]}" data-testid="verdict-title">{verdict.title}</h2>
      {#if verdict.words || verdict.lock}
        <p class="mt-0.5 leading-snug text-ink-2" data-testid="verdict-words">{verdict.words ?? ""}{#if verdict.lock}<span class="text-ink-3">{` Locks ${verdict.lock}.`}</span>{/if}</p>
      {/if}
    </div>
    {#if verdict.why || edit || verdict.href}
      <div class="flex shrink-0 flex-wrap items-center gap-x-1">
        {#if verdict.href}<a class="nx-btn" href={withContext(verdict.href.path, { league: d.league_id, team: d.roster_id })} data-testid="verdict-link">{verdict.href.label}</a>
        {:else if verdict.why}<button type="button" class="nx-btn" onclick={onwhy} data-testid="verdict-why">{verdict.act ? "Review" : "See why"}</button>{/if}
        {#if edit}<a class="grid h-11 w-11 place-items-center text-accent" href={edit.url} target="_blank" rel="noopener noreferrer" aria-label={edit.label} title={edit.label} data-testid="verdict-edit"><Icon name="out" size={18} /></a>{/if}
      </div>
    {/if}
  </div>
</section>

<style>
  .board {
    border: 1px solid var(--ll-line);
    border-left: 4px solid var(--ll-accent);
    background: linear-gradient(105deg, #22303a, var(--ll-surface) 55%);
    padding: 0.75rem 0.875rem;
  }
  .games {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.75rem;
  }
  .line {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 4.75rem minmax(0, 1fr);
    align-items: center;
    gap: 0.5rem;
  }
  .rec {
    display: none;
  }
  .score {
    font-size: 2.375rem;
    margin-block: 0.125rem;
  }
  .verdict {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    margin-top: 0.625rem;
    border-top: 1px solid var(--ll-line);
    padding-top: 0.625rem;
  }
  @container nx (max-width: 21.5rem) {
    .verdict {
      flex-direction: column;
      align-items: stretch;
      gap: 0.5rem;
    }
  }
  @container nx (min-width: 30rem) {
    .rec {
      display: inline;
    }
    .line {
      grid-template-columns: minmax(0, 1fr) 8.25rem minmax(0, 1fr);
    }
  }
  @container nx (min-width: 58rem) {
    .board {
      display: grid;
      grid-template-columns: minmax(0, 1.9fr) minmax(0, 1fr);
      align-items: center;
      gap: 1.5rem;
      padding: 1.125rem 1.5rem;
    }
    .verdict {
      margin: 0;
      border-top: 0;
      border-left: 1px solid var(--ll-line);
      padding: 0.25rem 0 0.25rem 1.5rem;
      min-height: 4rem;
    }
    .score {
      font-size: 2.875rem;
    }
  }
</style>
