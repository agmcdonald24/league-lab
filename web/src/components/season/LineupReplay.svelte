<script lang="ts">
  // ---- MS-1 (My Season): the lineup replay — the lead solution's swaps as switches (on by default; the URL keeps
  // them), the replay on actual scores (Hindsight), each changed week actual vs replay, the record, points and finish,
  // and the standings around the cut. Reset, undo, the other ways in, and the user's own swaps (added in All weeks).
  import type { MySeasonReady, ReplayStanding, Slotted, WeekLineup } from "../../lib/api";
  import { forget, mySeasonPath } from "../../lib/api";
  import { withContext } from "../../lib/md";
  import type { Scenario } from "./scenario.svelte";
  import { cutWord, lastName, ordinal, pts, rec, RESULT_WORD, signed, slotLabel, summaryWords, weeksWord } from "./format";

  let { data, scenario, league, team }: { data: MySeasonReady; scenario: Scenario; league: string; team: number } = $props();
  const ctx = $derived({ league, team });
  const lineup = $derived(data.lineup);
  const res = $derived(scenario.result);
  const params = $derived(scenario.params);
  const sol = $derived(scenario.solution);
  const swapsOn = $derived(scenario.swaps);
  const byWeek = $derived(new Map<number, WeekLineup>(data.weeks.map((w) => [w.week, w])));
  const nameOf = (week: number, id: string) => {
    const w = byWeek.get(week);
    const hit = [...(w?.starters ?? []), ...(w?.bench ?? [])].find((p) => p.player_id === id)?.name;
    if (hit) return hit;
    for (const s of scenario.solutions) for (const x of s.details ?? []) if (x.week === week && (x.out_id === id || x.in_id === id)) return x.out_id === id ? x.out_name : x.in_name;
    return id;
  };
  // the other ways in: the lead and every alternative that also qualifies (shown when there is more than one)
  const ways = $derived(scenario.solutions.map((s, i) => ({ s, i })).filter(({ s, i }) => i === 0 || s.qualifies));
  const reseatName = (r: { player_id: string; name?: string }, week: number) => r.name ?? nameOf(week, r.player_id);
  const playerHref = (p: { player_id: string; position?: string }) => (p.position === "DEF" ? null : withContext(`/player/${encodeURIComponent(p.player_id)}`, ctx));

  // the weeks shown: the replay's changed weeks (a week whose result moved, or with a change)
  const weeks = $derived((res?.weeks ?? []).filter((w) => w.changes.length > 0 || w.actual.result !== w.replay.result));
  let picked = $state<number | null>(null);
  const selected = $derived(weeks.find((w) => w.week === picked) ?? weeks[0] ?? null);

  // the standings around the cut: two places either side, plus you and every team that moved
  const cut = $derived(res?.cut ?? data.format.playoff_teams);
  const moved = (s: ReplayStanding) => s.actual.standing - s.replay.standing;
  const rows = $derived(
    (res?.standings ?? [])
      .slice()
      .sort((a, b) => a.replay.standing - b.replay.standing)
      .filter((s) => s.is_you || moved(s) !== 0 || Math.abs(s.replay.standing - cut - 0.5) <= 2.5),
  );
  const noneFound = $derived(scenario.solutions.length === 0);
  const problemFor = (i: number) => (scenario.problem?.kind === "invalid" ? scenario.problem.errors.filter((e) => e.index === i) : []);
  const addedOffset = $derived(swapsOn.length - params.add.length);
  function reload() {
    forget(mySeasonPath(league, team));
    location.reload();
  }
  const inLineup = (p: Slotted) => {
    const ch = selected?.changes ?? [];
    if (ch.some((c) => c.out.player_id === p.player_id)) return "out";
    if (ch.some((c) => c.in.player_id === p.player_id)) return "in";
    return null;
  };
</script>

