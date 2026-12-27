<script lang="ts">
  // ---- RB-W (docs/RB_MATCHUPS.md § "GET /api/matchups/rb/story"): one story's evidence, opened from the weekly feature.
  // Fetched only when opened. The modules in the brief's order, each left out on its own when its data is missing:
  // (1) What to watch · (2) Where the defense gives up points · (3) If the score changes · (4) Can they run? (box and
  // blitz one level deeper) · (5) Check the evidence (links, the method). A teammate switch re-asks the story for the
  // other back: the defense's figures come back the same (the server's), his workload and words change. Nothing here
  // moves a projection: the score toggle only picks which historical second halves are shown.
  import { rbStoryPath, type RbRate, type RbRunGame, type RbStory, type RbStoryCard } from "../../lib/api";
  import { withContext } from "../../lib/md";
  import { playerLink } from "../../lib/player-drawer.svelte";
  import { fmtValue, isReady, rateCounts, rateLine, rateUnavailable, rateValue, THIN_WORDS } from "../../lib/rbwatch";
  import { Remote } from "../../lib/remote.svelte";
  import { fmt, teamLabel } from "../../lib/theme";
  import TrenchesLink from "./TrenchesLink.svelte"; // ---- TR-1

  let { league, team, onauth, gsis, card }: { league: string; team: number | null; onauth: () => void; gsis: string; card: RbStoryCard } = $props();

  let who = $state<string | null>(null); // a teammate picked; null: the story's lead back
  const current = $derived(who ?? gsis);
  const r = new Remote<RbStory>();
  $effect(() => r.load(rbStoryPath(league, current, team), onauth, true));
  const d = $derived(r.data);
  const ctx = $derived({ league, team });

  const ROLE: Record<string, string> = { lead: "Lead RB", receiving: "Receiving RB", other: "RB" };
  const BOX_SOURCE = "FTN Data via nflverse, CC BY-SA 4.0";
  const PBP_SOURCE = "nflverse play-by-play";

  // ---- (3) the score: the pregame lean picks the first state (underdog → behind, favored → ahead)
  let scoreKey = $state<string | null>(null);
  const states = $derived(d?.script?.states ?? []);
  const leanState = $derived(d?.script?.line?.lean === "underdog" ? "behind" : d?.script?.line?.lean === "favored" ? "ahead" : "close");
  const pickedState = $derived(states.find((s) => s.key === (scoreKey ?? leanState)) ?? states[0] ?? null);

  // ---- (4) the six-game chart
  let metric = $state<"success" | "stuff">("success");
  const off = $derived(teamLabel(d?.offense) ?? d?.offense ?? "Offense");
  const def = $derived(teamLabel(d?.defense) ?? d?.defense ?? "Defense");
  const gameRate = (g: RbRunGame) => {
    const k = metric === "success" ? g.success_n : g.stuff_n;
    return g.n && g.n > 0 && k != null ? k / g.n : null; // a game without counts is a gap, never 0
  };
  const leagueMark = $derived(d?.run ? (metric === "success" ? d.run.league.success : d.run.league.stuff) : null);
  const series = $derived(
    d?.run
      ? [
          { key: "offense", label: `${off} runs`, games: d.run.games.offense ?? [] },
          { key: "defense", label: `Against ${def}`, games: d.run.games.defense ?? [] },
        ]
      : [],
  );
  const yMax = $derived.by(() => {
    const vals = series.flatMap((s) => s.games.map(gameRate)).filter((v): v is number => v != null);
    if (isReady(leagueMark)) vals.push(leagueMark!.rate!);
    const m = Math.max(0.1, ...vals);
    return Math.min(1, Math.ceil(m * 10) / 10);
  });
  const pct = (v: number) => `${Math.round(v * 100)}%`;

  let deeper = $state(false); // box and blitz
  let method = $state(false);

  const runRows = $derived(
    d?.run
      ? [
          { key: "success", label: "Success", hint: "positive EPA", kind: "share" as const, o: d.run.offense.success, x: d.run.defense.success, l: d.run.league.success },
          { key: "stuff", label: "Stopped ≤ 0", hint: "at or behind the line", kind: "share" as const, o: d.run.offense.stuff, x: d.run.defense.stuff, l: d.run.league.stuff },
          { key: "ybc", label: "Yards before contact", hint: "per carry", kind: "yards" as const, o: d.run.offense.ybc, x: d.run.defense.ybc, l: d.run.league.ybc },
        ]
      : [],
  );
  const usesBoxes = $derived(!!d?.boxes || !!d?.pass_blitz);
  const games = (r: RbRate | null | undefined) => (r?.games != null ? `${r.games} games` : null);
  const asOf = (iso: string | null | undefined) => {
    if (!iso) return "—";
    const t = new Date(iso);
    return Number.isNaN(t.getTime()) ? iso : t.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }) + " ET";
  };
