<script lang="ts">
  // A redraft league's draft this season in hindsight (where a dynasty league has its rookie-draft grades): returns
  // by round, steals and disappointments against the same round, each manager's return, the later-round picks who
  // became regular starters and the pickups that started most. Production (the player's points) is never mixed with
  // what the drafting team used (his points in its lineup). The comparison basis and its sample are on the page.
  import type { RecapDraftReturns, RecapPickup } from "../../lib/api";
  import { lead, n1, plural, signed } from "../../lib/recap";
  import { positionColor } from "../../lib/theme";

  let { dr, pickups, pickupsBasis, isYou, only, me, league }: { league: string; me: number | null; dr: RecapDraftReturns; pickups: RecapPickup[]; pickupsBasis: string; isYou: (rid: number | null | undefined) => boolean; only: number | null } = $props();
  const mine = <T extends { roster_id: number | null }>(rows: T[] | null | undefined) => (rows ?? []).filter((r) => only == null || r.roster_id === only);
  const byStarts = $derived(mine(pickups).filter((p) => (p.starts_after ?? 0) > 0).sort((a, b) => (b.starts_after ?? 0) - (a.starts_after ?? 0) || (b.starter_points_after ?? 0) - (a.starter_points_after ?? 0)).slice(0, 5));
  const sample = $derived(dr.by_round?.[0]?.picks ?? 0);
  let allRounds = $state(false);
  let allManagers = $state(false);
</script>

