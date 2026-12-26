<script lang="ts">
  // The backfield split (bs1.0; docs/PLAYER_CARD.md § "Usage: the backfield split"): a running back's share of his
  // team's rushes, targets and snaps over two stated ranges — the weeks, the games he played and both counts beside
  // every share — then every back on the team over the same games, and his line game by game with what is known about
  // the games he missed. Differences are in percentage points and in the plain ink: no colour says good or bad, no
  // word says why. Unknown is a dash, never 0. An older server (no route): nothing.
  import { backfieldPath, type Backfield, type BackfieldCell, type BackfieldMode, type BackfieldSide, type BackfieldSideKey } from "../../lib/api";
  import { Remote } from "../../lib/remote.svelte";
  import { teamLabel } from "../../lib/theme";
  import Chips from "../Chips.svelte";
  import Expander from "../Expander.svelte";

  let { gsis, season, onauth, testid = "backfield" }: { gsis: string; season: number; onauth?: () => void; testid?: string } = $props();

  const r = new Remote<Backfield>();
  let mode = $state<BackfieldMode>("team_weeks");
  let week = $state<number | null>(null); // the split week, or the picked return's
  let back = $state<string | null>(null); // the picked return's back
  let metric = $state("rush_share");
  let shownFor: string | null = null;
  $effect(() => {
    const id = `${gsis}|${season}`;
    const path = backfieldPath(gsis, season, mode, week, back);
    const fresh = shownFor !== id; // another player: the default ranges again
    if (fresh) {
      shownFor = id;
      mode = "team_weeks";
      week = back = null;
    }
    r.load(fresh ? backfieldPath(gsis, season, "team_weeks") : path, () => onauth?.(), !fresh);
  });
  const d = $derived(r.data?.available ? r.data : null);

  const modes = $derived([
    { key: "team_weeks", label: "Last 3 team games" },
    { key: "appearances", label: "His last 3 games" },
    ...(d?.returns.length ? [{ key: "return", label: "Return to play" }] : []),
    ...(d && d.split_weeks.length ? [{ key: "split", label: "Pick a week" }] : []),
  ]);
  function pickMode(k: string) {
    mode = k as BackfieldMode;
    week = back = null;
  }
  const METRIC_CHIPS = [
    { key: "rush_share", label: "Team rushes" },
    { key: "rb_rush_share", label: "RB rushes" },
    { key: "target_share", label: "Targets" },
    { key: "target_attempt_share", label: "Pass attempts" },
    { key: "rz_rush_share", label: "Red-zone rushes" },
    { key: "snap_share", label: "Snaps" },
  ];

  const SIDES: BackfieldSideKey[] = ["before", "after"];
  const heads = $derived(
    d?.mode === "return"
      ? { before: "Before the return", after: "Since the return" }
      : d?.mode === "split"
        ? { before: `Before Week ${d.choice.week}`, after: `From Week ${d.choice.week}` }
        : { before: "Earlier", after: "Latest" },
  );
  // the tables' narrower heads
  const cols = $derived(
    d?.mode === "return" ? { before: "Before", after: "Since" } : d?.mode === "split" ? { before: "Before", after: `From Wk ${d.choice.week}` } : heads,
  );
  const event = $derived(d?.mode === "return" ? d.returns.find((e) => e.gsis_id === d.choice.back && e.week === d.choice.week) : undefined);
  const eventKey = (e: { gsis_id: string; week: number }) => `${e.gsis_id}|${e.week}`;

  /** "Weeks 13–15", "Weeks 8, 9, 11, 12" (the API's weeks_words). */
  function weeksWords(ws: number[], one = "Week", many = "Weeks"): string {
    if (!ws.length) return "No games";
    const runs: number[][] = [];
    for (const w of ws) {
      const last = runs.at(-1);
      if (last && w === last[last.length - 1] + 1) last.push(w);
      else runs.push([w]);
    }
    return `${ws.length > 1 ? many : one} ${runs.map((x) => (x.length > 2 ? `${x[0]}–${x[x.length - 1]}` : x.join(", "))).join(", ")}`;
  }
  const pct = (v: number | null) => (v === null ? "—" : `${(100 * v).toFixed(1)}%`);
  const counts = (c: BackfieldCell) => (c.den === null ? "not on record" : `${c.num ?? "—"} of ${c.den}`);
  /** The games he did not play, grouped by what is known: "Weeks 9, 11 on a reserve list". */
  function missed(...sides: BackfieldSide[]): string[] {
    const all = sides.flatMap((s) => s.not_played);
    const words = [...new Set(all.map((x) => x.words))];
    return words.map((w) => `${weeksWords(all.filter((x) => x.words === w).map((x) => x.week), "Wk", "Wks")}: ${w[0].toLowerCase()}${w.slice(1)}`);
  }
  const of = (n: number | null | undefined, m: number | null | undefined) => (n == null ? "—" : `${n} of ${m ?? "—"}`);
