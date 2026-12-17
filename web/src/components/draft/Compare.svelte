<script lang="ts">
  // The manager comparison across seasons (GET /api/draft-intel?view=compare; league_lab.manager_scout.compare): per
  // manager the draft return against comparable pick cost, the picks behind it, activity (transactions per season),
  // trade partners with the deals themselves, and potential partners whose roster needs complement each other today
  // (dated, with the evidence). Nothing estimates anyone's willingness to trade. A season Sleeper does not serve is
  // "unavailable" and named — never a zero. The picked manager's detail opens under the table with a way back to his row.
  import { draftIntelPath, type DraftCompare, type DraftCompareManager, type DraftReturnRow } from "../../lib/api";
  import { Remote } from "../../lib/remote.svelte";
  import Card from "../Card.svelte";
  import ErrorCard from "../ErrorCard.svelte";

  let { league, team, picked, onpick, onauth }: { league: string; team: number | null; picked: string | null; onpick: (uid: string) => void; onauth: () => void } = $props();

  const r = new Remote<DraftCompare>();
  $effect(() => r.load(draftIntelPath(league, team, { view: "compare" }), onauth));
  const c = $derived(r.data);
  const managers = $derived((c?.managers ?? []).filter((m) => m.in_league_now));
  const gone = $derived((c?.managers ?? []).filter((m) => !m.in_league_now));
  const sel = $derived<DraftCompareManager | null>(managers.find((m) => m.user_id === picked) ?? managers.find((m) => m.you) ?? managers[0] ?? null);
  const dr = $derived(c?.draft_return);
  const seasons = $derived(c?.activity?.seasons_counted ?? []);
  const value = $derived(dr?.measure === "value_over_slot");
  const num = (v: number | null | undefined, signed = false) => (v === null || v === undefined ? "—" : `${signed && v > 0 ? "+" : ""}${value ? Math.round(v).toLocaleString() : v.toFixed(1)}`);
  const unitShort = $derived(dr?.measure === "value_over_slot" ? "value over the slot, per pick" : dr?.measure === "points_slots" ? "slots gained, per pick" : "points over the round, per pick");
  const REASON: Record<string, string> = { no_points: "no player points served", not_served: "not served by Sleeper", not_started: "not started yet", not_graded: "not graded", no_picks_counted: "no pick counted" };
  const unavailable = (xs: { season: number; reason: string }[]) => xs.map((x) => `${x.season} (${REASON[x.reason] ?? x.reason})`).join(", ");
  const pickLine = (p: DraftReturnRow) => `${p.season} R${p.round}, pick ${p.pick_no}: ${p.player_name} (${p.position === "other" ? "K / DEF" : p.position})`;
  const act = (m: DraftCompareManager, s: number) => m.activity[String(s)];
  function back() {
    const row = document.querySelector<HTMLElement>(`[data-testid="compare-row"][data-key="${sel?.user_id}"]`);
    row?.scrollIntoView({ block: "center" });
    row?.focus({ preventScroll: true });
  }
</script>

