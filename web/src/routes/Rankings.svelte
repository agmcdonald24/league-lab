<script lang="ts">
  // ---- IP-2 (Wave I-P): Rankings — this week's (or the rest of the season's) rankings at a position, for anyone, in the
  // scoring the bar holds (the league's own with a league). GET /api/rankings: the rank, the player, his game, the
  // projection with its range as a bar, his status, the defense's matchup tone (never the corner: Wave I-O graded it, no
  // measurable effect), who has him (with a league), and tiers drawn as lines (a tier = players the first of them
  // outscores in fewer than 55 weeks in 100). A row opens the player's pane; two to four picked rows go to Compare, whose
  // first answer is "Who should I start?". Everything the screen shows is in the URL (position, view, q, off, pick).
  import { rankingsPath, type RankPosition, type RankRow, type Rankings } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { openPane } from "../lib/pane.svelte";
  import { isRef, refLabel } from "../lib/refleague";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import type { Tone } from "../lib/research";
  import { fmt, teamLabel } from "../lib/theme";
  import ErrorCard from "../components/ErrorCard.svelte";
  import Headshot from "../components/Headshot.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import TeamBadge from "../components/TeamBadge.svelte";
  import ProvenanceLine from "../components/provenance/ProvenanceLine.svelte"; // ---- IR-4
  import ToneChip from "../components/matchups/ToneChip.svelte";
  import NotPlaying from "../components/availability/NotPlaying.svelte"; // ---- IS-1
  import {
    bar,
    compareHref,
    kickoff,
    LIMIT,
    MAX_PICKS,
    picksOf,
    PLURAL,
    POSITIONS,
    positionOf,
    scaleOf,
    STATE_WORD,
    statusOf,
    tierBreak,
    togglePick,
    VIEWS,
    viewOf,
  } from "../components/rankings/rank";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const params = $derived(route.current.params);
  const pos = $derived(positionOf(params.get("position")));
  const view = $derived(viewOf(params.get("view")));
  const qParam = $derived(params.get("q") ?? "");
  const offset = $derived(Math.max(0, Math.min(1000, Number(params.get("off") ?? 0) || 0)));
  const picks = $derived(picksOf(params.get("pick")));
  // ---- ISAF B (Rankings): "My players" — the URL's `mine=1`, only with a league and a team (ownership is per league)
  const mineParam = $derived(params.get("mine") === "1");
  const MINE_LIMIT = 200; // the API's largest page (rankings_api.MAX_LIMIT)
  const browsing = $derived(isRef(league));
  const scoringName = $derived(browsing ? refLabel(league) : (options.find((o) => o.league_id === league)?.name ?? "this league"));

  let tierHelp = $state(false); // ISAF B: the tier rule on demand
  let q = $derived(qParam); // a Back, a shared link: the box shows the URL's search; typing writes it
  let timer: ReturnType<typeof setTimeout> | undefined;
  function onq() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const s = q.trim();
      if (s.length === 1) return; // one letter is not a search yet
      setParams({ q: s || null, off: null });
    }, 250);
  }
  $effect(() => () => clearTimeout(timer));

  const r = new Remote<Rankings>();
  // My players reads the position's first MINE_LIMIT rows (the API's largest page) and keeps the team's own: a page of
  // 50 would hide anyone ranked below it. The order and the ranks are the API's.
  const mine = $derived(mineParam && !browsing && team !== null);
  // a My players answer without ownership (the roster read failed): this league/team/position/view/search falls back to
  // the normal page — the pager, 50 rows — instead of showing the top 200 as "yours"
  let unowned = $state<string | null>(null);
  const mineKey = $derived(`${league}|${team}|${pos}|${view}|${qParam}`);
  const fetchMine = $derived(mine && unowned !== mineKey);
  const path = $derived(rankingsPath(league, { position: pos, view, q: qParam, offset: fetchMine ? 0 : offset, limit: fetchMine ? MINE_LIMIT : LIMIT }));
  $effect(() => r.load(path, onauth, true));
  const d = $derived(r.data);
  const all = $derived(d?.rows ?? []);
  // ownership is known only when the API sent the field (a league, the roster read succeeded)
  const owners = $derived(!browsing && all.some((x) => "rostered_by_roster_id" in x));
  $effect(() => {
    if (fetchMine && d && !r.loading && !r.error && !owners) unowned = mineKey;
  });
  // one flag for the filter, the count line, the pager and the 200-row read
  const filtering = $derived(fetchMine && owners);
  const rows = $derived(filtering ? all.filter((x) => x.rostered_by_roster_id === team) : all);
  const scale = $derived(scaleOf(rows, view));
  const posItems = $derived(
    ((d?.positions?.length ? d.positions : POSITIONS) as RankPosition[]).map((p) => ({ key: p, label: p === "FLEX" ? "Flex" : p })),
  );
  const shown = $derived(d ? { from: d.total ? d.offset + 1 : 0, to: d.offset + rows.length } : null);
  const posShort = $derived(pos === "FLEX" ? "Flex" : pos);
  // "Week 15 · 167 WR · 15 tiers" — every number from the payload
  const summary = $derived.by(() => {
    if (!d || d.notice) return null;
    const when = view === "week" ? (d.week != null ? `Week ${d.week}` : "This week") : d.from_week && d.last_week ? `Weeks ${d.from_week}–${d.last_week}` : "Rest of season";
    const n = qParam.trim().length >= 2 ? `${d.total} ${posShort} named like “${qParam.trim()}”` : `${d.total} ${posShort}`;
    // the tier count is the whole position's: beside a search's few names it would be a count of something else
    return [when, n, d.tiers && qParam.trim().length < 2 ? `${d.tiers} tier${d.tiers === 1 ? "" : "s"}` : null].filter(Boolean).join(" · ");
  });
  const lastPage = $derived(d ? Math.floor(Math.max(0, d.total - 1) / LIMIT) * LIMIT : 0);
  const pickedNames = $derived(new Map(rows.filter((x) => x.gsis_id && picks.includes(x.gsis_id)).map((x) => [x.gsis_id as string, x.player_name])));

  const owner = (x: RankRow) => (team !== null && x.rostered_by_roster_id === team ? "Yours" : (x.rostered_by_team ?? "Free agent"));
  const range = (x: RankRow) => (x.p10 == null || x.p90 == null ? "no range" : `${fmt.whole(x.p10)}–${fmt.whole(x.p90)}`);
  // ---- IQ-4: a player on a bye is ranked by his remaining games; his row says so
  const game = (x: RankRow) =>
    x.opponent ? `${x.is_home === false ? "at" : "vs"} ${teamLabel(x.opponent)}` : x.bye_this_week ? "Bye this week" : "no game this week";
  // ---- end IQ-4
  const when = (x: RankRow) => (x.game_state ? STATE_WORD[x.game_state] : kickoff(x.kickoff_at));
  function pick(g: string | null) {
    if (!g) return;
    const next = togglePick(picks, g);
    setParams({ pick: next.length ? next.join(",") : null });
  }
  function open(x: RankRow) {
    if (x.gsis_id) openPane(x.gsis_id, { from: "list", context: { name: x.player_name } });
  }
  const GRID =
    "wide:grid wide:items-center wide:gap-3 " +
    "wide:grid-cols-[2rem_minmax(12rem,1.6fr)_minmax(7rem,0.8fr)_minmax(13rem,1.7fr)_minmax(6.5rem,0.7fr)_minmax(7rem,0.8fr)]";
