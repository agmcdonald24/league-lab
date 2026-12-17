<script lang="ts">
  // Dated changes (docs/DYNASTY.md § 10): what moved in one franchise between two RECORDED snapshots in the same
  // valuation format and scale. Gains on retained assets, incoming assets, outgoing assets, pick conversions and
  // changes in data coverage are separate lines. With fewer than two snapshots the screen says when recording started;
  // a past price is never rebuilt from today's values.
  import { dynastyChangesPath, type Dynasty, type DynastyChanges, type DynastyFlavour, type ValueRange } from "../../lib/api";
  import { Remote } from "../../lib/remote.svelte";
  import Card from "../Card.svelte";
  import ErrorCard from "../ErrorCard.svelte";
  import StatTile from "../StatTile.svelte";
  import { dateWords, fmt, range, rankWords, signed } from "./fmt";

  let {
    d,
    league,
    team,
    flavour,
    from,
    to,
    onpick,
    onauth,
  }: { d: Dynasty; league: string; team: number | null; flavour: DynastyFlavour | null; from: string | null; to: string | null; onpick: (u: Record<string, string | null>) => void; onauth: () => void } = $props();

  const h = $derived(d.history);
  const dates = $derived(h?.dates ?? []);
  const ready = $derived(h?.state === "ready" && team !== null);
  const r = new Remote<DynastyChanges>();
  const path = $derived(ready && team !== null ? dynastyChangesPath(league, team, flavour, from, to) : null);
  $effect(() => r.load(path, onauth));
  // an answer is this screen's only when it is for the league and format on screen (a late answer never leaks in)
  const c = $derived(r.data && r.data.league_id === league && r.data.flavour === d.flavour ? r.data : null);
  const rw = (v: ValueRange | null | undefined) => range(v?.min, v?.max, "unpriced");
</script>