{#snippet who(p: { player_id: string; name: string; position?: string })}
  {@const href = playerHref(p)}
  {#if href}<a class="ll-link font-semibold" {href} data-testid="replay-player">{p.name}</a>{:else}<span class="font-semibold">{p.name}</span>{/if}
{/snippet}

{#snippet weekDetail(w: NonNullable<typeof selected>)}
  {@const full = byWeek.get(w.week)}
  <div class="space-y-2 text-sm" data-testid="replay-week-detail" data-week={w.week}>
    {#each w.changes as c, ci (ci)}
      <p class="leading-snug text-ink-2">
        <span class="ll-label mr-1">{slotLabel(c.in.slot ?? c.out.slot)}</span>
        {@render who(c.out)} <span class="tabnum text-ink-3">{pts(c.out.points)}</span>
        <span aria-label="replaced by">→</span>
        {@render who(c.in)} <span class="tabnum text-ink-3">{pts(c.in.points)}</span>
        <span class="tabnum font-semibold text-good">{signed((c.in.points ?? 0) - (c.out.points ?? 0))}</span>
      </p>
      {#each c.reseat as r (r.player_id)}
        <p class="text-ink-3" data-testid="replay-reseat">{lastName(reseatName(r, w.week))} moves {slotLabel(r.from_slot)} → {slotLabel(r.to_slot)}</p>
      {/each}
    {/each}
    {#if full}
      <details class="text-sm">
        <summary class="inline-flex min-h-11 cursor-pointer items-center gap-1 font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>Week {w.week} lineup</summary>
        <ul class="divide-y divide-line">
          {#each full.starters as p (p.player_id)}
            {@const mark = inLineup(p)}
            <li class="flex items-baseline justify-between gap-2 py-1 {mark === 'out' ? 'text-ink-3 line-through' : ''}">
              <span class="min-w-0 truncate"><span class="ll-label mr-1 inline-block w-14">{slotLabel(p.slot)}</span>{p.name}</span>
              <span class="tabnum shrink-0">{pts(p.points)}</span>
            </li>
          {/each}
        </ul>
      </details>
    {/if}
  </div>
{/snippet}

<section class="space-y-4" data-testid="replay">
  <div class="flex flex-wrap items-center gap-2">
    <span class="rounded-sm bg-accent-soft px-2 py-0.5 text-xs font-bold tracking-wide text-insight uppercase" data-testid="replay-label">{lineup.label ?? "Hindsight"}</span>
    <span class="text-sm text-ink-3">On actual scores, after the fact. Pregame comparison unavailable.</span>
  </div>

  {#if noneFound && params.add.length === 0}
    <div class="rounded-lg border border-line bg-surface p-inset" data-testid="replay-none">
      <p class="text-lg leading-snug font-bold">No one- or two-week swap found</p>
      {#if lineup.words}<p class="mt-1 text-base text-ink-2">{lineup.words}</p>{/if}
      {#if lineup.scope}<p class="mt-1 text-sm text-ink-3" data-testid="replay-scope">Searched: {lineup.scope}.</p>{/if}
      <p class="mt-1 text-sm text-ink-3">You can still try your own swaps under All weeks.</p>
    </div>
  {:else}
    {#if lineup.n_solutions > 1 && ways.length > 1}
      <div class="space-y-2" data-testid="replay-ways">
        <p class="text-sm text-ink-2"><span class="font-semibold text-ink">One way in.</span> {lineup.n_solutions} ways found{lineup.n_solutions > ways.length ? `, the best ${ways.length} shown` : ""}.</p>
        <ul class="grid gap-2 sm:grid-cols-2">
          {#each ways as { s, i } (i)}
            <li>
              <button type="button" class="ll-control w-full justify-start text-left text-sm" aria-pressed={params.sol === i} onclick={() => scenario.choose(i)} data-testid="replay-way">
                <span class="w-full min-w-0 text-left">
                  <span class="block font-semibold">{weeksWord(s.swaps.map((x) => x.week))}{i === 0 ? " · best" : ""}</span>
                  <span class="block text-xs font-normal text-ink-3">{s.swaps.map((x) => `${lastName(nameOf(x.week, x.in_id))} for ${lastName(nameOf(x.week, x.out_id))}`).join(", ")} · {signed(s.points_gained)}</span>
                </span>
              </button>
            </li>
          {/each}
        </ul>
      </div>
    {/if}

    {#if sol}
      <fieldset class="space-y-2" data-testid="replay-toggles">
        <legend class="ll-label mb-1">The swaps</legend>
        {#each sol.swaps as s (s.week)}
          {@const on = scenario.isOn(s.week)}
          <button
            type="button"
            role="switch"
            aria-checked={on}
            class="flex min-h-11 w-full items-center gap-3 rounded-md border px-3 py-2 text-left {on ? 'border-accent bg-accent-soft' : 'border-line-strong bg-page'}"
            onclick={() => scenario.toggle(s.week)}
            data-testid="swap-toggle"
            data-week={s.week}
          >
            <span class="relative inline-flex h-6 w-10 shrink-0 items-center rounded-full transition-colors {on ? 'bg-accent' : 'bg-sunken ring-1 ring-line-strong'}" aria-hidden="true">
              <span class="absolute h-5 w-5 rounded-full bg-surface shadow transition-transform {on ? 'translate-x-[1.125rem]' : 'translate-x-0.5'}"></span>
            </span>
            <span class="min-w-0 text-sm leading-snug">
              <span class="font-semibold text-ink">Week {s.week}:</span>
              {nameOf(s.week, s.in_id)} for {nameOf(s.week, s.out_id)}
              <span class="sr-only">{on ? "(on)" : "(off)"}</span>
            </span>
          </button>
        {/each}
      </fieldset>
    {/if}

    {#if params.add.length}
      <div class="space-y-2" data-testid="replay-added">
        <p class="ll-label">Your swaps</p>
        {#each params.add as a, i (`${a.week}:${a.out}:${a.in}`)}
          {@const errs = problemFor(addedOffset + i)}
          <div class="flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm {errs.length ? 'border-bad/50 bg-bad-soft' : 'border-line'}" data-testid="replay-added-swap">
            <span class="min-w-0"><span class="font-semibold">Week {a.week}:</span> {nameOf(a.week, a.in)} for {nameOf(a.week, a.out)}</span>
            <button type="button" class="ll-control min-h-11 px-3 text-sm" onclick={() => scenario.removeAdded(i)} aria-label="Remove week {a.week} swap">Remove</button>
            {#each errs as e (e.code + e.index)}<p class="w-full text-bad" data-testid="replay-error-words">{e.words}</p>{/each}
          </div>
        {/each}
      </div>
    {/if}

    <div class="flex flex-wrap gap-2">
      <button type="button" class="ll-control text-sm" onclick={() => scenario.reset()} disabled={scenario.isLead && params.add.length === 0} data-testid="replay-reset">Reset</button>
      <button type="button" class="ll-control text-sm" onclick={() => scenario.undo()} disabled={scenario.undoDepth === 0} data-testid="replay-undo">Undo last</button>
    </div>
  {/if}

  {#if scenario.problem}
    <div class="rounded-md border border-bad/40 bg-bad-soft px-4 py-3 text-sm text-ink" role="alert" data-testid="replay-problem" data-kind={scenario.problem.kind}>
      <p class="font-semibold">{scenario.problem.words}</p>
      {#if scenario.problem.kind === "invalid"}
        <ul class="mt-1 list-disc pl-5">
          {#each scenario.problem.errors as e (e.index + e.code)}
            {@const s = scenario.swapAt(e.index)}
            <li data-testid="replay-error-words">{s ? `Week ${s.week}: ` : ""}{e.words}</li>
          {/each}
        </ul>
      {:else if scenario.problem.kind === "stale"}
        <button type="button" class="ll-control mt-2 text-sm" onclick={reload} data-testid="replay-reload">Reload</button>
      {/if}
    </div>
  {/if}

  {#if res && !(noneFound && params.add.length === 0)}
    <div class="space-y-4 transition-opacity {scenario.pending ? 'opacity-50' : ''}" aria-busy={scenario.pending} data-testid="replay-result">
      {#if scenario.pending}<p class="text-sm font-semibold text-ink-3" role="status" data-testid="replay-loading">Replaying…</p>{/if}
      <dl class="grid grid-cols-3 gap-2" data-testid="replay-lines">
        <div class="min-w-0 rounded-md bg-raised px-2.5 py-2">
          <dt class="ll-label">Record</dt>
          <dd class="tabnum font-bold" data-testid="replay-record"><span class="text-ink-3">{rec(res.actual)}</span> → <span class="text-ink">{rec(res.replay)}</span></dd>
        </div>
        <div class="min-w-0 rounded-md bg-raised px-2.5 py-2">
          <dt class="ll-label">Finish</dt>
          <dd class="tabnum font-bold" data-testid="replay-finish"><span class="text-ink-3">{ordinal(res.actual.standing)}</span> → <span class="text-ink">{ordinal(res.replay.standing)}</span></dd>
        </div>
        <div class="min-w-0 rounded-md bg-raised px-2.5 py-2">
          <dt class="ll-label">Points</dt>
          <dd class="tabnum text-sm font-bold break-words" data-testid="replay-points"><span class="text-ink-3">{pts(res.actual.points_for)}</span> → <span class="text-ink">{pts(res.replay.points_for)}</span></dd>
        </div>
      </dl>
      <p class="text-base leading-snug font-semibold {res.replay.made_playoffs ? 'text-good' : 'text-ink'}" data-testid="replay-cut">
        {rec(res.replay)}, {ordinal(res.replay.standing)}: {cutWord(res.replay)}{res.replay.made_playoffs && !res.actual.made_playoffs ? " — a playoff spot" : ""}.
      </p>
      {#if summaryWords(res.summary)}<p class="text-sm leading-snug text-ink-2" data-testid="replay-summary">{summaryWords(res.summary)}</p>{/if}

      {#if weeks.length}
        <div class="space-y-3 wide:grid wide:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] wide:items-start wide:gap-gap wide:space-y-0">
          <ul class="space-y-2" data-testid="replay-weeks">
            {#each weeks as w (w.week)}
              {@const on = selected?.week === w.week}
              <li class="rounded-lg border {on ? 'border-accent' : 'border-line'} bg-surface" data-testid="replay-week" data-week={w.week}>
                <button type="button" class="block w-full px-4 py-3 text-left" aria-pressed={on} onclick={() => (picked = w.week)}>
                  <span class="flex items-baseline justify-between gap-2">
                    <span class="font-bold">Week {w.week}</span>
                    <span class="truncate text-sm text-ink-3">vs {w.opponent?.team_name ?? "bye"}</span>
                  </span>
                  <span class="tabnum mt-1 grid grid-cols-[4.5rem_1fr_auto] gap-x-2 text-sm">
                    <span class="ll-label self-center">Actual</span>
                    <span class="text-right">{pts(w.actual.points)}–{pts(w.actual.opponent_points)}</span>
                    <span class="w-10 text-right font-bold {w.actual.result === 'W' ? 'text-good' : w.actual.result === 'L' ? 'text-bad' : 'text-ink-2'}" data-testid="week-actual-result">{w.actual.result ?? "—"}</span>
                    <span class="ll-label self-center">Replay</span>
                    <span class="text-right font-semibold text-ink">{pts(w.replay.points)}–{pts(w.replay.opponent_points)}</span>
                    <span class="w-10 text-right font-bold {w.replay.result === 'W' ? 'text-good' : w.replay.result === 'L' ? 'text-bad' : 'text-ink-2'}" data-testid="week-replay-result"
                      >{w.replay.result ?? "—"}</span
                    >
                  </span>
                  <span class="sr-only">Actual {w.actual.result ? RESULT_WORD[w.actual.result] : ""}, replay {w.replay.result ? RESULT_WORD[w.replay.result] : ""}</span>
                  {#each w.changes as c, ci (ci)}
                    <span class="mt-1 block text-sm text-ink-2">{lastName(c.out.name)} → {lastName(c.in.name)} · {slotLabel(c.in.slot ?? c.out.slot)} · <span class="tabnum text-good">{signed((c.in.points ?? 0) - (c.out.points ?? 0))}</span></span>
                  {/each}
                </button>
                {#if on}
                  <div class="border-t border-line px-4 py-3 wide:hidden">{@render weekDetail(w)}</div>
                {/if}
              </li>
            {/each}
          </ul>
          {#if selected}
            <div class="hidden rounded-lg border border-line bg-surface p-inset wide:block" data-testid="replay-week-side">
              <p class="ll-label mb-2">Week {selected.week} vs {selected.opponent?.team_name ?? "bye"}</p>
              {@render weekDetail(selected)}
            </div>
          {/if}
        </div>
      {/if}

      {#if rows.length}
        <div data-testid="replay-standings">
          <p class="ll-label mb-1">Standings around the cut · {cut} playoff spots</p>
          <table class="tabnum w-full table-fixed text-sm">
            <thead class="ll-label text-left">
              <tr><th class="w-8 py-1">#</th><th class="py-1">Team</th><th class="w-14 py-1 text-right">Actual</th><th class="w-14 py-1 text-right">Replay</th><th class="w-10 py-1 text-right"><span class="sr-only">Moved</span></th></tr>
            </thead>
            <tbody>
              {#each rows as s (s.roster_id)}
                {@const m = moved(s)}
                <tr class="border-t border-line {s.is_you ? 'font-bold text-accent' : ''}" data-testid="replay-standing" data-you={s.is_you || undefined} data-cut-below={s.replay.standing === cut + 1 || undefined}>
                  <td class="py-1.5">{s.replay.standing}</td>
                  <td class="truncate py-1.5">{s.team_name}{s.is_you ? " (you)" : ""}</td>
                  <td class="py-1.5 text-right {s.is_you ? '' : 'text-ink-3'}">{rec(s.actual)}</td>
                  <td class="py-1.5 text-right">{rec(s.replay)}</td>
                  <td class="py-1.5 text-right {m > 0 ? 'text-good' : m < 0 ? 'text-bad' : 'text-ink-3'}" aria-label={m > 0 ? `up ${m}` : m < 0 ? `down ${-m}` : "no change"}>{m > 0 ? `▲${m}` : m < 0 ? `▼${-m}` : "–"}</td>
                </tr>
                {#if s.replay.standing === cut}
                  <tr aria-hidden="true" class="border-t-2 border-accent" data-testid="replay-cut-line"><td colspan="5" class="p-0"><span class="ll-label block text-right text-accent">▲ playoff line</span></td></tr>
                {/if}
              {/each}
            </tbody>
          </table>
        </div>
      {/if}

      {#if res.assumptions?.length}
        <ul class="space-y-0.5 text-sm text-ink-3" data-testid="replay-assumptions">
          {#each res.assumptions as a (a)}<li><span class="text-warn" aria-hidden="true">◆ </span>{a}</li>{/each}
        </ul>
      {/if}
    </div>
  {/if}
</section>
