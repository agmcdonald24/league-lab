<script lang="ts">
  // ---- DY-3 (Iteration 39): dynasty values from DynastyProcess for this league (GET /api/dynasty;
  // api/league_lab_api/dynasty.py; the loader src/league_lab/dynasty_values.py; docs/DYNASTY.md § 3, the terms in
  // docs/DYNASTY_TERMS.md). Every number on this screen is the source's, named with its date: a value on a 0–10,000 scale
  // from FantasyPros' dynasty expert consensus, in the league's flavour (one quarterback or superflex; the reader can
  // switch), who has him here, each roster's total, and the draft picks' values. Nothing is a projection of ours, and a
  // player the source does not value is simply not on the list (never a 0).
  import { ui } from "../lib/ui.svelte"; // ---- UX-1
  import { dynastyPath, type Dynasty, type DynastyFlavour, type DynastyRow } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { isRef } from "../lib/refleague";
  import { openPane } from "../lib/pane.svelte";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor, teamLabel } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import MyPicks from "../components/team/MyPicks.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import Tabs from "../components/Tabs.svelte";
  import { ordinal } from "../components/league/outlook";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const FLAVOURS: { key: DynastyFlavour; label: string }[] = [
    { key: "1qb", label: "One QB" },
    { key: "sf", label: "Superflex" },
  ];
  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  // the flavour in the URL (none = the league's own), the position filter (client side: the whole list is one answer)
  const flavourParam = $derived.by(() => {
    const f = route.current.params.get("flavour");
    return f === "1qb" || f === "sf" ? (f as DynastyFlavour) : null;
  });
  const pos = $derived(POSITIONS.some((p) => p.key === route.current.params.get("position")) ? (route.current.params.get("position") as string) : "ALL");
  const showAll = $derived(route.current.params.get("all") === "1");

  const r = new Remote<Dynasty>();
  $effect(() => r.load(dynastyPath(league, flavourParam, team), onauth));
  const d = $derived(r.data);
  // ---- the redesign: the three views (rosters only where the league has them)
  const VIEWS = $derived([
    { key: "players", label: "Player values" },
    ...(d?.ownership && d?.rosters?.length ? [{ key: "rosters", label: "Roster totals" }] : []),
    { key: "picks", label: "Pick prices" },
  ]);
  const view = $derived.by(() => {
    const v = route.current.params.get("view") ?? "players";
    return VIEWS.some((x) => x.key === v) ? v : "players";
  });
  const ready = $derived(d !== null && d.available);
  const flavour = $derived(d?.flavour ?? flavourParam ?? "1qb");
  const rows = $derived((d?.rows ?? []).filter((x) => pos === "ALL" || x.position === pos));
  const LIMIT = 60;
  const shown = $derived(showAll ? rows : rows.slice(0, LIMIT));
  const max = $derived(Math.max(1, ...(d?.rows ?? []).map((x) => x.value ?? 0)));
  const you = $derived(d?.you ?? null);
  const picks = $derived(d?.picks ?? []);
  const PICKS_SHOWN = 12;
  const fmtValue = (v: number | null) => (v === null ? "—" : v.toLocaleString());
  // ISAF C4: the roster's top asset, else the market's (the list's first row in this format)
  const topAsset = $derived(you ? you.top : (d?.rows?.[0] ?? null));
  const cap = (w: string | null | undefined) => (w ? w[0].toUpperCase() + w.slice(1) : "");
  const fmtEcr = (v: number | null) => (v === null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));
  const ownerWords = (x: DynastyRow) => (x.yours ? "you" : x.rostered_by_team ? x.rostered_by_team : d?.ownership ? "free agent" : "");
  const open = (x: DynastyRow) => {
    if (x.gsis_id) openPane(x.gsis_id);
  };
</script>

