<script lang="ts">
  // MX-1 (cbx1.0): why this corner ranks where he does, and how much of the receiver's work may involve him. Two
  // questions kept apart: a strong answer to the first says little about the second. Every number is the mart's own
  // (GET /api/matchups/board `corner_evidence`); an unavailable one is an em dash. No colour carries a meaning, and
  // nothing here is a verdict on the receiver.
  import type { BoardRow, CornerEvidence, CornerWindowKey } from "../../../lib/api";
  import { callOf, shareWords, zonesOf, type Locations } from "../../../lib/coverage";
  import { DASH, digitsOf, fraction, markOf, num, pctOf, rankOf, sampleWords, targetedWords, windowsOf } from "../../../lib/cornerEvidence";
  import { surname } from "../../../lib/personName";
  import { teamLabel } from "../../../lib/theme";
  import CornerPlays from "../evidence/CornerPlays.svelte";

  // `season`, `week`, `onauth` (MX-3): for his credited plays, a request of their own made when the sheet opens
  let { ev, id, row, at = null, season = null, week = null, onauth = () => {} }: { ev: CornerEvidence | null | undefined; id: string | null; row: BoardRow; at?: Locations | null; season?: number | null; week?: number | null; onauth?: () => void } = $props();
  const corner = $derived(ev && id ? (ev.corners[id] ?? null) : null);
  const has = $derived(windowsOf(ev, id));
  let picked = $state<{ id: string | null; key: CornerWindowKey } | null>(null); // a choice belongs to the corner it was made on
  const key = $derived(picked?.id === id && has.keys.includes(picked.key) ? picked.key : has.first);
  const w = $derived(corner && key ? (corner.windows[key] ?? null) : null);
  const targeted = $derived(w ? targetedWords(w) : null);
  const said = $derived(new Map((ev?.components ?? []).map((c) => [c.key, c])));
  const best = $derived(w?.strongest ? (said.get(w.strongest)?.strongest_words ?? null) : null);
  const snapsWords = $derived(w?.coverage.method ? (ev?.snaps_words[w.coverage.method] ?? null) : null);
  const windowLabel = $derived(ev?.windows.find((x) => x.key === key)?.label ?? "");

  // ---- who will he see: where throws to the receiver went, and the corners the defense lists
  const zones = $derived(at ? zonesOf(at) : []);
  const SLOT: Record<string, string> = { LCB: "Left CB", RCB: "Right CB", NB: "Slot CB" };
  const changed = $derived(row.matchup_evidence?.changed ?? null);
  const away = $derived(new Set((changed?.missing ?? []).map((m) => m.gsis_id)));
  const listed = $derived(changed?.listed ?? []);
  const lean = $derived(callOf(row) === "likely");
  const rankIn = (g: string) => {
    const x = key ? ev?.corners[g]?.windows[key] : null;
    return x?.ranked && x.rank != null ? `No. ${x.rank}${x.of ? ` of ${x.of}` : ""}` : x ? "Unranked" : DASH;
  };
</script>