</script>

{#snippet cell(c: BackfieldCell, strong: boolean)}
  <span class="tabnum block {strong ? 'font-semibold text-ink' : 'text-ink-2'}">{pct(c.share)}</span>
  <span class="tabnum block text-xs text-ink-3">{counts(c)}</span>
{/snippet}

{#if d}
  <section class="rounded-lg border border-line bg-surface p-3" data-testid={testid} aria-labelledby={`${testid}-title`} aria-busy={r.loading}>
    <div class="flex items-baseline justify-between gap-3">
      <h3 id={`${testid}-title`} class="text-base font-bold">Backfield split · {teamLabel(d.team)} {d.season}</h3>
      {#if d.through_week}<span class="shrink-0 text-xs text-ink-3" data-testid={`${testid}-through`}>Through Week {d.through_week}</span>{/if}
    </div>
    <div class="mt-2"><Chips items={modes} current={mode} onpick={pickMode} label="Which games" testid={`${testid}-mode`} /></div>

    {#if mode === "return" && d.returns.length > 1}
      <label class="mt-2 block text-sm text-ink-2"
        >Whose return
        <select
          class="ll-control mt-1 w-full text-sm"
          value={eventKey({ gsis_id: back ?? d.choice.back ?? d.returns[0].gsis_id, week: week ?? d.choice.week ?? d.returns[0].week })}
          onchange={(e) => {
            const [b, w] = e.currentTarget.value.split("|");
            back = b;
            week = Number(w);
          }}
          data-testid={`${testid}-returns`}
        >
          {#each d.returns as e (eventKey(e))}<option value={eventKey(e)}>{e.player_name ?? "A back"} · Week {e.week} (missed {e.missed})</option>{/each}
        </select></label
      >
    {:else if mode === "split"}
      <label class="mt-2 flex items-center gap-2 text-sm text-ink-2"
        >Split at
        <select class="ll-control text-sm" value={String(week ?? d.choice.week ?? "")} onchange={(e) => (week = Number(e.currentTarget.value))} data-testid={`${testid}-week`}>
          {#each d.split_weeks as w (w)}<option value={String(w)}>Week {w}</option>{/each}
        </select></label
      >
    {/if}
    {#if event}
      <p class="mt-2 text-sm leading-snug text-ink-2" data-testid={`${testid}-event`}>
        {event.player_name}'s return to play: Week {event.week}, {event.previous_week ? `his first game since Week ${event.previous_week}` : "his first game this season"}. The dates line
        up; that alone does not say why a share moved.
      </p>
    {/if}
    {#if r.error}<p class="ll-error mt-2" data-testid={`${testid}-error`}>{r.error} <button type="button" class="ll-link" onclick={() => r.retry()}>Try again</button></p>{/if}

    <div class="mt-2.5 grid grid-cols-2 gap-2">
      {#each SIDES as k (k)}
        <div class="rounded-md bg-raised p-2.5" data-testid={`${testid}-range-${k}`}>
          <p class="ll-label">{heads[k]}</p>
          <p class="mt-0.5 text-sm font-semibold text-ink">{weeksWords(d.sides[k].weeks)}</p>
          {#if d.sides[k].team_games}<p class="text-xs text-ink-2">Played {d.sides[k].played} of {d.sides[k].team_games}</p>{/if}
          {#each missed(d.sides[k]) as m (m)}<p class="text-xs leading-snug text-ink-3">{m}</p>{/each}
        </div>
      {/each}
    </div>
    {#if d.small_words}<p class="mt-2 inline-block rounded-sm border border-line-strong px-2 py-0.5 text-xs font-semibold text-ink-2" data-testid={`${testid}-small`}>{d.small_words}</p>{/if}

    <table class="mt-2 w-full table-fixed text-sm" data-testid={`${testid}-table`} aria-label={`His share of the team's work: ${heads.before.toLowerCase()} against ${heads.after.toLowerCase()}`}>
      <thead>
        <tr class="text-xs text-ink-3">
          <th scope="col" class="w-[32%] py-1 text-left font-normal">In the games he played</th>
          <th scope="col" class="py-1 pl-1 text-right align-bottom font-normal">{cols.before}</th>
          <th scope="col" class="py-1 pl-1 text-right align-bottom font-normal">{cols.after}</th>
          <th scope="col" class="w-[21%] py-1 pl-1 text-right align-bottom font-normal"><abbr class="no-underline" title="percentage points">Change</abbr></th>
        </tr>
      </thead>
      <tbody>
        {#each d.metrics as m (m.key)}
          <tr class="border-t border-line align-top" data-testid={`${testid}-row`} data-key={m.key}>
            <th scope="row" class="py-1.5 pr-1 text-left font-normal">
              <span class="block font-semibold text-ink">{m.label}</span><span class="block text-xs leading-snug text-ink-3">{m.of}</span>
            </th>
            <td class="py-1.5 pl-1 text-right">{@render cell(m.before, false)}</td>
            <td class="py-1.5 pl-1 text-right">{@render cell(m.after, true)}</td>
            <td class="py-1.5 pl-1 text-right">
              <span class="tabnum block whitespace-nowrap text-ink">{m.delta_words}</span>
              {#if m.small && !d.small}<span class="block text-xs text-ink-3">small sample</span>{/if}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#each d.notes as n (n)}<p class="mt-1.5 text-xs leading-snug text-ink-2" data-testid={`${testid}-note`}>{n}</p>{/each}

    <div class="mt-3 border-t border-line pt-3" data-testid={`${testid}-backs`}>
      <h4 class="text-sm font-bold">Every {teamLabel(d.team)} back, the same games</h4>
      <div class="mt-2"><Chips items={METRIC_CHIPS} current={metric} onpick={(k) => (metric = k)} label="Share of" testid={`${testid}-metric`} /></div>
      <table class="mt-2 w-full table-fixed text-sm" aria-label={`Every back's share: ${METRIC_CHIPS.find((x) => x.key === metric)?.label}`}>
        <thead>
          <tr class="text-xs text-ink-3">
            <th scope="col" class="w-[32%] py-1 text-left font-normal">Back</th>
            <th scope="col" class="py-1 pl-1 text-right align-bottom font-normal">{cols.before}</th>
            <th scope="col" class="py-1 pl-1 text-right align-bottom font-normal">{cols.after}</th>
            <th scope="col" class="w-[21%] py-1 pl-1 text-right align-bottom font-normal">Change</th>
          </tr>
        </thead>
        {#each d.backs as b (b.gsis_id)}
          {@const m = b.metrics.find((x) => x.key === metric)}
          {@const gone = missed(b.before, b.after)}
          {#if m}
            <tbody data-testid={`${testid}-back`} data-id={b.gsis_id}>
              <tr class="border-t border-line align-top">
                <th scope="row" class="py-1.5 pr-1 text-left {b.is_him ? 'font-bold' : 'font-semibold'} text-ink">{b.player_name ?? "Unnamed back"}</th>
                {#each SIDES as k (k)}
                  <td class="py-1.5 pl-1 text-right">
                    {@render cell(m[k], k === "after")}
                  </td>
                {/each}
                <td class="tabnum py-1.5 pl-1 text-right whitespace-nowrap text-ink">{m.delta_words}</td>
              </tr>
              <tr>
                <td colspan="4" class="pb-1.5 text-xs leading-snug text-ink-3" data-testid={`${testid}-missed`}
                  >Played {b.before.played} of {b.before.team_games}, then {b.after.played} of {b.after.team_games}{gone.length ? ` · ${gone.join(" · ")}` : ""}</td
                >
              </tr>
            </tbody>
          {/if}
        {/each}
      </table>
      <p class="mt-1.5 text-xs leading-snug text-ink-3">Here every team game counts for every back, missed ones too, so the shares sit side by side. The table above counts only the games he played.</p>
    </div>

    <div class="mt-3 space-y-2">
      <Expander title="Game by game" caption="What is on record for each week" testid={`${testid}-games`}>
        <table class="w-full table-fixed text-sm">
          <thead>
            <tr class="text-xs text-ink-3">
              <th scope="col" class="w-[34%] py-1 text-left font-normal">Week</th>
              <th scope="col" class="py-1 text-right font-normal">Snaps</th>
              <th scope="col" class="py-1 text-right font-normal">Rushes</th>
              <th scope="col" class="py-1 text-right font-normal">Targets</th>
            </tr>
          </thead>
          <tbody>
            {#each d.games as g (g.week)}
              <tr class="border-t border-line align-top" data-testid={`${testid}-game`} data-week={g.week} data-status={g.status}>
                <th scope="row" class="py-1.5 pr-1 text-left font-normal text-ink"
                  >{g.week}{#if g.opponent}&nbsp;{g.is_home ? "vs" : "at"} {teamLabel(g.opponent)}{/if}
                  {#if g.words !== "Played"}<span class="block text-xs leading-snug text-ink-3">{g.words}</span>{/if}</th
                >
                {#if g.status === "played" || g.status === "dnp"}
                  <td class="tabnum py-1.5 text-right">{g.snap_pct == null ? "—" : `${Math.round(100 * g.snap_pct)}%`}</td>
                  <td class="tabnum py-1.5 text-right">{of(g.carries, g.team_carries)}</td>
                  <td class="tabnum py-1.5 text-right">{of(g.targets, g.team_targets)}</td>
                {:else}
                  <td class="py-1.5 text-right text-ink-3">—</td><td class="py-1.5 text-right text-ink-3">—</td><td class="py-1.5 text-right text-ink-3">—</td>
                {/if}
              </tr>
            {/each}
          </tbody>
        </table>
      </Expander>
      <Expander title="How to read this" testid={`${testid}-how`}>
        <ul class="list-disc space-y-1 pl-4 text-sm leading-snug text-ink-2">
          <li>Each share adds up the counts over the games in the range, then divides. It is never an average of weekly percentages. Changes are in percentage points (pp).</li>
          <li>Credited targets leave out throws aimed at nobody, so they are usually fewer than the team's pass attempts. The usage tiles use credited targets. RB rushes leave out the quarterback and receivers.</li>
          <li>A bye is not a game. A dash means it is not on record: unknown, not zero.</li>
          <li>"Small sample" means fewer than 3 games he played, or a team total under 20, on one side.</li>
          <li>The Role section compares his last 2 games with all his earlier ones and names a change only past his usual swing. The usage tiles compare his last 3 games with the whole season. Different games, so the numbers can differ.</li>
          <li>This is what happened. It does not say why, and it does not move the projection.</li>
        </ul>
      </Expander>
    </div>
  </section>
{:else if r.data && !r.data.available}
  <p class="text-sm text-ink-3" data-testid={`${testid}-none`}>{r.data.why}</p>
{:else if r.failure && r.failure.kind !== "notfound"}
  <p class="ll-error" data-testid={`${testid}-error`}>The backfield split did not load. {r.failure.words} <button type="button" class="ll-link" onclick={() => r.retry()}>Try again</button></p>
{:else if r.loading}
  <div class="ll-skel h-64" role="status"><span class="sr-only">Loading…</span></div>
{/if}
