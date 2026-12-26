<script lang="ts">
  // CMP-1, CMP-2 · Compare's research view: one to four players over the weeks you choose, on the Stats frame (GET
  // /api/players: one answer for everyone, so all are read from the same weeks and the same sums). It opens empty: no
  // featured player, no verdict. The week-by-week chart leads, with a group from the position beside the players (WR 1–12:
  // lib/compareGroup.ts); the numbers behind it follow, for the whole window or for the one week picked on the chart.
  // Two more charts (actual against expected points, one number against earlier weeks), a PNG and a CSV. Every choice
  // is in the URL except the week being read. The rules (unknown is "—", partial expected points are withheld, ties
  // share a rank) are in lib/compareResearch.ts.
  import type { StatsFrame, StatsRow } from "../../lib/api";
  import {
    ACTUAL, baselineProblem, chartRows, csvOf, EXPECTED, framePath, incomplete, leadersOf, MAX_PLAYERS, measure, metricsOf, modeHref, norm, peersOf, PLAYER_KEYS,
    PUBLIC_SCORING, RESEARCH_POSITIONS, show, shownChange, tableKeys, weekCells, weekInPlay, weeksShown, type Metric, type Plot, type ResearchPosition, type TableGroup,
  } from "../../lib/compareResearch"; // prettier-ignore
  import { bandOf, BANDS, bandWords, groupCells, groupOf, summary, type Band, type Line } from "../../lib/compareGroup";
  import type { LeagueOption } from "../../lib/leagues";
  import { withContext } from "../../lib/md";
  import { columnLabels } from "../../lib/personName";
  import { isRef, refLabel } from "../../lib/refleague";
  import { Remote } from "../../lib/remote.svelte";
  import { route, setParams } from "../../lib/router.svelte";
  import { readStretch, words } from "../../lib/stretch";
  import { teamLabel } from "../../lib/theme";
  import { compareIds } from "../rankings/rank";
  import Card from "../Card.svelte";
  import Chips from "../Chips.svelte";
  import ErrorCard from "../ErrorCard.svelte";
  import ScreenHead from "../ScreenHead.svelte";
  import WeekSlider from "../stretch/WeekSlider.svelte";
  import CompareChart from "./CompareChart.svelte";
  import CompareTimeline from "./CompareTimeline.svelte";
  import CompareWeeks from "./CompareWeeks.svelte";

  type Frame = StatsFrame & { week?: number | null; league_season?: number };
  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  // ------------------------------------------------------------------------------------------ the choices (the URL)
  const params = $derived(route.current.params);
  const chosen = $derived(compareIds(params));
  const leagueName = $derived(isRef(league) ? refLabel(league) : (options.find((o) => o.league_id === league)?.name ?? "Your league"));
  // `sc`: a public scoring read here only; the app's own league stays picked
  const sc = $derived(PUBLIC_SCORING.some((s) => s.key === params.get("sc")) ? params.get("sc")! : league);
  const scorings = $derived([...(PUBLIC_SCORING.some((s) => s.key === league) ? [] : [{ key: league, label: leagueName }]), ...PUBLIC_SCORING]);
  // a private league's name never goes into a file made to be posted
  const fileScoring = $derived(isRef(sc) ? (PUBLIC_SCORING.find((s) => s.key === sc)?.label ?? refLabel(sc)) : "My league's scoring");
  const position = $derived.by((): ResearchPosition => {
    const p = params.get("position")?.toUpperCase() as ResearchPosition;
    return RESEARCH_POSITIONS.includes(p) ? p : chosen.length ? "ALL" : "WR";
  });
  const stretch = $derived(readStretch(params));
  const season = $derived(params.get("season"));
  const plot = $derived.by((): Plot => {
    const p = params.get("plot");
    return p === "metric" || p === "points" ? p : "week";
  });
  const min = $derived(Math.max(1, Math.min(18, Math.floor(Number(params.get("min_games")) || 1))));
  let statGroup = $state<TableGroup>("key");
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
  /** The answer, its weeks cut at the last one played: a link that asks for 14–18 in week 16 reads "Weeks 14–16". */
  const frame = $derived.by((): Frame | null => {
    const d = frameRemote.data;
    if (!d || incomplete(d)) return null;
    const { weeks, through_week: end } = d.window;
    return weeks && end && weeks[1] > end ? { ...d, window: { ...d.window, weeks: [weeks[0], end] } } : d;
  });
  const pool = $derived(frame?.players ?? []);
  const cols = $derived(frame ? metricsOf(frame) : new Map<string, Metric>());
  const byId = $derived(new Map(pool.map((p) => [p.gsis_id, p])));
  const picked = $derived(chosen.map((g) => byId.get(g)).filter((p): p is StatsRow => !!p));
  const missing = $derived(chosen.filter((g) => !byId.has(g)));
  const metric = $derived.by(() => {
    // a link from before the week-by-week chart led names its chart but not its stat: that was target share
    const m = params.get("metric") ?? (params.get("plot") && plot !== "points" ? "target_share" : ACTUAL);
    return cols.has(m) ? m : cols.has("target_share") ? "target_share" : ACTUAL;
  });
  const m = $derived(cols.get(metric));
  // names outlive an answer that does not hold the player (a bye, another position): the chip still says who
  const names: Record<string, string> = $state({});
  $effect(() => {
    for (const p of picked) names[p.gsis_id] = p.player_name;
  });
  const enough = $derived(picked.length >= 1);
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

  // ------------------------------------------------------------------------------------------ the group (WR 1–12)
  const band = $derived(bandOf(params.get("bench")));
  const agg = $derived(params.get("agg") === "median" ? ("median" as const) : ("mean" as const));
  const order = $derived(params.get("order") === "expected" ? ("expected" as const) : ("actual" as const));
  const rankKey = $derived(order === "expected" ? EXPECTED : ACTUAL);
  const rankWords = $derived(order === "expected" ? "expected points per game" : "points per game");
  /** The players' one position; "" when they differ or one has no numbers here. */
  const only = $derived(picked.length && !missing.length && picked.every((p) => p.position === picked[0].position) ? picked[0].position : "");
  const cohort = $derived(groupOf(pool, only, min, band, (p) => measure(p, rankKey)));
  const members = $derived(cohort.members);
  const tag = $derived(`${only} ${bandWords(band)} ${agg === "median" ? "median" : "average"}`);
  const groupRule = $derived(`Ranked by ${rankWords}, ${min}+ game${min === 1 ? "" : "s"}`);
  /** A group's number always has a decimal (an average of whole targets is not whole). */
  const decimal = (c: Metric | undefined) => (c?.format === "int" ? { ...c, format: "pts" as Metric["format"] } : c);
  const groupValue = (k: string) => summary(members.map((p) => measure(p, k)), agg); // prettier-ignore
  // one big game can put a player in the group: say so, and offer a higher minimum
  const fairMin = $derived.by(() => {
    const w = frame?.window.weeks;
    return w && !games ? Math.ceil((w[1] - w[0] + 1) * 0.6) : 1;
  });
  const thin = $derived(members.filter((p) => p.games < fairMin).length);

  // each player keeps his colour and shape while he is on screen, whoever is removed
  let held: Record<string, number> = {};
  const slots = $derived.by(() => {
    const next: Record<string, number> = {};
    for (const g of chosen) if (g in held) next[g] = held[g];
    for (const g of chosen) next[g] ??= PLAYER_KEYS.findIndex((_, i) => !Object.values(next).includes(i));
    return (held = next);
  });
  const lines = $derived.by((): Line[] => {
    if (!grid || !m) return [];
    const weeks = weeksShown(grid, picked.map((p) => p.gsis_id), games); // prettier-ignore
    const out: Line[] = picked.map((p) => ({ id: p.gsis_id, name: p.player_name, slot: slots[p.gsis_id], cells: weekCells(grid, p.gsis_id, m, weeks, { games, inPlay }) }));
    // his last N games fall in different weeks for everyone, so a group has no shared week there
    if (members.length && !games && weekRemote.data && !incomplete(weekRemote.data)) {
      const weekly = decimal({ ...m, key: m.id });
      const cells = groupCells(weeks, members.map((p) => weeks.map((w) => grid.values[p.gsis_id]?.[grid.weeks.indexOf(w)])), agg, (v) => show(v, weekly)); // prettier-ignore
      out.push({ id: "group", name: tag, slot: 0, ref: true, cells });
    }
    return out;
  });

  // the week being read: the one kept (a tap, a click, a key), or the one under the mouse for as long as it is there
  let kept = $state<number | null>(null);
  let hover = $state<number | null>(null);
  const weeksOn = $derived(lines[0]?.cells.map((c) => c.week) ?? []);
  const here = $derived.by(() => {
    if (kept !== null && weeksOn.includes(kept)) return kept;
    return [...weeksOn].reverse().find((_, i) => lines.some((l) => !l.ref && l.cells[weeksOn.length - 1 - i].v !== null)) ?? weeksOn[weeksOn.length - 1] ?? null;
  });
  const shownWeek = $derived(hover !== null && weeksOn.includes(hover) ? hover : here);
  function readWeek(w: number | null, keep: boolean) {
    if (keep) kept = w;
    hover = keep ? null : w;
  }

  // the table for one week: the same stats, the same group, that week's answer (asked for only when it is picked)
  let evidence = $state<number | null>(null);
  const oneWeek = $derived(plot === "week" && evidence !== null && weeksOn.includes(evidence) ? evidence : null);
  const oneRemote = new Remote<Frame>();
  const onePath = $derived(oneWeek === null ? null : framePath({ league: sc, position, stretch: { win: "weeks", weeks: [oneWeek, oneWeek], vs: null }, season }));
  $effect(() => oneRemote.load(onePath, onauth));
  const oneById = $derived(oneWeek !== null && oneRemote.data && !incomplete(oneRemote.data) ? new Map(oneRemote.data.players.map((p) => [p.gsis_id, p])) : null);
  /** A player's row in the table's weeks. */
  const rowOf = (p: StatsRow) => (oneWeek === null ? p : oneById?.get(p.gsis_id));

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
  const now = $derived.by(() => {
    const w = frame?.window;
    if (!w) return "";
    if (w.basis === "games") return `Last ${w.n} games`;
    return w.weeks ? (w.weeks[0] === w.weeks[1] ? `Week ${w.weeks[0]}` : `Weeks ${w.weeks[0]}–${w.weeks[1]}`) : w.label;
  });
  const heads = $derived.by((): [string, string, string] => (plot === "points" ? ["Expected", "Actual", "Gap"] : frame?.vs ? [baseline, now, "Change"] : ["", now, ""]));
  const rows = $derived(frame ? chartRows(frame, picked, cols, plot, metric, min) : []);
  const title = $derived(plot === "points" ? "Actual and expected points per game" : plot === "week" ? `${frame?.catalogue.find((c) => c.id === m?.id)?.label.replace(/ per game$/, "") ?? ""} by week` : (m?.label ?? ""));
  const context = $derived([frame?.season, fileScoring, now, plot === "metric" && baseline ? `against ${lower(baseline)}` : "", inPlay && !games ? `week ${inPlay} not complete` : ""].filter(Boolean).join(" · "));
  const partial = $derived(picked.filter((p) => p.games_with_expected !== p.games));
  const canPng = $derived(enough && (plot === "week" ? lines.some((p) => !p.ref && p.cells.some((c) => c.v !== null)) : rows.some((r) => r.b !== null)));
  const rankNote = $derived(
    `Ranks count ${position === "ALL" ? "players at the same position" : `${position}s`} with ${min === 1 ? "at least one game" : `at least ${min} games`}, highest number first; ties share a rank.`,
  );

  // ------------------------------------------------------------------------------------------ the files and the link
  const fileName = $derived(`compare-${plot === "points" ? "points" : (m?.id ?? "metric").replaceAll("_", "-")}${plot === "week" ? "-by-week" : ""}`);
  async function savePng() {
    const { chartPng, timelinePng } = await import("../../lib/comparePng");
    if (plot === "week") {
      const total = (l: Line) => (l.ref ? show(groupValue(metric).v, decimal(m)) : show(measure(byId.get(l.id), metric), m));
      const note = lines.some((l) => l.ref) ? `Dashed: the ${tag}. ${groupRule}; the same ${members.length} players every week, counting those who played.` : "One scale for every player. A gap: no number for that week.";
      timelinePng({ lines: lines.map((l) => ({ ...l, total: total(l) })), pct: m?.format === "pct", title, context, window: now, note, inPlay, filename: `${fileName}.png` });
    } else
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
    const group = members.length
      ? { label: tag, rule: groupRule, rankKey, members, first: BANDS[band][0], value: groupValue, cells: lines.find((l) => l.ref)?.cells ?? [] }
      : null;
    const text = csvOf({ frame, picked, cols, scoring: fileScoring, windows: [now, baseline], week: plot === "week" && grid && m ? { grid, metric: m } : null, group });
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
      bench: band,
      order,
      agg,
      plot,
      metric,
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

  let chartTop = $state<HTMLElement | null>(null);
  function chartIt(k: string) {
    set({ metric: k, plot: plot === "week" ? "week" : "metric" });
    chartTop?.scrollIntoView({ block: "start", behavior: "smooth" });
  }
  const keys = $derived(frame && enough ? tableKeys(cols, statGroup, plot === "points" ? null : metric, picked.map((p) => p.position)) : []);
  const before = (p: StatsRow) => frame?.vs?.players[p.gsis_id];
  const tableRows = $derived(keys.filter((k) => picked.some((p) => measure(p, k) !== null || measure(before(p), k) !== null)));
  const labels = $derived(columnLabels(picked.map((p) => p.player_name)));
  const chipLabels = $derived(columnLabels(chosen.map((g) => byId.get(g)?.player_name ?? names[g])));
  let addOpen = $state(false); // the search and the fills: always there before the first pick, then behind "Add player"
  const adding = $derived(!chosen.length || (addOpen && chosen.length < MAX_PLAYERS));
  let editing = $state<boolean | null>(null); // the filters: open until there is a player, then as last left
  const open = $derived(editing ?? !chosen.length);
  const scoringName = $derived(scorings.find((s) => s.key === sc)?.label ?? leagueName);
  const mainKey = $derived(plot === "points" ? ACTUAL : metric); // the stat of the line under the chart
  const mainStat = $derived(cols.get(mainKey));
  const firstValue = $derived(picked[0] ? measure(picked[0], mainKey) : null);
  const groupNow = $derived(groupValue(mainKey));
  const startHref = $derived(modeHref(params, "start", league, team));
</script>

{#snippet playing()}
  {#if inPlay}<p class="text-sm text-ink-2" data-testid="research-in-play">
      Week {inPlay} is this week: some teams may not have finished playing.
      {#if inPlay > 1 && !games && frame?.window.weeks && frame.window.weeks[0] < inPlay}<button
          type="button"
          class="ll-link font-semibold"
          onclick={() => set({ window: "weeks", weeks: `${frame!.window.weeks![0]}-${inPlay - 1}` })}
          data-testid="research-complete-weeks">End at week {inPlay - 1}</button
        >{/if}
    </p>{/if}
{/snippet}

<main class="space-y-4" data-testid="compare-research">
  <ScreenHead eyebrow="Research / Compare" title="Compare players">
    {#snippet answer()}{#if !chosen.length}One to four players, week by week, against the best at their position.{/if}{/snippet}
  </ScreenHead>

  <Card testid="research-filters">
    <div class="space-y-3">
      <button type="button" class="flex min-h-11 w-full items-center justify-between gap-3 text-left text-sm" aria-expanded={open} onclick={() => (editing = !open)} data-testid="research-filters-toggle">
        <span class="min-w-0 font-semibold text-ink" data-testid="research-filters-line">{[frame?.season, scoringName, position === "ALL" ? "All positions" : position, now || words(stretch, 1, through ?? 18), `${min}+ games`].filter(Boolean).join(" · ")}</span>
        <span class="shrink-0 font-semibold text-accent">{open ? "Done" : "Edit"}</span>
      </button>
      {#if open}
        <div class="flex flex-wrap items-end gap-3">
          <label class="min-w-0 flex-1 basis-40 text-sm font-semibold text-ink-2"
            >Scoring
            <select class="ll-input mt-1 min-h-11 w-full" value={sc} onchange={(e) => set({ sc: e.currentTarget.value === league ? null : e.currentTarget.value })} data-testid="research-scoring">
              {#each scorings as s (s.key)}<option value={s.key}>{s.label}</option>{/each}
            </select></label
          >
          <label class="min-w-0 flex-1 basis-36 text-sm font-semibold text-ink-2"
            >Position
            <select class="ll-input mt-1 min-h-11 w-full" value={position} onchange={(e) => set({ position: e.currentTarget.value })} data-testid="research-position">
              {#each RESEARCH_POSITIONS as p (p)}<option value={p}>{p === "ALL" ? "All (QB, RB, WR, TE)" : p}</option>{/each}
            </select></label
          >
          <label class="w-32 text-sm font-semibold text-ink-2"
            >Minimum games
            <input class="ll-input mt-1 min-h-11 w-full" type="number" inputmode="numeric" min="1" max="18" value={min} onchange={(e) => { set({ min_games: e.currentTarget.value === "1" ? null : e.currentTarget.value }); e.currentTarget.value = String(min); }} data-testid="research-min" /></label
          >
        </div>
        {#if through}<WeekSlider first={1} last={through} {stretch} onchange={set} testid="research-slider" />{/if}
      {/if}
      {#if problem}<p class="ll-warning text-sm" role="status" data-testid="research-baseline-problem">{problem}</p>{/if}
      {#if !enough}{@render playing()}{/if}
      {#if frame && frame.season !== frame.league_season}<p class="text-sm text-ink-2" data-testid="research-season">
          Showing the {frame.season} season. <button type="button" class="ll-link font-semibold" onclick={() => set({ season: null, window: null, weeks: null, vs: null })}>Go to this season</button>
        </p>{/if}
      {#if chosen.length}
        <ul class="flex flex-wrap gap-2" data-testid="research-picks">
          {#each chosen as g, i (g)}
            {@const p = byId.get(g)}
            {@const name = p?.player_name ?? names[g] ?? "Player without a game here"}
            <li class="inline-flex min-h-11 items-center gap-1 rounded-full border border-line-strong pl-3.5 text-sm font-semibold" data-testid="research-chip" data-gsis={g}>
              <a class="ll-name" href={withContext(`/player/${g}`, { league, team })} title={name}><span class="hidden sm:inline">{name}</span><span class="sm:hidden">{chipLabels[i] || name}</span></a>
              {#if p}<span class="font-normal text-ink-3">{teamLabel(p.team) ?? "FA"}</span>{/if}
              <button type="button" class="grid h-11 w-11 place-items-center rounded-full text-ink-3 hover:text-ink" aria-label={`Remove ${name}`} onclick={() => pick(chosen.filter((x) => x !== g))}>×</button>
            </li>
          {/each}
          {#if chosen.length < MAX_PLAYERS}<li><button type="button" class="ll-control rounded-full text-sm" aria-expanded={adding} onclick={() => (addOpen = !adding)} data-testid="research-add">{adding ? "Close" : "+ Add player"}</button></li>{/if}
          <li><button type="button" class="min-h-11 px-2 text-sm font-semibold text-ink-3 hover:text-ink" onclick={() => { addOpen = false; pick([]); }} data-testid="research-clear">Clear</button></li>
        </ul>
      {/if}
      {#if adding}
        <div class="flex flex-wrap items-center gap-2">
          <label class="sr-only" for="ll-research-find">Find a player by name or NFL team</label>
          <input
            id="ll-research-find"
            class="ll-input min-h-11 flex-1 basis-56"
            type="search"
            autocomplete="off"
            placeholder="Find a player or NFL team"
            disabled={!frame}
            bind:value={query}
            data-testid="research-find"
          />
          <button type="button" class="ll-control text-sm" disabled={!leaders.length} onclick={() => pick(leaders.map((p) => p.gsis_id))} data-testid="research-leaders">Top 4 by points per game</button>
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
          <p class="text-sm text-ink-2" data-testid="research-no-hit">No one by that name played in these weeks{position === "ALL" ? "" : ` at ${position}`}. Try another position or more weeks.</p>
        {/if}
        {#if anchor}
          <div class="flex flex-wrap items-center gap-2 text-sm text-ink-2" data-testid="research-peers">
            <span>Fill with {anchor.position}s closest to {anchor.player_name} in</span>
            <button type="button" class="ll-control text-sm" disabled={!near.length} onclick={() => pick([...chosen, ...near.map((p) => p.gsis_id)])} data-testid="research-near">Points per game</button>
            <button type="button" class="ll-control text-sm" disabled={!nearExpected.length} onclick={() => pick([...chosen, ...nearExpected.map((p) => p.gsis_id)])} data-testid="research-near-expected">Expected points</button>
          </div>
        {/if}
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
    <div class="ll-skel h-64" aria-label="Loading" data-testid="loading"></div>
  {:else if !enough}
    <div class="ll-empty text-center" data-testid="research-empty">
      <p class="font-semibold text-ink">{pool.length ? (chosen.length ? "No numbers here for these weeks" : "Choose one to four players") : "No one has played in these weeks"}</p>
      <p class="mt-1 text-sm">{pool.length ? "Find them by name above, or start from the top scorers." : "Pick other weeks above."}</p>
    </div>
  {:else}
    <div bind:this={chartTop} style="scroll-margin-top:5rem">
      <Card testid="research-plot">
        <div class="space-y-3">
          <div class="min-w-0">
            <h2 class="text-xl font-bold" data-testid="research-title">{title}</h2>
            <p class="text-sm text-ink-3" data-testid="research-context">{context}</p>
          </div>

          {#if plot !== "week"}
            <CompareChart {rows} {heads} />
          {:else if weekRemote.failure}
            <ErrorCard failure={weekRemote.failure} onretry={() => weekRemote.retry()} compact />
          {:else if grid}
            {#if weeksOn.length}<CompareTimeline {lines} pct={m?.format === "pct"} size={members.length} {inPlay} label={title} week={shownWeek} onweek={readWeek} />
            {:else}<p class="ll-empty text-center text-sm" data-testid="research-weeks-none">No week here has a number for this stat.</p>{/if}
          {:else}
            <div class="ll-skel h-80" aria-label="Loading the weeks" data-testid="research-weeks-loading"></div>
          {/if}
          {@render playing()}

          {#if members.length && picked[0]}
            <dl class="grid grid-cols-3 gap-3 border-t border-line pt-3" data-testid="research-versus">
              {#each [[picked[0].player_name, show(firstValue, mainStat)], [tag, show(groupNow.v, decimal(mainStat))], ["Difference", show(shownChange(groupNow.v, firstValue, decimal(mainStat)), decimal(mainStat), true)]] as [name, v] (name)}
                <div class="flex min-w-0 flex-col justify-between"><dt class="text-xs leading-tight text-ink-3">{name}</dt><dd class="tabnum text-xl font-bold text-ink">{v}</dd></div>
              {/each}
            </dl>
            <p class="text-xs text-ink-3" data-testid="research-versus-note">
              {mainStat?.label}, {lower(now)}.{#if groupNow.n < members.length}{` The group counts ${groupNow.n} of ${members.length} players: the others have no complete number.`}{/if}
            </p>
          {/if}

          <div class="flex flex-wrap items-center justify-between gap-2">
            <Chips
              label="Chart"
              testid="research-plot-kind"
              current={plot}
              onpick={(k) => set({ plot: k, metric })}
              items={[
                { key: "week", label: "By week" },
                { key: "points", label: "Actual and expected" },
                { key: "metric", label: "One stat" },
              ]}
            />
          </div>
          <div class="flex flex-wrap items-end gap-3" data-testid="research-bench">
            {#if plot !== "points"}
              <label class="min-w-0 flex-1 basis-36 text-sm font-semibold text-ink-2 sm:max-w-72"
                >Stat
                <select class="ll-input mt-1 block min-h-11 w-full" value={metric} onchange={(e) => set({ metric: e.currentTarget.value })} data-testid="research-metric">
                  {#each [...cols] as [k, c] (k)}<option value={k}>{c.label}</option>{/each}
                </select></label
              >
            {/if}
            <label class="min-w-0 flex-1 basis-36 text-sm font-semibold text-ink-2 sm:max-w-56"
              >Compare with
              <select class="ll-input mt-1 block min-h-11 w-full" value={band} onchange={(e) => set({ bench: e.currentTarget.value === "tier" ? null : e.currentTarget.value })} data-testid="research-band">
                {#each Object.keys(BANDS) as Band[] as b (b)}<option value={b}>{b === "off" ? "Players only" : `${only || "Rank"} ${bandWords(b)}`}</option>{/each}
              </select></label
            >
            {#if band !== "off"}
              <label class="min-w-0 flex-1 basis-36 text-sm font-semibold text-ink-2 sm:max-w-56"
                >Rank by
                <select class="ll-input mt-1 block min-h-11 w-full" value={order} onchange={(e) => set({ order: e.currentTarget.value === "actual" ? null : e.currentTarget.value })} data-testid="research-order">
                  <option value="actual">Points</option>
                  <option value="expected">Expected points</option>
                </select></label
              >
              <label class="min-w-0 flex-1 basis-28 text-sm font-semibold text-ink-2 sm:max-w-40"
                >Show the
                <select class="ll-input mt-1 block min-h-11 w-full" value={agg} onchange={(e) => set({ agg: e.currentTarget.value === "mean" ? null : e.currentTarget.value })} data-testid="research-agg">
                  <option value="mean">Average</option>
                  <option value="median">Median</option>
                </select></label
              >
            {/if}
          </div>
          {#if band !== "off"}
            {#if !only}
              <p class="text-sm text-ink-2" data-testid="research-no-group">{missing.length ? "A group needs numbers for every player you picked." : "These players do not share a position. Keep one position to see its group."}</p>
            {:else if !members.length}
              <p class="text-sm text-ink-2" data-testid="research-no-group">Only {cohort.count} {only}{cohort.count === 1 ? "" : "s"} can be ranked here, too few for {only} {bandWords(band)}. Pick more weeks or lower the minimum games.</p>
            {:else}
              <details class="text-sm text-ink-2" data-testid="research-members">
                <summary class="min-h-11 cursor-pointer py-2.5"><span class="chev" aria-hidden="true">›</span> Who is in {only} {bandWords(band)}? Cutoff: {show(cohort.cutoff, cols.get(rankKey))} {rankWords}</summary>
                <p class="text-xs text-ink-3">{groupRule}, over {lower(now)}. The same players count for every stat and every week.</p>
                <ol class="tabnum mt-2 grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2">
                  {#each members as p, i (p.gsis_id)}<li class="flex justify-between gap-3"><span>{BANDS[band][0] + i}. {p.player_name}</span><span>{show(measure(p, rankKey), cols.get(rankKey))}</span></li>{/each}
                </ol>
                {#if cohort.tied}<p class="mt-2 text-xs" data-testid="research-tied">Players are tied at the edge of this group. A fixed order, not the weeks, decides who is in.</p>{/if}
              </details>
              {#if thin}<p class="text-sm text-ink-2" data-testid="research-thin">
                  {thin} of the {members.length} played fewer than {fairMin} games here, so one big game can carry a player in.
                  <button type="button" class="ll-link font-semibold" onclick={() => set({ min_games: String(fairMin) })}>Count {fairMin}+ games</button>
                </p>{/if}
              {#if plot === "week" && games}<p class="text-sm text-ink-2" data-testid="research-group-games">
                  Last games fall in different weeks for each player, so the group is in the table only.
                  <button type="button" class="ll-link font-semibold" onclick={() => set({ window: `${stretch.win}w`, weeks: null, vs: null })}>Use the last {stretch.win.slice(4)} weeks</button>
                </p>{/if}
            {/if}
          {/if}

          <div class="flex flex-wrap gap-2 border-t border-line pt-3">
            <button type="button" class="ll-control min-h-10 px-3 text-sm" disabled={!canPng} onclick={savePng} data-testid="research-png">Save PNG</button>
            <button type="button" class="ll-control min-h-10 px-3 text-sm" disabled={plot === "week" && !grid} onclick={saveCsv} data-testid="research-csv">Save CSV</button>
            <button type="button" class="ll-control min-h-10 px-3 text-sm" disabled={!isRef(sc)} onclick={copyLink} title={isRef(sc) ? undefined : "Pick a public scoring first: a link never shares your league"} data-testid="research-copy">Copy link</button>
          </div>
          {#if !isRef(sc)}<p class="text-xs text-ink-3" data-testid="research-private">Copy link needs Full PPR, Half PPR or Standard scoring: a link never shares your league.</p>{/if}
          {#if said}<p class="text-sm font-semibold text-ink" role="status" data-testid="research-said">{said}</p>{/if}
          {#if link}<input class="ll-input w-full text-sm" readonly value={link} aria-label="Link to this comparison" onfocus={(e) => e.currentTarget.select()} />{/if}

          <div class="space-y-1 text-xs leading-snug text-ink-3" data-testid="research-notes">
            {#if plot === "points"}
              <p>Expected points value the chances a player got, at the average return. They look back and do not forecast. A gap cannot tell skill from luck on its own.</p>
              {#if partial.length}<p class="font-semibold text-warn" data-testid="research-partial">
                  Expected points are missing for some games: {partial.map((p) => `${p.player_name} has ${p.games_with_expected ?? 0} of ${p.games}`).join(", ")}. The number and the gap are left out.
                </p>{/if}
            {:else if m?.definition}<p>{m.definition}</p>{/if}
            {#if plot === "metric" && frame.vs}<p>Shares change in percentage points (pp).</p>{/if}
            {#if plot === "metric" && !frame.vs && !games}<p>To see whether a role has moved, turn on “Compare with other weeks” above.</p>{/if}
            {#if plot === "week"}<p>Every player on one scale. A break in a line: no number for that week.</p>{:else}<p>{rankNote}</p>{/if}
          </div>
        </div>
      </Card>
    </div>

    {#if plot === "week" && weeksOn.length}
      <Card testid="research-weeks-card" pad={false}>
        <div class="px-inset pt-inset">
          <h2 class="text-xl font-bold">Week by week</h2>
          <p class="text-sm text-ink-3">{title.replace(/ by week$/, "")}. Tap a week to read it on the chart.</p>
        </div>
        <div class="mt-2"><CompareWeeks {lines} size={members.length} week={shownWeek} {inPlay} label={title} onweek={(w) => readWeek(w, true)} /></div>
      </Card>
    {/if}

    <Card testid="research-table-card" pad={false}>
      <div class="flex flex-wrap items-end justify-between gap-3 px-inset pt-inset">
        <div class="min-w-0">
          <h2 class="text-xl font-bold">What is behind it</h2>
          <p class="text-sm text-ink-3">Tap a stat to chart it.{#if frame.vs && oneWeek === null}{` The smaller number is ${lower(baseline)}.`}{/if}</p>
        </div>
        <label class="text-sm font-semibold text-ink-2"
          ><span class="sr-only">Stats shown</span>
          <select class="ll-input min-h-11" bind:value={statGroup} data-testid="research-group">
            <option value="key">Key stats</option>
            <option value="work">Usage</option>
            <option value="eff">Efficiency</option>
            <option value="all">Everything</option>
          </select></label
        >
      </div>
      {#if plot === "week" && here !== null}
        <div class="mt-3 px-inset">
          <Chips
            label="Weeks in the table"
            testid="research-evidence"
            current={oneWeek === null ? "all" : String(oneWeek)}
            onpick={(k) => (evidence = k === "all" ? null : Number(k))}
            items={[{ key: "all", label: now }, ...[...new Set([oneWeek ?? here, here])].map((w) => ({ key: String(w), label: `Week ${w} only` }))]}
          />
        </div>
      {/if}
      {#if oneWeek !== null && oneRemote.failure}<div class="p-inset"><ErrorCard failure={oneRemote.failure} onretry={() => oneRemote.retry()} compact /></div>
      {:else if oneWeek !== null && !oneById}<div class="ll-skel m-4 h-64" aria-label="Loading the week" data-testid="research-one-loading"></div>
      {:else}
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (a keyboard scrolls the table sideways) -->
      <div class="mt-3 overflow-x-auto pb-2" role="region" aria-label="What is behind it" tabindex="0" data-testid="research-table-scroll">
        <table class="tabnum w-full text-sm" data-testid="research-table">
          <thead>
            <tr class="border-b border-line-strong">
              <th scope="col" class="sticky left-0 z-10 min-w-32 bg-surface py-2 pr-2 pl-inset text-left font-semibold text-ink-3">Stat</th>
              {#each picked as p, i (p.gsis_id)}
                <th scope="col" class="min-w-20 py-2 pr-4 text-right align-bottom font-semibold text-ink" title={p.player_name}
                  ><span class="hidden wide:inline">{p.player_name}</span><span class="wide:hidden">{labels[i]}</span></th
                >
              {/each}
              {#if members.length}<th scope="col" class="min-w-24 bg-raised py-2 pr-4 pl-2 text-right align-bottom font-semibold text-ink" data-testid="research-group-head">{tag}</th>{/if}
            </tr>
          </thead>
          <tbody>
            <tr class="border-b border-line">
              <th scope="row" class="sticky left-0 z-10 bg-surface py-2 pr-2 pl-inset text-left font-normal text-ink">Games</th>
              {#each picked as p (p.gsis_id)}<td class="py-2 pr-4 text-right text-ink"
                  >{rowOf(p)?.games ?? 0}{#if frame.vs && oneWeek === null}<span class="block text-xs text-ink-3">{before(p)?.games ?? 0}</span>{/if}</td
                >{/each}
              {#if members.length}<td class="bg-raised py-2 pr-4 pl-2 text-right text-ink">{(summary(members.map((p) => rowOf(p)?.games ?? 0), agg).v ?? 0).toFixed(1)}</td>{/if}
            </tr>
            {#each tableRows as k (k)}
              {@const c = cols.get(k)}
              {@const all = summary(members.map((p) => measure(rowOf(p), k)), agg)}
              {@const charted = plot !== "points" && k === metric}
              <tr class="border-b border-line" data-testid="research-row" data-metric={k}>
                <th scope="row" class="sticky left-0 z-10 bg-surface pr-2 pl-inset text-left font-normal"
                  ><button type="button" class="min-h-11 text-left text-accent hover:underline {charted ? 'font-bold' : ''}" aria-current={charted ? "true" : undefined} title={c?.definition} aria-label={`Chart ${c?.label}`} onclick={() => chartIt(k)}>{c?.label}</button></th
                >
                {#each picked as p (p.gsis_id)}
                  <td class="py-2 pr-4 text-right text-ink" data-gsis={p.gsis_id}
                    >{show(measure(rowOf(p), k), c)}{#if frame.vs && oneWeek === null}<span class="block text-xs text-ink-3" data-testid="research-before">{show(measure(before(p), k), c)}</span>{/if}</td
                  >
                {/each}
                {#if members.length}<td class="bg-raised py-2 pr-4 pl-2 text-right text-ink" data-testid="research-group-value"
                    >{show(all.v, decimal(c))}{#if all.n < members.length}<span class="block text-xs text-ink-3">{all.n} of {members.length}</span>{/if}</td
                  >{/if}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      {/if}
    </Card>
    <p class="text-center text-sm text-ink-2">
      This is history. For this week's call: <a class="ll-link font-semibold" href={startHref} data-testid="research-start">Who should I start?</a>
    </p>
  {/if}
</main>
