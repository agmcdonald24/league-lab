<script lang="ts">
  // One traded pick's chain (TradeCard opens it on demand): the team it began with, each change of owner (a trade that was read,
  // or a change no transaction read explains — said, never filled in), then its end: still unspent with its holder,
  // or the selection it became with that player's stays, the selecting team's lineup contribution first. The pick
  // and the player it became are never both counted: the totals above hold neither the exercised pick nor its player.
  import type { RecapTradePick } from "../../lib/api";
  import { pickPrice, pickWord } from "../../lib/recap";

  let { p, id, sourceWords = "" }: { p: RecapTradePick; id?: string; sourceWords?: string } = $props();
  const c = $derived(p.chain ?? null);
  const MARK: Record<string, string> = { unread: "Not read", selection_unknown: "Not linked" }; // the two steps that are gaps, marked
</script>

{#if c}
  <div class="mt-1 rounded border border-line bg-page px-2 py-1.5 text-xs" {id} role="region" aria-label={`Chain of ${pickWord(p)}`} data-testid="pick-chain" data-key={c.key} data-history={c.history} data-end={c.end}>
    <p class="font-semibold text-ink" data-testid="chain-title">{pickWord(p)}</p>
    <ol class="space-y-1 border-l-2 border-line pb-1 pl-2.5 text-ink-2">
      {#each c.steps as s, i (i)}
        <li data-testid="chain-step" data-kind={s.kind} data-this={s.this_trade || undefined} data-selecting={s.selecting_team || undefined}>
          {#if MARK[s.kind]}<span class="ll-label mr-1 text-warn">{MARK[s.kind]}</span>{/if}<span class={s.this_trade ? "font-semibold text-ink" : ""}>{s.words}</span>{s.kind === "unspent" ? ` Its price: ${pickPrice(p)}.` : ""}
        </li>
      {/each}
    </ol>
    {#if c.contribution}<p class="text-ink-2" data-testid="chain-contribution">{c.contribution.words}{c.contribution.available && c.contribution.moved_on ? " His later stays are listed apart." : ""}</p>{/if}
    {#if c.selection}<p class="text-ink-3" data-testid="chain-counted">Counted once, as the player: the pick has no price once exercised, and neither is in the totals above{c.selection.priced ? ` (his value today: ${Math.round(c.selection.dynasty_value ?? 0).toLocaleString()})` : c.selection.priced === false ? " (the value feed does not list him)" : ""}.</p>{/if}
    <p class="text-ink-3" data-testid="chain-history">{c.history_words} {sourceWords}</p>
  </div>
{/if}
