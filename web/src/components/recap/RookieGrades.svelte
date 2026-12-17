<script lang="ts">
  // A dynasty league's rookie drafts in hindsight. The grade is the franchise's (the roster across managers); where a
  // roster changed hands the row says so and opens to each manager's own picks, and the hit rate is shown per class
  // year with the class's age — a first-round hit apart from a later-round one.
  import type { RecapFranchise, RecapRookieDrafts } from "../../lib/api";
  import { n1, ordinal, pct, plural, seasonsWord, signed, signed0 } from "../../lib/recap";
  import { route } from "../../lib/router.svelte";
  import { positionColor } from "../../lib/theme";
  import Chips from "../Chips.svelte";

  let { rd, isYou, only, onparam }: { rd: RecapRookieDrafts; isYou: (rid: number | null | undefined) => boolean; only: number | null; onparam: (u: Record<string, string | null>) => void } = $props();

  const franchises = $derived(rd.franchises ?? []);
  const byValue = $derived(rd.lens === "value");
  const GRADES = $derived([...(byValue ? [{ key: "over", label: "Overall" }, { key: "value", label: "Value per pick" }] : []), { key: "hits", label: "Hit rate" }, { key: "slot", label: "Beat the slot" }]);
  const ratesWord = $derived((rd.slot_rates ?? []).map((r) => (r.rate == null ? `${r.label} not priced` : `${r.label} ${Math.round(r.rate).toLocaleString()}`)).join(", "));
  const topN = $derived(rd.classes?.[0]?.hit_top_n ?? 12);
  const GRADE_WORDS: Record<string, string> = $derived({
    over: `Each player's value today minus the going rate of his slot, per priced pick. Going rates, from this league's own picks: ${ratesWord}. Fewer picks is not a penalty.`,
    value: "Dynasty value of the players drafted, divided by picks made. Rewards early picks.",
    hits: `A hit is a pick in the top ${topN} of his own class by today's ${byValue ? "value, counted over the picks the value list prices" : "points"}. First-round hits and later-round hits are counted apart; open a team for its classes year by year.`,
    slot: "How many places above or below its pick number each player ranks today, averaged. A pick that lands where it was taken is 0.",
  });
  const grade = $derived.by(() => {
    const g = route.current.params.get("grade");
    return GRADES.some((x) => x.key === g) ? (g as string) : byValue ? "over" : "slot";
  });
  const rankOf = (m: RecapFranchise) => (grade === "over" ? m.rank_by_value_over_slot : grade === "value" ? m.rank_by_value_per_pick : grade === "hits" ? m.rank_by_hit_rate : m.rank_by_slots) ?? 99;
  const letter = (rank: number, n: number) => (n <= 1 ? "A" : (["A", "B", "C", "D", "F"][Math.min(4, Math.floor(((rank - 1) / (n - 1)) * 5))] ?? "F"));
  // a franchise with too few priced picks is not graded or ranked by any measure: it keeps its numbers, below the rest
  const withheld = (m: RecapFranchise) => m.grade_status === "withheld";
  const nGraded = $derived(franchises.filter((m) => !withheld(m)).length);
  const ranked = $derived(
    franchises
      .map((m) => ({ ...m, grade: (withheld(m) ? null : letter(rankOf(m), nGraded)) as RecapFranchise["grade"] }))
      .sort((a, b) => Number(withheld(a)) - Number(withheld(b)) || rankOf(a) - rankOf(b))
      .filter((m) => only == null || m.roster_id === only),
  );
  const cov = $derived(byValue ? rd.coverage : null);
  const judged = (m: RecapFranchise) => (byValue && m.priced_picks != null ? m.priced_picks : m.picks);
  const hitsOf = (n: number, of: number | null | undefined, priced: number | null | undefined) => {
    const d = byValue && priced != null ? priced : of;
    return d ? `${n} of ${d}` : `none of ${of} priced`;
  };
  const classOf = (p: { season: number }) => (rd.drafts ?? []).find((x) => x.season === p.season);
  const ofClass = (p: { season: number }) => (byValue && classOf(p)?.unpriced_picks ? "" : " of the class");
  const measure = (m: RecapFranchise) =>
    grade === "over" ? signed0(m.avg_value_over_slot) : grade === "value" ? (m.value_per_pick == null ? "—" : Math.round(m.value_per_pick).toLocaleString()) : grade === "hits" ? (m.hit_rate == null ? "no priced pick" : `${pct(m.hit_rate)} (${m.hits} of ${judged(m)})`) : signed(m.avg_slots);
  const valueWord = (v: number | null | undefined) => (v == null ? "no market value" : `value ${Math.round(v).toLocaleString()}`);
  const gradedDrafts = $derived((rd.drafts ?? []).filter((x) => x.available));
  const ungraded = $derived((rd.drafts ?? []).filter((x) => !x.available));
  const gradeColor = (g: string) => ({ A: "var(--ll-good)", B: "var(--ll-accent)", C: "var(--ll-ink-3)", D: "var(--ll-bad)", F: "var(--ll-bad)" })[g] ?? "var(--ll-ink-3)";
  const ageWord = (y: number) => (y <= 0 ? "this year's class" : y === 1 ? "1 year old" : `${y} years old`);
  const who = (p: { franchise: string | null; team_name: string | null; manager_name: string | null; by_current_manager?: boolean | null }) =>
    `${p.franchise ?? p.team_name}${p.by_current_manager === false && p.manager_name ? `, picked by ${p.manager_name}` : ""}`;