</script>

<main class="space-y-4" data-testid="rankings">
  <ScreenHead eyebrow={browsing ? `Rankings / ${scoringName}` : "Research / Rankings"} title={view === "week" ? "Who to start this week" : "Rest-of-season rankings"} testid="rankings-head">
    {#snippet answer()}
      {#if summary}
        <span data-testid="rankings-answer"><span class="font-semibold text-ink" data-testid="rankings-summary">{summary}</span> · {d?.scoring} scoring</span>
      {:else}
        Every player ranked by his projection in {scoringName} scoring.
      {/if}
    {/snippet}
  </ScreenHead>

  <!-- ISAF B: position, period and search in one row (selects keep 44 px and fit 320 px); the tier rule on demand -->
  <div class="space-y-2 wide:flex wide:flex-wrap wide:items-end wide:gap-x-4 wide:space-y-0" data-testid="rankings-controls">
    <div class="flex flex-wrap items-end gap-2">
      <label class="flex flex-col gap-0.5">
        <span class="ll-label">Position</span>
        <select class="ll-input min-h-11 px-2 py-1.5 text-sm" value={pos} onchange={(e) => setParams({ position: e.currentTarget.value, off: null })} data-testid="rankings-pos">
          {#each posItems as it (it.key)}<option value={it.key}>{it.label}</option>{/each}
        </select>
      </label>
      <label class="flex flex-col gap-0.5">
        <span class="ll-label">Period</span>
        <select class="ll-input min-h-11 px-2 py-1.5 text-sm" value={view} onchange={(e) => setParams({ view: e.currentTarget.value === "week" ? null : e.currentTarget.value, off: null })} data-testid="rankings-view">
          {#each VIEWS as it (it.key)}<option value={it.key}>{it.label}</option>{/each}
        </select>
      </label>
      <label class="flex min-w-[6.5rem] flex-1 flex-col gap-0.5 wide:max-w-sm">
        <span class="ll-label">Search</span>
        <input type="search" class="ll-input min-h-11 w-full py-1.5 text-sm" placeholder="Name" maxlength="40" autocomplete="off" aria-label="Search a player by name" bind:value={q} oninput={onq} data-testid="rankings-search" />
      </label>
    </div>
    {#if (owners && team !== null) || d?.tier_words}
      <div class="flex flex-wrap items-start justify-between gap-x-3 wide:flex-1">
        {#if owners && team !== null}
          <button
            type="button"
            class="inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-ink-2 hover:text-ink"
            aria-pressed={mine}
            onclick={() => setParams({ mine: mine ? null : "1", off: null })}
            data-testid="rankings-mine"
          >
            <span class="grid h-5 w-5 place-items-center rounded-sm border-2 {mine ? 'border-accent bg-accent text-on-accent' : 'border-line-strong'}" aria-hidden="true">
              {#if mine}<svg viewBox="0 0 16 16" width="12" height="12"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.5" /></svg>{/if}
            </span>
            My players only
          </button>
        {/if}
        {#if d?.tier_words}
          <button
            type="button"
            class="ml-auto inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-accent"
            aria-expanded={tierHelp}
            aria-controls="rankings-tier-words"
            onclick={() => (tierHelp = !tierHelp)}
            data-testid="rankings-tier-help">{d.tiers ? "What is a tier?" : "Why no tiers?"}<span class="text-xs" aria-hidden="true">{tierHelp ? "▴" : "▾"}</span></button
          >
        {/if}
      </div>
      {#if d?.tier_words}
        <p id="rankings-tier-words" class="text-sm leading-snug text-ink-2 wide:mt-2 wide:basis-full" hidden={!tierHelp} data-testid="rankings-tier-words">{d.tier_words}</p>
      {/if}
    {/if}
  </div>

  {#if r.error && !d}
    {#if r.failure && r.failure.kind !== "notfound" && r.failure.kind !== "other"}<ErrorCard failure={r.failure} onretry={() => r.retry()} />{:else}<p class="ll-error" data-testid="rankings-error">{r.error}</p>{/if}
  {:else if r.failure?.kind === "slow" && !d}
    <ErrorCard failure={r.failure} onretry={() => r.retry()} />
  {:else if !d}
    <div class="space-y-2" role="status" data-testid="rankings-loading"><span class="sr-only">Loading…</span>
      {#each [0, 1, 2, 3, 4] as i (i)}<div class="ll-skel h-14"></div>{/each}
    </div>
  {:else if d.notice}
    <p class="ll-empty" data-testid="rankings-notice">{d.notice}</p>
  {:else if rows.length === 0}
    <p class="ll-empty" role="status" data-testid="rankings-empty">
      {#if !filtering && d.total > 0}This page is past the end of the list: {d.total} {PLURAL[pos]}{qParam ? ` named like “${qParam}”` : ""} {d.total === 1 ? "is" : "are"} ranked.
        <button type="button" class="ll-control mt-2 text-sm" onclick={() => setParams({ off: lastPage > 0 ? String(lastPage) : null })} data-testid="rankings-last-page">Show the last page</button>
      {:else if filtering && all.length}None of your {PLURAL[pos]} are in the top {all.length}{qParam ? ` named like “${qParam}”` : ""}.{:else}{qParam
          ? `No ${PLURAL[pos]} named like “${qParam}”.`
          : `No ${PLURAL[pos]} to rank yet.`}{/if}
    </p>
  {:else}
    {#if r.error}<p class="ll-error text-sm">{r.error}</p>{/if}
    <div class="overflow-hidden rounded-lg border border-line bg-surface {r.loading ? 'opacity-70' : ''}" style="box-shadow:var(--ll-shadow)">
      <div class="hidden border-b border-line py-2 pr-3 pl-12 {GRID}" aria-hidden="true">
        <span class="ll-label">#</span>
        <span class="ll-label">Player</span>
        <span class="ll-label">{view === "week" ? "Game" : "This week"}</span>
        <span class="ll-label">{view === "week" ? "Projected · range 8 weeks in 10" : "Rest of season · the range around it"}</span>
        <span class="ll-label">{view === "week" ? "Matchup" : "Games left"}</span>
        <span class="ll-label">{owners ? "Who has him" : "Status"}</span>
      </div>
      <ul data-testid="rankings-rows">
        {#each rows as x, i (`${x.key}#${i}`)}
          {@const b = bar(x, scale)}
          {@const picked = !!x.gsis_id && picks.includes(x.gsis_id)}
          {#if tierBreak(rows, i)}
            <li class="flex items-center gap-2 border-t-2 border-line-strong bg-raised/50 px-3 py-1 first:border-t-0" data-testid="tier-break" data-tier={x.tier}>
              <span class="text-[11px] font-bold tracking-[0.08em] text-ink-2 uppercase">Tier {x.tier}</span>
              <span class="h-px flex-1 bg-line" aria-hidden="true"></span>
            </li>
          {/if}
          {@const unclear = x.starter_unclear ?? null}
          {@const fixed = x.starter_corrected ?? null}
          <li
            class="flex items-stretch border-t border-line first:border-t-0 {picked ? 'bg-accent-soft' : ''}"
            style={unclear ? "border-left:3px dashed var(--ll-ink-3)" : ""}
            data-testid="rankings-row"
            data-key={x.key}
            data-tier={x.tier ?? ""}
            data-unclear={unclear ? "1" : null}
            data-corrected={fixed ? "1" : null}
          >
            <button
              type="button"
              class="grid w-10 shrink-0 place-items-center text-ink-3 hover:text-accent disabled:opacity-30"
              aria-pressed={picked}
              aria-label={picked ? `Unpick ${x.player_name}` : `Pick ${x.player_name} to compare`}
              disabled={!x.gsis_id || (!picked && picks.length >= MAX_PICKS)}
              onclick={() => pick(x.gsis_id)}
              data-testid="rankings-pick"
            >
              <span class="grid h-5 w-5 place-items-center rounded-sm border-2 {picked ? 'border-accent bg-accent text-on-accent' : 'border-line-strong'}" aria-hidden="true">
                {#if picked}<svg viewBox="0 0 16 16" width="12" height="12"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.5" /></svg>{/if}
              </span>
            </button>
            <button type="button" class="block min-w-0 flex-1 py-2.5 pr-3 text-left hover:bg-raised {GRID}" onclick={() => open(x)} data-testid="rankings-open">
              <!-- line 1 (phone) / the rank and the player (wide) -->
              <span class="tabnum hidden text-sm font-bold text-ink-3 wide:block" data-testid="rankings-rank">{x.rank}</span>
              <span class="flex min-w-0 items-center gap-2.5">
                <span class="tabnum w-6 shrink-0 text-right text-sm font-bold text-ink-3 wide:hidden">{x.rank}</span>
                {#if x.position === "DEF"}
                  <span class="grid h-9 w-9 shrink-0 place-items-center"><TeamBadge team={x.team} size="md" /></span>
                {:else}
                  <Headshot url={x.headshot_url} name={x.player_name} team={x.team} size={36} />
                {/if}
                <span class="min-w-0 flex-1">
                  <span class="flex min-w-0 items-center gap-1.5">
                    <span class="font-semibold sm:truncate text-ink" data-testid="rankings-name">{x.player_name}</span>
                    {#if unclear}<span class="hidden shrink-0 rounded-sm bg-raised px-1.5 py-0.5 text-[11px] font-bold tracking-wide whitespace-nowrap text-ink-2 ring-1 ring-line-strong ring-inset wide:inline" data-testid="rankings-unclear-chip">Starter unclear</span>{/if}
                    {#if fixed}<span class="hidden shrink-0 rounded-sm bg-accent-soft px-1.5 py-0.5 text-[11px] font-bold tracking-wide whitespace-nowrap text-ink-2 ring-1 ring-line-strong ring-inset wide:inline" data-testid="rankings-corrected-chip">Who starts</span>{/if}
                    <span class="tabnum ml-auto shrink-0 pl-2 font-bold wide:hidden" data-testid="rankings-proj">{view === "week" ? fmt.pts(x.proj_points) : fmt.whole(x.proj_points)}</span>
                  </span>
                  <!-- ISAF B: the second line — the game and its matchup, then who has him (phone); wide keeps its columns -->
                  <span class="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-ink-3" data-testid="rankings-line2">
                    <span class="max-w-full sm:truncate"
                      >{#if pos === "FLEX"}{x.position} · {/if}{teamLabel(x.team) ?? "—"}{#if statusOf(x)}
                        · <span class="font-semibold text-warn">{statusOf(x)}</span>{/if}<span class="wide:hidden">
                        · {game(x)}{#if view === "season" && x.ros_games} · {x.ros_games} games left{/if}</span
                      ></span
                    >
                    {#if view === "week"}<span class="shrink-0 wide:hidden"><ToneChip tone={(x.matchup?.tone ?? null) as Tone | null} size="sm" testid="rankings-chip" /></span>{/if}
                    {#if owners}<span class="max-w-full min-w-0 truncate text-ink-2 wide:hidden" data-testid="rankings-owner"><span class="sr-only">Who has him:&nbsp;</span>{owner(x)}</span>{/if}
                  </span>
                </span>
              </span>
              <!-- the game (wide) -->
              <span class="hidden min-w-0 wide:block">
                <span class="block font-semibold">{game(x)}</span>
                <span class="block text-xs text-ink-3">{when(x)}</span>
              </span>
              <!-- the projection and its range: under the name on a phone -->
              <span class="mt-1 flex items-center gap-2 pl-[4.25rem] wide:mt-0 wide:pl-0">
                <span class="tabnum hidden w-12 shrink-0 text-right font-bold wide:block">{view === "week" ? fmt.pts(x.proj_points) : fmt.whole(x.proj_points)}</span>
                <span class="relative h-2.5 min-w-0 flex-1 rounded-sm bg-sunken" role="img" aria-label={`range ${range(x)}, projected ${fmt.pts(x.proj_points)}`} data-testid="rankings-bar">
                  {#if b}
                    <span class="absolute inset-y-0 rounded-sm" style="left:{b.lo}%;width:{Math.max(1, b.hi - b.lo)}%;background:color-mix(in oklab, var(--ll-series-1) 35%, transparent)"></span>
                    <span class="absolute -inset-y-0.5 w-0.5 rounded-sm" style="left:{b.mid}%;background:var(--ll-series-1)"></span>
                  {/if}
                </span>
                <span class="tabnum w-14 shrink-0 text-xs text-ink-3">{range(x)}</span>
              </span>
              <!-- the matchup (wide) -->
              <span class="hidden wide:block">
                {#if view === "week"}
                  <span title={x.matchup?.words ?? "No read of this defense yet"}><ToneChip tone={(x.matchup?.tone ?? null) as Tone | null} size="sm" testid="rankings-chip-wide" /></span>
                {:else}
                  <span class="tabnum text-sm">{x.ros_games ?? "—"}<span class="text-xs text-ink-3">{x.ros_points_per_game != null ? ` · ${fmt.pts(x.ros_points_per_game)} per game` : ""}</span></span>
                {/if}
              </span>
              <span class="hidden truncate text-sm text-ink-2 wide:block">{owners ? owner(x) : (statusOf(x) ?? (x.game_state ? STATE_WORD[x.game_state] : ""))}</span>
              {#if unclear}
                <!-- fix round: the sentence under the row (no tier: he is left out of them) -->
                <span class="mt-1 block pl-[4.25rem] text-xs leading-snug text-ink-2 wide:col-span-full wide:pl-[2.75rem]" data-testid="rankings-unclear-words"
                  ><span class="mr-1 rounded-sm bg-raised px-1.5 py-0.5 text-[11px] font-bold tracking-wide whitespace-nowrap text-ink-2 ring-1 ring-line-strong ring-inset wide:hidden" data-testid="rankings-unclear-chip-phone">Starter unclear</span>{unclear.words} No tier.</span
                >
              {/if}
              {#if x.availability?.short}
                <!-- ---- IT-2 (Wave I-T): a flagged status says how often such players play, in full, under the row -->
                <span class="mt-1 block pl-[4.25rem] text-xs leading-snug text-ink-2 wide:col-span-full wide:pl-[2.75rem]" data-testid="rankings-rate"
                  >{x.availability.short}{x.availability.why ? ` · ${x.availability.why}` : ""}</span
                >
              {/if}
              {#if fixed}
                <!-- ---- IQ-2 / IW-1: who starts when the sources disagree (the data rule's pick): one sentence under the row -->
                <span class="mt-1 block pl-[4.25rem] text-xs leading-snug text-ink-2 wide:col-span-full wide:pl-[2.75rem]" data-testid="rankings-corrected-words"
                  ><span class="mr-1 rounded-sm bg-accent-soft px-1.5 py-0.5 text-[11px] font-bold tracking-wide whitespace-nowrap text-ink-2 ring-1 ring-line-strong ring-inset wide:hidden" data-testid="rankings-corrected-chip-phone">Who starts</span>{fixed.words}</span
                >
              {/if}
            </button>
          </li>
        {/each}
      </ul>
    </div>
    <div class="flex flex-wrap items-center justify-between gap-2 text-sm text-ink-2" data-testid="rankings-pager">
      {#if filtering}
        <span data-testid="rankings-count"
          >Your {rows.length} of the {all.length < d.total ? `top ${all.length}` : all.length} {PLURAL[pos]}{all.length < d.total ? ` (${d.total} ranked)` : ""}</span
        >
      {:else}
        <span data-testid="rankings-count">Showing {shown?.from}–{shown?.to} of {d.total} {PLURAL[pos]}</span>
        <span class="flex gap-2">
          <button type="button" class="min-h-11 rounded-md border border-line-strong px-3 font-semibold disabled:opacity-40" disabled={d.offset === 0} onclick={() => setParams({ off: d && d.offset - LIMIT > 0 ? String(d.offset - LIMIT) : null })} data-testid="rankings-prev">Previous</button>
          <button type="button" class="min-h-11 rounded-md border border-line-strong px-3 font-semibold disabled:opacity-40" disabled={d.offset + rows.length >= d.total} onclick={() => setParams({ off: String((d?.offset ?? 0) + LIMIT) })} data-testid="rankings-next">Next</button>
        </span>
      {/if}
    </div>
    <div class="space-y-1 text-xs leading-snug text-ink-3" data-testid="rankings-honest">
      {#if d.assumes}<p>{d.assumes}</p>{/if}
      <!-- ---- IQ-4: what we know about the rest of season -->
      {#if view === "season" && d.ros_grade}<p data-testid="rankings-ros-grade">{d.ros_grade.words}</p>{/if}
      <!-- ---- end IQ-4 -->
      {#if d.tier_rule}<p>{d.tier_rule}</p>{/if}
      {#if d.unclear_words}<p data-testid="rankings-unclear-foot">{d.unclear_words}</p>{/if}
      {#if browsing}<p>Open your league to see who has him, in your league's own scoring.</p>{/if}
      <ProvenanceLine p={d.provenance} testid="rankings-provenance" /><!-- ---- IR-4: what is verified -->
    </div>
  {/if}

  <!-- ---- IR-1 (Wave I-R): nobody who cannot play is ranked. They are listed here: the status, its source and time, the
  reason in words — never a number, never a tier. IS-1: one component, "Out" / "Unlikely to play" -->
  {#if d && !d.notice && d.not_playing?.length}
    <NotPlaying rows={d.not_playing} words={d.not_playing_words ?? null} testid="rankings-not-playing" />
  {/if}
  <!-- ---- end IR-1 -->

  {#if picks.length > 0}
    <!-- after the list: it sticks to the bottom of the screen while the list scrolls under it -->
    <div class="ll-rk-bar sticky z-20 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-accent bg-surface px-3 py-2 shadow-lg" data-testid="rankings-picks">
      <span class="min-w-0 text-sm text-ink-2">
        {picks.length} picked{pickedNames.size ? `: ${[...pickedNames.values()].join(", ")}` : ""}{picks.length < 2 ? " — pick one more" : ""}
      </span>
      <span class="flex shrink-0 items-center gap-2">
        <button type="button" class="min-h-9 px-2 text-sm font-semibold text-ink-3 hover:text-ink" onclick={() => setParams({ pick: null })} data-testid="rankings-picks-clear">Clear</button>
        {#if picks.length >= 2}
          <a href={compareHref(league, team, picks)} class="ll-control primary min-h-10 px-3 text-sm" data-testid="rankings-compare"
            >Who should I start? Compare {picks.length} ›</a
          >
        {/if}
      </span>
    </div>
  {/if}
</main>

<style>
  .ll-rk-bar {
    bottom: calc(var(--ll-bar-h) + env(safe-area-inset-bottom) + 0.5rem);
  }
  @media (min-width: 64rem) {
    .ll-rk-bar {
      bottom: 0.75rem;
    }
  }
</style>
