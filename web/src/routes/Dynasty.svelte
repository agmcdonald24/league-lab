<script lang="ts">
  // ---- DY-3 (Iteration 39), reworked for the December 2026 audit: the franchise dashboard (GET /api/dynasty;
  // api/league_lab_api/dynasty.py; the rules in src/league_lab/franchise_value.py, value_snapshots.py and
  // pick_inventory.py; docs/DYNASTY.md § 3 and § 9–10).
  //
  // What the screen answers depends on the league: in a dynasty or keeper league, "how much value do I have in
  // starters, depth and future picks?" — the team balance sheet is the default view; in a redraft league the same
  // numbers are a market reference, marked as one, with a shortcut to a saved dynasty league (never a switch the
  // reader did not pick). Every number is the source's DynastyProcess value — no ceiling is assumed for it — in ONE
  // valuation format on ONE date, both on screen above every view. An unpriced asset is said, never shown as 0.
  //
  // The state rule, per component. Inapplicable → omitted (no balance sheet without rosters; no inventory in a
  // redraft league: the price list takes its place). Valid zero → shown with what it means ("no unspent pick").
  // Unknown → said (unpriced, slot unresolved, history not recorded). Loading / failed → a skeleton or the error card
  // with its retry, never the previous league's answer: an answer is drawn only when it is for the league on screen,
  // and a format override belongs to the league it was picked in.
  import { dynastyPath, type Dynasty, type DynastyFlavour, type DynastyRow } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { openPane } from "../lib/pane.svelte";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor, teamLabel } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Tabs from "../components/Tabs.svelte";
  import AgeView from "../components/dynasty/AgeView.svelte";
  import BalanceSheet from "../components/dynasty/BalanceSheet.svelte";
  import Changes from "../components/dynasty/Changes.svelte";
  import FormatBar from "../components/dynasty/FormatBar.svelte";
  import LeagueTable from "../components/dynasty/LeagueTable.svelte";
  import PickInventory from "../components/dynasty/PickInventory.svelte";
  import { FORMAT_LABEL, fmt, range } from "../components/dynasty/fmt";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  const param = (k: string) => route.current.params.get(k);
  // ---- the valuation format in the URL (none = the league's own). An override belongs to the league it was picked
  // in: when the league changes under this screen, the override is dropped before anything is asked for the new
  // league, so the new league opens in its own format and nothing of the old one's is asked for or drawn.
  // svelte-ignore state_referenced_locally
  let formatLeague = $state(league);
  const formatParam = $derived.by(() => {
    const f = param("flavour");
    return (f === "1qb" || f === "sf") && formatLeague === league ? (f as DynastyFlavour) : null;
  });
  $effect(() => {
    if (formatLeague === league) return;
    formatLeague = league;
    // the snapshot dates, the draft year and the override are the previous league's
    setParams({ flavour: null, from: null, to: null, season: null, all: null });
  });
  const setFormat = (f: DynastyFlavour | null) => setParams({ flavour: f, from: null, to: null, all: null });
  const pos = $derived(POSITIONS.some((p) => p.key === param("position")) ? (param("position") as string) : "ALL");
  const showAll = $derived(param("all") === "1");

  const r = new Remote<Dynasty>();
  const path = $derived(dynastyPath(league, formatParam, team));
  $effect(() => r.load(path, onauth));
  // an answer is drawn only when it is for the league on screen (a slow answer never restores the previous league's)
  const d = $derived(r.data && r.data.league_id === league ? r.data : null);
  const ready = $derived(d !== null && d.available);
  const you = $derived(d?.you?.sheet ?? null);
  const hasRosters = $derived(!!d?.ownership && !!d?.sheet?.available && d.sheet.rosters.length > 0);
  // a dynasty or keeper league keeps a franchise; a redraft league (and a reference key) reads the market only
  const franchise = $derived(hasRosters && (d?.league_type === "dynasty" || d?.league_type === "keeper"));
  const VIEWS = $derived(
    franchise
      ? [
          { key: "balance", label: "Balance sheet" },
          { key: "picks", label: "Pick inventory" },
          { key: "age", label: "Age" },
          { key: "changes", label: "Changes" },
          { key: "players", label: "Player values" },
          { key: "rosters", label: "League" },
        ]
      : [{ key: "players", label: "Player values" }, ...(hasRosters ? [{ key: "rosters", label: "Roster totals" }] : []), { key: "picks", label: "Pick prices" }],
  );
  const view = $derived.by(() => {
    const v = param("view");
    return v && VIEWS.some((x) => x.key === v) ? v : VIEWS[0].key;
  });
  const setView = (v: string) => setParams({ view: v === VIEWS[0].key ? null : v, all: null });

  const rows = $derived((d?.rows ?? []).filter((x) => pos === "ALL" || x.position === pos));
  const LIMIT = 60;
  const shown = $derived(showAll ? rows : rows.slice(0, LIMIT));
  // the bars fit the true maximum of the rows on screen: no scale ceiling is assumed
  const max = $derived(Math.max(1, ...rows.map((x) => x.value ?? 0)));
  const fmtEcr = (v: number | null) => (v === null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));
  const ownerWords = (x: DynastyRow) => (x.yours ? "you" : x.rostered_by_team ? x.rostered_by_team : d?.ownership ? "free agent" : "");
  const open = (x: DynastyRow) => {
    if (!x.gsis_id || !d) return;
    // entered from a long-term ranking: the market card leads the player detail, the weekly view follows it
    const owner = x.yours ? `On your roster in ${d.league_name}` : x.rostered_by_team ? `${x.rostered_by_team} has him in ${d.league_name}` : d.ownership ? `A free agent in ${d.league_name}` : null;
    openPane(x.gsis_id, {
      context: {
        name: x.name,
        market: { value: x.value, flavour_words: FORMAT_LABEL[d.flavour ?? "1qb"], rank: x.ecr_pos != null ? `${x.position}${Math.round(x.ecr_pos)} by consensus` : null, source: d.source.name, date_words: d.source.date_words, owner },
      },
    });
  };
  // a redraft league: the saved dynasty leagues to go to (the picker's labels say "dynasty"); a tap is the selection
  const dynastyLeagues = $derived(d?.market_reference ? options.filter((o) => o.league_id !== league && /dynasty/i.test(o.scoring_label ?? "")) : []);
  const lead = $derived.by(() => {
    if (!d) return "";
    if (franchise && you)
      return `${you.team_name} holds ${fmt(you.players.value)} in players${you.total.includes_picks && you.picks.n ? ` and ${range(you.picks.value_min, you.picks.value_max)} in unspent picks` : ""}: player value ranks ${you.players.rank} of ${you.players.of}.`;
    if (franchise) return "Pick your team above to see its balance sheet: player value, draft capital and the two together.";
    if (d.market_reference) return d.reference_words ?? "";
    return `What the dynasty market pays for ${d.total} players and ${d.picks?.length ?? 0} picks.`;
  });
  const title = $derived(!d?.league_name ? "Dynasty values" : d.market_reference ? `${d.league_name}: dynasty market reference` : franchise ? `${d.league_name}: franchise value` : `${d.league_name}: dynasty values`);
