<script lang="ts">
  // ---- DY-2 (Iteration 39): the season recap, built on demand from Sleeper (GET /api/recap: api/league_lab_api/recap.py;
  // the rules in src/league_lab/recap.py; docs/DYNASTY.md § 5). The standings first, then the season's chaos, the
  // waiver wire, the positional war, the MVPs, the rookie drafts graded in hindsight (the best drafted rookies and the
  // managers who draft them), the trade market, the hall of shame and the franchise history. Every section says what
  // it is built on; a thing Sleeper did not carry (who started, a player's points) is said, never shown as 0.
  import { recapPath, type Recap, type RecapGame, type RecapPick, type RecapPosition } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const r = new Remote<Recap>();
  $effect(() => r.load(recapPath(league, team), onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);

  const POS: RecapPosition[] = ["QB", "RB", "WR", "TE", "K", "DEF"];
  const n1 = (v: number | null | undefined, digits = 1) => (v == null ? "—" : v.toFixed(digits));
  const signed = (v: number | null | undefined, digits = 1) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`);
  const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)}%`);
  const rec = (w: number, l: number, t: number) => `${w}–${l}${t ? `–${t}` : ""}`;
  const isYou = (rid: number | null | undefined) => team != null && rid === team;
  const game = (g: RecapGame | null | undefined) => (g ? `${g.team_name} ${n1(g.points, 2)} · ${g.opponent_team_name} ${n1(g.opponent_points, 2)} (week ${g.week})` : "—");
  const weeksWord = $derived(d?.weeks_scored?.length ? `${d.weeks_scored.length} week${d.weeks_scored.length === 1 ? "" : "s"} scored` : "");
  const stage = $derived(d?.regular_season_done ? "the regular season is done" : "the regular season is still going: this is the story so far");
  const standings = $derived(d?.standings?.rows ?? []);
  const posRows = $derived(d?.positions?.rows ?? []);
  const posMax = $derived(Math.max(1, ...posRows.map((x) => x.total ?? 0)));
  const franchises = $derived(d?.rookie_drafts?.franchises ?? []);
  const byValue = $derived(d?.rookie_drafts?.lens === "value");
  const managersWord = (ms: { name: string; seasons: number[] }[]) => (ms.length > 1 ? ms.map((m) => `${m.name} ${m.seasons.length > 1 ? `${m.seasons[0]}–${m.seasons[m.seasons.length - 1]}` : m.seasons[0]}`).join(", ") : "");
  const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th")}`;
  const valueWord = (v: number | null | undefined) => (v == null ? "no market value" : `value ${Math.round(v).toLocaleString()}`);
  const gradedDrafts = $derived((d?.rookie_drafts?.drafts ?? []).filter((x) => x.available));
  const ungraded = $derived((d?.rookie_drafts?.drafts ?? []).filter((x) => !x.available));
  const pickWords = (p: RecapPick) => `${p.player_name} (${p.position}, ${p.season} pick ${p.pick_no}, ${signed(p.slots, 0)})`;
  const gradeColor = (g: string) => ({ A: "var(--ll-good)", B: "var(--ll-accent)", C: "var(--ll-ink-3)", D: "var(--ll-bad)", F: "var(--ll-bad)" })[g] ?? "var(--ll-ink-3)";
</script>

