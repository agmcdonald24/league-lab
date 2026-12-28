<script lang="ts">
  // CMP-1 · Compare's research view: two to four players over the weeks you choose, on the Stats frame (GET /api/players:
  // one answer for everyone, so the four are read from the same weeks and the same sums). It opens empty: no featured
  // player, no verdict. Three charts (actual against expected points, one number against earlier weeks, week by week),
  // one table, a PNG and a CSV. Everything on screen is in the URL. The rules (unknown is "—", partial expected
  // points are withheld, ties share a rank) are in lib/compareResearch.ts.
  import type { StatsFrame, StatsRow } from "../../lib/api";
  import { countWords } from "../../lib/combo";
  import { scrollBehavior } from "../../lib/focus";
  import {
    ACTUAL, baselineProblem, chartRows, completeFrame, csvOf, EXPECTED, framePath, leadersOf, MAX_PLAYERS, measure, metricsOf, modeHref, norm, peersOf, PLAYER_KEYS,
    RESEARCH_POSITIONS, scoringOf, show, tableKeys, weekCells, weekInPlay, weeksShown, windowWords, type Metric, type Plot, type ResearchPosition, type TableGroup,
  } from "../../lib/compareResearch"; // prettier-ignore
  import type { LeagueOption } from "../../lib/leagues";
  import { withContext } from "../../lib/md";
  import { columnLabels } from "../../lib/personName";
  import { isRef, refLabel } from "../../lib/refleague";
  import { Remote } from "../../lib/remote.svelte";
  import { route, setParams } from "../../lib/router.svelte";
  import { readStretch } from "../../lib/stretch";
  import { teamLabel } from "../../lib/theme";
  import { compareIds } from "../rankings/rank";
  import Card from "../Card.svelte";
  import Chips from "../Chips.svelte";
  import ErrorCard from "../ErrorCard.svelte";
  import ScreenHead from "../ScreenHead.svelte";
  import WeekSlider from "../stretch/WeekSlider.svelte";
  import CompareChart from "./CompareChart.svelte";
  import CompareWeeks from "./CompareWeeks.svelte";
  // ---- UX-1: the new design's order: choose players, one chart on one week axis, then the weeks and the table
  import PlayerBoard from "../next/PlayerBoard.svelte";
  import WeekLines, { type WeekLine } from "../next/WeekLines.svelte";
  import { BENCHMARKS, cohort, POSITION_WORDS, quickStats, weeklyAverage, type BenchmarkKey } from "../../lib/next/compareNext";
  import { ui } from "../../lib/ui.svelte";

  type Frame = StatsFrame & { week?: number | null; league_season?: number };
  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  // ------------------------------------------------------------------------------------------ the choices (the URL)
  const params = $derived(route.current.params);
  const chosen = $derived(compareIds(params));
  const leagueName = $derived(isRef(league) ? refLabel(league) : (options.find((o) => o.league_id === league)?.name ?? "Your league"));
  const scoring = $derived(scoringOf(params, league, leagueName));
  const sc = $derived(scoring.key);
  const scorings = $derived(scoring.choices);
  const fileScoring = $derived(scoring.file);
  const position = $derived.by((): ResearchPosition => {
    const p = params.get("position")?.toUpperCase() as ResearchPosition;
    return RESEARCH_POSITIONS.includes(p) ? p : chosen.length ? "ALL" : "WR";
  });
  const stretch = $derived(readStretch(params));
  const season = $derived(params.get("season"));
  const plot = $derived.by((): Plot => {
    const p = params.get("plot");
    return p === "metric" || p === "week" ? p : ui.next && p !== "points" ? "week" : "points"; // UX-1: by week first
  });
  const min = $derived(Math.max(1, Math.min(18, Math.floor(Number(params.get("min_games")) || 1))));
  let group = $state<TableGroup>("key");
  let query = $state("");
  let said = $state(""); // what the last action did, for everyone and for a screen reader
  let link = $state(""); // the link itself, when the browser will not copy it

  /** The keys of the players in order (a, b, c, d), no gaps. */
  const playerKeys = (ids: string[]) => Object.fromEntries(PLAYER_KEYS.map((k, i) => [k, ids[i] ?? null]));
  function pick(ids: string[]) {
    said = link = "";
    // the position is written with the players: without it a first pick would widen the list to every position
    setParams({ mode: "research", position, ...playerKeys(ids) });
  }
  const set = (keys: Record<string, string | null>) => {
    said = link = "";
    setParams({ mode: "research", ...keys });
  };

  // ------------------------------------------------------------------------------------------ the numbers
  const frameRemote = new Remote<Frame>();
  const weekRemote = new Remote<Frame>();
  let through = $state<number | null>(null); // the last week played, kept while another answer loads (the slider stays)
  const problem = $derived(baselineProblem(stretch, through ?? 18));
  const asked = $derived(problem ? { ...stretch, vs: null } : stretch);
  $effect(() => frameRemote.load(framePath({ league: sc, position, stretch: asked, season }), onauth));
  $effect(() => {
    const t = frameRemote.data?.window.through_week;
    if (t) through = t;
  });
  const frame = $derived(completeFrame(frameRemote.data));
  const pool = $derived(frame?.players ?? []);
  const cols = $derived(frame ? metricsOf(frame) : new Map<string, Metric>());
  const byId = $derived(new Map(pool.map((p) => [p.gsis_id, p])));
  const picked = $derived(chosen.map((g) => byId.get(g)).filter((p): p is StatsRow => !!p));
  const missing = $derived(chosen.filter((g) => !byId.has(g)));
  const metric = $derived.by(() => {
    const m = params.get("metric") ?? (ui.next ? ACTUAL : "target_share");
    return cols.has(m) ? m : cols.has("target_share") ? "target_share" : ACTUAL;
  });
  const m = $derived(cols.get(metric));
  // names outlive an answer that does not hold the player (a bye, another position): the chip still says who
  const names: Record<string, string> = $state({});
  $effect(() => {
    for (const p of picked) names[p.gsis_id] = p.player_name;
  });
  const enough = $derived(picked.length >= (ui.next ? 1 : 2));
  const inPlay = $derived(frame ? weekInPlay(frame) : null);
  const games = $derived(stretch.win === "last3" || stretch.win === "last5");

  // week by week is a second request, for the players' own position when they share one
  const weekPath = $derived.by(() => {
    if (plot !== "week" || !enough || !m) return null;
    // the server refuses a stat that is not one of the position's own
    const same = picked.every((p) => p.position === picked[0].position) && m.positions.includes(picked[0].position);
    return framePath({ league: sc, position: same ? picked[0].position : "ALL", stretch: { ...asked, vs: null }, season, by: m.id });
  });
  $effect(() => weekRemote.load(weekPath, onauth));
  const grid = $derived(m && weekRemote.data?.byweek?.column === m.id ? weekRemote.data!.byweek! : null);
  const weekPlayers = $derived.by(() => {
    if (!grid || !m) return [];
    const weeks = weeksShown(grid, picked.map((p) => p.gsis_id), games); // prettier-ignore
    return picked.map((p) => ({ id: p.gsis_id, name: p.player_name, cells: weekCells(grid, p.gsis_id, m, weeks, { games, inPlay }) }));
  });

  // ------------------------------------------------------------------------------------------ the search and the fills
  const hits = $derived.by(() => {
    const q = norm(query);
    if (!q || chosen.length >= MAX_PLAYERS) return [];
    return pool.filter((p) => !chosen.includes(p.gsis_id) && norm(`${p.player_name} ${p.team ?? ""}`).includes(q)).slice(0, 8);
  });
  const add = (p: StatsRow) => {
    query = "";
    if (chosen.length < MAX_PLAYERS) pick([...chosen, p.gsis_id]);
  };
  const anchor = $derived(missing.length ? undefined : picked[0]);
  const near = $derived(peersOf(pool, anchor, ACTUAL, chosen, min));
  const nearExpected = $derived(peersOf(pool, anchor, EXPECTED, chosen, min));
  const leaders = $derived(leadersOf(pool, min));

  // ------------------------------------------------------------------------------------------ the chart's words
  const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
  const baseline = $derived(frame?.vs?.window.weeks ? `Weeks ${frame.vs.window.weeks[0]}–${frame.vs.window.weeks[1]}` : "");
  const now = $derived(windowWords(frame));
  const heads = $derived.by((): [string, string, string] => (plot === "points" ? ["Expected", "Actual", "Gap"] : frame?.vs ? [baseline, now, "Change"] : ["", now, ""]));
  const rows = $derived(frame ? chartRows(frame, picked, cols, plot, metric, min) : []);
  const title = $derived(plot === "points" ? "Actual and expected points per game" : plot === "week" ? `${frame?.catalogue.find((c) => c.id === m?.id)?.label ?? ""} by week` : (m?.label ?? ""));
  const context = $derived([frame?.season, fileScoring, now, plot === "metric" && baseline ? `against ${lower(baseline)}` : "", inPlay && !games ? `week ${inPlay} not complete` : ""].filter(Boolean).join(" · "));
  const partial = $derived(picked.filter((p) => p.games_with_expected !== p.games));
  const canPng = $derived(enough && (plot === "week" ? weekPlayers.some((p) => p.cells.some((c) => c.v !== null)) : rows.some((r) => r.b !== null)));
  const rankNote = $derived(
    `Ranks count ${position === "ALL" ? "players at the same position" : `${position}s`} with ${min === 1 ? "at least one game" : `at least ${min} games`}, highest number first; ties share a rank.`,
  );

  // ------------------------------------------------------------------------------------------ the files and the link
  const fileName = $derived(`compare-${plot === "points" ? "points" : (m?.id ?? "metric").replaceAll("_", "-")}${plot === "week" ? "-by-week" : ""}`);
  async function savePng() {
    const { chartPng, weeksPng } = await import("../../lib/comparePng");
    if (plot === "week") weeksPng({ players: weekPlayers, title, context, filename: `${fileName}.png` });
    else
      chartPng({
        rows,
        title,
        context,
        heads,
        note: plot === "points" ? "Expected points value the chances he got. They look back; they do not forecast." : "Shares change in percentage points (pp).",
        filename: `${fileName}.png`,
      });
  }
  async function saveCsv() {
    if (!frame) return;
    const { save } = await import("../../lib/comparePng");
    const text = csvOf({ frame, picked, cols, scoring: fileScoring, windows: [now, baseline], week: plot === "week" && grid && m ? { grid, metric: m } : null });
    save(new Blob([text], { type: "text/csv;charset=utf-8" }), "compare-players.csv");
  }
  /** A link anyone can open: public scoring only, and fixed weeks where the window has them ("last 3 weeks" moves on). */
  async function copyLink() {
    if (!frame) return;
    const w = frame.window;
    const keys: Record<string, string | null> = {
      mode: "research",
      league: sc,
      position,
      ...playerKeys(chosen),
      window: w.basis === "weeks" ? "weeks" : stretch.win,
      weeks: w.basis === "weeks" && w.weeks ? w.weeks.join("-") : null,
      vs: asked.vs?.join("-") ?? null,
      min_games: String(min),
      plot,
      metric,
      bm: ui.next ? (bm?.key ?? null) : null, // UX-1
      season: String(frame.season),
    };
    const u = new URL("/compare", location.origin);
    for (const [k, v] of Object.entries(keys)) if (v) u.searchParams.set(k, v);
    try {
      await navigator.clipboard.writeText(u.toString());
      link = "";
      said = "Link copied. Anyone can open it.";
    } catch {
      link = u.toString();
      said = "Copy this link:";
    }
  }

  // ---- UX-1: the lines. A player keeps his colour while he is on the chart, whoever is added or removed beside him.
  let slots: Record<string, number> = {};
  const slotOf = $derived.by(() => {
    const kept = Object.fromEntries(chosen.filter((g) => g in slots).map((g) => [g, slots[g]]));
    for (const g of chosen) if (!(g in kept)) kept[g] = [0, 1, 2, 3].find((i) => !Object.values(kept).includes(i)) ?? 0;
    return (slots = kept);
  });
  const lines = $derived(
    weekPlayers.map((p): WeekLine => {
      const row = byId.get(p.id)!;
      return {
        ...p,
        slot: slotOf[p.id],
        average: show(measure(row, metric), m),
        sample: `${teamLabel(row.team) ?? "FA"} · ${row.games} game${row.games === 1 ? "" : "s"}`,
        href: withContext(`/player/${p.id}`, { league, team }),
      };
    }),
  );
  const quick = $derived(quickStats(position === "ALL" ? (picked[0]?.position ?? "WR") : position, cols));
  const bm = $derived(BENCHMARKS.find((b) => b.key === params.get("bm")) ?? null);
  /** One position on the chart: a benchmark of receivers says nothing about a back. */
  const bmPosition = $derived(picked.length && picked.every((p) => p.position === picked[0].position) ? picked[0].position : null);
  const bmIds = $derived(bm && bmPosition ? cohort(pool, bmPosition, bm.key as BenchmarkKey, min) : []);
  const benchmark = $derived.by(() => {
    if (!bm || !bmIds.length || !grid || !m) return null;
    const known = bmIds.map((g) => measure(byId.get(g), metric)).filter((v) => v !== null);
    const avg = known.length ? known.reduce((a, b) => a + b, 0) / known.length : null;
    return {
      label: `${bm.key === "all" ? "All" : "Top"} ${bmIds.length} ${bmPosition}s, average`,
      values: weeklyAverage(grid, bmIds, weekPlayers[0]?.cells.map((c) => c.week) ?? []),
      average: show(avg, m),
    };
  });
  const weekly = $derived(m ? { ...m, key: m.id } : undefined);
  // ---- end UX-1

  let chartTop = $state<HTMLElement | null>(null);
  function chartIt(k: string) {
    set({ metric: k, plot: plot === "week" ? "week" : "metric" });
    chartTop?.scrollIntoView({ block: "start", behavior: scrollBehavior() });
  }
  const keys = $derived(frame && enough ? tableKeys(cols, group, plot === "points" ? null : metric, picked.map((p) => p.position)) : []);
  const before = (p: StatsRow) => frame?.vs?.players[p.gsis_id];
  const tableRows = $derived(keys.filter((k) => picked.some((p) => measure(p, k) !== null || measure(before(p), k) !== null)));
  const labels = $derived(columnLabels(picked.map((p) => p.player_name)));
  const startHref = $derived(modeHref(params, "start", league, team));
