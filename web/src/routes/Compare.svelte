<script lang="ts">
  // Research · Compare (Wave G): two players side by side. It opens on your closest call this week (My Week's first
  // card), or the two best at a position; a search on each side picks anyone. The answer first (this week's
  // projections and the rest of the season), then the two cards, then paired bars (blue for the first, orange for the second,
  // the better number in bold): this week, the season, the last 3 games, usage, the rest of the season, the next 4
  // opponents. GET /api/compare (the same keys on both sides); the search runs on /api/players (already loaded).
  import { get, paths, peek, researchPaths, type Compare, type CompareSide, type MyWeek, type Players, type SeasonRow } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { ownerWord } from "../lib/research";
  import { Remote } from "../lib/remote.svelte";
  import { toCompare, toPlayers } from "../lib/shapes";
  import { route, setParams } from "../lib/router.svelte";
  import { fmt, teamLabel } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import MatchupEvidence from "../components/MatchupEvidence.svelte"; // ---- IF-3
  import PlayerCard from "../components/PlayerCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import ErrorCard from "../components/ErrorCard.svelte"; // ---- IH-1: the API down / a 500 / still waiting
  import StartAnswer from "../components/rankings/StartAnswer.svelte"; // ---- IP-2: "Who should I start?" first
  import { compareIds } from "../components/rankings/rank"; // ---- IP-2
  import { isRef, refLabel } from "../lib/refleague"; // ---- IP-2: the scoring's name while browsing
  import WeekSlider from "../components/stretch/WeekSlider.svelte"; // ---- JA-2: the weeks you choose (JA-1's control)
  import { rangeName, readStretch } from "../lib/stretch"; // ---- JA-2
  import { compareWeeksPath, type CompareWeeks } from "../lib/api"; // ---- JA-2
  import { columnLabels } from "../lib/personName"; // ---- ISAF B: "Wallace III", not "III"

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const pool = new Remote<Players>(toPlayers);
  const cmp = new Remote<Compare>(toCompare);
  $effect(() => pool.load(researchPaths.players(league), onauth));

  const ctx = $derived({ league, team });
  const leagueName = $derived(isRef(league) ? refLabel(league) : (options.find((o) => o.league_id === league)?.name ?? "this league")); // IP-2: browsing says the scoring
  const params = $derived(route.current.params);
  const a = $derived(params.get("a"));
  const b = $derived(params.get("b"));
  const startIds = $derived(compareIds(params)); // ---- IP-2: a, b and up to two more (c, d) from the rankings' picks
  // ---- JA-2 (Wave J-A): the two players' usage and production over the weeks chosen (URL window, weeks, vs), and with
  // a second stretch "his early weeks against his recent ones"; the forecasts above do not move with the weeks
  const stretch = $derived(readStretch(params));
  const wk = new Remote<CompareWeeks>();
  $effect(() => wk.load(a && b ? compareWeeksPath(league, a, b, params) : null, onauth, true));
  const wkThrough = $derived(Math.max(wk.data?.window.through_week ?? 1, 1));
  const wkFmt = (f: string, v: number | null | undefined) => (v === null || v === undefined ? "—" : f === "pct" ? fmt.pct(v, 1) : f === "int" ? String(Math.round(v)) : fmt.pts(v, 1));
  const wkChg = (f: string, x: number | null, y: number | null) => {
    if (x === null || y === null) return "—";
    const d = f === "pct" ? (x - y) * 100 : x - y;
    const t = `${d > 0 ? "+" : d < 0 ? "−" : "±"}${Math.abs(d).toFixed(f === "int" ? 0 : 1)}`;
    return f === "pct" ? `${t} pts` : t;
  };
  // ---- end JA-2

  // no pair in the URL: your closest call this week, else the two best at the most common position
  $effect(() => {
    if (a && b) return;
    const l = league;
    const t = team;
    let live = true; // CMP-1: an answer that lands after the screen is gone must not write players into another view
    const fallback = () => {
      const ps = pool.data?.players ?? [];
      const wr = ps.filter((p) => p.position === "WR");
      if (wr.length >= 2) setParams({ a: wr[0].gsis_id, b: wr[1].gsis_id });
    };
    if (t === null) return fallback();
    const path = paths.myWeek(l, t);
    const take = (d: MyWeek) => {
      if (!live) return;
      const card = d.cards.find((c) => c.gsis_id && c.alt_gsis_id);
      if (card && league === l) setParams({ a: card.gsis_id, b: card.alt_gsis_id });
      else fallback();
    };
    const hit = peek<MyWeek>(path);
    if (hit) take(hit);
    else
      get<MyWeek>(path)
        .then(take)
        .catch(() => live && fallback());
    return () => {
      live = false;
    };
  });
  $effect(() => cmp.load(a && b ? researchPaths.compare(league, a, b) : null, onauth, true));

  const A = $derived(cmp.data?.a ?? null);
  const B = $derived(cmp.data?.b ?? null);
  // the two sides wear the chart kit's first two series colors (blue, orange: a validated pair), not team colors:
  // two teams' colors can be the same, or read as good / bad (green vs red); the cards keep the team accents
  const colorA = "var(--ll-series-1)";
  const colorB = "var(--ll-div-hot)";
  // ---- ISAF B: one order (a, b, c, d) and one colour per place in it, on every section (StartAnswer's list too)
  const placeColors = [colorA, colorB, "var(--ll-accent)", "var(--ll-ink-3)"];
  const colorOfId = (g: string) => placeColors[startIds.indexOf(g)] ?? "var(--ll-ink-3)";
  // the narrow column headers: the surname with its suffix or particle whole, grown where two surnames are the same
  const abLabels = $derived(A && B ? columnLabels([A.player_name, B.player_name]) : ["", ""]);
  const wkLabels = $derived(wk.data ? columnLabels([wk.data.players[a ?? ""]?.name, wk.data.players[b ?? ""]?.name]) : ["", ""]);
  let called = $state(false); // "Who should I start?" made a call: the head's sentence of the two projections steps aside

  // ---- the search on each side
  let qa = $state("");
  let qb = $state("");
  const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[^a-z0-9 ]/g, "");
  const hits = (q: string): SeasonRow[] => {
    const n = norm(q.trim());
    if (n.length < 2) return [];
    return (pool.data?.players ?? []).filter((p) => norm(p.player_name).includes(n)).slice(0, 8);
  };
  function choose(side: "a" | "b", p: SeasonRow) {
    if (side === "a") qa = "";
    else qb = "";
    setParams({ [side]: p.gsis_id });
  }

  // ---- IP-2 (Wave I-P): a third and a fourth player for "Who should I start?" (c, d in the URL; the side-by-side stays a / b)
  let qx = $state("");
  const extraKeys = ["c", "d"] as const;
  const extras = $derived(extraKeys.map((k) => ({ k, g: params.get(k) })).filter((x): x is { k: "c" | "d"; g: string } => !!x.g && startIds.includes(x.g)));
  const nameOfId = (g: string) => (pool.data?.players ?? []).find((p) => p.gsis_id === g)?.player_name ?? g;
  function addExtra(p: SeasonRow) {
    qx = "";
    if (startIds.includes(p.gsis_id)) return;
    setParams({ [params.get("c") ? "d" : "c"]: p.gsis_id });
  }
  // ---- end IP-2

  type Pick = (s: CompareSide) => number | null | undefined;
  interface Pair {
    label: string;
    get: Pick;
    show: (v: number | null | undefined) => string;
    lowerIsBetter?: boolean;
    // ---- IF-4 (the decision-quality review: "Comparison bolds 'the better number' across RB and WR rows"): `points` =
    // a number that bears on the call whatever the positions (projected points, the range, points per game, the rest of
    // the season); the usage rows are bolded only between two players of the same position (more carries for an RB is
    // not a reason he beats a WR)
    points?: boolean;
  }
  const yards: Pick = (s) =>
    s.position === "QB" ? s.season_stats.passing_yards_pg : (s.season_stats.receiving_yards_pg ?? 0) + (s.season_stats.rushing_yards_pg ?? 0);
  const GROUPS: { title: string; pairs: Pair[] }[] = [
    {
      title: "This week",
      pairs: [
        { label: "Projected points this week", get: (s) => s.proj_points, show: (v) => fmt.pts(v), points: true },
        { label: "Low-end outcome (1 week in 10 below)", get: (s) => s.p10, show: (v) => fmt.pts(v), points: true },
        { label: "High-end outcome (1 week in 10 above)", get: (s) => s.p90, show: (v) => fmt.pts(v), points: true },
      ],
    },
    {
      title: "This season",
      pairs: [
        { label: "Points per game", get: (s) => s.season_stats.ppg, show: (v) => fmt.pts(v), points: true },
        { label: "Points suggested by his past opportunities", get: (s) => s.season_stats.xppg, show: (v) => fmt.pts(v), points: true },
        { label: "Targets per game", get: (s) => s.season_stats.targets_per_game, show: (v) => fmt.pts(v) },
        { label: "Carries per game", get: (s) => s.season_stats.carries_per_game, show: (v) => fmt.pts(v) },
        { label: "Yards per game", get: yards, show: (v) => fmt.pts(v) },
        { label: "Touchdowns per game", get: (s) => s.season_stats.tds_pg, show: (v) => fmt.pts(v, 2) },
      ],
    },
    {
      title: "Last 3 games",
      pairs: [
        { label: "Points per game", get: (s) => s.form.ppg_l3, show: (v) => fmt.pts(v), points: true },
        { label: "Share of team passes", get: (s) => s.form.target_share_l3, show: (v) => fmt.pct(v) },
        { label: "Carry share", get: (s) => s.form.carry_share_l3, show: (v) => fmt.pct(v) },
        { label: "Snaps", get: (s) => s.form.snap_pct_l3, show: (v) => fmt.pct(v) },
      ],
    },
    {
      title: "Usage this season",
      pairs: [
        { label: "Share of team passes", get: (s) => s.usage.target_share, show: (v) => fmt.pct(v) },
        { label: "Carry share", get: (s) => s.usage.carry_share, show: (v) => fmt.pct(v) },
        { label: "Air-yard share", get: (s) => s.usage.air_yards_share, show: (v) => fmt.pct(v) },
        { label: "First-read share", get: (s) => s.usage.first_read_target_share, show: (v) => fmt.pct(v) },
        { label: "Snaps", get: (s) => s.usage.snap_pct, show: (v) => fmt.pct(v) },
      ],
    },
    {
      title: "Rest of season",
      pairs: [
        { label: "Points", get: (s) => s.ros?.points, show: (v) => fmt.whole(v), points: true },
        { label: "Games", get: (s) => s.ros?.games, show: (v) => fmt.whole(v) },
        { label: "Rank at his position", get: (s) => s.ros?.pos_rank, show: (v) => (v == null ? "—" : `#${v}`), lowerIsBetter: true },
        { label: "Playoff weeks", get: (s) => s.ros?.playoff_points, show: (v) => fmt.whole(v), points: true },
        // ---- IN-2: browsing, the value in a typical league of the picked shape (absent on a real league: hidden)
        { label: "Value (a typical league)", get: (s) => s.ros_value, show: (v) => fmt.whole(v), points: true },
      ],
    },
  ];
  const shownPairs = (ps: Pair[]) => (A && B ? ps.filter((p) => (p.get(A) ?? 0) !== 0 || (p.get(B) ?? 0) !== 0) : []);
  // ---- IF-4: the dictionary's "Typical range" (was "most weeks"); bold only where it bears on the call (above); the
  // season and the last three games are one section when the season IS the last three games (the sample size once)
  const range = (s: CompareSide) => (s.p25 != null && s.p75 != null ? `Typical range ${fmt.whole(s.p25)}–${fmt.whole(s.p75)}` : "");
  const samePosition = $derived(!!A && !!B && A.position === B.position);
  const bolds = (p: Pair) => !!p.points || p.label === "Rank at his position" || samePosition;
  const games = (s: CompareSide) => s.season_stats.games_played ?? null;
  const sameWindow = $derived(!!A && !!B && [A, B].every((s) => games(s) !== null && (games(s) ?? 0) <= 3 && s.form.games_l3 === games(s)));
  const groupTitle = (t: string) => {
    if (!A || !B) return t;
    if (t === "This season") {
      const ga = games(A);
      const gb = games(B);
      const n = ga === gb ? (ga === null ? "" : ` (${ga} game${ga === 1 ? "" : "s"})`) : ` (${ga ?? "—"} and ${gb ?? "—"} games)`;
      return `${t}${n}`;
    }
    return t;
  };
  const shownGroups = $derived(sameWindow ? GROUPS.filter((g) => g.title !== "Last 3 games") : GROUPS);
  // ---- end IF-4
