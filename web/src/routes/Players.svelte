<script lang="ts">
  // Players · Stats (Wave I-I, II-3; the fifth review § 4): every skill player's numbers over the window you pick, in
  // one sortable table with position presets (WR / TE, RB, QB — Receivers is the WR / TE preset now), whose players
  // (everyone / yours / free agents / other teams), NFL team, search, the window (season / last 3 or 5 games played /
  // last 3 or 5 calendar weeks / a week range), totals or per game, minimum games, a column picker fed by the API's
  // column catalogue (definitions, denominators, status: a column the app does not have is offered disabled, with the
  // reason), a sticky player column and header, saved views on this browser, and 2–4 players side by side.
  // GET /api/players?window=… (one call per position group and window; the rest runs on the phone: instant).
  // Unknown is — with the reason on hover, never 0. Sorting runs over the full filtered set before "Show more".
  // ---- IM-2 (Wave I-M): two views one tap apart — "Key stats" (the preset's columns) and "Full table" (every column
  // for the position that we have, under group headers; components/stats/) — group toggles, every player ("Showing 50
  // of 291 — Show all"), Download CSV (GET /api/players.csv, or built here when the API has no such route).
  import { isRef, refScoringLabel } from "../lib/refleague"; // ---- IN-2
  import { statsCsvPath, statsPath, type StatsColumn, type StatsFrame, type StatsRow } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { ownerWord } from "../lib/research";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { fmt, TEAMS, teamLabel } from "../lib/theme";
  import { APP_NAME } from "../lib/brand";
  import { fromStats } from "../lib/scatter";
  import Chips from "../components/Chips.svelte";
  import Expander from "../components/Expander.svelte";
  import Md from "../components/Md.svelte";
  import { ui } from "../lib/ui.svelte"; // ---- UX-1
  import ScreenHead from "../components/ScreenHead.svelte";
  import ErrorCard from "../components/ErrorCard.svelte"; // ---- IH-1: the API down / a 500 / still waiting
  import StatsTable from "../components/stats/StatsTable.svelte"; // ---- IM-2
  import { csv, field as fieldOf, fullColumns, groupOf, head as headOf, show as showOf, title as titleOf, why as whyOf, type Mode, type PosGroup } from "../components/stats/columns"; // ---- IM-2
  import { viewsFor, type ViewDef } from "../components/stats/columns"; // ---- IX-3: the named views
  import WeekSlider from "../components/stretch/WeekSlider.svelte"; // ---- JA-1: the weeks you choose
  import { PLAYER_KEYS, RESEARCH_POSITIONS, weekInPlay } from "../lib/compareResearch";
  import { NOT_COMPARED } from "../components/stats/columns"; // ---- JA-1
  import { rangeName, readStretch, words as stretchWords } from "../lib/stretch"; // ---- JA-1
  import { accountPrefs, type StatsView } from "../lib/prefs"; // ---- IK-4: the saved views through prefs (an account keeps them)
  import { MediaQuery } from "svelte/reactivity"; // ---- the brief (B · Player stats): the phone's compact table

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const params = $derived(route.current.params);
  const ctx = $derived({ league, team });
  const leagueName = $derived(options.find((o) => o.league_id === league)?.name ?? (isRef(league) ? refScoringLabel(league) : "your league's"));
  // ---- the redesign (PDF p. 5): the context line names the area, the league and its scoring; the title is the screen
  const scoringLabel = $derived(options.find((o) => o.league_id === league)?.scoring_label ?? null);
  const eyebrow = $derived(["Research", options.find((o) => o.league_id === league && !isRef(league))?.name].filter(Boolean).join(" / "));

  // ---- the URL's state (a shared link reopens the same view)
  type Pos = "ALL" | "WRTE" | "WR" | "TE" | "RB" | "QB";
  const POS: { key: Pos; label: string }[] = [
    { key: "ALL", label: "All" },
    { key: "WRTE", label: "WR / TE" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
    { key: "RB", label: "RB" },
    { key: "QB", label: "QB" },
  ];
  const position = $derived.by<Pos>(() => {
    const p = (params.get("position") ?? "").toUpperCase().replace(/[^A-Z]/g, "");
    return (POS.some((x) => x.key === p) ? p : "ALL") as Pos;
  });
  const fetchPos = $derived(position === "WR" || position === "TE" || position === "WRTE" ? "WR,TE" : position);
  const group = $derived<PosGroup>(fetchPos === "WR,TE" ? "wrte" : position === "RB" ? "rb" : position === "QB" ? "qb" : "all");
  type Who = "all" | "mine" | "fa" | "others";
  const who = $derived((["all", "mine", "fa", "others"].includes(params.get("who") ?? "") ? params.get("who") : params.get("who") === "rostered" ? "others" : "all") as Who);
  const nfl = $derived(params.get("nfl") ?? "");
  // ---- JA-1 (Wave J-A): the weeks come from the slider's URL keys (lib/stretch.ts: window, weeks, vs)
  const stretch = $derived(readStretch(params));
  const win = $derived<string>(stretch.win);
  const range = $derived<[number, number]>(stretch.weeks ?? [1, 18]);
  const weekBased = $derived(win === "season" || win === "last3w" || win === "last5w" || win === "weeks");
  const vsRange = $derived(weekBased ? stretch.vs : null); // B: a second stretch to compare with
  // ---- end JA-1
  const mode = $derived<Mode>(params.get("mode") === "total" ? "total" : "game");
  const minGames = $derived(Math.max(1, Number(params.get("min") ?? "1") || 1));
  // opportunities = targets + carries (+ pass attempts for a quarterback) in the window
  const minOpp = $derived(Math.max(0, Number(params.get("minopp") ?? "0") || 0));
  const opps = (p: StatsRow) => (num(p.targets) ?? 0) + (num(p.carries) ?? 0) + (p.position === "QB" ? (num(p.attempts) ?? 0) : 0);

  // ---- JA-1: the stat the By week view reads (`stat=`; the API validates it), by default the position's sort
  const statId = $derived.by(() => {
    const s = params.get("stat") ?? "";
    return /^[a-z0-9_]{1,40}$/.test(s) ? s : group === "wrte" ? "target_share" : group === "rb" ? "carry_share" : "points";
  });
  const byStat = $derived((params.get("view") ?? accountPrefs.statsTableFor(group)) === "byweek" ? statId : null);
  // ---- IX-3 (Wave I-X): the game situation (IX-2's three groups) — `sit=` in the URL, `situation=` to the API
  const SITS = [
    { key: "all", label: "All plays" },
    { key: "trailing", label: "When trailing" },
    { key: "close", label: "Within a score" },
    { key: "leading", label: "When leading" },
  ];
  const sitKey = $derived(SITS.some((x) => x.key === params.get("sit")) ? params.get("sit")! : "all");
  // ---- end IX-3
  const r = new Remote<StatsFrame>();
  const path = $derived(
    statsPath(league, {
      position: fetchPos,
      window: win === "last3w" ? "last3" : win === "last5w" ? "last5" : win,
      basis: win === "last3w" || win === "last5w" ? "weeks" : win === "last3" || win === "last5" ? "games" : undefined,
      weeks: win === "weeks" ? `${range[0]}-${range[1]}` : undefined,
    }) +
      (sitKey === "all" ? "" : `&situation=${sitKey}`) + // ---- IX-3
      (vsRange ? `&vs=${vsRange[0]}-${vsRange[1]}` : "") + // ---- JA-1
      (byStat ? `&by=${encodeURIComponent(byStat)}` : ""), // ---- JA-1: one stat by week
  );
  $effect(() => r.load(path, onauth, true));

  // ---- the columns: the preset's defaults, or the URL's pick (the column picker)
  // ---- the brief (B · Player stats): "All" mixes quarterbacks with receivers, so its Key stats lead with a measure every
  // position shares — fantasy points as a total beside points per game. Both come from the answer itself (each row's
  // `points` and `points_per_game`); nothing is worked out here. Two screen-only columns carry them so the other one shows
  // whichever basis (per game / totals) is picked: `points_total` (the row's `points`) and `points_avg` (its
  // `points_per_game`). Neither goes to the API (its CSV refuses unknown ids): with one on screen the CSV is built here.
  const ptsCol = $derived(r.data?.catalogue.find((c) => c.id === "points") ?? null);
  const SYNTH = new Set(["points_total", "points_avg"]);
  const synth = $derived<StatsColumn[]>(
    ptsCol
      ? [
          { ...ptsCol, id: "points_total", label: "Fantasy points, total", short: "Pts", per_game: false, definition: `${ptsCol.definition} The total over his games in the window, not per game.`, reason: ptsCol.reason ?? "no points in the window" },
          { ...ptsCol, id: "points_avg", label: "Fantasy points per game", short: "Pts/G", per_game: false, format: "pts", definition: `${ptsCol.definition} Per game played in the window.`, reason: ptsCol.reason ?? "no points in the window" },
        ]
      : [],
  );
  const cat = $derived(new Map([...(r.data?.catalogue ?? []), ...synth].map((c) => [c.id, c])));
  const aug = (p: StatsRow): StatsRow => ({ ...p, points_total: num(p.points), points_avg: num(p.points_per_game) });
  const players = $derived((r.data?.players ?? []).map(aug));
  // the other one of the pair for the basis in force (per game → the total; totals → per game)
  const ptsAlt = $derived(mode === "game" ? "points_total" : "points_avg");
  // ---- end brief B
  // ---- IN-2: + the value while browsing (`ros_value`: only a reference key's catalogue has it; elsewhere it drops out)
  const ALL_COLS = ["games", "points", "ros_value", "targets", "target_share", "carries", "carry_share", "snap_share"];
  const preset = $derived(r.data?.presets.find((p) => p.key === group) ?? null);
  // ---- IX-3 (Wave I-X): the named views of the position (Key stats, Production, Opportunity, Role changes,
  // Efficiency, Advanced: each one question, at most eight columns), then the Full table one tap away
  const viewDefs = $derived<ViewDef[]>(r.data ? viewsFor(group, r.data.catalogue, r.data.views?.[group] ?? preset?.views ?? null) : []);
  const activeDef = $derived<ViewDef | null>(viewDefs.find((v) => v.key === view) ?? viewDefs[0] ?? null);
  // ---- the brief (B · Player stats): "All" · Key stats shows no targets or carries (a quarterback's 0 targets read as a
  // fact about him); points per game, the total, the value while browsing and snap share — the opportunity columns stay
  // in Opportunity and the Full table. A link sorted by a column this view no longer shows (sort=targets) keeps it on screen.
  const ALL_DROP = new Set(["targets", "target_share", "carries", "carry_share"]);
  const defaults = $derived.by<string[]>(() => {
    const base = activeDef ? activeDef.columns : preset ? preset.columns.slice(0, 8) : ALL_COLS;
    if (group !== "all" || !ptsCol || (activeDef && activeDef.key !== "key")) return base;
    const kept = base.filter((c) => !ALL_DROP.has(c));
    const at = kept.indexOf("points");
    const out = at >= 0 ? [...kept.slice(0, at + 1), ptsAlt, ...kept.slice(at + 1)] : [...kept, ptsAlt];
    const s = params.get("sort");
    if (s && ALL_DROP.has(s) && !out.includes(s)) out.push(s);
    return out;
  });
  // ---- end IX-3
  const picked = $derived((params.get("cols") ?? "").split(",").filter((c) => c && cat.has(c)));
  const keyCols = $derived<StatsColumn[]>((picked.length ? picked : defaults).map((c) => cat.get(c)).filter((c): c is StatsColumn => !!c));
  const offered = $derived(
    (r.data?.catalogue ?? []).filter((c) => c.id !== "games" && c.positions.some((p) => (fetchPos === "ALL" ? true : fetchPos.split(",").includes(p)))),
  );

  // ---- IM-2: the views. `view=` in the URL (a tap writes it: shareable, kept by a saved view); without it the view
  // last picked on this device.
  // ---- IX-3 (Wave I-X): Key stats first on every width (no more Full table from 1024 px); the named views
  const VIEW_NAMES = ["key", "production", "opportunity", "role", "efficiency", "advanced", "byweek", "full"]; // JA-1: + byweek
  // ---- IX-3: remembered per position group (lib/prefs.ts `ll.stats.tables`; IM-2's one key carried over once)
  const remembered = $derived(accountPrefs.statsTableFor(group));
  const askedView = $derived.by<string>(() => {
    const v = params.get("view") ?? "";
    return VIEW_NAMES.includes(v) ? v : (remembered ?? "key");
  });
  // a named view the position does not have (a quarterback has no role-change column) reads as Key stats
  const view = $derived<string>(askedView === "full" || askedView === "byweek" || !r.data || viewDefs.some((d) => d.key === askedView) ? askedView : "key");
  function setView(v: string) {
    const next = VIEW_NAMES.includes(v) ? v : "key";
    setParams({ view: next, cols: null, ...(next === "byweek" || view === "byweek" ? { sort: null, dir: null, sortby: null } : {}) });
    accountPrefs.setStatsTableFor(group, next);
  }
  // ---- end IX-3
  // the Full table: the answer's `full` list (IM-1) or every available column for the position, grouped; minus the
  // groups toggled off (`hide=`, group names) and the columns unticked in the picker (`off=`, column ids)
  const fullPositions = $derived(fetchPos === "ALL" ? [] : position === "WR" || position === "TE" ? [position] : fetchPos.split(","));
  const fullAll = $derived(r.data ? fullColumns(r.data.catalogue, preset, fullPositions, group) : []);
  const hidden = $derived((params.get("hide") ?? "").split(",").filter(Boolean));
  const off = $derived((params.get("off") ?? "").split(",").filter(Boolean));
  const groupNames = $derived([...new Set(fullAll.map((c) => groupOf(c)))]);
  const fullCols = $derived(fullAll.filter((c) => !hidden.includes(groupOf(c)) && !off.includes(c.id)));
  // ---- IX-3: under a situation, the split columns read "when trailing" and every other one is — with the reason (an
  // answer without the split — an older server — splits nothing: never the all-plays number)
  const sitInfo = $derived(sitKey === "all" ? null : (r.data?.situation ?? null));
  const sitLabel = $derived(SITS.find((x) => x.key === sitKey)?.label ?? "");
  const splitSet = $derived(new Set(sitInfo?.columns ?? []));
  // ---- JA-1: the By week columns (the weeks, the stretch's value, the trend)
  const bw = $derived(view === "byweek" ? (r.data?.byweek ?? null) : null);
  const bwCol = $derived(bw ? (cat.get(bw.column) ?? null) : null);
  const bwCols = $derived.by<StatsColumn[]>(() => {
    if (!bw || !bwCol) return [];
    const plain = { ...bwCol, per_game: false, group: undefined, unsplit: undefined, situation: undefined };
    return [
      ...bw.weeks.map((w) => ({ ...plain, id: `w${w}`, label: `${bwCol.label}, week ${w}`, short: `W${w}`, definition: `${bwCol.label} in week ${w}: his game that week.`, reason: "no number for this week" })),
      { ...bwCol, id: "total", label: `${titleOf(bwCol, mode)}, ${aName}`, short: win === "season" ? "Season" : "Stretch", per_game: false, group: undefined, definition: `${titleOf(bwCol, mode)} over ${aName}: the stretch's own sums.` },
      { ...plain, id: "trend", label: "Trend", short: "Trend", format: "int" as const, definition: "The direction of a straight line through his weeks: ▲ up, ▼ down, – flat." },
    ];
  });
  const cols = $derived<StatsColumn[]>(
    view === "byweek" ? (bwCol && sitKey !== "all" && !splitSet.has(bwCol.id) ? bwCols.map((c) => ({ ...c, unsplit: true, reason: sitInfo?.reason ?? "" })) : bwCols) :
    (view === "full" ? fullCols : keyCols).map((c) =>
      sitKey === "all" || c.id === "games"
        ? c
        : splitSet.has(c.id)
          ? { ...c, situation: sitLabel }
          : { ...c, unsplit: true, reason: sitInfo?.reason ?? "Not split by game situation: this server does not split it yet. Pick All plays to see it." },
    ),
  );
  const roleGraded = $derived(cols.find((c) => c.graded)?.graded ?? null); // ---- IP-3 fix round: the Role change grade
  function toggleGroup(g: string) {
    const next = hidden.includes(g) ? hidden.filter((x) => x !== g) : [...hidden, g];
    setParams({ hide: next.length ? next.join(",") : null });
  }
  // ---- end IM-2
  const field = (c: StatsColumn) => fieldOf(c, mode);
  const title = (c: StatsColumn) => titleOf(c, mode);
  // ---- JA-1 (Wave J-A): a stat week by week (view=byweek&stat=<column>): the weeks of the stretch as columns, his value
  // over the stretch and a trend mark at the end; a week without a game is a dash with its reason, never 0
  const byOptions = $derived(offered.filter((c) => c.available && !NOT_COMPARED.has(c.id)));
  const bwKey = $derived(view === "byweek" ? (/^(w\d+|total|trend)$/.test(params.get("sort") ?? "") ? params.get("sort")! : "total") : null);
  function bwVal(p: StatsRow, key: string): number | null {
    if (!bw || !bwCol) return null;
    if (key === "total") return num(p[fieldOf(bwCol, mode)]);
    if (key === "trend") return bw.trend[p.gsis_id] ?? null;
    const i = bw.weeks.indexOf(Number(key.slice(1)));
    return i >= 0 ? (bw.values[p.gsis_id]?.[i] ?? null) : null;
  }
  function bwRow(p: StatsRow): StatsRow {
    if (!bw) return p;
    const out: StatsRow = { ...p, total: bwVal(p, "total"), trend: bwVal(p, "trend") };
    bw.weeks.forEach((w, i) => {
      out[`w${w}`] = bw.values[p.gsis_id]?.[i] ?? null;
      const y = bw.why[p.gsis_id]?.[i] ?? (bw.values[p.gsis_id] ? null : "out");
      if (y) out[`w${w}__why`] = `Week ${w}: ${bw.reasons[y] ?? y}.`;
    });
    return out;
  }
  // ---- end JA-1

  // ---- brief B: the pair's column for the other basis sorts as "points" (the same number, one column)
  const sortKey = $derived.by(() => {
    const start = preset?.sort ?? "points";
    const asked = params.get("sort") ?? start;
    // a column the catalogue does not have (an old or mistyped link) sorts as the view starts, so the headline can name it
    const s = !cat.size || cat.has(asked) || cat.has(asked.replace(/_per_game$/, "")) ? asked : start;
    return (s === "points_total" && mode === "total") || (s === "points_avg" && mode === "game") ? "points" : s;
  });
  const sortCol = $derived(cat.get(sortKey) ?? cat.get(sortKey.replace(/_per_game$/, "")) ?? null);
  const dir = $derived(params.get("dir") === "asc" ? "asc" : "desc");
  // ---- the brief (B · Player stats): under 640 px Key stats opens compact — the player (name, position, NFL team),
  // games, fantasy points and one metric that fits the ~356 px a phone has: the sorted column when it is another one,
  // else the position's own (WR / TE target share, RB carry share, QB passing yards; All: the value while browsing,
  // else the points pair's other basis).
  // "All columns" shows the view's every column in the table's own scroller, the player's name sticky. The CSV, the
  // side by side and the definitions keep the view's every column.
  const phone = new MediaQuery("max-width: 639px");
  let wideOnPhone = $state(false);
  const OWN_METRIC: Record<PosGroup, string> = { all: "", wrte: "target_share", rb: "carry_share", qb: "passing_yards" };
  const compactCols = $derived.by<StatsColumn[]>(() => {
    const by = (id: string) => cols.find((c) => c.id === id) ?? null;
    const lead = ["games", "points"].map(by).filter((c): c is StatsColumn => !!c);
    const sorted = sortCol && sortCol.id !== "games" && sortCol.id !== "points" ? by(sortCol.id) : null;
    const metric = sorted ?? (group === "all" ? (by("ros_value") ?? by(ptsAlt)) : by(OWN_METRIC[group])) ?? cols.find((c) => c.id !== "games" && c.id !== "points") ?? null;
    return metric ? [...lead, metric] : lead;
  });
  // columns picked by hand (`cols=`) are shown as picked: a tick never lands on a hidden column
  const compactable = $derived(phone.current && view === "key" && !picked.length && cols.length > compactCols.length);
  const tableCols = $derived(compactable && !wideOnPhone ? compactCols : cols);
  // the explanation of the view: behind a named info control beside View (it no longer squeezes the row)
  let aboutOpen = $state(false);
  const viewLabel = $derived(view === "full" ? "Full table" : view === "byweek" ? "By week" : (activeDef?.label ?? "Key stats"));
  // ---- end brief B
  // ---- JA-1: one stretch against another — B's row beside A's, sort by the change (A − B)
  const vsRow = (p: StatsRow): StatsRow | null => {
    const b = (r.data?.vs?.players?.[p.gsis_id] as StatsRow | undefined) ?? null;
    return b ? aug(b) : null; // brief B: the points pair on the other stretch too
  };
  const hasVs = $derived(!!vsRange && !!r.data?.vs);
  const sortChg = $derived(hasVs && params.get("sortby") === "chg");
  const aWeeks = $derived((r.data?.window.weeks ?? null) as [number, number] | null);
  const aName = $derived(win === "season" ? "the season" : aWeeks ? rangeName(aWeeks) : "these weeks");
  const bName = $derived(vsRange ? rangeName(vsRange) : "");
  const chgOf = (c: StatsColumn, p: StatsRow): number | null => {
    const bp = vsRow(p);
    const f = fieldOf(c, mode);
    const a = num(p[f]);
    const b = bp ? num(bp[f]) : null;
    return a === null || b === null ? null : a - b;
  };
  // ---- end JA-1

  let q = $state(new URLSearchParams(location.search).get("q") ?? "");
  const PAGE = 50; // ---- IM-2: the first 50, then "Show all" (every row of the answer: the frame carries up to 1000)
  let showAll = $state(false);
  const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[^a-z0-9 ]/g, "");
  const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

  const filtered = $derived.by(() => {
    const needle = norm(q.trim());
    const xs = players.filter(
      (p) =>
        (position === "WR" || position === "TE" ? p.position === position : true) &&
        (who === "all" ||
          (who === "mine" && team !== null && p.rostered_by_roster_id === team) ||
          (who === "fa" && p.rostered_by_roster_id === null) ||
          (who === "others" && p.rostered_by_roster_id !== null && p.rostered_by_roster_id !== team)) &&
        (!nfl || teamLabel(p.team) === nfl || p.team === nfl) &&
        (p.games ?? 0) >= minGames &&
        (minOpp === 0 || opps(p) >= minOpp) &&
        (!needle || norm(p.player_name).includes(needle)),
    );
    const key = sortCol ? field(sortCol) : "points";
    const sign = dir === "asc" ? 1 : -1;
    const val = (p: StatsRow) => (bwKey ? bwVal(p, bwKey) : sortChg && sortCol ? chgOf(sortCol, p) : num(p[key])); // ---- JA-1: by week, or by the change
    // the whole filtered set is sorted before the page is cut ("Show more" never hides a better row)
    return [...xs].sort((a, b) => {
      const av = val(a);
      const bv = val(b);
      if (av === null && bv === null) return a.player_name.localeCompare(b.player_name);
      if (av === null) return 1;
      if (bv === null) return -1;
      return (av - bv) * sign || a.player_name.localeCompare(b.player_name);
    });
  });
  // a new set or filter starts at the top of the list again (the first 50)
  $effect(() => {
    void [path, position, who, nfl, minGames, minOpp];
    showAll = false;
  });

  // ---- IM-2: a cell's text and its reason / sample (components/stats/columns.ts, shared with the table)
  const show = (c: StatsColumn, p: StatsRow) => showOf(c, p, mode);
  const why = (c: StatsColumn, p: StatsRow) => whyOf(c, p, mode);

  function onsort(c: StatsColumn) {
    setParams({ sort: c.id, dir: c.id === (bwKey ?? sortCol?.id) && !sortChg && dir === "desc" ? "asc" : "desc", sortby: null });
  }
  // ---- JA-1: sort by the change from the other weeks
  function onsortChg(c: StatsColumn) {
    setParams({ sort: c.id, dir: c.id === sortCol?.id && sortChg && dir === "desc" ? "asc" : "desc", sortby: "chg" });
  }
  let timer: ReturnType<typeof setTimeout> | undefined;
  function onq() {
    clearTimeout(timer);
    timer = setTimeout(() => setParams({ q: q.trim() || null }), 250);
  }
  // ---- IM-2: a search typed just before leaving the screen is never written onto the next page's address
  $effect(() => () => clearTimeout(timer));
  function toggleCol(id: string) {
    // ---- IM-2: in the Full table a tick shows / hides one column (`off=`; a column of a hidden group shows its group)
    if (view === "full") {
      const c = cat.get(id);
      if (cols.some((x) => x.id === id)) setParams({ off: [...off, id].join(",") });
      else {
        const nextOff = off.filter((x) => x !== id);
        const g = c ? groupOf(c) : null;
        setParams({ off: nextOff.length ? nextOff.join(",") : null, ...(g && hidden.includes(g) ? { hide: hidden.filter((x) => x !== g).join(",") || null } : {}) });
      }
      return;
    }
    const now = keyCols.map((c) => c.id);
    const next = now.includes(id) ? now.filter((x) => x !== id) : [...now, id];
    setParams({ cols: next.join(",") === defaults.join(",") ? null : next.join(",") });
  }

  // ---- IM-2: ownership columns only when the answer has them (a reference league — IM-3's `ref:` keys — has none)
  // ---- IN-2: browsing (a reference key) never shows the "whose" chips, not even while the table loads
  const owned = $derived(!isRef(league) && (!r.data || r.data.players.length === 0 || r.data.players.some((p) => "rostered_by_roster_id" in p)));
  const ownerOf = (p: StatsRow) => ownerWord(p, team);
  const mine = (p: StatsRow) => team !== null && p.rostered_by_roster_id === team;
  const href = (p: StatsRow) => withContext(`/player/${p.gsis_id}`, ctx);

  // ---- IM-2: Download CSV — GET /api/players.csv with the screen's parameters (IM-1's route); when this server has no
  // such route (404) the file is built here from the table's rows (every filtered row, the columns on screen)
  const SERVER_SORT: Record<string, string> = { points_total: "points", points_avg: "points_per_game" }; // research._sort's columns
  const winKey = $derived(win === "last3w" ? "last3" : win === "last5w" ? "last5" : win);
  const csvHref = $derived(
    statsCsvPath(league, {
      position: fetchPos,
      window: winKey,
      basis: win === "last3w" || win === "last5w" ? "weeks" : win === "last3" || win === "last5" ? "games" : undefined,
      weeks: win === "weeks" ? `${range[0]}-${range[1]}` : undefined,
      sort: SERVER_SORT[sortCol?.id ?? ""] ?? sortCol?.id ?? "points", // the screen's points pair, as the API's own ids
      dir,
      cols: cols.filter((c) => !SYNTH.has(c.id)).map((c) => c.id), // brief B: the API does not know the screen's points pair
      mode,
      who,
      team,
      nfl,
      q: q.trim(),
      min: minGames,
    }) +
      (sitKey === "all" ? "" : `&situation=${sitKey}`) + // ---- IX-3
      (vsRange ? `&vs=${vsRange[0]}-${vsRange[1]}` : ""), // ---- JA-1
  );
  // ---- the anchor's href agrees with a plain click: with the points pair on screen the file is built here, so the href
  // is that same file (a blob URL, rebuilt as the table changes) and a Cmd/Ctrl/Shift-click downloads it too
  const localCsv = $derived(view !== "byweek" && cols.some((c) => SYNTH.has(c.id)));
  let blobHref = $state<string | null>(null);
  $effect(() => {
    if (!localCsv) {
      blobHref = null;
      return;
    }
    const url = URL.createObjectURL(new Blob([csv(filtered, cols, mode, owned ? ownerOf : undefined)], { type: "text/csv;charset=utf-8" }));
    blobHref = url;
    return () => URL.revokeObjectURL(url);
  });
  const fileName = $derived(
    `${APP_NAME}-stats-${r.data?.season ?? ""}-${win === "weeks" ? `weeks-${range[0]}-${range[1]}` : win}-${(POS.find((x) => x.key === position)?.label ?? "all").toLowerCase().replace(/[^a-z]+/g, "-")}${vsRange ? `-vs-weeks-${vsRange[0]}-${vsRange[1]}` : ""}${sitKey === "all" ? "" : `-${sitLabel.toLowerCase().replace(/[^a-z]+/g, "-")}`}${view === "full" ? "-full" : ""}.csv`.replace(/-+/g, "-"),
  );
  let csvBusy = $state(false);
  let csvFrom = $state<"server" | "browser" | null>(null);
  let csvRoute: boolean | null = null; // null: not asked yet; false: this server answered 404
  function save(blob: Blob, name: string) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  async function downloadCsv(e: MouseEvent) {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return; // a modified click: the browser follows the link itself
    e.preventDefault();
    if (csvBusy) return;
    csvBusy = true;
    try {
      if (csvRoute !== false && view !== "byweek" && !cols.some((c) => SYNTH.has(c.id))) { // ---- JA-1: the by-week grid is built here; brief B: so is a table with the points pair
        try {
          const res = await fetch(csvHref, { credentials: "same-origin", headers: { Accept: "text/csv" } });
          if (res.ok && /csv/i.test(res.headers.get("content-type") ?? "")) {
            csvRoute = true;
            const name = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? fileName;
            save(await res.blob(), decodeURIComponent(name));
            csvFrom = "server";
            return;
          }
          if (res.status === 404) csvRoute = false;
        } catch {
          /* no answer: build it here */
        }
      }
      save(new Blob([csv(filtered, cols, mode, owned ? ownerOf : undefined)], { type: "text/csv;charset=utf-8" }), fileName);
      csvFrom = "browser";
    } finally {
      csvBusy = false;
    }
  }
  // ---- end IM-2

  // ---- saved views (this browser only; a per-viewer convenience)
  // ---- IK-4: read and written through lib/prefs.ts (`ll.stats.views`, unchanged) so a signed-in account keeps them too
  type View = StatsView;
  const readViews = (): View[] => accountPrefs.statsViews();
  let views = $state<View[]>(readViews());
  let viewName = $state("");
  function saveView() {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy of the address, never observed
    const keep = new URLSearchParams(location.search);
    keep.delete("league");
    keep.delete("team");
    keep.delete("sel");
    const name = viewName.trim() || `${POS.find((x) => x.key === position)?.label} · ${stretchWords(stretch, 1, through)}${vsRange ? ` vs ${rangeName(vsRange)}` : ""}`;
    views = [...views.filter((v) => v.name !== name), { name, qs: keep.toString() }].slice(-8);
    viewName = "";
    accountPrefs.setStatsViews(views); // ---- IK-4 (a private window: the view stays for this visit)
  }
  function openView(v: View) {
    const want = Object.fromEntries(new URLSearchParams(v.qs));
    const clear = Object.fromEntries(["position", "who", "nfl", "window", "weeks", "vs", "mode", "min", "minopp", "cols", "sort", "dir", "sortby", "stat", "q", "view", "hide", "off", "sit"].map((k) => [k, null])); // ---- IM-2: + view, hide, off; IX-3: + sit
    setParams({ ...clear, ...want });
    q = want.q ?? "";
  }
  function dropView(v: View) {
    views = views.filter((x) => x.name !== v.name);
    accountPrefs.setStatsViews(views); // ---- IK-4
  }

  // ---- 2–4 players side by side
  const sel = $derived((params.get("sel") ?? "").split(",").filter(Boolean).slice(0, 4));
  function toggleSel(id: string) {
    const next = sel.includes(id) ? sel.filter((x) => x !== id) : sel.length >= 4 ? sel : [...sel, id];
    setParams({ sel: next.length ? next.join(",") : null });
  }
  const selected = $derived(sel.map((id) => players.find((p) => p.gsis_id === id)).filter((p): p is StatsRow => !!p));
  // ---- IX-3 round 2 (Wave I-X): on a phone (under 1024 px) the filters fold behind one "Filters" button that names
  // every filter in force while it is closed ("Filters: When trailing · Free agents"); from 1024 px nothing changes
  let filtersOpen = $state(false);
  const inForce = $derived(
    [
      sitKey !== "all" ? sitLabel : "",
      who === "mine" ? "Yours" : who === "fa" ? "Free agents" : who === "others" ? "Other teams" : "",
      nfl ? nfl : "",
      mode === "total" ? "Totals" : "",
      minGames > 1 ? `At least ${minGames} games` : "",
      minOpp > 0 ? `At least ${minOpp} opportunities` : "",
      (params.get("q") ?? q).trim() ? `Name: ${(params.get("q") ?? q).trim()}` : "",
    ].filter(Boolean),
  );
  const filtersLabel = $derived(inForce.length ? `Filters: ${inForce.join(" · ")}` : "Filters");
  // ---- end IX-3 round 2
  const leader = $derived(filtered[0] ?? null);
  const through = $derived(Math.max(r.data?.window.through_week ?? 1, 1)); // ---- JA-1: the newest played week
  // ---- JA-1: the slider sits outside the phone's fold whenever a stretch other than the season is in force
  const sliderFolded = $derived(win === "season" && !vsRange);
  const inPlay = $derived(r.data ? weekInPlay(r.data) : null);
  // ---- JA-2: opening Compare from the side-by-side keeps the weeks (the slider's keys)
  const stretchQs = $derived(["window", "weeks", "vs"].map((k) => (params.get(k) ? `&${k}=${encodeURIComponent(params.get(k)!)}` : "")).join(""));
  // every ticked player, in the research view (a link without `mode` is an older start / sit link), at the position on screen
  const researchHref = $derived(
    withContext(
      `/compare?mode=research&position=${(RESEARCH_POSITIONS as readonly string[]).includes(position) ? position : "ALL"}${selected.map((p, i) => `&${PLAYER_KEYS[i]}=${encodeURIComponent(p.gsis_id)}`).join("")}${stretchQs}`,
      ctx,
    ),
  );
