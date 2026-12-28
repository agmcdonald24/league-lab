<script lang="ts">
  // ---- DY-10 (Iteration 39): the Rookie Big Board — the next class for dynasty, around five questions: who is best,
  // how 1QB and Superflex differ, how the sources see them, what the college line says, where the film is.
  // (GET /api/prospects; api/league_lab_api/prospects.py; DY-7 board, DY-8 film, DY-9 consensus; docs/DYNASTY.md § 4b.)
  // Three modes: Big Board (the ISAF Consensus or one cleared source, top 50 by default), Explorer (every prospect in
  // the class, sorted by any column; production order is never called a rank) and the ISAF Scouting Board (the
  // editor's hand ranks, shown only when there are some). One processing order everywhere: the class and format, then
  // the ranking or sort over the whole universe, then position / search / filters, then the display scope. A prospect
  // opens on his own page (the public canonical path), not in a dialog.
  import { ui } from "../lib/ui.svelte"; // ---- UX-1
  import "../next-pages.css"; // ---- UX-1: scoped to the new design
  import { PROSPECT_CLASSES, peek, prospectPath, prospectsPath, type Prospect, type Prospects, type RankFormat, type RankingSource } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { back, navigate, route, setParams } from "../lib/router.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import Headshot from "../components/Headshot.svelte";
  import PosBadge from "../components/PosBadge.svelte";
  import Tabs from "../components/Tabs.svelte";
  import ProspectProfile from "../components/prospects/ProspectProfile.svelte";
  import { setPageTitle } from "../lib/title.svelte"; // ISAF build review §2

  let { options, league, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const p = (k: string) => route.current.params.get(k);
  const classParam = $derived.by(() => {
    const c = Number(p("class"));
    return Number.isInteger(c) && c >= 2020 && c <= 2100 ? c : null;
  });
  const r = new Remote<Prospects>();
  // a profile opened directly reads his row alone; the class is read once the board is on screen (and kept)
  const path = $derived.by(() => {
    const full = prospectsPath(classParam);
    const id = p("player");
    return id && classParam && have !== full && peek(full) === undefined ? prospectPath(classParam, id) : full;
  });
  let have = ""; // the whole class on screen, not a signal: opening a profile from it asks for nothing
  $effect(() => {
    if (r.data && !r.loading) have = path === prospectsPath(classParam) ? path : "";
  });
  $effect(() => r.load(path, onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);
  const rk = $derived(d?.rankings?.available ? d.rankings : null);
  const cy = $derived(d?.available ? d.class_year : null);
  // an address with a class we have no board for: say so and offer the ones we have
  const cl = new Remote<{ classes: number[] }>();
  $effect(() => cl.load(d && !d.available && d.reason === "empty" ? PROSPECT_CLASSES : null, onauth));

  // ---- format: the URL, else the user's own league when its label says (Superflex / 2QB, or a known label without),
  // else Superflex
  const leagueFormat = $derived.by((): { f: RankFormat; from: string | null } => {
    const o = options.find((x) => x.league_id === league);
    if (!o || !o.mine || !o.scoring_label) return { f: "superflex", from: null };
    return { f: /superflex|\b2QB\b/i.test(o.scoring_label) ? "superflex" : "1qb", from: o.name };
  });
  const rf = $derived.by((): RankFormat => {
    const f = p("format");
    return f === "1qb" || f === "superflex" ? f : leagueFormat.f;
  });
  const fmtWord = (f: RankFormat) => (f === "1qb" ? "1QB" : "Superflex");
  const other = $derived<RankFormat>(rf === "1qb" ? "superflex" : "1qb");

  // ---- mode
  const hasScouting = $derived((d?.n_ranked ?? 0) > 0);
  const mode = $derived.by(() => {
    const m = p("mode");
    if (m === "explore") return "explore";
    if (m === "scouting" && hasScouting) return "scouting";
    return rk ? "board" : "explore";
  });
  const MODES = $derived([
    ...(rk ? [{ key: "board", label: "Big Board" }] : []),
    { key: "explore", label: "Prospect Explorer" },
    ...(hasScouting ? [{ key: "scouting", label: "ISAF Scouting Board" }] : []),
  ]);

  // ---- the ranking sources: the consensus, each cleared provider publishing this format, the cleared NFL board
  type Src = { key: string; label: string; kind: "consensus" | "source" | "nfl"; source?: RankingSource };
  const SRCS = $derived.by((): Src[] => {
    const out: Src[] = [{ key: "consensus", label: "ISAF Consensus", kind: "consensus" }];
    for (const s of rk?.sources ?? []) {
      if (!s.shown) continue;
      if (s.kind === "nfl_draft") out.push({ key: s.source_id, label: `${s.name} (NFL Draft)`, kind: "nfl", source: s });
      else if (s.formats.includes(rf)) out.push({ key: s.source_id, label: s.name, kind: "source", source: s });
    }
    return out;
  });
  const src = $derived(SRCS.find((s) => s.key === (p("source") ?? p("by"))) ?? SRCS[0]);
  const provCols = $derived(SRCS.filter((s) => s.kind === "source"));
  const nflCol = $derived(SRCS.find((s) => s.kind === "nfl") ?? null);
  const contributing = $derived((rk?.sources ?? []).filter((s) => s.in_consensus.includes(rf)));
  const rankOf = (x: Prospect, s: Src = src, f: RankFormat = rf): number | null =>
    s.kind === "consensus" ? (x.rk?.[f]?.rank ?? null) : s.kind === "nfl" ? (x.rk?.nfl ?? null) : (x.rk?.src?.[s.key]?.[f] ?? null);

  // ---- filters (URL state)
  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  const pos = $derived(POSITIONS.some((x) => x.key === p("position")) ? (p("position") as string) : "ALL");
  const q = $derived((p("q") ?? "").trim());
  const level = $derived(p("level") === "FBS" || p("level") === "FCS" ? (p("level") as string) : "all");
  const elig = $derived(p("elig") === "yes" || p("elig") === "redshirt" ? (p("elig") as string) : "all");
  const filmOnly = $derived(p("film") === "1");
  const SCOPES = [
    { key: "25", label: "Top 25" },
    { key: "50", label: "Top 50" },
    { key: "ranked", label: "All ranked" },
  ];
  const scope = $derived(SCOPES.some((x) => x.key === p("show")) ? (p("show") as string) : "50");
  const dir = $derived(p("dir") === "desc" ? -1 : 1);
  const compare = $derived(p("compare") === "1" && (provCols.length > 0 || nflCol !== null));
  const secondary = $derived((level !== "all" ? 1 : 0) + (elig !== "all" ? 1 : 0) + (filmOnly ? 1 : 0) + (mode === "board" && scope !== "50" ? 1 : 0));
  const anyFilter = $derived(secondary > 0 || pos !== "ALL" || q !== "" || src.key !== "consensus" || p("sort") !== null || dir === -1);
  let filtersOpen = $state(false);
  const reset = () =>
    setParams({ position: null, q: null, level: null, elig: null, film: null, show: null, source: null, by: null, sort: null, dir: null, n: null, compare: null });

  const norm = (s: string | null | undefined) =>
    (s ?? "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9 ]+/g, "");
  const keep = (x: Prospect) => {
    if (pos !== "ALL" && x.position !== pos) return false;
    if (level !== "all" && x.level !== level) return false;
    if (elig === "yes" && x.eligible !== "yes") return false;
    if (elig === "redshirt" && x.eligible !== "if redshirted") return false;
    if (filmOnly && !hasFilm(x)) return false;
    if (q) {
      const needle = norm(q);
      if (!norm(x.name).includes(needle) && !norm(x.school).includes(needle)) return false;
    }
    return true;
  };
  // ---- DY-11: the featured reel and the games with film count too (the API's one rule: board, profile and Film Room agree)
  const hasFilm = (x: Prospect) => !!x.youtube_id || (x.film ?? 0) > 0 || !!x.reel || (x.film_games ?? 0) > 0;
  const filmTitle = (x: Prospect) =>
    [`Film of ${x.name}`, x.reel ? `${x.reel.season} season reel` : null, x.film_games ? `${x.film_games} game${x.film_games === 1 ? "" : "s"} with film` : null].filter(Boolean).join(" · ");
  /** nulls last whatever the direction; ties by the format's consensus, then the name */
  const cmp = (va: number | null, vb: number | null, sign: number, a: Prospect, b: Prospect) => {
    if (va !== vb) {
      if (va === null) return 1;
      if (vb === null) return -1;
      return (va - vb) * sign;
    }
    const ca = a.rk?.[rf]?.rank ?? null;
    const cb = b.rk?.[rf]?.rank ?? null;
    if (ca !== cb) return ca === null ? 1 : cb === null ? -1 : ca - cb;
    const sa = a.seed_rank ?? null;
    const sb = b.seed_rank ?? null;
    if (sa !== sb) return sa === null ? 1 : sb === null ? -1 : sa - sb;
    return a.name.localeCompare(b.name);
  };

  // ---- Big Board: rank the whole universe by the active source, then filter, then the scope on that source's overall
  // rank (a position filter keeps the overall number), then the direction
  const boardRanked = $derived(
    (d?.rows ?? [])
      .map((x) => ({ x, n: rankOf(x) }))
      .filter((e) => e.n !== null)
      .sort((a, b) => cmp(a.n, b.n, 1, a.x, b.x)),
  );
  const boardRows = $derived.by(() => {
    const cap = scope === "ranked" ? Infinity : Number(scope);
    const list = boardRanked.filter((e) => (e.n as number) <= cap && keep(e.x));
    return dir === -1 ? [...list].reverse() : list;
  });
  const hasRange = $derived(boardRows.some((e) => e.x.rk?.[rf]?.best != null)); // the spread names single ranks: only when every source is cleared
  const setSource = (key: string) => setParams({ source: key === "consensus" ? null : key, by: null, dir: null });
  const sortRank = (key: string) => {
    if (key === src.key) setParams({ dir: dir === 1 ? "desc" : null });
    else setSource(key);
  };

  // ---- Explorer: the whole class (and the ranked players with no college line), any column, 50 at a time
  type Col = { key: string; label: string; title?: string; get: (x: Prospect) => number | null; digits?: number; text?: (x: Prospect) => string };
  const per = (a: number | null, b: number | null) => (a !== null && b !== null && b > 0 ? a / b : null);
  const stat = (key: keyof Prospect, label: string, title?: string): Col => ({
    key: key as string,
    label,
    title,
    get: (x) => (x[key] as number | null) ?? null,
  });
  const COLS: Record<string, Col[]> = {
    ALL: [stat("games", "G", "Games"), stat("pass_yds", "Pass yds"), stat("rush_yds", "Rush yds"), stat("rec", "Rec", "Catches"), stat("rec_yds", "Rec yds", "Receiving yards")],
    QB: [
      stat("games", "G", "Games"),
      { key: "cmp_pct", label: "Cmp%", title: "Completion percentage", get: (x) => per(x.pass_cmp === null ? null : 100 * x.pass_cmp, x.pass_att), digits: 1 },
      stat("pass_yds", "Yds", "Passing yards"),
      { key: "ypa", label: "Y/A", title: "Yards per attempt", get: (x) => per(x.pass_yds, x.pass_att), digits: 1 },
      stat("pass_td", "TD", "Passing touchdowns"),
      stat("pass_int", "INT", "Interceptions"),
      stat("rush_yds", "Rush yds"),
    ],
    RB: [
      stat("games", "G", "Games"),
      stat("rush_att", "Car", "Carries"),
      stat("rush_yds", "Yds", "Rushing yards"),
      { key: "ypc", label: "YPC", title: "Yards per carry", get: (x) => per(x.rush_yds, x.rush_att), digits: 1 },
      stat("rush_td", "TD", "Rushing touchdowns"),
      stat("rec", "Rec", "Catches"),
      stat("rec_yds", "Rec yds", "Receiving yards"),
    ],
    WR: [
      stat("games", "G", "Games"),
      stat("rec", "Rec", "Catches"),
      stat("rec_yds", "Yds", "Receiving yards"),
      { key: "ypr", label: "Y/R", title: "Yards per catch", get: (x) => per(x.rec_yds, x.rec), digits: 1 },
      { key: "ypg", label: "Yds/G", title: "Receiving yards per game", get: (x) => per(x.rec_yds, x.games), digits: 1 },
      stat("rec_td", "TD", "Receiving touchdowns"),
    ],
  };
  COLS.TE = COLS.WR;
  const statCols = $derived(COLS[pos] ?? COLS.ALL);
  const consensusCol = $derived<Col>({ key: "consensus", label: fmtWord(rf), title: `ISAF Consensus, ${fmtWord(rf)}`, get: (x) => x.rk?.[rf]?.rank ?? null });
  const textCols = ["name", "school"];
  const sortKey = $derived.by(() => {
    const s = p("sort");
    return s && (s === "consensus" || textCols.includes(s) || statCols.some((c) => c.key === s)) ? s : "consensus";
  });
  // numbers sort high-first by default (more yards on top), ranks and names low-first
  const naturalDir = (key: string) => (key === "consensus" || textCols.includes(key) ? 1 : -1);
  const exploreDir = $derived(p("dir") === "desc" ? -1 : p("dir") === "asc" ? 1 : naturalDir(sortKey));
  const exploreRows = $derived.by(() => {
    const list = (d?.rows ?? []).filter(keep);
    if (textCols.includes(sortKey)) {
      const k = sortKey as "name" | "school";
      return list.sort((a, b) => (a[k] ?? "").localeCompare(b[k] ?? "") * exploreDir || a.name.localeCompare(b.name));
    }
    const col = sortKey === "consensus" ? consensusCol : (statCols.find((c) => c.key === sortKey) ?? consensusCol);
    return list.sort((a, b) => cmp(col.get(a), col.get(b), exploreDir, a, b));
  });
  const sortExplore = (key: string) => {
    if (key === sortKey) setParams({ dir: exploreDir === naturalDir(key) ? (naturalDir(key) === 1 ? "desc" : "asc") : null, n: null });
    else setParams({ sort: key === "consensus" ? null : key, dir: null, n: null });
  };
  const PAGE = 50;
  const exploreN = $derived(Math.max(PAGE, Math.min(5000, Number(p("n")) || PAGE)));
  const exploreShown = $derived(exploreRows.slice(0, exploreN));
  const ariaSort = (on: boolean, sign: number) => (on ? (sign === 1 ? "ascending" : "descending") : undefined);

  // ---- ISAF Scouting Board: the editor's ranks, in order
  const scoutRows = $derived((d?.rows ?? []).filter((x) => x.our_rank !== null && keep(x)).sort((a, b) => (a.our_rank ?? 0) - (b.our_rank ?? 0)));

  // ---- a prospect's own page
  const slug = (s: string) =>
    s
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/['’`.]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
  const href = (x: Prospect) =>
    x.athlete_id && x.on_board !== false && cy ? `/prospects/${cy}/${x.athlete_id}${slug(x.name) ? `-${slug(x.name)}` : ""}` : `/prospects?${new URLSearchParams({ ...(cy ? { class: String(cy) } : {}), player: x.id ?? "" })}`;
  // ---- DY-8b round 3: his footage in the Film Room, by canonical id (class:athlete); a row with no athlete id has none
  const filmHref = (x: Prospect) => (cy && x.athlete_id && /^[0-9A-Za-z]{1,20}$/.test(x.athlete_id) ? `/film?level=college&player=${cy}:${x.athlete_id}` : null);
  const openId = $derived(p("player"));
  const open = $derived(openId ? ((d?.rows ?? []).find((x) => (x.id ?? x.athlete_id) === openId) ?? null) : null);
  const go = (x: Prospect, e: MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    navigate(href(x));
  };
  // the board he came from (its filters and scroll), else the class's board as a new entry: Back returns to the profile
  const toBoard = () => ((history.state?.depth ?? 0) > 0 ? back("/prospects") : navigate(`/prospects${cy ? `?class=${cy}` : ""}`));
  // ISAF build review §2: the profile names the tab while it is open; leaving it (the board, another screen) drops it
  $effect(() => (open ? setPageTitle(`${open.name}, ${open.position}, ${open.school ?? ""} — ${cy} Rookie Big Board`) : undefined));

  // ---- words
  const n0 = (v: number | null | undefined, digits = 0) =>
    v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits });
  /** the season in a few words; a number we do not have is left out */
  const keyLine = (x: Prospect) => {
    if (x.on_board === false || x.games === null) return "No college line in our files";
    const words = (...parts: [number | null, string][]) => parts.filter(([v]) => v !== null).map(([v, w]) => `${n0(v)} ${w}`).join(" · ");
    if (x.position === "QB") return words([x.pass_yds, "pass yds"], [x.pass_td, "TD"], [x.pass_int, "INT"], [(x.rush_yds ?? 0) >= 300 ? x.rush_yds : null, "rush yds"]);
    if (x.position === "RB") return words([x.rush_yds, "rush yds"], [x.rush_td, "TD"], [x.rec || null, "rec"]);
    return words([x.rec, "rec"], [x.rec_yds, "yds"], [x.rec_td, "TD"]);
  };
  const sub = (x: Prospect) => [x.school, x.year_word].filter(Boolean).join(" · ");
  const countWords = $derived.by(() => {
    if (mode === "board") {
      const what = scope === "ranked" ? "every ranked prospect" : `the top ${scope}`;
      const by = src.kind === "nfl" ? `${src.source?.name} NFL Draft big board (a real-draft projection, not a fantasy ranking)` : `${src.label}, ${fmtWord(rf)}`;
      return `${boardRows.length} shown · ${what} by ${by}${pos !== "ALL" ? ` · ${pos}s keep their overall rank` : ""}`;
    }
    if (mode === "explore") return `Showing ${Math.min(exploreN, exploreRows.length).toLocaleString()} of ${exploreRows.length.toLocaleString()} prospects`;
    return `${scoutRows.length} ranked by the ISAF editor`;
  });
</script>

{#snippet rankHead(label: string, key: string, title: string, nfl = false)}
  <th class="py-2 pr-3 text-right {nfl ? 'italic' : ''}" scope="col" aria-sort={ariaSort(src.key === key, dir)} title={title}>
    <button type="button" class="ll-label ll-hit whitespace-nowrap hover:text-ink {src.key === key ? 'text-ink' : ''}" data-testid={`sort-${key}`} onclick={() => sortRank(key)}
      >{label}{src.key === key ? (dir === 1 ? " ↑" : " ↓") : ""}</button
    >
  </th>
{/snippet}

{#snippet player(x: Prospect)}
  <span class="flex min-w-0 items-center gap-1.5">
    <a href={href(x)} class="flex min-w-0 items-center gap-2.5 rounded-sm focus-visible:outline-2 focus-visible:outline-accent" data-testid="pr-link" onclick={(e) => go(x, e)}>
      <Headshot url={x.headshot_url} name={x.name} size={32} />
      <span class="min-w-0">
        <span class="block truncate font-semibold text-ink hover:underline">{x.name}</span>
        <span class="block truncate text-xs text-ink-3">{sub(x) || "—"}</span>
      </span>
    </a>
    <span class="shrink-0 sm:hidden">{@render tape(x, "pr-tape-phone")}</span>
  </span>
{/snippet}

<!-- ---- DY-8b round 3: the film indicator is a way in — ▶ opens this prospect's footage in the Film Room (his canonical
     id: CLASS:ATHLETE); Back returns to the board as it was (its format, filters and scroll are in its URL / entry) -->
{#snippet tape(x: Prospect, testid = "pr-tape")}
  {#if hasFilm(x)}
    {@const fh = filmHref(x)}
    {#if fh}
      <a href={fh} class="inline-flex min-h-8 min-w-8 items-center justify-center rounded-sm text-accent hover:underline focus-visible:outline-2 focus-visible:outline-accent" title={filmTitle(x)} data-testid={testid}
        >▶<span class="sr-only"> Film of {x.name}</span></a
      >
    {:else}
      <span class="text-accent" title="Film available" data-testid={testid}>▶<span class="sr-only">Film available</span></span>
    {/if}
  {/if}
{/snippet}

<main class="space-y-4" data-testid="prospects">
  {#if open && cy}
    <ProspectProfile x={open} classYear={cy} {rk} {rf} {onauth} onback={toBoard} />
  {:else}
    <header class="flex flex-wrap items-end justify-between gap-x-6 gap-y-2" data-testid="prospects-head">
      <div class="min-w-0">
        {#if !ui.next}<p class="ll-label">Research · Prospects</p>{/if}
        <h1 class="text-2xl leading-tight font-bold text-ink sm:text-3xl" data-testid="prospects-title">{cy ? `${cy} Rookie Big Board` : "Rookie Big Board"}</h1>
        <p class="mt-1 text-sm text-ink-2" data-testid="prospects-answer">
          {#if d && !d.available}{d.words}{:else if ui.next && rk}{rk.ranked?.[rf] ?? 0} ranked for {fmtWord(rf)} from {contributing.length} sources, updated {rk.snapshot_words}.{:else}Explore dynasty rookie rankings, college production, prospect comparisons and game film.{/if}
        </p>
      </div>
      {#if ready && d && !(ui.next && rk)}
        <dl class="grid w-full grid-cols-3 gap-x-4 text-sm sm:flex sm:w-auto sm:gap-x-6" data-testid="prospects-tiles">
          {#if rk}
            <div data-testid="tile-ranked"><dt class="ll-label">Ranked prospects</dt><dd class="tabnum text-base font-bold text-ink sm:text-lg">{rk.ranked?.[rf] ?? 0} <span class="text-xs font-semibold text-ink-3">{fmtWord(rf)}</span></dd></div>
            <div data-testid="tile-sources"><dt class="ll-label">Ranking sources</dt><dd class="tabnum text-base font-bold text-ink sm:text-lg">{contributing.length}</dd></div>
            <div data-testid="tile-updated"><dt class="ll-label">Rankings updated</dt><dd class="text-base font-bold text-ink sm:text-lg">{rk.snapshot_words}</dd></div>
          {:else}
            <div data-testid="tile-board"><dt class="ll-label">College prospects</dt><dd class="tabnum text-lg font-bold text-ink">{d.total}</dd></div>
            <div data-testid="tile-updated"><dt class="ll-label">Stats updated</dt><dd class="text-lg font-bold text-ink">{d.seeded_words ?? "—"}</dd></div>
          {/if}
        </dl>
      {/if}
    </header>

    {#if r.failure}
      <ErrorCard failure={r.failure} onretry={() => r.load(path, onauth)} />
    {:else if d && !d.available}
      <p class="rounded-lg border border-line bg-surface p-4 text-sm text-ink-2" data-testid="prospects-unavailable">
        {#if d.reason === "empty"}
          {#each cl.data?.classes ?? [] as c (c)}<a class="ll-link mr-3" href={`/prospects?class=${c}`} data-testid="prospects-class-link">The {c} class ›</a>{:else}The board fills in once the season's statistics are read.{/each}
        {:else}The prospect board is not available right now. Try again in a few minutes.{/if}
      </p>
    {:else if !ready}
      <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-12"></div><div class="ll-skel h-96"></div></div>
    {:else if d}
      {#if openId && !open}
        <p class="rounded-lg border border-line bg-surface p-3 text-sm text-ink-2" data-testid="pr-missing">
          That prospect is not in the {cy} class. <button type="button" class="ll-link" onclick={() => setParams({ player: null })}>Back to the board</button>
        </p>
      {/if}
      <!-- the controls: mode, class, format, source, position, search; the rest under Filters -->
      <section class="space-y-3 rounded-lg border border-line bg-surface p-3" aria-label="Board controls" data-testid="prospects-controls">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Tabs items={MODES} current={mode} size="sm" label="Research mode" testid="prospects-mode" onpick={(k) => setParams({ mode: k === (rk ? "board" : "explore") ? null : k, sort: null, dir: null, n: null })} />
          <div class="ml-auto flex flex-wrap items-center gap-2">
            {#if (d.classes ?? []).length > 1}
              <label class="sr-only" for="prospects-class">Draft class</label>
              <select id="prospects-class" class="h-9 rounded-md border border-line bg-page px-2 text-sm text-ink" data-testid="prospects-class" value={String(cy)} onchange={(e) => setParams({ class: (e.currentTarget as HTMLSelectElement).value })}>
                {#each d.classes ?? [] as c (c)}<option value={String(c)}>{c} class</option>{/each}
              </select>
            {/if}
            {#if rk && mode !== "scouting"}
              <div class="flex items-center gap-2" role="group" aria-label="League format" data-testid="prospects-format">
                <span class="text-xs font-semibold text-ink-3">League format</span>
                <div class="inline-flex rounded-md border border-line-strong p-0.5">
                  {#each [{ key: "1qb", label: "1QB" }, { key: "superflex", label: "Superflex" }] as f (f.key)}
                    <button
                      type="button"
                      class="min-h-8 rounded px-3 text-sm font-semibold {rf === f.key ? 'bg-accent text-page' : 'text-ink-2 hover:text-ink'}"
                      aria-pressed={rf === f.key}
                      data-testid={`prospects-format-${f.key}`}
                      onclick={() => setParams({ format: f.key })}>{f.label}</button
                    >
                  {/each}
                </div>
              </div>
            {/if}
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
          {#if mode === "board" && SRCS.length > 1}
            <div class="flex items-center gap-2">
              <label class="text-xs font-semibold text-ink-3" for="prospects-source">Ranking</label>
              <select id="prospects-source" class="h-9 rounded-md border border-line bg-page px-2 text-sm text-ink" data-testid="prospects-source" value={src.key} onchange={(e) => setSource((e.currentTarget as HTMLSelectElement).value)}>
                {#each SRCS as s (s.key)}<option value={s.key}>{s.label}</option>{/each}
              </select>
            </div>
          {/if}
          <Chips items={POSITIONS} current={pos} label="Position" testid="prospects-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, n: null, ...(mode === "explore" ? { sort: null, dir: null } : {}) })} />
          <div class="relative min-w-[12rem] flex-1 sm:max-w-xs">
            <label class="sr-only" for="prospects-q">Search players or schools</label>
            <input
              id="prospects-q"
              type="search"
              placeholder="Search players or schools"
              class="h-9 w-full rounded-md border border-line bg-page px-3 text-base text-ink placeholder:text-ink-3 sm:text-sm"
              data-testid="prospects-search"
              value={q}
              oninput={(e) => setParams({ q: (e.currentTarget as HTMLInputElement).value || null, n: null })}
            />
          </div>
          <button
            type="button"
            class="h-9 rounded-md border border-line-strong px-3 text-sm font-semibold text-ink-2 hover:text-ink"
            aria-expanded={filtersOpen}
            aria-controls="prospects-filters"
            data-testid="prospects-filters-toggle"
            onclick={() => (filtersOpen = !filtersOpen)}>Filters{secondary ? ` (${secondary})` : ""}</button
          >
          {#if anyFilter}<button type="button" class="text-sm font-semibold text-accent hover:underline" data-testid="prospects-reset" onclick={reset}>Reset</button>{/if}
        </div>
        {#if filtersOpen}
          <div id="prospects-filters" class="flex flex-wrap gap-x-6 gap-y-3 border-t border-line pt-3" data-testid="prospects-filters">
            {#if mode === "board"}
              <div><div class="ll-label mb-1">Show</div><Chips items={SCOPES} current={scope} label="Show" testid="prospects-show" onpick={(k) => setParams({ show: k === "50" ? null : k })} /></div>
            {/if}
            <div>
              <div class="ll-label mb-1">Level</div>
              <Chips items={[{ key: "all", label: "All" }, { key: "FBS", label: "FBS" }, { key: "FCS", label: "FCS" }]} current={level} label="Level" testid="prospects-level" onpick={(k) => setParams({ level: k === "all" ? null : k, n: null })} />
            </div>
            <div>
              <div class="ll-label mb-1">Eligibility</div>
              <Chips
                items={[{ key: "all", label: "All" }, { key: "yes", label: "Eligible" }, { key: "redshirt", label: "If redshirted" }]}
                current={elig}
                label="Eligibility"
                testid="prospects-elig"
                onpick={(k) => setParams({ elig: k === "all" ? null : k, n: null })}
              />
            </div>
            <label class="flex items-center gap-2 self-end pb-1 text-sm text-ink-2">
              <input type="checkbox" checked={filmOnly} data-testid="prospects-film-only" onchange={(e) => setParams({ film: (e.currentTarget as HTMLInputElement).checked ? "1" : null, n: null })} />
              With film only
            </label>
          </div>
        {/if}
      </section>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-sm text-ink-2" data-testid="prospects-count">{countWords}</p>
        {#if mode === "board" && (provCols.length || nflCol)}
          <label class="flex items-center gap-2 text-sm text-ink-2">
            <input type="checkbox" checked={compare} data-testid="prospects-compare-toggle" onchange={(e) => setParams({ compare: (e.currentTarget as HTMLInputElement).checked ? "1" : null })} />
            Compare sources
          </label>
        {/if}
      </div>

      {#if mode === "board"}
        <div class="-mx-1 overflow-x-auto px-1" data-testid="prospects-board">
          <table class="w-full text-sm">
            <caption class="sr-only">{cy} rookie rankings by {src.label}, {fmtWord(rf)}</caption>
            <thead>
              <tr class="border-b border-line-strong text-left">
                {@render rankHead("Rank", src.key, `${src.label} rank, ${fmtWord(rf)}; click to reverse`, src.kind === "nfl")}
                <th class="ll-label py-2 pr-3" scope="col">Prospect</th>
                <th class="ll-label py-2 pr-3" scope="col">Pos</th>
                <th class="ll-label py-2 pr-3 text-right" scope="col" title={`ISAF Consensus in ${fmtWord(other)}`}>
                  <button type="button" class="ll-label ll-hit hover:text-ink" data-testid="sort-other-format" onclick={() => setParams({ format: other })}>{fmtWord(other)}</button>
                </th>
                {#if compare}
                  {#if src.key !== "consensus"}{@render rankHead("ISAF", "consensus", "ISAF Consensus")}{/if}
                  {#each provCols.filter((c) => c.key !== src.key) as c (c.key)}{@render rankHead(c.label, c.key, `${c.label}, ${fmtWord(rf)}`)}{/each}
                  {#if nflCol && nflCol.key !== src.key}{@render rankHead("NFL Draft", nflCol.key, `${nflCol.source?.name}: NFL draft prospect rank (not fantasy; never in the consensus)`, true)}{/if}
                  {#if hasRange}<th class="ll-label hidden py-2 pr-3 text-right sm:table-cell" scope="col" title="Best and worst rank among the sources that rank him">Range</th>{/if}
                {/if}
                <th class="ll-label hidden py-2 pr-3 text-right sm:table-cell" scope="col" title={`Sources that rank him in ${fmtWord(rf)}`}>Sources</th>
                <th class="ll-label hidden py-2 pr-3 md:table-cell" scope="col">Last college season</th>
                <th class="ll-label hidden py-2 text-center sm:table-cell" scope="col">Film</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              {#each boardRows as e (e.x.id ?? e.x.athlete_id)}
                {@const x = e.x}
                {@const c = x.rk?.[rf]}
                <tr class="hover:bg-sunken/50" data-testid="pr-row" data-tape={hasFilm(x) ? "1" : undefined}>
                  <td class="tabnum py-2 pr-3 text-right text-base font-bold {src.kind === 'nfl' ? 'text-ink-2 italic' : 'text-accent'}" data-testid="pr-rank">{e.n}</td>
                  <td class="max-w-[16rem] py-2 pr-3">{@render player(x)}</td>
                  <td class="py-2 pr-3"><PosBadge pos={x.position} /></td>
                  <td class="tabnum py-2 pr-3 text-right text-ink-2" data-testid="pr-other">{x.rk?.[other]?.rank ?? "—"}</td>
                  {#if compare}
                    {#if src.key !== "consensus"}<td class="tabnum py-2 pr-3 text-right text-ink-2">{c?.rank ?? "—"}</td>{/if}
                    {#each provCols.filter((pc) => pc.key !== src.key) as pc (pc.key)}<td class="tabnum py-2 pr-3 text-right text-ink-2">{x.rk?.src?.[pc.key]?.[rf] ?? "—"}</td>{/each}
                    {#if nflCol && nflCol.key !== src.key}<td class="tabnum py-2 pr-3 text-right text-ink-3 italic">{x.rk?.nfl ?? "—"}</td>{/if}
                    {#if hasRange}<td class="tabnum hidden py-2 pr-3 text-right text-ink-3 sm:table-cell">{c?.best != null ? `${c.best}–${c.worst}` : "—"}</td>{/if}
                  {/if}
                  <td class="tabnum hidden py-2 pr-3 text-right text-ink-3 sm:table-cell">{c?.rank ? `${c.n}/${c.of}` : "—"}</td>
                  <td class="hidden py-2 pr-3 text-xs text-ink-2 md:table-cell">{keyLine(x)}</td>
                  <td class="hidden py-2 text-center sm:table-cell">{@render tape(x)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
          {#if !boardRows.length}
            <p class="ll-empty py-6" data-testid="prospects-empty">
              No ranked prospect matches{q ? ` "${q}"` : ""}{pos !== "ALL" ? ` at ${pos}` : ""}.
              {#if scope !== "ranked"}<button type="button" class="ll-link" onclick={() => setParams({ show: "ranked" })}>Show every ranked prospect</button>{/if}
              {#if anyFilter}<button type="button" class="ll-link ml-2" onclick={reset}>Reset filters</button>{/if}
            </p>
          {/if}
        </div>
      {:else if mode === "explore"}
        <div class="-mx-1 overflow-x-auto px-1" data-testid="prospects-explorer">
          <table class="w-full text-sm">
            <caption class="sr-only">Every {cy} prospect in our files, sortable</caption>
            <thead>
              <tr class="border-b border-line-strong text-left">
                {#each [{ key: "name", label: "Prospect" }, { key: "school", label: "School" }] as t (t.key)}
                  <th class="py-2 pr-3 {t.key === 'school' ? 'hidden sm:table-cell' : 'sticky left-0 z-10 bg-page'}" scope="col" aria-sort={ariaSort(sortKey === t.key, exploreDir)}>
                    <button type="button" class="ll-label ll-hit whitespace-nowrap hover:text-ink {sortKey === t.key ? 'text-ink' : ''}" data-testid={`xsort-${t.key}`} onclick={() => sortExplore(t.key)}
                      >{t.label}{sortKey === t.key ? (exploreDir === 1 ? " ↑" : " ↓") : ""}</button
                    >
                  </th>
                {/each}
                <th class="ll-label py-2 pr-3" scope="col">Pos</th>
                {#if rk}
                  <th class="py-2 pr-3 text-right" scope="col" aria-sort={ariaSort(sortKey === "consensus", exploreDir)} title={consensusCol.title}>
                    <button type="button" class="ll-label ll-hit whitespace-nowrap hover:text-ink {sortKey === 'consensus' ? 'text-ink' : ''}" data-testid="xsort-consensus" onclick={() => sortExplore("consensus")}
                      >ISAF {rf === "1qb" ? "1QB" : "SF"}{sortKey === "consensus" ? (exploreDir === 1 ? " ↑" : " ↓") : ""}</button
                    >
                  </th>
                {/if}
                {#each statCols as c (c.key)}
                  <th class="py-2 pr-3 text-right" scope="col" aria-sort={ariaSort(sortKey === c.key, exploreDir)} title={c.title ?? c.label}>
                    <button type="button" class="ll-label ll-hit whitespace-nowrap hover:text-ink {sortKey === c.key ? 'text-ink' : ''}" data-testid={`xsort-${c.key}`} onclick={() => sortExplore(c.key)}
                      >{c.label}{sortKey === c.key ? (exploreDir === 1 ? " ↑" : " ↓") : ""}</button
                    >
                  </th>
                {/each}
                <th class="ll-label hidden py-2 text-center sm:table-cell" scope="col">Film</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              {#each exploreShown as x (x.id ?? x.athlete_id)}
                <tr class="hover:bg-sunken/50" data-testid="pr-row" data-tape={hasFilm(x) ? "1" : undefined}>
                  <td class="sticky left-0 z-10 max-w-[10rem] bg-page py-2 pr-3 sm:max-w-[15rem]">{@render player(x)}</td>
                  <td class="hidden py-2 pr-3 text-xs text-ink-2 sm:table-cell">{x.school ?? "—"}{x.level ? ` · ${x.level}` : ""}{x.eligible === "if redshirted" ? " · if redshirted" : ""}</td>
                  <td class="py-2 pr-3"><PosBadge pos={x.position} /></td>
                  {#if rk}<td class="tabnum py-2 pr-3 text-right font-semibold {x.rk?.[rf]?.rank ? 'text-accent' : 'text-ink-3'}">{x.rk?.[rf]?.rank ?? "—"}</td>{/if}
                  {#each statCols as c (c.key)}<td class="tabnum py-2 pr-3 text-right text-ink-2">{n0(c.get(x), c.digits ?? 0)}</td>{/each}
                  <td class="hidden py-2 text-center sm:table-cell">{@render tape(x)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
          {#if exploreRows.length > exploreShown.length}
            <button type="button" class="mt-3 h-10 rounded-md border border-line-strong px-4 text-sm font-semibold text-ink-2 hover:text-ink" data-testid="prospects-more" onclick={() => setParams({ n: String(exploreN + PAGE) })}
              >Show {Math.min(PAGE, exploreRows.length - exploreShown.length)} more</button
            >
          {:else if !exploreRows.length}
            <p class="ll-empty py-6" data-testid="prospects-empty">No prospect matches. {#if anyFilter}<button type="button" class="ll-link" onclick={reset}>Reset filters</button>{/if}</p>
          {/if}
          <p class="mt-2 text-xs text-ink-3">The {d.season} college season. Statistics describe production, not NFL talent; the Explorer has no ranking of its own.</p>
        </div>
      {:else}
        <div class="-mx-1 overflow-x-auto px-1" data-testid="prospects-scouting">
          <p class="mb-2 text-sm text-ink-2">Ranks, tiers and notes written by the ISAF editor{d.ranked_words ? ` (last change ${d.ranked_words})` : ""}. Separate from the ISAF Consensus: neither feeds the other.</p>
          <table class="w-full text-sm">
            <thead><tr class="border-b border-line-strong text-left"><th class="ll-label py-2 pr-3 text-right">#</th><th class="ll-label py-2 pr-3">Prospect</th><th class="ll-label py-2 pr-3">Pos</th><th class="ll-label py-2 pr-3">Tier</th><th class="ll-label hidden py-2 md:table-cell">Note</th></tr></thead>
            <tbody class="divide-y divide-line">
              {#each scoutRows as x (x.id ?? x.athlete_id)}
                <tr data-testid="pr-row">
                  <td class="tabnum py-2 pr-3 text-right font-bold text-accent">{x.our_rank}</td>
                  <td class="max-w-[16rem] py-2 pr-3">{@render player(x)}</td>
                  <td class="py-2 pr-3"><PosBadge pos={x.position} /></td>
                  <td class="py-2 pr-3 text-ink-2">{x.tier ?? "—"}</td>
                  <td class="hidden py-2 text-xs text-ink-2 md:table-cell">{x.notes ?? ""}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}

      <!-- methodology and attribution: one compact, expandable section below the board -->
      <details class="rounded-lg border border-line bg-surface" data-testid="prospects-method">
        <summary class="flex min-h-11 cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm font-semibold text-ink">
          <span>Methodology & sources</span>
          <span class="text-xs font-normal text-ink-3">{rk ? `Rankings collected ${rk.snapshot_words} · ` : ""}college statistics from {d.source.name}</span>
        </summary>
        <div class="grid gap-4 px-3 pb-3 text-sm text-ink-2 md:grid-cols-2">
          {#if rk}
            <div data-testid="prospects-sources">
              <h2 class="ll-label mb-1">ISAF Consensus</h2>
              <p>{rk.disclosure}</p>
              <ul class="mt-2 list-disc space-y-1 pl-5">
                {#each rk.method_words ?? [] as w (w)}<li>{w}</li>{/each}
              </ul>
              <h2 class="ll-label mt-3 mb-1">Sources</h2>
              <ul class="space-y-1" data-testid="prospects-source-list">
                {#each rk.sources ?? [] as s (s.source_id)}
                  <li>
                    {#if s.url}<a class="ll-link" href={s.url} rel="noopener" target="_blank">{s.name}</a>{:else}<span class="font-semibold text-ink">{s.name}</span>{/if}
                    <span class="text-ink-3"
                      >— {s.kind === "nfl_draft"
                        ? "NFL draft big board; shown beside the consensus, never in it"
                        : s.in_consensus.includes(rf) ? `in the ${fmtWord(rf)} consensus` : `publishes ${s.formats.map((f) => fmtWord(f as RankFormat)).join(" and ")} only; not in the ${fmtWord(rf)} consensus`}{s.shown ? "; ranks shown for comparison" : "; contributes to the consensus only"}</span
                    >
                  </li>
                {/each}
              </ul>
              <p class="mt-2 text-xs text-ink-3" data-testid="prospects-snapshot">
                Collected {rk.snapshot_words}, methodology {rk.methodology}: {rk.ranked?.superflex ?? 0} ranked in Superflex, {rk.ranked?.["1qb"] ?? 0} in 1QB. "—" means a source
                does not rank him, which is not the same as last.
              </p>
            </div>
          {/if}
          <div data-testid="prospects-howto">
            <h2 class="ll-label mb-1">College production</h2>
            <p>
              Every quarterback, running back, receiver and tight end who could enter the {cy} draft and produced in the {d.season} season. {d.source.attribution} (<a
                class="ll-link"
                href={d.source.url}
                rel="noopener"
                target="_blank">{d.source.name}</a
              >).
            </p>
            <ul class="mt-2 list-disc space-y-1 pl-5">
              <li>Production is volume, not talent, and is never used as a ranking.</li>
              <li>Each season line comes whole from box scores, else whole from play-by-play when a team's box scores are not all in our files; his page says which.</li>
              <li>"—" means we do not have the number: play-by-play that misses touchdowns shows none.</li>
              <li>Sophomores are listed because a redshirt sophomore may declare; the roster file does not say who redshirted.</li>
            </ul>
            {#if leagueFormat.from && !p("format")}<p class="mt-2 text-xs text-ink-3">Format set from your league {leagueFormat.from}.</p>{/if}
          </div>
        </div>
      </details>
    {/if}
  {/if}
</main>
