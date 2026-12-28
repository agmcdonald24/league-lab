<script lang="ts">
  // UX-1 (docs/UX_OVERHAUL.md): In the Trenches: every run game of the week, one report. The list sits beside the report
  // when the screen is wide enough and in a sheet when it is not. The report is the address (tw tg offense, tb for the
  // back a link was about): a game, a week or a flip is a step Back undoes, a filter rewrites the entry in place. The
  // football is public and the same for everyone; your roster is asked apart and only adds marks.
  import { onMount, tick, untrack } from "svelte";
  import { trenchesMinePath, trenchesPath, type TrMine, type TrRosterSlot, type TrSlate, type TrSlateRow } from "../../../lib/api";
  import { panelFlipped, panelOpened } from "../../../lib/next/events";
  import { matchupMode } from "../../../lib/next/matchups";
  import { featured, firstRow, recall, remember, stillToPlayFirst, whenWords } from "../../../lib/next/trenches";
  import { isRef } from "../../../lib/refleague";
  import { Remote } from "../../../lib/remote.svelte";
  import { navigate, route, setParams } from "../../../lib/router.svelte";
  import { teamLabel } from "../../../lib/theme";
  import { askedRow, conflicts, otherSide, pairWords, passes, rowKey, type TrFilters } from "../../../lib/trenches";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";
  import Sheet from "../Sheet.svelte";
  import Report from "./Report.svelte";
  import SlateList from "./SlateList.svelte";

  // eslint-disable-next-line no-useless-assignment -- `week` is the parent's to read
  let { league, team, onauth, week = $bindable() }: { league: string; team: number | null; onauth: () => void; week?: number | null } = $props();

  const params = $derived(route.current.params);
  const urlWeek = $derived(/^\d{1,2}$/.test(params.get("tw") ?? "") ? params.get("tw") : null);
  const tg = $derived(params.get("tg"));
  const offense = $derived(params.get("offense")?.toUpperCase() ?? null);
  const tb = $derived(params.get("tb"));

  // before the DOM moves ($effect.pre), so a week that changed never shows the old one for a frame
  const slate = new Remote<TrSlate>();
  $effect.pre(() => slate.load(trenchesPath(urlWeek), onauth));
  const rows = $derived(stillToPlayFirst(slate.data?.rows ?? []));
  let weeks = $state<number[]>([]); // the picker keeps its weeks while another week loads
  $effect(() => {
    if (slate.data?.weeks?.length) weeks = slate.data.weeks;
  });
  const shownWeek = $derived(urlWeek ? Number(urlWeek) : (slate.data?.week ?? null));
  $effect(() => {
    if (slate.data) week = slate.data.week;
  });

  // the roster overlay: its own request, never made for a visitor, cleared the moment the league or the team changes
  const hasTeam = $derived(!isRef(league) && team !== null);
  const roster = new Remote<TrMine>();
  let late = $state(false); // it took too long: the first report no longer waits for it
  $effect.pre(() => {
    roster.load(hasTeam ? trenchesMinePath(league, team!) : null, onauth);
    late = false;
    const t = setTimeout(() => (late = true), 2500);
    return () => clearTimeout(t);
  });
  const mine = $derived(new Map<string, TrRosterSlot>((hasTeam ? (roster.data?.players ?? []) : []).map((p) => [p.gsis_id, p.slot])));
  const settled = $derived(!hasTeam || late || !!roster.data || !!roster.error);

  // the filters: on screen at once, in the address a moment later (never while the sheet holds its own history entry)
  const inUrl = (f: TrFilters) => ({ tq: f.q.trim() || null, tmine: f.mine ? "1" : null, tchg: f.changes ? "1" : null });
  const said = $derived<TrFilters>({ q: params.get("tq") ?? "", mine: params.get("tmine") === "1" && hasTeam, changes: params.get("tchg") === "1" });
  let filters = $state.raw<TrFilters>({ q: "", mine: false, changes: false });
  $effect.pre(() => {
    // the address moved (Back, a link): follow it; our own write of the same filters leaves the typed text alone
    const f = said;
    untrack(() => JSON.stringify(inUrl(f)) !== JSON.stringify(inUrl(filters)) && (filters = f));
  });
  let open = $state(false);
  $effect(() => {
    const want = inUrl(filters);
    if (open || Object.entries(want).every(([k, v]) => params.get(k) === v)) return;
    const t = setTimeout(() => route.current.name === "matchups" && setParams(want), 250);
    return () => clearTimeout(t);
  });
  const live = $derived<TrFilters>({ ...filters, mine: filters.mine && !roster.error });
  const matches = $derived(rows.filter((r) => passes(r, live, mine)));
  const filtering = $derived(!!live.q.trim() || live.mine || live.changes);

  // the report on screen
  const asked = $derived(askedRow(rows, tg, offense));
  const current = $derived.by((): TrSlateRow | null => {
    if (asked.row) return asked.row;
    const s = slate.data;
    if (!s || !rows.length) return null;
    const kept = recall(league, team, s.season, s.week, rows);
    if (kept) return kept;
    if (!settled) return null; // a moment for the roster, so the first report does not jump
    return firstRow(matches.length ? matches : rows, mine);
  });
  // a default becomes the address, so a reload, a shared link and Back all show the same report
  let auto = "";
  $effect(() => {
    if (!current || !slate.data) return;
    if (tg || offense) {
      if (asked.row && rowKey(asked.row) !== auto) remember(league, team, slate.data.season, slate.data.week, asked.row);
      return;
    }
    if (route.current.name !== "matchups" || matchupMode(params) !== "trenches" || history.state?.overlay) return;
    auto = rowKey(current);
    setParams({ view: "everyone", bpos: "RB", panel: "trenches", tw: String(slate.data.week), tg: current.game_id, offense: current.offense });
  });

  /** A step in history: Back undoes it. The filters on screen go with it. */
  function push(updates: Record<string, string | null>) {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy of the query string
    const qs = new URLSearchParams(location.search);
    for (const [k, v] of Object.entries({ ...inUrl(filters), ...updates })) {
      if (v) qs.set(k, v);
      else qs.delete(k);
    }
    const href = `${location.pathname}?${qs.toString()}`;
    if (href !== location.pathname + location.search) navigate(href, { keepScroll: true });
  }
  const target = (r: TrSlateRow, w: number | null) => ({ view: "everyone", bpos: "RB", panel: "trenches", tw: w === null ? null : String(w), tg: r.game_id, offense: r.offense, tb: null });

  let report = $state<HTMLElement | null>(null);
  function pick(r: TrSlateRow, w: number | null = shownWeek) {
    auto = ""; // picked by hand: this one is remembered
    push(target(r, w));
    open = false;
    if (report && report.getBoundingClientRect().top < 0) report.scrollIntoView({ block: "start" });
  }
  const LABEL: Record<keyof TrFilters, string> = { q: "Search", mine: "Mine", changes: "Changed" };
  let cleared = $state<{ key: string; words: string } | null>(null);
  async function flip(r: TrSlateRow) {
    const other = otherSide(rows, r);
    if (!other) return;
    const off = conflicts(other, live, mine);
    auto = "";
    panelFlipped("trenches");
    push({ ...target(other, shownWeek), ...(off.includes("q") ? { tq: null } : {}), ...(off.includes("mine") ? { tmine: null } : {}), ...(off.includes("changes") ? { tchg: null } : {}) });
    cleared = off.length ? { key: rowKey(other), words: `${off.map((k) => LABEL[k]).join(" and ")} cleared to show the ${teamLabel(other.offense)} offense.` } : null;
    await tick();
    report?.querySelector<HTMLElement>("[data-testid=report-flip]")?.focus({ preventScroll: true }); // the button was redrawn with the report
  }

  // the sheet can look at another week without leaving the report: nothing moves until a game is picked
  let peek = $state<number | null>(null);
  const other = new Remote<TrSlate>();
  $effect.pre(() => other.load(open && peek !== null && peek !== shownWeek ? trenchesPath(String(peek)) : null, onauth));
  const peeking = $derived(peek !== null && peek !== shownWeek);
  const sheetSlate = $derived(peeking ? other.data : slate.data);
  const sheetRows = $derived(peeking ? stillToPlayFirst(other.data?.rows ?? []).filter((r) => passes(r, live, mine)) : matches);
  function browse() {
    peek = null;
    open = true;
  }
  const goWeek = (w: number) => {
    auto = "";
    push({ tw: String(w), tg: null });
  };
  const thisWeek = () => push({ tw: null, tg: null, offense: null, tb: null });
  const isNow = $derived(!!slate.data && slate.data.week === slate.data.current_week);

  let firstReport = () => {};
  onMount(() => {
    firstReport = panelOpened("trenches");
  });
  const lead = $derived(current ? featured(current.backs, mine, tb) : null);
