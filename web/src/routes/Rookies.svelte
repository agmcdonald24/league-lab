<script lang="ts">
  // ---- DY-5 (Iteration 39): the dynasty rookie board for this league (GET /api/rookies; api/league_lab_api/rookies.py;
  // the loader src/league_lab/rookie_board.py; docs/DYNASTY.md § "Rookie rankings", the terms in docs/DYNASTY_TERMS.md).
  // FantasyPros's rookie expert consensus as DynastyProcess publishes it: the class the page carries today (the 2026
  // rookies until FantasyPros flips to the 2027 prospects, late January to early February), each rookie's consensus rank
  // with the experts' spread, his NFL team (none before the draft), and who has him in this league. Nothing here is a
  // projection of ours; a rookie the id table does not know yet is shown by name with no link and no owner.
  import { rookiesPath, type Rookie, type Rookies } from "../lib/api";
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

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  const pos = $derived(POSITIONS.some((p) => p.key === route.current.params.get("position")) ? (route.current.params.get("position") as string) : "ALL");
  const showAll = $derived(route.current.params.get("all") === "1");
  // free: nobody in this league has him; mine: on your roster (the redesign's quick filters)
  // unmatched: the rookies nobody could check a roster for (no Sleeper id) — never "available"
  const who = $derived(["free", "mine", "unmatched"].includes(route.current.params.get("who") ?? "") ? (route.current.params.get("who") as "free" | "mine" | "unmatched") : "all");

  const r = new Remote<Rookies>();
  $effect(() => r.load(rookiesPath(league, team), onauth));
  // ownership is one league's: an answer for another league (a slow one, after a switch) is never shown
  const d = $derived(r.data && r.data.league_id === league ? r.data : null);
  const ready = $derived(d !== null && d.available);
  // ONE predicate: the label the API put on the row (rookie_board.availability). The filter and the counts both read it.
  const passes = (x: Rookie) => who === "all" || (who === "free" ? x.availability === "free" : who === "unmatched" ? x.availability === "identity_unresolved" : x.yours);
  const inPos = $derived((d?.rows ?? []).filter((x) => pos === "ALL" || x.position === pos));
  const rows = $derived(inPos.filter(passes));
  const count = (list: Rookie[], k: Rookie["availability"]) => list.filter((x) => x.availability === k).length;
  const tally = $derived({
    free: count(inPos, "free"),
    rostered: count(inPos, "rostered"),
    unmatched: count(inPos, "identity_unresolved"),
    unread: count(inPos, "data_unavailable"),
    mine: inPos.filter((x) => x.yours).length,
    total: inPos.length,
  });
  const LIMIT = 60;
  const shown = $derived(showAll ? rows : rows.slice(0, LIMIT));
  const you = $derived(d?.you ?? null);
  const free = $derived(d?.counts ? d.counts.free : null);
  const fmtEcr = (v: number | null) => (v === null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));
  const spread = (x: Rookie) => (x.best !== null && x.worst !== null ? `${x.best}–${x.worst}` : "—");
  const ownerWords = (x: Rookie) => (x.yours ? "you" : x.availability === "rostered" ? (x.rostered_by_team ?? "rostered") : (x.availability_words ?? ""));
  const open = (x: Rookie) => {
    if (x.gsis_id) openPane(x.gsis_id);
  };
  const stageLine = $derived(
    d?.stage === "pre_draft"
      ? `A pre-draft board: these are the experts' ranks before the NFL draft, so no rookie has a team yet and the order will move with the draft.`
      : `This class as it stands after the NFL draft. The board flips to next year's prospects between late January and early February.`,
  );
</script>

