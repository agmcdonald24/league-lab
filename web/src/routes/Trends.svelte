<script lang="ts">
  // Research · Trends (Wave G; IA-1's words): below and above expectation. The answer first — who scores below what his
  // work is worth and who scores above it, with the reason — then every player as a row with his gap as a bar (actual minus expected
  // points per game, this league's scoring), his work per game under it (IA-1: targets and carries, last 3 and the season,
  // snaps, expected and actual points) and the reason in a sentence; filters for the view, the position and whose players. From 1024 px the
  // picked player's detail sits on the right: his card, the two numbers as bars, his role alert, his last 3 games, his
  // points by week. GET /api/trends (mart_player_trend_tags + actual vs expected + role alerts).
  import { ui } from "../lib/ui.svelte"; // ---- UX-1
  import { researchPaths, type TrendsGraded, type TrendRow } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { expectLine, gapGames, gapWords, l3Season, NEAR, ownerWord, shownGap, TREND_HOWTO_GAP, whoFilter, type Who } from "../lib/research";
  import { isRef, refScoringLabel } from "../lib/refleague";
  import { Remote } from "../lib/remote.svelte";
  import { toTrends } from "../lib/shapes";
  import { openPane } from "../lib/pane.svelte"; // ---- IB-1: on a phone a row opens the research pane (the sheet)
  import { route, setParams } from "../lib/router.svelte";
  import { fmt, SERIES } from "../lib/theme";
  import Bar from "../components/Bar.svelte";
  import Card from "../components/Card.svelte";
  import Chips from "../components/Chips.svelte";
  import Expander from "../components/Expander.svelte";
  import GameLog from "../components/GameLog.svelte";
  import ListDetail from "../components/ListDetail.svelte";
  import Md from "../components/Md.svelte";
  import PlayerCard from "../components/PlayerCard.svelte";
  import PlayerRow from "../components/PlayerRow.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import ErrorCard from "../components/ErrorCard.svelte"; // ---- IH-1: the API down / a 500 / still waiting
  import StatTile from "../components/StatTile.svelte";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const r = new Remote<TrendsGraded>(toTrends);
  // ---- IP-3 (Wave I-P): what the tag has meant for the next game (the record's grade; absent without the record)
  const graded = $derived(r.data?.record?.graded ? r.data.record : null);
  $effect(() => r.load(researchPaths.trends(league), onauth));

  const ctx = $derived({ league, team });
  const leagueName = $derived(isRef(league) ? refScoringLabel(league) : (options.find((o) => o.league_id === league)?.name ?? r.data?.league_name ?? "your league's"));
  const params = $derived(route.current.params);
  const view = $derived((["all", "due", "hot"].includes(params.get("view") ?? "") ? params.get("view") : "all") as "all" | "due" | "hot");
  const position = $derived(["QB", "RB", "WR", "TE"].includes((params.get("position") ?? "").toUpperCase()) ? params.get("position")!.toUpperCase() : "ALL");
  // no rosters under a reference scoring: nobody is "yours" and nobody is a free agent
  const owned = $derived(!isRef(league));
  const who = $derived((owned && ["all", "mine", "fa"].includes(params.get("who") ?? "") ? params.get("who") : "all") as Who);
  let more = $state(false);

  const pool = $derived((r.data?.players ?? []).filter((p) => p.gap !== null && (position === "ALL" || p.position === position) && whoFilter(who, team)(p)));
  const rows = $derived.by(() => {
    const xs = pool.filter((p) => (view === "due" ? p.gap! < -NEAR : view === "hot" ? p.gap! > NEAR : true));
    return [...xs].sort((a, b) => (view === "due" ? a.gap! - b.gap! : view === "hot" ? b.gap! - a.gap! : Math.abs(b.gap!) - Math.abs(a.gap!)));
  });
  const shown = $derived(more ? rows : rows.slice(0, 30));
  const due = $derived(pool.filter((p) => p.gap! < -NEAR).sort((a, b) => a.gap! - b.gap!)[0] ?? null);
  const hot = $derived(pool.filter((p) => p.gap! > NEAR).sort((a, b) => b.gap! - a.gap!)[0] ?? null);
  const span = $derived(Math.max(4, ...rows.map((p) => Math.abs(p.gap ?? 0))));
  const picked = $derived(rows.find((p) => p.gsis_id === params.get("pick")) ?? rows[0] ?? null);
  const href = (p: TrendRow) => withContext(`/player/${p.gsis_id}`, ctx);
  // IA-1: "getting the targets of a 15.3-point player, scoring 3.6: no touchdowns on 4 red-zone targets"
  const whyLine = (p: TrendRow) => (p.why ? p.why.replace(/\.$/, "") : expectLine(p));
  // ---- ISAF B (Trends): the data window — the season's regular-season games through the newest week any row has
  const lastWeek = $derived(Math.max(0, ...(r.data?.players ?? []).map((p) => p.latest_week ?? 0)) || null);
  const windowWords = $derived(r.data ? `${r.data.season} regular season${lastWeek ? `, weeks 1–${lastWeek}` : " to date"}` : "");
  // the week being played: some teams (and every expected value of its games) are still to come
  const inPlay = $derived(r.data && r.data.season === r.data.league_season && lastWeek !== null && r.data.week === lastWeek ? lastWeek : null);
  // the difference's cue beside its colour: ▲ above, ▼ below, nothing within NEAR of his work
  const arrow = (g: number | null) => (g === null ? "" : g > NEAR ? "▲" : g < -NEAR ? "▼" : "");
  const dirWord = (g: number | null) => (g === null ? "" : g > NEAR ? "above expected" : g < -NEAR ? "below expected" : "about as expected");
  const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

  const setView = (v: string) => setParams({ view: v === "all" ? null : v });
  const setPos = (p: string) => setParams({ position: p === "ALL" ? null : p });
  const setWho = (w: string) => setParams({ who: w === "all" ? null : w });
