<script lang="ts">
  // ---- ISAF Week & Team (2026-12-20, design study "My Week, at a glance"): ONE scoreboard region — WeekIdentity's
  // eyebrow (week · round), the team mark (initials: the answer carries no team avatar), the team name (two lines at
  // most), record · seed · format once, then the two totals and a win-probability ring with its words inside. The
  // label says what the totals are ("Projected finish · Games in progress" / "Final score"): "Score now" is never used
  // (the answer has no verified live points apart from the forecast). "How it's calculated" names the lineup the
  // forecast is of (`matchup.lineup_basis`), the three lineup totals (Submitted / Recommended / Highest projection,
  // `recommended.totals`), the chance's assumptions, the weekly lineup rank as a short detail and the clocks.
  // A field tint with a subtle route drawing (decorative, aria-hidden), never a stock photo.
  import type { Identity, Board } from "../../lib/weekView";
  import type { WeekContext } from "../../lib/api";
  import Md from "../Md.svelte";
  import type { LinkContext } from "../../lib/md";

  type Totals = { submitted: number | null; recommended: number | null; highest: number | null } | null;
  type Basis = { lineup: string; label: string; words: string } | null;
  let {
    id,
    team,
    c = null,
    board,
    rankSentence = "",
    stamps = [],
    ctx,
    dim = false,
    dynasty = false,
    totals = null,
    basis = null,
    platform = "Sleeper",
  }: {
    id: Identity;
    team: string;
    c?: WeekContext | null;
    board: Board | null;
    rankSentence?: string;
    stamps?: { label: string; at: string }[];
    ctx: LinkContext;
    dim?: boolean;
    dynasty?: boolean;
    totals?: Totals;
    basis?: Basis;
    platform?: string;
  } = $props();

  const marks = (name: string) =>
    name
      .replace(/[^\p{L}\p{N}\s&]/gu, " ")
      .split(/\s+/)
      .filter((w) => w && w !== "&")
      .slice(0, 2)
      .map((w) => w[0]!.toUpperCase())
      .join("") || "?";
  const initials = $derived(marks(team));

  function pair(a: number | null, b: number | null): [string, string] {
    if (a === null || b === null) return [a === null ? "—" : String(Math.round(a)), b === null ? "—" : String(Math.round(b))];
    const fine = Math.round(a) === Math.round(b) && Math.abs(a - b) >= 0.05;
    return fine ? [a.toFixed(1), b.toFixed(1)] : [String(Math.round(a)), String(Math.round(b))];
  }
  const live = $derived(!!board && board.games.some((g) => g.state === "live"));
  const before = $derived(!!board && board.games.every((g) => g.state === "before"));
  const f1 = (x: number | null | undefined) => (x === null || x === undefined ? null : x.toFixed(1));
  // the three lineups by name, each projected before any game (never added to the forecast above)
  const totalsLine = $derived.by(() => {
    if (!totals) return "";
    const parts = [
      totals.submitted !== null ? `Submitted in ${platform} ${f1(totals.submitted)}` : null,
      totals.recommended !== null ? `Recommended ${f1(totals.recommended)}` : null,
      totals.highest !== null ? `Highest projection ${f1(totals.highest)}` : null,
    ].filter(Boolean);
    return parts.length ? `Lineup projections: ${parts.join(" · ")}.` : "";
  });
</script>