<main class="space-y-4" data-testid="rookies">
  <ScreenHead eyebrow="Research / Rookies" title={d?.class_year ? `Rookie rankings: the ${d.class_year} class` : "Rookie rankings"} testid="rookies-head">
    {#if ready && d}
      <!-- the redesign: the class, the stage, the source and its date in one context line -->
      <p class="ll-context" data-testid="rookies-meta">{d.class_year ?? "This"} class · {d.stage === "pre_draft" ? "before the NFL draft" : "after the NFL draft"} · {d.source.name} · {d.source.date_words ?? "date unknown"}</p>
    {/if}
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="rookies-answer"
          >{d.n_rookies} rookies in the experts' consensus order ({d.stage_words}), from {d.source.name} on {d.source.date_words ?? "an unknown date"}.
          {#if d.ownership}{free} of the {d.n_rookies} are free agents in {d.league_name}{you ? `; you have ${you.n}` : ""}.{/if}
          These are FantasyPros's ranks, not ours: use them to see where a rookie pick sits before you trade it or make it.</span
        >
      {:else if d && !d.available}
        <span data-testid="rookies-answer">{d.words}</span>
      {:else}
        The rookie class in the experts' consensus order, and who has each rookie in this league.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(rookiesPath(league, team), onauth)} />
  {:else if d && !d.available}
    <Card testid="rookies-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      <p class="mt-1 text-sm text-ink-3">The board is read from {d.source.name} once a day; the last copy is used when the read fails. None has been read yet.</p>
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="rookies-tiles">
      <StatTile label="Class" value={d.class_year ?? "—"} caption={d.stage === "pre_draft" ? "before the NFL draft" : "after the NFL draft"} testid="tile-class" />
      <StatTile label="Rookies ranked" value={d.n_rookies} caption={d.by_position ? `${d.by_position.QB} QB · ${d.by_position.RB} RB · ${d.by_position.WR} WR · ${d.by_position.TE} TE` : ""} testid="tile-ranked" />
      {#if d.ownership}
        <StatTile label={you ? "Yours" : "Rostered here"} value={you ? you.n : (d.rostered ?? 0)} caption={d.ownership_readable === false ? "rosters not readable" : you ? `${d.rostered ?? 0} rostered in the league` : `${free ?? 0} free agents`} testid="tile-yours" />
      {:else}
        <StatTile label="Top rookie" value={d.rows?.[0]?.name ?? "—"} size="sm" caption={d.rows?.[0] ? `${d.rows[0].position} · ${teamLabel(d.rows[0].team) ?? "no team yet"}` : ""} testid="tile-top" />
      {/if}
      <StatTile label="Ranks as of" value={d.source.date_words ?? "—"} size="sm" caption="{d.source.name}, from FantasyPros" testid="tile-date" />
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-[1.6fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
      <Card title="The board" testid="rookies-list">
        <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
          <div>
            <div class="ll-label mb-1">Position</div>
            <Chips items={POSITIONS} current={pos} label="Position" testid="rookies-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, all: null })} />
          </div>
          {#if d.ownership}
            <div>
              <div class="ll-label mb-1">Who</div>
              <Chips
                items={[
                  { key: "all", label: "Everyone" },
                  { key: "free", label: "Available" },
                  ...(you ? [{ key: "mine", label: "My rookies" }] : []),
                  ...(tally.unmatched ? [{ key: "unmatched", label: "Not matched" }] : []),
                ]}
                current={who}
                label="Who"
                testid="rookies-who"
                onpick={(k) => setParams({ who: k === "all" ? null : k, all: null })}
              />
            </div>
          {/if}
        </div>
        {#if d.ownership}
          <!-- the summary and the filter read the same label; the four parts always sum to the total -->
          <p class="mb-2 text-sm text-ink-2" data-testid="rookies-counts" data-free={tally.free} data-rostered={tally.rostered} data-unmatched={tally.unmatched} data-unread={tally.unread} data-mine={you ? tally.mine : undefined} data-total={tally.total}>
            In {d.ownership_league?.league_name ?? d.league_name}: <span class="font-semibold text-ink">{tally.free}</span> free agents · <span class="font-semibold text-ink">{tally.rostered}</span> rostered{you ? ` (${tally.mine} yours)` : ""} · <span class="font-semibold text-ink">{tally.unmatched}</span> not matched to a Sleeper player{tally.unread ? ` · ${tally.unread} unreadable` : ""} = {tally.total}.
            {#if tally.unmatched}<span class="text-ink-3">Nobody checked a roster for an unmatched rookie, so he is not counted as available.</span>{/if}
            {#if d.ownership_readable === false}<span class="text-ink-3">{d.ownership_unreadable_words}: ownership is unknown, not empty.</span>{/if}
          </p>
        {/if}
        <p class="mb-2 text-sm text-ink-3">{stageLine} Rank is the experts' average; the spread is the best and worst rank any expert gave.</p>
        <div class="divide-y divide-line">
          <div class="hidden grid-cols-[2rem_1fr_4rem_4.5rem_7rem] gap-2 pb-1.5 sm:grid">
            <span class="ll-label">#</span><span class="ll-label">Rookie</span><span class="ll-label text-right">Rank</span><span class="ll-label text-right">Spread</span><span class="ll-label">Who has him</span>
          </div>
          {#each shown as x (x.fp_id)}
            <div class="grid grid-cols-[2rem_1fr_4rem] gap-x-2 gap-y-0.5 py-1.5 sm:grid-cols-[2rem_1fr_4rem_4.5rem_7rem] sm:items-center" data-testid="rk-row" data-you={x.yours || undefined} data-availability={x.availability ?? undefined}>
              <span class="tabnum text-sm font-bold text-ink-3">{x.rank}</span>
              {#if x.gsis_id}
                <button type="button" class="min-w-0 text-left" onclick={() => open(x)} title="Open his card">
                  <span class="block truncate text-sm font-semibold {x.yours ? 'text-accent' : 'text-ink'}">{x.name}</span>
                  <span class="block text-xs text-ink-3"><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{x.pos_rank}</span> · {teamLabel(x.team) ?? "no team yet"}</span>
                </button>
              {:else}
                <span class="min-w-0">
                  <span class="block truncate text-sm font-semibold text-ink">{x.name}</span>
                  <span class="block text-xs text-ink-3"><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{x.pos_rank}</span> · {teamLabel(x.team) ?? "no team yet"}</span>
                </span>
              {/if}
              <span class="tabnum text-right text-sm font-bold text-ink">{fmtEcr(x.ecr)}</span>
              <span class="tabnum hidden text-right text-sm text-ink-2 sm:block">{spread(x)}</span>
              <span class="col-span-3 truncate text-xs {x.yours ? 'font-bold text-accent' : 'text-ink-3'} sm:col-span-1 sm:text-sm">{ownerWords(x)}</span>
            </div>
          {/each}
        </div>
        {#if rows.length > shown.length}
          <button type="button" class="mt-3 text-sm font-semibold text-accent" data-testid="rookies-more" onclick={() => setParams({ all: "1" })}>Show all {rows.length}</button>
        {:else if !rows.length}
          <p class="ll-empty" data-testid="rookies-empty">{who === "mine" ? "None of this class is on your roster." : who === "free" ? (tally.unread ? "This league's rosters could not be read, so nobody is confirmed free." : "No confirmed free agent here.") : "No rookie matches."}</p>
        {/if}
      </Card>

      <div class="space-y-4">
        {#if you}
          <Card title="Your rookies" tone="accent" testid="rookies-you">
            {#if you.rookies.length}
              <ul class="divide-y divide-line">
                {#each you.rookies as x (x.fp_id)}
                  <li class="flex items-center justify-between gap-2 py-1.5" data-testid="rk-yours">
                    <span class="min-w-0 truncate text-sm font-semibold text-ink">{x.name} <span class="text-xs font-normal text-ink-3">{x.position}{x.pos_rank}</span></span>
                    <span class="tabnum text-sm text-ink-2">#{x.rank}</span>
                  </li>
                {/each}
              </ul>
            {:else}
              <p class="text-sm text-ink-2">None of this class is on your roster.</p>
            {/if}
          </Card>
        {/if}
        <Card title="How to read this" testid="rookies-howto">
          <ul class="space-y-2 text-sm text-ink-2">
            <li><span class="font-semibold text-ink">A rookie pick's worth.</span> The Dynasty tab prices each pick; this board says who the market expects at that slot. Together they tell you whether to make the pick or move it.</li>
            <li><span class="font-semibold text-ink">Next year's class.</span> The board carries the {d.class_year ?? "current"} class now. FantasyPros opens the next class's rankings between late January and early February; the screen follows the page the day it flips, and until the NFL draft those are pre-draft ranks with no teams.</li>
            <li><span class="font-semibold text-ink">Whose numbers.</span> {d.source.name} ({d.source.url}) publishes FantasyPros's rookie expert consensus weekly. A rookie the id table does not know yet is listed by name with no card and no owner{d.unmapped ? ` (${d.unmapped} here)` : ""}.</li>
          </ul>
        </Card>
      </div>
    </div>
  {/if}
</main>
