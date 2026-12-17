<script lang="ts">
  // Pick inventory (docs/DYNASTY.md § 6 and § 9): the next open draft by default — year, round, original team, current
  // owner, the exact slot only when the order is confirmed, the market's estimate or range, and the class to research.
  // The source's whole price list (historical slots included) is the second view. Ownership follows Sleeper's
  // traded-pick records; an unsettled order is "unresolved", never a guessed slot.
  import type { Dynasty, OwnedPick } from "../../lib/api";
  import Card from "../Card.svelte";
  import Chips from "../Chips.svelte";
  import { fmt, range } from "./fmt";

  let {
    d,
    league,
    team,
    mode,
    season,
    all,
    onpick,
  }: { d: Dynasty; league: string; team: number | null; mode: string | null; season: number | null; all: boolean; onpick: (u: Record<string, string | null>) => void } = $props();

  const inv = $derived(d.pick_inventory);
  const owned = $derived(inv?.available ? inv.picks : []);
  const hasInventory = $derived(owned.length > 0);
  const view = $derived(mode === "prices" || !hasInventory ? "prices" : "owned");
  const seasons = $derived([...new Set(owned.map((p) => p.season))].sort());
  const next = $derived(inv?.next_draft?.season ?? seasons[0] ?? null);
  const year = $derived(season !== null && seasons.includes(season) ? season : next);
  const rows = $derived(owned.filter((p) => p.season === year));
  const mineOnly = $derived(mode === "mine" && team !== null);
  const shown = $derived(mineOnly ? rows.filter((p) => p.yours) : rows);
  const order = $derived(year !== null ? (inv?.coverage?.slots?.[String(year)] ?? "unresolved") : "unresolved");
  const rounds = $derived([...new Set(shown.map((p) => p.round))].sort((a, b) => a - b));
  const prices = $derived(d.picks ?? []);
  const PRICES_SHOWN = 12;
  const roundWord = (r: number) => (r === 1 ? "1st" : r === 2 ? "2nd" : r === 3 ? "3rd" : `${r}th`);
  const own = (name: string) => (/s$/i.test(name) ? `${name}'` : `${name}'s`);
  const priceWords = (p: OwnedPick) => (p.price.status === "unpriced" ? "Unpriced" : range(p.price.min, p.price.max));
  const MODES = $derived([
    { key: "owned", label: "Owned picks" },
    ...(team !== null ? [{ key: "mine", label: "My picks" }] : []),
    { key: "prices", label: `Price list (${prices.length})` },
  ]);
  const modeKey = $derived(view === "prices" ? "prices" : mineOnly ? "mine" : "owned");
</script>

