<script lang="ts">
  // UX-1: the week's score and the one thing to know about the lineup. The totals say what they are (projected, a
  // projected finish while games are on, final); a double header is one line each.
  import type { MyWeek } from "../../../lib/api";
  import type { Verdict } from "../../../lib/next/team";
  import type { Board, WeekState } from "../../../lib/weekView";
  import { withContext } from "../../../lib/md";
  import type { Venue } from "../../../lib/venues";
  import Icon from "../Icon.svelte";
  import Scene from "../Scene.svelte";

  let { d, board, state, verdict, record, onwhy, venue = null, eyebrow = "", onchoose }: { d: MyWeek; board: Board | null; state: WeekState; verdict: Verdict; record: string | null; onwhy: () => void; venue?: Venue | null; eyebrow?: string; onchoose?: () => void } = $props();
  const TONE = { coral: "text-bad", amber: "text-warn", lime: "text-accent", plain: "text-ink" };
  const cap = $derived(state === "final" ? "Final" : state === "live" ? "Projected finish" : "Projected");
  const num = (v: number | null, final: boolean) => (v === null ? "—" : final ? v.toFixed(2) : String(Math.round(v)));
  const edit = $derived(verdict.act ? d.edit_link : null);
</script>

<!-- HF-1: with a home stadium the panel is also the page's heading: the photo behind the score, the verdict on a solid strip -->
<section class="board min-w-0 rounded-lg" class:field={venue} data-venue={venue?.id ?? "none"} data-testid="team-score" data-state={state} aria-label="This week's matchup">
  <div class="stage" class:nx-scene-box={venue}>
  {#if venue}
    <Scene {venue} sizes="(min-width: 64rem) 62rem, 100vw" first />
    <div class="marquee">
      <h1 class="nx-num">My team</h1>
      {#if eyebrow}<p class="nx-cap min-w-0" data-testid="team-eyebrow">{eyebrow}</p>{/if}
    </div>
    <button type="button" class="place" onclick={onchoose} aria-haspopup="dialog" aria-label="Change home stadium, {venue.name}" data-stadium-trigger data-testid="stadium-open"><Icon name="pin" size={15} /><span>{venue.name}</span><Icon name="down" size={14} /></button>
  {/if}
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
  .stage {
    display: contents;
  }
  .board.field {
    border-left-width: 1px;
    padding: 0;
    overflow: hidden;
  }
  .field .stage {
    display: flex;
    min-height: 12.6875rem;
    flex-direction: column;
    justify-content: flex-end;
    padding: 0.75rem 0.875rem;
  }
  /* a phone's words run the full width, so the fade does too: 70% dark or more behind every one of them */
  .field .stage::before {
    background: linear-gradient(0deg, #07111bf5 0%, #07111bd6 60%, #07111ba6 70%, #07111bbf 78%, #07111be0 100%);
  }
  .field .verdict {
    margin: 0;
    padding: 0.625rem 0.875rem;
  }
  .field .games :global(.text-ink-3) {
    color: #ced8e2;
  }
  .marquee {
    position: absolute;
    inset: 0 0 auto;
    display: flex;
    width: 50%;
    flex-direction: column;
    gap: 0.1875rem;
    padding: 0.875rem 0 0 0.875rem;
  }
  .marquee h1 {
    font-size: 0.9375rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--ll-accent);
  }
  .marquee > p {
    font-size: 0.75rem !important;
    color: #e2eaf1 !important;
  }
  .place {
    position: absolute;
    top: 0;
    right: 0.375rem;
    display: flex;
    max-width: 50%;
    min-height: 2.75rem;
    align-items: center;
    gap: 0.3125rem;
    padding: 0 0.5rem;
    font-size: 0.75rem;
    font-weight: 700;
    line-height: 1.15;
    text-align: left;
    color: #fff;
  }
  .place > :global(svg:first-child) {
    color: var(--ll-accent);
  }
  .place:hover {
    color: var(--ll-accent);
  }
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
  @container nx (min-width: 40rem) {
    .field .stage {
      min-height: 14.25rem;
      justify-content: center;
      padding: 1.25rem 1.5rem;
    }
    .field .stage::before {
      background: linear-gradient(90deg, #07111bfa 0%, #07111bf0 34%, #07111bcc 60%, #07111b1f 80%), linear-gradient(0deg, #07111b99, transparent 45%);
    }
    .field .stage > :global(.nx-scene) {
      left: auto;
      width: 78%;
    }
    .field .games {
      width: min(27rem, 56%);
    }
    .field .verdict {
      padding: 0.75rem 1.5rem;
    }
    .marquee {
      position: static;
      width: auto;
      flex-direction: row;
      align-items: baseline;
      gap: 0.75rem;
      padding: 0 0 0.875rem;
    }
    .marquee > p {
      font-size: 0.8125rem !important;
    }
    .place {
      top: auto;
      right: 1rem;
      bottom: 0.875rem;
      max-width: 40%;
      border: 1px solid #ffffff59;
      border-radius: 5px;
      background: #07111be0;
      padding: 0 0.75rem;
      font-size: 0.8125rem;
    }
  }
  @container nx (min-width: 58rem) {
    .field .score {
      font-size: 4.25rem;
    }
    .field .games {
      width: 32rem;
    }
    .board:not(.field) {
      display: grid;
      grid-template-columns: minmax(0, 1.9fr) minmax(0, 1fr);
      align-items: center;
      gap: 1.5rem;
      padding: 1.125rem 1.5rem;
    }
    .board:not(.field) .verdict {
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
