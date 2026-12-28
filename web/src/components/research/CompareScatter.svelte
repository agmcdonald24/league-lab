<script lang="ts">
  // Compare's scatterplot: a whole position on any two stats, up to four players highlighted, on the Stats frame (GET
  // /api/players: the same answer Research and Player Stats read). It opens with nobody picked. Everything that shapes
  // the chart is in the URL; the copied link, the PNG and the CSV leave out the league and whose players they are. The
  // rules (who counts, the reference group, the fit) are lib/scatter.ts; the layout is lib/scatterScene.ts.
  import { MediaQuery } from "svelte/reactivity";
  import type { StatsFrame, StatsRow } from "../../lib/api";
  import { ACTUAL, completeFrame, EXPECTED, framePath, MAX_PLAYERS, measure, norm, PLAYER_KEYS, scoringOf, show, weekInPlay, windowWords } from "../../lib/compareResearch";
  import type { LeagueOption } from "../../lib/leagues";
  import { withContext } from "../../lib/md";
  import { columnLabels } from "../../lib/personName";
  import { isRef, refLabel } from "../../lib/refleague";
  import { Remote } from "../../lib/remote.svelte";
  import { route, setParams } from "../../lib/router.svelte";
  import {
    autoMinimums, axesOf, axisName, cohortOf, cohortWords, coverageWarning, equalPair, excluded, fieldOf, floorsParam, GUIDES, guideWords, isThin, LABELS, MARKS, missingOf, oneOf, parseFloors,
    presetsFor, REFS, sampleOf, SCATTER_POSITIONS, scatterCsv, SCOPES, sourcesOf, volume, volumeLabel, volumesOf, type Choice, type Point, type RankBy, type Ref, type ScatterPosition,
  } from "../../lib/scatter"; // prettier-ignore
  import { PIN_DARK, PIN_LIGHT, sceneOf, shapePath, type SceneInput } from "../../lib/scatterScene";
  import { readStretch } from "../../lib/stretch";
  import { TEAMS, teamLabel } from "../../lib/theme";
  import { compareIds } from "../rankings/rank";
  import Card from "../Card.svelte";
  import Chips from "../Chips.svelte";
  import ErrorCard from "../ErrorCard.svelte";
  import Headshot from "../Headshot.svelte";
  import ScreenHead from "../ScreenHead.svelte";
  import WeekSlider from "../stretch/WeekSlider.svelte";
  import AxisPicker from "./AxisPicker.svelte";
  import ScatterChart from "./ScatterChart.svelte";

  type Frame = StatsFrame & { week?: number | null; league_season?: number };
  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  // ------------------------------------------------------------------------------------------ the choices (the URL)
  const params = $derived(route.current.params);
  const pins = $derived(compareIds(params));
  const leagueName = $derived(isRef(league) ? refLabel(league) : (options.find((o) => o.league_id === league)?.name ?? "Your league"));
  const scoring = $derived(scoringOf(params, league, leagueName));
  /** Null: a link from a mixed list (All, WR / TE): a benchmark needs one position, so the screen asks which. */
  const position = $derived.by((): ScatterPosition | null => {
    const p = params.get("position")?.toUpperCase() as ScatterPosition;
    return SCATTER_POSITIONS.includes(p) ? p : params.get("position") || pins.length ? null : "WR";
  });
  const stretch = $derived({ ...readStretch(params), vs: null });
  const season = $derived(params.get("season"));
  const SITS = [
    { key: "", label: "All plays" },
    { key: "trailing", label: "When trailing" },
    { key: "close", label: "Within a score" },
    { key: "leading", label: "When leading" },
  ];
  const sit = $derived(SITS.find((s) => s.key === params.get("sit")) ?? SITS[0]);
  const nfl = $derived(params.get("nfl") && Object.keys(TEAMS).some((k) => teamLabel(k) === params.get("nfl")) ? params.get("nfl")! : "");
  const ref = $derived<Ref>(oneOf(REFS, params.get("ref"), "mean"));
  const rank = $derived<RankBy>(params.get("rank") === "xppg" ? "xppg" : "ppg");
  const marks = $derived(oneOf(MARKS, params.get("marks"), "spotlight"));
  const guideKind = $derived(oneOf(GUIDES, params.get("guide"), "auto"));
  const labels = $derived(oneOf(LABELS, params.get("labels"), "smart"));
  const only = $derived(params.get("only") === "1" && pins.length > 0);

  let said = $state("");
  let link = $state("");
  let busy = $state(false);
  const set = (keys: Record<string, string | null>) => {
    said = link = "";
    setParams({ mode: "research", view: "scatter", ...keys });
  };
  const pinKeys = (ids: string[]) => Object.fromEntries(PLAYER_KEYS.map((k, i) => [k, ids[i] ?? null]));
  const pin = (ids: string[]) => set({ ...(position ? { position } : {}), ...pinKeys(ids), ...(ids.length ? {} : { only: null }) });
  const toggle = (id: string) => (pins.includes(id) ? pin(pins.filter((g) => g !== id)) : pins.length < MAX_PLAYERS && pin([...pins, id]));

  // ------------------------------------------------------------------------------------------ the numbers
  const remote = new Remote<Frame>();
  const path = $derived(position ? framePath({ league: scoring.key, position, stretch, season, situation: sit.key || null }) : null);
  // the last chart stays up while the next answer loads, except across positions: its players would be the wrong ones
  let loadedFor: string | null = null;
  $effect(() => {
    const group = `${position}|${sit.key}|${season}`;
    remote.load(path, onauth, loadedFor === group);
    loadedFor = group;
  });
  const frame = $derived(completeFrame(remote.data));
  let through = $state<number | null>(null);
  $effect(() => {
    if (remote.data?.window.through_week) through = remote.data.window.through_week;
  });
  // ---- the season: the app's own, or one of the two before it (what the server keeps); a link may name another
  let nowSeason = $state<number | null>(null);
  $effect(() => {
    if (remote.data?.league_season) nowSeason = remote.data.league_season;
  });
  const seasons = $derived.by(() => {
    if (!nowSeason) return [];
    const asked = Number(season);
    return [...new Set([nowSeason, nowSeason - 1, nowSeason - 2, ...(asked > 2000 && asked < nowSeason ? [asked] : [])])].sort((a, b) => b - a);
  });
  const pickSeason = (s: number) => set({ season: s === nowSeason ? null : String(s) });
  const past = $derived((nowSeason ?? 0) - 1);
  // an answer kept on screen from the scoring before says so by being dimmed (aria-busy below)
  const pool = $derived((frame?.players ?? []).filter((p) => p.position === position));
  const byId = $derived(new Map(pool.map((p) => [p.gsis_id, p])));
  // a name outlives an answer without the player (another position, a bye): his chip still says who
  const known: Record<string, string> = $state({});
  $effect(() => {
    for (const g of pins) if (byId.has(g)) known[g] = byId.get(g)!.player_name;
  });
  const axes = $derived(frame && position ? axesOf(frame, position) : new Map<string, never>());

  const span = $derived(frame ? (frame.window.basis === "games" ? (frame.window.n ?? 1) : frame.window.weeks ? frame.window.weeks[1] - frame.window.weeks[0] + 1 : 1) : 1);
  const auto = $derived(position ? autoMinimums(position, span, !!sit.key) : { games: 1, floors: [] });
  const askedGames = $derived(Math.floor(Number(params.get("min_games"))));
  const games = $derived(askedGames >= 1 ? Math.min(18, askedGames) : auto.games);
  const volumes = $derived(position ? volumesOf(position, pool) : []);
  const typed = $derived(parseFloors(params.get("mins")));
  const fits = (f: { key: string }) => volumes.some((v) => v.key === f.key);
  // typed minimums on counts this position does not have (WR targets, then QB) stay in the link for the way back;
  // when none of them applies here, this position's suggested one does
  const ownFloors = $derived(!!typed && (!typed.length || typed.some(fits)));
  const floors = $derived((ownFloors ? typed! : auto.floors).filter(fits));
  const main = $derived(volumes[0] ?? null);
  const manual = $derived([askedGames >= 1 ? "games" : "", ownFloors ? (main?.label ?? "volume") : ""].filter(Boolean));

  const base = $derived({ games, floors, nfl });
  const eligible = $derived(pool.filter((p) => excluded(p, base) === null));
  // the opening pair comes from the whole position, so a strict filter never changes what is being compared
  const usable = $derived(position ? presetsFor(position, axes, pool) : []);
  const presets = $derived(position && eligible.length ? presetsFor(position, axes, eligible) : usable);
  const pair = $derived.by((): [string, string] | null => {
    const [a, b] = [params.get("x") ?? "", params.get("y") ?? ""];
    if (axes.has(a) && axes.has(b) && a !== b) return [a, b];
    const d = usable[0] ?? { x: [...axes.keys()][0], y: [...axes.keys()][1] };
    return d.x && d.y ? [d.x, d.y] : null;
  });
  const x = $derived(pair ? axes.get(pair[0]) : undefined);
  const y = $derived(pair ? axes.get(pair[1]) : undefined);
  const replaced = $derived(!!frame && !!x && !!y && ((!!params.get("x") && params.get("x") !== x.key) || (!!params.get("y") && params.get("y") !== y.key)));
  const preset = $derived(presets.find((s) => s.x === pair?.[0] && s.y === pair?.[1]) ?? null);
  const missing = $derived(frame && position ? missingOf(frame, position, frame.season === frame.league_season) : []);
  const wanted = $derived(replaced ? missing.find((m) => (m.id === params.get("x") && m.id !== x?.key) || (m.id === params.get("y") && m.id !== y?.key)) : undefined);
  function axis(which: "x" | "y", key: string, more: Record<string, string | null> = {}) {
    if (!pair) return;
    // picking the other axis's stat swaps the two
    const [a, b] = which === "x" ? [key, key === pair[1] ? pair[0] : pair[1]] : [key === pair[0] ? pair[1] : pair[0], key];
    set({ x: a, y: b, ...more });
  }
  const pastAxis = (which: "x" | "y", key: string) => axis(which, key, { season: String(past) });

  const choice = $derived<Choice>({ x: pair?.[0] ?? "", y: pair?.[1] ?? "", ...base, ref, rank });
  const field = $derived(fieldOf(pool, choice));
  const cohortOk = $derived({ top10: !!cohortOf(eligible, 10, rank), top12: !!cohortOf(eligible, 12, rank) });
  const REF_NAMES: Record<Ref, string> = { mean: "Mean", median: "Median", top10: "Top 10", top12: "Top 12", off: "Off" };
  const refs = $derived(REFS.filter((r) => (r !== "top10" && r !== "top12") || cohortOk[r] || r === ref));
  const equal = $derived(pair ? equalPair(...pair) : null);
  const line = $derived(guideKind === "trend" ? field.fit : guideKind === "auto" && equal ? ("equal" as const) : null);

  // ------------------------------------------------------------------------------------------ whose players (this screen only)
  const owned = $derived(pool.some((p) => "rostered_by_roster_id" in p));
  const scope = $derived(owned ? oneOf(SCOPES, params.get("who"), "all") : "all");
  const mineIds = $derived(new Set(owned && team !== null ? pool.filter((p) => p.rostered_by_roster_id === team).map((p) => p.gsis_id) : []));
  const marked = $derived(params.get("own") === "1" ? mineIds : new Set<string>());
  const inScope = (p: StatsRow) =>
    scope === "all" || (scope === "mine" ? mineIds.has(p.gsis_id) : scope === "fa" ? p.rostered_by_roster_id === null : p.rostered_by_roster_id !== null && !mineIds.has(p.gsis_id));
  const visible = (scoped: boolean) => new Set(field.points.filter((q) => pins.includes(q.p.gsis_id) || (!only && (!scoped || inScope(q.p)))).map((q) => q.p.gsis_id));
  const shown = $derived(visible(true));

  // ------------------------------------------------------------------------------------------ the picture
  let width = $state(0);
  const height = $derived(width < 620 ? Math.round(Math.max(330, Math.min(460, width * 1.05))) : Math.round(Math.min(620, width * 0.56)));
  let bad = $state(new Set<string>());
  const names = $derived.by(() => {
    const ps = field.points.map((q) => q.p);
    const short = columnLabels(ps.map((p) => p.player_name));
    return new Map(ps.map((p, i) => [p.gsis_id, short[i]]));
  });
  const input = $derived.by((): Omit<SceneInput, "width" | "height"> | null =>
    x && y
      ? {
          points: field.points, shown, pins, mine: marked, thin: (q: Point) => isThin(q.p, x, y), x, y, guide: field.guide, line, marks, labels, names, bad, corners: preset?.corners ?? null,
          teams: new Map(pool.map((p) => [p.gsis_id, teamLabel(p.team) ?? "FA"])),
          size: (q: Point) => (main ? (volume(q.p, main.key) ?? 0) : 0),
        }
      : null,
  ); // prettier-ignore
  const scene = $derived(input && width > 100 ? sceneOf({ ...input, width, height }) : null);

  let hover = $state<string | null>(null);
  let chosen = $state<string | null>(null);
  let under = $state<string[]>([]); // a tap on several marks: which one?
  const choosing = $derived(under.filter((g) => shown.has(g)));
  const activeId = $derived([hover, chosen].find((g) => g && shown.has(g)) ?? null);
  const active = $derived(byId.get(activeId ?? "") ?? null);
  function picked(ids: string[]) {
    under = ids.length > 1 ? ids : [];
    chosen = ids.length === 1 ? ids[0] : null;
    hover = null;
  }

  // ------------------------------------------------------------------------------------------ the words
  const lastN = $derived(frame?.window.basis === "games" ? (frame.window.through_week ?? null) : null);
  const inPlay = $derived(!frame ? null : lastN ? (frame.season === frame.league_season && frame.week === lastN ? lastN : null) : weekInPlay(frame));
  const now = $derived(windowWords(frame) + (lastN ? `, through week ${lastN}` : ""));
  const lower = (s: string) => (/^[A-Z]{2}/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1)); // "EPA" stays
  const title = $derived(x && y ? `${axisName(y)} vs. ${lower(axisName(x))}` : "");
  const context = $derived([frame?.season, scoring.file, now, sit.key ? sit.label.toLowerCase() : "", inPlay ? `week ${inPlay} may be incomplete` : ""].filter(Boolean).join(" · "));
  const filters = $derived([`${games}+ game${games === 1 ? "" : "s"}`, ...floors.map((f) => `${f.n}+ ${volumeLabel(f.key)}`), nfl].filter(Boolean).join(" · "));
  const guideLine = $derived.by(() => {
    const out: string[] = [];
    if (field.guide && x && y) out.push(`${guideWords(choice, field.guide)}: X ${show(field.guide.x, x)}, Y ${show(field.guide.y, y)}`);
    if (line === "equal") out.push(`Dashed diagonal: ${equal}`);
    else if (line) out.push(`Linear fit: R² ${line.r2.toFixed(2)}, ${line.n} players, unweighted`);
    return out.join("  ·  ");
  });
  const thinCount = $derived(x && y ? field.points.filter((q) => isThin(q.p, x, y)).length : 0);
  const warning = $derived(x && y && frame ? coverageWarning(x, y, frame.window.weeks?.[1] ?? null) : null);
  const gap = (p: StatsRow) => {
    const [a, b] = [measure(p, ACTUAL), measure(p, EXPECTED)];
    return a === null || b === null ? null : a - b;
  };
  const whyOff = (p: StatsRow): string | null =>
    excluded(p, base) ?? (x && measure(p, x.key) === null ? `no number for ${x.label.toLowerCase()}` : y && measure(p, y.key) === null ? `no number for ${y.label.toLowerCase()}` : null);

  // ------------------------------------------------------------------------------------------ find a player, the table
  let query = $state(route.current.params.get("q") ?? "");
  const hits = $derived.by(() => {
    const q = norm(query);
    return q ? pool.filter((p) => norm(`${p.player_name} ${teamLabel(p.team) ?? ""}`).includes(q)).slice(0, 8) : [];
  });
  function find(p: StatsRow) {
    query = "";
    chosen = p.gsis_id;
    under = [];
    if (params.get("q")) set({ q: null });
    if (!pins.includes(p.gsis_id)) toggle(p.gsis_id);
  }
  let sort = $state<"name" | "x" | "y">("y");
  let tableQuery = $state("");
  const table = $derived.by(() => {
    const q = norm(tableQuery);
    return field.points
      .filter((s) => shown.has(s.p.gsis_id) && (!q || norm(`${s.p.player_name} ${teamLabel(s.p.team) ?? ""}`).includes(q)))
      .sort((a, b) => (sort === "name" ? 0 : b[sort] - a[sort]) || a.p.player_name.localeCompare(b.p.player_name));
  });

  // ------------------------------------------------------------------------------------------ minimums
  const setFloor = (key: string, n: number) => set({ mins: floorsParam([...floors.filter((f) => f.key !== key), ...(typed ?? []).filter((f) => f.key !== key && !fits(f)), { key, n: Math.max(0, Math.min(2000, Math.floor(n) || 0)) }]) });
  const wide = new MediaQuery("min-width: 1024px");
  let filtersOpen = $state(false);
  let panel = $state<HTMLDialogElement>();
  const sheet = (el: HTMLDialogElement) => {
    el.showModal();
    return () => el.open && el.close();
  };
  const reset = () => set(Object.fromEntries(["min_games", "mins", "nfl", "sit", "who", "own", "ref", "rank", "marks", "guide", "labels", "only"].map((k) => [k, null])));

  // ------------------------------------------------------------------------------------------ the files and the link
  // a file or a link never shows whose players they are: the scope and the roster marks stay on this screen
  const open = $derived(visible(false));
  const fileName = $derived(`scatter-${position?.toLowerCase()}-${pair?.join("-vs-").replaceAll("_", "-")}`);
  async function savePng() {
    if (!input || !x || !y) return;
    busy = true;
    said = "";
    try {
      const { PLOT, scatterPng } = await import("../../lib/scatterPng");
      const drawn = sceneOf({ ...input, shown: open, mine: new Set(), bad: new Set(), width: PLOT.w, height: PLOT.h });
      if (!drawn) return;
      await scatterPng({
        scene: drawn, title, context, xLabel: axisName(x), yLabel: axisName(y), lines: guideLine, sources: sourcesOf(x, y),
        who: [position, filters, `${field.points.length} players plotted`, field.missing ? `${field.missing} without both numbers` : "", only ? "highlighted players only; lines use everyone" : "", thinCount ? "hollow: small sample" : ""].filter(Boolean).join(" · "),
        sizeWord: main?.label ?? "", filename: `${fileName}.png`,
      }); // prettier-ignore
      said = "Chart saved.";
    } catch {
      said = "The chart could not be saved. Try again.";
    } finally {
      busy = false;
    }
  }
  async function saveCsv() {
    if (!frame || !x || !y || !position) return;
    const { save } = await import("../../lib/comparePng");
    const text = scatterCsv({ pool, field, choice, x, y, volumes, pins, shown: open, season: frame.season, scoring: scoring.file, window: `${now}${inPlay ? ` (week ${inPlay} may be incomplete)` : ""}`, situation: sit.label, position, guide: guideLine });
    save(new Blob([text], { type: "text/csv;charset=utf-8" }), `${fileName}.csv`);
  }
  /** Public scoring only, every choice written out, fixed weeks where the window has them. */
  async function copyLink() {
    if (!frame || !pair || !position) return;
    const w = frame.window;
    const keys: Record<string, string | null> = {
      mode: "research", view: "scatter", league: scoring.key, position, x: pair[0], y: pair[1], window: w.basis === "weeks" ? "weeks" : stretch.win,
      weeks: w.basis === "weeks" && w.weeks ? w.weeks.join("-") : null, season: String(frame.season), sit: sit.key || null, nfl: nfl || null,
      min_games: String(games), mins: floorsParam(floors), ref, rank, marks, guide: guideKind, labels, only: only ? "1" : null, ...pinKeys(pins),
    }; // prettier-ignore
    const u = new URL("/compare", location.origin);
    for (const [k, v] of Object.entries(keys)) if (v) u.searchParams.set(k, v);
    try {
      await navigator.clipboard.writeText(u.toString());
      link = "";
      said = lastN ? "Link copied. Anyone can open it. It always shows each player's latest games." : "Link copied. Anyone can open it.";
    } catch {
      link = u.toString();
      said = "Copy this link:";
    }
  }
  const pinVars = [...PIN_LIGHT.map((c, i) => `--pin-l${i}:${c}`), ...PIN_DARK.map((c, i) => `--pin-d${i}:${c}`)].join(";");