</script>

<div data-testid="trenches-panel">
  {#if slate.failure && !slate.data}
    <div class="nx-panel space-y-3 p-4" role="alert" data-testid="trenches-error">
      <p><b>The week did not load.</b> {slate.failure.words}</p>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="nx-btn" onclick={() => slate.retry()} data-testid="trenches-retry">Try again</button>
        {#if urlWeek}<button type="button" class="nx-btn" onclick={thisWeek}>Go to this week</button>{/if}
      </div>
    </div>
  {:else if slate.data && (slate.data.status !== "ready" || !rows.length)}
    <div class="nx-panel space-y-3 p-4" role="status" data-testid="trenches-notice" data-status={slate.data.status}>
      <h2 class="nx-h2">{slate.data.status === "missing" ? `Week ${slate.data.week} is not available` : `No games in week ${slate.data.week}`}</h2>
      {#if slate.data.notice}<p class="text-ink-2">{slate.data.notice}</p>{/if}
      <div class="flex flex-wrap gap-2">
        <label><span class="sr-only">Week</span><select class="ll-input min-h-11 text-sm font-bold" value={String(slate.data.week)} onchange={(e) => goWeek(Number(e.currentTarget.value))}>{#each weeks as w (w)}<option value={String(w)}>Week {w}</option>{/each}</select></label>
        {#if !isNow}<button type="button" class="nx-btn" onclick={thisWeek} data-testid="trenches-now">Go to this week</button>{/if}
      </div>
    </div>
  {:else}
    <div class="grid grid-cols-1 items-start gap-3 @min-[62rem]/nx:grid-cols-[14.75rem_minmax(0,1fr)] @min-[62rem]/nx:gap-4">
      <!-- not wide enough for the list: one line for the game on screen, the whole week a tap away -->
      <button type="button" class="nx-panel flex min-h-14 w-full items-center gap-3 px-3 py-1.5 text-left hover:border-line-strong @min-[62rem]/nx:hidden" onclick={browse} disabled={!slate.data} aria-haspopup="dialog" data-testid="game-selector">
        {#if current}
          <Face url={lead?.headshot_url} name={lead?.player_name ?? current.offense} size={38} tone={lead && mine.has(lead.gsis_id) ? "lime" : "none"} eager />
          <span class="min-w-0 flex-1"><b class="block text-accent">{pairWords(current)}</b><span class="block truncate text-xs text-ink-3">{lead?.player_name ?? "No back yet"}, {whenWords(current)}</span></span>
          <span class="nx-sky flex shrink-0 items-center gap-1.5 text-[13px] font-bold" data-testid="selector-count">{filtering ? `${matches.length} of ${rows.length} games` : `All ${rows.length}`}<Icon name="down" size={14} /></span>
        {:else}<span class="text-ink-3">Loading the week…</span>{/if}
      </button>

      <div class="hidden @min-[62rem]/nx:sticky @min-[62rem]/nx:top-3 @min-[62rem]/nx:block">
        <SlateList slate={slate.data} {weeks} week={shownWeek} rows={matches} bind:filters {mine} currentKey={current ? rowKey(current) : null} {hasTeam} rosterError={!!roster.error} loading={!slate.data} onweek={goWeek} onpick={(r) => pick(r)} onroster={() => roster.retry()} onretry={() => slate.retry()} />
      </div>

      <div class="min-w-0 scroll-mt-20" bind:this={report}>
        {#if asked.missing && current}<p class="nx-callout mb-3" role="status" data-testid="trenches-no-game">{asked.missing} {offense ? "has no game in" : "is not in"} week {slate.data?.week}. Showing {pairWords(current)}.</p>{/if}
        {#if cleared && current && cleared.key === rowKey(current) && !filtering}<p class="mb-2 text-[13px] text-ink-2" role="status" data-testid="trenches-cleared">{cleared.words}</p>{/if}
        {#if slate.error && slate.data}<p class="mb-2 text-[13px] text-warn" role="alert">The list could not refresh: {slate.error}</p>{/if}
        {#if current && slate.data}
          {#key rowKey(current)}
            <Report row={current} place={slate.data.games.find((g) => g.game_id === current.game_id)?.venue ?? null} season={slate.data.season} week={slate.data.week} deciding={isNow} {league} {team} {mine} asked={tb} {onauth} slateSnapshot={slate.data.snapshot_id} onflip={otherSide(rows, current) ? () => current && flip(current) : null} onstale={() => slate.retry()} onreport={() => firstReport()} />
          {/key}
        {:else}
          <div class="nx-panel" role="status" data-testid="trenches-loading"><span class="sr-only">Loading the week…</span><div class="ll-skel h-32 rounded-none"></div><div class="h-[25.5rem]" style="background:var(--nx-field)"></div></div>
        {/if}
      </div>
    </div>

    <Sheet bind:open title="Run games" testid="slate-sheet">
      <SlateList sheet slate={sheetSlate} {weeks} week={peek ?? shownWeek} rows={sheetRows} bind:filters {mine} currentKey={current ? rowKey(current) : null} {hasTeam} rosterError={!!roster.error} loading={!sheetSlate} error={peeking ? other.error : null} onweek={(w) => (peek = w)} onpick={(r) => pick(r, peek ?? shownWeek)} onroster={() => roster.retry()} onretry={() => (peeking ? other.retry() : slate.retry())} />
    </Sheet>
  {/if}
</div>