</script>

{#snippet gapBar(p: TrendRow)}
  {@const g = p.gap ?? 0}
  {@const w = Math.min(50, (Math.abs(g) / span) * 50)}
  <div class="w-[5.5rem] text-right" data-testid="gap">
    <div class="tabnum text-base leading-none font-bold {g > NEAR ? 'text-ink' : g < -NEAR ? 'text-ink' : 'text-ink-3'}">
      <span class="text-xs" aria-hidden="true">{arrow(p.gap)}</span>
      {fmt.signed(shownGap(p) ?? 0)}<span class="sr-only"> points per game, {dirWord(p.gap)}</span>
    </div>
    <div class="relative mt-1.5 h-1.5 rounded-sm bg-sunken" aria-hidden="true">
      <span class="absolute inset-y-[-2px] left-1/2 w-px bg-line-strong"></span>
      <span
        class="absolute inset-y-0"
        style="background:{g >= 0 ? SERIES.hot : SERIES.due};{g >= 0 ? `left:50%;width:${w}%;border-radius:0 3px 3px 0` : `right:50%;width:${w}%;border-radius:3px 0 0 3px`}"
      ></span>
    </div>
  </div>
{/snippet}

{#snippet workStrip(p: TrendRow)}
  {@const t = l3Season(p.targets_pg_l3, p.targets_pg)}
  {@const c = l3Season(p.carries_pg_l3, p.carries_pg)}
  <div class="grid grid-cols-5 gap-1 pr-3 pb-1 pl-16 text-sm text-ink-2" data-testid="trend-stats">
    <span class="tabnum" data-testid="stat-expected">{fmt.pts(p.xppg)}</span>
    <span class="tabnum font-semibold text-ink" data-testid="stat-actual">{fmt.pts(p.actual_per_game)}</span>
    <span class="tabnum" data-testid="stat-targets">{t.l3}<span class="block text-xs text-ink-3 sm:inline">{` (${t.season})`}</span></span>
    <span class="tabnum" data-testid="stat-carries">{c.l3}<span class="block text-xs text-ink-3 sm:inline">{` (${c.season})`}</span></span>
    <span class="tabnum" data-testid="stat-snaps">{fmt.pct(p.snap_pct_l3)}</span>
  </div>
  <p class="pr-3 pb-2.5 pl-16 text-sm leading-snug text-ink-2" data-testid="trend-why">{p.why ?? `${cap(expectLine(p))}.`} {gapGames(p)}</p>
{/snippet}

<main class="space-y-4" data-testid="trends">
  <ScreenHead eyebrow="Research / Trends" title={ui.next ? "Actual vs expected points" : "Actual vs expected points per game"}>
    {#snippet answer()}
      {#if r.data}
        <span data-testid="trends-window">{windowWords} · {leagueName} scoring.</span>
        {#if inPlay}<span class="text-ink-3" data-testid="trends-in-play">Week {inPlay} is this week: some teams may not have finished playing.</span>{/if}
        <span class="{ui.next ? 'sr-only' : ''} text-ink-3" data-testid="trends-descriptive">Descriptive: what has happened, not a forecast.</span>
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.error}
    <!-- ---- IH-1: a card with Try again for the API down / a 500 / Sleeper; a 404's own words stay a plain line -->
    {#if r.failure && r.failure.kind !== "notfound" && r.failure.kind !== "other"}<ErrorCard failure={r.failure} onretry={() => r.retry()} />{:else}<p class="ll-error">{r.error}</p>{/if}
  {:else if r.failure?.kind === "slow"}
    <ErrorCard failure={r.failure} onretry={() => r.retry()} /><!-- ---- IH-1: still waiting after 25 s -->
  {:else if !r.data}
    <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span>
      <div class="ll-skel h-28"></div>
      {#each [0, 1, 2, 3] as i (i)}<div class="ll-skel h-14"></div>{/each}
    </div>
  {:else}
    <!-- ISAF B: the answer as a table — the furthest below and the furthest above (the filters' pool), the payload's
    expected, actual and difference, all three over the same games; the difference is the two numbers as printed -->
    {#if due || hot}
      <section class="overflow-hidden rounded-lg border border-line bg-surface wide:max-w-2xl" style="box-shadow:var(--ll-shadow)" data-testid="trends-answer">
        <table class="w-full text-left" data-testid="trends-table">
          <caption class="sr-only">Actual vs expected points per game: the furthest below and above expectation</caption>
          <thead class="border-b border-line bg-raised">
            <tr class="text-xs font-semibold text-ink-3">
              <th scope="col" class="py-2 pl-3">Player</th>
              <th scope="col" class="w-[4.25rem] py-2 text-right">Expected</th>
              <th scope="col" class="w-[3.75rem] py-2 pl-2 text-right">Actual</th>
              <th scope="col" class="w-[5.25rem] py-2 pr-3 pl-2 text-right">Difference</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            {#each [due && { p: due, label: "Furthest below", testid: "card-due" }, hot && { p: hot, label: "Furthest above", testid: "card-hot" }].filter((x) => !!x) as it (it.testid)}
              <tr data-testid={it.testid} data-gsis={it.p.gsis_id}>
                <th scope="row" class="min-w-0 py-2 pl-3 text-left font-normal">
                  <a class="ll-name block text-sm leading-tight font-semibold" href={href(it.p)} data-testid="trends-lead-name">{it.p.player_name}</a>
                  <span class="mt-0.5 block text-xs leading-snug text-ink-3"
                    >{it.p.position} · {it.label}{#if it.p.games_with_expected}{` · ${it.p.games_with_expected} game${it.p.games_with_expected === 1 ? "" : "s"}`}{/if}</span
                  >
                </th>
                <td class="tabnum py-2 text-right text-sm text-ink-2" data-testid="lead-expected">{fmt.pts(it.p.xppg)}</td>
                <td class="tabnum py-2 pl-2 text-right text-sm font-semibold" data-testid="lead-actual">{fmt.pts(it.p.actual_per_game)}</td>
                <td class="tabnum py-2 pr-3 pl-2 text-right text-base font-bold whitespace-nowrap" data-testid="lead-diff">
                  <span class="text-xs" style="color:{(it.p.gap ?? 0) >= 0 ? SERIES.hot : SERIES.due}" aria-hidden="true">{arrow(it.p.gap)}</span>
                  {fmt.signed(shownGap(it.p))}<span class="sr-only"> ({dirWord(it.p.gap)})</span>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </section>
    {:else}
      <p class="ll-empty" data-testid="trends-none">Nobody here scores far from what his work is worth yet.</p>
    {/if}

    <div class="flex flex-wrap items-center gap-2">
      <Chips
        label="View"
        testid="view"
        current={view}
        onpick={setView}
        items={[
          { key: "all", label: "Everyone" },
          { key: "due", label: "Below" },
          { key: "hot", label: "Above" },
        ]}
      />
      <Chips label="Position" testid="pos" current={position} onpick={setPos} items={["ALL", "QB", "RB", "WR", "TE"].map((p) => ({ key: p, label: p === "ALL" ? "All" : p }))} />
      {#if owned}
        <Chips
          label="Whose"
          testid="who"
          current={who}
          onpick={setWho}
          items={[
            { key: "all", label: "Everyone" },
            { key: "mine", label: "Yours" },
            { key: "fa", label: "Free agents" },
          ]}
        />
      {/if}
    </div>

    <ListDetail phoneDetail={false}>
      {#snippet list()}
        <section class="overflow-hidden rounded-lg border border-line bg-surface" style="box-shadow:var(--ll-shadow)" data-testid="trends-list">
          <header class="flex items-baseline justify-between border-b border-line bg-raised px-3 py-2">
            <h2 class="ll-label">{rows.length} player{rows.length === 1 ? "" : "s"}</h2>
            <span class="ll-label">Difference</span>
          </header>
          <!-- IA-1: the row's numbers, one header for the list (each row: last 3 games, the season in brackets) -->
          <div class="grid grid-cols-5 gap-1 border-b border-line py-1.5 pr-3 pl-16 ll-label" data-testid="trend-stats-head">
            <span title="Expected points per game: what his targets and carries are usually worth">Exp</span>
            <span title="Actual points per game over the same games, {leagueName} scoring">Act</span>
            <span title="Targets per game: his last 3 games (the season)">Tgt/g</span>
            <span title="Carries per game: his last 3 games (the season)">Car/g</span>
            <span title="Share of his team's plays he was on the field for, last 3 games">Snaps</span>
          </div>
          {#if rows.length === 0}
            <p class="p-4 text-base text-ink-2" data-testid="trends-empty">No player matches these filters.</p>
          {/if}
          <ul class="divide-y divide-line">
            {#each shown as p, ix (`${p.gsis_id}#${ix}`)}
              <li>
                <PlayerRow
                  player={p}
                  href={href(p)}
                  context={ownerWord(p, team)}
                  yours={team !== null && p.rostered_by_roster_id === team}
                  selected={picked?.gsis_id === p.gsis_id}
                  onselect={() => (window.innerWidth < 1024 ? openPane(p.gsis_id, { from: "list", context: { name: p.player_name } }) : setParams({ pick: p.gsis_id }))}
                >
                  {#snippet trailing()}{@render gapBar(p)}{/snippet}
                </PlayerRow>
                {@render workStrip(p)}
              </li>
            {/each}
          </ul>
          {#if rows.length > shown.length}
            <button type="button" class="w-full border-t border-line py-3 text-sm font-semibold text-accent" onclick={() => (more = true)} data-testid="more"
              >Show all {rows.length}</button
            >
          {/if}
        </section>
      {/snippet}
      {#snippet detail()}
        {#if picked && r.data}
          <div class="space-y-3" data-testid="trends-detail">
            <PlayerCard
              player={picked}
              number={fmt.signed(shownGap(picked))}
              numberLabel="vs expectation"
              line={`${whyLine(picked)}. ${cap(gapWords(shownGap(picked)))}. ${gapGames(picked)}`.trim()}
              context={ownerWord(picked, team)}
              href={href(picked)}
            >
              {#snippet extra()}
                {@const top = Math.max(picked.actual_per_game ?? 0, picked.xppg ?? 0) * 1.15 || 1}
                <div class="space-y-2.5">
                  <Bar label="Points per game" value={picked.actual_per_game} max={top} display={fmt.pts(picked.actual_per_game)} color={SERIES.actual} />
                  <Bar label="Points suggested by his past opportunities" value={picked.xppg} max={top} display={fmt.pts(picked.xppg)} color={SERIES.expected} />
                </div>
              {/snippet}
            </PlayerCard>
            {#if picked.role_alert}
              <Card tone="raised" testid="role-alert">
                <p class="ll-label">{picked.role_alert.direction === "up" ? "▲ Bigger role" : "▼ Smaller role"} · {picked.role_alert.label}</p>
                <p class="mt-1 text-base leading-snug">{picked.role_alert.change_text}</p>
                {#if picked.role_alert.cause_text}<p class="mt-1 text-sm text-ink-2">Why: {picked.role_alert.cause_text}</p>{/if}
              </Card>
            {/if}
            <div class="grid grid-cols-3 gap-2">
              <StatTile label="Share of team passes, last 3" value={fmt.pct(picked.target_share_l3)} size="sm" />
              <StatTile label="Snaps, last 3" value={fmt.pct(picked.snap_share_l3)} size="sm" />
              <StatTile label="Points, last 3" value={fmt.pts(picked.points_l3)} size="sm" />
            </div>
            {#if picked.tags}<p class="text-sm text-ink-2">Trend: {picked.tags}</p>{/if}
            <GameLog gsis={picked.gsis_id} {league} season={r.data.season} {onauth} {leagueName} />
          </div>
        {/if}
      {/snippet}
    </ListDetail>

    <Expander title="How this is measured" testid="howto">
      <div class="space-y-2 text-base leading-snug">
        <p class="text-sm text-ink-2" data-testid="trends-window-detail">
          {windowWords}, {leagueName} scoring. Expected, actual and the difference are per game over the same games: those he played with an
          expected value. A game without a target, carry or throw has none, and a new game's arrives a day or two later. Points per game on his card and in Stats counts every game he played.
        </p>
        {#if graded?.head}<p class="text-sm leading-snug text-ink-2" data-testid="trends-record">{graded.head}</p>{/if}
        <Md
          block
          text={TREND_HOWTO_GAP +
            (graded?.words ? `- **Graded**: ${graded.words}\n` : "") +
            "- **Points suggested by his past opportunities** (expected points per game) is what his targets and carries are usually worth, in this scoring; the bar is his points per game over the same games minus that.\n" +
            "- **The sentence under each name** says what his work is worth, what he scores, and one reason the numbers show: touchdowns against red-zone chances, a quarterback change, his share of his team's targets or carries moving. No reason means nothing stands out yet.\n" +
            "- **Tgt/g, Car/g**: targets and carries per game over his last 3 games, the season in brackets. **Snaps**: his share of his team's plays over the last 3. **Exp, Act**: expected and actual points per game.\n" +
            "- Three games is a small sample: a gap is a question to look into, not a verdict. Tap a name for his card and his points week by week."}
        />
      </div>
    </Expander>
  {/if}
</main>