</script>

{#snippet filtersCard()}
  <Card testid="research-filters">
    <div class="space-y-4">
      <div class="flex flex-wrap items-end gap-3">
        <label class="min-w-0 flex-1 basis-40 text-sm font-semibold text-ink-2"
          >Scoring
          <select class="ll-input mt-1 min-h-11 w-full" value={sc} onchange={(e) => set({ sc: e.currentTarget.value === league ? null : e.currentTarget.value })} data-testid="research-scoring">
            {#each scorings as s (s.key)}<option value={s.key}>{s.label}</option>{/each}
          </select></label
        >
        {#if ui.next}
          <label class="min-w-0 flex-1 basis-40 text-sm font-semibold text-ink-2"
            >Benchmark
            <select class="ll-input mt-1 min-h-11 w-full" value={bm?.key ?? ""} onchange={(e) => set({ bm: e.currentTarget.value || null })} data-testid="research-benchmark">
              <option value="">None</option>
              {#each BENCHMARKS as b (b.key)}<option value={b.key}>{b.label}</option>{/each}
            </select></label
          >
        {:else}
        <label class="min-w-0 flex-1 basis-36 text-sm font-semibold text-ink-2"
          >Position
          <select class="ll-input mt-1 min-h-11 w-full" value={position} onchange={(e) => set({ position: e.currentTarget.value })} data-testid="research-position">
            {#each RESEARCH_POSITIONS as p (p)}<option value={p}>{p === "ALL" ? "All (QB, RB, WR, TE)" : p}</option>{/each}
          </select></label
        >
        {/if}
        <label class="w-32 text-sm font-semibold text-ink-2"
          >Minimum games
          <input class="ll-input mt-1 min-h-11 w-full" type="number" inputmode="numeric" min="1" max="18" value={min} onchange={(e) => { set({ min_games: e.currentTarget.value === "1" ? null : e.currentTarget.value }); e.currentTarget.value = String(min); }} data-testid="research-min" /></label
        >
      </div>
      {#if through}<WeekSlider first={1} last={through} {stretch} onchange={set} testid="research-slider" />{/if}
      {#if problem}<p class="ll-warning text-sm" role="status" data-testid="research-baseline-problem">{problem}</p>{/if}
      {#if inPlay}<p class="text-sm text-ink-2" data-testid="research-in-play">
          Week {inPlay} is this week: some teams may not have finished playing.
          {#if inPlay > 1 && !games && frame?.window.weeks && frame.window.weeks[0] < inPlay}<button
              type="button"
              class="ll-link font-semibold"
              onclick={() => set({ window: "weeks", weeks: `${frame!.window.weeks![0]}-${inPlay - 1}` })}
              data-testid="research-complete-weeks">End at week {inPlay - 1}</button
            >{/if}
        </p>{/if}
      {#if frame && frame.season !== frame.league_season}<p class="text-sm text-ink-2" data-testid="research-season">
          Showing the {frame.season} season. <button type="button" class="ll-link font-semibold" onclick={() => set({ season: null, window: null, weeks: null, vs: null })}>Go to this season</button>
        </p>{/if}
    </div>
  </Card>

{/snippet}

{#snippet fileButtons()}
            <div class="flex flex-wrap gap-2">
              <button type="button" class="ll-control min-h-10 px-3 text-sm" disabled={!canPng} onclick={savePng} data-testid="research-png">Save PNG</button>
              <button type="button" class="ll-control min-h-10 px-3 text-sm" disabled={plot === "week" && !grid} onclick={saveCsv} data-testid="research-csv">Save CSV</button>
              <button type="button" class="ll-control min-h-10 px-3 text-sm" disabled={!isRef(sc)} onclick={copyLink} title={isRef(sc) ? undefined : "Pick a public scoring first: a link never shares your league"} data-testid="research-copy">Copy link</button>
            </div>
{/snippet}

{#snippet saidLine()}
          {#if !isRef(sc)}<p class="text-xs text-ink-3" data-testid="research-private">Copy link needs Full PPR, Half PPR or Standard scoring: a link never shares your league.</p>{/if}
          {#if said}<p class="text-sm font-semibold text-ink" role="status" data-testid="research-said">{said}</p>{/if}
          {#if link}<input class="ll-input w-full text-sm" readonly value={link} aria-label="Link to this comparison" onfocus={(e) => e.currentTarget.select()} />{/if}

{/snippet}

{#snippet chartNotes()}
          <div class="space-y-1 text-xs leading-snug text-ink-3" data-testid="research-notes">
            {#if plot === "points"}
              <p>Expected points value the chances a player got, at the average return. They look back and do not forecast. A gap cannot tell skill from luck on its own.</p>
              {#if partial.length}<p class="font-semibold text-warn" data-testid="research-partial">
                  Expected points are missing for some games: {partial.map((p) => `${p.player_name} has ${p.games_with_expected ?? 0} of ${p.games}`).join(", ")}. The number and the gap are left out.
                </p>{/if}
            {:else if m?.definition}<p>{m.definition}</p>{/if}
            {#if plot === "metric" && frame?.vs}<p>Shares change in percentage points (pp).</p>{/if}
            {#if plot === "metric" && !frame?.vs && !games}<p>To see whether a role has moved, turn on “Compare with other weeks” {ui.next ? "below" : "above"}.</p>{/if}
            {#if plot === "week"}<p>{ui.next ? "A gap means there is no number for that week." : "Every player on one scale. A dash means there is no number for that week."}</p>{:else}<p>{rankNote}</p>{/if}
          </div>
{/snippet}

{#snippet chartBody()}
          {#if plot !== "week"}
            <CompareChart {rows} {heads} />
          {:else if weekRemote.failure}
            <ErrorCard failure={weekRemote.failure} onretry={() => weekRemote.retry()} compact />
          {:else if grid}
            <CompareWeeks players={weekPlayers} />
          {:else}
            <div class="ll-skel h-40" role="status" data-testid="research-weeks-loading"><span class="sr-only">Loading the weeks…</span></div>
          {/if}

{/snippet}

{#snippet tableCard()}
    <Card testid="research-table-card" pad={false}>
      <div class="flex flex-wrap items-end justify-between gap-3 px-inset pt-inset">
        <div class="min-w-0">
          <h2 class="text-xl font-bold">Side by side</h2>
          <p class="text-sm text-ink-3">Tap a stat to chart it.{#if frame?.vs}{` The smaller number is ${lower(baseline)}.`}{/if}</p>
        </div>
        <label class="text-sm font-semibold text-ink-2"
          ><span class="sr-only">Stats shown</span>
          <select class="ll-input min-h-11" bind:value={group} data-testid="research-group">
            <option value="key">Key stats</option>
            <option value="work">Usage</option>
            <option value="eff">Efficiency</option>
            <option value="all">Everything</option>
          </select></label
        >
      </div>
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (a keyboard scrolls the table sideways) -->
      <div class="mt-3 overflow-x-auto pb-2" role="region" aria-label="Side by side" tabindex="0" data-testid="research-table-scroll">
        <table class="tabnum w-full text-sm" data-testid="research-table">
          <thead>
            <tr class="border-b border-line-strong">
              <th scope="col" class="sticky left-0 z-10 min-w-32 bg-surface py-2 pr-2 pl-inset text-left font-semibold text-ink-3">Stat</th>
              {#each picked as p, i (p.gsis_id)}
                <th scope="col" class="min-w-20 py-2 pr-4 text-right align-bottom font-semibold text-ink" title={p.player_name}
                  ><span class="hidden wide:inline">{p.player_name}</span><span class="wide:hidden">{labels[i]}</span></th
                >
              {/each}
            </tr>
          </thead>
          <tbody>
            <tr class="border-b border-line">
              <th scope="row" class="sticky left-0 z-10 bg-surface py-2 pr-2 pl-inset text-left font-normal text-ink">Games</th>
              {#each picked as p (p.gsis_id)}<td class="py-2 pr-4 text-right text-ink"
                  >{p.games}{#if frame?.vs}<span class="block text-xs text-ink-3">{before(p)?.games ?? 0}</span>{/if}</td
                >{/each}
            </tr>
            {#each tableRows as k (k)}
              {@const c = cols.get(k)}
              <tr class="border-b border-line" data-testid="research-row" data-metric={k}>
                <th scope="row" class="sticky left-0 z-10 bg-surface pr-2 pl-inset text-left font-normal"
                  ><button type="button" class="min-h-11 text-left text-accent hover:underline" title={c?.definition} aria-label={`Chart ${c?.label}`} onclick={() => chartIt(k)}>{c?.label}</button></th
                >
                {#each picked as p (p.gsis_id)}
                  <td class="py-2 pr-4 text-right text-ink" data-gsis={p.gsis_id}
                    >{show(measure(p, k), c)}{#if frame?.vs}<span class="block text-xs text-ink-3" data-testid="research-before">{show(measure(before(p), k), c)}</span>{/if}</td
                  >
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </Card>
    <p class="text-center text-sm text-ink-2">
      This is history. For this week's call: <a class="ll-link font-semibold" href={startHref} data-testid="research-start">Who should I start?</a>
    </p>
{/snippet}

<main class="space-y-4" data-testid="compare-research">
{#if ui.next}
  <ScreenHead eyebrow="Research / Compare" title="Compare players" />
  {#if frameRemote.failure}
    <ErrorCard failure={frameRemote.failure} onretry={() => frameRemote.retry()} />
    {#if stretch.win === "weeks" || stretch.vs}<button type="button" class="ll-control text-sm" onclick={() => set({ window: null, weeks: null, vs: null })} data-testid="research-reset-weeks">Show the whole season</button>{/if}
  {:else if frameRemote.data && !frame}
    <p class="ll-error" data-testid="research-incomplete">This list is too long to rank fairly. Pick one position.</p>
  {/if}
  <div class="grid grid-cols-1 gap-4 wide:grid-cols-2 wide:items-start">
    <div class="min-w-0">
      <PlayerBoard {pool} ready={!!frame} {chosen} {position} {min} onposition={(p) => set({ position: p })} onpick={pick} />
    </div>
    <section class="nx-panel min-w-0 p-4" bind:this={chartTop} style="scroll-margin-top:5rem" aria-label="Chart" data-testid="research-plot">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="nx-h3" data-testid="research-title">{title}</h2>
        <select class="ll-input min-h-11" aria-label="Chart" value={plot} onchange={(e) => set({ plot: e.currentTarget.value === "week" ? null : e.currentTarget.value })} data-testid="research-plot-pick">
          <option value="week">By week</option><option value="points">Actual and expected</option><option value="metric">One stat{frame?.vs ? ", before and after" : ""}</option>
        </select>
      </div>
      {#if chosen.length}
        {#if plot !== "points"}
          <div class="mt-3 flex flex-wrap items-center gap-2">
            <div class="nx-split min-w-0 flex-1 basis-72" role="group" aria-label="Stat">
              {#each quick as q (q.key)}<button type="button" aria-pressed={metric === q.key} onclick={() => set({ metric: q.key })} data-testid="research-quick" data-key={q.key}>{q.label}</button>{/each}
            </div>
            <select class="ll-input min-h-11 w-full min-w-0 sm:w-44" aria-label="Every stat" value={metric} onchange={(e) => set({ metric: e.currentTarget.value })} data-testid="research-metric">
              {#each [...cols] as [k, c] (k)}<option value={k}>{c.label}</option>{/each}
            </select>
          </div>
        {/if}
        {#if missing.length && frame}
          <ul class="mt-3 space-y-1" data-testid="research-missing">
            {#each missing as g (g)}<li class="flex items-center justify-between gap-2 text-sm text-warn"><span>{names[g] ?? "One player"} has no {position === "ALL" ? "" : `${position} `}numbers in these weeks.</span><button type="button" class="min-h-11 px-2 font-semibold text-ink-2 hover:text-ink" aria-label={`Remove ${names[g] ?? "the player without numbers"}`} onclick={() => pick(chosen.filter((x) => x !== g))}>Remove</button></li>{/each}
          </ul>
        {/if}
        <div class="mt-4">
          {#if !frame || !enough}
            {#if !frame && !frameRemote.failure}<div class="ll-skel h-64" role="status" data-testid="loading"><span class="sr-only">Loading…</span></div>{/if}
          {:else if plot === "week" && grid && lines.length}
            <WeekLines {lines} {benchmark} statName={frame.catalogue.find((c) => c.id === m?.id)?.label ?? ""} format={(v) => show(v, weekly)} onremove={(g) => pick(chosen.filter((x) => x !== g))} />
          {:else}
            {@render chartBody()}
          {/if}
        </div>
        {#if frame && enough}
          <div class="mt-3 space-y-1 text-xs leading-snug text-ink-3" data-testid="research-sample">
            <p data-testid="research-context">{context}. {pool.filter((p) => p.games >= min).length} {position === "ALL" ? "players" : POSITION_WORDS[position].toLowerCase()} with {min === 1 ? "at least one game" : `at least ${min} games`}. Averages use the games played.{#if bm && !bmPosition} The benchmark needs players at one position.{/if}</p>
          </div>
          <div class="mt-1">{@render chartNotes()}</div>
          <div class="mt-3 space-y-2 border-t border-line pt-3">{@render fileButtons()}{@render saidLine()}</div>
        {/if}
      {:else}
        <div class="py-10 text-center" data-testid="research-empty">
          <p class="font-semibold">Choose up to four players</p>
          <p class="mt-1 text-sm text-ink-2">Their weeks appear here, on one scale.</p>
          <button type="button" class="nx-btn mt-4" disabled={!leaders.length} onclick={() => pick(leaders.map((p) => p.gsis_id))} data-testid="research-leaders">Start with the top four</button>
        </div>
      {/if}
      {#if chosen.length}
        <div class="mt-2 flex flex-wrap gap-2 text-sm">
          {#if anchor && chosen.length < MAX_PLAYERS && near.length}<button type="button" class="ll-control text-sm" onclick={() => pick([...chosen, ...near.map((p) => p.gsis_id)])} data-testid="research-near">Fill with {anchor.position}s closest in points</button>{/if}
          <button type="button" class="ll-control text-sm" onclick={() => pick([])} data-testid="research-clear">Clear</button>
        </div>
      {/if}
    </section>
  </div>
  <h2 class="nx-h3">Weeks and rules</h2>
  {@render filtersCard()}
  {#if frame && enough}{@render tableCard()}{/if}
{:else}
  <ScreenHead eyebrow="Research / Compare" title="Compare players">
    {#snippet answer()}Two to four players over the weeks you pick: what they scored, and the work behind it.{/snippet}
  </ScreenHead>

{@render filtersCard()}
  <Card testid="research-players">
    <div class="space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <label class="sr-only" for="ll-research-find">Find a player by name or NFL team</label>
        <input
          id="ll-research-find"
          class="ll-input min-h-11 flex-1 basis-56"
          type="search"
          autocomplete="off"
          placeholder={chosen.length >= MAX_PLAYERS ? "Remove a player to add another" : "Find a player or NFL team"}
          disabled={!frame || chosen.length >= MAX_PLAYERS}
          bind:value={query}
          data-testid="research-find"
        />
        <span class="sr-only" role="status">{hits.length ? countWords(hits.length) : ""}</span>
        <button type="button" class="ll-control text-sm" disabled={!leaders.length} onclick={() => pick(leaders.map((p) => p.gsis_id))} data-testid="research-leaders">Top 4 by points per game</button>
        {#if chosen.length}<button type="button" class="ll-control text-sm" onclick={() => pick([])} data-testid="research-clear">Clear</button>{/if}
      </div>
      {#if hits.length}
        <ul class="grid grid-cols-1 gap-1.5 sm:grid-cols-2" data-testid="research-hits">
          {#each hits as h (h.gsis_id)}
            <li>
              <button type="button" class="min-h-11 w-full rounded-md border border-line-strong bg-page px-3 py-2 text-left text-sm hover:border-accent" onclick={() => add(h)}
                ><span class="font-semibold">{h.player_name}</span> <span class="text-ink-3">{h.position} · {teamLabel(h.team) ?? "FA"}</span></button
              >
            </li>
          {/each}
        </ul>
      {:else if query && frame}
        <p class="text-sm text-ink-2" role="status" data-testid="research-no-hit">No one by that name played in these weeks{position === "ALL" ? "" : ` at ${position}`}. Try another position or more weeks.</p>
      {/if}
      {#if chosen.length}
        <ul class="flex flex-wrap gap-2" data-testid="research-picks">
          {#each chosen as g (g)}
            {@const p = byId.get(g)}
            {@const name = p?.player_name ?? names[g] ?? "Player without a game here"}
            <li class="inline-flex min-h-11 items-center gap-1 rounded-full border border-line-strong pl-4 text-sm font-semibold" data-testid="research-chip" data-gsis={g}>
              <a class="ll-name" href={withContext(`/player/${g}`, { league, team })}>{name}</a>
              {#if p}<span class="font-normal text-ink-3">{teamLabel(p.team) ?? "FA"}</span>{/if}
              <button type="button" class="grid h-11 w-11 place-items-center rounded-full text-ink-3 hover:text-ink" aria-label={`Remove ${name}`} onclick={() => pick(chosen.filter((x) => x !== g))}>×</button>
            </li>
          {/each}
        </ul>
      {/if}
      {#if anchor && chosen.length < MAX_PLAYERS}
        <div class="flex flex-wrap items-center gap-2 text-sm text-ink-2" data-testid="research-peers">
          <span>Fill with {anchor.position}s closest to {anchor.player_name} in</span>
          <button type="button" class="ll-control text-sm" disabled={!near.length} onclick={() => pick([...chosen, ...near.map((p) => p.gsis_id)])} data-testid="research-near">Points per game</button>
          <button type="button" class="ll-control text-sm" disabled={!nearExpected.length} onclick={() => pick([...chosen, ...nearExpected.map((p) => p.gsis_id)])} data-testid="research-near-expected">Expected points</button>
        </div>
      {/if}
      {#if frame && missing.length}
        <p class="text-sm font-semibold text-warn" role="status" data-testid="research-missing">
          {missing.length === 1 ? "One player has" : `${missing.length} players have`} no numbers here. Change the position or the weeks to bring {missing.length === 1 ? "that player" : "them"} back.
        </p>
      {/if}
    </div>
  </Card>

  {#if frameRemote.failure}
    <ErrorCard failure={frameRemote.failure} onretry={() => frameRemote.retry()} />
    {#if stretch.win === "weeks" || stretch.vs}<button type="button" class="ll-control text-sm" onclick={() => set({ window: null, weeks: null, vs: null })} data-testid="research-reset-weeks">Show the whole season</button>{/if}
  {:else if frameRemote.data && !frame}
    <p class="ll-error" data-testid="research-incomplete">This list is too long to rank fairly. Pick one position.</p>
  {:else if !frame}
    <div class="ll-skel h-64" role="status" data-testid="loading"><span class="sr-only">Loading…</span></div>
  {:else if !enough}
    <div class="ll-empty text-center" data-testid="research-empty">
      <p class="font-semibold text-ink">{pool.length ? (chosen.length ? "Add another player to compare" : "Choose two to four players") : "No one has played in these weeks"}</p>
      <p class="mt-1 text-sm">{pool.length ? "Find them by name above, or start from the top scorers." : "Pick other weeks above."}</p>
    </div>
  {:else}
    <div bind:this={chartTop} style="scroll-margin-top:5rem">
      <Card testid="research-plot">
        <div class="space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <Chips
              label="Chart"
              testid="research-plot-kind"
              current={plot}
              onpick={(k) => set({ plot: k === (ui.next ? "week" : "points") ? null : k })}
              items={[
                { key: "points", label: "Actual and expected" },
                { key: "metric", label: "One stat" },
                { key: "week", label: "By week" },
              ]}
            />
{@render fileButtons()}
          </div>
{@render saidLine()}
          <div class="flex flex-wrap items-end justify-between gap-3 border-t border-line pt-3">
            <div class="min-w-0">
              <h2 class="text-xl font-bold" data-testid="research-title">{title}</h2>
              <p class="text-sm text-ink-3" data-testid="research-context">{context}</p>
            </div>
            {#if plot !== "points"}
              <label class="min-w-0 text-sm font-semibold text-ink-2"
                >Stat
                <select class="ll-input mt-1 block min-h-11 w-full max-w-72" value={metric} onchange={(e) => set({ metric: e.currentTarget.value })} data-testid="research-metric">
                  {#each [...cols] as [k, c] (k)}<option value={k}>{c.label}</option>{/each}
                </select></label
              >
            {/if}
          </div>

{@render chartBody()}
{@render chartNotes()}
        </div>
      </Card>
    </div>

{@render tableCard()}
  {/if}
{/if}
</main>