<section class="hero relative isolate min-w-0 overflow-hidden rounded-lg px-inset pt-4 pb-1" class:opacity-60={dim} data-testid="week-hero">
  <svg class="route pointer-events-none absolute -top-1 right-0 -z-10 w-28 opacity-25" viewBox="0 0 125 122" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"
    ><path d="M16 97Q81 105 81 53V21m-9 10 9-10 9 10" /><circle cx="16" cy="97" r="7" /><path d="M35 48l12 12m0-12L35 60m61 12 12 12m0-12L96 84" /></svg
  >
  <div class="min-w-0" data-testid="week-identity">
    <p class="ll-label hero-eyebrow" data-testid="week-eyebrow" data-bracket={id.bracket ?? ""} data-source={c?.source ?? ""} data-phase={c?.phase ?? ""}
      data-eliminated={String(!!c?.eliminated)} data-bracket-missing={String(!!c?.bracket_missing)}>{id.eyebrow}</p>
    <div class="mt-1.5 flex min-w-0 items-center gap-3">
      <span class="mark grid h-10 w-10 flex-none place-items-center rounded-md text-base font-extrabold italic" aria-hidden="true" data-testid="team-mark">{initials}</span>
      <h1 class="ll-display hero-name min-w-0 text-[1.5rem] leading-[1.1] font-extrabold break-words wide:text-3xl" data-testid="team-name">{team}</h1>
    </div>
    <!-- the format once: the top bar's league selector says it (ISAF Week & Team "Show the format once") -->
    {#if id.record || id.standing}
      <p class="hero-meta mt-1.5 text-sm" data-testid="identity-line"><span data-testid="record-line">{[id.record, id.standing].filter(Boolean).join(" · ")}</span></p>
    {/if}
  </div>

  {#if board}
    <div data-testid="scoreboard">
      <p class="ll-label hero-sub mt-3 text-[0.65rem]" data-testid="score-label">
        {board.label}{#if live}<span class="hero-live ml-1.5" data-testid="score-live"> · Games in progress</span>{:else if before}<span class="ml-1.5"> · Before kickoff</span>{/if}
      </p>
      {#each board.games as g, i (i)}
        {@const [a, b] = pair(g.mine, g.theirs)}
        <!-- desktop: the same scoreboard in a constrained width, the two team marks anchoring its ends -->
        <div class="mt-1.5 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-start gap-3 wide:mx-auto wide:max-w-3xl wide:grid-cols-[auto_minmax(0,1fr)_auto_minmax(0,1fr)_auto] wide:items-center wide:gap-6" data-testid="matchup" data-state={g.state}>
          <span class="mark hidden h-14 w-14 place-items-center rounded-lg text-xl font-extrabold italic wide:grid" aria-hidden="true">{initials}</span>
          <div class="min-w-0">
            <p class="tabnum text-[2.6rem] leading-none font-extrabold wide:text-[3rem]" data-testid="matchup-mine">{a}</p>
            <p class="hero-cap mt-1 text-sm font-semibold">You</p>
          </div>
          {#if g.pct !== null}
            <div class="ring grid h-16 w-16 place-items-center rounded-full p-1" style="--pct:{g.pct}%" role="img"
              aria-label={`${g.pct}% chance to win${g.chanceWords ? `: ${g.chanceWords}` : ""}`} data-testid="matchup-chance">
              <span class="disk flex h-full w-full flex-col items-center justify-center rounded-full leading-none">
                <b class="tabnum text-lg">{g.pct}%</b><span class="mt-0.5 text-[0.55rem] font-bold tracking-wider">WIN</span>
              </span>
              <span class="sr-only">win chance</span>
            </div>
          {:else}
            <p class="hero-sub pt-3 text-sm font-semibold" data-testid="matchup-vs">{g.state === "final" ? "Final" : "vs"}</p>
          {/if}
          <div class="min-w-0 text-right">
            <p class="tabnum text-[2.6rem] leading-none font-extrabold wide:text-[3rem]" data-testid="matchup-theirs">{b}</p>
            <p class="hero-cap mt-1 text-sm leading-tight font-semibold break-words" data-testid="matchup-opponent">{g.opponent}</p>
          </div>
          <span class="mark opp hidden h-14 w-14 place-items-center rounded-lg text-xl font-extrabold italic wide:grid" aria-hidden="true">{marks(g.opponent)}</span>
        </div>
      {/each}
      <details class="hero-sub text-sm leading-snug wide:mx-auto wide:max-w-3xl" data-testid="matchup-how">
        <summary class="inline-flex min-h-11 cursor-pointer items-center gap-1 font-semibold"><span class="chev" aria-hidden="true">›</span>How it's calculated</summary>
        <div class="space-y-1 pb-3">
          {#if board.basis}<p data-testid="matchup-basis">{board.basis}</p>{/if}
          {#if basis}<p data-testid="matchup-lineup-basis"><b>Forecast lineup: {basis.label}.</b> {basis.words}</p>{/if}
          {#if totalsLine}<p data-testid="matchup-totals">{totalsLine}</p>{/if}
          {#if board.assumptions && board.games.some((g) => g.pct !== null)}<p data-testid="matchup-assumptions">The win chance: {board.assumptions}.</p>{/if}
          {#if board.rank || board.rankWords || rankSentence}
            <p data-testid="league-line"><span data-testid="league-line-label">Weekly lineup rank</span>: {#if board.rank}{board.rank}{:else}<Md text={board.rankWords ?? rankSentence} {ctx} />{/if}{#if dynasty}&nbsp;Not the dynasty market value rank.{/if}</p>
          {/if}
          {#each stamps as s (s.label)}<p data-testid="matchup-stamp">{s.label} {s.at}.</p>{/each}
        </div>
      </details>
    </div>
  {/if}
</section>

<style>
  /* a field tint in both themes: the scoreboard is a dark panel; its text keeps ≥ 4.5:1 on it */
  .hero {
    color: #f6f8fc;
    background:
      radial-gradient(ellipse at 0 30%, #184739 0, transparent 69%),
      linear-gradient(130deg, #102325, #142033 85%);
    border: 1px solid #35454c;
    box-shadow: var(--ll-shadow);
  }
  .hero::before {
    content: "";
    position: absolute;
    inset: -30% -35% 0 48%;
    z-index: -1;
    transform: skewX(-22deg);
    background: repeating-linear-gradient(90deg, #fcfff90d 0 1px, transparent 1px 42px);
    mask-image: linear-gradient(0deg, transparent, black 65%);
  }
  .route {
    color: #89efb1;
  }
  .hero-eyebrow,
  .hero-live {
    color: #80ed99;
  }
  .hero-meta {
    color: #cbdae0;
  }
  .hero-sub {
    color: #c5d1df;
  }
  .hero-sub summary {
    color: #80ed99;
  }
  .hero-sub :global(a) {
    color: #9be7ff;
  }
  .hero-cap {
    color: #d0d9e3;
  }
  .hero-name {
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    text-wrap: balance;
  }
  .mark {
    background: linear-gradient(135deg, #16473c, #14322c);
    border: 1px solid #489b7b;
    color: #acffcb;
  }
  .mark.opp {
    background: linear-gradient(135deg, #24324a, #1a2436);
    border-color: #4d5f7d;
    color: #c6d4f0;
  }
  .ring {
    background: conic-gradient(#80ed99 var(--pct), #445065 0);
  }
  .disk {
    background: #13202c;
  }
  .disk span {
    color: #c8d8e3;
  }
  summary:focus-visible {
    outline: 2px solid #80ed99;
    outline-offset: 2px;
  }
</style>
