<script lang="ts">
  import { APP_NAME } from "../lib/brand"; // ---- IG-3
  import { ApiError, get, paths, peek, Unauthorized, type MyWeek, type Status, type UserLeagues } from "../lib/api";
  import { decisionPaths, type Waivers } from "../lib/api"; // ---- IE-1
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { learnLeagueName } from "../lib/names.svelte";
  import { checkedLine } from "../lib/week";
  import { decisionsOf, matchupOf, rankLine } from "../lib/week"; // ---- IX-4
  import type { RecommendedRow, ReviewLine } from "../lib/api"; // ---- IX-4
  // ---- IB-3: the card's default content for an answer from before the actions (Wave I-E)
  import { cardCall, cardSlots, cardStatus, cardStrength, compareHref, STATUS_WORD, STRENGTH_WORD, whyBlocks } from "../lib/week";
  import type { Availability, AvailabilityStatus } from "../lib/shapes";
  import { restoreScroll } from "../lib/router.svelte";
  import { ago } from "../lib/card"; // ---- IF-4
  import { lineupPane } from "../lib/pane.svelte"; // ---- IB-1: a lineup name opens the research pane
  import Expander from "../components/Expander.svelte";
  import LineupTable from "../components/LineupTable.svelte";
  import ProvenanceLine from "../components/provenance/ProvenanceLine.svelte"; // ---- IT-3
  import Md from "../components/Md.svelte";
  // ---- IH-1: the error card (the API down, a 500, still waiting)
  import ErrorCard from "../components/ErrorCard.svelte";
  import { forget } from "../lib/api";
  import { failureOf, SLOW_MS, SLOW_WORDS, type Failure } from "../lib/remote.svelte";
  import { stampET } from "../lib/feed"; // II-4: the clocks
  import type { DecisionCaveat, Provenance } from "../lib/api"; // IT-3
  // ---- MW-2: the season wrap-up for a bracket-eliminated redraft team, the dynasty row
  import { FINAL_WORDS, isDynasty, seasonWrapFirst } from "../lib/weekContext";
  import LongTermRow from "../components/week/LongTermRow.svelte";
  import SeasonWrap from "../components/week/SeasonWrap.svelte";
  // ---- WK-A (ISAF "My Week refresh", brief § A): identity → scoreboard → one decision area → lineup (full / focused);
  // desktop: the scoreboard across, the decision and the league shortcuts left, the full lineup right; a phone: one
  // column, the scoreboard and the decision first. The view models are lib/weekView.ts (read-only over the answer).
  import { boardOf, callNewsKeys, decisionOf, identityOf, weekStateOf, type WeekRow } from "../lib/weekView";
  // ---- ISAF Week & Team (2026-12-20): identity + scoreboard are one region (WeekHero)
  import RunMatchupWatch from "../components/week/RunMatchupWatch.svelte";
  import WeekHero from "../components/week/WeekHero.svelte";
  import WeekDecision from "../components/week/WeekDecision.svelte";
  import WeekLineup from "../components/week/WeekLineup.svelte";
  import WeekNews from "../components/week/WeekNews.svelte";
  // ---- end WK-A
  import WeekSeasonStory from "../components/season/WeekSeasonStory.svelte"; // ---- MS-1: the season's story card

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
  // ---- end IH-1

  const ctx = $derived({ league, team });
  const leagueRow = $derived(options.find((l) => l.league_id === league) ?? null);
  // the user signed in with a username and has no team in this league (a commissioner-only league)
  const noTeamHere = $derived(!!mine && !!leagueRow?.mine && leagueRow.roster_id === null);
  // ---- IX-4: ONE matchup summary (the API's `matchup`, else built from the answer's own numbers)
  const mu = $derived(data ? matchupOf(data) : null);
  const rank = $derived(data ? rankLine(data) : "");
  // I0-A: the availability overlay — when injuries were last checked (WK-A: shown with the affected call)
  const avail = $derived((data as (MyWeek & { availability?: Availability | null }) | null)?.availability ?? null);
  const checked = $derived(
    checkedLine(avail?.checked_at ?? (status as (Status & { availability?: AvailabilityStatus }) | null)?.availability?.checked_at),
  );

  // ---- IE-1: Waivers' claim when it changes this week's starters (fetched after the page shows, never blocking it)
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
  const review = $derived(data?.review ?? []);
  const decisions = $derived(data && data.actions !== undefined ? decisionsOf<ReviewLine>(data, waivers, review) : null);
  const changed = $derived(data?.changed ?? null);
  const rec = $derived(data?.recommended ?? null);
  const recRows = $derived<RecommendedRow[]>(rec?.rows ?? data?.lineup ?? []);
  const benchRows = $derived(rec?.bench ?? data?.lineup_full.filter((r) => r.role !== "starter") ?? []);
  // ---- MW-2
  const wctx = $derived(data?.context ?? null);
  const wrapFirst = $derived(seasonWrapFirst(wctx, data?.league_type));
  const dynasty = $derived(isDynasty(data));
  // ---- WK-A: the view models
  const ident = $derived(data ? identityOf(data) : null);
  const board = $derived(data ? boardOf(data, mu, rank) : null);
  const wstate = $derived(data ? weekStateOf(data, mu) : "offseason");
  const dec = $derived(data && data.actions !== undefined ? decisionOf(data, decisions ? [...decisions.first, ...decisions.more] : []) : null);
  const closed = $derived(wstate === "final" ? FINAL_WORDS : wstate === "bye" ? "You have a bye this week: no matchup and no lineup to set." : null);
  const newsSkip = $derived(data ? callNewsKeys(data) : new Set<string>());
  // the next useful task leads after the decision when the week holds nothing to decide (a final, a bye) or the bracket
  // has eliminated a redraft team (the season wrap-up); otherwise it follows the lineup
  const promote = $derived(wrapFirst || wstate === "final" || wstate === "bye");
  // ISAF Week & Team: the season story leads only when nothing this week is left to decide
  const storyFirst = $derived((wstate === "final" || wstate === "bye" || wstate === "nomatch") && !(dec && (dec.state === "moves" || dec.state === "tossups")));
  const redraftWrap = $derived(!dynasty && !!wctx && (wrapFirst || wctx.season_over || wstate === "final"));
  const wrapNote = $derived(wctx && !wrapFirst && !wctx.season_over && wstate === "final" ? "This week's games are final. Catch up on the season so far." : null);
  const stamps = $derived.by(() => {
    const out: { label: string; at: string }[] = [];
    const built = stampET(data?.clocks?.data_built ?? status?.updated_at ?? null);
    if (built) out.push({ label: "Projections built", at: built });
    const inj = stampET(data?.clocks?.injuries_checked ?? avail?.checked_at ?? null);
    if (inj) out.push({ label: "Injuries checked", at: inj });
    return out;
  });
  let lineupView = $state<"full" | "focus">("full");
  $effect(() => {
    void league;
    void team;
    lineupView = "full";
  });
  function reviewCalls() {
    lineupView = "focus";
    requestAnimationFrame(() => document.getElementById("week-lineup")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }
  const tdl = $derived(wctx?.trade_deadline && wctx.trade_deadline.state !== "none" ? wctx.trade_deadline : null);
  // ---- end WK-A
  const SEP = " · ";
  function changedTime(iso: string | null): { ago: string; exact: string } | null {
    if (!iso) return null;
    const t = new Date(iso);
    if (Number.isNaN(t.getTime())) return null;
    const exact = t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    return { ago: ago(iso), exact: `${exact} ET` };
  }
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
    <!-- ---- ISAF Week & Team: ONE scoreboard region (identity + the two totals + the ring); a bye / no opponent / the
         offseason: the identity alone (the line below says why there is no score) -->
    {#if ident}
      <WeekHero id={ident} team={data.team_name} c={wctx} board={data.week !== null && wstate !== "bye" ? board : null} rankSentence={rank} {stamps} {ctx} {dynasty} dim={loading}
        totals={rec?.totals ?? null} basis={mu?.lineup_basis ?? null} platform={rec?.platform_name ?? data.platform_name ?? "Sleeper"} />
    {/if}

    <!-- ---- IH-1: the stale banner (kept off by the PO call of 2026-10-04: `staleWords` is null) -->
    {#if staleWords}
      <p class="flex items-start gap-2 rounded-md bg-warn-soft px-3 py-2 text-sm leading-snug font-semibold text-warn" role="status" data-testid="stale-banner">
        <span aria-hidden="true">⚠︎</span><span>{staleWords}</span>
      </p>
    {/if}

    {#if data.week !== null}
      {#if !(board && wstate !== "bye")}
        <p class="rounded-lg border border-line bg-surface px-inset py-3 text-base text-ink-2" data-testid="week-nomatch">
          <!-- a bye is the only positive "no opponent" (context.bye from the bracket). Otherwise a null matchup can mean the
               provider did not answer (opponent_note "busy" / "sleeper_unavailable"), no matchup row in the nightly yet, or
               an eliminated team without a consolation game: the API cannot tell these apart, so the words stay neutral -->
          {wstate === "bye" ? "Bye this week: no matchup to play." : "Matchup not available."}
          {#if rank}<span class="block text-sm text-ink-3"><span class="ll-label mr-1">Weekly lineup rank</span><Md text={rank} {ctx} /></span>{/if}
        </p>
      {/if}

      <!-- ---- WK-A layout: a phone stacks every block in one column (`contents` + order); from 1024 px the decision and
           the league shortcuts sit left, the full lineup and its supporting detail right -->
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] wide:items-start" data-testid="week-body" data-state={wstate}>
        <div class="contents wide:flex wide:flex-col wide:gap-gap">
          <div class="order-1 min-w-0 wide:order-none">
            {#if dec}
              <WeekDecision {dec} {data} {ctx} {checked} {closed} onreview={reviewCalls} dim={loading} />
            {:else}
              <section class="space-y-2.5" data-testid="week-legacy">
                {#if checked}<p class="text-sm text-ink-3" data-testid="injuries-checked">{checked}</p>{/if}<!-- I0-A: with the calls -->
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
              </section>
            {/if}
          </div>
          {#snippet shortcuts()}
            {#if team !== null}
              {#if dynasty}<LongTermRow {league} {team} />{:else if redraftWrap && wctx}<SeasonWrap c={wctx} {league} {team} compact note={wrapNote} />{/if}
            {/if}
            {#if tdl}
              <a class="flex min-h-11 items-center justify-between gap-2 rounded-lg border border-line bg-surface px-inset py-2 text-sm hover:bg-raised" href={withContext("/waivers", ctx)} data-testid="week-moves">
                <span class="min-w-0"><span class="block font-semibold text-ink">Moves</span><span class="block text-xs text-ink-3" data-testid="trade-deadline" data-state={tdl.state}>{tdl.words}</span></span>
                <span class="text-accent" aria-hidden="true">›</span>
              </a>
            {/if}
          {/snippet}
          <!-- ---- ISAF Week & Team: ONE supporting story (MS-1's), once: right after an active game's decision (a
               consolation game with unlocked moves is a game too); first when the week holds nothing to decide -->
          {#if team !== null}<div class="min-w-0 space-y-3 wide:order-none {storyFirst ? 'order-0' : 'order-2'}" data-testid="week-story-slot"><WeekSeasonStory c={wctx} {league} {team} />
              <!-- rm1.0 (Build B): at most one "Matchup to watch", research only, while games are still to play; fetched on
                   its own and silent when there is no clear call (never Mixed), so it never blocks Week -->
              {#if wstate !== "final" && wstate !== "bye" && wstate !== "offseason"}<RunMatchupWatch {league} {team} {ctx} {onauth} />{/if}</div>{/if}
          <div class="min-w-0 space-y-3 wide:order-none {promote ? 'order-2' : 'order-4'}" data-testid="week-shortcuts">{@render shortcuts()}</div>
          <div class="order-5 min-w-0 wide:order-none">
            {#if changed}
              <WeekNews lines={changed.lines} skip={newsSkip} {ctx} />
            {:else if avail?.changes?.length}
              <ul class="space-y-1 text-sm leading-snug text-warn" data-testid="availability-changes">
                {#each avail.changes as c, i (i)}<li>{c}</li>{/each}
              </ul>
            {/if}
          </div>
        </div>

        <div class="contents wide:flex wide:flex-col wide:gap-gap">
          <div class="order-3 min-w-0 wide:order-none">
            <WeekLineup {rec} rows={recRows as WeekRow[]} focus={dec?.focus ?? new Set()} week={data.week} live={mu?.state === "live"} {ctx}
              pane={(row) => lineupPane(row, data!.lineup_full)} bind:view={lineupView} />
          </div>
          <!-- ---- WK-A § A.5: bench, methodology, movers and data status after the core -->
          <div class="order-6 min-w-0 space-y-3 wide:order-none" data-testid="week-more">
            {#if data.unvalued_words}<p class="px-1 text-sm leading-snug text-ink-3" data-testid="unvalued-words">{data.unvalued_words}</p>{/if}<!-- IG-1 -->
            <!-- ---- IF-4: the bench and who can't play only -->
            <Expander title="The bench and who can't play" testid="lineup-full">
              <LineupTable rows={benchRows} full {ctx} testid="lineup-full-table" pane={(row) => lineupPane(row, data!.lineup_full)} />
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
            <a class="flex min-h-11 items-center rounded-lg border border-line bg-surface px-4 py-2 text-base font-semibold" href={withContext("/trends?who=mine", ctx)} data-testid="to-research"
              >Who's above or below expectation <span class="ml-1 text-accent">›</span></a
            >
            <!-- ---- IT-3: what the numbers are and what has been checked (data status) -->
            <ProvenanceLine p={prov(data)?.provenance} caveats={prov(data)?.caveats} testid="myweek-provenance" />
          </div>
        </div>
      </div>
    {:else if data.notice}
      <p class="rounded-lg bg-raised p-4" data-testid="week-notice">{data.notice}</p>
      <!-- ---- MW-2 / WK-A: the offseason keeps the long-term tools (dynasty) and the season's wrap-up (redraft); no odds, no countdown -->
      {#if team !== null}
        {#if dynasty}<LongTermRow {league} {team} />{:else if wctx}<SeasonWrap c={wctx} {league} {team} compact />{/if}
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