<div class="space-y-4" data-testid="dynasty-changes" data-state={h?.state ?? "none"}>
  {#if !h || !h.available}
    <Card title="Dated changes" testid="changes-off">
      <p class="text-base text-ink-2" data-testid="changes-words">{h?.words ?? "Value history is unavailable."}</p>
      <p class="mt-1 text-sm text-ink-3">{h?.never_words}</p>
    </Card>
  {:else if h.state !== "ready"}
    <Card title="Dated changes" testid="changes-waiting">
      <p class="text-base text-ink-2" data-testid="changes-words">{h.words}</p>
      <p class="mt-1 text-sm text-ink-3">{h.never_words}{d.flavour_override ? " Snapshots are recorded in the league's own format only: use league settings to see them." : ""}</p>
    </Card>
  {:else if team === null}
    <Card title="Dated changes" testid="changes-noteam"><p class="text-base text-ink-2">Pick your team above to compare two dates.</p></Card>
  {:else}
    <Card title="Compare two snapshots" testid="changes-pick">
      <div class="flex flex-wrap items-end gap-x-4 gap-y-2">
        <label class="text-sm text-ink-2">
          <span class="ll-label mb-1 block">From</span>
          <select class="ll-input" data-testid="changes-from" value={c?.from ?? from ?? dates[0]} onchange={(e) => onpick({ from: e.currentTarget.value === dates[0] ? null : e.currentTarget.value })}>
            {#each dates.slice(0, -1) as day (day)}<option value={day}>{dateWords(day)}</option>{/each}
          </select>
        </label>
        <label class="text-sm text-ink-2">
          <span class="ll-label mb-1 block">To</span>
          <select class="ll-input" data-testid="changes-to" value={c?.to ?? to ?? dates[dates.length - 1]} onchange={(e) => onpick({ to: e.currentTarget.value === dates[dates.length - 1] ? null : e.currentTarget.value })}>
            {#each dates.slice(1) as day (day)}<option value={day}>{dateWords(day)}</option>{/each}
          </select>
        </label>
        <p class="min-w-0 flex-1 text-sm text-ink-3" data-testid="changes-basis">{h.words} Same format ({d.flavour_words}) and the same valuation scale at both dates. {h.never_words}</p>
      </div>
    </Card>
    {#if r.failure}
      <ErrorCard failure={r.failure} onretry={() => r.retry()} />
    {:else if !c}
      <div class="ll-skel h-40" aria-label="Loading" data-testid="changes-loading"></div>
    {:else if !c.available}
      <Card testid="changes-unavailable"><p class="text-base text-ink-2" data-testid="changes-words">{c.words}</p></Card>
    {:else if c.player_value && c.retained && c.incoming && c.outgoing && c.conversions && c.coverage}
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="changes-tiles">
        <StatTile label="Player value" value={signed(c.player_value.change)} caption="{fmt(c.player_value.from)} → {fmt(c.player_value.to)}" testid="chg-players" />
        <StatTile label="Player-only rank" value="{c.rank?.from ?? '—'} → {c.rank?.to ?? '—'}" size="sm" caption="{dateWords(c.from)} → {dateWords(c.to)}" testid="chg-rank" />
        <StatTile label="Draft capital" value={c.capital ? rw(c.capital.to) : "Unavailable"} size="sm" caption={c.capital ? `was ${rw(c.capital.from)}` : "pick ownership was not recorded at one date"} testid="chg-capital" />
        <StatTile label="Combined rank" value={rankWords(c.combined_rank?.to) ?? "Not given"} size="sm" caption={rankWords(c.combined_rank?.from) ? `was ${rankWords(c.combined_rank?.from)}` : "needs every pick priced"} testid="chg-combined" />
      </div>
      <Card title="Where the change in player value came from" testid="changes-lines">
        <ul class="divide-y divide-line">
          <li class="flex items-baseline justify-between gap-2 py-1.5" data-testid="line-retained"><span class="text-sm text-ink">Retained players <span class="text-ink-3">· {c.retained.n} · price moved</span></span><span class="tabnum text-sm font-bold text-ink">{signed(c.retained.change)}</span></li>
          <li class="flex items-baseline justify-between gap-2 py-1.5" data-testid="line-incoming"><span class="text-sm text-ink">Incoming players <span class="text-ink-3">· {c.incoming.n}{c.incoming.unpriced ? ` · ${c.incoming.unpriced} unpriced` : ""} · at the later date's price</span></span><span class="tabnum text-sm font-bold text-ink">{signed(c.incoming.value)}</span></li>
          <li class="flex items-baseline justify-between gap-2 py-1.5" data-testid="line-outgoing"><span class="text-sm text-ink">Outgoing players <span class="text-ink-3">· {c.outgoing.n}{c.outgoing.unpriced ? ` · ${c.outgoing.unpriced} unpriced` : ""} · at the earlier date's price</span></span><span class="tabnum text-sm font-bold text-ink">{signed(-c.outgoing.value)}</span></li>
          <li class="flex items-baseline justify-between gap-2 py-1.5" data-testid="line-conversions"><span class="text-sm text-ink">Pick conversions <span class="text-ink-3">· {c.conversions.n} · a pick that became a player</span></span><span class="tabnum text-sm font-bold text-ink">{signed(c.conversions.value)}</span></li>
          <li class="flex items-baseline justify-between gap-2 py-1.5" data-testid="line-coverage"><span class="text-sm text-ink">Data coverage <span class="text-ink-3">· {c.coverage.gained.length} newly priced, {c.coverage.lost.length} no longer priced · not a gain or a loss</span></span><span class="tabnum text-sm font-bold text-ink">{signed(c.coverage.player_value_gained - c.coverage.player_value_lost)}</span></li>
          <li class="flex items-baseline justify-between gap-2 py-1.5" data-testid="line-sum"><span class="text-sm font-semibold text-ink">Change in player value</span><span class="tabnum text-sm font-bold text-ink">{signed(c.player_value.change)}</span></li>
        </ul>
        <p class="mt-2 text-xs text-ink-3" data-testid="changes-reconcile">{c.reconciles ? "The lines add up to the change." : "The lines do not add up to the change: a roster count moved in a way the snapshots do not explain."} Priced players {c.coverage.valued_from} of {c.coverage.players_from} → {c.coverage.valued_to} of {c.coverage.players_to}.</p>
      </Card>
      <div class="space-y-4 wide:grid wide:grid-cols-2 wide:items-start wide:gap-4 wide:space-y-0">
        <Card title="Players" testid="changes-players">
          {#if c.retained.rows.length}
            <div class="ll-label mb-1">Retained: biggest moves</div>
            <ul class="mb-3 divide-y divide-line">
              {#each c.retained.rows.slice(0, 8) as x (x.id)}
                <li class="flex items-baseline justify-between gap-2 py-1" data-testid="chg-retained"><span class="truncate text-sm text-ink">{x.name ?? `Player ${x.id}`} <span class="text-ink-3">{fmt(x.from)} → {fmt(x.to)}</span></span><span class="tabnum text-sm font-bold {x.change > 0 ? 'text-good' : x.change < 0 ? 'text-bad' : 'text-ink-3'}">{signed(x.change)}</span></li>
              {/each}
            </ul>
          {/if}
          {#each [{ k: "Incoming", rows: c.incoming.rows, t: "chg-incoming" }, { k: "Outgoing", rows: c.outgoing.rows, t: "chg-outgoing" }] as g (g.k)}
            {#if g.rows.length}
              <div class="ll-label mb-1">{g.k}</div>
              <ul class="mb-3 divide-y divide-line">
                {#each g.rows as x (x.id)}<li class="flex items-baseline justify-between gap-2 py-1" data-testid={g.t}><span class="truncate text-sm text-ink">{x.name ?? `Player ${x.id}`}</span><span class="tabnum text-sm font-bold text-ink">{x.value === null ? "Unpriced" : fmt(x.value)}</span></li>{/each}
              </ul>
            {/if}
          {/each}
          {#if !c.retained.rows.length && !c.incoming.rows.length && !c.outgoing.rows.length}<p class="ll-empty">No priced player at either date.</p>{/if}
        </Card>
        <Card title="Picks" testid="changes-picks">
          {#if c.conversions.rows.length}
            <div class="ll-label mb-1">Conversions: the pick, then the player</div>
            <ul class="mb-3 divide-y divide-line">
              {#each c.conversions.rows as x (x.key)}<li class="py-1 text-sm text-ink" data-testid="chg-conversion">{x.label ?? x.key} <span class="text-ink-3">({rw(x.pick)})</span> → {x.name ?? `Player ${x.id}`} <span class="tabnum font-bold">{x.value === null ? "Unpriced" : fmt(x.value)}</span></li>{/each}
            </ul>
          {/if}
          {#each [{ k: "Retained", rows: c.picks_retained?.rows ?? [] }, { k: "Incoming", rows: c.picks_incoming?.rows ?? [] }, { k: "Outgoing", rows: c.picks_outgoing?.rows ?? [] }] as g (g.k)}
            {#if g.rows.length}
              <div class="ll-label mb-1">{g.k}</div>
              <ul class="mb-3 divide-y divide-line">
                {#each g.rows as x (x.key)}
                  <li class="flex items-baseline justify-between gap-2 py-1" data-testid="chg-pick"><span class="truncate text-sm text-ink">{x.label ?? x.key}</span><span class="tabnum text-sm text-ink-2">{"from" in x ? `${rw(x.from)} → ${rw(x.to)}` : rw(x.price)}</span></li>
                {/each}
              </ul>
            {/if}
          {/each}
          {#if !c.conversions.rows.length && !c.picks_retained?.rows.length && !c.picks_incoming?.rows.length && !c.picks_outgoing?.rows.length}<p class="ll-empty">No pick recorded at either date.</p>{/if}
          <p class="text-xs text-ink-3">A pick's price is a range while its slot is not confirmed; two ranges are shown side by side, not subtracted.</p>
        </Card>
      </div>
    {/if}
  {/if}
</div>