</script>

{#snippet picker(side: "a" | "b", label: string)}
  {@const q = side === "a" ? qa : qb}
  {@const hs = hits(q)}
  {@const g = side === "a" ? a : b}
  {@const now = g ? ((side === "a" ? A : B)?.gsis_id === g ? (side === "a" ? A : B)?.player_name : nameOfId(g)) : null}
  <div class="relative min-w-0">
    <!-- ---- ISAF B: who holds this side now, in its colour (the placeholder stays the action) -->
    <div class="mb-1 flex min-w-0 items-center gap-1.5 text-xs font-semibold text-ink-2" data-testid={`compare-now-${side}`}>
      <span class="h-2.5 w-2.5 shrink-0 rounded-full" style="background:{side === 'a' ? colorA : colorB}" aria-hidden="true"></span>
      <span class="truncate">{now ?? (side === "a" ? "First player" : "Second player")}</span>
    </div>
    <label class="sr-only" for={`ll-cmp-${side}`}>{label}{now ? ` in place of ${now}` : ""}</label>
    {#if side === "a"}
      <input id="ll-cmp-a" class="ll-input min-h-11 w-full py-1.5 text-sm" type="search" placeholder={label} autocomplete="off" bind:value={qa} data-testid="compare-search-a" />
    {:else}
      <input id="ll-cmp-b" class="ll-input min-h-11 w-full py-1.5 text-sm" type="search" placeholder={label} autocomplete="off" bind:value={qb} data-testid="compare-search-b" />
    {/if}
    {#if hs.length}
      <ul class="absolute inset-x-0 top-full z-20 mt-1 max-h-72 overflow-y-auto rounded-md border border-line bg-surface shadow-lg" data-testid={`compare-hits-${side}`}>
        {#each hs as h, ix (`${h.gsis_id}#${ix}`)}
          <li>
            <button type="button" class="block min-h-11 w-full px-3 py-2 text-left text-sm hover:bg-raised" onclick={() => choose(side, h)}>
              <span class="font-semibold">{h.player_name}</span> <span class="text-ink-3">{h.position} · {teamLabel(h.team) ?? "FA"}</span>
            </button>
          </li>
        {/each}
      </ul>
    {/if}
  </div>
{/snippet}

{#snippet pairRow(p: Pair)}
  {@const va = p.get(A!) ?? null}
  {@const vb = p.get(B!) ?? null}
  {@const top = Math.max(Math.abs(va ?? 0), Math.abs(vb ?? 0)) || 1}
  {@const aWins = bolds(p) && va !== null && vb !== null && va !== vb && (p.lowerIsBetter ? va < vb : va > vb)}
  {@const bWins = bolds(p) && va !== null && vb !== null && va !== vb && !aWins}
  <div class="py-2" data-testid="pair">
    <div class="mb-1 text-center text-xs font-semibold text-ink-3">{p.label}</div>
    <div class="grid grid-cols-2 items-center gap-2">
      <div class="flex items-center gap-2">
        <span class="tabnum w-12 shrink-0 text-right text-base {aWins ? 'font-extrabold text-ink' : 'text-ink-2'}" data-testid="pair-a">{p.show(va)}</span>
        <div class="relative h-2 flex-1 rounded-sm bg-sunken">
          {#if va !== null}<span class="absolute inset-y-0 right-0 rounded-l-sm" style="width:{p.lowerIsBetter ? 100 * (Math.min(va, vb ?? va) / Math.max(va, 1)) : (Math.abs(va) / top) * 100}%;background:{colorA}"></span>{/if}
        </div>
      </div>
      <div class="flex items-center gap-2">
        <div class="relative h-2 flex-1 rounded-sm bg-sunken">
          {#if vb !== null}<span class="absolute inset-y-0 left-0 rounded-r-sm" style="width:{p.lowerIsBetter ? 100 * (Math.min(vb, va ?? vb) / Math.max(vb, 1)) : (Math.abs(vb) / top) * 100}%;background:{colorB}"></span>{/if}
        </div>
        <span class="tabnum w-12 shrink-0 text-base {bWins ? 'font-extrabold text-ink' : 'text-ink-2'}" data-testid="pair-b">{p.show(vb)}</span>
      </div>
    </div>
  </div>
{/snippet}

<main class="space-y-4" data-testid="compare">
  <ScreenHead eyebrow="Research / Compare" title="Two players, side by side">
    {#snippet answer()}
      {#if A && B}
        {#if !called}<span data-testid="compare-answer"
          ><strong>{A.player_name} projects {fmt.pts(A.proj_points)}, {B.player_name} {fmt.pts(B.proj_points)}</strong> in week {A.week}{#if A.ros && B.ros}; rest
            of season {fmt.whole(A.ros.points)} vs {fmt.whole(B.ros.points)}{/if}, in {leagueName} scoring.</span
          >{/if}
        <!-- ---- IR-1 (Wave I-R): a player who cannot play: his status, its source and time, and why there is no number -->
        {#each [A, B] as S (S.gsis_id)}
          {#if S.availability?.cannot_play}<span class="mt-1 block text-sm font-semibold text-warn" data-testid="compare-out"
              >{S.player_name}: {S.availability.why} — {S.availability.out_indefinitely ? S.availability.ros_words : S.availability.week_words}</span
            >{/if}
        {/each}
      {:else if !a || !b}
        Pick two players.
      {/if}
    {/snippet}
  </ScreenHead>

  <!-- ---- IP-2 (Wave I-P): the question in the visitor's words, answered from both ranges (two to four players) -->
  <StartAnswer {league} ids={startIds} {onauth} testid="compare-start" oncalled={(v) => (called = v)} />
  <!-- ---- ISAF B: one selector for two to four players, in the screen's order (a, b, then c, d), each in its colour -->
  <section class="space-y-2" aria-label="Players to compare (two to four)" data-testid="compare-selector">
    <div class="grid grid-cols-2 gap-2" data-testid="compare-pickers">
      {@render picker("a", "Choose a player")}
      {@render picker("b", "Choose a player")}
    </div>
    {#if a && b}
      {@const xs = hits(qx)}
      <div class="flex flex-wrap items-center gap-2" data-testid="compare-extra">
        {#each extras as x (x.k)}
          <span class="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-line-strong pl-3 text-sm font-semibold" data-testid="compare-extra-chip">
            <span class="h-2.5 w-2.5 shrink-0 rounded-full" style="background:{colorOfId(x.g)}" aria-hidden="true"></span>
            {nameOfId(x.g)}
            <button type="button" class="grid h-11 w-11 place-items-center rounded-full text-ink-3 hover:text-ink" aria-label={`Take ${nameOfId(x.g)} out`} onclick={() => setParams({ [x.k]: null })}>×</button>
          </span>
        {/each}
        {#if startIds.length < 4}
          <div class="relative min-w-0 flex-1 basis-48">
            <label class="sr-only" for="ll-cmp-x">Add a player to who should I start</label>
            <input id="ll-cmp-x" class="ll-input min-h-11 w-full py-1.5 text-sm" type="search" autocomplete="off" placeholder={startIds.length === 2 ? "Add a third player" : "Add a fourth player"} bind:value={qx} data-testid="compare-search-x" />
            {#if xs.length}
              <ul class="absolute inset-x-0 top-full z-20 mt-1 max-h-72 overflow-y-auto rounded-md border border-line bg-surface shadow-lg" data-testid="compare-hits-x">
                {#each xs as h, ix (`${h.gsis_id}#${ix}`)}
                  <li>
                    <button type="button" class="block min-h-11 w-full px-3 py-2 text-left text-sm hover:bg-raised" onclick={() => addExtra(h)}>
                      <span class="font-semibold">{h.player_name}</span> <span class="text-ink-3">{h.position} · {teamLabel(h.team) ?? "FA"}</span>
                    </button>
                  </li>
                {/each}
              </ul>
            {/if}
          </div>
        {/if}
      </div>
    {/if}
  </section>
  <!-- ---- end ISAF B / IP-2 -->

  {#if cmp.error}
    <!-- ---- IH-1: a card with Try again for the API down / a 500 / Sleeper; a 404's own words stay a plain line -->
    {#if cmp.failure && cmp.failure.kind !== "notfound" && cmp.failure.kind !== "other"}<ErrorCard failure={cmp.failure} onretry={() => cmp.retry()} />{:else}<p class="ll-error">{cmp.error}</p>{/if}
  {:else if cmp.failure?.kind === "slow"}
    <ErrorCard failure={cmp.failure} onretry={() => cmp.retry()} /><!-- ---- IH-1: still waiting after 25 s -->
  {:else if !A || !B}
    <div class="grid grid-cols-2 gap-2" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-52"></div><div class="ll-skel h-52"></div></div>
  {:else}
    <div class="grid grid-cols-2 gap-2 sm:gap-4" class:opacity-60={cmp.loading}>
      {#each [A, B] as s, i (i)}
        <div class="space-y-1">
          <div class="h-1 rounded-full" style="background:{i === 0 ? colorA : colorB}" aria-hidden="true"></div><!-- ---- ISAF B: the side's colour -->
          <PlayerCard
            player={s}
            number={fmt.pts(s.proj_points)}
            numberLabel={`Week ${s.week}`}
            context={ownerWord(s, team)}
            href={withContext(`/player/${s.gsis_id}`, ctx)}
            stacked
            testid={`compare-card-${i === 0 ? "a" : "b"}`}
          />
          <p class="text-center text-xs leading-snug text-ink-3">
            {range(s)}{#if s.opponent}{range(s) ? " · " : ""}{s.next4.find((w) => w.week === s.week)?.is_home === false ? "at" : "vs"} {teamLabel(s.opponent)}{s.opp_rank ? ` (#${s.opp_rank} vs ${s.position})` : ""}{/if}{#if s.matchup_evidence?.matchup_uncertain}<span class="ml-1 font-semibold text-warn" data-testid="compare-corners-changed"
                >· corners changed</span
              >{/if}
          </p>
        </div>
      {/each}
    </div>


    <!-- ---- JA-2: over the weeks you pick (history), and against other weeks -->
    <Card title={wk.data?.vs ? "His early weeks against his recent ones" : "Over the weeks you pick"} testid="compare-weeks">
      <div class="space-y-3">
        {#if wk.data}
          <WeekSlider first={1} last={wkThrough} {stretch} onchange={(k) => setParams(k)} />
          <table class="tabnum w-full text-sm" data-testid="compare-weeks-table">
            <thead>
              <tr class="ll-label text-left">
                <th class="py-1 font-semibold">{wk.data.window.label}{wk.data.vs ? ` · against ${rangeName(wk.data.vs.weeks ?? [1, 1])}` : ""}</th>
                {#each [a, b] as g, i (i)}
                  <th class="py-1 pl-3 text-right font-semibold whitespace-nowrap" style="color:{i === 0 ? colorA : colorB}" data-testid="compare-weeks-head" title={wk.data.players[g ?? ""]?.name ?? undefined}>{wkLabels[i]}</th>
                {/each}
              </tr>
            </thead>
            <tbody>
              {#each wk.data.rows as row (row.id)}
                <tr class="border-t border-line" data-testid="compare-weeks-row" data-row={row.id}>
                  <td class="py-1.5 pr-2">{row.label}</td>
                  {#each [row.a, row.b] as cell, i (i)}
                    <td class="py-1.5 text-right" data-side={i === 0 ? "a" : "b"}
                      >{wkFmt(row.format, cell.a)}{#if wk.data.vs}<span class="block text-xs text-ink-2" data-testid="compare-weeks-chg"
                          >{wkChg(row.format, cell.a, cell.b)} · B {wkFmt(row.format, cell.b)}</span
                        >{/if}</td
                    >
                  {/each}
                </tr>
              {/each}
            </tbody>
          </table>
          <p class="text-xs text-ink-3" data-testid="compare-weeks-note">{wk.data.note}</p>
        {:else if wk.error}
          <p class="text-sm text-ink-2">{wk.error}</p>
        {:else}
          <div class="ll-skel h-24"></div>
        {/if}
      </div>
    </Card>
    <p class="text-center text-sm text-ink-2" data-testid="compare-forecast-note">This week, the next 4 weeks and the rest of the season are forecasts, not history: they do not change with the weeks you pick.</p>
    <!-- ---- end JA-2 -->
    <div class="flex flex-wrap items-center justify-center gap-x-5 gap-y-1 text-sm text-ink-2" data-testid="compare-legend">
      <span class="inline-flex items-center gap-1.5"><span class="h-2 w-4 rounded-sm" style="background:{colorA}"></span>{A.player_name}</span>
      <span class="inline-flex items-center gap-1.5"><span class="h-2 w-4 rounded-sm" style="background:{colorB}"></span>{B.player_name}</span>
      <span class="text-ink-3" data-testid="compare-bold-rule"
        >{samePosition ? "the better number in bold" : "bold: the better number in points (usage is not compared across positions)"}</span
      >
    </div>
    <div class="grid grid-cols-1 gap-3 wide:grid-cols-2">
      {#each shownGroups as g (g.title)}
        {@const ps = shownPairs(g.pairs)}
        {#if ps.length}
          <Card title={groupTitle(g.title)} testid="compare-group">
            <div class="divide-y divide-line">{#each ps as p (p.label)}{@render pairRow(p)}{/each}</div>
          </Card>
        {/if}
      {/each}
      <Card title="The next 4 weeks" testid="compare-next">
        <table class="tabnum w-full text-sm">
          <thead><tr class="ll-label text-left"><th class="py-1 font-semibold">Week</th><th class="py-1 font-semibold whitespace-nowrap" style="color:{colorA}" data-testid="compare-next-head" title={A.player_name}>{abLabels[0]}</th><th class="py-1 font-semibold whitespace-nowrap" style="color:{colorB}" data-testid="compare-next-head" title={B.player_name}>{abLabels[1]}</th></tr></thead>
          <tbody>
            {#each A.next4 as w, i (`${w.week}#${i}`)}
              {@const o = B.next4[i]}
              <tr class="border-t border-line">
                <td class="py-1.5">{w.week}</td>
                <td class="py-1.5">{w.opponent ? `${w.is_home ? "vs" : "at"} ${teamLabel(w.opponent)}` : "bye"}{w.opp_rank ? ` #${w.opp_rank}` : ""}</td>
                <td class="py-1.5">{o?.opponent ? `${o.is_home ? "vs" : "at"} ${teamLabel(o.opponent)}` : "bye"}{o?.opp_rank ? ` #${o.opp_rank}` : ""}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        <p class="mt-2 text-xs text-ink-3">#1 = the defense that gives up the most to his position (the matchup you want).</p>
      </Card>
    </div>
    <!-- ---- IF-3 (ISAF B: after the numbers, so the weeks you pick come first): the matchup evidence, both sides: the history, what changed in the defense, what it means this week -->
    {#if A.matchup_evidence || B.matchup_evidence}
      <Card title="The matchups this week" testid="compare-evidence">
        <div class="grid grid-cols-1 gap-4 wide:grid-cols-2">
          {#each [A, B] as s, i (i)}
            {#if s.matchup_evidence}
              <div class="border-l-4 pl-3" style="border-color:{i === 0 ? colorA : colorB}">
                <MatchupEvidence ev={s.matchup_evidence} who={s.player_name} testid={`compare-evidence-${i === 0 ? "a" : "b"}`} />
              </div>
            {/if}
          {/each}
        </div>
      </Card>
    {/if}
    <!-- ---- end IF-3 -->
  {/if}
</main>