</script>

<div class="mt-1 space-y-3 border-t border-line pt-3" data-testid="rbstory" data-gsis={current} aria-busy={r.loading}>
  {#if r.error && !d}
    <div class="ll-error space-y-2" data-testid="rbstory-error">
      <p>{r.error}</p>
      <button type="button" class="ll-control" onclick={() => r.retry()}>Try again</button>
    </div>
  {:else if !d}
    <div class="space-y-2" role="status" data-testid="rbstory-loading"><span class="sr-only">Loading the evidence…</span>
      <div class="ll-skel h-24"></div>
      <div class="ll-skel h-40"></div>
    </div>
  {:else if d.status === "missing" || !d.player}
    <p class="ll-empty" data-testid="rbstory-notice">{d.notice ?? "The evidence for this back is not available right now."}</p>
  {:else}
    <div class="space-y-3 {r.loading ? 'opacity-70' : ''}">
      {#if (d.teammates ?? []).length > 1}
        <div class="space-y-1">
          <p class="ll-label" id={`rbstory-who-${card.id}`}>Whose workload</p>
          <div class="grid grid-cols-1 gap-2 sm:grid-cols-2" role="group" aria-labelledby={`rbstory-who-${card.id}`} data-testid="rbstory-teammates">
            {#each d.teammates ?? [] as t (t.gsis_id)}
              <button
                type="button"
                class="ll-control justify-start text-left"
                aria-pressed={t.gsis_id === d.player.gsis_id}
                onclick={() => (who = t.gsis_id)}
                data-testid="rbstory-teammate"
                data-gsis={t.gsis_id}
              >
                <span class="min-w-0 flex-1 truncate">{t.player_name}</span>
                <span class="shrink-0 text-xs font-semibold text-ink-3">{ROLE[t.role] ?? "RB"}</span>
              </button>
            {/each}
          </div>
          <p class="text-xs text-ink-3">Switching backs keeps the defense's figures; his workload and the words change.</p>
        </div>
      {/if}

      <!-- (1) What to watch -->
      {#if d.watch || d.story}
        <section class="space-y-2" data-testid="rbstory-watch" aria-labelledby={`rbstory-h1-${card.id}`}>
          <h4 class="text-base font-bold" id={`rbstory-h1-${card.id}`}>What to watch · {d.player.player_name}</h4>
          {#if d.story?.body}<p class="leading-snug text-ink" data-testid="rbstory-body">{d.story.body}</p>{/if}
          {#if d.watch}
            <p class="font-semibold leading-snug text-ink" data-testid="rbstory-claim">{d.watch.claim}</p>
            {#if d.watch.facts.length}
              <ul class="ll-list text-sm leading-snug text-ink-2" data-testid="rbstory-facts">
                {#each d.watch.facts.slice(0, 2) as f, i (i)}<li>{f}</li>{/each}
              </ul>
            {/if}
            {#if d.watch.risk}<p class="text-sm leading-snug text-ink-2" data-testid="rbstory-risk"><span class="font-semibold text-warn">Could fail if</span> {d.watch.risk}</p>{/if}
            <dl class="grid grid-cols-3 gap-2 wide:max-w-xl" data-testid="rbstory-values">
              {#each d.watch.values.slice(0, 3) as v (v.key)}
                <div class="min-w-0 rounded-md bg-raised px-2 py-1.5" data-key={v.key}>
                  <dt class="text-xs leading-tight font-semibold text-ink-3">{v.label}</dt>
                  <dd class="tabnum text-lg font-bold">{fmtValue(v.value)}</dd>
                </div>
              {/each}
            </dl>
          {/if}
          {#if d.role && d.role.status !== "missing" && (d.role.prior || d.role.last2)}
            <table class="w-full text-sm wide:max-w-xl" data-testid="rbstory-role">
              <caption class="pb-1 text-left text-xs text-ink-3">Per game · his games through week {d.role.through_week ?? d.through_week ?? d.week - 1}</caption>
              <thead>
                <tr class="text-left">
                  <th class="ll-label py-1 font-bold" scope="col">Usage</th>
                  <th class="ll-label py-1 text-right font-bold" scope="col">Prior {d.role.prior?.games ?? ""}</th>
                  <th class="ll-label py-1 text-right font-bold" scope="col">Last {d.role.last2?.games ?? 2}</th>
                </tr>
              </thead>
              <tbody class="tabnum">
                <tr class="border-t border-line"><th scope="row" class="py-1 text-left font-normal">Carries</th><td class="text-right">{fmt.pts(d.role.prior?.carries_pg)}</td><td class="text-right font-semibold">{fmt.pts(d.role.last2?.carries_pg)}</td></tr>
                <tr class="border-t border-line"><th scope="row" class="py-1 text-left font-normal">Targets</th><td class="text-right">{fmt.pts(d.role.prior?.targets_pg)}</td><td class="text-right font-semibold">{fmt.pts(d.role.last2?.targets_pg)}</td></tr>
                <tr class="border-t border-line"><th scope="row" class="py-1 text-left font-normal">Red-zone touches</th><td class="text-right">{fmt.pts(d.role.prior?.rz_pg)}</td><td class="text-right font-semibold">{fmt.pts(d.role.last2?.rz_pg)}</td></tr>
              </tbody>
            </table>
          {/if}
          {#if d.personal?.words}
            <p class="rounded-md bg-raised px-3 py-2 text-sm leading-snug" data-testid="rbstory-personal">
              <span class="font-semibold">Your roster{d.personal.slot ? ` · ${d.personal.slot}` : ""}:</span>
              {d.personal.words}
            </p>
          {/if}
          <p class="text-xs text-ink-3" data-testid="rbstory-research">Research only: this story moves no projection, lineup or My Week call.</p>
        </section>
      {/if}

      <!-- (2) Where the defense gives up points -->
      {#if d.points_split && d.points_split.status !== "missing"}
        {@const ps = d.points_split}
        <section class="space-y-2 border-t border-line pt-3" data-testid="rbstory-points" aria-labelledby={`rbstory-h2-${card.id}`}>
          <h4 class="text-base font-bold" id={`rbstory-h2-${card.id}`}>Where {def} gives up points</h4>
          {#if ps.words}<p class="leading-snug text-ink-2" data-testid="rbstory-points-words">{ps.words}</p>{/if}
          <table class="w-full text-sm wide:max-w-xl" data-testid="rbstory-points-table">
            <caption class="pb-1 text-left text-xs text-ink-3">RB points per game · {ps.scoring}{ps.games != null ? ` · last ${ps.games} games` : ""}{ps.through_week != null ? ` through week ${ps.through_week}` : ""}</caption>
            <thead>
              <tr>
                <th class="ll-label py-1 text-left font-bold" scope="col">Points</th>
                <th class="ll-label py-1 text-right font-bold" scope="col">{def} allowed</th>
                <th class="ll-label py-1 text-right font-bold" scope="col">League</th>
              </tr>
            </thead>
            <tbody class="tabnum">
              {#each [{ k: "rush", label: "Rushing", v: ps.defense.rush_pg, l: ps.league.rush_pg, rank: ps.defense.rank_rush }, { k: "rec", label: "Receiving", v: ps.defense.rec_pg, l: ps.league.rec_pg, rank: ps.defense.rank_rec }] as row (row.k)}
                <tr class="border-t border-line" data-row={row.k}>
                  <th scope="row" class="py-1.5 text-left font-normal">{row.label}{#if row.rank != null && ps.defense.n_ranked}<span class="block text-xs text-ink-3">#{row.rank} of {ps.defense.n_ranked}</span>{/if}</th>
                  <td class="text-right font-semibold">{fmt.pts(row.v)}</td>
                  <td class="text-right">{fmt.pts(row.l)}</td>
                </tr>
              {/each}
              {#if ps.defense.other_pg != null && ps.defense.other_pg !== 0}
                <tr class="border-t border-line" data-row="other"><th scope="row" class="py-1.5 text-left font-normal">Other (fumbles, mixed bonuses)</th><td class="text-right">{fmt.pts(ps.defense.other_pg)}</td><td class="text-right">—</td></tr>
              {/if}
              <tr class="border-t border-line-strong" data-row="total">
                <th scope="row" class="py-1.5 text-left font-semibold">Total{#if ps.defense.rank_total != null && ps.defense.n_ranked}<span class="block text-xs font-normal text-ink-3">#{ps.defense.rank_total} of {ps.defense.n_ranked}</span>{/if}</th>
                <td class="text-right font-bold">{fmt.pts(ps.defense.total_pg)}</td>
                <td class="text-right">{fmt.pts(ps.league.total_pg)}</td>
              </tr>
            </tbody>
          </table>
          <p class="text-xs text-ink-3">#1 = the defense that allows the most. The defense's figures stay the same for every back.</p>
        </section>
      {/if}

      <!-- (3) If the score changes -->
      {#if d.script && (d.script.line || states.length)}
        <section class="space-y-2 border-t border-line pt-3" data-testid="rbstory-script" aria-labelledby={`rbstory-h3-${card.id}`}>
          <h4 class="text-base font-bold" id={`rbstory-h3-${card.id}`}>If the score changes</h4>
          {#if d.script.line?.words}<p class="leading-snug text-ink-2" data-testid="rbstory-line">{d.script.line.words}</p>{/if}
          {#if states.length}
            <div class="grid grid-cols-3 gap-1.5" role="group" aria-label="Score in the second half" data-testid="rbstory-states">
              {#each states as s (s.key)}
                <button
                  type="button"
                  class="ll-control px-2 text-sm"
                  aria-pressed={pickedState?.key === s.key}
                  onclick={() => (scoreKey = s.key)}
                  data-testid={`rbstory-state-${s.key}`}>{s.label}</button
                >
              {/each}
            </div>
            {#if pickedState}
              {@const thin = pickedState.team.status === "thin"}
              <div class="rounded-md bg-raised px-3 py-2" data-testid="rbstory-state" data-state={pickedState.key} data-thin={thin} aria-live="polite">
                <p class="tabnum font-bold" data-testid="rbstory-state-team">{rateLine(pickedState.team, "plays", "RB runs")}</p>
                {#if !thin && !rateUnavailable(pickedState.team)}
                  {#if pickedState.words}<p class="text-sm leading-snug text-ink-2" data-testid="rbstory-state-words">{pickedState.words}</p>{/if}
                  <p class="tabnum text-xs text-ink-3" data-testid="rbstory-state-player">
                    {d.player.player_name}: {rateLine(pickedState.player_carries, "RB carries", "of carries")} · {rateLine(pickedState.player_targets, "dropbacks", "targeted")}
                  </p>
                {/if}
              </div>
            {/if}
          {/if}
          <p class="text-xs text-ink-3" data-testid="rbstory-script-note">Historical second halves · no change to projections{d.script.note ? `. ${d.script.note}` : ""}</p>
        </section>
      {/if}

      <!-- (4) Can they run? -->
      {#if d.run && d.run.status !== "missing"}
        {@const run = d.run}
        <section class="space-y-2 border-t border-line pt-3" data-testid="rbstory-run" aria-labelledby={`rbstory-h4-${card.id}`}>
          <h4 class="text-base font-bold" id={`rbstory-h4-${card.id}`}>Can they run?</h4>
          <div class="grid grid-cols-1 gap-3 wide:grid-cols-2 wide:gap-5">
            <div class="min-w-0 space-y-2">
              {#if run.trend?.words}<p class="leading-snug text-ink-2" data-testid="rbstory-trend">{run.trend.words}</p>{/if}
              <table class="w-full table-fixed text-sm" data-testid="rbstory-run-table">
                <caption class="pb-1 text-left text-xs text-ink-3">RB runs · last six games each side</caption>
                <thead>
                  <tr>
                    <th class="ll-label w-[44%] py-1 text-left font-bold" scope="col">Metric</th>
                    <th class="ll-label py-1 text-right font-bold" scope="col">{off}</th>
                    <th class="ll-label py-1 text-right font-bold" scope="col">{def} allowed</th>
                    <th class="ll-label hidden py-1 text-right font-bold sm:table-cell" scope="col">League</th>
                  </tr>
                </thead>
                <tbody class="tabnum">
                  {#each runRows as row (row.key)}
                    <tr class="border-t border-line align-top" data-row={row.key}>
                      <th scope="row" class="py-1.5 pr-1 text-left font-normal">
                        {row.label}<span class="block text-xs text-ink-3">{row.hint}</span>
                        <span class="block text-xs text-ink-3 sm:hidden" data-testid="rbstory-run-league">League {rateValue(row.l, row.kind)}</span>
                      </th>
                      <td class="py-1.5 text-right" data-side="offense">
                        <span class={rateUnavailable(row.o) ? "text-xs text-ink-3" : "font-semibold"}>{rateValue(row.o, row.kind)}</span>
                        {#if rateCounts(row.o)}<span class="block text-xs text-ink-3">{rateCounts(row.o)}</span>{/if}
                      </td>
                      <td class="py-1.5 text-right" data-side="defense">
                        <span class={rateUnavailable(row.x) ? "text-xs text-ink-3" : "font-semibold"}>{rateValue(row.x, row.kind)}</span>
                        {#if rateCounts(row.x)}<span class="block text-xs text-ink-3">{rateCounts(row.x)}</span>{/if}
                      </td>
                      <td class="hidden py-1.5 text-right sm:table-cell" data-side="league">
                        <span class={rateUnavailable(row.l) ? "text-xs text-ink-3" : ""}>{rateValue(row.l, row.kind)}</span>
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </table>
              <p class="text-xs text-ink-3">Rushing results include the line, the scheme and the runner: no blocking grade.</p>
            </div>
            <div class="min-w-0 space-y-2" data-testid="rbstory-chart">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <p class="ll-label">Six games · {metric === "success" ? "success" : "stopped ≤ 0"}</p>
                <div class="flex gap-1.5" role="group" aria-label="Chart metric" data-testid="rbstory-metric">
                  <button type="button" class="ll-control min-h-11 px-3 text-sm" aria-pressed={metric === "success"} onclick={() => (metric = "success")} data-testid="rbstory-metric-success">Success</button>
                  <button type="button" class="ll-control min-h-11 px-3 text-sm" aria-pressed={metric === "stuff"} onclick={() => (metric = "stuff")} data-testid="rbstory-metric-stuff">Stopped</button>
                </div>
              </div>
              {#each series as s (s.key)}
                <figure class="space-y-1" data-testid={`rbstory-bars-${s.key}`}>
                  <figcaption class="text-xs font-semibold text-ink-2">{s.label}{#if isReady(leagueMark)}<span class="font-normal text-ink-3" data-testid="rbstory-league-mark-label"> · line = league {pct(leagueMark!.rate!)}</span>{/if}</figcaption>
                  {#if s.games.length === 0}
                    <p class="text-xs text-ink-3">Unavailable</p>
                  {:else}
                    <div class="relative h-28 border-b border-line-strong">
                      {#if isReady(leagueMark)}
                        <div
                          class="pointer-events-none absolute inset-x-0 z-10 border-t-2 border-ink-3"
                          style:bottom={`${(leagueMark!.rate! / yMax) * 100}%`}
                          data-testid="rbstory-league-mark"
                        ></div>
                      {/if}
                      <ol class="absolute inset-0 grid gap-1.5" style:grid-template-columns={`repeat(${s.games.length}, minmax(0, 1fr))`}>
                        {#each s.games as g (g.week)}
                          {@const v = gameRate(g)}
                          <li class="relative flex h-full flex-col justify-end" data-testid="rbstory-bar" data-gap={v == null}>
                            {#if v == null}
                              <span class="pb-1 text-center text-[11px] text-ink-3">no data</span>
                            {:else}
                              <span class="text-center text-[11px] leading-tight text-ink-2 tabnum">{pct(v)}</span>
                              <span class="block rounded-t-sm bg-series-1" style:height={`${(v / yMax) * 100}%`} title={`Week ${g.week}${g.opponent ? ` vs ${teamLabel(g.opponent)}` : ""}: ${metric === "success" ? g.success_n : g.stuff_n} of ${g.n}`}></span>
                            {/if}
                          </li>
                        {/each}
                      </ol>
                    </div>
                    <ol class="grid gap-1.5 text-center text-[11px] text-ink-3" style:grid-template-columns={`repeat(${s.games.length}, minmax(0, 1fr))`} aria-hidden="true">
                      {#each s.games as g (g.week)}<li class="truncate">W{g.week}{#if g.opponent}<span class="block truncate">{teamLabel(g.opponent)}</span>{/if}</li>{/each}
                    </ol>
                    <p class="sr-only">
                      {#each s.games as g (g.week)}Week {g.week}: {gameRate(g) == null ? "no data" : `${pct(gameRate(g)!)}, ${metric === "success" ? g.success_n : g.stuff_n} of ${g.n} RB runs`}. {/each}
                    </p>
                  {/if}
                </figure>
              {/each}
              <p class="text-xs text-ink-3">Share of RB runs per game, from 0. A gap is a game without counts. The line is the league's rate over the same weeks.</p>
            </div>
          </div>

          {#if usesBoxes}
            <div class="rounded-md border border-line">
              <button
                type="button"
                class="flex min-h-11 w-full items-center gap-2 px-3 text-left text-sm font-semibold"
                aria-expanded={deeper}
                aria-controls={`rbstory-deeper-${card.id}`}
                onclick={() => (deeper = !deeper)}
                data-testid="rbstory-deeper-toggle"
              >
                <span class="flex-1">Box and blitz details</span>
                <span class="text-ink-3 transition-transform {deeper ? 'rotate-90' : ''}" aria-hidden="true">›</span>
              </button>
              {#if deeper}
                <div id={`rbstory-deeper-${card.id}`} class="space-y-3 border-t border-line px-3 py-3 text-sm" data-testid="rbstory-deeper">
                  {#if d.boxes}
                    <div class="space-y-1" data-testid="rbstory-boxes">
                      <p class="font-semibold">Eight or more in the box</p>
                      <p class="tabnum text-ink-2">{def} allowed: {rateLine(d.boxes.defense, "RB runs")}</p>
                      <p class="tabnum text-ink-2">{off} faced: {rateLine(d.boxes.offense, "RB runs")}</p>
                      <p class="tabnum text-ink-3">League: {rateValue(d.boxes.league)}</p>
                      {#if d.boxes.player && d.boxes.player.status !== "missing"}
                        {@const bp = d.boxes.player}
                        {#if bp.status === "thin"}
                          <p class="text-ink-2" data-testid="rbstory-box-player" data-thin="true">{d.player.player_name}: {bp.eight.n ?? "—"} carries against 8+, {bp.seven.n ?? "—"} against 7 or fewer · {THIN_WORDS}</p>
                        {:else}
                          <table class="w-full text-sm" data-testid="rbstory-box-player">
                            <caption class="pb-1 text-left text-xs text-ink-3">{d.player.player_name} by box count{bp.eligible != null ? ` · ${bp.covered ?? "—"} of ${bp.eligible} carries charted` : ""}</caption>
                            <thead>
                              <tr><th class="ll-label text-left font-bold" scope="col">Box</th><th class="ll-label text-right font-bold" scope="col">Carries</th><th class="ll-label text-right font-bold" scope="col">Success</th><th class="ll-label text-right font-bold" scope="col">Yds / carry</th></tr>
                            </thead>
                            <tbody class="tabnum">
                              <tr class="border-t border-line"><th scope="row" class="py-1 text-left font-normal">8+</th><td class="text-right">{bp.eight.n ?? "—"}</td><td class="text-right">{rateValue(bp.eight.success)}</td><td class="text-right">{fmt.pts(bp.eight.ypc)}</td></tr>
                              <tr class="border-t border-line"><th scope="row" class="py-1 text-left font-normal">7 or fewer</th><td class="text-right">{bp.seven.n ?? "—"}</td><td class="text-right">{rateValue(bp.seven.success)}</td><td class="text-right">{fmt.pts(bp.seven.ypc)}</td></tr>
                            </tbody>
                          </table>
                        {/if}
                        {#if bp.words && bp.status !== "thin"}<p class="text-ink-2">{bp.words}</p>{/if}
                      {/if}
                    </div>
                  {/if}
                  {#if d.pass_blitz}
                    <div class="space-y-1" data-testid="rbstory-blitz">
                      <p class="font-semibold">How often {def} blitzes</p>
                      <p class="tabnum text-ink-2">{def}: {rateLine(d.pass_blitz.defense, "charted dropbacks")}</p>
                      <p class="tabnum text-ink-3">League: {rateValue(d.pass_blitz.league)}</p>
                      {#if d.pass_blitz.words}<p class="text-ink-2">{d.pass_blitz.words}</p>{/if}
                    </div>
                  {/if}
                  <p class="text-xs text-ink-3">A crowded box counts defenders at the snap of a run; a blitz describes pass defense. Different plays. Source: {BOX_SOURCE}.</p>
                </div>
              {/if}
            </div>
          {/if}
        </section>
      {/if}

      <!-- (5) Check the evidence -->
      <section class="space-y-2 border-t border-line pt-3" data-testid="rbstory-check" aria-labelledby={`rbstory-h5-${card.id}`}>
        <h4 class="text-base font-bold" id={`rbstory-h5-${card.id}`}>Check the evidence</h4>
        <TrenchesLink id={`story:${card.id}`} target={{ offense: d.offense, game_id: d.game_id, week: d.week }} {league} {team} testid="rbstory-trenches-link" /><!-- ---- TR-1 -->
        {#if d.links}
          <ul class="flex flex-wrap gap-x-5 gap-y-1 text-sm font-semibold" data-testid="rbstory-links">
            <li class="flex min-h-11 items-center"><a class="ll-link" href={withContext(d.links.player, ctx)} {@attach playerLink(d.player.gsis_id, { origin: "matchups" })} data-testid="rbstory-link-player">Player card ›</a></li>
            <li class="flex min-h-11 items-center"><a class="ll-link" href={withContext(d.links.film, ctx)} {@attach playerLink(d.player.gsis_id, { origin: "matchups", section: "film" })} data-testid="rbstory-link-film">Film ›</a></li>
            <li class="flex min-h-11 items-center"><a class="ll-link" href={withContext(d.links.game_log, ctx)} {@attach playerLink(d.player.gsis_id, { origin: "matchups", section: "gamelog" })} data-testid="rbstory-link-log">Game log ›</a></li>
          </ul>
        {/if}
        <div class="rounded-md border border-line">
          <button
            type="button"
            class="flex min-h-11 w-full items-center gap-2 px-3 text-left text-sm font-semibold"
            aria-expanded={method}
            aria-controls={`rbstory-method-${card.id}`}
            onclick={() => (method = !method)}
            data-testid="rbstory-method-toggle"
          >
            <span class="flex-1">Method</span>
            <span class="text-ink-3 transition-transform {method ? 'rotate-90' : ''}" aria-hidden="true">›</span>
          </button>
          {#if method}
            <dl id={`rbstory-method-${card.id}`} class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line px-3 py-3 text-sm" data-testid="rbstory-method">
              <dt class="text-ink-3">As of</dt>
              <dd>{asOf(d.as_of)}</dd>
              <dt class="text-ink-3">Scoring</dt>
              <dd>{d.scoring}</dd>
              <dt class="text-ink-3">Sample</dt>
              <dd>
                {#if d.points_split?.games != null}Points: last {d.points_split.games} games of {def}.{/if}
                {#if d.run}Runs: {d.run.offense.success.den ?? "—"} {off} RB carries ({games(d.run.offense.success) ?? "six games"}), {d.run.defense.success.den ?? "—"} against {def}.{/if}
                {#if !d.points_split && !d.run}His games through week {d.through_week ?? d.week - 1}.{/if}
                {#if d.method?.window}{d.method.window}{/if}
              </dd>
              {#if d.boxes?.defense?.eligible != null}
                <dt class="text-ink-3">Coverage</dt>
                <dd>Box counts on {d.boxes.defense.covered ?? "—"} of {d.boxes.defense.eligible} RB runs against {def}{#if d.pass_blitz?.defense?.eligible != null}; blitz counts on {d.pass_blitz.defense.covered ?? "—"} of {d.pass_blitz.defense.eligible} dropbacks{/if}.</dd>
              {/if}
              <dt class="text-ink-3">Source</dt>
              <dd>{PBP_SOURCE}{#if usesBoxes}; box and blitz: {BOX_SOURCE}{/if}{#each (d.method?.sources ?? []).filter((x) => x !== PBP_SOURCE && x !== BOX_SOURCE) as src (src)}; {src}{/each}</dd>
              <dt class="text-ink-3">Method</dt>
              <dd data-testid="rbstory-method-version">{d.method_version}</dd>
            </dl>
          {/if}
        </div>
      </section>
    </div>
  {/if}
</div>