<main class="space-y-4" data-testid="recap">
  <ScreenHead eyebrow="Research · Recap" title={d?.league_name ? `${d.league_name}: the ${d.season ?? ""} season recap` : "Season recap"} testid="recap-head">
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="recap-answer"
          >{weeksWord}, {stage}. {d.standings?.available && standings.length ? `${standings[0].team_name} leads at ${rec(standings[0].wins, standings[0].losses, standings[0].ties)} with ${n1(standings[0].points_for, 0)} points.` : ""}
          {d.you?.team_name ? `You are ${d.you.team_name}.` : ""} Built from Sleeper the moment you opened it.</span
        >
      {:else if d && !d.available}
        <span data-testid="recap-answer">{d.words}</span>
      {:else}
        The season's story from the league's own scores and moves on Sleeper: the standings, the chaos, the waiver wire, the drafts in hindsight, the trades and the history.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(recapPath(league, team), onauth)} />
  {:else if d && !d.available}
    <Card testid="recap-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      {#if d.reason === "no_weeks"}<p class="mt-1 text-sm text-ink-3">Come back after the first scored week: the recap is read from Sleeper when you open it.</p>{/if}
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="recap-tiles">
      <StatTile label="Weeks scored" value={d.weeks_scored?.length ?? 0} caption={d.playoff_week_start ? `playoffs from week ${d.playoff_week_start}` : null} testid="tile-weeks" />
      <StatTile label="Teams" value={d.teams} caption={d.history?.n_seasons ? `${d.history.n_seasons} season${d.history.n_seasons === 1 ? "" : "s"} of history` : null} testid="tile-teams" />
      <StatTile label="Adds" value={d.waivers?.moves ?? 0} caption="waiver claims and free agents" testid="tile-moves" />
      <StatTile label="Trades" value={d.trades?.n ?? 0} caption={d.rookie_drafts?.n_graded ? `${d.rookie_drafts.n_graded} rookie draft${d.rookie_drafts.n_graded === 1 ? "" : "s"} graded` : "this season"} testid="tile-trades" />
    </div>

    {#if d.superlatives?.length}
      <Card title="League superlatives" testid="recap-superlatives">
        <ul class="grid gap-2 sm:grid-cols-2 wide:grid-cols-3">
          {#each d.superlatives as s (s.title)}
            <li class="rounded-md bg-sunken px-3 py-2" data-testid="superlative" data-you={isYou(s.roster_id) || undefined}>
              <div class="ll-label">{s.title}</div>
              <div class="text-sm font-semibold {isYou(s.roster_id) ? 'text-accent' : 'text-ink'}">{s.team_name}{isYou(s.roster_id) ? " (you)" : ""}</div>
              <div class="text-xs text-ink-2">{s.why}</div>
            </li>
          {/each}
        </ul>
      </Card>
    {/if}

    <div class="space-y-4 wide:grid wide:grid-cols-[1.2fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
      <div class="space-y-4">
        <!-- the standings -->
        <Card title="Standings" testid="recap-standings">
          {#if d.standings?.available}
            <p class="mb-2 text-sm text-ink-3">{d.standings.words} All-play is each week's score against every other team's; luck is wins above what the points deserved.</p>
            <div class="overflow-x-auto">
              <table class="w-full text-sm tabnum">
                <thead class="ll-label text-left"><tr><th class="py-1 pr-2">#</th><th class="py-1 pr-2">Team</th><th class="py-1 pr-2 text-right">W–L</th><th class="py-1 pr-2 text-right">PF</th><th class="hidden py-1 pr-2 text-right sm:table-cell">PA</th><th class="py-1 pr-2 text-right">All-play</th><th class="py-1 text-right">Luck</th></tr></thead>
                <tbody class="divide-y divide-line">
                  {#each standings as s (s.roster_id)}
                    <tr data-testid="standing-row" data-you={isYou(s.roster_id) || undefined} class={isYou(s.roster_id) ? "font-semibold text-accent" : ""}>
                      <td class="py-1 pr-2">{s.standing}</td>
                      <td class="max-w-[9rem] truncate py-1 pr-2" title={s.manager_name ?? ""}>{s.team_name}</td>
                      <td class="py-1 pr-2 text-right">{rec(s.wins, s.losses, s.ties)}</td>
                      <td class="py-1 pr-2 text-right">{n1(s.points_for, 0)}</td>
                      <td class="hidden py-1 pr-2 text-right sm:table-cell">{n1(s.points_against, 0)}</td>
                      <td class="py-1 pr-2 text-right">{s.all_play_wins}–{s.all_play_losses}</td>
                      <td class="py-1 text-right {(s.luck_wins ?? 0) > 0.5 ? 'text-good' : (s.luck_wins ?? 0) < -0.5 ? 'text-bad' : ''}">{signed(s.luck_wins)}</td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {:else}
            <p class="text-sm text-ink-2">{d.standings?.words}</p>
          {/if}
        </Card>

        <!-- the chaos -->
        <Card title="Scoring and matchup chaos" testid="recap-chaos">
          {#if d.chaos?.available}
            <dl class="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-2">
              <div><dt class="ll-label">Week of the season</dt><dd class="text-ink-2">{game(d.chaos.highest_week)}</dd></div>
              <div><dt class="ll-label">The floor</dt><dd class="text-ink-2">{game(d.chaos.lowest_week)}</dd></div>
              <div><dt class="ll-label">Closest game</dt><dd class="text-ink-2">{d.chaos.closest_game ? `${game(d.chaos.closest_game)}, by ${n1(d.chaos.closest_game.margin, 2)}` : "no decided game yet"}</dd></div>
              <div><dt class="ll-label">Biggest blowout</dt><dd class="text-ink-2">{d.chaos.biggest_blowout ? `${game(d.chaos.biggest_blowout)}, by ${n1(d.chaos.biggest_blowout.margin, 2)}` : "—"}</dd></div>
              <div><dt class="ll-label">Luckiest</dt><dd class="text-ink-2">{d.chaos.luckiest ? `${d.chaos.luckiest.team_name}, ${signed(d.chaos.luckiest.luck_wins)} wins over the points` : "—"}</dd></div>
              <div><dt class="ll-label">Unluckiest</dt><dd class="text-ink-2">{d.chaos.unluckiest ? `${d.chaos.unluckiest.team_name}, ${signed(d.chaos.unluckiest.luck_wins)} wins against the points` : "—"}</dd></div>
              <div><dt class="ll-label">Steadiest</dt><dd class="text-ink-2">{d.chaos.steadiest ? `${d.chaos.steadiest.team_name} (±${n1(d.chaos.steadiest.stddev_points)} per week)` : "needs two weeks"}</dd></div>
              <div><dt class="ll-label">Wildest</dt><dd class="text-ink-2">{d.chaos.wildest ? `${d.chaos.wildest.team_name} (±${n1(d.chaos.wildest.stddev_points)} per week)` : "needs two weeks"}</dd></div>
            </dl>
          {:else}
            <p class="text-sm text-ink-2">No scored week yet.</p>
          {/if}
        </Card>

        <!-- the positional war -->
        <Card title="Positional war" testid="recap-positions">
          {#if d.positions?.available}
            <p class="mb-3 text-sm text-ink-3">Points by position, regular season, from {d.positions.basis_words}.</p>
            <div class="space-y-2">
              {#each posRows as x (x.roster_id)}
                <div class="grid grid-cols-[6.5rem_1fr] items-center gap-2 sm:grid-cols-[8.5rem_1fr]" data-testid="pos-row" data-you={isYou(x.roster_id) || undefined}>
                  <span class="truncate text-sm {isYou(x.roster_id) ? 'font-bold text-accent' : 'text-ink-2'}" title={x.team_name}>{x.team_name}</span>
                  <div class="flex h-[22px] overflow-hidden rounded-sm bg-sunken" role="img" aria-label="{x.team_name}: {POS.map((p) => `${p} ${n1(x[p], 0)}`).join(', ')}">
                    {#each POS as p (p)}
                      {@const v = x[p] ?? 0}
                      {#if v > 0}
                        <span class="flex items-center justify-center text-[11px] leading-none font-bold text-white" style="width:{(v / posMax) * 100}%;background:{positionColor(p)};text-shadow:0 0 2px rgba(0,0,0,.45)" title="{p}: {n1(v, 0)}" aria-hidden="true">{v / posMax >= 0.11 ? Math.round(v) : ""}</span>
                      {/if}
                    {/each}
                  </div>
                </div>
              {/each}
            </div>
            <div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
              {#each POS as p (p)}
                {#if d.positions.leaders?.[p]}
                  <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-sm" style="background:{positionColor(p)}"></span>{p}: {d.positions.leaders[p]?.team_name} ({n1(d.positions.leaders[p]?.points, 0)})</span>
                {/if}
              {/each}
            </div>
          {:else}
            <p class="text-sm text-ink-2" data-testid="positions-unavailable">Not available: {d.positions?.basis_words ?? "no player points"}.</p>
          {/if}
        </Card>

        <!-- the rookie drafts in hindsight -->
        <Card title="Rookie drafts in hindsight" testid="recap-rookies">
          {#if d.rookie_drafts?.available}
            <p class="mb-3 text-sm text-ink-3" data-testid="rookies-lens">{d.rookie_drafts.words} Graded by {d.rookie_drafts.lens_words} {d.rookie_drafts.basis_words}.</p>
            <h3 class="ll-label mb-1">Which franchises draft best</h3>
            <p class="mb-2 text-xs text-ink-3">Every number is per pick, so trading picks away costs nothing here. The grade is by slots: how far above or below the slot held each pick landed. The haul per pick and the hit rate reward early picks, so they are ranked beside it, not blended in.</p>
            <div class="divide-y divide-line">
              {#each franchises as m (m.roster_id)}
                <div class="flex items-center gap-3 py-1.5 text-sm" data-testid="franchise-row" data-you={isYou(m.roster_id) || undefined}>
                  <span class="inline-grid h-7 w-7 shrink-0 place-items-center rounded-md text-sm font-black text-white" style="background:{gradeColor(m.grade)}">{m.grade}</span>
                  <div class="min-w-0 flex-1">
                    <div class="truncate font-semibold {isYou(m.roster_id) ? 'text-accent' : 'text-ink'}">{m.team_name ?? m.manager_name}{isYou(m.roster_id) ? " (you)" : ""}{managersWord(m.managers) ? ` · ${managersWord(m.managers)}` : ""}</div>
                    <div class="truncate text-xs text-ink-2">
                      {signed(m.avg_slots)} slots per pick{byValue ? ` by value (${signed(m.avg_points_slots)} by points)` : ""} · {m.picks} pick{m.picks === 1 ? "" : "s"}, average slot {n1(m.avg_pick, 0)}{m.best_pick ? ` · best: ${pickWords(m.best_pick)}` : ""}
                    </div>
                    <div class="truncate text-xs text-ink-2" data-testid="franchise-per-pick">
                      {#if byValue && m.value_per_pick != null}{Math.round(m.value_per_pick).toLocaleString()} of value per pick{m.rank_by_value_per_pick ? ` (${ordinal(m.rank_by_value_per_pick)})` : ""} · {/if}hit rate {pct(m.hit_rate)}{m.rank_by_hit_rate ? ` (${ordinal(m.rank_by_hit_rate)})` : ""}, {m.hits} of {m.picks}
                    </div>
                  </div>
                </div>
              {/each}
            </div>
            {#if d.rookie_drafts.best_rookies.length}
              <h3 class="ll-label mt-3 mb-1">Best rookies drafted</h3>
              <ol class="space-y-0.5 text-sm">
                {#each d.rookie_drafts.best_rookies.slice(0, 5) as p (`${p.season}-${p.sleeper_player_id}`)}
                  <li class="flex justify-between gap-2"><span class="truncate"><span style="color:{positionColor(p.position)}" class="font-bold">{p.position}</span> {p.player_name} <span class="text-ink-3">({p.season} pick {p.pick_no}, {p.franchise ?? p.team_name})</span></span><span class="tabnum shrink-0 text-ink-2">{byValue ? valueWord(p.dynasty_value) : n1(p.points_since)}</span></li>
                {/each}
              </ol>
            {/if}
            {#each gradedDrafts as dr (dr.draft_id)}
              <div class="mt-3 rounded-md bg-sunken px-3 py-2 text-sm" data-testid="draft-grade">
                <div class="font-semibold text-ink">{dr.season} rookie draft <span class="font-normal text-ink-3">({dr.picks} picks, graded on {byValue ? "value today" : dr.seasons_counted.length === 1 ? `${dr.seasons_counted[0]} points` : `${dr.seasons_counted[0]}–${dr.seasons_counted[dr.seasons_counted.length - 1]} points`})</span></div>
                {#if dr.steals?.length}<div class="text-ink-2"><span class="text-good">Steals:</span> {dr.steals.slice(0, 3).map((p) => `${p.player_name} (pick ${p.pick_no}, ${signed(p.slots, 0)}, ${p.franchise ?? p.team_name})`).join("; ")}.</div>{/if}
                {#if dr.busts?.some((p) => p.slots < 0)}<div class="text-ink-2"><span class="text-bad">Busts:</span> {dr.busts.filter((p) => p.slots < 0).slice(0, 3).map((p) => `${p.player_name} (pick ${p.pick_no}, ${signed(p.slots, 0)}, ${p.franchise ?? p.team_name})`).join("; ")}.</div>{/if}
              </div>
            {/each}
            {#if ungraded.length}<p class="mt-2 text-xs text-ink-3">Not graded: {ungraded.map((x) => `the ${x.season} draft (no player points)`).join("; ")}.</p>{/if}
            <p class="mt-2 text-xs text-ink-3">A traded pick is credited to whoever Sleeper says made it; the slot is the pick's actual number.</p>
          {:else}
            <p class="text-sm text-ink-2" data-testid="rookies-unavailable">{d.rookie_drafts?.words}</p>
            <p class="mt-1 text-xs text-ink-3">A rookie draft is graded by each pick's dynasty value today, with its points in this league since the draft beside it: the steals, the busts, and the franchises that find them.</p>
          {/if}
        </Card>
      </div>

      <div class="space-y-4">
        <!-- the MVPs -->
        <Card title="MVP power rankings" testid="recap-mvp">
          {#if d.mvp?.available}
            <p class="mb-2 text-sm text-ink-3">{d.mvp.words}</p>
            <ol class="space-y-1 text-sm">
              {#each d.mvp.top.slice(0, 10) as p, i (p.sleeper_player_id)}
                <li class="flex items-center gap-2" data-testid="mvp-row">
                  <span class="w-5 shrink-0 text-right text-xs text-ink-3">{i + 1}</span>
                  <span class="shrink-0 text-xs font-bold" style="color:{positionColor(p.position)}">{p.position}</span>
                  <span class="min-w-0 flex-1 truncate {isYou(p.roster_id) ? 'font-semibold text-accent' : 'text-ink'}">{p.player_name} <span class="text-ink-3">· {p.team_name}</span></span>
                  <span class="tabnum shrink-0 text-ink-2">{n1(p.points)}</span>
                </li>
              {/each}
            </ol>
            <h3 class="ll-label mt-3 mb-1">Each team's MVP</h3>
            <ul class="space-y-0.5 text-sm">
              {#each d.mvp.rows as x (x.roster_id)}
                <li class="flex justify-between gap-2 {isYou(x.roster_id) ? 'font-semibold text-accent' : 'text-ink-2'}"><span class="truncate">{x.team_name}: {x.player?.player_name ?? "—"}</span><span class="tabnum shrink-0">{x.player ? `${n1(x.player.points)} (${pct(x.player.share)})` : ""}</span></li>
              {/each}
            </ul>
          {:else}
            <p class="text-sm text-ink-2" data-testid="mvp-unavailable">Not available: {d.mvp?.basis_words ?? "no player points"}.</p>
          {/if}
        </Card>

        <!-- the waiver wire -->
        <Card title="Waiver wire arms race" testid="recap-waivers">
          <p class="mb-2 text-sm text-ink-3">{d.waivers?.words}</p>
          {#if d.waivers?.available}
            <div class="divide-y divide-line text-sm">
              {#each d.waivers.rows as w (w.roster_id)}
                <div class="flex items-center justify-between gap-2 py-1 {isYou(w.roster_id) ? 'font-semibold text-accent' : ''}" data-testid="waiver-row">
                  <span class="truncate">{w.team_name}</span>
                  <span class="tabnum shrink-0 text-ink-2">{w.claims} claim{w.claims === 1 ? "" : "s"} · {w.free_agent_adds} FA{w.faab_spent ? ` · ${w.faab_spent} FAAB` : ""}</span>
                </div>
              {/each}
            </div>
            {#if d.waivers.best_pickups?.length}
              <h3 class="ll-label mt-3 mb-1">Best pickups</h3>
              <ol class="space-y-0.5 text-sm">
                {#each d.waivers.best_pickups.slice(0, 5) as p (`${p.roster_id}-${p.sleeper_player_id}-${p.week}`)}
                  <li class="flex justify-between gap-2"><span class="truncate"><span class="font-bold" style="color:{positionColor(p.position)}">{p.position}</span> {p.player_name} <span class="text-ink-3">({p.team_name}, week {p.week}{p.bid ? `, ${p.bid} FAAB` : ""})</span></span><span class="tabnum shrink-0 text-ink-2">{n1(p.points_after)}</span></li>
                {/each}
              </ol>
            {/if}
          {/if}
        </Card>

        <!-- the trade market -->
        <Card title="Trade market" testid="recap-trades">
          <p class="mb-2 text-sm text-ink-3">{d.trades?.words}{d.trades?.available ? ` Judged by ${d.trades.basis_words}${d.values_source ? ` (DynastyProcess, ${d.values_source.flavour === "sf" ? "superflex" : "one quarterback"})` : ""}.` : ""}</p>
          {#if d.trades?.available}
            <div class="space-y-2">
              {#each d.trades.rows as t (t.transaction_id)}
                <div class="rounded-md bg-sunken px-3 py-2 text-sm" data-testid="trade-row">
                  <div class="ll-label">Week {t.week}{t.hindsight_winner_team_name ? ` · ${t.hindsight_winner_team_name} ahead by points since` : ""}</div>
                  {#each t.sides as s (s.roster_id)}
                    <div class="mt-1 {isYou(s.roster_id) ? 'text-accent' : 'text-ink-2'}">
                      <span class="font-semibold">{s.team_name}</span> got {[...s.players.map((p) => p.player_name), ...s.picks.map((p) => `${p.season} R${p.round ?? "?"}`)].join(", ") || "nothing"}
                      <span class="text-ink-3">· {s.points_since == null ? "points since: not known" : `${n1(s.points_since)} points since`}{s.dynasty_value != null ? ` · value ${Math.round(s.dynasty_value).toLocaleString()}` : ""}</span>
                    </div>
                  {/each}
                </div>
              {/each}
            </div>
          {/if}
        </Card>

        <!-- the hall of shame -->
        <Card title="Hall of shame" testid="recap-shame">
          {#if d.shame?.available}
            <dl class="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-2">
              <div><dt class="ll-label">Worst week</dt><dd class="text-ink-2">{game(d.shame.worst_week)}</dd></div>
              <div><dt class="ll-label">Heaviest loss</dt><dd class="text-ink-2">{d.shame.heaviest_loss ? `${game(d.shame.heaviest_loss)}, by ${n1(Math.abs(d.shame.heaviest_loss.margin), 2)}` : "—"}</dd></div>
              <div><dt class="ll-label">Robbed</dt><dd class="text-ink-2">{d.shame.robbed ? `${d.shame.robbed.team_name} lost with ${n1(d.shame.robbed.points, 2)} in week ${d.shame.robbed.week}` : "—"}</dd></div>
              <div><dt class="ll-label">Got away with it</dt><dd class="text-ink-2">{d.shame.luckiest_win ? `${d.shame.luckiest_win.team_name} won with ${n1(d.shame.luckiest_win.points, 2)} in week ${d.shame.luckiest_win.week}` : "—"}</dd></div>
            </dl>
            <h3 class="ll-label mt-3 mb-1">Points left on the bench</h3>
            {#if d.shame.bench?.available}
              <ul class="space-y-0.5 text-sm">
                {#each (d.shame.bench.rows ?? []).slice(0, 5) as b (b.roster_id)}
                  <li class="flex justify-between gap-2 {isYou(b.roster_id) ? 'font-semibold text-accent' : 'text-ink-2'}"><span class="truncate">{b.team_name}</span><span class="tabnum">{n1(b.left_on_bench)}</span></li>
                {/each}
              </ul>
            {:else}
              <p class="text-sm text-ink-2" data-testid="bench-unavailable">Not available: {d.shame.bench?.basis_words}.</p>
            {/if}
          {:else}
            <p class="text-sm text-ink-2">No scored week yet.</p>
          {/if}
        </Card>

        <!-- the franchise history -->
        <Card title="Franchise history" testid="recap-history">
          {#if d.history?.available}
            <p class="mb-2 text-sm text-ink-3">{d.history.words} From {d.history.basis_words}.</p>
            <table class="w-full text-sm tabnum">
              <thead class="ll-label text-left"><tr><th class="py-1 pr-2">Manager</th><th class="py-1 pr-2 text-right">Seasons</th><th class="py-1 pr-2 text-right">W–L</th><th class="py-1 pr-2 text-right">Win %</th><th class="py-1 text-right">Titles</th></tr></thead>
              <tbody class="divide-y divide-line">
                {#each d.history.all_time as a (a.roster_id)}
                  <tr data-testid="history-row" data-you={isYou(a.roster_id) || undefined} class={isYou(a.roster_id) ? "font-semibold text-accent" : ""}>
                    <td class="max-w-[11rem] py-1 pr-2" title={a.manager_name ?? ""}><div class="truncate">{a.team_name ?? a.manager_name}</div>{#if managersWord(a.managers)}<div class="truncate text-xs font-normal text-ink-3">{managersWord(a.managers)}</div>{/if}</td>
                    <td class="py-1 pr-2 text-right">{a.seasons}</td>
                    <td class="py-1 pr-2 text-right">{rec(a.wins, a.losses, a.ties)}</td>
                    <td class="py-1 pr-2 text-right">{a.win_pct == null ? "—" : (a.win_pct * 100).toFixed(0)}</td>
                    <td class="py-1 text-right">{a.titles}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
            <p class="mt-2 text-xs text-ink-3">
              Champions: {d.history.seasons.map((s) => `${s.season}: ${s.champion_known ? s.champion_team_name : "not known"}`).join(" · ")}. Sleeper names a season's champion only once the next season's league exists.
            </p>
          {:else}
            <p class="text-sm text-ink-2">No history.</p>
          {/if}
        </Card>

        <Card title="How this is built" testid="recap-method">
          <ul class="space-y-1.5 text-sm text-ink-2">
            <li><span class="font-semibold text-ink">On demand.</span> Everything here is read from Sleeper when you open the page and kept for an hour: the scored weeks, the season's moves, the league's earlier seasons and their drafts.</li>
            <li><span class="font-semibold text-ink">Regular season.</span> Standings, chaos and the positional war count the weeks before the playoffs; a bye is not a game. Player totals count the whole season.</li>
            <li><span class="font-semibold text-ink">Said, not guessed.</span> Sleeper does not always carry who started or what each player scored. Where it does not, the section says so instead of showing 0.</li>
            <li><span class="font-semibold text-ink">Hindsight.</span> A rookie pick is graded by its pick number against its place in its class by dynasty value today (DynastyProcess), with points in this league since the draft beside it. A trade's winner is the side whose players scored more for their new team afterwards; dynasty value is today's price, not the price on the day.</li>
            <li><span class="font-semibold text-ink">Franchises.</span> History and draft grades follow the roster, which Sleeper keeps across seasons, so a team that changed hands is one line with every manager named.</li>
          </ul>
        </Card>
      </div>
    </div>
  {/if}
</main>