</script>

<main class="space-y-4" data-testid="players">
  <ScreenHead {eyebrow} title="Player stats">
    {#if r.data}
      <!-- the season, the scoring and the window (from 640 px: a phone's first screen is the answer and the table) -->
      <p class="ll-context hidden sm:block" data-testid="players-context">{r.data.season} season{scoringLabel ? ` · ${scoringLabel}` : ""} · {r.data.window.label}{r.data.players.length ? ` · ${filtered.length === r.data.players.length ? "" : `${filtered.length} of `}${r.data.players.length} player${r.data.players.length === 1 ? "" : "s"}` : ""}</p>
    {/if}
    {#snippet answer()}
      {#if leader && bwKey && bwCol}
        <!-- ---- JA-1: by week -->
        {@const bc = cols.find((c) => c.id === bwKey)}
        <span data-testid="players-answer"
          ><strong>{bwKey === "trend" ? `Trend of ${title(bwCol).toLowerCase()}, ${aName}` : `${dir === "asc" ? "Lowest" : "Highest"} ${title(bwCol).toLowerCase()}${bwKey === "total" ? `, ${aName}` : ` in week ${bwKey.slice(1)}`}`}: {leader.player_name}, {bc ? showOf(bc, bwRow(leader), mode) : "—"}</strong>
          · {filtered.length} player{filtered.length === 1 ? "" : "s"} · {r.data?.window.label}.</span
        >
      {:else if leader && sortCol && sortChg && chgOf(sortCol, leader) !== null}
        <!-- ---- JA-1: the headline answers the new question -->
        {@const sc = cols.find((c) => c.id === sortCol.id) ?? sortCol}
        {@const bp = vsRow(leader)!}
        <span data-testid="players-answer"
          ><strong>{dir === "asc" ? "Biggest drop" : "Biggest rise"} in {title(sortCol).toLowerCase()}{sitKey === "all" ? "" : ` ${sitLabel.toLowerCase()}`}, {aName} against {bName}: {leader.player_name}, {show(sc, leader)} against {show(sc, bp)}</strong>
          ({leader.games} game{leader.games === 1 ? "" : "s"} against {bp.games ?? 0}) · {filtered.length} player{filtered.length === 1 ? "" : "s"}.</span
        >
      {:else if leader && sortCol}
        <span data-testid="players-answer"
          ><strong>{dir === "asc" ? "Lowest" : "Highest"} {title(sortCol).toLowerCase()}{sitKey === "all" ? "" : ` ${sitLabel.toLowerCase()}`}: {leader.player_name}, {show(cols.find((c) => c.id === sortCol.id) ?? sortCol, leader)}</strong>
          ({leader.games} game{leader.games === 1 ? "" : "s"}{cols.some((c) => c.id === "receiving_yards") && sortCol.id !== "receiving_yards" && (leader.position === "WR" || leader.position === "TE")
            ? `, ${fmt.pts(num(leader.receiving_yards_per_game))} receiving yards per game`
            : ""}) · {filtered.length} player{filtered.length === 1 ? "" : "s"} · {r.data?.window.label}.</span
        >
      {:else if r.data}
        No player matches these filters.
      {/if}
    {/snippet}
  </ScreenHead>

  <!-- ---- JA-5 (Wave J-A): from 1024 px the controls are one row — the positions, the weeks (one line), the situation, and
       one Filters button that names what is in force and opens the rest in place; a phone keeps its stack (round 2) -->
  <div class="ll-controls space-y-2.5">
    <!-- ---- IX-3 round 2: the phone's one Filters button (aria-expanded), naming what is in force while closed -->
    <button
      type="button"
      class="ll-filters-toggle flex min-h-10 w-full items-center gap-2 rounded-md border border-line bg-surface px-3 text-left text-sm font-semibold {inForce.length ? 'text-ink' : 'text-accent'}"
      aria-expanded={filtersOpen}
      aria-controls="ll-stats-filters-a ll-stats-filters-b"
      onclick={() => (filtersOpen = !filtersOpen)}
      data-testid="stats-filters-toggle"
      ><span class="min-w-0 flex-1 truncate" data-testid="stats-filters-label">{filtersLabel}</span><span aria-hidden="true" class="text-ink-2">{filtersOpen ? "▴" : "▾"}</span></button
    >
    <!-- ---- IX-3: the table's own box says what it does (the app's search, in the top bar, is unchanged) -->
    <div id="ll-stats-filters-a" class="ll-fold {ui.next || filtersOpen ? 'll-open' : ''}">
      <label class="sr-only" for="ll-players-q">Filter this table by player name</label>
      <input id="ll-players-q" class="ll-input w-full" type="search" placeholder="Filter this table by name" autocomplete="off" bind:value={q} oninput={onq} data-testid="players-search" />
    </div>
    <!-- on a phone each chip row scrolls sideways inside itself (the page never does); from 640 px they wrap -->
    <div class="ll-chiprow ll-c-pos">
      <Chips
        label="Position"
        testid="pos"
        current={position}
        onpick={(p) => setParams({ position: p === "ALL" ? null : p, cols: null, sort: null, dir: null, view: null, off: null, hide: null })}
        items={POS}
      />
    </div>
    <!-- ---- JA-1: the weeks you choose (outside the phone's fold when a stretch other than the season is in force) -->
    {#if r.data}
      <div class="ll-weeksbox rounded-md border border-line bg-surface px-3 py-2 {sliderFolded ? `ll-fold-phone ${filtersOpen ? 'll-open' : ''}` : ''}" data-testid="stats-weeks">
        <WeekSlider first={1} last={through} {stretch} collapse="always" onchange={(k) => setParams({ ...k, sortby: k.vs ? (params.get("sortby") ?? null) : null })} />
      </div>
    {/if}
    <!-- ---- JA-5: the situation in the desktop's row (the chips stay in the Filters panel, and on a phone) -->
    <div class="ll-c-sit hidden">
      <label class="sr-only" for="ll-stats-sit">Game situation</label>
      <select id="ll-stats-sit" class="ll-input py-1.5 text-sm" value={sitKey} onchange={(e) => setParams({ sit: e.currentTarget.value === "all" ? null : e.currentTarget.value })} data-testid="stats-sit-pick">
        {#each SITS as x (x.key)}<option value={x.key}>{x.label}</option>{/each}
      </select>
    </div>
    <div id="ll-stats-filters-b" class="ll-fold space-y-2.5 {filtersOpen ? 'll-open' : ''}"><!-- ---- IX-3 round 2: folded on a phone -->
    {#if owned}<!-- ---- IM-2: no ownership in the answer (a reference league): no "whose" chips -->
      <div class="ll-chiprow">
        <Chips
          label="Whose"
          testid="who"
          current={who}
          onpick={(w) => setParams({ who: w === "all" ? null : w })}
          items={[
            { key: "all", label: "Everyone" },
            { key: "mine", label: "Yours" },
            { key: "fa", label: "Free agents" },
            { key: "others", label: "Other teams" },
          ]}
        />
      </div>
    {/if}
    <div class="flex flex-wrap items-center gap-2" data-testid="stats-window">
      <label class="sr-only" for="ll-players-nfl">NFL team</label>
      <select id="ll-players-nfl" class="ll-input min-w-0 flex-1 py-1.5 text-sm sm:flex-none" value={nfl} onchange={(e) => setParams({ nfl: e.currentTarget.value || null })} data-testid="players-team">
        <option value="">Every NFL team</option>
        {#each Object.keys(TEAMS).map((k) => teamLabel(k)!).sort() as t (t)}<option value={t}>{t}</option>{/each}
      </select>
      <span class="flex items-center gap-2">
        <Chips
          label="Totals or per game"
          testid="mode"
          current={mode}
          onpick={(m) => setParams({ mode: m === "game" ? null : m })}
          items={[
            { key: "game", label: "Per game" },
            { key: "total", label: "Totals" },
          ]}
        />
        <label class="text-sm whitespace-nowrap text-ink-2" for="ll-stats-min">Min. games</label>
        <select id="ll-stats-min" class="ll-input py-1.5 text-sm" value={minGames} onchange={(e) => setParams({ min: e.currentTarget.value === "1" ? null : e.currentTarget.value })} data-testid="stats-min">
          {#each [1, 2, 3, 4, 5, 8, 10] as n (n)}<option value={n}>{n}</option>{/each}
        </select>
      </span>
      <span class="flex items-center gap-2" title="targets + carries (+ pass attempts for a quarterback) in the window">
        <label class="text-sm whitespace-nowrap text-ink-2" for="ll-stats-minopp">Min. opportunities</label>
        <select id="ll-stats-minopp" class="ll-input py-1.5 text-sm" value={minOpp} onchange={(e) => setParams({ minopp: e.currentTarget.value === "0" ? null : e.currentTarget.value })} data-testid="stats-minopp">
          {#each [0, 5, 10, 20, 40, 80] as n (n)}<option value={n}>{n === 0 ? "any" : n}</option>{/each}
        </select>
      </span>
    </div>
    <!-- ---- IX-3: the game situation; what it splits, under it -->
    <div class="ll-chiprow">
      <Chips label="Game situation" testid="sit" current={sitKey} onpick={(k) => setParams({ sit: k === "all" ? null : k })} items={SITS} />
    </div>
    {#if sitKey !== "all" && r.data}
      <p class="text-sm text-ink-2" data-testid="stats-situation-note">
        <strong class="text-ink">{sitLabel}</strong>: {sitInfo?.means ?? ""}{sitInfo?.means ? ". " : ""}Split by it: targets, target share, receptions, receiving yards, carries, carry share and rushing yards, in
        those plays. A share needs {sitInfo?.min_plays ?? 20} of his team's plays (fewer: too few to read). Every other column shows — here: it comes from whole-game stats.
      </p>
    {/if}
    {#if r.data}
      <p class="text-sm text-ink-2" data-testid="stats-window-label">
        <strong>{r.data.window.label}</strong>{r.data.window.note ? ` · ${r.data.window.note}` : ""}{r.data.window.through_week
          ? ` · games through week ${r.data.window.through_week}`
          : ""}{#if inPlay}<span data-testid="stats-in-play">. Week {inPlay} is this week: some teams may not have finished playing.</span>{/if}
      </p>
    {/if}
    <details class="rounded-md border border-line bg-surface px-3 py-2" data-testid="stats-columns">
      <summary class="cursor-pointer text-sm font-semibold text-accent">Columns ({cols.length}) and saved views</summary>
      <div class="mt-2 grid gap-1 sm:grid-cols-2">
        {#each offered as c (c.id)}
          <label class="flex items-start gap-2 text-sm {c.available ? '' : 'text-ink-3'}" title={c.available ? c.definition : (c.reason ?? c.definition)}>
            <input type="checkbox" class="mt-1" checked={cols.some((x) => x.id === c.id)} disabled={!c.available} onchange={() => toggleCol(c.id)} data-testid={`col-${c.id}`} />
            <span
              >{c.label}{#if !c.available}<span class="block text-xs" data-testid={`col-why-${c.id}`}>{c.status === "planned" ? "Planned" : "Not available"}: {c.reason}</span
                >{:else if c.status === "derived" && c.coverage}<span class="block text-xs text-ink-2">{c.coverage}</span>{/if}</span
            >
          </label>
        {/each}
      </div>
      <div class="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-2">
        <label class="sr-only" for="ll-stats-view">Name this view</label>
        <input id="ll-stats-view" class="ll-input py-1 text-sm" placeholder="Name this view" bind:value={viewName} data-testid="stats-view-name" />
        <button type="button" class="rounded-md border border-line px-2.5 py-1 text-sm font-semibold text-accent" onclick={saveView} data-testid="stats-view-save">Save view</button>
        {#each views as v (v.name)}
          <span class="inline-flex items-center rounded-full border border-line text-sm">
            <button type="button" class="px-2.5 py-1" onclick={() => openView(v)} data-testid="stats-view">{v.name}</button>
            <button type="button" class="px-1.5 py-1 text-ink-2" aria-label={`Forget ${v.name}`} onclick={() => dropView(v)}>×</button>
          </span>
        {/each}
      </div>
    </details>
    {#if group === "wrte"}
      <p class="text-sm"><a class="text-accent underline" href={withContext("/receivers?view=cards", ctx)} data-testid="role-cards">Receivers' role cards</a> <span class="text-ink-2">— usage by half, score, down, field zone and quarterback</span></p>
    {/if}
    </div><!-- ---- end IX-3 round 2: the folded block -->
  </div>

  {#if selected.length}
    <!-- ---- the redesign (PDF p. 5): the comparison bar, shown once a player is ticked -->
    <section class="rounded-lg border border-accent/50 bg-surface p-3" data-testid="stats-compare">
      <div class="mb-2 flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 class="text-base font-semibold"><span class="text-accent">{selected.length} selected</span> <span class="text-ink-3">·</span> Side by side ({selected.length} of 4)</h2>
        <span class="min-w-0 truncate text-sm text-ink-2">{selected.map((p) => p.player_name).join(" / ")}</span>
        <span class="ml-auto flex items-center gap-2">
          <button type="button" class="ll-control text-sm" onclick={() => setParams({ sel: null })}>Clear</button>
          {#if selected.length >= 2}
            <a class="ll-control primary text-sm" href={researchHref} data-testid="stats-open-compare"
              >Compare players <span aria-hidden="true">›</span></a
            >
          {:else}<span class="text-sm text-ink-2">Pick one to three more.</span>{/if}
        </span>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm tabnum">
          <thead><tr><th class="py-1 text-left font-normal text-ink-2">{r.data?.window.label}</th>{#each selected as p, ix (`${p.gsis_id}#${ix}`)}<th class="px-2 py-1 text-right">{p.player_name}</th>{/each}</tr></thead>
          <tbody>
            <tr><td class="py-1 text-ink-2">Games</td>{#each selected as p, ix (`${p.gsis_id}#${ix}`)}<td class="px-2 text-right">{p.games}</td>{/each}</tr>
            {#each cols.filter((c) => c.id !== "games") as c (c.id)}
              <tr><td class="py-1 text-ink-2">{title(c)}</td>{#each selected as p, ix (`${p.gsis_id}#${ix}`)}<td class="px-2 text-right" title={why(c, p)}>{show(c, p)}</td>{/each}</tr>
            {/each}
          </tbody>
        </table>
      </div>
    </section>
  {/if}

  {#if r.error}
    <!-- ---- IH-1: a card with Try again for the API down / a 500 / Sleeper; a 404's own words stay a plain line -->
    {#if r.failure && r.failure.kind !== "notfound" && r.failure.kind !== "other"}<ErrorCard failure={r.failure} onretry={() => r.retry()} />{:else}<p class="ll-error">{r.error}</p>{/if}
    <!-- weeks nobody has played yet (a link saved late last season): the slider is not on screen, so the way back is here -->
    {#if win === "weeks" || vsRange}<button type="button" class="ll-control text-sm" onclick={() => setParams({ window: null, weeks: null, vs: null, sortby: null })} data-testid="stats-reset-weeks">Show the whole season</button>{/if}
  {:else if r.failure?.kind === "slow"}
    <ErrorCard failure={r.failure} onretry={() => r.retry()} /><!-- ---- IH-1: still waiting after 25 s -->
  {:else if !r.data}
    <div class="space-y-2" role="status" data-testid="loading"><span class="sr-only">Loading…</span>{#each [0, 1, 2, 3, 4, 5] as i (i)}<div class="ll-skel h-12"></div>{/each}</div>
  {:else}
    <!-- ---- IM-2: the view (Key stats · Full table), the CSV, the group toggles, the table, every player -->
    <div class="flex items-center gap-2 sm:gap-3" data-testid="stats-toolbar">
      <!-- ---- the redesign (PDF p. 5): the eight presets, By week and the Full table in one labelled menu -->
      <label class="inline-flex min-h-11 min-w-0 items-center gap-1.5 rounded-md border border-accent bg-accent-soft pl-2.5 sm:gap-2 sm:pl-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent text-sm font-semibold text-ink">
        <span class="ll-label text-accent">View</span>
        <select class="ll-stats-view min-h-[2.625rem] min-w-0 cursor-pointer appearance-none bg-transparent py-1 pr-7 pl-1 text-sm font-semibold text-ink focus:outline-none" value={view} onchange={(e) => setView(e.currentTarget.value)} aria-label="Table view" data-testid="stats-table-view">
          {#each viewDefs as v (v.key)}<option value={v.key} data-testid={`stats-table-view-${v.key}`}>{v.label}</option>{/each}
          <option value="byweek" data-testid="stats-table-view-byweek">By week</option>
          <option value="full" data-testid="stats-table-view-full">Full table</option>
        </select>
      </label>
      <!-- ---- the brief (B · Player stats): the view's explanation behind a named info control beside View -->
      <button
        type="button"
        class="inline-flex size-11 shrink-0 items-center justify-center rounded-md border border-line text-accent"
        aria-label={`About the ${viewLabel} view`}
        aria-expanded={aboutOpen}
        aria-controls="ll-stats-view-about"
        onclick={() => (aboutOpen = !aboutOpen)}
        data-testid="stats-view-info"
        ><span aria-hidden="true" class="inline-flex size-5 items-center justify-center rounded-full border-2 border-current font-serif text-xs leading-none font-bold italic">i</span></button
      >
      <span class="hidden text-sm text-ink-2 sm:inline" data-testid="stats-col-count">{cols.length} column{cols.length === 1 ? "" : "s"}</span>
      <!-- ---- Compare's scatterplot with this table's position, weeks, situation, team, minimums, scope, name and ticks -->
      <a
        class="ml-auto inline-flex min-h-11 shrink-0 items-center rounded-md border border-line px-2.5 text-sm font-semibold text-accent sm:px-3"
        href={fromStats(params, { position, league, team, minGames, minOpp })}
        aria-label="Plot these players"
        data-testid="stats-plot">Plot</a
      >
      <!-- ---- the export: its own action at the row's end -->
      <a
        class="inline-flex min-h-11 shrink-0 items-center gap-1 rounded-md border border-line px-2.5 text-sm sm:px-3 font-semibold text-accent {csvBusy ? 'opacity-60' : ''}"
        href={localCsv ? (blobHref ?? csvHref) : csvHref}
        download={fileName}
        onclick={downloadCsv}
        aria-busy={csvBusy}
        data-from={csvFrom ?? undefined}
        aria-label="Export CSV"
        data-testid="stats-csv"><span aria-hidden="true">↓</span> <span class="hidden sm:inline">Export</span> CSV</a
      >
    </div>
    <!-- ---- IX-3: the question the view answers (shown when the info control is open); brief B: on a phone, what the
         compact table shows and the view's every column one tap away (the table's own scroller, the name sticky) -->
    <div id="ll-stats-view-about" class="space-y-2 rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink-2" hidden={!aboutOpen} data-testid="stats-view-question">
      <p>
        {#if view === "full"}<strong class="text-ink">Full table:</strong> every column we have for the position, grouped. Tap a group to hide or show it.{:else if view === "byweek"}<strong class="text-ink">By week:</strong> one number across the weeks, his value over the stretch and its trend at the end.{:else if activeDef}<strong class="text-ink">{activeDef.label}:</strong> {activeDef.question}{/if}
        {#if group === "all" && view === "key" && cols.some((c) => SYNTH.has(c.id))}
          With every position in one table, it shows fantasy points per game and the total, which every position has; targets and carries are in Opportunity and the Full table.
        {/if}
      </p>
      {#if compactable}
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="stats-compact">
          <span class="min-w-0 flex-1" data-testid="stats-compact-count"
            >{wideOnPhone ? `Showing all ${cols.length} columns: swipe the table sideways, the name stays.` : `On a phone: ${tableCols.length} of ${cols.length} columns (${tableCols.map((c) => headOf(c, mode)).join(", ")}).`}</span
          >
          <button type="button" class="inline-flex min-h-11 shrink-0 items-center rounded-md border border-line px-3 font-semibold text-accent" aria-pressed={wideOnPhone} onclick={() => (wideOnPhone = !wideOnPhone)} data-testid="stats-compact-toggle"
            >All {cols.length} columns</button
          >
        </div>
      {/if}
    </div>
    {#if view === "byweek"}
      <!-- ---- JA-1: the stat the weeks show -->
      <div class="flex flex-wrap items-center gap-2">
        <label class="text-sm font-semibold" for="ll-stats-bystat">Stat</label>
        <select id="ll-stats-bystat" class="ll-input min-w-0 py-1.5 text-sm" value={statId} onchange={(e) => setParams({ stat: e.currentTarget.value, sort: null, dir: null })} data-testid="stats-byweek-stat">
          {#each byOptions as c (c.id)}<option value={c.id}>{c.label}</option>{/each}
        </select>
        {#if hasVs}<span class="text-sm text-ink-2">The weeks of A only (the other weeks are not shown by week).</span>{/if}
      </div>
    {/if}
    {#if view === "full" && groupNames.length > 1}
      <div class="ll-chiprow">
        <div class="flex flex-wrap gap-1.5" role="group" aria-label="Column groups: tap to hide or show" data-testid="stats-groups">
          {#each groupNames as g (g)}
            {@const on = !hidden.includes(g)}
            <button
              type="button"
              class="inline-flex min-h-8 items-center gap-1 rounded-full border px-2.5 text-sm font-semibold {on ? 'border-accent/60 bg-accent-soft text-ink' : 'border-dashed border-line-strong text-ink-3'}"
              aria-pressed={on}
              onclick={() => toggleGroup(g)}
              data-testid="stats-group"
              data-group={g}><span aria-hidden="true" class="text-xs">{on ? "✓" : "+"}</span>{g}</button
            >
          {/each}
        </div>
      </div>
    {/if}
    {#if cols.length === 0}
      <p class="ll-empty" data-testid="stats-no-cols">Every column group is hidden. Tap a group above to show its columns.</p>
    {/if}
    <!-- ---- brief B: the wrapper carries the compact table's narrow-phone spacing (StatsTable is shared with the blog) -->
    <div class="space-y-4 {tableCols !== cols ? 'll-compact' : ''}" data-testid="stats-table-wrap">
    {#key view}
      <StatsTable
        rows={view === "byweek" ? filtered.map(bwRow) : filtered}
        cols={tableCols}
        grouped={view === "full"}
        {mode}
        limit={showAll ? Infinity : PAGE}
        sortId={bwKey ?? sortCol?.id ?? null}
        {dir}
        {onsort}
        {href}
        {mine}
        {sel}
        onselect={toggleSel}
        owner={owned ? ownerOf : null}
        vs={hasVs ? vsRow : null}
        vsName={bName}
        {sortChg}
        onsortChg={hasVs ? onsortChg : undefined}
        caption={`${POS.find((x) => x.key === position)?.label ?? "All"} players, ${r.data.window.label}${hasVs ? `, against ${bName}` : ""}${sitKey === "all" ? "" : `, ${sitLabel.toLowerCase()}`}: ${view === "full" ? "full table" : (activeDef?.label ?? "Key stats").toLowerCase()}${sortCol ? `, sorted by ${title(sortCol).toLowerCase()}` : ""}`}
        dim={r.loading}
      />
    {/key}
    </div>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-ink-2" data-testid="stats-count">
      <span data-testid="stats-showing">Showing {Math.min(showAll ? filtered.length : PAGE, filtered.length)} of {filtered.length}</span>
      {#if !showAll && filtered.length > PAGE}
        <button type="button" class="inline-flex min-h-9 items-center rounded-md border border-line px-3 font-semibold text-accent" onclick={() => (showAll = true)} data-testid="stats-show-all"
          >Show all {filtered.length}</button
        >
      {:else if showAll && filtered.length > PAGE}
        <button type="button" class="inline-flex min-h-9 items-center rounded-md border border-line px-3 font-semibold text-accent" onclick={() => (showAll = false)} data-testid="stats-show-fewer"
          >Show the first {PAGE}</button
        >
      {/if}
    </div>
    <Expander title="How to read this" testid="howto">
      <div class="space-y-2 text-base leading-snug">
        <Md
          block
          text={r.data.howto +
            `\n- Points are in ${leagueName} scoring. Tap a column to sort by it; tap a name for his card; tick 2–4 players to see them side by side.` +
            `\n- **Key stats** are the numbers to read first. **Production**, **Opportunity**, **Role changes**, **Efficiency** and **Advanced** each answer one question: tap the i beside View to read it. **Full table** shows every column we have for the position, grouped (Receiving, Air yards, Red zone…): tap a group above the table to hide or show it. A greyed number rests on a small sample: tap it, or a dash, for the reason.`}
        />
        <dl class="space-y-1.5 text-sm" data-testid="stats-definitions">
          {#each cols as c (c.id)}
            <div><dt class="inline font-semibold">{title(c)}</dt> <dd class="inline text-ink-2">— {c.definition}{c.denominator ? ` Out of: ${c.denominator}.` : ""} Source: {c.source}.</dd></div>
          {/each}
        </dl>
        <!-- ---- IP-3 fix round (Wave I-P): the Role change group's grade, once (the record's sentence; absent without it) -->
        {#if roleGraded}<p class="text-sm text-ink-2" data-testid="stats-role-record"><span class="font-semibold text-ink">Role change, graded:</span> {roleGraded}</p>{/if}
        <!-- ---- end IP-3 -->
      </div>
    </Expander>
  {/if}
</main>

<style>
  @media (max-width: 639px) {
    .ll-chiprow :global([role="group"]) {
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .ll-chiprow :global([role="group"] > button) {
      flex-shrink: 0;
    }
  }
  /* ---- IM-2: the table's own styles live in components/stats/StatsTable.svelte */
  /* ---- brief B: under 360 px the compact table (name + three numbers) fits its ~286 px box: a slightly narrower name
     column, tighter header tracking and cell padding (the full table keeps the shared spacing) */
  @media (max-width: 359px) {
    .ll-compact :global(.ll-stats) {
      --ll-stick: 6.75rem;
    }
    .ll-compact :global(.ll-chead .ll-sortbtn) {
      letter-spacing: 0;
      padding-left: 0.125rem;
      padding-right: 0.125rem;
    }
    .ll-compact :global(.ll-table tbody td) {
      padding-left: 0.25rem;
      padding-right: 0.25rem;
    }
  }
  /* ---- IX-3 round 2: under 1024 px the filters fold behind the Filters button and the view tabs keep one row */
  @media (max-width: 899px) {
    .ll-fold:not(.ll-open) {
      display: none;
    }
  }
  /* the view menu: the native select without its chrome, a caret drawn in the control's ink */
  .ll-stats-view {
    background-image: linear-gradient(45deg, transparent 50%, var(--ll-ink-2) 50%), linear-gradient(135deg, var(--ll-ink-2) 50%, transparent 50%);
    background-position:
      calc(100% - 14px) 50%,
      calc(100% - 9px) 50%;
    background-size:
      5px 5px,
      5px 5px;
    background-repeat: no-repeat;
  }
  /* ---- JA-5: the panels behind Filters are folded on every width now; the weeks' box only on a phone (season) */
  .ll-fold:not(.ll-open) {
    display: none;
  }
  @media (max-width: 899px) {
    .ll-fold-phone:not(.ll-open) {
      display: none;
    }
  }
  /* ---- JA-5: from 1024 px, one control row: positions · weeks · situation · Filters; the panels open under it */
  @media (min-width: 1024px) {
    .ll-controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.5rem 0.75rem;
    }
    .ll-controls > :global(*) {
      margin: 0 !important;
    }
    .ll-c-pos {
      order: 1;
    }
    .ll-controls .ll-weeksbox {
      order: 2;
      padding-top: 0;
      padding-bottom: 0;
    }
    .ll-controls .ll-weeksbox:has(:global([aria-expanded="true"][data-testid="slider-toggle"])) {
      flex-basis: 100%;
      padding-bottom: 0.5rem;
    }
    .ll-c-sit {
      display: block;
      order: 3;
    }
    .ll-filters-toggle {
      order: 4;
      width: auto;
      max-width: 26rem;
    }
    #ll-stats-filters-a,
    #ll-stats-filters-b {
      order: 5;
      flex-basis: 100%;
    }
  }
  /* ---- JA-2: on a phone the weeks' box is tight when it is closed to its one line */
  @media (max-width: 899px) {
    .ll-weeksbox:has(:global([aria-expanded="false"][data-testid="slider-toggle"])) {
      padding-top: 0;
      padding-bottom: 0;
    }
  }
</style>