{#if corner && w && ev}
  <div data-testid="corner-evidence" data-window={key}>
    {#if ev.windows.length > 1}
      <div class="nx-split mt-4" role="group" aria-label="Games counted">
        {#each ev.windows as x (x.key)}
          <button type="button" aria-pressed={x.key === key} disabled={!has.keys.includes(x.key)} class="disabled:opacity-40" onclick={() => (picked = { id, key: x.key })} data-testid="cx-window-{x.key}">{x.label}</button>
        {/each}
      </div>
    {/if}

    <p class="nx-num mt-4 text-[34px]" data-testid="cx-rank">{w.ranked && w.rank != null ? `No. ${w.rank}${w.of ? ` of ${w.of}` : ""}` : ev.unranked_words}</p>
    <p class="mt-1.5 text-xs text-ink-3" data-testid="cx-sample">{windowLabel} · {sampleWords(w)}</p>
    <p class="mt-2 text-sm leading-relaxed text-ink-2" data-testid="cx-lead">
      {#if w.ranked}
        Among {w.of ?? "the"} qualifying corners. No. 1 is the toughest to throw on.
      {:else}
        {w.coverage.min_to_rank != null && w.coverage.snaps != null ? `Ranking needs ${w.coverage.min_to_rank} coverage snaps in this window; he has ${w.coverage.method === "participation" ? "" : "about "}${w.coverage.snaps}.` : "He is outside the group that is ranked in this window."} That says nothing about how good he is.
      {/if}
      {#if targeted}{targeted}{/if}
      {#if best}His best of the three: {best}.{/if}
    </p>

    <h4 class="nx-cap mt-5">Why this rank?</h4>
    <table class="mt-1.5 w-full text-[13px]" data-testid="cx-components">
      <thead>
        <tr class="text-left text-xs text-ink-3"><th class="py-1 pr-2 font-normal">Lower is tougher</th><th class="px-1 text-right font-normal">Him</th><th class="px-1 text-right font-normal">Typical</th><th class="pl-1 text-right font-normal">Rank</th></tr>
      </thead>
      <tbody>
        {#each w.components as c (c.key)}
          {@const m = markOf(c)}
          <tr class="border-t border-line align-top" data-testid="cx-{c.key}">
            <th scope="row" class="py-2 pr-2 text-left font-normal">
              {said.get(c.key)?.label ?? c.key}
              {#if m !== null}<span class="track" aria-hidden="true"><i style="left:{100 * m}%"></i></span>{/if}
            </th>
            <td class="px-1 py-2 text-right font-bold tabular-nums">{num(c.value, digitsOf(c.key))}</td>
            <td class="px-1 py-2 text-right text-ink-2 tabular-nums">{num(c.median, digitsOf(c.key))}</td>
            <td class="py-2 pl-1 text-right whitespace-nowrap tabular-nums">{rankOf(c)}</td>
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="mt-1 text-xs text-ink-3">Typical = the median of the qualifying corners in the same window. The mark runs from last (left) to first (right).</p>
    <details class="mt-2 text-xs leading-relaxed text-ink-2" data-testid="cx-definition">
      <summary class="min-h-11 cursor-pointer py-3 font-bold text-ink">How the rank is built</summary>
      <p>{ev.definition}</p>
      {#if snapsWords}<p class="mt-2">{snapsWords} {ev.snaps_limit}</p>{/if}
      <p class="mt-2">{ev.source}{ev.through?.week != null ? ` Through week ${ev.through.week} of ${ev.through.season}.` : ""}</p>
    </details>

    <h4 class="nx-cap mt-4">Throws his way</h4>
    <dl class="mt-1.5 grid grid-cols-3 gap-x-3 gap-y-2.5 text-[13px]" data-testid="cx-throws">
      <div><dt class="text-xs text-ink-3">Caught / targets</dt><dd class="font-bold tabular-nums">{fraction(w.throws.completions, w.throws.targets)}</dd></div>
      <div><dt class="text-xs text-ink-3">Catch rate</dt><dd class="font-bold tabular-nums">{pctOf(w.throws.completion_rate)}</dd></div>
      <div><dt class="text-xs text-ink-3">Yards</dt><dd class="font-bold tabular-nums">{num(w.throws.yards)}</dd></div>
      <div><dt class="text-xs text-ink-3">Yards / target</dt><dd class="font-bold tabular-nums">{num(w.throws.yards_per_target, 1)}</dd></div>
      <div><dt class="text-xs text-ink-3">TD</dt><dd class="font-bold tabular-nums">{num(w.throws.tds)}</dd></div>
      <div><dt class="text-xs text-ink-3">INT</dt><dd class="font-bold tabular-nums">{num(w.throws.ints)}</dd></div>
      <div><dt class="text-xs text-ink-3">Target depth</dt><dd class="font-bold tabular-nums">{num(w.throws.adot, 1)}</dd></div>
      <div><dt class="text-xs text-ink-3">YAC / catch</dt><dd class="font-bold tabular-nums">{num(w.throws.yac_per_catch, 1)}</dd></div>
      <div><dt class="text-xs text-ink-3">Passer rating</dt><dd class="font-bold tabular-nums">{num(w.throws.passer_rating, 1)}</dd></div>
    </dl>
    <p class="mt-2.5 flex items-baseline justify-between gap-3 border-t border-line pt-2.5 text-[13px]" data-testid="cx-breakups">
      <span>Passes broken up<small class="block text-xs text-ink-3">Credited on the play, counted apart from the throws above</small></span>
      <b class="tabular-nums">{num(w.throws.pass_defenses)}</b>
    </p>
    <p class="mt-2 text-xs leading-relaxed text-ink-3">{ev.limit}</p>
  </div>
{/if}
{#if id && row.opponent}
  {#key id}<CornerPlays {id} defense={row.opponent} {season} {week} {onauth} />{/key}
{/if}

<div class="mt-4 border-t border-line pt-3" data-testid="cx-who">
  <h4 class="nx-cap">Who will he see?</h4>
  {#if at && at.kind !== "none" && zones.length}
    <p class="mt-1.5 text-[13px]" data-testid="cx-mix">
      Throws to {surname(row.player_name)}: {#each zones as z, i (z.key)}{i ? " · " : ""}<b>{shareWords(z.share)}</b> {z.key}{/each}
    </p>
    <p class="mt-1 text-xs leading-relaxed text-ink-3">{at.located != null ? `${at.located} located target${at.located === 1 ? "" : "s"}, ` : ""}{at.words}, the offense’s view. Where the throw went, not where he lined up: the middle of the field is not the slot.</p>
  {:else}
    <p class="mt-1.5 text-[13px] text-ink-2" data-testid="cx-mix">{at?.words ?? "No location sample available for him yet."}</p>
  {/if}
  {#if listed.length}
    <p class="mt-3 text-xs text-ink-3">{lean ? `${teamLabel(row.opponent)} lists at corner` : `No clear lean, so any of ${teamLabel(row.opponent)}’s corners`}</p>
    <ul class="mt-1" data-testid="cx-listed">
      {#each listed as c (c.gsis_id)}
        <li class="flex items-baseline justify-between gap-3 py-1 text-[13px]">
          <span class="min-w-0"><b class="break-words">{c.name}</b> <span class="text-xs text-ink-3">{SLOT[c.slot] ?? "CB"}{away.has(c.gsis_id) ? " · not expected to play" : ""}</span></span>
          <span class="shrink-0 text-ink-2 tabular-nums">{rankIn(c.gsis_id)}</span>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .track {
    position: relative;
    display: block;
    height: 2px;
    margin-top: 7px;
    background: var(--ll-line-strong, #3a4753);
  }
  .track > i {
    position: absolute;
    top: -4px;
    width: 3px;
    height: 10px;
    margin-left: -1.5px;
    background: var(--ll-ink, #e8edf1);
  }
</style>