{#if r.failure}
  <ErrorCard failure={r.failure} onretry={() => r.retry()} />
{:else if c && !c.available}
  <Card testid="compare-unavailable"><p class="text-base text-ink-2">{c.words ?? "The comparison is unavailable for this league."}</p></Card>
{:else if !c || !dr}
  <div class="space-y-3" aria-label="Loading" data-testid="compare-loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
{:else}
  <div class="space-y-4" data-testid="compare">
    <Card testid="compare-table">
      <h2 class="text-base font-bold text-ink">Managers compared across seasons</h2>
      <p class="mt-0.5 text-sm text-ink-3" data-testid="compare-scope">{c.scope_words}</p>
      <p class="mt-2 text-sm text-ink-2" data-testid="compare-return-words">
        <span class="font-semibold text-ink">Draft return:</span>
        {dr.words}
        {#if dr.available}Seasons counted: {dr.seasons_counted.join(", ")}.{/if}
        {#if dr.seasons_unavailable.length}<span data-testid="compare-return-unavailable">Unavailable: {unavailable(dr.seasons_unavailable)}.</span>{/if}
      </p>
      <p class="mt-1 text-sm text-ink-2" data-testid="compare-activity-words">
        <span class="font-semibold text-ink">Activity:</span>
        {c.activity?.words}
        {#if !seasons.length}<span>Unavailable for every season read.</span>{/if}
      </p>
      <div class="mt-3 divide-y divide-line border-y border-line">
        <div class="ll-crow grid items-end gap-x-3 py-1 text-ink-3" aria-hidden="true">
          <span class="ll-label">Manager</span>
          <span class="ll-label text-right">Draft return</span>
          <span class="ll-label text-right">Picks</span>
          <span class="ll-label ll-cwide text-right">Above cost</span>
          <span class="ll-label text-right">Moves</span>
          <span class="ll-label ll-cwide text-right">Trades</span>
        </div>
        {#each managers as m (m.user_id)}
          {@const moves = seasons.length ? seasons.reduce((n, s) => n + (act(m, s)?.total ?? 0), 0) : null}
          {@const trades = seasons.length ? seasons.reduce((n, s) => n + (act(m, s)?.trades ?? 0), 0) : null}
          <button
            type="button"
            class="ll-crow grid w-full items-center gap-x-3 py-2 text-left text-sm transition-colors hover:bg-raised/60 {sel?.user_id === m.user_id ? 'bg-accent-soft' : ''}"
            aria-pressed={sel?.user_id === m.user_id}
            aria-label="{m.display_name}{m.you ? ' (you)' : ''}: draft return {m.draft.available ? `${num(m.draft.avg_over, true)} ${unitShort}, ${m.draft.picks} picks` : 'unavailable'}; {moves === null
              ? 'activity unavailable'
              : `${moves} moves, ${trades} trades`}"
            onclick={() => onpick(m.user_id)}
            data-testid="compare-row"
            data-key={m.user_id}
            data-you={m.you || undefined}
          >
            <span class="min-w-0 truncate pl-1 {m.you ? 'font-bold text-accent' : 'font-semibold text-ink'}" title={m.team_name}>{m.display_name}{m.you ? " (you)" : ""}</span>
            <span class="tabnum text-right font-semibold {m.draft.available ? ((m.draft.avg_over ?? 0) >= 0 ? 'text-ink' : 'text-ink-2') : 'text-ink-3'}" data-testid="compare-return"
              >{m.draft.available ? num(m.draft.avg_over, true) : "unavailable"}</span
            >
            <span class="tabnum text-right text-ink-2">{m.draft.available ? m.draft.picks : "—"}</span>
            <span class="tabnum ll-cwide text-right text-ink-2">{m.draft.available ? `${m.draft.above} of ${m.draft.measured ?? m.draft.picks}` : "—"}</span>
            <span class="tabnum text-right text-ink-2" data-testid="compare-moves">{moves === null ? "unavailable" : moves}</span>
            <span class="tabnum ll-cwide text-right text-ink-2">{trades === null ? "—" : trades}</span>
          </button>
        {/each}
      </div>
      <p class="mt-2 text-xs text-ink-3">
        Draft return is {unitShort}{dr.available ? `, over ${dr.seasons_counted.length} season${dr.seasons_counted.length === 1 ? "" : "s"}` : ""}. Moves are completed trades, waiver claims and free-agent adds{seasons.length ? ` in ${seasons.join(", ")}` : ""}. Pick a
        manager for the picks and deals behind the numbers.
      </p>
      {#if gone.length}<p class="mt-1 text-xs text-ink-3">No longer in the league: {gone.map((m) => `${m.display_name} (${m.tenure.seasons.join(", ")})`).join("; ")}.</p>{/if}
    </Card>

    {#if sel}
      <div class="scroll-mt-3" data-testid="compare-detail" data-key={sel.user_id}>
        <Card title={sel.you ? "Your seasons" : `${sel.display_name}'s seasons`} tone={sel.you ? "accent" : undefined}>
          <button type="button" class="mb-2 inline-flex min-h-9 items-center gap-1 rounded-md border border-line-strong bg-page px-3 text-sm font-semibold text-ink-2 hover:border-accent wide:hidden" onclick={back} data-testid="compare-back"
            ><span aria-hidden="true">↑</span> Back to {sel.you ? "your" : `${sel.display_name}'s`} row</button
          >
          <p class="text-sm text-ink-3">{sel.team_name} · manager in {sel.tenure.words}</p>
          <div class="mt-3 grid gap-4 wide:grid-cols-2">
            <section data-testid="detail-draft">
              <h3 class="ll-label">Pick to player: against comparable pick cost</h3>
              {#if sel.draft.available}
                <p class="mt-1 text-sm text-ink-2">
                  <strong class="text-ink">{num(sel.draft.avg_over, true)}</strong>
                  {unitShort} over {sel.draft.measured ?? sel.draft.picks} measured pick{(sel.draft.measured ?? sel.draft.picks) === 1 ? "" : "s"} ({sel.draft.seasons.join(", ")}); {sel.draft.above} above the cost of the pick{sel.draft.rank ? `; ${sel.draft.rank} of ${dr.managers_ranked} managers` : ""}.{sel.draft.unmeasured ? ` ${sel.draft.unmeasured} more pick${sel.draft.unmeasured === 1 ? " is" : "s are"} not on the value list: left out, never counted as 0.` : ""}
                </p>
                <h4 class="mt-2 text-xs font-semibold text-ink-2">Most over the cost</h4>
                <ul class="mt-0.5 space-y-0.5 text-sm text-ink-2" data-testid="detail-best">
                  {#each sel.draft.best ?? [] as p (`${p.season}-${p.pick_no}`)}<li class="tabular-nums">{pickLine(p)} <span class="font-semibold text-ink">{num(p.over, true)}</span> <span class="text-ink-3">({p.value === null ? "not on the value list" : num(p.value)})</span></li>{/each}
                </ul>
                {#if sel.draft.worst?.length}
                  <h4 class="mt-2 text-xs font-semibold text-ink-2">Most under the cost</h4>
                  <ul class="mt-0.5 space-y-0.5 text-sm text-ink-2" data-testid="detail-worst">
                    {#each sel.draft.worst as p (`${p.season}-${p.pick_no}`)}<li class="tabular-nums">{pickLine(p)} <span class="font-semibold text-ink">{num(p.over, true)}</span> <span class="text-ink-3">({p.value === null ? "not on the value list" : num(p.value)})</span></li>{/each}
                  </ul>
                {/if}
                <details class="mt-2 text-xs text-ink-3">
                  <summary class="cursor-pointer text-accent">The cost baseline</summary>
                  <p class="mt-1 tabular-nums">{dr.baseline.map((b) => `${b.label}: ${num(b.rate)} (${b.picks} picks)`).join(" · ")}</p>
                </details>
              {:else}
                <p class="mt-1 text-sm text-ink-3" data-testid="detail-draft-unavailable">Unavailable: {dr.available ? "none of this manager's picks falls in a season that could be counted" : dr.words}</p>
              {/if}
            </section>
            <section data-testid="detail-activity">
              <h3 class="ll-label">Activity by season</h3>
              {#if Object.keys(sel.activity).length}
                <table class="mt-1 w-full text-sm tabular-nums">
                  <thead><tr class="text-left text-xs text-ink-3"><th class="font-semibold">Season</th><th class="text-right font-semibold">Trades</th><th class="text-right font-semibold">Waivers</th><th class="text-right font-semibold">Free agents</th><th class="text-right font-semibold">All</th></tr></thead>
                  <tbody>
                    {#each Object.entries(sel.activity) as [s, a] (s)}
                      <tr class="border-t border-line text-ink-2"><td>{s}</td><td class="text-right">{a.trades}</td><td class="text-right">{a.waivers}</td><td class="text-right">{a.free_agents}</td><td class="text-right font-semibold text-ink">{a.total}</td></tr>
                    {/each}
                  </tbody>
                </table>
              {:else}
                <p class="mt-1 text-sm text-ink-3">Unavailable: no season's transactions could be read for this manager.</p>
              {/if}
              {#if c.activity?.seasons_unavailable.length}<p class="mt-1 text-xs text-ink-3" data-testid="detail-activity-unavailable">Unavailable: {unavailable(c.activity.seasons_unavailable)}.</p>{/if}
            </section>
            <section data-testid="detail-partners">
              <h3 class="ll-label">Trade partners</h3>
              {#if sel.partners.length}
                <ul class="mt-1 space-y-2 text-sm">
                  {#each sel.partners as p (p.user_id)}
                    <li data-testid="partner" data-recurring={p.recurring || undefined}>
                      <details>
                        <summary class="cursor-pointer text-ink-2">
                          <span class="font-semibold text-ink">{p.display_name}</span>: {p.trades} trade{p.trades === 1 ? "" : "s"} ({p.seasons.join(", ")}){#if p.recurring}
                            <span class="ml-1 inline-flex rounded-sm bg-accent-soft px-1 text-[10px] leading-4 font-bold tracking-wide text-ink uppercase">recurring</span>{/if}
                          <span class="text-accent">· the deals</span>
                        </summary>
                        <ul class="mt-1 space-y-1.5 border-l-2 border-line pl-3" data-testid="deals">
                          {#each p.deals as dl (dl.transaction_id)}
                            <li data-testid="deal">
                              <span class="tabnum text-ink-3">{dl.date ?? "date not served"}{dl.week ? ` · week ${dl.week}` : ""}</span>
                              {#each dl.sides as sd (sd.roster_id)}
                                <span class="block text-ink-2"
                                  ><span class="font-semibold text-ink">{sd.manager}</span> got
                                  {[...sd.players.map((x) => `${x.name} (${x.position === "other" ? "—" : x.position})`), ...sd.picks.map((x) => x.label.replace(/s's\b/g, "s'")), ...(sd.faab ? [`$${sd.faab} of waiver budget`] : [])].join(", ") || "nothing listed"}</span
                                >
                              {/each}
                            </li>
                          {/each}
                        </ul>
                      </details>
                    </li>
                  {/each}
                </ul>
                <p class="mt-1 text-xs text-ink-3">{c.trades?.recurring_words}</p>
              {:else if seasons.length}
                <p class="mt-1 text-sm text-ink-2" data-testid="partners-none">No completed trade in {seasons.join(", ")}.</p>
              {:else}
                <p class="mt-1 text-sm text-ink-3">Unavailable: no season's trades could be read.</p>
              {/if}
            </section>
            <section data-testid="detail-fits">
              <h3 class="ll-label">Potential partners: complementary roster needs</h3>
              {#if !c.fits?.available}
                <p class="mt-1 text-sm text-ink-3" data-testid="fits-unavailable">Unavailable: {c.league_type === "redraft" && !sel.need ? "no roster to read yet" : "the rosters could not be read"}.</p>
              {:else if sel.fits.length}
                <ul class="mt-1 space-y-2 text-sm">
                  {#each sel.fits as f (f.user_id)}
                    <li data-testid="fit" data-mutual={f.mutual || undefined}>
                      <span class="font-semibold text-ink">{f.display_name}</span>
                      <span class="inline-flex rounded-sm px-1 text-[10px] leading-4 font-bold tracking-wide uppercase {f.mutual ? 'bg-accent-soft text-ink' : 'bg-sunken text-ink-2'}">{f.mutual ? "both ways" : "one way"}</span>
                      <span class="text-ink-2">
                        {f.get.length ? `has spare ${f.get.join(", ")}` : ""}{f.get.length && f.give.length ? "; " : ""}{f.give.length ? `is short or thin at ${f.give.join(", ")}` : ""}</span
                      >
                      <ul class="mt-0.5 text-xs text-ink-3">{#each f.evidence as e (e)}<li>{e}</li>{/each}</ul>
                    </li>
                  {/each}
                </ul>
              {:else}
                <p class="mt-1 text-sm text-ink-2" data-testid="fits-none">No roster complements this one today{sel.need ? `: ${sel.need.words.toLowerCase()}` : ""}</p>
              {/if}
              {#if c.fits?.available}<p class="mt-1 text-xs text-ink-3" data-testid="fits-as-of">Rosters as of {c.fits.as_of}. {c.fits.words}</p>{/if}
            </section>
          </div>
        </Card>
      </div>
    {/if}
  </div>
{/if}

<style>
  .ll-crow {
    grid-template-columns: minmax(0, 1fr) 5.5rem 3rem 5.5rem;
  }
  .ll-cwide {
    display: none;
  }
  @media (min-width: 40rem) {
    .ll-crow {
      grid-template-columns: minmax(0, 1.4fr) 7rem 4rem 6rem 6rem 4rem;
    }
    .ll-cwide {
      display: block;
    }
  }
</style>
