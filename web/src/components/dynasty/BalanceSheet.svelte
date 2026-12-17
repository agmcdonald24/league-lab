<script lang="ts">
  // The team balance sheet (docs/DYNASTY.md § 9): player value, draft capital and combined franchise value at ONE
  // valuation date and format. Priced subtotals apart from what is unpriced; capital and the total as a range while a
  // slot is not confirmed; starters from the best legal lineup by value; bench and taxi; positional subtotals; the
  // player-only rank always and the combined rank only with complete pick coverage. The parts reconcile to the total.
  import type { Dynasty, SheetRoster } from "../../lib/api";
  import { positionColor } from "../../lib/theme";
  import Card from "../Card.svelte";
  import Expander from "../Expander.svelte";
  import StatTile from "../StatTile.svelte";
  import { fmt, pct, range, rankWords } from "./fmt";

  let { d, you }: { d: Dynasty; you: SheetRoster } = $props();

  const pl = $derived(you.players);
  const pk = $derived(you.picks);
  const combined = $derived(d.sheet?.combined_rank);
  const share = (v: number) => (pl.value ? v / pl.value : null);
  const parts = $derived([
    { key: "starters", label: "Starters", value: pl.starters.value, n: pl.starters.n, note: "best legal lineup by value" },
    { key: "bench", label: "Bench", value: pl.bench.value, n: pl.bench.n, note: pl.bench.n_ir ? `${pl.bench.n_ir} on injured reserve` : "not in that lineup" },
    { key: "taxi", label: "Taxi squad", value: pl.taxi.value, n: pl.taxi.n, note: "cannot start until promoted" },
  ]);
  const capitalCaption = $derived(
    !pk.available
      ? (d.pick_inventory?.words ?? "Pick ownership was not read")
      : !pk.n
        ? "no unspent pick to hold"
        : `${pk.n} unspent pick${pk.n === 1 ? "" : "s"}${pk.unpriced ? ` · ${pk.unpriced} unpriced, not counted` : ""}${pk.exact ? "" : " · a range: slots not confirmed"}`,
  );
  const totalCaption = $derived(
    !you.total.includes_picks
      ? "players only: pick ownership was not read"
      : you.combined_rank
        ? `players + unspent picks · rank ${rankWords(you.combined_rank)} of ${pl.of}`
        : `players + unspent picks · ${combined?.reason === "picks_unpriced" ? "no combined rank: some picks are unpriced" : "no combined rank"}`,
  );
  const basis = $derived(
    `${you.team_name}: ${fmt(pl.value)} in players` +
      (you.total.includes_picks && pk.n ? ` + ${range(pk.value_min, pk.value_max)} in picks = ${range(you.total.value_min, you.total.value_max)}` : "") +
      `, all in ${d.flavour_words} on the values of ${d.source.date_words ?? "an unknown date"}.`,
  );
  const unpricedNote = $derived.by(() => {
    const parts = [pl.n_unpriced ? `${pl.n_unpriced} player${pl.n_unpriced === 1 ? "" : "s"}` : "", pk.unpriced ? `${pk.unpriced} pick${pk.unpriced === 1 ? "" : "s"}` : ""].filter(Boolean);
    if (!parts.length) return null;
    return `${parts.join(" and ")} without a market price ${pl.n_unpriced + (pk.unpriced ?? 0) === 1 ? "is" : "are"} listed below and not added as zero.`;
  });
</script>