{#snippet pick(p: import("../../lib/api").RecapDraftReturnPick)}
  <li class="flex justify-between gap-2 {isYou(p.roster_id) ? 'font-semibold text-accent' : ''}" data-testid="draft-pick">
    <span class="min-w-0 truncate"><span class="font-bold" style="color:{positionColor(p.position)}">{p.position}</span> {p.player_name} <span class="font-normal text-ink-3">(round {p.round}, {p.team_name})</span></span>
    <span class="tabnum shrink-0 text-ink-2" title="production against the round; then the points the drafting team started">{signed(p.over_round)} · used {n1(p.team_starter_points)}</span>
  </li>
{/snippet}

<p class="text-sm text-ink-2" data-testid="draft-returns-words">{dr.words}</p>
<p class="mt-1 text-xs text-ink-3" data-testid="draft-returns-basis">
  Compared with the same round of this draft ({sample} picks a round, one season); no draft-day ADP is archived. Production is the player's; "used" is what the drafting team started.
</p>
<details class="text-xs text-ink-3" data-testid="draft-returns-method">
  <summary class="inline-flex min-h-8 cursor-pointer items-center font-semibold text-accent">How picks are compared</summary>
  <ul class="space-y-0.5 pb-1">
    <li>{dr.baseline_words}</li>
    <li>{dr.production_words} {dr.used_words}</li>
    <li>{dr.adp?.words}</li>
    <li data-testid="draft-late-words">{dr.late_words}</li>
  </ul>
</details>

<div class="mt-3 grid gap-4 wide:grid-cols-2">
  <div class="min-w-0" data-testid="draft-by-round">
    <h4 class="ll-label mb-1">Returns by round <span class="font-normal normal-case text-ink-3">(n = {sample} picks a round)</span></h4>
    <div class="overflow-x-auto">
      <table class="w-full text-sm tabnum">
        <thead class="ll-label text-left"><tr><th class="py-1 pr-2">Round</th><th class="py-1 pr-2 text-right">Avg production</th><th class="py-1 pr-2 text-right">Avg used</th><th class="py-1">Best pick</th></tr></thead>
        <tbody class="divide-y divide-line">
          {#each (dr.by_round ?? []).slice(0, allRounds ? undefined : 3) as b (b.round)}
            <tr data-testid="round-row"><td class="py-1 pr-2">{b.round}</td><td class="py-1 pr-2 text-right">{n1(b.avg_player_points)}</td><td class="py-1 pr-2 text-right">{b.avg_team_starter_points == null ? "not known" : n1(b.avg_team_starter_points)}</td><td class="max-w-[9rem] truncate py-1 text-ink-2">{b.best}</td></tr>
          {/each}
        </tbody>
      </table>
    </div>
    {#if (dr.by_round ?? []).length > 5}
      <button type="button" class="inline-flex min-h-9 items-center text-sm font-semibold text-accent underline" aria-expanded={allRounds} onclick={() => (allRounds = !allRounds)} data-testid="rounds-all">{allRounds ? "Show fewer" : `View all ${dr.by_round?.length} rounds`}</button>
    {/if}
  </div>

  <div class="min-w-0 space-y-3">
    <div data-testid="draft-by-manager">
      <h4 class="ll-label mb-1">Draft return by manager</h4>
      <ol class="divide-y divide-line text-sm">
        {#each lead(mine(dr.by_manager), 3, me, allManagers) as m (m.roster_id)}
          <li class="flex items-center justify-between gap-2 py-1 {isYou(m.roster_id) ? 'font-semibold text-accent' : ''}" data-testid="draft-manager-row" data-you={isYou(m.roster_id) || undefined}>
            <span class="min-w-0 truncate">{m.rank}. {m.team_name}{isYou(m.roster_id) ? " (you)" : ""} <span class="font-normal text-ink-3">· best {m.best_pick.player_name} (R{m.best_pick.round})</span></span>
            <span class="tabnum shrink-0 text-ink-2">{signed(m.over_round)} · used {n1(m.team_starter_points, 0)}</span>
          </li>
        {/each}
      </ol>
      {#if mine(dr.by_manager).length > 4}<button type="button" class="inline-flex min-h-9 items-center text-sm font-semibold text-accent underline" aria-expanded={allManagers} onclick={() => (allManagers = !allManagers)} data-testid="draft-managers-all">{allManagers ? "Show fewer" : `View all ${mine(dr.by_manager).length} managers`}</button>{/if}
      <p class="mt-1 text-xs text-ink-3">First number: the picks' production against their rounds, summed. "Used": the points those picks scored in this team's lineup.</p>
    </div>
  </div>

  <div class="min-w-0" data-testid="draft-steals">
    <h4 class="ll-label mb-1">Steals</h4>
    {#if mine(dr.steals).length}<ul class="space-y-0.5 text-sm">{#each mine(dr.steals).slice(0, 3) as p (p.pick_no)}{@render pick(p)}{/each}</ul>{:else}<p class="text-sm text-ink-2">None of the league's biggest steals is yours.</p>{/if}
  </div>
  <div class="min-w-0" data-testid="draft-disappointments">
    <h4 class="ll-label mb-1">Disappointments <span class="font-normal normal-case text-ink-3">(first {(dr.late_round_from ?? 1) - 1} rounds)</span></h4>
    {#if mine(dr.disappointments).length}<ul class="space-y-0.5 text-sm">{#each mine(dr.disappointments).slice(0, 3) as p (p.pick_no)}{@render pick(p)}{/each}</ul>{:else}<p class="text-sm text-ink-2">None of the league's biggest disappointments is yours.</p>{/if}
  </div>

  <div class="min-w-0" data-testid="draft-late">
    <h4 class="ll-label mb-1">Later-round picks who became regular starters</h4>
    {#if dr.late_round_starters == null}
      <p class="text-sm text-ink-2" data-testid="draft-late-unknown">Not known.</p>
    {:else if mine(dr.late_round_starters).length}
      <ul class="space-y-0.5 text-sm">
        {#each mine(dr.late_round_starters).slice(0, 5) as p (p.pick_no)}
          <li class="flex justify-between gap-2 {isYou(p.roster_id) ? 'font-semibold text-accent' : ''}" data-testid="draft-late-row"><span class="min-w-0 truncate"><span class="font-bold" style="color:{positionColor(p.position)}">{p.position}</span> {p.player_name} <span class="font-normal text-ink-3">(round {p.round}, {p.team_name})</span></span><span class="tabnum shrink-0 text-ink-2">{plural(p.team_starts ?? 0, "start")} · {n1(p.team_starter_points)}</span></li>
        {/each}
      </ul>
    {:else}
      <p class="text-sm text-ink-2">0: no later-round pick has started that often{only != null ? " for you" : ""}.</p>
    {/if}
  </div>
  <div class="min-w-0" data-testid="draft-pickups">
    <h4 class="ll-label mb-1">Productive pickups, by starts</h4>
    {#if pickupsBasis !== "starters"}
      <p class="text-sm text-ink-2">Not known: Sleeper did not record who started.</p>
    {:else if byStarts.length}
      <ul class="space-y-0.5 text-sm">
        {#each byStarts as p (`${p.roster_id}-${p.sleeper_player_id}`)}
          <li class="flex justify-between gap-2 {isYou(p.roster_id) ? 'font-semibold text-accent' : ''}"><span class="min-w-0 truncate"><span class="font-bold" style="color:{positionColor(p.position)}">{p.position}</span> {p.player_name} <span class="font-normal text-ink-3">({p.team_name}, added week {p.week})</span></span><span class="tabnum shrink-0 text-ink-2">{plural(p.starts_after ?? 0, "start")} · {n1(p.starter_points_after)}</span></li>
        {/each}
      </ul>
    {:else}
      <p class="text-sm text-ink-2" data-testid="draft-pickups-zero">0: no pickup has started a game{only != null ? " for you" : ""}. <a class="font-semibold text-accent underline" href={`/waivers?league=${encodeURIComponent(league)}${me != null ? `&team=${me}` : ""}`}>See who is on the wire</a>.</p>
    {/if}
  </div>
</div>