</script>

<main class="space-y-4" data-testid="dynasty" data-league={d?.league_id ?? ""} data-format={d?.flavour ?? ""}>
  <ScreenHead eyebrow="Research / Dynasty" {title} testid="dynasty-head">
    {#if ready && d}
      <!-- the format, the source and its date in one context line -->
      <p class="ll-context" data-testid="dynasty-meta">{d.flavour_words}{d.flavour_override ? " (manual format)" : ""} · {d.source.name} · {d.source.date_words ?? "date unknown"}</p>
    {/if}
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="dynasty-answer">
          {lead}
          {d.source.name} values in {d.flavour_words} ({d.flavour_reason}), {d.source.date_words ?? "date unknown"}: the experts' consensus, not our projection.
        </span>
      {:else if d && !d.available}
        <span data-testid="dynasty-answer">{d.words}</span>
      {:else}
        What the dynasty market says every player and pick is worth, in this league's valuation format.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(path, onauth)} />
  {:else if d && !d.available}
    <Card testid="dynasty-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      <p class="mt-1 text-sm text-ink-3">The values are read from {d.source.name} once a day; the last copy is used when the read fails. None has been read yet.</p>
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    {#if d.market_reference}
      <!-- a redraft league: a market reference, marked; the way to a saved dynasty league is offered, never taken -->
      <div class="rounded-lg border border-line bg-surface p-inset" data-testid="dynasty-reference">
        <p class="text-sm text-ink-2"><span class="mr-1 inline-block rounded-sm bg-sunken px-1.5 py-0.5 text-xs font-bold tracking-wide text-ink uppercase">Market reference</span>{d.reference_words} Ownership below is {d.league_name}'s.</p>
        {#if dynastyLeagues.length}
          <div class="mt-2 flex flex-wrap items-center gap-2" data-testid="dynasty-shortcuts">
            <span class="text-sm text-ink-3">Your dynasty league{dynastyLeagues.length === 1 ? "" : "s"}:</span>
            {#each dynastyLeagues as o (o.league_id)}
              <button type="button" class="ll-control" data-testid="dynasty-shortcut" data-league={o.league_id} onclick={() => setParams({ league: o.league_id, team: o.roster_id === null ? null : String(o.roster_id), view: null })}>Open {o.name}</button>
            {/each}
          </div>
        {/if}
      </div>
    {/if}

    <!-- the valuation format and date: above every view, with a manual override marked beside the totals -->
    <FormatBar {d} onformat={setFormat} />
    <Tabs items={VIEWS} current={view} onpick={setView} size="sm" label="View" testid="dynasty-views" />

    {#if view === "balance" && franchise}
      {#if you}
        <BalanceSheet {d} {you} />
      {:else}
        <Card testid="balance-noteam"><p class="text-base text-ink-2">Pick your team above to see its balance sheet. The league's rosters are below.</p></Card>
        {#if d.sheet}<LeagueTable sheet={d.sheet} mine={null} formatWords={d.flavour_words ?? ""} />{/if}
      {/if}
    {:else if view === "picks"}
      <PickInventory {d} {league} {team} mode={param("picks")} season={param("season") ? Number(param("season")) : null} all={showAll} onpick={setParams} />
    {:else if view === "age" && franchise}
      {#if you}<AgeView {d} {you} />{:else}<Card testid="age-noteam"><p class="text-base text-ink-2">Pick your team above to see where its value sits by age.</p></Card>{/if}
    {:else if view === "changes" && franchise}
      <Changes {d} {league} {team} flavour={formatParam} from={param("from")} to={param("to")} onpick={setParams} {onauth} />
    {:else if view === "rosters" && hasRosters && d.sheet}
      <LeagueTable sheet={d.sheet} mine={team} formatWords={d.flavour_words ?? ""} />
    {:else}
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="dynasty-tiles">
        <StatTile label="Players priced" value={d.total?.toLocaleString()} caption="QB, RB, WR and TE with a consensus rank" testid="tile-valued" />
        {#if d.you}
          <StatTile label="Your players" value={d.you.total.toLocaleString()} caption="player value · {d.you.rank} of {d.you.of} rosters" testid="tile-you" />
          <StatTile label="Your top asset" value={d.you.top?.name ?? "—"} size="sm" caption={d.you.top ? `${d.you.top.position} · ${fmt(d.you.top.value)}` : "no priced player"} testid="tile-top" />
        {:else}
          <StatTile label="Rosters" value={d.rosters?.length ?? 0} caption={d.ownership ? "each with a total" : "a reference league has no rosters"} testid="tile-rosters" />
          <StatTile label="Top asset" value={d.rows?.[0]?.name ?? "—"} size="sm" caption={d.rows?.[0] ? `${d.rows[0].position} · ${fmt(d.rows[0].value)}` : ""} testid="tile-top" />
        {/if}
        <StatTile label="Values as of" value={d.source.date_words ?? "—"} size="sm" caption="{d.source.name}, from FantasyPros" testid="tile-date" />
      </div>
      <div class="space-y-4 wide:grid wide:grid-cols-[1.6fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
        <Card title="Player values" testid="dynasty-list">
          <div class="mb-3">
            <div class="ll-label mb-1">Position</div>
            <Chips items={POSITIONS} current={pos} label="Position" testid="dynasty-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, all: null })} />
          </div>
          <p class="mb-2 text-sm text-ink-3" data-testid="dynasty-scale">{d.scale?.words ?? `${d.source.name} value.`} The bar is each player against the highest value in this list ({fmt(max)}); rank is the experts' consensus rank in this format.</p>
          <div class="divide-y divide-line">
            <div class="hidden grid-cols-[2rem_1fr_5rem_3rem_7rem] gap-2 pb-1.5 sm:grid">
              <span class="ll-label">#</span><span class="ll-label">Player</span><span class="ll-label text-right">Value</span><span class="ll-label text-right">Rank</span><span class="ll-label">Who has him</span>
            </div>
            {#each shown as x (x.fp_id)}
              <div class="grid grid-cols-[2rem_1fr_5rem] gap-x-2 gap-y-0.5 py-1.5 sm:grid-cols-[2rem_1fr_5rem_3rem_7rem] sm:items-center" data-testid="dyn-row" data-you={x.yours || undefined}>
                <span class="tabnum text-sm font-bold text-ink-3">{x.rank}</span>
                <button type="button" class="min-w-0 text-left" onclick={() => open(x)} title="Open his card: the market value first">
                  <span class="block truncate text-sm font-semibold {x.yours ? 'text-accent' : 'text-ink'}">{x.name}</span>
                  <span class="block text-xs text-ink-3"
                    ><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{x.ecr_pos != null ? Math.round(x.ecr_pos) : ""}</span> · {teamLabel(x.team) ?? "FA"}{x.age != null
                      ? ` · ${Math.floor(x.age)} yrs`
                      : ""}</span
                  >
                </button>
                <span class="text-right">
                  <span class="tabnum block text-sm font-bold text-ink">{fmt(x.value)}</span>
                  <span class="block h-1.5 w-full overflow-hidden rounded-sm bg-sunken" aria-hidden="true"><span class="block h-full rounded-sm" data-testid="dyn-bar" style="width:{Math.min(100, ((x.value ?? 0) / max) * 100)}%;background:{positionColor(x.position)}"></span></span>
                </span>
                <span class="tabnum hidden text-right text-sm text-ink-2 sm:block">{fmtEcr(x.ecr)}</span>
                <span class="col-span-3 truncate text-xs {x.yours ? 'font-bold text-accent' : 'text-ink-3'} sm:col-span-1 sm:text-sm">{ownerWords(x)}</span>
              </div>
            {/each}
          </div>
          {#if rows.length > shown.length}
            <button type="button" class="mt-3 text-sm font-semibold text-accent" data-testid="dynasty-more" onclick={() => setParams({ all: "1" })}>Show all {rows.length}</button>
          {:else if !rows.length}
            <p class="ll-empty">No priced player at {pos}.</p>
          {/if}
        </Card>
        <div class="space-y-4">
          <Card title="How to read this" testid="dynasty-howto">
            <ul class="space-y-2 text-sm text-ink-2">
              <li><span class="font-semibold text-ink">A trade's market price.</span> Add up each side's values; the market's answer is the bigger sum. Our own verdict on Trades is this season's lineup gain, a different question.</li>
              <li><span class="font-semibold text-ink">Superflex moves quarterbacks up a tier.</span> A one-QB league's values say nothing about a superflex league's; the screen opens in this league's valuation format.</li>
              <li><span class="font-semibold text-ink">Whose numbers.</span> {d.source.name} ({d.source.url}) builds them weekly from FantasyPros' dynasty experts; a player with no consensus rank is not on the list, which is not a zero.</li>
            </ul>
          </Card>
        </div>
      </div>
    {/if}
  {/if}
</main>
