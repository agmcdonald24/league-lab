<script lang="ts">
  // ---- MW-2 (ISAF mobile navigation, PR 2): a dynasty league's long-term row under the weekly decision — the
  // roster's dynasty market value (DynastyProcess, GET /api/dynasty: its rank in the league, labelled apart from the
  // weekly lineup rank), the taxi squad (omitted when the league has none or does not say: unknown is not zero) and
  // the upcoming class (GET /api/prospects: our prospect board's class). Fetched after the page shows, never
  // blocking it; a part that does not answer is left out. Shown in the offseason too.
  import { dynastyPath, get, peek, prospectsPath, teamPicksPath, type Dynasty, type Prospects, type TeamPicks } from "../../lib/api";
  import { withContext } from "../../lib/md";

  let { league, team }: { league: string; team: number } = $props();
  const ctx = $derived({ league, team });
  let dyn = $state<Dynasty | null>(null);
  let pros = $state<Prospects | null>(null);
  let picks = $state<TeamPicks | null>(null); // ---- WK-A: the pick inventory (GET /api/team/picks, PR 3's My Picks)

  function load<T>(path: string, set: (v: T | null) => void, still: () => boolean) {
    const hit = peek<T>(path);
    if (hit) return set(hit);
    set(null);
    get<T>(path)
      .then((v) => still() && set(v))
      .catch(() => {});
  }
  $effect(() => {
    const l = league;
    const t = team;
    const still = () => league === l && team === t;
    load<Dynasty>(dynastyPath(l, null, t), (v) => (dyn = v), still);
    load<Prospects>(prospectsPath(null), (v) => (pros = v), still);
    load<TeamPicks>(teamPicksPath(l, t), (v) => (picks = v), still);
  });
  const you = $derived(dyn?.available ? (dyn.you ?? null) : null);
  const ord = (n: number) => {
    const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
    return `${n}${s}`;
  };
  const taxi = $derived(you && you.n_taxi != null ? `${you.n_taxi}${you.taxi_slots ? ` of ${you.taxi_slots}` : ""}` : null);
  // ---- WK-A: "2027 · 4 picks" — the first season's owned count, only when ownership is known (unknown is not zero)
  const pickLine = $derived.by(() => {
    if (!picks?.available || picks.ownership_known === false) return null;
    const s = picks.by_season?.[0];
    return s ? `${s.season} · ${s.owned} ${s.owned === 1 ? "pick" : "picks"}` : null;
  });
  const classYear = $derived(pros?.available ? (pros.class_year ?? null) : null);
</script>

<section class="rounded-lg border border-line bg-surface px-inset py-3" style="box-shadow:var(--ll-shadow)" data-testid="long-term">
  <h2 class="ll-label">Long term · dynasty</h2>
  <ul class="mt-1.5 grid grid-cols-1 gap-x-gap gap-y-1 text-sm sm:grid-cols-2">
    <li data-testid="long-term-value">
      <a class="flex min-h-11 flex-col justify-center rounded-sm hover:bg-raised" href={withContext("/dynasty", ctx)}>
        <span class="text-xs text-ink-3">Dynasty market value</span>
        <span class="font-semibold text-ink">{you ? `${ord(you.rank)} of ${you.of} · ${you.total.toLocaleString("en-US")}` : "—"} <span class="text-accent">›</span></span>
      </a>
    </li>
    {#if taxi}
      <li data-testid="long-term-taxi">
        <a class="flex min-h-11 flex-col justify-center rounded-sm hover:bg-raised" href={withContext("/team", ctx)}>
          <span class="text-xs text-ink-3">Taxi squad</span>
          <span class="font-semibold text-ink">{taxi} <span class="text-accent">›</span></span>
        </a>
      </li>
    {/if}
    {#if pickLine}
      <li data-testid="long-term-picks">
        <a class="flex min-h-11 flex-col justify-center rounded-sm hover:bg-raised" href={withContext("/team", ctx)}>
          <span class="text-xs text-ink-3">Pick inventory</span>
          <span class="font-semibold text-ink">{pickLine} <span class="text-accent">›</span></span>
        </a>
      </li>
    {/if}
    <li data-testid="long-term-class">
      <a class="flex min-h-11 flex-col justify-center rounded-sm hover:bg-raised" href={withContext(classYear ? `/prospects?class=${classYear}` : "/prospects", ctx)}>
        <span class="text-xs text-ink-3">Upcoming class</span>
        <span class="font-semibold text-ink">{classYear ? `${classYear} prospects` : "Prospect board"} <span class="text-accent">›</span></span>
      </a>
    </li>
  </ul>
</section>
