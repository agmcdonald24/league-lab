<script lang="ts">
  import { APP_NAME } from "../lib/brand"; // ---- IG-3
  import { ApiError, get, paths, peek, Unauthorized, type MyWeek, type Status, type UserLeagues } from "../lib/api";
  import { decisionPaths, type Waivers } from "../lib/api"; // ---- IE-1
  import { ACTION_WORD } from "../lib/week"; // ---- IE-1 (IX-4: decisionsOf in place of homeActions)
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { learnLeagueName } from "../lib/names.svelte";
  import { checkedLine, recordLine } from "../lib/week";
  import { decisionsOf, matchupOf, rankLine } from "../lib/week"; // ---- IX-4
  import type { WeekAction, ReviewLine, RecommendedRow } from "../lib/api"; // ---- IX-4
  // ---- IB-3: the card's default content (status, the call, strength, one reason, Compare; the rest behind Why?)
  import { cardCall, cardSlots, cardStatus, cardStrength, compareHref, STATUS_WORD, STRENGTH_WORD, whyBlocks } from "../lib/week";
  import type { Availability, AvailabilityStatus } from "../lib/shapes";
  import { restoreScroll } from "../lib/router.svelte";
  import { ago } from "../lib/card"; // ---- IF-4: "What changed" times
  import { lineupPane } from "../lib/pane.svelte"; // ---- IB-1: a lineup name opens the research pane
  import Expander from "../components/Expander.svelte";
  import LineupTable from "../components/LineupTable.svelte";
  import ProvenanceLine from "../components/provenance/ProvenanceLine.svelte"; // ---- IT-3
  import DecisionNews from "../components/news/DecisionNews.svelte"; // ---- IZ-4
  import Md from "../components/Md.svelte";
  // ---- IH-1: the error card (the API down, a 500, still waiting) and the stale banner (/api/status `nightly`)
  import ErrorCard from "../components/ErrorCard.svelte";
  import { forget } from "../lib/api";
  import { failureOf, SLOW_MS, SLOW_WORDS, type Failure } from "../lib/remote.svelte";
  // ---- II-4 (Wave I-I): the home's order (decisions → changes to watch → lineup status), What changed as a decision
  // feed (each line: the fact, why it matters here, the decision status, the forecast status, the next step), long
  // explanations collapsed, the three clocks apart (data built / injuries checked / news — stamps, never a warning)
  import { DECISION_CHIP, DECISION_MARK, NEWS_FEED, nextHref, splitLead, splitRecaps, stampET } from "../lib/feed"; // IN-5: NEWS_FEED
  import type { ChangedLine, DecisionCaveat, Provenance } from "../lib/api"; // IT-3: DecisionCaveat, Provenance
  // ---- end II-4
  // ---- MW-2 (ISAF mobile navigation, PR 2): the context line above the matchup, the next move first (the live
  // matchup first while a game is on), the season wrap-up for a bracket-eliminated redraft team, the dynasty row
  import { contextTone, isDynasty, matchupFirst, nextMove, seasonWrapFirst } from "../lib/weekContext";
  import LongTermRow from "../components/week/LongTermRow.svelte";
  import SeasonWrap from "../components/week/SeasonWrap.svelte";
  import WeekSeasonStory from "../components/season/WeekSeasonStory.svelte"; // ---- MS-1: the season's story card
  // ---- end MW-2

  let {
    options,
    league,
    team,
    mine,
    status,
    onauth,
  }: {
    options: LeagueOption[];
    league: string;
    team: number | null;
    mine: UserLeagues | null;
    status: Status | null;
    onauth: () => void;
  } = $props();

  let data = $state<MyWeek | null>(null);
  // ---- IT-3: provenance and the starter caveats the answer carries since IS-2
  const prov = (d: MyWeek | null) => d as (MyWeek & { provenance?: Provenance | null; caveats?: DecisionCaveat[] | null }) | null;
  let error = $state<string | null>(null);
  let loading = $state(false);
  // ---- IH-1: the failure as a kind (null: none; `slow` while still waiting), a retry that asks the server again, and
  // the stale state of the morning update (the banner above the actions, the footer's words)
  let failure = $state<Failure | null>(null);
  let attempt = $state(0);
  function retry() {
    if (team !== null) forget(paths.myWeek(league, team));
    attempt += 1;
  }
  // PO (Andrew, 2026-10-04: "do not tell people that the data is stale — make it robust so it doesn't fail"): the
  // stale state never reaches a league-mate's screen. It stays on /api/health, /api/status `nightly` and the console's
  // Data Status page for the operator; the trigger (HOSTING § 5) is the robustness. `staleWords` is therefore null
  // here (the markup below stays, so turning it back on is one line: `status?.nightly?.stale ? status.nightly.words : null`).
  const staleWords: string | null = null;
  const SHOW_STALE = false; // ---- II-4: the same PO call for the header's "Injury news may be stale" (/api/status `warning`)
  // ---- end IH-1

  const ctx = $derived({ league, team });
  const leagueRow = $derived(options.find((l) => l.league_id === league) ?? null);
  // the user signed in with a username and has no team in this league (a commissioner-only league)
  const noTeamHere = $derived(!!mine && !!leagueRow?.mine && leagueRow.roster_id === null);
  // Home's line "**Team** · 0-2, #10 in the league · week 4 vs **X**" without the team (shown as the heading); the
  // opponent gets its own line when the API sends the contract's object
  const record = $derived(data ? recordLine(data) : "");
  // ---- IX-4 (the review of 10 October § 1): ONE matchup summary — before the first kickoff each side's best lineup by
  // our projections with the win chance; once a game of either side has kicked off the live line (points in plus
  // projections still to play) with the chance — in place of IH-3's opponent line, win line and the league line's total.
  // A double header: one per game. The league rank stays as detail, with no total.
  const mu = $derived(data ? matchupOf(data) : null);
  const muGames = $derived(mu ? [mu, ...(mu.also ?? [])] : []);
  const rank = $derived(data ? rankLine(data) : "");
  // ---- end IX-4
  // I0-A: the availability overlay — when injuries were last checked, and who moved since the nightly build
  const avail = $derived((data as (MyWeek & { availability?: Availability | null }) | null)?.availability ?? null);
  const checked = $derived(
    checkedLine(avail?.checked_at ?? (status as (Status & { availability?: AvailabilityStatus }) | null)?.availability?.checked_at),
  );

  // ---- IE-1: the actions (the API's, plus Waivers' claim when there is room: fetched after the page shows, never
  // blocking it); `actions` undefined = an answer from before Wave I-E (the cards are shown as they were)
  let waivers = $state<Waivers | null>(null);
  $effect(() => {
    const l = league;
    const t = team;
    waivers = null;
    if (t === null || !data || data.actions === undefined) return;
    const path = decisionPaths.waivers(l, t);
    const hit = peek<Waivers>(path);
    if (hit) {
      waivers = hit;
      return;
    }
    get<Waivers>(path)
      .then((w) => league === l && team === t && (waivers = w))
      .catch(() => {});
  });
  // ---- IF-4: the close calls the lineup already follows ("No clear upgrade") and what changed since the morning build
  const review = $derived(data?.review ?? []);
  // ---- IX-4: at most three decisions first (the most urgent first), the rest behind "More"; the news feed only when it has news
  const decisions = $derived(data && data.actions !== undefined ? decisionsOf<ReviewLine>(data, waivers, review) : null);
  const actions = $derived(decisions ? decisions.first : null);
  const isReview = (x: WeekAction | ReviewLine): x is ReviewLine => x.kind === "no_clear_upgrade";
  // ---- the redesign (docs/DESIGN.md § "My Week"): the matchup panel's numbers — the chance as a percent (the first
  // game: the answer's `win`; a double header's others: its `also`) and the opponents' names from the opponent object;
  // the review card's title counts the decisions ("Three changes to review"; none: "Your lineup is set")
  const oppNames = $derived.by(() => {
    const o = data?.opponent && typeof data.opponent === "object" ? data.opponent : null;
    return o ? [o.team_name, ...(o.also ?? []).map((x) => x.team_name)] : [];
  });
  function pctOf(i: number): number | null {
    const w = i === 0 ? data?.win : (data?.win?.also ?? [])[i - 1];
    if (!w) return null;
    return w.percent ?? (w.p != null ? Math.round(w.p * 100) : null);
  }
  const TOTAL_LABEL: Record<string, string> = { before: "Best lineup projection", live: "So far + still to play", final: "Final score" };
  const NUMBER_WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
  const reviewTitle = $derived.by(() => {
    if (!decisions) return "This week";
    const n = decisions.first.length + decisions.more.length;
    return n ? `${NUMBER_WORDS[n] ?? n} ${n === 1 ? "change" : "changes"} to review` : "Your lineup is set";
  });
  // ---- end the redesign
  const changed = $derived(data?.changed && data.changed.lines.length ? data.changed : null);
  const rec = $derived(data?.recommended ?? null);
  const recRows = $derived<RecommendedRow[]>(rec?.rows ?? data?.lineup ?? []);
  const benchRows = $derived(rec?.bench ?? data?.lineup_full.filter((r) => r.role !== "starter") ?? []);
  // ---- end IX-4
  const allSet = $derived(!!actions && actions.length === 0);
  // ---- MW-2
  const wctx = $derived(data?.context ?? null);
  const next = $derived(data ? nextMove(data, actions, mu?.state ?? null) : null);
  const liveFirst = $derived(matchupFirst(mu?.state));
  const wrapFirst = $derived(seasonWrapFirst(wctx, data?.league_type));
  const dynasty = $derived(isDynasty(data));
  const TONE: Record<string, string> = {
    title: "bg-accent-soft text-accent",
    out: "bg-raised text-ink-2",
    table: "bg-raised text-ink",
    season: "bg-raised text-ink-2",
  };
  // ---- end MW-2
  function reviewHref(r: { compare: { a: string; b: string } | null }): string | null {
    return r.compare ? `/compare?a=${encodeURIComponent(r.compare.a)}&b=${encodeURIComponent(r.compare.b)}` : null;
  }
  const SEP = " · ";
  function changedTime(iso: string | null): { ago: string; exact: string } | null {
    if (!iso) return null;
    const t = new Date(iso);
    if (Number.isNaN(t.getTime())) return null;
    const exact = t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    return { ago: ago(iso), exact: `${exact} ET` };
  }
  // ---- end IF-4
  // ---- end IE-1
  // ---- IG-3: "2:51 AM ET" (today's clock time in New York; the exact day and time are on tap)
  function clockET(iso: string): string {
    const t = new Date(iso);
    if (Number.isNaN(t.getTime())) return "";
    return `${t.toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" })} ET`;
  }
  // ---- end IG-3

  $effect(() => {
    const l = league;
    const t = team;
    const n = attempt; // ---- IH-1: Try again re-runs this
    error = null;
    failure = null; // ---- IH-1
    if (t === null) {
      data = null;
      return;
    }
    const path = paths.myWeek(l, t);
    const hit = peek<MyWeek>(path);
    if (hit) {
      data = hit;
      learnLeagueName(hit.league_id, hit.league_name);
      loading = false;
      restoreScroll();
      return;
    }
    loading = true;
    // ---- IH-1: not a spinner forever: the card after SLOW_MS (the request keeps going; its answer still shows)
    const slow = setTimeout(() => {
      if (league === l && team === t && attempt === n && loading && !data) failure = { kind: "slow", status: null, words: SLOW_WORDS };
    }, SLOW_MS);
    get<MyWeek>(path)
      .then((d) => {
        clearTimeout(slow); // ---- IH-1
        if (league !== l || team !== t) return;
        failure = null; // ---- IH-1
        data = d;
        learnLeagueName(d.league_id, d.league_name);
        loading = false;
        restoreScroll();
      })
      .catch((e) => {
        clearTimeout(slow); // ---- IH-1
        if (league !== l || team !== t) return;
        loading = false;
        data = null;
        if (!(e instanceof Unauthorized)) failure = failureOf(e); // ---- IH-1: the card's kind (the words below stay)
        if (e instanceof Unauthorized) onauth();
        else if (e instanceof ApiError && e.status === 404)
          error = /league/i.test(e.message) && !/team/i.test(e.message) ? "Sleeper has no league with that id. Check the link, or pick a league above."
                                                                       : "That team is not in this league. Pick your team above.";
        else if (failure) error = failure.words; // ---- IH-1: one wording (lib/remote.svelte.ts failureOf): our 502 / 503 as before, the host's own 502-504 page and no answer at all = "down", a 500 = "server"
        else error = e instanceof Error ? e.message : String(e);
      });
  });
