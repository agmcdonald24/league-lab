<script lang="ts">
  // One trade, each side read apart: what came back, its immediate return (starts and points that counted since),
  // its market value today in a dynasty league (dated; never in redraft), its picks (unspent / exercised /
  // unpriced — never 0), and what keeps the deal open. A winner only when nothing is unresolved.
  import type { RecapTrade } from "../../lib/api";
  import PickChain from "./PickChain.svelte";
  import { IMMEDIATE_REASON, n0, n1, pickPrice, pickWord, plural } from "../../lib/recap";

  let { t, isYou, sourceWords = "" }: { t: RecapTrade; isYou: (rid: number | null | undefined) => boolean; sourceWords?: string } = $props();
  const open = $state<Record<string, boolean>>({});
  const outcome = $derived(t.overall_winner_roster_id != null ? "winner" : t.complete ? "settled" : "open");
</script>

<article class="rounded-md bg-sunken px-3 py-2 text-sm" data-testid="trade-row" data-state={outcome} data-trade={t.transaction_id}>
  <header class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
    <h4 class="ll-label">Week {t.week}</h4>
    <span class="text-xs font-semibold {outcome === 'open' ? 'text-ink-3' : 'text-ink-2'}" data-testid="trade-state">{outcome === "open" ? "Open: not settled" : outcome === "winner" ? "Ahead so far" : "No winner"}</span>
  </header>
  {#if t.verdict_words}<p class="mt-0.5 text-ink-2" data-testid="trade-verdict">{t.verdict_words}</p>{/if}
  <div class="mt-1.5 grid gap-1.5 sm:grid-cols-2">
    {#each t.sides as s (s.roster_id)}
      <section class="min-w-0 rounded border border-line bg-surface px-2.5 py-1.5" data-testid="trade-side" data-you={isYou(s.roster_id) || undefined}>
        <h5 class="break-words text-ink-2">
          <span class="font-semibold {isYou(s.roster_id) ? 'text-accent' : 'text-ink'}">{s.team_name}{isYou(s.roster_id) ? " (you)" : ""}</span> received
          <span class="text-ink">{[...s.players.map((p) => p.player_name), ...s.picks.map((p) => pickWord(p))].join(", ") || "nothing"}</span>
        </h5>
        <p class="mt-0.5 text-xs text-ink-2" data-testid="trade-immediate">
          {#if s.immediate.available && s.immediate.starter_points != null}Since the deal: {plural(s.immediate.starts ?? 0, "start")}, {n1(s.immediate.starter_points)} points counted{(s.immediate.rostered_points ?? 0) - s.immediate.starter_points > 0.05
              ? ` (${n1((s.immediate.rostered_points ?? 0) - s.immediate.starter_points)} more on the bench)`
              : ""}.{:else if s.immediate.available}Since the deal: {n1(s.immediate.rostered_points)} points while rostered; who started is not known.{:else}Points since: not known ({IMMEDIATE_REASON[s.immediate.reason ?? ""] ?? "not available"}).{/if}
        </p>
        {#if s.market.available}
          <p class="text-xs text-ink-2" data-testid="trade-market">
            Market today: {s.market.players_value != null ? `${n0(s.market.players_value)} for ${plural(s.market.priced_players, "priced player")}` : "no priced player"}{s.market.pick_estimate_low != null
              ? `; picks estimated ${n0(s.market.pick_estimate_low)}${s.market.pick_estimate_high !== s.market.pick_estimate_low ? `–${n0(s.market.pick_estimate_high)}` : ""}, kept apart`
              : ""}{s.market.unpriced.length ? `; unpriced: ${s.market.unpriced.join(", ")}` : ""}.
          </p>
        {/if}
        {#if s.unresolved.length}<p class="text-xs text-ink-2" data-testid="trade-unresolved">Unresolved: {s.unresolved.map((u) => u.label).join(", ")}.</p>{/if}
        <!-- a lone player with no price to show is already read in full by the line above -->
        {#if s.players.length + s.picks.length > 1 || s.picks.length > 0 || s.market.available}
          <details class="mt-0.5 text-xs" data-testid="trade-detail">
            <summary class="inline-flex min-h-8 cursor-pointer items-center font-semibold text-accent">Asset by asset</summary>
            <ul class="space-y-0.5 pb-1 text-ink-2">
              {#each s.players as p (p.sleeper_player_id)}
                <li data-testid="trade-player">
                  <span class="text-ink">{p.player_name}</span> ({p.position}):
                  {#if p.starts_since != null}{plural(p.starts_since, "start")}, {n1(p.starter_points_since)} points counted{(p.rostered_points_since ?? 0) - (p.starter_points_since ?? 0) > 0.05
                      ? `, ${n1((p.rostered_points_since ?? 0) - (p.starter_points_since ?? 0))} more on the bench`
                      : ""}{:else if p.rostered_points_since != null}{n1(p.rostered_points_since)} points while rostered{:else}points since not known{/if}{#if "priced" in p}; {p.priced ? `value ${n0(p.dynasty_value)}` : "unpriced"}{/if}
                </li>
              {/each}
              {#each s.picks as p, i (i)}
                <li data-testid="trade-pick" data-status={p.status}><span class="text-ink">{pickWord(p)}</span>: {p.status_words}{p.status === "unspent" ? `; ${pickPrice(p)}` : ""}</li>
              {/each}
            </ul>
          </details>
        {/if}
        {#if s.picks.some((p) => p.chain)}
          <!-- each pick's chain behind its own button: one wrapped row while closed, so a long page stays short -->
          <div class="mt-1 flex flex-wrap items-center gap-1.5 text-xs" data-testid="pick-chains">
            <span class="text-ink-3">Chain of</span>
            {#each s.picks as p, i (i)}
              {#if p.chain}
                {@const k = `${t.transaction_id}-${s.roster_id}-${p.key}`}
                <button
                  type="button"
                  class="inline-flex min-h-8 items-center rounded-full border px-2.5 font-semibold {open[k] ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong text-accent hover:border-accent'}"
                  aria-expanded={!!open[k]}
                  aria-controls={`chain-${k}`}
                  onclick={() => (open[k] = !open[k])}
                  data-testid="pick-chain-toggle"
                  data-key={p.key}>{pickWord(p)}</button
                >
              {/if}
            {/each}
          </div>
          {#each s.picks as p, i (i)}
            {#if p.chain && open[`${t.transaction_id}-${s.roster_id}-${p.key}`]}<PickChain {p} id={`chain-${t.transaction_id}-${s.roster_id}-${p.key}`} {sourceWords} />{/if}
          {/each}
          {#if s.picks_return && s.picks_return.selected_by_this_side > 0 && s.picks_return.starter_points != null && s.picks.some((p) => open[`${t.transaction_id}-${s.roster_id}-${p.key}`])}
            <p class="mt-1 text-xs text-ink-2" data-testid="trade-picks-return">What the picks it used became: {plural(s.picks_return.starts ?? 0, "start")}, {n1(s.picks_return.starter_points)} points counted for it, shown apart and not added to the lines above.</p>
          {/if}
        {/if}
      </section>
    {/each}
  </div>
</article>
