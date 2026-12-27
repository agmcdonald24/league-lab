<script lang="ts">
  // ---- TR-1: In the Trenches on the Week page and the public home, so nobody has to know where it lives. Your backs
  // still to play, with the one change that matters to each; without a roster (or a back to play), the week's next
  // games with a change. A failed read leaves the way in, never an error on someone else's page.
  import { get, trenchesMinePath, trenchesPath, type TrMine, type TrRosterSlot, type TrSlate } from "../../lib/api";
  import { isRef } from "../../lib/refleague";
  import { teamLabel } from "../../lib/theme";
  import { promoRows, rowKey, TONE_CLASS } from "../../lib/trenches";
  import TrenchesLink from "./TrenchesLink.svelte";

  let { league, team }: { league: string; team: number | null } = $props();

  let slate = $state<TrSlate | null>(null);
  let mine = $state<ReadonlyMap<string, TrRosterSlot>>(new Map());
  $effect(() => {
    let on = true;
    const roster = !isRef(league) && team !== null ? get<TrMine>(trenchesMinePath(league, team)).catch(() => null) : Promise.resolve(null);
    // together, so the rows never swap under a finger
    Promise.all([get<TrSlate>(trenchesPath(null)).catch(() => null), roster]).then(([s, m]) => {
      if (!on) return;
      mine = new Map((m?.players ?? []).map((p) => [p.gsis_id, p.slot]));
      slate = s;
    });
    return () => (on = false);
  });
  const shown = $derived(slate ? promoRows(slate.rows, mine) : { own: false, rows: [] });
  const changed = $derived(slate ? slate.rows.filter((r) => r.has_change).length : 0);
</script>

<section class="overflow-hidden rounded-lg border border-line bg-surface" style="box-shadow:var(--ll-shadow)" aria-labelledby="trenches-promo-h" data-testid="trenches-promo">
  <div class="px-inset pt-3 pb-2">
    <h2 id="trenches-promo-h" class="flex items-center gap-2 text-lg leading-tight font-bold">In the Trenches <span class="rounded-sm bg-accent-soft px-1.5 py-0.5 text-xs font-bold text-accent">New</span></h2>
    <p class="mt-0.5 text-sm leading-snug text-ink-2">{shown.own ? "Who blocks for your backs this week, and who is missing from the front they face." : "Who blocks for every run game this week, and who is missing from the front it faces."}</p>
  </div>
  {#if shown.rows.length}
    <ul class="divide-y divide-line border-y border-line">
      {#each shown.rows as { r, names } (rowKey(r))}
        <li class="px-inset pt-2" data-testid="trenches-promo-row" data-offense={r.offense}>
          <p class="font-semibold text-ink">{names.length ? names.join(", ") : `${teamLabel(r.offense)} run game`} <span class="text-sm font-normal text-ink-3">{names.length ? `${teamLabel(r.offense)} ` : ""}{r.is_home ? "vs" : "at"} {teamLabel(r.defense)}</span></p>
          {#if r.fact}<p class="text-sm leading-snug {r.has_change ? 'font-semibold' : ''} {TONE_CLASS[r.fact.tone]}">{r.fact.words}</p>{/if}
          <TrenchesLink id={`promo:${rowKey(r)}`} target={{ offense: r.offense, game_id: r.game_id, week: slate?.week }} {league} {team} label="See the line and front" testid="trenches-promo-link" />
        </li>
      {/each}
    </ul>
  {/if}
  <div class="px-inset py-1"><TrenchesLink id="promo:all" target={{}} {league} {team} label={changed && slate ? `All ${slate.rows.length} run games, ${changed} with a change` : "Every run game"} testid="trenches-promo-all" /></div>
</section>
