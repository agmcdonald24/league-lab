<script lang="ts">
  // MX-3 (docs/PLAY_EVIDENCE.md, px1.0): three sections under the run game: the defense's pass rush (how often it gets
  // home with four, and who is credited), the offense's protection (the same split, and whose the charted sacks were), and
  // where the runs went. One request of its own, asked when this part of the page is near the screen, so the report above
  // paints as before. A section the answer does not have says so in one quiet line. Research only.
  import { trenchEvidencePath, type PxRunCell, type PxRunLine, type TrenchEvidence } from "../../../lib/api";
  import { count, credit, DASH, ofCount, QUIET, throughWords, usable } from "../../../lib/playEvidence";
  import { Remote } from "../../../lib/remote.svelte";
  import { whenSeen } from "../../../lib/seen";
  import { teamLabel } from "../../../lib/theme";
  import { gamesWords, weekWords } from "../../../lib/trenches";
  import PlayLog from "../PlayLog.svelte";
  import Fold from "./Fold.svelte";
  import Limit from "./Limit.svelte";
  import RushTable from "./RushTable.svelte";

  let { gameId, offense, defense, onauth }: { gameId: string; offense: string; defense: string; onauth: () => void } = $props();
  let seen = $state(false);
  const ev = new Remote<TrenchEvidence>();
  $effect.pre(() => ev.load(seen ? trenchEvidencePath(gameId, offense) : null, onauth));
  const d = $derived(ev.data);
  const off = $derived(teamLabel(offense) ?? offense);
  const def = $derived(teamLabel(defense) ?? defense);

  const rush = $derived(usable(d?.pass_rush));
  const who = $derived(usable(d?.rushers));
  const prot = $derived(usable(d?.protection));
  const run = $derived(usable(d?.run_direction));
  const through = $derived(d ? throughWords(d.through, d.charted_through) : []);

  const sample = (s: { games: number | null; weeks: number[]; dropbacks: number | null; charted_dropbacks: number | null }) =>
    [[gamesWords(s.games), weekWords(s.weeks)].filter(Boolean).join(", "), s.dropbacks != null ? `${ofCount(s.charted_dropbacks, s.dropbacks)} dropbacks charted` : ""].filter(Boolean).join(". ");
  const share = (n: number | null | undefined, den: number | null | undefined) => (n != null && den ? `${Math.round((100 * n) / den)}% of charted sacks` : null);

  let openRusher = $state<string | null>(null);
  const NARROW_HIDE = "hidden @min-[30rem]/nx:table-cell"; // the games column: under his name on a phone

  // ---- run direction: who is in the strip, top to bottom
  const lines = $derived.by((): { key: string; label: string; sub: string; line: PxRunLine }[] => {
    if (!run) return [];
    const runs = (n: number | null) => (n == null ? "" : `${count(n)} run${n === 1 ? "" : "s"}`);
    return [
      ...(run.backs ?? []).slice(0, 4).map((b) => ({ key: `b:${b.gsis_id}`, label: b.name ?? "Unnamed back", sub: runs(b.attempts), line: b })),
      ...(run.offense ? [{ key: "offense", label: `${off}, every carrier`, sub: runs(run.offense.attempts), line: run.offense }] : []),
      ...(run.defense ? [{ key: "defense", label: `Against ${def}`, sub: `${runs(run.defense.attempts)} allowed`.trim(), line: run.defense }] : []),
      ...(run.league ? [{ key: "league", label: "League", sub: runs(run.league.attempts), line: run.league }] : []),
    ];
  });
  const cellOf = (line: PxRunLine, key: string) => (line.cells ?? []).find((c) => c.key === key) ?? null;
  /** "9 · 41%": the count always, the percentage only when the server sent one. */
  const withPct = (n: number | null | undefined, p: number | null | undefined) => (n == null ? DASH : `${count(n)}${p == null ? "" : ` · ${Math.round(p)}%`}`);
  const LINES: { key: string; label: string; say: (c: PxRunCell | null) => string }[] = [
    { key: "runs", label: "Runs", say: (c) => count(c?.attempts) },
    { key: "success", label: "Successful", say: (c) => withPct(c?.success_n, c?.success_pct) },
    { key: "stopped", label: "Stopped", say: (c) => withPct(c?.stopped_n, c?.stopped_pct) },
  ];
  const unlocated = $derived.by(() => {
    const u = run?.unlocated;
    if (!u || (u.offense == null && u.defense == null)) return null;
    const n = (x: number, what: string) => `${count(x)} ${what}`;
    return [u.offense != null ? n(u.offense, `${off} run${u.offense === 1 ? "" : "s"}`) : "", u.defense != null ? n(u.defense, `run${u.defense === 1 ? "" : "s"} against ${def}`) : ""].filter(Boolean).join(" and ");
  });