</script>

{#snippet shape(i: number)}<svg width="16" height="16" class="shrink-0" aria-hidden="true"><path d={shapePath(i, 8, 8, 5.5)} style="fill:var(--pin-{i})" /></svg>{/snippet}

{#snippet pick(label: string, value: string, items: { key: string; label: string }[], onpick: (v: string) => void, testid: string)}
  <label class="block min-w-0 text-sm font-semibold text-ink-2"
    >{label}
    <select class="ll-input mt-1 min-h-11 w-full" {value} onchange={(e) => onpick(e.currentTarget.value)} data-testid={testid}>
      {#each items as it (it.key)}<option value={it.key}>{it.label}</option>{/each}
    </select></label
  >
{/snippet}

{#snippet filterBody()}
  <div class="space-y-5">
    <fieldset class="grid grid-cols-2 gap-3 sm:grid-cols-3">
      <legend class="ll-label mb-2">Who counts</legend>
      <label class="block text-sm font-semibold text-ink-2"
        >Minimum games
        <input class="ll-input mt-1 min-h-11 w-full" type="number" inputmode="numeric" min="1" max="18" value={games} onchange={(e) => { set({ min_games: String(Math.max(1, Math.min(18, Math.floor(Number(e.currentTarget.value)) || 1))) }); e.currentTarget.value = String(games); }} data-testid="scatter-min-games" /></label
      >
      {#each volumes as v (v.key)}
        <label class="block text-sm font-semibold text-ink-2" title={v.note}
          >Minimum {v.label}
          <input class="ll-input mt-1 min-h-11 w-full" type="number" inputmode="numeric" min="0" max="2000" value={floors.find((f) => f.key === v.key)?.n ?? 0} onchange={(e) => { setFloor(v.key, Number(e.currentTarget.value)); e.currentTarget.value = String(floors.find((f) => f.key === v.key)?.n ?? 0); }} data-testid={`scatter-min-${v.key}`} />
          {#if v.note}<span class="mt-0.5 block text-xs font-normal text-ink-3">{v.note}</span>{/if}</label
        >
      {/each}
      {@render pick("NFL team", nfl, [{ key: "", label: "Every team" }, ...Object.keys(TEAMS).map((k) => teamLabel(k)!).sort().map((t) => ({ key: t, label: t }))], (v) => set({ nfl: v || null }), "scatter-nfl")}
      {@render pick("Game situation", sit.key, SITS, (v) => set({ sit: v || null }), "scatter-sit")}
    </fieldset>
    <p class="text-sm text-ink-2" data-testid="scatter-auto">
      {#if manual.length}Your {manual.join(" and ")} minimum{manual.length > 1 ? "s stay" : " stays"} when the weeks change.{manual.length > 1 ? "" : " The other one follows them."}
        <button type="button" class="ll-link font-semibold" onclick={() => set({ min_games: null, mins: null })} data-testid="scatter-auto-reset">Use the suggested ones</button>{:else}Suggested for {lower(now)}. They follow the weeks until you change one.{/if}
    </p>
    {#if owned}
      <fieldset class="grid grid-cols-2 items-end gap-3 sm:grid-cols-3" data-testid="scatter-roster">
        <legend class="ll-label mb-2">Your league, on this screen only</legend>
        {@render pick("Show", scope, [{ key: "all", label: "Everyone" }, ...(team !== null ? [{ key: "mine", label: "Only my roster" }] : []), { key: "fa", label: "Free agents" }, { key: "others", label: "Other teams" }], (v) => set({ who: v === "all" ? null : v }), "scatter-who")}
        {#if team !== null}
          <label class="flex min-h-11 items-center gap-2 text-sm font-semibold"><input type="checkbox" class="size-5 accent-accent" checked={params.get("own") === "1"} onchange={(e) => set({ own: e.currentTarget.checked ? "1" : null })} data-testid="scatter-own" />Highlight my roster</label>
        {/if}
      </fieldset>
      <p class="text-sm text-ink-2">Saved charts, CSV files and links leave your roster out. The lines and scales always use everyone who counts.</p>
    {/if}
    <fieldset class="grid grid-cols-2 gap-3 sm:grid-cols-3">
      <legend class="ll-label mb-2">Style</legend>
      {@render pick("Scoring", scoring.key, scoring.choices, (v) => set({ sc: v === league ? null : v }), "scatter-scoring")}
      {@render pick("Players as", marks, [{ key: "spotlight", label: "Dots, a few photos" }, { key: "faces", label: "Photos" }, { key: "bubbles", label: `Circles by ${main?.label ?? "volume"}` }, { key: "teams", label: "NFL teams" }], (v) => set({ marks: v === "spotlight" ? null : v }), "scatter-marks")}
      {@render pick("Line", guideKind, [{ key: "auto", label: equal ? equal.charAt(0).toUpperCase() + equal.slice(1) : "None (automatic)" }, { key: "trend", label: "Linear fit" }, { key: "off", label: "Off" }], (v) => set({ guide: v === "auto" ? null : v }), "scatter-guide")}
      {@render pick("Names", labels, [{ key: "smart", label: "Where they fit" }, { key: "pinned", label: "Highlighted only" }, { key: "off", label: "Off" }], (v) => set({ labels: v === "smart" ? null : v }), "scatter-labels")}
      {@render pick("Top 10 / 12 ranked by", rank, [{ key: "ppg", label: "Points per game" }, { key: "xppg", label: "Expected points per game" }], (v) => set({ rank: v === "ppg" ? null : v }), "scatter-rank")}
    </fieldset>
    <button type="button" class="ll-control text-sm" onclick={reset} data-testid="scatter-reset">Reset filters and style</button>
  </div>
{/snippet}

<main class="ll-scatter space-y-4" style={pinVars} data-testid="compare-scatter">
  <!-- a phone starts at the chart: the tab above already names the screen -->
  <div class="sr-only sm:not-sr-only sm:pb-3">
    <ScreenHead eyebrow="Research / Compare" title="Scatterplot">
      {#snippet answer()}Every player at a position on two stats. Highlight up to four.{/snippet}
    </ScreenHead>
  </div>

  <div class="space-y-3">
    <div class="ll-touch flex flex-wrap items-center gap-2">
      <Chips label="Position" testid="scatter-position" current={position ?? ""} onpick={(p) => set({ position: p })} items={SCATTER_POSITIONS.map((p) => ({ key: p, label: p }))} />
      {#if position}
        <button type="button" class="ll-control min-w-0 flex-1 text-sm sm:flex-none" aria-expanded={filtersOpen} onclick={() => (filtersOpen = !filtersOpen)} data-testid="scatter-filters">Filters<span class="hidden sm:inline"> and style</span></button>
      {/if}
    </div>
    {#if through && position}
      <div class="flex flex-col gap-1 sm:flex-row sm:gap-2">
      {#if seasons.length}
        <label class="shrink-0"><span class="sr-only">Season</span>
          <select class="ll-input min-h-11 w-full sm:h-full sm:w-auto" value={frame?.season ?? Number(season ?? nowSeason)} onchange={(e) => pickSeason(Number(e.currentTarget.value))} data-testid="scatter-season">
            {#each seasons as s (s)}<option value={s}>{s}</option>{/each}
          </select></label>
      {/if}
      <div class="ll-weeks min-w-0 flex-1 rounded-md border border-line bg-surface px-3"><WeekSlider first={1} last={through} {stretch} compare={false} collapse="always" onchange={(k) => set({ ...k, vs: params.get("vs") })} testid="scatter-weeks" /></div>
      </div>
    {/if}
  </div>

  {#if position && filtersOpen && wide.current}
    <Card testid="scatter-filter-panel">{@render filterBody()}</Card>
  {:else if position && filtersOpen}
    <dialog bind:this={panel} {@attach sheet} class="ll-sheet bg-surface text-ink" aria-label="Filters and style" onclose={() => (filtersOpen = false)} onclick={(e) => e.target === e.currentTarget && panel?.close()} data-testid="scatter-filter-panel">
      <div class="flex items-center justify-between border-b border-line p-3">
        <h2 class="text-lg font-bold">Filters and style</h2>
        <button type="button" class="ll-control primary text-sm" onclick={() => panel?.close()} data-testid="scatter-filters-done">Show {field.points.length} players</button>
      </div>
      <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4">{@render filterBody()}</div>
    </dialog>
  {/if}

  {#if !position}
    <p class="ll-empty" data-testid="scatter-position-ask"><strong class="text-ink">Pick one position above.</strong> A scatterplot compares players with others at the same position. Your weeks and filters stay.</p>
  {:else if remote.failure}
    <ErrorCard failure={remote.failure} onretry={() => remote.retry()} />
  {:else if remote.data && !frame}
    <p class="ll-error" data-testid="scatter-incomplete">Part of this list is missing, so the averages would be wrong. Pick other weeks.</p>
  {:else if !frame}
    <div class="ll-skel h-96" aria-label="Loading" data-testid="loading"></div>
  {:else if !pair || !x || !y}
    <p class="ll-empty" data-testid="scatter-no-axes">There are not two stats to plot here. Pick other weeks{sit.key ? " or all plays" : ""}.</p>
  {:else}
    <Card testid="scatter-card">
      <div class="space-y-3">
        <div class="grid grid-cols-2 items-end gap-x-3 gap-y-2 wide:grid-cols-4">
          {@render pick("Preset", preset?.id ?? "", [...(preset ? [] : [{ key: "", label: "Custom pair" }]), ...presets.map((s) => ({ key: s.id, label: s.label }))], (v) => { const s = presets.find((q) => q.id === v); if (s) set({ x: s.x, y: s.y }); }, "scatter-preset")}
          {@render pick("Reference lines", ref, refs.map((r) => ({ key: r, label: REF_NAMES[r] })), (v) => set({ ref: v === "mean" ? null : v }), "scatter-ref")}
          <div class="col-span-2 grid grid-cols-[minmax(0,1fr)_2.75rem_minmax(0,1fr)] items-end gap-1.5">
            <AxisPicker axis="X" value={x.key} {axes} {missing} {past} onpick={(k) => axis("x", k)} onpast={(k) => pastAxis("x", k)} />
            <button type="button" class="ll-control h-11 px-0 text-lg" aria-label="Swap the two axes" title="Swap the two axes" onclick={() => set({ x: pair[1], y: pair[0] })} data-testid="scatter-swap">⇄</button>
            <AxisPicker axis="Y" value={y.key} {axes} {missing} {past} onpick={(k) => axis("y", k)} onpast={(k) => pastAxis("y", k)} />
          </div>
        </div>
        {#if replaced}<p class="ll-warning text-sm" role="status" data-testid="scatter-replaced">The pair you had has no numbers for {position} in these weeks. Showing {lower(title)} instead.{#if wanted?.later}<button type="button" class="ll-link ml-1 font-semibold" onclick={() => pickSeason(past)} data-testid="scatter-see-past">{wanted.label}: see {past}</button>{:else if wanted}{` ${wanted.reason}`}{/if}</p>{/if}

        <div class="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 border-t border-line pt-3">
          <div class="min-w-0">
            <h2 class="sr-only text-xl font-bold sm:not-sr-only" data-testid="scatter-title">{title}</h2>
            <p class="text-sm text-ink-2" data-testid="scatter-context">{context}</p>
            <p class="text-sm text-ink-3" data-testid="scatter-who-counts">{position} · {filters} · {field.points.length} plotted of {pool.length}{field.missing ? ` · ${field.missing} without both numbers` : ""}</p>
          </div>
        </div>

        <p class="text-xs font-semibold" aria-hidden="true">↑ {axisName(y)}</p>
        <div class="-mt-2 min-w-0 {remote.loading ? 'opacity-50' : ''}" aria-busy={remote.loading} bind:clientWidth={width} data-testid="scatter-plot">
          {#if only && field.points.length && !open.size}
            <div class="ll-empty text-center" data-testid="scatter-none-shown">
              <p class="font-semibold text-ink">None of your highlighted players is plotted here</p>
              <button type="button" class="ll-link mt-1 font-semibold" onclick={() => set({ only: null })}>Show everyone</button>
            </div>
          {:else if scene}
            <ScatterChart {scene} {width} {height} xLabel={axisName(x)} yLabel={axisName(y)} active={activeId} sizeWord={main?.label ?? ""} label={`${title}. ${context}. ${position}, ${filters}, ${field.points.length} players. Every value is in the table below.`} onhover={(g) => (hover = g)} onpick={picked} onbad={(u) => (bad = new Set([...bad, u]))} />
          {:else if !field.points.length}
            <div class="ll-empty text-center" data-testid="scatter-empty">
              <p class="font-semibold text-ink">No one meets these filters</p>
              <button type="button" class="ll-link mt-1 font-semibold" onclick={reset}>Reset filters and style</button>
            </div>
          {/if}
        </div>

        <!-- the player under the pointer, or the last one tapped: his numbers, then what to do with him -->
        <div class="min-h-24 rounded-md border border-line bg-page p-3" data-testid="scatter-detail">
          {#if choosing.length > 1}
            <p class="text-sm font-semibold">Several players here. Which one?</p>
            <div class="mt-2 flex flex-wrap gap-2" data-testid="scatter-chooser">
              {#each choosing as g (g)}<button type="button" class="ll-control text-sm" onclick={() => picked([g])}>{byId.get(g)?.player_name}</button>{/each}
            </div>
          {:else if active}
            <div class="flex flex-wrap items-center gap-x-6 gap-y-3">
              <div class="flex min-w-0 items-center gap-3">
                <Headshot url={active.headshot_url} name={active.player_name} team={active.team} size={44} />
                <div class="min-w-0"><p class="font-bold" data-testid="scatter-detail-name">{active.player_name}</p><p class="text-sm text-ink-3">{teamLabel(active.team) ?? "FA"} · {active.games} game{active.games === 1 ? "" : "s"}{main ? ` · ${volume(active, main.key) ?? "—"} ${main.label}` : ""}</p></div>
              </div>
              <dl class="flex flex-wrap gap-x-6 gap-y-2 text-sm">
                {#each [x, y] as c (c.key)}
                  {@const s = sampleOf(active, c)}
                  <div><dt class="text-ink-3">{c.label}</dt><dd class="tabnum font-bold">{show(measure(active, c.key), c)}{#if s}<span class="font-normal {s.thin ? 'text-warn' : 'text-ink-3'}">{` on ${s.words}${s.thin ? ", a small sample" : ""}`}</span>{/if}</dd></div>
                {/each}
                {#if gap(active) !== null}<div data-testid="scatter-gap"><dt class="text-ink-3">Points per game over expected</dt><dd class="tabnum font-bold">{show(gap(active), axes.get(ACTUAL), true)}</dd></div>{/if}
              </dl>
              <div class="flex flex-wrap gap-2 sm:ml-auto">
                <button type="button" class="ll-control text-sm" disabled={!pins.includes(active.gsis_id) && pins.length >= MAX_PLAYERS} onclick={() => toggle(active.gsis_id)} data-testid="scatter-pin">{pins.includes(active.gsis_id) ? "Remove highlight" : pins.length >= MAX_PLAYERS ? "Four highlighted" : "Highlight"}</button>
                <a class="ll-control text-sm" href={withContext(`/player/${active.gsis_id}`, { league, team })} data-testid="scatter-open">Player card and film</a>
              </div>
            </div>
          {:else}<p class="text-sm text-ink-2">Tap or point at a player for the numbers, or search by name below.</p>{/if}
        </div>

        {#if guideLine}<p class="text-sm" data-testid="scatter-guide-words">{guideLine}</p>{/if}
        <div class="flex flex-wrap gap-2">
          <button type="button" class="ll-control primary px-3 text-sm" disabled={!open.size || busy || remote.loading} onclick={savePng} data-testid="scatter-png">{busy ? "Saving…" : "Save chart"}</button>
          <button type="button" class="ll-control px-3 text-sm" disabled={!pool.length || remote.loading} onclick={saveCsv} data-testid="scatter-csv">CSV</button>
          <button type="button" class="ll-control px-3 text-sm" disabled={!isRef(scoring.key) || remote.loading} onclick={copyLink} title={isRef(scoring.key) ? undefined : "Pick a public scoring first: a link never shares your league"} data-testid="scatter-copy">Copy link</button>
        </div>
        {#if said}<p class="text-sm font-semibold" role="status" data-testid="scatter-said">{said}</p>{/if}
        {#if link}<input class="ll-input w-full text-sm" readonly value={link} aria-label="Link to this chart" onfocus={(e) => e.currentTarget.select()} />{/if}

        <div class="space-y-2">
          <div class="flex flex-wrap items-center gap-2">
            <label class="sr-only" for="ll-scatter-find">Find a player to highlight</label>
            <input id="ll-scatter-find" class="ll-input min-h-11 min-w-0 flex-1 basis-56" type="search" autocomplete="off" placeholder="Find a player to highlight" bind:value={query} data-testid="scatter-find" />
            {#if pins.length}
              <label class="flex min-h-11 items-center gap-2 text-sm font-semibold"><input type="checkbox" class="size-5 accent-accent" checked={only} onchange={(e) => set({ only: e.currentTarget.checked ? "1" : null })} data-testid="scatter-only" />Highlighted only</label>
              <button type="button" class="ll-control text-sm" onclick={() => pin([])} data-testid="scatter-clear">Clear</button>
            {/if}
          </div>
          {#if hits.length}
            <ul class="grid gap-1.5 sm:grid-cols-2" data-testid="scatter-hits">
              {#each hits as h (h.gsis_id)}
                {@const off = whyOff(h)}
                <li>
                  <button type="button" class="min-h-11 w-full rounded-md border border-line-strong bg-page px-3 py-2 text-left text-sm hover:border-accent disabled:text-ink-3" disabled={pins.length >= MAX_PLAYERS && !pins.includes(h.gsis_id)} onclick={() => find(h)}
                    ><span class="font-semibold">{h.player_name}</span> <span class="text-ink-3">{teamLabel(h.team) ?? "FA"}</span>{#if off}<span class="block text-warn">Not plotted: {off}</span>{/if}</button
                  >
                </li>
              {/each}
            </ul>
            {#if pins.length >= MAX_PLAYERS}<p class="text-sm text-ink-2">Remove a highlighted player to add another.</p>{/if}
          {:else if norm(query)}<p class="text-sm text-ink-2" data-testid="scatter-no-hit">No {position} by that name played in these weeks.</p>{/if}
          {#if pins.length}
            <ul class="flex flex-wrap gap-2" data-testid="scatter-pins">
              {#each pins as g, i (g)}
                {@const p = byId.get(g)}
                {@const off = p ? whyOff(p) : `no ${position} game in these weeks`}
                <li class="inline-flex min-h-11 max-w-full items-center gap-2 rounded-lg border border-line-strong pl-3 text-sm" data-testid="scatter-chip" data-gsis={g}>
                  {@render shape(i)}
                  <button type="button" class="min-h-11 min-w-0 text-left font-semibold" disabled={!!off} onclick={() => picked([g])}>{p?.player_name ?? known[g] ?? "Highlighted player"}{#if off}<span class="block text-xs font-normal text-warn">Not plotted: {off}</span>{/if}</button>
                  <button type="button" class="grid h-11 w-11 shrink-0 place-items-center text-ink-3 hover:text-ink" aria-label={`Remove ${p?.player_name ?? known[g] ?? "this player"}`} onclick={() => pin(pins.filter((q) => q !== g))}>×</button>
                </li>
              {/each}
            </ul>
          {/if}
        </div>

        <div class="space-y-1 text-sm text-ink-2" data-testid="scatter-notes">
          {#if inPlay}<p>Week {inPlay} is this week: some teams may not have finished playing.</p>{/if}
          {#if warning}<p data-testid="scatter-coverage">{warning}</p>{/if}
          {#if thinCount}<p data-testid="scatter-thin">A hollow mark is a small sample ({thinCount} player{thinCount === 1 ? "" : "s"}): that rate moves a lot.</p>{/if}
          {#if !field.guide && ref !== "off" && field.points.length}<p data-testid="scatter-no-ref">Too few ranked players for {REF_NAMES[ref]} here, so there are no reference lines.</p>{/if}
          {#if guideKind === "trend" && !field.fit}<p data-testid="scatter-no-fit">A linear fit needs five players whose numbers differ.</p>{/if}
          {#if owned && scope !== "all"}<p>Showing {shown.size} of {field.points.length}. The lines and scales use everyone who counts.</p>{/if}
          {#if !isRef(scoring.key)}<p data-testid="scatter-private">To copy a link, pick Full PPR, Half PPR or Standard scoring in Filters: a link never shares your league.</p>{/if}
        </div>
        <details class="border-t border-line text-sm" data-testid="scatter-about">
          <summary class="flex min-h-11 items-center gap-2 font-semibold"><span class="chev" aria-hidden="true">›</span>About these numbers</summary>
          <div class="space-y-2 pb-2 text-ink-2">
            {#each [x, y] as c (c.key)}<p><strong class="text-ink">{c.label}.</strong> {c.definition} Source: {c.source}{c.coverage ? ` (${c.coverage})` : ""}.</p>{/each}
            {#if field.guide?.cohort}<p data-testid="scatter-cohort"><strong class="text-ink">Reference group.</strong> {cohortWords(choice, field.guide, axes.get(rank === "ppg" ? ACTUAL : EXPECTED))}</p>{/if}
            {#if equal && pair.includes(EXPECTED)}<p>Expected points value the chances a player got, at the average return. They look back and do not forecast.</p>{/if}
          </div>
        </details>
      </div>
    </Card>

    {#if field.points.length}
      <Card testid="scatter-table-card" pad={false}>
        <div class="flex flex-wrap items-end justify-between gap-3 px-inset pt-inset">
          <h2 class="text-xl font-bold">Every player on the chart</h2>
          <input class="ll-input min-h-11 w-full sm:w-64" type="search" autocomplete="off" placeholder="Filter by name or team" aria-label="Filter this table by name or team" bind:value={tableQuery} data-testid="scatter-table-find" />
        </div>
        <!-- svelte-ignore a11y_no_noninteractive_tabindex (a keyboard scrolls the table) -->
        <div class="mt-3 max-h-96 overflow-auto pb-2" role="region" aria-label="Every player on the chart" tabindex="0">
          <table class="tabnum w-full text-sm" data-testid="scatter-table">
            <thead>
              <tr>
                {#each [["name", "Player"], ["x", axisName(x)], ["y", axisName(y)]] as [k, name] (k)}
                  <th scope="col" class="sticky top-0 z-10 bg-surface px-2 align-bottom {k === 'name' ? 'pl-inset text-left' : 'text-right'}" aria-sort={sort === k ? (k === "name" ? "ascending" : "descending") : undefined}
                    ><button type="button" class="min-h-11 font-semibold {k === 'name' ? 'text-left' : 'text-right'} {sort === k ? 'text-accent' : 'text-ink-3'}" onclick={() => (sort = k as typeof sort)}>{name}</button></th
                  >
                {/each}
                <th scope="col" class="sticky top-0 z-10 bg-surface pr-inset"><span class="sr-only">Highlight</span></th>
              </tr>
            </thead>
            <tbody>
              {#each table as s (s.p.gsis_id)}
                {@const on = pins.indexOf(s.p.gsis_id)}
                <tr class="border-t border-line" data-testid="scatter-row" data-gsis={s.p.gsis_id}>
                  <th scope="row" class="min-w-32 py-1 pr-2 pl-inset text-left font-normal"
                    ><a class="ll-name font-semibold" href={withContext(`/player/${s.p.gsis_id}`, { league, team })}>{s.p.player_name}</a><span class="block text-xs text-ink-3">{teamLabel(s.p.team) ?? "FA"} · {s.p.games} G{main ? ` · ${volume(s.p, main.key) ?? "—"} ${main.label}` : ""}</span></th
                  >
                  <td class="px-2 text-right">{show(s.x, x)}</td>
                  <td class="px-2 text-right">{show(s.y, y)}</td>
                  <td class="pr-inset text-right"
                    ><button type="button" class="inline-grid size-11 place-items-center rounded-md border border-line-strong hover:border-accent disabled:opacity-40" aria-pressed={on >= 0} disabled={on < 0 && pins.length >= MAX_PLAYERS} aria-label={`Highlight ${s.p.player_name}`} onclick={() => toggle(s.p.gsis_id)}>{#if on >= 0}{@render shape(on)}{:else}<span aria-hidden="true">+</span>{/if}</button></td
                  >
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      </Card>
    {/if}
  {/if}
</main>

<style>
  .ll-scatter {
    --pin-0: var(--pin-l0);
    --pin-1: var(--pin-l1);
    --pin-2: var(--pin-l2);
    --pin-3: var(--pin-l3);
  }
  @media (prefers-color-scheme: dark) {
    .ll-scatter {
      --pin-0: var(--pin-d0);
      --pin-1: var(--pin-d1);
      --pin-2: var(--pin-d2);
      --pin-3: var(--pin-d3);
    }
  }
  /* UX-1: the new design is always dark */
  :global(:root[data-ui="next"]) .ll-scatter {
    --pin-0: var(--pin-d0);
    --pin-1: var(--pin-d1);
    --pin-2: var(--pin-d2);
    --pin-3: var(--pin-d3);
  }
  .ll-touch :global([data-testid^="scatter-position-"]) {
    min-height: 2.75rem;
    min-width: 2.75rem;
  }
  /* closed, the weeks are one 44 px line */
  .ll-weeks :global(.ll-stoggle) {
    min-height: 2.75rem;
  }
  .ll-weeks :global(.ll-sbody:not(.ll-open)) {
    margin: 0;
  }
  /* a filter or a list of stats: from the bottom on a phone, a centred box from 640 px */
  :global(.ll-sheet) {
    display: flex;
    flex-direction: column;
    position: fixed;
    inset: auto 0 0 0;
    margin: 0;
    padding: 0;
    width: 100%;
    max-width: none;
    height: min(85dvh, 44rem);
    max-height: none;
    border: 1px solid var(--ll-line);
    border-radius: 0.75rem 0.75rem 0 0;
  }
  :global(.ll-sheet::backdrop) {
    background: rgb(0 0 0 / 55%);
  }
  @media (min-width: 40rem) {
    :global(.ll-sheet) {
      inset: 0;
      margin: auto;
      width: 36rem;
      border-radius: 0.75rem;
    }
  }
</style>