<div class="space-y-4" data-testid="dynasty-balance">
  <div class="grid grid-cols-1 gap-2 sm:grid-cols-3" data-testid="balance-tiles">
    <StatTile label="Player value" value={fmt(pl.value)} caption="{pl.n_valued} of {pl.n_players} players priced · rank {pl.rank} of {pl.of}" testid="tile-players" />
    <StatTile label="Draft capital" value={pk.available ? range(pk.value_min, pk.value_max, pk.n ? "Unpriced" : "None") : "Unavailable"} size={pk.exact || !pk.available ? "md" : "sm"} caption={capitalCaption} testid="tile-capital" />
    <StatTile label="Franchise value" value={range(you.total.value_min, you.total.value_max)} size={you.total.exact ? "md" : "sm"} caption={totalCaption} testid="tile-total" />
  </div>
  <p class="text-sm text-ink-3" data-testid="balance-basis">
    {basis}
    {#if unpricedNote}<span data-testid="balance-unpriced-note">{unpricedNote}</span>{/if}
  </p>

  <div class="space-y-4 wide:grid wide:grid-cols-2 wide:items-start wide:gap-4 wide:space-y-0">
    <Card title="Starters and reserves" testid="balance-split">
      <div class="space-y-2">
        {#each parts as p (p.key)}
          <div data-testid="split-{p.key}">
            <div class="flex items-baseline justify-between gap-2">
              <span class="text-sm font-semibold text-ink">{p.label} <span class="font-normal text-ink-3">· {p.n} · {p.note}</span></span>
              <span class="tabnum text-sm font-bold text-ink">{fmt(p.value)} <span class="font-normal text-ink-3">{pct(share(p.value))}</span></span>
            </div>
            <span class="block h-1.5 overflow-hidden rounded-sm bg-sunken" aria-hidden="true"><span class="block h-full rounded-sm bg-accent" style="width:{(share(p.value) ?? 0) * 100}%"></span></span>
          </div>
        {/each}
        <div class="flex items-baseline justify-between gap-2 border-t border-line pt-2" data-testid="split-sum">
          <span class="text-sm text-ink-2">Starters + bench + taxi</span>
          <span class="tabnum text-sm font-bold text-ink">{fmt(pl.starters.value + pl.bench.value + pl.taxi.value)}</span>
        </div>
      </div>
      <p class="mt-2 text-xs text-ink-3" data-testid="starter-words">{d.sheet?.starter_words}</p>
      <Expander title="The starting lineup by value" caption="{pl.starters.n} slots filled" testid="balance-lineup">
        <ul class="divide-y divide-line">
          {#each pl.starters.slots as s (s.slot)}
            <li class="grid grid-cols-[5.5rem_1fr_auto] items-center gap-2 py-1" data-testid="lineup-slot">
              <span class="ll-label">{s.slot.replace("SUPER_FLEX", "SUPERFLEX")}</span>
              <span class="truncate text-sm text-ink"><span class="font-bold" style="color:{positionColor(s.position)}">{s.position}</span> {s.name}</span>
              <span class="tabnum text-sm font-bold text-ink">{fmt(s.value)}</span>
            </li>
          {/each}
        </ul>
        {#if pl.starters.empty_slots.length}
          <p class="mt-1 text-xs text-ink-3" data-testid="lineup-empty">Left empty: {pl.starters.empty_slots.join(", ")}. The market prices nobody on this roster for {pl.starters.empty_slots.length === 1 ? "that slot" : "those slots"}.</p>
        {/if}
      </Expander>
    </Card>

    <div class="space-y-4">
      <Card title="Player value by position" testid="balance-positions">
        <div class="space-y-2">
          {#each pl.by_position as b (b.position)}
            <div data-testid="pos-{b.position}">
              <div class="flex items-baseline justify-between gap-2">
                <span class="text-sm font-bold" style="color:{positionColor(b.position)}">{b.position} <span class="font-normal text-ink-3">· {b.n} priced</span></span>
                <span class="tabnum text-sm font-bold text-ink">{fmt(b.value)} <span class="font-normal text-ink-3">{pct(b.share)}</span></span>
              </div>
              <span class="block h-1.5 overflow-hidden rounded-sm bg-sunken" aria-hidden="true"><span class="block h-full rounded-sm" style="width:{(b.share ?? 0) * 100}%;background:{positionColor(b.position)}"></span></span>
            </div>
          {/each}
          <div class="flex items-baseline justify-between gap-2 border-t border-line pt-2" data-testid="pos-sum">
            <span class="text-sm text-ink-2">All positions</span>
            <span class="tabnum text-sm font-bold text-ink">{fmt(pl.by_position.reduce((a, b) => a + b.value, 0))}</span>
          </div>
        </div>
      </Card>

      <Card title="Coverage" testid="balance-coverage">
        <ul class="space-y-1 text-sm text-ink-2">
          <li data-testid="coverage-players"><span class="font-semibold text-ink">{pl.n_valued} of {pl.n_players} players</span> have a market price ({pct(pl.coverage)}).</li>
          {#if pk.available}
            <li data-testid="coverage-picks">
              <span class="font-semibold text-ink">{pk.priced} of {pk.n} unspent picks</span> are priced{pk.n && !pk.exact ? ", as a range until the draft order is confirmed" : ""}.
            </li>
          {:else}
            <li data-testid="coverage-picks">Draft capital: unavailable. {d.pick_inventory?.words}</li>
          {/if}
          <li data-testid="coverage-rank">
            {#if combined?.available}Combined rank: {rankWords(you.combined_rank)} of {pl.of}. {combined.words}{:else}Combined rank: not given. {combined?.words}{/if}
          </li>
        </ul>
        {#if you.unpriced?.length}
          <Expander title="Unpriced players" caption="{you.unpriced.length} · counted, never as zero" testid="balance-unpriced">
            <ul class="grid grid-cols-1 gap-x-4 text-sm text-ink-2 sm:grid-cols-2">
              {#each you.unpriced as u (u.sleeper_id)}
                <li data-testid="unpriced-row">{u.name ?? `Player ${u.sleeper_id}`}{u.position ? ` · ${u.position}` : ""} <span class="text-ink-3">· unpriced</span></li>
              {/each}
            </ul>
            <p class="mt-1 text-xs text-ink-3">Kickers, defenses and players the source does not rank. Unknown is not zero: they are simply outside the total.</p>
          </Expander>
        {/if}
      </Card>
    </div>
  </div>
</div>