</script>

<p class="mb-2 text-sm text-ink-2" data-testid="rookies-lens">
  {plural(rd.n_graded ?? 0, "rookie draft")}, {byValue ? "each pick judged by the player's dynasty value today." : "each pick judged by points scored in this league since the draft."}
  <span data-testid="rookies-scope">Grades are per franchise; a team that changed hands shows each manager's own picks.</span>
</p>
<Chips items={GRADES} current={grade} label="Grade by" testid="recap-grade" onpick={(k) => onparam({ grade: k === (byValue ? "over" : "slot") ? null : k })} />
<p class="mt-1.5 mb-1 text-xs text-ink-3" data-testid="recap-grade-words">{GRADE_WORDS[grade]}</p>
<p class="mb-3 text-xs text-ink-3" data-testid="rookies-classes">
  Classes graded: {(rd.classes ?? []).filter((c) => c.graded).map((c) => `${c.season} (${ageWord(c.class_age_years)})`).join(", ")}. A class is only ranked against itself.
  {#if cov?.unpriced_picks}<span data-testid="rookies-coverage">{cov.priced_picks} of {cov.picks} picks are priced; the rest are left out, never counted as 0.</span>{/if}
</p>

<div class="grid gap-x-6 wide:grid-cols-2">
  {#each ranked as m (m.roster_id)}
    <details class="min-w-0 border-b border-line" data-testid="franchise-row" data-grade-status={m.grade_status} data-you={isYou(m.roster_id) || undefined} data-changed-hands={m.changed_hands || undefined}>
      <summary class="flex min-h-11 cursor-pointer list-none items-center gap-3 py-1.5 text-sm [&::-webkit-details-marker]:hidden">
        {#if m.grade}
          <span class="inline-grid h-7 w-7 shrink-0 place-items-center rounded-md text-sm font-black text-white" style="background:{gradeColor(m.grade)}" data-testid="franchise-grade">{m.grade}</span>
        {:else}
          <span class="inline-grid h-7 w-7 shrink-0 place-items-center rounded-md border border-line text-sm font-bold text-ink-3" data-testid="franchise-grade" title="Not graded" aria-label="Not graded">–</span>
        {/if}
        <span class="min-w-0 flex-1">
          <span class="block truncate font-semibold {isYou(m.roster_id) ? 'text-accent' : 'text-ink'}">{m.team_name ?? m.manager_name}{isYou(m.roster_id) ? " (you)" : ""}</span>
          <span class="block truncate text-xs text-ink-2">
            {#if m.changed_hands && m.current_manager}
              <span data-testid="franchise-tenure">Franchise record · {m.current_manager.name} since {m.current_manager.seasons[0]}: {plural(m.current_manager.picks, "pick")} of these {m.picks}</span>
            {:else}{byValue && m.unpriced_picks ? `${m.priced_picks} of ${m.picks} priced` : plural(m.picks, "pick")}{m.best_pick ? ` · best: ${m.best_pick.player_name} (${m.best_pick.season}, pick ${m.best_pick.pick_no})` : ""}{/if}
          </span>
        </span>
        <span class="tabnum shrink-0 text-base font-bold text-ink" data-testid="franchise-number">{measure(m)}</span>
      </summary>
      <div class="pb-2 pl-10 text-xs text-ink-2" data-testid="franchise-detail">
        {#if byValue && m.unpriced_picks}
          <p class="mb-1" data-testid="franchise-coverage">{m.grade_status === "withheld" ? `Not graded: ${m.coverage_words}, too few to mean anything.` : m.grade_status === "partial" ? `Partial grade: ${m.coverage_words}. The unpriced picks are left out, not counted as 0.` : `${m.coverage_words}. The unpriced picks are left out, not counted as 0.`}</p>
        {/if}
        <table class="w-full tabnum">
          <thead class="ll-label text-left"><tr><th class="py-0.5 pr-2">Class</th><th class="py-0.5 pr-2 text-right">{byValue && m.unpriced_picks ? "Priced" : "Picks"}</th><th class="py-0.5 pr-2 text-right">Round 1 hits</th><th class="py-0.5 pr-2 text-right">Later hits</th><th class="py-0.5">Picked by</th></tr></thead>
          <tbody>
            {#each m.by_class ?? [] as c (c.season)}
              <tr data-testid="class-row"><td class="py-0.5 pr-2">{c.season} <span class="text-ink-3">({ageWord(c.class_age_years)})</span></td><td class="py-0.5 pr-2 text-right">{byValue && m.unpriced_picks ? `${c.priced_picks ?? 0} of ${c.picks}` : c.picks}</td><td class="py-0.5 pr-2 text-right">{c.r1_picks ? hitsOf(c.r1_hits, c.r1_picks, c.r1_priced) : "no first"}</td><td class="py-0.5 pr-2 text-right">{c.later_picks ? hitsOf(c.later_hits, c.later_picks, c.later_priced) : "none"}</td><td class="py-0.5">{c.managers.join(", ") || "not known"}</td></tr>
            {/each}
          </tbody>
        </table>
        {#if (m.by_manager ?? []).length > 1}
          <ul class="mt-1 space-y-0.5" data-testid="manager-records">
            {#each m.by_manager ?? [] as mg (mg.user_id ?? mg.name)}
              <li data-testid="manager-record" data-current={mg.current || undefined}>
                <span class="font-semibold text-ink">{mg.name}</span>{mg.seasons.length ? ` (${seasonsWord(mg.seasons)}${mg.current ? ", manager now" : ""})` : ""}: {mg.picks
                  ? `${plural(mg.picks, "pick")}, ${plural(mg.hits, "hit")} (round 1: ${hitsOf(mg.r1_hits, mg.r1_picks, mg.r1_priced)}; later: ${hitsOf(mg.later_hits, mg.later_picks, mg.later_priced)})`
                  : "no rookie pick yet"}
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    </details>
  {/each}
</div>

{#if only == null}
  <div class="mt-3 grid gap-3 wide:grid-cols-2">
    {#if rd.best_rookies.length}
      <div class="min-w-0">
        <h4 class="ll-label mb-1">Best rookies drafted</h4>
        <ol class="space-y-0.5 text-sm">
          {#each rd.best_rookies.slice(0, 5) as p (`${p.season}-${p.sleeper_player_id}`)}
            <li class="flex justify-between gap-2"><span class="min-w-0 truncate"><span style="color:{positionColor(p.position)}" class="font-bold">{p.position}</span> {p.player_name} <span class="text-ink-3">({p.season} pick {p.pick_no}, {who(p)})</span></span><span class="tabnum shrink-0 text-ink-2">{byValue ? valueWord(p.dynasty_value) : n1(p.points_since)}</span></li>
          {/each}
        </ol>
      </div>
    {/if}
    <div class="min-w-0 space-y-2">
      {#each gradedDrafts as dr (dr.draft_id)}
        <div class="rounded-md bg-sunken px-3 py-2 text-sm" data-testid="draft-grade">
          <div class="font-semibold text-ink">{dr.season} rookie draft <span class="font-normal text-ink-3">({byValue && dr.unpriced_picks ? `ranked among the ${dr.priced_picks} of ${dr.picks} priced` : `${dr.picks} picks, ${ageWord(dr.class_age_years ?? 0)}`})</span></div>
          {#if dr.steals?.length}<div class="text-ink-2"><span class="text-good">Steals:</span> {dr.steals.slice(0, 3).map((p) => `${p.player_name} (pick ${p.pick_no}, now ${ordinal(p.rank ?? 0)}${ofClass(p)}, ${who(p)})`).join("; ")}.</div>{/if}
          {#if dr.busts?.some((p) => (p.slots ?? 0) < 0)}<div class="text-ink-2"><span class="text-bad">Busts:</span> {dr.busts.filter((p) => (p.slots ?? 0) < 0).slice(0, 3).map((p) => `${p.player_name} (pick ${p.pick_no}, now ${ordinal(p.rank ?? 0)}, ${who(p)})`).join("; ")}.</div>{/if}
        </div>
      {/each}
    </div>
  </div>
{/if}
{#if ungraded.length}<p class="mt-2 text-xs text-ink-3">Not graded: {ungraded.map((x) => `the ${x.season} draft (${x.reason === "no_priced_pick" ? "the value list prices none of its picks" : "no player points"})`).join("; ")}.</p>{/if}