<main class="space-y-4" data-testid="dynasty">
  <ScreenHead eyebrow="Research / Dynasty" title={isRef(league) ? `${flavour === "sf" ? "Superflex" : "One QB"} dynasty values` : d?.league_name && !ui.next ? `${d.league_name}: dynasty values` : "Dynasty values"} testid="dynasty-head">
    {#if ready && d}
      <!-- ISAF C4: two compact market lines (this roster's total and its top asset; without a team, the league's top
           asset) and one metadata line (format · source · date · coverage). Market value rank, never a weekly lineup rank. -->
      <dl class="space-y-0.5 text-base text-ink" data-testid="dynasty-summary">
        {#if you}
          <div class="flex flex-wrap gap-x-1.5" data-testid="dynasty-roster-value">
            <dt class="text-ink-2">Roster value</dt>
            <dd><span class="tabnum font-bold">{you.total.toLocaleString()}</span> <span class="text-ink-2" aria-hidden="true">·</span> <span class="tabnum">{ordinal(you.rank)} of {you.of}</span><span class="sr-only"> rosters by dynasty market value</span></dd>
          </div>
        {/if}
        {#if topAsset}
          <div class="flex flex-wrap gap-x-1.5" data-testid="dynasty-top-asset">
            <dt class="text-ink-2">{you ? "Top asset" : "Top asset in the market"}</dt>
            <dd class="min-w-0"><span class="font-bold">{topAsset.name}</span> <span class="text-ink-2" aria-hidden="true">·</span> <span class="tabnum">{fmtValue(topAsset.value)}</span></dd>
          </div>
        {/if}
      </dl>
      <p class="text-sm text-ink-3" data-testid="dynasty-meta">
        Dynasty market values · {cap(d.flavour_words)} · {d.source.name} · {d.source.date_words ?? "date unknown"} · {d.total?.toLocaleString() ?? "—"} players{picks.length ? `, ${picks.length} picks` : ""} valued
      </p>
    {:else if d && !d.available}
      <p class="text-base text-ink-2" data-testid="dynasty-answer">{d.words}</p>
    {:else}
      <p class="text-base text-ink-2">What the dynasty market says every player and pick is worth, in this league's format.</p>
    {/if}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(dynastyPath(league, flavourParam, team), onauth)} />
  {:else if d && !d.available}
    <Card testid="dynasty-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      <p class="mt-1 text-sm text-ink-3">The values are read from {d.source.name} once a day; the last copy is used when the read fails. None has been read yet.</p>
    </Card>
  {:else if !ready}
    <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <!-- the redesign: player values, roster totals and pick prices as three views on ?view= (market values, never weekly points) -->
    <Tabs items={VIEWS} current={view} onpick={(v) => setParams({ view: v === "players" ? null : v, all: null })} size="sm" label="View" testid="dynasty-views" />
    <div class="space-y-4 wide:grid wide:grid-cols-[1.6fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
      <!-- column 1: the view -->
      {#if view === "players"}
      <Card title="Player values" testid="dynasty-list">
        <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
          <div>
            <div class="ll-label mb-1">{ui.next ? "Format" : "Flavour"}</div>
            <Chips items={FLAVOURS} current={flavour} label="Flavour" testid="dynasty-flavour" onpick={(k) => setParams({ flavour: k === d?.league_flavour ? null : k, all: null })} />
          </div>
          <div>
            <div class="ll-label mb-1">Position</div>
            <Chips items={POSITIONS} current={pos} label="Position" testid="dynasty-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, all: null })} />
          </div>
        </div>
        <p class="mb-2 text-sm text-ink-3">
          {#if ui.next}{flavour === d.league_flavour ? "" : "Not this league's format. "}Value runs from 0 to about 10,000; rank is the experts' consensus.
          {:else}{flavour === d.league_flavour ? "This league's flavour" : "Not this league's flavour"}: {d.flavour_reason}. Value is the source's 0–10,000 scale; rank is the experts' consensus
          rank in that flavour.{/if}
        </p>
        <div class="divide-y divide-line">
          <div class="hidden grid-cols-[2rem_1fr_5rem_3rem_7rem] gap-2 pb-1.5 sm:grid">
            <span class="ll-label">#</span><span class="ll-label">Player</span><span class="ll-label text-right">Value</span><span class="ll-label text-right">Rank</span><span class="ll-label">Who has him</span>
          </div>
          {#each shown as x (x.fp_id)}
            <div class="grid grid-cols-[2rem_1fr_5rem] gap-x-2 gap-y-0.5 py-1.5 sm:grid-cols-[2rem_1fr_5rem_3rem_7rem] sm:items-center" data-testid="dyn-row" data-you={x.yours || undefined}>
              <span class="tabnum text-sm font-bold text-ink-3">{x.rank}</span>
              <button type="button" class="min-w-0 text-left" onclick={() => open(x)} title="Open his card">
                <span class="block truncate text-sm font-semibold {x.yours ? 'text-accent' : 'text-ink'}">{x.name}</span>
                <span class="block text-xs text-ink-3"
                  ><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{x.pos_rank ?? ""}</span> · {teamLabel(x.team) ?? "FA"}{x.age != null
                    ? ` · ${Math.floor(x.age)} yrs`
                    : ""}</span
                >
              </button>
              <span class="text-right">
                <span class="tabnum block text-sm font-bold text-ink">{fmtValue(x.value)}</span>
                <span class="block h-1.5 w-full overflow-hidden rounded-sm bg-sunken" aria-hidden="true"><span class="block h-full rounded-sm" style="width:{Math.round(((x.value ?? 0) / max) * 100)}%;background:{positionColor(x.position)}"></span></span>
              </span>
              <span class="tabnum hidden text-right text-sm text-ink-2 sm:block">{fmtEcr(x.ecr)}</span>
              <span class="col-span-3 truncate text-xs {x.yours ? 'font-bold text-accent' : 'text-ink-3'} sm:col-span-1 sm:text-sm">{ownerWords(x)}</span>
            </div>
          {/each}
        </div>
        {#if rows.length > shown.length}
          <button type="button" class="mt-1 min-h-11 text-sm font-semibold text-accent" data-testid="dynasty-more" onclick={() => setParams({ all: "1" })}>Show all {rows.length}</button>
        {:else if !rows.length}
          <p class="ll-empty">No valued player at {pos}.</p>
        {/if}
      </Card>
      {:else if view === "rosters" && d.ownership && d.rosters?.length}
          <Card title="Rosters by total value" testid="dynasty-rosters">
            <p class="mb-2 text-sm text-ink-3">The sum of every valued player on the roster, in {d.flavour_words}. Depth counts as much as stars here: read it with the top asset.</p>
            <div class="space-y-1.5">
              {#each d.rosters as t (t.roster_id)}
                {@const mine = you?.roster_id === t.roster_id}
                <div class="grid grid-cols-[1.5rem_1fr_5rem] items-center gap-2" data-testid="dyn-roster" data-you={mine || undefined}>
                  <span class="tabnum text-sm font-bold text-ink-3">{t.rank}</span>
                  <span class="min-w-0">
                    <span class="block truncate text-sm {mine ? 'font-bold text-accent' : 'font-semibold text-ink'}">{t.team_name}{mine ? " (you)" : ""}</span>
                    <span class="block h-1.5 overflow-hidden rounded-sm bg-sunken" aria-hidden="true"><span class="block h-full rounded-sm" style="width:{Math.round((t.total / Math.max(1, d.rosters[0].total)) * 100)}%;background:{mine ? 'var(--ll-accent)' : 'var(--ll-ink-3)'}"></span></span>
                    <span class="block truncate text-xs text-ink-3">{t.n_valued} valued · top {t.top ? `${t.top.name} (${fmtValue(t.top.value)})` : "—"}</span>
                  </span>
                  <span class="tabnum text-right text-sm font-bold text-ink">{t.total.toLocaleString()}</span>
                </div>
              {/each}
            </div>
          </Card>
      {:else}
        <div class="space-y-4">
        <!-- PR 3: the team's own picks (held, acquired, traded away) beside what the market pays for one; draws nothing
             outside a dynasty league or without a team -->
        {#if d.ownership && team !== null}<MyPicks {league} {team} {onauth} />{/if}
        <Card title="Draft picks" testid="dynasty-picks">
          <p class="mb-2 text-sm text-ink-3">What the market pays for a pick, in {d.flavour_words}. A slot (1.01) once the order is known, a third of a round before it. A season's picks leave the list once its drafts are over.</p>
          <ul class="divide-y divide-line">
            {#each picks.slice(0, showAll ? picks.length : PICKS_SHOWN) as p (p.label)}
              <li class="flex items-center justify-between gap-2 py-1" data-testid="dyn-pick">
                <span class="text-sm text-ink">{p.label}</span>
                <span class="tabnum text-sm font-bold text-ink">{fmtValue(p.value)}</span>
              </li>
            {/each}
          </ul>
          {#if picks.length > PICKS_SHOWN && !showAll}
            <button type="button" class="mt-2 text-sm font-semibold text-accent" onclick={() => setParams({ all: "1" })}>All {picks.length} picks</button>
          {/if}
        </Card>
        </div>
      {/if}

      <!-- column 2: how to read this -->
      <div class="space-y-4">
        <Card title="How to read this" testid="dynasty-howto">
          <ul class="space-y-2 text-sm text-ink-2">
            <li><span class="font-semibold text-ink">A trade's market price.</span> Add up each side's values; the market's answer is the bigger sum. Our own verdict on Trades is this season's lineup gain, a different question.</li>
            <li><span class="font-semibold text-ink">Superflex moves quarterbacks up a tier.</span> A one-QB league's values say nothing about a superflex league's; the screen opens in this league's flavour.</li>
            <li><span class="font-semibold text-ink">Whose numbers.</span> {d.source.name} ({d.source.url}) builds them weekly from FantasyPros' dynasty experts; a player with no consensus rank is not on the list, which is not a zero.</li>
          </ul>
        </Card>
      </div>
    </div>
  {/if}
</main>
