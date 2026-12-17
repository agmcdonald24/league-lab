<script lang="ts">
  // The selected team's season above the league report. The lead changes with the format: a redraft manager sees
  // the adds and what they returned in the lineup; a dynasty manager sees the share of the league's trades, where the
  // lineup's points came from and the picks that moved. A real zero is said with the next thing to do; a number
  // the data cannot support is said to be unknown.
  import type { RecapPosition, RecapStory } from "../../lib/api";
  import { n1, ordinal, pct, pickPrice, pickWord, plural, rec, signed } from "../../lib/recap";
  import { positionColor } from "../../lib/theme";
  import StatTile from "../StatTile.svelte";

  let { s, league }: { s: RecapStory; league: string } = $props();
  const POS: RecapPosition[] = ["QB", "RB", "WR", "TE", "K", "DEF"];
  const q = $derived(`?league=${encodeURIComponent(league)}&team=${s.roster_id}`);
  const dynasty = $derived(s.league_type === "dynasty");
  const starters = $derived(s.adds.rows.filter((p) => (p.starts_after ?? 0) > 0).sort((a, b) => (b.starter_points_after ?? 0) - (a.starter_points_after ?? 0)));
  const used = $derived(s.points_used.available ? s.points_used : null);
</script>

<section class="rounded-lg border border-line bg-surface p-inset ring-1 ring-accent/40" style="box-shadow:var(--ll-shadow)" aria-labelledby="recap-story-h" data-testid="recap-story" data-format={s.league_type}>
  <h3 id="recap-story-h" class="ll-label">Your season: {s.team_name}</h3>
  <p class="mt-1 text-base font-semibold text-ink" data-testid="story-words">{s.words}</p>
  <div class="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
    <StatTile label="Finish" value={ordinal(s.finish)} caption={`of ${s.teams}, regular season`} testid="story-finish" />
    <StatTile label="Record" value={rec(s.wins, s.losses, s.ties)} caption={`${n1(s.points_for, 0)} points for`} testid="story-record" />
    <StatTile label="All-play" value={`${s.all_play_wins}–${s.all_play_losses}`} caption={`luck ${signed(s.luck_wins)} wins`} testid="story-allplay" />
    {#if dynasty}
      <StatTile label="Trades" value={`${s.trades.involved} of ${s.trades.league}`} caption="of the league's trades involved you" testid="story-trades" />
    {:else}
      <StatTile label="Adds" value={s.adds.adds} caption={`${s.adds.claims} claims, ${s.adds.free_agent_adds} free agents`} testid="story-adds" />
    {/if}
  </div>

  <div class="mt-3 grid gap-3 wide:grid-cols-2">
    {#if !dynasty}
      <div class="min-w-0" data-testid="story-pickups">
        <h4 class="ll-label mb-1">Which adds made starts</h4>
        {#if s.adds.adds === 0}
          <p class="text-sm text-ink-2">You made no add this season. <a class="font-semibold text-accent underline" href={`/waivers${q}`}>See who is on the wire</a>.</p>
        {:else if s.adds.basis !== "starters"}
          <p class="text-sm text-ink-2">Not known: Sleeper did not record who started, so which of your {plural(s.adds.adds, "add")} played in your lineup cannot be said.</p>
        {:else if !starters.length}
          <p class="text-sm text-ink-2">None of your {plural(s.adds.pickups, "pickup")} has started a game for you: 0 points counted. <a class="font-semibold text-accent underline" href={`/waivers${q}`}>Check the wire for a starter</a>.</p>
        {:else}
          <p class="text-sm text-ink-2">
            {s.adds.pickups_started} of your {plural(s.adds.pickups, "pickup")} started: {plural(s.adds.pickup_starts ?? 0, "start")}, {n1(s.adds.pickup_starter_points)} points that counted for you.
          </p>
          <ul class="mt-1 space-y-0.5 text-sm">
            {#each starters.slice(0, 6) as p (p.sleeper_player_id)}
              <li class="flex justify-between gap-2" data-testid="story-pickup">
                <span class="min-w-0 truncate"><span class="font-bold" style="color:{positionColor(p.position)}">{p.position}</span> {p.player_name} <span class="text-ink-3">(added week {p.week})</span></span>
                <span class="tabnum shrink-0 text-ink-2">{plural(p.starts_after ?? 0, "start")} · {n1(p.starter_points_after)}</span>
              </li>
            {/each}
          </ul>
          <p class="mt-1 text-xs text-ink-3" data-testid="story-replacement">Over the player each one displaced: not available. The matchups say who started, not who would have started instead.</p>
        {/if}
      </div>
    {/if}

    <div class="min-w-0" data-testid="story-used">
      <h4 class="ll-label mb-1">Where your points came from</h4>
      {#if used}
        <div class="flex h-[22px] overflow-hidden rounded-sm bg-sunken" role="img" aria-label={POS.map((p) => `${p} ${n1(used[p], 0)}`).join(", ")}>
          {#each POS as p (p)}
            {@const v = used[p] ?? 0}
            {#if v > 0}<span class="flex items-center justify-center text-[11px] leading-none font-bold text-white" style="width:{(v / Math.max(1, used.total ?? 0)) * 100}%;background:{positionColor(p)};text-shadow:0 0 2px rgba(0,0,0,.45)" aria-hidden="true">{v / Math.max(1, used.total ?? 0) >= 0.1 ? p : ""}</span>{/if}
          {/each}
        </div>
        <p class="mt-1 text-sm text-ink-2">
          {POS.filter((p) => (used[p] ?? 0) > 0).map((p) => `${p} ${n1(used[p], 0)}`).join(" · ")}{used.basis === "starters" ? " — your starters' points, the same total as your points for." : " — every rostered player (who started is not known)."}
        </p>
        {#if s.mvp}
          <p class="mt-1 text-sm text-ink-2" data-testid="story-mvp">
            Your MVP: {s.mvp.player_name}{s.mvp.share != null ? `, ${n1(s.mvp.starter_points)} points in ${plural(s.mvp.starts ?? 0, "start")}: ${pct(s.mvp.share, 1)} of your points for` : `, ${n1(s.mvp.rostered_points)} points while on your roster`}.
          </p>
        {/if}
      {:else}
        <p class="text-sm text-ink-2">Not known: Sleeper did not record player points for these weeks.</p>
      {/if}
    </div>

    {#if dynasty}
      <div class="min-w-0" data-testid="story-picks">
        <h4 class="ll-label mb-1">Picks that moved in your trades</h4>
        {#if s.trades.involved === 0}
          <p class="text-sm text-ink-2">You made no trade this season. <a class="font-semibold text-accent underline" href={`/trades${q}`}>Look for a partner</a>.</p>
        {:else if !s.trades.picks_acquired.length && !s.trades.picks_sent.length}
          <p class="text-sm text-ink-2">No pick moved in your {plural(s.trades.involved, "trade")}: players only.</p>
        {:else}
          <ul class="space-y-1 text-sm text-ink-2">
            {#each s.trades.picks_acquired as p, i (`in-${i}`)}
              <li data-testid="story-pick-in"><span class="font-semibold text-good">In</span> {pickWord(p)} <span class="text-ink-3">· week {p.week} · {p.status === "unspent" ? `unspent, ${pickPrice(p)}` : "exercised: what it became is not linked yet"}</span></li>
            {/each}
            {#each s.trades.picks_sent as p, i (`out-${i}`)}
              <li data-testid="story-pick-out"><span class="font-semibold text-bad">Out</span> {pickWord(p)} <span class="text-ink-3">· week {p.week} · to {p.to_team_name}</span></li>
            {/each}
          </ul>
        {/if}
      </div>
    {/if}
  </div>
</section>