</script>

{#snippet quiet(id: string, title: string, testid: string)}
  <section class="nx-panel p-4" aria-labelledby={id} data-testid={testid} data-status="missing">
    <h3 {id} class="nx-h2">{title}</h3>
    <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
  </section>
{/snippet}

<div class="grid min-w-0 gap-3 @min-[44rem]/nx:gap-4" {@attach whenSeen(() => (seen = true))} data-testid="trench-evidence" data-ready={d ? "yes" : ev.error ? "failed" : "no"}>
  {#if d}
    {#if d.notice || through.length}
      <div class="grid gap-2">
        {#if d.notice}<p class="nx-callout" role="status" data-testid="px-notice">{d.notice}</p>{/if}
        {#if through.length}<p class="text-xs text-ink-3" data-testid="px-through">Sacks, hits and runs behind the play-by-play. {through.join(". ")}.</p>{/if}
      </div>
    {/if}

    <div class="grid min-w-0 grid-cols-1 items-start gap-3 @min-[52rem]/nx:grid-cols-2 @min-[44rem]/nx:gap-4">
      <!-- ---- the defense: is it getting home with four, and is one rusher driving it -->
      {#if rush || who}
        <section class="nx-panel p-4" aria-labelledby="px-rush-h" data-testid="px-pass-rush" data-status={rush?.status ?? "missing"}>
          <h3 id="px-rush-h" class="nx-h2">{def} pass rush</h3>
          {#if rush}
            <p class="mt-1 text-xs text-ink-3">{sample(rush)}. The big number is the share of dropbacks with a recorded QB hit or a sack.</p>
            {#if rush.words}<p class="mt-2 text-[13px] leading-snug" data-testid="px-words">{rush.words}</p>{/if}
            <RushTable head="Rushers sent" team={def} rows={rush.by_rushers} league={rush.league?.by_rushers} testid="px-rush-rushers" />
            <RushTable head="Blitz" team={def} rows={rush.by_blitz} league={rush.league?.by_blitz} testid="px-rush-blitz" />
            <Limit sent={rush.limit} kind="rush" />
          {:else}
            <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
          {/if}

          <h4 class="nx-cap mt-5">Who gets there</h4>
          {#if who}
            {#if who.team_hit_or_sack_plays != null}<p class="mt-1 text-xs text-ink-3">{def} as a team: {count(who.team_hit_or_sack_plays)} plays with a hit or a sack{who.team_sack_plays != null ? `, ${count(who.team_sack_plays)} of them sacks` : ""}.</p>{/if}
            {#if who.rows?.length}
              <!-- svelte-ignore a11y_no_noninteractive_tabindex (a scrolling region the keyboard can reach) -->
              <div class="mt-2 overflow-x-auto focus-visible:outline-offset-[-3px]" tabindex="0" role="region" aria-label="{def} pass rushers" data-scroll>
                <table class="w-full border-separate border-spacing-0 text-[13px]" data-testid="px-rushers">
                  <thead>
                    <tr class="text-xs text-ink-3">
                      <th scope="col" class="sticky left-0 z-10 bg-surface py-1.5 pr-2 text-left font-bold">Player</th>
                      {#each ["Games", "Pressures", "Hurries", "QB hits", "Sacks"] as h, i (h)}<th scope="col" class="w-[1%] py-1.5 pl-2.5 text-right font-bold whitespace-nowrap {i ? '' : NARROW_HIDE}">{h}</th>{/each}
                    </tr>
                  </thead>
                  <tbody class="tabnum">
                    {#each who.rows as r (r.gsis_id)}
                      {@const on = openRusher === r.gsis_id}
                      <tr data-testid="px-rusher" data-id={r.gsis_id}>
                        <th scope="row" class="sticky left-0 z-10 border-t border-line bg-surface py-0 pr-1 text-left font-normal">
                          <button type="button" class="flex min-h-11 w-full items-center gap-1.5 text-left hover:text-accent" aria-expanded={on} onclick={() => (openRusher = on ? null : r.gsis_id)} data-testid="px-rusher-open">
                            <span class="text-ink-3" aria-hidden="true">{on ? "−" : "+"}</span>
                            <span class="min-w-0"><b class="block leading-tight break-words">{r.name ?? "Unnamed player"}</b><small class="block text-[11px] text-ink-3">{r.position ?? ""}<span class="@min-[30rem]/nx:hidden">{r.position ? " · " : ""}{r.games == null ? "Games unavailable" : gamesWords(r.games)}</span>{#if r.pfr_games != null && r.games != null && r.pfr_games < r.games}<span class="block" data-testid="px-pfr-partial">Charted in {r.pfr_games} of {r.games} games so far</span>{/if}</small></span>
                          </button>
                        </th>
                        {#each [r.games, r.pressures, r.hurries, r.qb_hits, r.sacks] as v, i (i)}<td class="border-t border-line py-2 pl-2.5 text-right {i === 1 ? 'font-bold' : ''} {i ? '' : NARROW_HIDE}">{count(v)}</td>{/each}
                      </tr>
                      {#if on}
                        <tr data-testid="px-rusher-credits"><td colspan="6" class="pb-1.5 text-xs leading-snug text-ink-3">Credited in the play-by-play: {credit(r.sack_credit)} sack{r.sack_credit === 1 ? "" : "s"}, {count(r.qb_hit_plays)} play{r.qb_hit_plays === 1 ? "" : "s"} with a QB hit.</td></tr>
                        {#each r.by_game ?? [] as g (g.week)}
                          <tr class="text-xs text-ink-2" data-testid="px-rusher-game">
                            <th scope="row" class="sticky left-0 z-10 bg-surface py-1 pr-2 pl-4 text-left font-normal">Week {g.week ?? DASH}{g.opponent ? ` vs ${g.opponent}` : ""}<small class="block text-[11px] text-ink-3">{g.snaps == null ? "Snaps unavailable" : `${count(g.snaps)} snaps`}</small></th>
                            <td class={NARROW_HIDE}></td>
                            {#each [g.pressures, g.hurries, g.qb_hits, g.sacks] as v, i (i)}<td class="py-1 pl-2.5 text-right align-top">{count(v)}</td>{/each}
                          </tr>
                        {:else}
                          <tr><td colspan="6" class="pb-2 text-xs text-ink-3">No game lines for him.</td></tr>
                        {/each}
                      {/if}
                    {/each}
                  </tbody>
                </table>
              </div>
              <p class="mt-1.5 text-xs text-ink-3">The four columns are charted by Pro-Football-Reference; a dash means it has no line for him.</p>
            {:else}
              <p class="mt-2 text-[13px] text-ink-2">No rusher has a credited pressure in these games.</p>
            {/if}
            <Limit sent={who.limit} kind="rushers" />
            <Fold testid="px-rush-plays">
              {#snippet summary()}Plays <span class="font-normal text-ink-3">{#if (who.team_hit_or_sack_plays ?? 0) > (who.events?.length ?? 0)}the newest {count(who.events?.length ?? 0)} of {count(who.team_hit_or_sack_plays)} with a credited sack or QB hit{:else}{count(who.events?.length ?? 0)} with a credited sack or QB hit{/if}</span>{/snippet}
              <PlayLog events={who.events} about="defense" testid="px-rush-log" />
            </Fold>
          {:else}
            <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
          {/if}
        </section>
      {:else}
        {@render quiet("px-rush-h", `${def} pass rush`, "px-pass-rush")}
      {/if}

      <!-- ---- the offense: the same split for its own dropbacks, and whose the charted sacks were -->
      {#if prot}
        {@const f = prot.qb_fault}
        <section class="nx-panel p-4" aria-labelledby="px-prot-h" data-testid="px-protection" data-status={prot.status}>
          <h3 id="px-prot-h" class="nx-h2">{off} protection</h3>
          <p class="mt-1 text-xs text-ink-3">{sample(prot)}. {off}’s own dropbacks: the share with a recorded QB hit or a sack.</p>
          {#if prot.words}<p class="mt-2 text-[13px] leading-snug" data-testid="px-words">{prot.words}</p>{/if}
          <RushTable head="Rushers faced" team={off} rows={prot.by_rushers} league={prot.league?.by_rushers} testid="px-prot-rushers" />
          <RushTable head="Blitz" team={off} rows={prot.by_blitz} league={prot.league?.by_blitz} testid="px-prot-blitz" />
          <Limit sent={prot.limit} kind="rush" />

          <h4 class="nx-cap mt-5">Sacks taken: whose?</h4>
          {#if f}
            <table class="mt-1.5 w-full table-fixed text-[13px]" data-testid="px-fault">
              <thead>
                <tr class="text-xs text-ink-3"><th scope="col" class="w-[40%] py-1.5 text-left font-bold"><span class="sr-only">Sacks</span></th><th scope="col" class="py-1.5 pl-2 text-right font-bold">{off}</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">League</th></tr>
              </thead>
              <tbody class="tabnum">
                <tr class="border-t border-line align-top" data-testid="px-fault-charted">
                  <th scope="row" class="py-2 text-left font-normal">Charted as the quarterback’s</th>
                  {#each [f, f.league] as x, i (i)}<td class="py-2 pl-2 text-right"><b>{ofCount(x?.qb_fault, x?.charted)}</b><small class="block text-[11px] text-ink-3">{share(x?.qb_fault, x?.charted) ?? (x?.charted != null ? "charted sacks" : "")}</small></td>{/each}
                </tr>
                <tr class="border-t border-line align-top" data-testid="px-fault-uncharted">
                  <th scope="row" class="py-2 text-left font-normal">Not charted yet</th>
                  {#each [f, f.league] as x, i (i)}<td class="py-2 pl-2 text-right"><b>{ofCount(x?.uncharted, x?.sacks)}</b><small class="block text-[11px] text-ink-3">{x?.sacks != null ? "sacks" : ""}</small></td>{/each}
                </tr>
              </tbody>
            </table>
            {#if f.words}<p class="mt-2 text-[13px] leading-snug">{f.words}</p>{/if}
            <Limit sent={f.limit} kind="fault" />
          {:else}
            <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
          {/if}
          <Fold testid="px-prot-plays">
            {#snippet summary()}Sacks taken <span class="font-normal text-ink-3">{count(prot.sacks?.length ?? 0)} listed, newest first</span>{/snippet}
            <PlayLog events={prot.sacks} about="offense" empty="No sack taken in these games." testid="px-prot-log" />
          </Fold>
        </section>
      {:else}
        {@render quiet("px-prot-h", `${off} protection`, "px-protection")}
      {/if}
    </div>

    <!-- ---- where the runs went -->
    {#if run}
      <section class="nx-panel p-4" aria-labelledby="px-run-h" data-testid="px-run-direction" data-status={run.status}>
        <h3 id="px-run-h" class="nx-h2">Run direction</h3>
        <p class="mt-1 text-xs text-ink-3">
          {[run.games?.offense != null ? `${off}: ${gamesWords(run.games.offense)}` : "", run.games?.defense != null ? `${def}: ${gamesWords(run.games.defense)}` : ""].filter(Boolean).join(". ")}{run.games ? ". " : ""}Runs each way, how many were successful and how many were stopped, with the share when there are enough runs. Left and right are the offense’s.
        </p>
        {#if lines.length && run.directions?.length}
          <!-- svelte-ignore a11y_no_noninteractive_tabindex (a scrolling region the keyboard can reach) -->
          <div class="mt-3 overflow-x-auto rounded-md border border-line focus-visible:outline-offset-[-3px]" tabindex="0" role="region" aria-label="Runs by direction" data-scroll data-testid="px-run-scroll">
            <table class="w-full min-w-max border-separate border-spacing-0 text-left text-xs" data-testid="px-run-strip">
              <thead>
                <tr>
                  <th scope="col" class="sticky left-0 z-10 border-r border-b border-line bg-surface px-2.5 py-2 font-semibold text-ink-3">Direction</th>
                  {#each run.directions as x (x.key)}<th scope="col" class="border-b border-line px-2.5 py-2 text-right font-semibold whitespace-nowrap text-ink-3">{x.label}</th>{/each}
                </tr>
              </thead>
              {#each lines as l (l.key)}
                <tbody class="tabnum" data-testid="px-run-row" data-row={l.key}>
                  <tr>
                    <th scope="rowgroup" colspan={run.directions.length + 1} class="border-t border-line bg-raised px-2.5 pt-2 pb-1.5 text-left"><span class="sticky left-2.5 inline-block text-[13px] font-bold" data-testid="px-run-who">{l.label}{#if l.sub}<small class="ml-2 text-[11px] font-normal text-ink-3">{l.sub}</small>{/if}</span></th>
                  </tr>
                  {#each LINES as k (k.key)}
                    <tr data-line={k.key}>
                      <th scope="row" class="sticky left-0 z-10 border-r border-line bg-surface px-2.5 py-1 text-left font-normal {k.key === 'runs' ? 'text-ink-2' : 'text-ink-3'}">{k.label}</th>
                      {#each run.directions as x (x.key)}
                        {@const c = cellOf(l.line, x.key)}
                        <td class="px-2.5 py-1 text-right whitespace-nowrap {k.key === 'runs' ? 'text-sm font-bold' : k.key === 'success' ? 'text-ink' : 'text-ink-2'}" data-dir={x.key}>{k.say(c)}</td>
                      {/each}
                    </tr>
                  {/each}
                </tbody>
              {/each}
            </table>
          </div>
          <p class="mt-1.5 text-xs text-ink-3 @min-[36rem]/nx:hidden">Swipe the table sideways for the right side.</p>
        {:else}
          <p class="mt-2 text-[13px] text-ink-2">No run with a recorded direction in these games.</p>
        {/if}
        {#if unlocated}<p class="mt-2 text-xs text-ink-3" data-testid="px-unlocated">{unlocated} have no recorded direction and are not in the table.</p>{/if}
        <Limit sent={run.limit} kind="run" />
      </section>
    {:else}
      {@render quiet("px-run-h", "Run direction", "px-run-direction")}
    {/if}

    {#if d.definitions?.length || d.sources?.length}
      <details class="nx-panel px-4" data-testid="px-about">
        <summary class="flex min-h-12 items-center gap-2 text-sm font-bold"><span class="chev" aria-hidden="true">›</span>What these numbers mean, and where they come from</summary>
        <dl class="space-y-2.5 pb-3 text-[13px] leading-snug">
          {#each d.definitions ?? [] as x (x.term)}<div><dt class="font-bold">{x.term}</dt><dd class="text-ink-2">{x.words}</dd></div>{/each}
        </dl>
        <ul class="space-y-2 border-t border-line py-3 text-[13px] leading-snug">
          {#each d.sources ?? [] as s (s.key)}<li><b>{s.label}</b>{#if s.provider}<span class="text-ink-2">{`, ${s.provider}`}</span>{/if}{#if s.note}<span class="block text-xs text-ink-3">{s.note}</span>{/if}</li>{/each}
        </ul>
        <p class="border-t border-line py-3 text-xs text-ink-3">Research only: nothing here changes a projection, a start or sit call, or a rank.</p>
      </details>
    {/if}
  {:else if ev.error}
    <section class="nx-panel p-4" aria-labelledby="px-none-h" data-testid="px-unavailable">
      <h3 id="px-none-h" class="nx-h2">Pass rush, protection and run direction</h3>
      <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
    </section>
  {:else}
    <div class="nx-panel" role="status" data-testid="px-loading"><span class="sr-only">Loading the pass rush, the protection and the run direction…</span><div class="ll-skel h-24 rounded-none"></div></div>
  {/if}
</div>
