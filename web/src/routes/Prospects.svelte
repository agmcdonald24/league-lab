<script lang="ts">
  // ---- DY-7 (Iteration 39): our prospect board — the next NFL draft class, seeded from college production and ranked by
  // hand (GET /api/prospects; api/league_lab_api/prospects.py; the table scripts/hosted_prospects.sql, the seed
  // scripts/prospects_seed.py; docs/DYNASTY.md § 4b). The same board for every visitor: no league is read. Our ranks come
  // first (ties kept, broken by the seed); a player we have not ranked sits below them in seed order, labelled as such.
  // The seed is production, not talent — the screen says so, with the caveats the source carries.
  import { prospectsPath, type Prospect, type Prospects } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";

  let { onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  const LEVELS = [
    { key: "all", label: "Every level" },
    { key: "FBS", label: "FBS" },
    { key: "FCS", label: "FCS" },
  ];
  const WHO = [
    { key: "all", label: "Everyone" },
    { key: "ranked", label: "Ranked by us" },
  ];
  const pos = $derived(POSITIONS.some((p) => p.key === route.current.params.get("position")) ? (route.current.params.get("position") as string) : "ALL");
  const level = $derived(LEVELS.some((l) => l.key === route.current.params.get("level")) ? (route.current.params.get("level") as string) : "all");
  const who = $derived(route.current.params.get("who") === "ranked" ? "ranked" : "all");
  const showAll = $derived(route.current.params.get("all") === "1");
  const classParam = $derived.by(() => {
    const c = Number(route.current.params.get("class"));
    return Number.isInteger(c) && c >= 2020 && c <= 2100 ? c : null;
  });

  const r = new Remote<Prospects>();
  $effect(() => r.load(prospectsPath(classParam), onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);
  const rows = $derived(
    (d?.rows ?? []).filter((x) => (pos === "ALL" || x.position === pos) && (level === "all" || x.level === level) && (who === "all" || x.ranked)),
  );
  const LIMIT = 60;
  const shown = $derived(showAll ? rows : rows.slice(0, LIMIT));
  const fmt = (v: number | null) => (v === null ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: 1 }));
  const whoWords = (x: Prospect) => `${x.year_word ?? ""}${x.eligible === "if redshirted" ? " · eligible if redshirted" : ""}`;
  const fbs = $derived(d?.by_level?.FBS ?? 0);
</script>