<Card title={view === "owned" ? `Pick inventory${year !== null ? `: the ${year} draft` : ""}` : "The source's price list"} testid="dynasty-picks">
  {#if hasInventory}
    <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
      <div>
        <div class="ll-label mb-1">Show</div>
        <Chips items={MODES} current={modeKey} label="Picks shown" testid="picks-mode" onpick={(k) => onpick({ picks: k === "owned" ? null : k, all: null })} />
      </div>
      {#if view === "owned" && seasons.length > 1}
        <div>
          <div class="ll-label mb-1">Draft</div>
          <Chips items={seasons.map((s) => ({ key: String(s), label: s === next ? `${s} (next)` : String(s) }))} current={String(year)} label="Draft year" testid="picks-season" onpick={(k) => onpick({ season: Number(k) === next ? null : k })} />
        </div>
      {/if}
    </div>
  {:else if inv && !inv.available}
    <p class="mb-2 text-sm text-ink-2" data-testid="picks-unavailable">Pick ownership: unavailable. {inv.words} The source's prices are below.</p>
  {:else if d.ownership}
    <p class="mb-2 text-sm text-ink-2" data-testid="picks-none">{d.league_type === "redraft" ? "A redraft league holds no future picks, so there is no inventory to show." : "No unspent pick to list."} The source's prices are below.</p>
  {/if}

  {#if view === "owned"}
    <p class="mb-2 text-sm text-ink-3" data-testid="picks-order">
      {#if order === "confirmed"}The {year} draft order is set on Sleeper: each pick shows its slot.{:else}The {year} draft order is not set on Sleeper yet (a lottery or the final standings can still move it): every slot is <span class="font-semibold text-ink-2">unresolved</span>, and a pick is priced as the range the source gives its round.{/if}
      {#if year !== null}<a class="ll-link" href={`/prospects?league=${encodeURIComponent(league)}${team !== null ? `&team=${team}` : ""}&class=${year}`} data-testid="picks-prospects">Research the {year} prospects</a>{/if}
    </p>
    {#each rounds as rnd (rnd)}
      <div class="mt-2" data-testid="picks-round" data-round={rnd}>
        <div class="ll-label mb-1">{year} · {roundWord(rnd)} round</div>
        <ul class="divide-y divide-line">
          {#each shown.filter((p) => p.round === rnd) as p (p.key)}
            <li class="grid grid-cols-[1fr_auto] gap-x-3 py-1.5" data-testid="inv-pick" data-you={p.yours || undefined} data-traded={p.traded || undefined} data-key={p.key}>
              <span class="min-w-0">
                <span class="block truncate text-sm {p.yours ? 'font-bold text-accent' : 'font-semibold text-ink'}">
                  {p.slot !== null ? `${p.round}.${String(p.slot).padStart(2, "0")}` : roundWord(p.round)} · {own(p.original_team ?? `Team ${p.original_roster_id}`)} pick
                </span>
                <span class="block text-xs text-ink-3">
                  Held by <span class={p.yours ? "font-semibold text-accent" : "text-ink-2"}>{p.yours ? "you" : (p.owner_team ?? `Team ${p.owner_roster_id}`)}</span>{p.traded ? " (traded)" : ""} · slot {p.slot_status === "confirmed" && p.slot !== null ? p.slot : "unresolved"}
                </span>
              </span>
              <span class="text-right">
                <span class="tabnum block text-sm font-bold text-ink" data-testid="inv-price">{priceWords(p)}</span>
                <span class="block text-xs text-ink-3">{p.price.status === "range" ? "range" : p.price.status === "unpriced" ? "no market price" : p.price.status === "round" ? "whole round" : p.price.status}</span>
              </span>
            </li>
          {/each}
        </ul>
      </div>
    {/each}
    {#if !shown.length}<p class="ll-empty" data-testid="picks-empty">{mineOnly ? `You hold no pick in the ${year} draft.` : "No unspent pick in this draft."}</p>{/if}
    <p class="mt-3 text-xs text-ink-3" data-testid="picks-ownership">
      {inv?.ownership_words} No player is mapped to a pick before the pick is made. Prices in {d.flavour_words}, {d.source.name}, {d.source.date_words ?? "date unknown"}.
    </p>
  {:else}
    <p class="mb-2 text-sm text-ink-3" data-testid="prices-words">
      Every pick the source prices, in {d.flavour_words}: {prices.length} entries, past drafts' slots included. A slot (1.01) once an order is known upstream, a third of a round before it. This list says
      nothing about who holds a pick.
    </p>
    <ul class="divide-y divide-line">
      {#each prices.slice(0, all ? prices.length : PRICES_SHOWN) as p (p.label)}
        <li class="flex items-center justify-between gap-2 py-1" data-testid="dyn-pick">
          <span class="text-sm text-ink">{p.label}</span>
          <span class="tabnum text-sm font-bold text-ink">{fmt(p.value)}</span>
        </li>
      {/each}
    </ul>
    {#if prices.length > PRICES_SHOWN && !all}
      <button type="button" class="mt-2 text-sm font-semibold text-accent" data-testid="prices-all" onclick={() => onpick({ all: "1" })}>All {prices.length} entries</button>
    {/if}
  {/if}
</Card>