</script>


<main class="space-y-4" data-testid="my-week">
  {#if team === null}
    <div class="ll-empty" data-testid="pick-prompt">
      {#if noTeamHere}
        <p data-testid="no-team">
          You have no team in <strong>{leagueRow?.name}</strong> (you may run it without playing in it). Pick the team to see above: its
          lineup to start and its closest calls.
        </p>
      {:else}
        Pick your team above to see your week: the lineup to start and the closest calls.
      {/if}
      {#if leagueRow?.scoring_label}<p class="mt-1 text-sm text-ink-3">{leagueRow.scoring_label}</p>{/if}
    </div>
  {:else if error}
    <!-- ---- IH-1: the card (the API down / a 500 / Sleeper) with Try again; a 404's own words stay a plain line -->
    {#if failure && failure.kind !== "notfound" && failure.kind !== "other"}
      <ErrorCard {failure} onretry={retry} />
    {:else}
      <p class="ll-error">{error}</p>
    {/if}
  {:else if !data}
    {#if failure?.kind === "slow"}<ErrorCard {failure} onretry={retry} />{/if}
    <div class="space-y-3" aria-label="Loading" data-testid="loading">
      <div class="ll-skel h-7 w-2/3"></div>
      <div class="ll-skel h-4 w-1/2"></div>
      {#each [0, 1, 2] as i (i)}<div class="ll-skel h-24"></div>{/each}
    </div>
  {:else}
    <section class="space-y-1" class:opacity-60={loading}>
      <p class="ll-context">{data.week ? `My week · week ${data.week}` : "My week"} · {data.league_name}</p>
      <h1 class="ll-display text-2xl text-ink wide:text-3xl" data-testid="team-name">{data.team_name}</h1>
      {#if record}<p class="text-sm text-ink-2" data-testid="record-line"><Md text={record} {ctx} /></p>{/if}
      <!-- ---- end IX-4 (the league rank: under the matchup panel below) -->
      {#if checked}<p class="text-sm text-ink-3" data-testid="injuries-checked">{checked}</p>{/if}
      {#if status?.warning && SHOW_STALE}<!-- ---- II-4: PO 2026-10-04 — never tell users the data is stale -->
        <details class="text-sm text-warn" data-testid="stale-warning">
          <summary class="inline-flex items-center gap-1">⚠️ Injury news may be stale <span class="chev" aria-hidden="true">›</span></summary>
          <p class="mt-1 leading-snug">{status.warning}</p>
        </details>
      {/if}
    </section>

    <!-- ---- MW-2: the projection's explanation (what the numbers are, what the chance assumes) behind How it works -->
    {#snippet howItWorks(basis: string | null | undefined, cls: string)}
      {#if basis || mu?.assumptions}
        <details class="text-sm leading-snug text-ink-3 {cls}" data-testid="matchup-how">
          <summary class="inline-flex min-h-9 cursor-pointer items-center gap-1 font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>How it works</summary>
          {#if basis}<p class="mt-0.5" data-testid="matchup-basis">{basis}</p>{/if}
          {#if mu?.assumptions}<p class="mt-0.5" data-testid="matchup-assumptions">The chance: {mu.assumptions}.</p>{/if}
        </details>
      {/if}
    {/snippet}
    {#snippet matchupBlock()}
      <!-- ---- IX-4: the one matchup summary (what the numbers are under it; the chance after it); a double header: one per
           game. The redesign (PDF p. 3): a panel — your total, the chance with its bar, the opponent's — the sentence and
           its basis under the bar; without both totals, the three lines as they were -->
      {#each muGames as g, i (i)}
        {@const pct = pctOf(i)}
        <section class="rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)" class:opacity-60={loading} data-testid="matchup" data-state={g.state}>
          {#if g.mine != null && g.theirs != null}
            <div class="wide:grid wide:grid-cols-[auto_minmax(0,1fr)_auto] wide:items-center wide:gap-x-gap">
              <div class="min-w-0 wide:col-start-1 wide:row-start-1">
                <p class="ll-label">{TOTAL_LABEL[g.state] ?? "Projection"}</p>
                <p class="flex items-baseline gap-2"><span class="tabnum text-num leading-none font-extrabold text-ink" data-testid="matchup-mine">{Math.round(g.mine)}</span><span class="text-base font-semibold text-accent">You</span></p>
              </div>
              <div class="mt-3 min-w-0 text-center wide:col-start-2 wide:row-start-1 wide:mt-0">
                <p class="text-base leading-snug font-semibold text-ink" data-testid="matchup-line"><Md text={g.line} {ctx} /></p>
                {#if pct != null}
                  <div class="mx-auto mt-2 h-2 max-w-[36rem] overflow-hidden rounded-full bg-sunken" role="img" aria-label={`${pct}% chance to win`} data-testid="matchup-bar">
                    <div class="h-full rounded-full bg-accent" style="width:{pct}%"></div>
                  </div>
                {/if}
                {#if g.chance}<p class="mt-2 text-lg leading-snug font-bold text-ink" data-testid="matchup-chance" title={mu?.assumptions ?? ""}>{g.chance}</p>{/if}
                {@render howItWorks(g.basis, "mx-auto mt-1")}
              </div>
              <div class="mt-3 min-w-0 text-right wide:col-start-3 wide:row-start-1 wide:mt-0">
                <p class="ll-label">Opponent</p>
                <p class="flex items-baseline justify-end gap-2"><span class="truncate text-base font-semibold text-ink-2" data-testid="matchup-opponent">{oppNames[i] ?? "Opponent"}</span><span class="tabnum text-num leading-none font-extrabold text-ink" data-testid="matchup-theirs">{Math.round(g.theirs)}</span></p>
              </div>
            </div>
          {:else}
            <p class="text-base leading-snug font-semibold" data-testid="matchup-line"><Md text={g.line} {ctx} /></p>
            {#if g.chance}<p class="text-sm leading-snug text-ink-2" data-testid="matchup-chance" title={mu?.assumptions ?? ""}>{g.chance}</p>{/if}
            {@render howItWorks(g.basis, "")}
          {/if}
        </section>
      {/each}
      <!-- ---- MW-2: the weekly lineup rank, labelled apart from the dynasty market value (the long-term row) -->
      {#if rank && muGames.length}<p class="px-1 text-sm text-ink-3"><span class="ll-label mr-1 text-ink-3" data-testid="league-line-label">Weekly lineup rank</span><span data-testid="league-line"><Md text={rank} {ctx} /></span></p>{/if}
    {/snippet}
    <!-- ---- MW-2: the next actionable lineup change and when it locks (or the week's state) — first, unless a game is on -->
    {#snippet nextBlock()}
      {#if next}
        <div class="rounded-lg border px-inset py-3 {next.kind === 'change' ? 'border-warn/50 bg-warn-soft' : 'border-line bg-surface'}"
          data-testid="next-move" data-kind={next.kind}>
          <span class="flex flex-wrap items-baseline justify-between gap-x-2">
            <span class="ll-label {next.kind === 'change' ? 'text-warn' : 'text-ink-3'}">{next.kind === "change" ? "Next move" : next.kind === "set" ? "This week" : "Lineup deadline"}</span>
            {#if (next.kind === "change" || next.kind === "set") && next.lock}<span class="text-sm font-semibold text-ink-2" data-testid="next-move-lock">Locks {next.lock.replace(/^before /, "")}</span>{/if}
          </span>
          {#if next.kind === "change"}
            <span class="mt-0.5 block text-base leading-snug font-semibold text-ink" data-testid="next-move-text"><Md text={next.action.action} {ctx} /></span>
          {:else}
            <span class="mt-0.5 block text-base leading-snug font-semibold text-ink" data-testid="next-move-text">{#if next.kind === "set"}<span class="text-good" aria-hidden="true">✓ </span>{/if}{next.words}</span>
          {/if}
          {#if next.kind === "change"}
            <button type="button" class="mt-1 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-accent" data-testid="next-move-why"
              onclick={() => document.getElementById("week-actions")?.scrollIntoView({ behavior: "smooth", block: "start" })}>Why, and the other calls ›</button>
          {/if}
        </div>
      {/if}
    {/snippet}
    <!-- ---- MW-2: where the team stands — the bracket's round, else rank and field size; nothing when unknown -->
    {#if wctx?.label}
      <p class="flex flex-wrap items-center gap-2 px-1" data-testid="week-context-row">
        <span class="rounded-full px-2.5 py-0.5 text-sm font-bold {TONE[contextTone(wctx)]}" data-testid="week-context"
          data-source={wctx.source} data-phase={wctx.phase ?? ""} data-eliminated={String(wctx.eliminated)} data-bracket-missing={String(wctx.bracket_missing)}>{wctx.label}</span>
        {#if wctx.trade_deadline && dynasty}<span class="text-xs text-ink-3" data-testid="trade-deadline" data-state={wctx.trade_deadline.state}>{wctx.trade_deadline.words}</span>{/if}
      </p>
    {/if}
    {#if wrapFirst && wctx && team !== null}<SeasonWrap c={wctx} {league} {team} />{/if}
    {#if team !== null}<WeekSeasonStory c={wctx} {league} {team} place="high" />{/if}<!-- ---- MS-1 -->
    {#if liveFirst}{@render matchupBlock()}{@render nextBlock()}{:else}{@render nextBlock()}{@render matchupBlock()}{/if}
    <!-- ---- end MW-2 -->

    <!-- ---- IH-1: the stale banner — one line above the actions when the morning update did not run (/api/status
         `nightly`: the projections' fit older than 30 hours); the injury overlay keeps working, the words say so -->
    {#if staleWords}
      <p class="flex items-start gap-2 rounded-md bg-warn-soft px-3 py-2 text-sm leading-snug font-semibold text-warn" role="status" data-testid="stale-banner">
        <span aria-hidden="true">⚠︎</span><span>{staleWords}</span>
      </p>
    {/if}
    <!-- ---- end IH-1 -->
    {#if data.week !== null}
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] wide:items-start">
        <section class="space-y-2.5">
          {#if actions}
            <!-- ---- IE-1: the weekly action list — at most three actions, the most urgent first, each in three layers (the
                 action, the reason and consequence, the analysis behind Why?); "your lineup is set" is a complete answer -->
            <div class="scroll-mt-24 space-y-2.5 rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)" data-testid="week-actions" id="week-actions">
              <div class="flex flex-wrap items-baseline justify-between gap-2">
                <h2 class="text-xl leading-tight font-bold" data-testid="review-title">{reviewTitle}</h2>
                {#if rec?.known && rec.platform_name}<span class="text-sm text-ink-3">{rec.platform_name} lineup</span>{/if}
              </div>
              {#if allSet}
                <p class="text-lg leading-snug font-semibold" data-testid="week-answer">
                  <span class="text-good" aria-hidden="true">✓ </span>{data.set_line ?? (data.cards.length === 0 && data.notice ? "" : "Your lineup is set — nothing to change.")}
                  {#if data.cards.length === 0 && data.notice}<Md text={data.notice} {ctx} />{/if}
                </p>
              {/if}
              {#snippet actionCard(a: WeekAction)}
                {@const why = a.cards.map((k) => data!.cards[k]).filter(Boolean)}
                <article class="space-y-2 {a.kind === 'change' ? 'rounded-lg border border-warn/40 bg-warn-soft p-4' : 'border-t border-line pt-3'}"
                  data-testid="action-card" data-kind={a.kind} data-submitted={a.submitted === null ? "unknown" : String(a.submitted)}>
                  <div class="flex flex-wrap items-center gap-1.5">
                    <span class="rounded-full px-2.5 py-0.5 text-xs font-bold uppercase tracking-wide {a.kind === 'change' ? 'bg-warn text-page' : a.kind === 'close' ? 'bg-raised text-ink-2' : 'bg-accent-soft text-accent'}"
                      data-testid="action-kind">{a.kind === "change" ? "⚠︎ " : a.kind === "close" ? "≈ " : "+ "}{ACTION_WORD[a.kind]}</span>
                    {#if a.slot_label}<span class="ll-label text-ink-2" data-testid="action-slot">{a.slot_label}</span>{/if}
                    {#if a.lock}<span class="ml-auto text-sm font-semibold text-ink-2" data-testid="action-lock">{a.lock.words}</span>{/if}
                  </div>
                  <p class="text-lg leading-snug font-semibold" data-testid="action-text"><Md text={a.action} {ctx} /></p>
                  {#if a.reason}
                    <!-- ---- II-4: a long explanation (the alternative drops) collapsed after its first sentence -->
                    {@const rs = splitLead(a.reason, 200)}
                    <p class="text-base leading-snug text-ink-2" data-testid="action-reason"><Md text={rs.lead} {ctx} /></p>
                    {#if rs.rest}
                      <details class="text-sm leading-snug text-ink-2" data-testid="action-reason-more">
                        <summary class="inline-flex min-h-8 cursor-pointer items-center gap-1 font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>More</summary>
                        <p class="mt-1"><Md text={rs.rest} {ctx} /></p>
                      </details>
                    {/if}
                  {/if}
                  <!-- ---- JB-2: Sleeper's pre-kickoff numbers lean the other way on this close call (and the season's tally) -->
                  {#if a.sleeper_lean}<p class="text-sm leading-snug text-ink-2" data-testid="sleeper-lean">{a.sleeper_lean}</p>{/if}
                  <!-- ---- IZ-4: the news about this decision's players (at most two, the newest first; the rest under Why) -->
                  {#if a.news?.length}<DecisionNews lines={a.news} />{/if}
                  {#if a.submitted_words}
                    <p class="text-sm leading-snug font-semibold {a.submitted ? 'text-good' : 'text-warn'}" data-testid="action-submitted">
                      {a.submitted ? "✓ " : "→ "}{a.submitted_words}
                    </p>
                  {/if}
                  {#if a.href}
                    <a class="inline-flex min-h-9 items-center rounded-sm border border-line-strong px-3 text-sm font-semibold hover:bg-raised"
                      href={withContext(a.href, ctx)} data-testid="action-open">{a.href_label ?? "See it on Waivers"} ›</a><!-- IN-5: "Find a quarterback on Waivers" -->
                  {/if}
                  {#if why.length || a.news_more?.length}
                    <details class="group" data-testid="action-why">
                      <summary class="inline-flex min-h-9 cursor-pointer items-center gap-1 text-sm font-semibold text-accent">
                        <span class="chev" aria-hidden="true">›</span>Why? The numbers behind it
                      </summary>
                      <div class="mt-1 space-y-3">
                        {#if a.news_more?.length}<DecisionNews lines={a.news_more} testid="decision-news-more" />{/if}<!-- IZ-4 -->
                        {#each why as c, ix (`${c.slot}#${ix}`)}
                          {@const cmp = compareHref(c)}
                          <div class="space-y-1 border-t border-line pt-2" data-testid="action-call">
                            <p class="text-base leading-snug"><span class="ll-label text-ink-3">{cardSlots(c)}</span> <Md text={cardCall(c, cardStatus(c, data!.lineup_full))} {ctx} />{#if c.alt_slot_label && c.chain_words} <span class="text-sm text-ink-2">({c.chain_words})</span>{/if}</p>
                            {#if c.why}<p class="text-sm leading-snug text-ink-2"><Md text={c.why} {ctx} /></p>{/if}
                            {#each whyBlocks(c) as b, j (j)}<p class="text-sm leading-snug text-ink-3"><Md text={b.text} {ctx} /></p>{/each}
                            {#if cmp}<a class="ll-link text-sm" href={withContext(cmp, ctx)}>Compare these players ›</a>{/if}
                          </div>
                        {/each}
                      </div>
                    </details>
                  {/if}
                </article>
              {/snippet}
              <!-- ---- IF-4: Decisions worth reviewing — a close call the lineup already follows stays in view ("No clear
                   upgrade", not "nothing to change"): the two names, the gap, who the lineup has, Compare -->
              {#snippet reviewCard(r: ReviewLine)}
                {@const cmp = reviewHref(r)}
                <article class="space-y-1.5 border-t border-line pt-3" data-testid="review-line" data-uncertain={String(r.matchup_uncertain)}>
                  <div class="flex flex-wrap items-center gap-1.5">
                    <span class="rounded-sm bg-raised px-2 py-0.5 text-sm font-bold text-ink-2" data-testid="review-kind">≈ No clear upgrade</span>
                    {#if r.slot_label}<span class="ll-label text-ink-2">{r.slot_label}</span>{/if}
                  </div>
                  <p class="text-base leading-snug" data-testid="review-words"><Md text={r.words} {ctx} /></p>
                  {#if r.sleeper_lean}<p class="text-sm leading-snug text-ink-2" data-testid="sleeper-lean">{r.sleeper_lean}</p>{/if}<!-- ---- JB-2 -->
                  {#if r.news?.length}<DecisionNews lines={r.news} />{/if}<!-- ---- IZ-4 -->
                  {#if r.news_more?.length}
                    <details class="text-sm" data-testid="review-news-more">
                      <summary class="inline-flex min-h-8 cursor-pointer items-center gap-1 font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>More news</summary>
                      <div class="mt-1"><DecisionNews lines={r.news_more} testid="decision-news-more" /></div>
                    </details>
                  {/if}
                  {#if cmp}
                    <a class="inline-flex min-h-9 items-center text-sm font-semibold text-accent" href={withContext(cmp, ctx)} data-testid="review-compare">Compare ›</a>
                  {/if}
                </article>
              {/snippet}
              <!-- ---- end IF-4 -->
              <!-- ---- IX-4: at most three decisions first, the most urgent first; the rest behind More -->
              {#each actions ?? [] as x, i (i)}{#if isReview(x)}{@render reviewCard(x)}{:else}{@render actionCard(x)}{/if}{/each}
              {#if decisions && decisions.more.length}
                <details class="group" data-testid="decisions-more">
                  <summary class="inline-flex min-h-10 cursor-pointer items-center gap-1 px-1 text-base font-semibold text-accent"
                    ><span class="chev" aria-hidden="true">›</span>More: {decisions.more.length} other {decisions.more.length === 1 ? "call" : "calls"}</summary
                  >
                  <div class="mt-2 space-y-2.5">
                    {#each decisions.more as x, i (i)}{#if isReview(x)}{@render reviewCard(x)}{:else}{@render actionCard(x)}{/if}{/each}
                  </div>
                </details>
              {/if}
              <!-- ---- end IX-4 -->
              {#if changed}
                <!-- ---- IF-4: What changed — the overlay's moves since the morning build and the week's news from the last
                     24 hours (at most five lines, the source and the time on each).
                     ---- II-4: second on the home (after the decisions, before the lineup's status); each line a decision
                     item — the decision status, the fact (sourced, timed; a long one behind More), why it matters here,
                     the forecast status, the next step; the game recaps apart, after the developments -->
                {@const parts = splitRecaps(changed.lines)}
                <section class="space-y-1.5 border-t border-line pt-3" data-testid="what-changed">
                  <h2 class="ll-label" data-testid="news-feed-title">{NEWS_FEED}</h2><!-- IN-5: was "What changed" -->
                  {#if changed.lines.length === 0}
                    <p class="text-sm text-ink-2" data-testid="changed-empty">{changed.empty}</p>
                  {:else}
                    {#snippet item(l: ChangedLine)}
                      {@const when = changedTime(l.at)}
                      {@const t = splitLead(l.text, 180)}
                      {@const nx = nextHref(l)}
                      <li class="space-y-1 text-sm leading-snug" data-testid="changed-line" data-kind={l.kind} data-decision={l.decision_status ?? ""} data-forecast={l.forecast_status ?? ""}>
                        {#if l.decision_status}
                          <span class="inline-block rounded-sm px-1.5 py-0.5 text-xs font-bold {DECISION_CHIP[l.decision_status]}" data-testid="changed-decision"
                            >{DECISION_MARK[l.decision_status]}{l.decision_words}</span
                          >
                        {/if}
                        <p>
                          {#if l.kind === "news" && l.player_name}<span class="font-semibold">{l.player_name}:</span>{/if}
                          <span class={l.kind === "status" ? "text-warn" : "text-ink"}>{t.lead}</span>
                          <span class="text-ink-3"
                            >{SEP}{#if l.url}<a class="ll-link" href={l.url} target="_blank" rel="noopener noreferrer">{l.source ?? "source"} ↗</a
                              >{:else}{l.source ?? ""}{/if}{#if when}{SEP}<time datetime={l.at} title={when.exact}>{when.ago}</time>{/if}</span
                          >
                        </p>
                        {#if t.rest}
                          <details class="text-ink-2" data-testid="changed-more">
                            <summary class="inline-flex min-h-8 cursor-pointer items-center gap-1 text-xs font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>More</summary>
                            <p class="mt-0.5">{t.rest}</p>
                          </details>
                        {/if}
                        {#if l.why_here || l.forecast_words}
                          <p class="text-xs text-ink-3" data-testid="changed-context">
                            {#if l.why_here}<span data-testid="changed-why">{l.why_here}</span>{/if}{#if l.why_here && l.forecast_words}{SEP}{/if}{#if l.forecast_words}<span
                                data-testid="changed-forecast">{l.forecast_words}</span
                              >{/if}
                          </p>
                        {/if}
                        {#if nx && l.next_step}
                          <a class="inline-flex min-h-8 items-center text-xs font-semibold text-accent" href={withContext(nx, ctx)} data-testid="changed-next">{l.next_step.label} ›</a>
                        {/if}
                      </li>
                    {/snippet}
                    <ul class="space-y-2.5">
                      {#each parts.developments as l, i (i)}{@render item(l)}{/each}
                    </ul>
                    {#if parts.recaps.length}
                      <h3 class="ll-label pt-1 text-ink-3" data-testid="changed-recaps">Game recaps</h3>
                      <ul class="space-y-2.5">
                        {#each parts.recaps as l, i (i)}{@render item(l)}{/each}
                      </ul>
                    {/if}
                  {/if}
                </section>
              {/if}
              {#if !allSet && data.set_line && !decisions?.more.length}<!-- IX-4: More lists the rest -->
                <p class="px-1 text-base leading-snug text-ink-2" data-testid="set-line"><span class="text-good" aria-hidden="true">✓ </span>{data.set_line}</p>
              {/if}
              <div class="space-y-1 px-1" data-testid="where-to-change">
                {#if data.edit_link}
                  <a class="ll-control primary" href={data.edit_link.url} target="_blank" rel="noopener noreferrer"
                    data-testid="edit-link">{data.edit_link.label} ↗</a>
                {/if}
                {#if data.nothing_submitted}<p class="text-sm leading-snug text-ink-2" data-testid="nothing-submitted">{data.nothing_submitted}</p>{/if}
              </div>
              <!-- ---- end IF-4 -->
            </div>
          {:else}
          <h2 class="ll-label">The calls that matter</h2>
          {#if data.cards.length === 0 && data.notice}
            <p class="rounded-lg bg-raised p-4 text-base" data-testid="no-calls"><Md text={data.notice} {ctx} /></p>
          {/if}
          {#each data.cards as c, ix (`${c.slot}#${ix}`)}
            <!-- ---- IB-3: the status chip first, the call in one line (both names), the strength, IA-1's one reason (last
                 names), Compare these players; the odds, the ranges and the numbers behind Why? -->
            {@const st = cardStatus(c, data.lineup_full)}
            {@const strength = cardStrength(c)}
            {@const cmp = compareHref(c)}
            {@const more = whyBlocks(c)}
            <article class="relative space-y-2 overflow-hidden rounded-lg border border-line bg-surface p-4 pl-5" style="box-shadow:var(--ll-shadow)"
              data-testid="decision-card" data-status={st ?? "unknown"}>
              <div class="flex flex-wrap items-center gap-1.5">
                {#if st}
                  <span class="rounded-sm px-2 py-0.5 text-sm font-bold {st === 'change' ? 'bg-warn-soft text-warn' : st === 'set' ? 'bg-accent-soft text-accent' : 'bg-raised text-ink-2'}"
                    data-testid="card-status">{st === "change" ? "⚠︎ " : st === "set" ? "✓ " : "≈ "}{STATUS_WORD[st]}</span>
                {/if}
                <span class="ll-label text-ink-3" data-testid="card-slot">{cardSlots(c)}</span>
                <span class="ml-auto text-sm font-semibold text-ink-2" data-testid="card-strength">{STRENGTH_WORD[strength]}</span>
              </div>
              <p class="text-lg leading-snug" data-testid="card-call"><Md text={cardCall(c, st)} {ctx} /></p>
              {#if c.alt_slot_label && c.chain_words}
                <!-- ---- JW-1: the other player does not play this slot: say where he goes and who slides over -->
                <p class="text-sm leading-snug text-ink-2" data-testid="card-chain">{c.chain_words}.</p>
              {/if}
              {#if c.why}
                <p class="text-base leading-snug text-ink-2" data-testid="card-why"><Md text={c.why} {ctx} /></p>
              {/if}
              <div class="flex flex-wrap items-center gap-2 pt-0.5">
                {#if cmp}
                  <a class="inline-flex min-h-9 items-center rounded-sm border border-line-strong px-3 text-sm font-semibold hover:bg-raised"
                    href={withContext(cmp, ctx)} data-testid="card-compare">Compare these players</a>
                {/if}
              </div>
              {#if more.length}
                <details class="group" data-testid="card-why-more">
                  <summary class="inline-flex min-h-9 cursor-pointer items-center gap-1 text-sm font-semibold text-accent">
                    <span class="chev" aria-hidden="true">›</span>Why?
                  </summary>
                  <div class="mt-1 space-y-1.5">
                    {#each more as b, i (i)}
                      <p class="text-sm leading-snug text-ink-3" data-testid="card-small-print"><Md text={b.text} {ctx} /></p>
                    {/each}
                  </div>
                </details>
              {/if}
              <span class="absolute inset-y-0 left-0 w-1 {st === 'change' ? 'bg-warn' : 'bg-accent'}" aria-hidden="true"></span>
            </article>
          {/each}
          {/if}
          {#if dynasty && team !== null}<LongTermRow {league} {team} />{/if}<!-- ---- MW-2: under the weekly decision -->
          {#if team !== null}<WeekSeasonStory c={wctx} {league} {team} place="low" />{/if}<!-- ---- MS-1: a playoff team's story, below the actions -->
        </section>

        <div class="space-y-3">
          <section class="space-y-2 rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)">
            <!-- IA-1: one plain header (Andrew did not understand "Your full lineup: every slot, how close each call is …")
                 ---- IX-4 (the review § 1): the table is the recommendation and says so — the lineup the calls above add up
                 to (a close call that keeps a player puts him in the slot), its own total, and how it differs from the
                 lineup set in the provider where that is known (one line above; each row that differs says who is there now) -->
            <div>
              <div class="flex flex-wrap items-baseline justify-between gap-2">
                <h2 class="text-xl leading-tight font-bold" data-testid="lineup-head">Recommended lineup</h2>
                <!-- the redesign: the total in the header (was the table's foot) -->
                {#if rec?.total != null}<p class="tabnum text-xl font-bold text-ink"><span data-testid="lineup-total">{rec.total.toFixed(1)}</span> pts</p>{/if}
              </div>
              <p class="text-sm leading-snug text-ink-3" data-testid="lineup-caption">Who we would start, by our projections and the calls above — tap a name for his card.</p>
              {#if rec?.words}<p class="mt-1 text-sm leading-snug font-semibold {rec.changes ? 'text-warn' : 'text-good'}" data-testid="lineup-vs-provider"
                  >{rec.changes ? "≠ " : "✓ "}{rec.words}</p
                >{/if}
            </div>
            {#if avail?.changes?.length && !changed}<!-- IF-4: What changed carries them (an answer from before keeps them here) -->
              <ul class="space-y-1 text-sm leading-snug text-warn" data-testid="availability-changes">
                {#each avail.changes as c, i (i)}<li>{c}</li>{/each}
              </ul>
            {/if}
            {#if recRows.length}
              <LineupTable rows={recRows} {ctx} testid="lineup" margins pane={(row) => lineupPane(row, data!.lineup_full)} /><!-- IF-4: margins; IX-4: the recommendation, its total -->
              <!-- ---- IG-1: the total counts a starter with no projection as 0: say how many -->
              {#if data.unvalued_words}<p class="text-sm leading-snug text-ink-3" data-testid="unvalued-words">{data.unvalued_words}</p>{/if}
              <!-- ---- IT-3: what the numbers are and what has been checked; a quarterback whose starter is unclear or disputed says so in a lineup's words -->
              <ProvenanceLine p={prov(data)?.provenance} caveats={prov(data)?.caveats} testid="myweek-provenance" />
            {:else}
              <p class="text-sm text-ink-3">No proposed lineup for this week yet.</p>
            {/if}
          </section>

          <!-- ---- IF-4 (the review's table: the bench section repeated every starter first): the bench and who can't play only -->
          <Expander title="The bench and who can't play" testid="lineup-full">
            <LineupTable rows={benchRows} full {ctx} testid="lineup-full-table" pane={(row) => lineupPane(row, data!.lineup_full)} /><!-- IX-4: the recommendation's bench -->
          </Expander>
          {#if data.howto}
            <Expander title="How to read this" testid="howto"><Md text={data.howto} {ctx} block class="text-base leading-snug" /></Expander>
          {/if}
          <Expander title="Movers on your roster (last 3 games vs before)" testid="movers">
            {#if data.movers.length === 0}
              <p class="text-sm text-ink-3">No trend calls yet — nothing is called before a player's fourth game.</p>
            {:else}
              <ul class="divide-y divide-line text-base">
                {#each data.movers as m, i (i)}
                  <li class="py-2">
                    {#if m.gsis_id}<a class="ll-link" href={withContext(`/player/${m.gsis_id}`, ctx)}>{m.player_name}</a>{:else}{m.player_name}{/if}
                    <span class="text-ink-3"> · {m.position}</span>
                    {#if m.momentum !== null}<span class="tabnum float-right text-ink-2">{m.momentum > 0 ? "+" : ""}{m.momentum.toFixed(2)}</span>{/if}
                    <div class="text-sm text-ink-3">{m.tags ?? ""}</div>
                  </li>
                {/each}
              </ul>
            {/if}
          </Expander>
          <a class="block rounded-lg border border-line bg-surface p-4 text-base font-semibold" href={withContext("/trends?who=mine", ctx)} data-testid="to-research"
            >Who's above or below expectation <span class="text-accent">›</span></a
          >
        </div>
      </div>
    {:else if data.notice}
      <p class="rounded-lg bg-raised p-4" data-testid="week-notice">{data.notice}</p>
      <!-- ---- MW-2: the offseason keeps the long-term tools (dynasty) and the season's wrap-up (redraft) -->
      {#if team !== null}
        {#if dynasty}<LongTermRow {league} {team} />{:else if wctx}<SeasonWrap c={wctx} {league} {team} />{/if}
      {/if}
    {/if}
  {/if}

  <!-- ---- IG-3: an MFL league's own roster freshness ("MFL rosters updated 2:51 AM ET ›", the exact time on tap): when
  the rosters export this answer was built from was read from MyFantasyLeague; IF-4's line below is the morning build's -->
  {#if data?.roster_updated_at}
    {@const mu = changedTime(data.roster_updated_at)}
    {#if mu}
      <details class="pt-2 text-xs leading-snug text-ink-3" data-testid="mfl-updated">
        <summary class="inline-flex min-h-9 cursor-pointer items-center gap-1"
          >{data.roster_source ?? "MFL"} rosters updated <time datetime={data.roster_updated_at} title={mu.exact} data-testid="mfl-updated-time">{clockET(data.roster_updated_at)}</time>
          <span class="chev" aria-hidden="true">›</span></summary
        >
        <p class="mt-1" data-testid="mfl-updated-exact">
          Rosters and lineups read from MyFantasyLeague {mu.exact} ({mu.ago}); {APP_NAME} reads them again after 10 minutes. The projections are the morning build's.
        </p>
      </details>
    {/if}
  {/if}
  <!-- ---- end IG-3 -->
  {#if status?.freshness}
    <!-- ---- IF-4: "Updated 3 h ago" (the exact time and the feed names behind a tap) in place of the feed list -->
    {@const upd = changedTime(status.updated_at ?? null)}
    {@const ck = data?.clocks}<!-- ---- II-4 -->
    {@const inj = stampET(ck?.injuries_checked ?? avail?.checked_at ?? null)}
    {@const nw = changedTime(ck?.news ?? null)}
    <footer class="pt-2 text-xs leading-snug text-ink-3" data-testid="freshness">
      {#if upd}
        <details data-testid="updated">
          <!-- ---- II-4: the three clocks apart — data built · injuries checked · news (stamps, never a stale warning) -->
          <summary class="inline-flex min-h-9 cursor-pointer flex-wrap items-center gap-x-1"
            >Data built <time datetime={status.updated_at} title={upd.exact} data-testid="updated-ago">{upd.ago}</time>{#if inj}<span data-testid="clock-injuries"
                >{SEP}Injuries checked {inj}</span
              >{/if}{#if nw}<span data-testid="clock-news">{SEP}News <time datetime={ck?.news} title={nw.exact}>{nw.ago}</time></span>{/if}{#if staleWords}<span class="text-warn" data-testid="updated-late">&nbsp;· the morning update did not run</span>{/if} <span class="chev" aria-hidden="true">›</span></summary
          >
          <p class="mt-1" data-testid="updated-exact">Last data load {upd.exact}.</p>
          {#if inj}<p data-testid="clock-injuries-exact">The injury report was last checked {inj}; it is read again every few minutes.</p>{/if}
          {#if nw}<p data-testid="clock-news-exact">The newest news item above was published {nw.exact}.</p>{/if}
          <!-- ---- end II-4 -->
          {#if staleWords}<p class="mt-1 font-semibold text-warn" data-testid="updated-stale">{staleWords}</p>{/if}<!-- ---- IH-1 -->
          <p class="mt-1"><Md text={status.freshness} /></p>
        </details>
      {:else}
        {#if staleWords}<p class="font-semibold text-warn" data-testid="updated-stale">{staleWords}</p>{/if}<!-- ---- IH-1 -->
        <Md text={status.freshness} />
      {/if}
    </footer>
  {/if}
</main>