<main class="space-y-4" data-testid="prospects">
  <ScreenHead eyebrow="Research · Prospects" title={d?.class_year ? `The ${d.class_year} class: our board` : "Our prospect board"} testid="prospects-head">
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="prospects-answer"
          >{d.n_ranked
            ? `${d.n_ranked} of ${d.total} prospects ranked by us${d.ranked_words ? ` (last change ${d.ranked_words})` : ""}; the rest sit below them in seed order.`
            : `None of the ${d.total} prospects is ranked by us yet: the board is in seed order.`}
          The seed is the {d.season} college season's production, from {d.source.name} on {d.seeded_words ?? "an unknown date"}, not a talent grade. This is our board, not a consensus: there is none for this class yet.</span
        >
      {:else if d && !d.available}
        <span data-testid="prospects-answer">{d.words}</span>
      {:else}
        The next draft class, seeded from college production and ranked by hand.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(prospectsPath(classParam), onauth)} />
  {:else if d && !d.available}
    <Card testid="prospects-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      <p class="mt-1 text-sm text-ink-3">
        {#if d.reason === "empty"}The seed is written by the nightly from {d.source.name}'s college rosters and play data; the first run fills the board.{:else}The board is a table the nightly keeps; until it is there, nothing is shown rather than an empty list.{/if}
      </p>
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="prospects-tiles">
      <StatTile label="Class" value={d.class_year ?? "—"} caption="before the NFL draft" testid="tile-class" />
      <StatTile
        label="On the board"
        value={d.total ?? 0}
        caption={d.by_position ? `${d.by_position.QB} QB · ${d.by_position.RB} RB · ${d.by_position.WR} WR · ${d.by_position.TE} TE` : ""}
        testid="tile-board"
      />
      <StatTile label="Ranked by us" value={d.n_ranked ?? 0} caption={d.ranked_words ? `last change ${d.ranked_words}` : "none yet: seed order"} testid="tile-ranked" />
      <StatTile label="Seeded" value={d.seeded_words ?? "—"} size="sm" caption={`from the ${d.season} season · ${fbs} FBS`} testid="tile-seeded" />
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-[1.6fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
      <Card title="The board" testid="prospects-list">
        <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
          <div>
            <div class="ll-label mb-1">Position</div>
            <Chips items={POSITIONS} current={pos} label="Position" testid="prospects-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, all: null })} />
          </div>
          <div>
            <div class="ll-label mb-1">Level</div>
            <Chips items={LEVELS} current={level} label="Level" testid="prospects-level" onpick={(k) => setParams({ level: k === "all" ? null : k, all: null })} />
          </div>
          <div>
            <div class="ll-label mb-1">Who</div>
            <Chips items={WHO} current={who} label="Who" testid="prospects-who" onpick={(k) => setParams({ who: k === "all" ? null : k, all: null })} />
          </div>
        </div>
        <p class="mb-2 text-sm text-ink-3">
          A number in the accent color is our rank; a grey one is the seed's place (production order), where we have not ranked yet. Points are the season's {d.scoring_words}.
        </p>
        <div class="divide-y divide-line">
          <div class="hidden grid-cols-[2.5rem_1fr_minmax(0,1.4fr)_4.5rem_4rem] gap-2 pb-1.5 sm:grid">
            <span class="ll-label">#</span><span class="ll-label">Prospect</span><span class="ll-label">The season</span><span class="ll-label text-right">Points</span><span class="ll-label text-right">Per game</span>
          </div>
          {#each shown as x (x.athlete_id)}
            <div class="grid grid-cols-[2.5rem_1fr_4.5rem] gap-x-2 gap-y-0.5 py-2 sm:grid-cols-[2.5rem_1fr_minmax(0,1.4fr)_4.5rem_4rem] sm:items-start" data-testid="pr-row" data-ranked={x.ranked || undefined}>
              <span class="tabnum pt-0.5 text-sm font-bold {x.ranked ? 'text-accent' : 'text-ink-3'}" title={x.ranked ? "our rank" : "seed order"}>{x.ranked ? x.our_rank : x.seed_rank}</span>
              <span class="min-w-0">
                <span class="block truncate text-sm font-semibold text-ink"
                  >{x.name}{#if x.tier}<span class="ml-1.5 rounded-sm bg-sunken px-1.5 text-[11px] font-semibold text-ink-2" data-testid="pr-tier">tier {x.tier}</span>{/if}</span
                >
                <span class="block text-xs text-ink-3"
                  ><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{x.pos_rank}</span> · {x.school}{x.level ? ` (${x.level})` : ""} · {whoWords(x)}{x.height_words ? ` · ${x.height_words}` : ""}{x.weight_lb ? `, ${x.weight_lb} lb` : ""}</span
                >
                {#if x.notes}<span class="mt-0.5 block text-xs text-ink-2 sm:hidden" data-testid="pr-notes">{x.notes}</span>{/if}
              </span>
              <span class="col-span-3 min-w-0 text-xs text-ink-2 sm:col-span-1 sm:text-sm">
                <span class="block">{x.line}</span>
                {#if x.notes}<span class="mt-0.5 hidden text-xs text-ink-3 sm:block" data-testid="pr-notes-wide">{x.notes}</span>{/if}
              </span>
              <span class="tabnum pt-0.5 text-right text-sm font-bold text-ink">{fmt(x.points)}</span>
              <span class="tabnum hidden pt-0.5 text-right text-sm text-ink-2 sm:block">{fmt(x.ppg)}</span>
            </div>
          {/each}
        </div>
        {#if rows.length > shown.length}
          <button type="button" class="mt-3 text-sm font-semibold text-accent" data-testid="prospects-more" onclick={() => setParams({ all: "1" })}>Show all {rows.length}</button>
        {:else if !rows.length}
          <p class="ll-empty">No prospect matches.</p>
        {/if}
      </Card>

      <div class="space-y-4">
        <Card title="How this board was made" testid="prospects-howto">
          <p class="text-sm text-ink-2">{d.method_words}</p>
          <ul class="mt-3 space-y-2 text-sm text-ink-2">
            {#each d.caveats ?? [] as c (c)}
              <li class="flex gap-2"><span class="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-ink-3" aria-hidden="true"></span><span>{c}</span></li>
            {/each}
          </ul>
        </Card>
        <Card title="What it is for" testid="prospects-why">
          <ul class="space-y-2 text-sm text-ink-2">
            <li><span class="font-semibold text-ink">Next year's rookie picks.</span> The Dynasty tab prices each {d.class_year} pick today; this board is who we think is worth one. Until the NFL draft nobody has a team, and the consensus board on the Rookies tab opens between late January and early February.</li>
            <li><span class="font-semibold text-ink">Our ranks are opinions.</span> A tier and a note say why; a prospect without one has not been looked at yet, and his place is the seed's. When the consensus appears we will show both, side by side.</li>
            <li>
              <span class="font-semibold text-ink">Whose numbers.</span>
              {d.source.attribution} (<a class="ll-link" href={d.source.url} rel="noopener" target="_blank">{d.source.name}</a>). Every division is in; the level filter keeps it to the FBS.
            </li>
          </ul>
        </Card>
      </div>
    </div>
  {/if}
</main>
