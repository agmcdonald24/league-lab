<script lang="ts">
  // ---- DY-2 (Iteration 39): the season recap, built on demand from Sleeper (GET /api/recap: api/league_lab_api/recap.py;
  // the rules in src/league_lab/recap.py; docs/DYNASTY.md § 5).
  //
  // The page is six full-width sections in reading order — Overview, Performance, Draft, Transactions, Awards,
  // History — each a real anchor (`#draft`) with the section links at the top on every width; inside a section the
  // related cards sit in a local grid. What a section shows follows the league's format: a redraft league gets its
  // draft in hindsight where a dynasty league gets its rookie-draft grades, and a thing that does not apply is left
  // out (the page reflows) rather than shown empty. The selected team's story leads; "My team" narrows the lists to
  // its rows; `?view=league` is the shareable league view with nothing personal on it.
  //
  // States, per card: does not apply → left out; a real zero → 0 and the next thing to do; unknown → what is not
  // known and why; loading → the space is held; failed → the card retries on its own. A late answer for another
  // league is never drawn (lib/remote keeps only the newest path's answer, and the league id is checked again here).
  import { tick } from "svelte";
  import { recapPath, type Recap, type RecapGame, type RecapPosition } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { lead, n1, pct, plural, rec, RECAP_SECTIONS, seasonsWord, signed, valuesWord, type RecapSectionId } from "../lib/recap";
  import { recapImageSections } from "../lib/recapImage";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Awards from "../components/recap/Awards.svelte";
  import DraftReturns from "../components/recap/DraftReturns.svelte";
  import ExportImage from "../components/recap/ExportImage.svelte";
  import RecapNav from "../components/recap/RecapNav.svelte";
  import RookieGrades from "../components/recap/RookieGrades.svelte";
  import TeamStory from "../components/recap/TeamStory.svelte";
  import TradeCard from "../components/recap/TradeCard.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const params = $derived(route.current.params);
  // the league view: the same report with the personal context removed — no team is sent to the API, nothing is marked
  const leagueView = $derived(params.get("view") === "league");
  const me = $derived(leagueView ? null : team);
  const r = new Remote<Recap>();
  $effect(() => r.load(recapPath(league, me), onauth));
  // only this league's answer is ever drawn
  const d = $derived(r.data && String(r.data.league_id) === String(league) ? r.data : null);
  const ready = $derived(d !== null && d.available);
  // "My team": the lists narrowed to the selected team's rows (the standings stay whole: a table needs its league)
  const mine = $derived(me != null && params.get("mine") === "1");
  const only = $derived(mine ? me : null);
  const isYou = (rid: number | null | undefined) => me != null && rid === me;
  const keep = <T extends { roster_id: number | null }>(rows: T[] | null | undefined) => (rows ?? []).filter((x) => only == null || x.roster_id === only);

  /** Rewrite the query in place and keep the section anchor (the router's own rewrite drops it). */
  function setQ(updates: Record<string, string | null>): void {
    const hash = location.hash;
    setParams(updates);
    if (hash) history.replaceState({ ...(history.state ?? {}) }, "", location.pathname + location.search + hash);
  }

  // ---- the sections: jump, the anchor in the URL, the one on screen
  let active = $state<RecapSectionId | null>(null);
  function jump(id: RecapSectionId, focus = true): void {
    const el = document.getElementById(id);
    if (!el) return;
    history.replaceState({ ...(history.state ?? {}) }, "", location.pathname + location.search + `#${id}`);
    el.scrollIntoView({ block: "start" });
    active = id;
    if (focus) document.getElementById(`h-${id}`)?.focus({ preventScroll: true });
  }
  let landed = false;
  $effect(() => {
    if (!ready) return;
    // a link straight to a section (`/recap?league=…#awards`): go there once the sections exist. A Back to this page
    // restores its scroll position instead (the router), which is the section the reader left.
    void tick().then(() => {
      const id = location.hash.slice(1) as RecapSectionId;
      const known = RECAP_SECTIONS.some((s) => s.id === id);
      const kept = typeof history.state?.scroll === "number" ? (history.state.scroll as number) : 0;
      if (!landed && kept > 0) {
        // the sections are on screen only now: put the reader back where this history entry was left
        window.scrollTo(0, kept);
        requestAnimationFrame(() => window.scrollTo(0, kept));
      } else if (!landed && known) jump(id, false);
      if (known && active === null) active = id;
      landed = true;
    });
    const seen = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) active = e.target.id as RecapSectionId;
      },
      { rootMargin: "-15% 0px -70% 0px" },
    );
    void tick().then(() => RECAP_SECTIONS.forEach((s) => document.getElementById(s.id) && seen.observe(document.getElementById(s.id)!)));
    return () => seen.disconnect();
  });

  // ---- the shareable league view
  const shareHref = $derived(`/recap?league=${encodeURIComponent(league)}&view=league`);
  let copied = $state(false);
  // long per-team lists open on their leaders and the selected team; the rest is one tap away
  let allMvp = $state(false);
  let allWaiverTeams = $state(false);
  let allHistory = $state(false);
  $effect(() => {
    void league; // another league opens on its previews again
    allMvp = allWaiverTeams = allHistory = false;
  });
  async function copyLink(): Promise<void> {
    try {
      await navigator.clipboard.writeText(location.origin + shareHref);
      copied = true;
      setTimeout(() => (copied = false), 2500);
    } catch {
      copied = false;
    }
  }

  const POS: RecapPosition[] = ["QB", "RB", "WR", "TE", "K", "DEF"];
  const game = (g: RecapGame | null | undefined) => (g ? `${g.team_name} ${n1(g.points, 2)} · ${g.opponent_team_name} ${n1(g.opponent_points, 2)} (week ${g.week})` : "—");
  const weeksWord = $derived(d?.weeks_scored?.length ? plural(d.weeks_scored.length, "week") + " scored" : "");
  const stage = $derived(d?.regular_season_done ? "the regular season is done" : "the regular season is still going: this is the story so far");
  const dynasty = $derived(d?.league_type === "dynasty");
  const standings = $derived(d?.standings?.rows ?? []);
  const sp = $derived(d?.starter_points);
  const posRows = $derived(keep(sp?.rows));
  const posMax = $derived(Math.max(1, ...(sp?.rows ?? []).map((x) => x.total ?? 0)));
  const byStarters = $derived(sp?.basis === "starters");
  const mvpRows = $derived(keep(d?.mvp?.rows));
  const managersWord = (ms: { name: string; seasons: number[] }[]) => (ms.length > 1 ? ms.map((m) => `${m.name} ${seasonsWord(m.seasons)}`).join(", ") : "");
  // transactions: three in view, the rest behind "View all N" (in the URL, so Back and a shared link keep it)
  const PREVIEW = 3;
  const trades = $derived((d?.trades?.rows ?? []).filter((t) => only == null || t.sides.some((s) => s.roster_id === only)));
  const allTrades = $derived(params.get("trades") === "all");
  const pickups = $derived(keep(d?.waivers?.pickups));
  const allAdds = $derived(params.get("adds") === "all");
  const wBasis = $derived(d?.waivers?.pickups_basis ?? "none");
  const awards = $derived(keep(d?.superlatives));
  const showRookies = $derived(d?.rookie_drafts?.applies !== false);
  const showDraftReturns = $derived(d?.draft_returns?.applies !== false);
  const benchRows = $derived(keep(d?.shame?.bench?.rows));
  const historyRows = $derived(keep(d?.history?.all_time));
  // each section's standalone image, drawn from the league's rows (never from "you", the story or the My team filter)
  const images = $derived(d?.available ? recapImageSections(d) : null);
</script>

<main class="space-y-4" data-testid="recap" data-league={d?.league_id ?? ""} data-format={d?.league_type ?? ""} data-view={leagueView ? "league" : "mine"}>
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
        The season's story from the league's own scores and moves on Sleeper.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <div class="min-h-[40vh]"><ErrorCard failure={r.failure} onretry={() => r.retry()} /></div>
  {:else if d && !d.available}
    <Card testid="recap-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      {#if d.reason === "no_weeks"}<p class="mt-1 text-sm text-ink-3">Come back after the first scored week: the recap is read from Sleeper when you open it.</p>{/if}
    </Card>
  {:else if !ready}
    <div class="min-h-[70vh] space-y-3" aria-label="Loading" aria-busy="true" data-testid="loading"><div class="ll-skel h-10"></div><div class="ll-skel h-28"></div><div class="ll-skel h-64"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <RecapNav {active} onjump={jump} />

    <div class="flex flex-wrap items-center gap-2 text-sm" data-testid="recap-tools">
      {#if leagueView}
        <span class="rounded-full bg-sunken px-3 py-1.5 font-semibold text-ink-2" data-testid="recap-league-view">League view: nothing personal on this page</span>
        <button type="button" class="inline-flex min-h-9 items-center rounded-full border border-line-strong px-3.5 font-semibold text-ink-2 hover:border-accent hover:text-ink" onclick={copyLink} data-testid="recap-copy">{copied ? "Link copied" : "Copy link"}</button>
        <button type="button" class="inline-flex min-h-9 items-center rounded-full border border-line-strong px-3.5 font-semibold text-ink-2 hover:border-accent hover:text-ink" onclick={() => setQ({ view: null })} data-testid="recap-my-view">Back to my view</button>
      {:else}
        {#if me != null}
          <button
            type="button"
            class="inline-flex min-h-9 items-center rounded-full border px-3.5 font-semibold {mine ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong bg-page text-ink-2 hover:border-accent hover:text-ink'}"
            aria-pressed={mine}
            onclick={() => setQ({ mine: mine ? null : "1" })}
            data-testid="recap-mine">My team</button
          >
        {:else}
          <span class="text-ink-3" data-testid="recap-no-team">Pick your team above to see its story and filter to it.</span>
        {/if}
        <button type="button" class="inline-flex min-h-9 items-center rounded-full border border-line-strong px-3.5 font-semibold text-ink-2 hover:border-accent hover:text-ink" onclick={() => setQ({ view: "league", mine: null })} data-testid="recap-share">League view to share</button>
        {#if mine}<span class="text-xs text-ink-3" data-testid="recap-mine-words">Showing {d.you?.team_name ?? "your team"}'s rows in each list; the standings stay whole.</span>{/if}
      {/if}
    </div>

    <!-- ================================================================== Overview -->
    <section id="overview" class="scroll-mt-14 space-y-3" aria-labelledby="h-overview" data-testid="section-overview">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="h-overview" tabindex="-1" class="ll-display text-xl text-ink outline-none">Overview</h2>
        {#if images}<ExportImage section={images.overview} season={d.season} />{/if}
      </div>
      {#if d.story && !leagueView}<TeamStory s={d.story} {league} />{/if}
      <div class="grid grid-cols-4 gap-2 max-sm:[&_.leading-snug]:hidden" data-testid="recap-tiles">
        <StatTile label="Weeks scored" value={d.weeks_scored?.length ?? 0} caption={d.playoff_week_start ? `playoffs from week ${d.playoff_week_start}` : null} testid="tile-weeks" />
        <StatTile label="Teams" value={d.teams} caption={d.history?.n_seasons ? `${plural(d.history.n_seasons, "season")} of history` : null} testid="tile-teams" />
        <StatTile label="Adds" value={d.waivers?.moves ?? 0} caption="waiver claims and free agents" testid="tile-moves" />
        <StatTile label="Trades" value={d.trades?.n ?? 0} caption={d.trades?.n_open ? `${d.trades.n_open} still open` : "this season"} testid="tile-trades" />
      </div>
      <Card title="Standings" testid="recap-standings" class="min-w-0">
        {#if d.standings?.available}
          <p class="mb-2 text-sm text-ink-3">{d.standings.words} All-play: each score against every team, every week. Luck: wins above what the points deserved.</p>
          <div class="overflow-x-auto">
            <table class="w-full text-sm tabnum">
              <thead class="ll-label text-left"><tr><th class="py-1 pr-2">#</th><th class="py-1 pr-2">Team</th><th class="py-1 pr-2 text-right">W–L</th><th class="py-1 pr-2 text-right">PF</th><th class="hidden py-1 pr-2 text-right sm:table-cell">PA</th><th class="py-1 pr-2 text-right">All-play</th><th class="py-1 text-right">Luck</th></tr></thead>
              <tbody class="divide-y divide-line">
                {#each standings as s (s.roster_id)}
                  <tr data-testid="standing-row" data-you={isYou(s.roster_id) || undefined} class={isYou(s.roster_id) ? "font-semibold text-accent" : ""}>
                    <td class="py-1 pr-2">{s.standing}</td>
                    <td class="max-w-[9rem] truncate py-1 pr-2 sm:max-w-none" title={leagueView ? "" : (s.manager_name ?? "")}>{s.team_name}</td>
                    <td class="py-1 pr-2 text-right whitespace-nowrap">{rec(s.wins, s.losses, s.ties)}</td>
                    <td class="py-1 pr-2 text-right">{n1(s.points_for, 0)}</td>
                    <td class="hidden py-1 pr-2 text-right sm:table-cell">{n1(s.points_against, 0)}</td>
                    <td class="py-1 pr-2 text-right whitespace-nowrap">{s.all_play_wins}–{s.all_play_losses}</td>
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
    </section>

    <!-- ================================================================== Performance -->
    <section id="performance" class="scroll-mt-14 space-y-3" aria-labelledby="h-performance" data-testid="section-performance">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="h-performance" tabindex="-1" class="ll-display text-xl text-ink outline-none">Performance</h2>
        {#if images}<ExportImage section={images.performance} season={d.season} />{/if}
      </div>
      <Card title={byStarters || !sp?.available ? "Starter points by position" : "Points by position, every rostered player"} testid="recap-starter-points">
        {#if sp?.available}
          <p class="mb-3 text-sm text-ink-3" data-testid="starter-points-basis">
            {byStarters ? "Fantasy points scored by each team's starters, regular season. Each bar adds up to the team's points for." : "Fantasy points, regular season. Sleeper did not record who started, so every rostered player counts and a bar is more than the team's points for."}
          </p>
          <div class="grid gap-x-6 gap-y-2 wide:grid-cols-2">
            {#each posRows as x (x.roster_id)}
              <div class="grid grid-cols-[6.5rem_1fr_3rem] items-center gap-2 sm:grid-cols-[9.5rem_1fr_3.5rem]" data-testid="pos-row" data-you={isYou(x.roster_id) || undefined}>
                <span class="truncate text-sm {isYou(x.roster_id) ? 'font-bold text-accent' : 'text-ink-2'}" title={x.team_name}>{x.team_name}</span>
                <div class="flex h-[22px] overflow-hidden rounded-sm bg-sunken" role="img" aria-label="{x.team_name}: {POS.map((p) => `${p} ${n1(x[p], 0)}`).join(', ')} points">
                  {#each POS as p (p)}
                    {@const v = x[p] ?? 0}
                    {#if v > 0}
                      <span class="flex items-center justify-center text-[11px] leading-none font-bold text-white" style="width:{(v / posMax) * 100}%;background:{positionColor(p)};text-shadow:0 0 2px rgba(0,0,0,.45)" title="{p}: {n1(v, 0)} points" aria-hidden="true">{v / posMax >= 0.11 ? Math.round(v) : ""}</span>
                    {/if}
                  {/each}
                </div>
                <span class="tabnum text-right text-sm text-ink-2" data-testid="pos-total">{n1(x.total, 0)}</span>
              </div>
            {/each}
          </div>
          <div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
            {#each POS as p (p)}
              {#if sp.leaders?.[p]}
                <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-sm" style="background:{positionColor(p)}"></span>{p}: {sp.leaders[p]?.team_name} ({n1(sp.leaders[p]?.points, 0)})</span>
              {/if}
            {/each}
          </div>
        {:else}
          <p class="text-sm text-ink-2" data-testid="starter-points-unavailable">Not known: Sleeper did not record player points for these weeks.</p>
        {/if}
      </Card>

      <div class="grid gap-3 wide:grid-cols-2 wide:items-start">
        <Card title="Most valuable players" testid="recap-mvp" class="min-w-0">
          {#if d.mvp?.available}
            <h3 class="ll-label mb-1">Each team's MVP</h3>
            <p class="mb-2 text-xs text-ink-3" data-testid="mvp-basis">
              {d.mvp.basis === "starters"
                ? "Points he scored in that team's starting lineup, and that as a share of the team's points for over the same weeks. Bench points did not count and are left out."
                : "Points while on that roster, bench included. Sleeper did not record who started, so a share of the team's points for cannot be said."}
            </p>
            <ul class="space-y-1 text-sm">
              {#each lead(mvpRows, 3, me, allMvp) as x (x.roster_id)}
                <li class="flex flex-wrap justify-between gap-x-2 {isYou(x.roster_id) ? 'font-semibold text-accent' : 'text-ink-2'}" data-testid="team-mvp-row" data-you={isYou(x.roster_id) || undefined}>
                  <span class="min-w-0 max-w-full">
                    <span class="block truncate">{x.team_name}: {x.player?.player_name ?? "—"}</span>
                    {#if x.player && x.player.starts != null}<span class="block truncate text-xs font-normal text-ink-3">{plural(x.player.starts, "start")}{(x.player.bench_points ?? 0) > 0 ? `, ${n1(x.player.bench_points)} more on the bench` : ""}{x.player.other_rosters ? `, ${n1(x.player.league_points)} across the league` : ""}</span>{/if}
                  </span>
                  <span class="tabnum ml-auto shrink-0 text-right" data-testid="team-mvp-number">
                    {#if x.player?.share != null}{n1(x.player.starter_points)} <span class="text-ink-3">of {n1(x.player.team_points_for, 0)}</span> · {pct(x.player.share, 1)}{:else if x.player}{n1(x.player.rostered_points)} <span class="text-xs text-ink-3">share not known</span>{/if}
                  </span>
                </li>
              {/each}
            </ul>
            {#if mvpRows.length > 4}<button type="button" class="inline-flex min-h-9 items-center text-sm font-semibold text-accent underline" aria-expanded={allMvp} onclick={() => (allMvp = !allMvp)} data-testid="mvp-all">{allMvp ? "Show fewer" : `View all ${mvpRows.length} teams`}</button>{/if}
            {#if only == null}
              <h3 class="ll-label mt-3 mb-1">Top scorers in this league</h3>
              <p class="mb-1 text-xs text-ink-3" data-testid="mvp-top-basis">Points while on any roster here, in this league's scoring: not the player's season total. A traded player is split by team.</p>
              <ol class="space-y-1 text-sm">
                {#each d.mvp.top.slice(0, 3) as p, i (p.sleeper_player_id)}
                  <li class="flex items-center gap-2" data-testid="mvp-row">
                    <span class="w-5 shrink-0 text-right text-xs text-ink-3">{i + 1}</span>
                    <span class="shrink-0 text-xs font-bold" style="color:{positionColor(p.position)}">{p.position}</span>
                    <span class="min-w-0 flex-1 truncate {isYou(p.roster_id) ? 'font-semibold text-accent' : 'text-ink'}">{p.player_name} <span class="text-ink-3">· {p.by_roster.length > 1 ? p.by_roster.map((b) => `${b.team_name} ${n1(b.rostered_points, 0)}`).join(", ") : p.team_name}</span></span>
                    <span class="tabnum shrink-0 text-ink-2">{n1(p.league_points)}</span>
                  </li>
                {/each}
              </ol>
            {/if}
          {:else}
            <p class="text-sm text-ink-2" data-testid="mvp-unavailable">Not known: Sleeper did not record player points for these weeks.</p>
          {/if}
        </Card>

        <div class="min-w-0 space-y-3">
          <Card title="Scoring and matchups" testid="recap-chaos">
            {#if d.chaos?.available}
              <dl class="ll-recap-facts grid gap-x-4 gap-y-1.5 text-sm sm:grid-cols-2">
                <div><dt class="ll-label">Week of the season</dt><dd class="text-ink-2">{game(d.chaos.highest_week)}</dd></div>
                <div><dt class="ll-label">The floor</dt><dd class="text-ink-2">{game(d.chaos.lowest_week)}</dd></div>
                <div><dt class="ll-label">Closest game</dt><dd class="text-ink-2">{d.chaos.closest_game ? `${game(d.chaos.closest_game)}, by ${n1(d.chaos.closest_game.margin, 2)}` : "no decided game yet"}</dd></div>
                <div><dt class="ll-label">Biggest blowout</dt><dd class="text-ink-2">{d.chaos.biggest_blowout ? `${game(d.chaos.biggest_blowout)}, by ${n1(d.chaos.biggest_blowout.margin, 2)}` : "no decided game yet"}</dd></div>
                <div><dt class="ll-label">Steadiest</dt><dd class="text-ink-2">{d.chaos.steadiest ? `${d.chaos.steadiest.team_name} (±${n1(d.chaos.steadiest.stddev_points)} a week)` : "needs two weeks"}</dd></div>
                <div><dt class="ll-label">Wildest</dt><dd class="text-ink-2">{d.chaos.wildest ? `${d.chaos.wildest.team_name} (±${n1(d.chaos.wildest.stddev_points)} a week)` : "needs two weeks"}</dd></div>
                {#if d.shame?.available}
                  {#if !(d.shame.heaviest_loss && d.chaos.biggest_blowout && d.shame.heaviest_loss.week === d.chaos.biggest_blowout.week && Math.abs(d.shame.heaviest_loss.margin) === Math.abs(d.chaos.biggest_blowout.margin))}<div><dt class="ll-label">Heaviest loss</dt><dd class="text-ink-2">{d.shame.heaviest_loss ? `${game(d.shame.heaviest_loss)}, by ${n1(Math.abs(d.shame.heaviest_loss.margin), 2)}` : "no loss yet"}</dd></div>{/if}
                  <div><dt class="ll-label">Got away with it</dt><dd class="text-ink-2">{d.shame.luckiest_win ? `${d.shame.luckiest_win.team_name} won with ${n1(d.shame.luckiest_win.points, 2)} in week ${d.shame.luckiest_win.week}` : "no win yet"}</dd></div>
                {/if}
              </dl>
            {:else}
              <p class="text-sm text-ink-2">No scored week yet.</p>
            {/if}
          </Card>
          <Card title="Points left on the bench" testid="recap-shame">
            {#if d.shame?.bench?.available}
              <p class="mb-1 text-xs text-ink-3">The best legal lineup from each week's points, against what was started.</p>
              {#if benchRows.length}
                <ul class="space-y-0.5 text-sm">
                  {#each lead(benchRows, 3, me, false) as b (b.roster_id)}
                    <li class="flex justify-between gap-2 {isYou(b.roster_id) ? 'font-semibold text-accent' : 'text-ink-2'}" data-testid="bench-row"><span class="truncate">{b.team_name}</span><span class="tabnum">{n1(b.left_on_bench)}</span></li>
                  {/each}
                </ul>
              {/if}
            {:else}
              <p class="text-sm text-ink-2" data-testid="bench-unavailable">Not known: Sleeper did not record who started.</p>
            {/if}
          </Card>
        </div>
      </div>
    </section>

    <!-- ================================================================== Draft -->
    <section id="draft" class="scroll-mt-14 space-y-3" aria-labelledby="h-draft" data-testid="section-draft">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="h-draft" tabindex="-1" class="ll-display text-xl text-ink outline-none">Draft</h2>
        {#if images}<ExportImage section={images.draft} season={d.season} />{/if}
      </div>
      {#if showDraftReturns && d.draft_returns}
        <Card title="This season's draft in hindsight" testid="recap-draft-returns">
          {#if d.draft_returns.available}
            <DraftReturns {league} dr={d.draft_returns} pickups={d.waivers?.pickups ?? []} pickupsBasis={wBasis} {isYou} {only} {me} />
          {:else}
            <p class="text-sm text-ink-2" data-testid="draft-returns-unavailable">Not known: {d.draft_returns.words}</p>
          {/if}
        </Card>
      {/if}
      {#if showRookies && d.rookie_drafts}
        <Card title="Rookie drafts in hindsight" testid="recap-rookies">
          {#if d.rookie_drafts.available}
            <RookieGrades rd={d.rookie_drafts} {isYou} {only} onparam={setQ} />
          {:else}
            <p class="text-sm text-ink-2" data-testid="rookies-unavailable">{d.rookie_drafts.words ?? "This league has no rookie draft on Sleeper to grade."}</p>
          {/if}
        </Card>
      {/if}
    </section>

    <!-- ================================================================== Transactions -->
    <section id="transactions" class="scroll-mt-14 space-y-3" aria-labelledby="h-transactions" data-testid="section-transactions">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="h-transactions" tabindex="-1" class="ll-display text-xl text-ink outline-none">Transactions</h2>
        {#if images}<ExportImage section={images.transactions} season={d.season} />{/if}
      </div>
      <Card title="Trades" testid="recap-trades">
        <p class="mb-2 text-sm text-ink-3" data-testid="trades-words">
          {d.trades?.words}
          {#if d.trades?.available}
            {dynasty || d.trades.priced
              ? `Each side is read apart: the points its new players counted for since, their market value today (${valuesWord(d.trades.values_as_of)}), its picks, and what is still unresolved. No winner is named while a deal is open.`
              : "Read on points only: the starts and the points each side's new players counted for since the deal. Dynasty prices do not apply to a redraft league."}
          {/if}
        </p>
        {#if d.trades?.available}
          {#if trades.length}
            <div class="space-y-2" data-testid="trade-list">
              {#each allTrades ? trades : trades.slice(0, PREVIEW) as t (t.transaction_id)}<TradeCard {t} {isYou} sourceWords={d.trades.picks?.source_words ?? ""} />{/each}
            </div>
            {#if trades.length > PREVIEW}
              <button type="button" class="mt-2 inline-flex min-h-11 items-center font-semibold text-accent underline" aria-expanded={allTrades} onclick={() => setQ({ trades: allTrades ? null : "all" })} data-testid="trades-all"
                >{allTrades ? "Show three" : `View all ${trades.length}`}</button
              >
            {/if}
          {:else}
            <p class="text-sm text-ink-2" data-testid="trades-none-mine">0 of the league's {plural(d.trades.n ?? 0, "trade")} involved you. <a class="font-semibold text-accent underline" href={`/trades?league=${encodeURIComponent(league)}${me != null ? `&team=${me}` : ""}`}>Look for a partner</a>.</p>
          {/if}
          {#if !dynasty && d.trades.replacement_impact}<p class="mt-2 text-xs text-ink-3" data-testid="trades-replacement">{d.trades.replacement_impact.words}</p>{/if}
          {#if d.trades.picks && d.trades.picks.n > 0}
            <p class="mt-2 text-xs text-ink-3" data-testid="trades-picks-words">
              Open a pick's chain for every owner and what it became; a pick and the player it became are never both counted.{d.trades.picks.partial.length ? ` ${plural(d.trades.picks.partial.length, "chain is", "chains are")} partial.` : ""}{d.trades.picks.traded_picks_read
                ? ""
                : " Sleeper's pick records were not read: an unspent pick's holder is as of the last trade read."}
            </p>
          {/if}
        {:else if d.trades}
          <p class="text-sm text-ink-2" data-testid="trades-zero">Next: <a class="font-semibold text-accent underline" href={`/trades?league=${encodeURIComponent(league)}${me != null ? `&team=${me}` : ""}`}>look for a trade partner</a>.</p>
        {/if}
      </Card>

      <Card title="Waivers and free agents" testid="recap-waivers">
        <p class="mb-2 text-sm text-ink-3" data-testid="waivers-words">{d.waivers?.words}</p>
        {#if d.waivers?.available}
          <div class="grid gap-4 wide:grid-cols-2 wide:items-start">
            <div class="min-w-0">
              <h3 class="ll-label mb-1">Activity and what it returned</h3>
              <div class="overflow-x-auto">
                <table class="w-full text-sm tabnum">
                  <thead class="ll-label text-left"><tr><th class="py-1 pr-2">Team</th><th class="py-1 pr-2 text-right">Adds</th><th class="hidden py-1 pr-2 text-right sm:table-cell">FAAB</th><th class="py-1 pr-2 text-right">Started</th><th class="py-1 text-right">Points counted</th></tr></thead>
                  <tbody class="divide-y divide-line">
                    {#each lead(keep(d.waivers.rows), 3, me, allWaiverTeams) as w (w.roster_id)}
                      <tr class={isYou(w.roster_id) ? "font-semibold text-accent" : ""} data-testid="waiver-row" data-you={isYou(w.roster_id) || undefined}>
                        <td class="max-w-[8rem] truncate py-1 pr-2 sm:max-w-[14rem]">{w.team_name}</td>
                        <td class="py-1 pr-2 text-right">{w.adds}</td>
                        <td class="hidden py-1 pr-2 text-right sm:table-cell">{w.faab_spent}</td>
                        <td class="py-1 pr-2 text-right">{w.pickups_started == null ? "not known" : `${w.pickups_started} of ${w.pickups}`}</td>
                        <td class="py-1 text-right">{w.pickup_starter_points == null ? "not known" : n1(w.pickup_starter_points)}</td>
                      </tr>
                    {/each}
                  </tbody>
                </table>
              </div>
              {#if keep(d.waivers.rows).length > 4}<button type="button" class="inline-flex min-h-9 items-center text-sm font-semibold text-accent underline" aria-expanded={allWaiverTeams} onclick={() => (allWaiverTeams = !allWaiverTeams)} data-testid="waiver-teams-all">{allWaiverTeams ? "Show fewer" : `View all ${keep(d.waivers.rows).length} teams`}</button>{/if}
              <p class="mt-1 text-xs text-ink-3">Started: pickups that made at least one start for the team that added them. Points counted: what they scored in its lineup.</p>
            </div>
            <div class="min-w-0">
              <h3 class="ll-label mb-1">{wBasis === "starters" ? "Pickups by points counted" : "Pickups by points while rostered"}</h3>
              {#if wBasis === "none"}
                <p class="text-sm text-ink-2" data-testid="pickups-unknown">Not known: Sleeper did not record player points for these weeks.</p>
              {:else if !pickups.length}
                <p class="text-sm text-ink-2" data-testid="pickups-zero">0 adds{only != null ? " by you" : ""} this season. <a class="font-semibold text-accent underline" href={`/waivers?league=${encodeURIComponent(league)}${me != null ? `&team=${me}` : ""}`}>See who is on the wire</a>.</p>
              {:else}
                {#if wBasis === "rostered"}<p class="mb-1 text-xs text-ink-3">Sleeper did not record who started: these are every point while on the roster, bench included.</p>{/if}
                <ol class="space-y-0.5 text-sm" data-testid="pickup-list">
                  {#each allAdds ? pickups : pickups.slice(0, PREVIEW) as p (`${p.roster_id}-${p.sleeper_player_id}`)}
                    <li class="flex justify-between gap-2 {isYou(p.roster_id) ? 'font-semibold text-accent' : ''}" data-testid="pickup-row">
                      <span class="min-w-0 truncate"><span class="font-bold" style="color:{positionColor(p.position)}">{p.position}</span> {p.player_name} <span class="font-normal text-ink-3">({p.team_name}, week {p.week}{p.bid ? `, ${p.bid} FAAB` : ""})</span></span>
                      <span class="tabnum shrink-0 text-ink-2">{wBasis === "starters" ? `${plural(p.starts_after ?? 0, "start")} · ${n1(p.starter_points_after)}` : n1(p.rostered_points_after)}</span>
                    </li>
                  {/each}
                </ol>
                {#if pickups.length > PREVIEW}
                  <button type="button" class="mt-1 inline-flex min-h-11 items-center font-semibold text-accent underline" aria-expanded={allAdds} onclick={() => setQ({ adds: allAdds ? null : "all" })} data-testid="adds-all"
                    >{allAdds ? "Show three" : `View all ${pickups.length}`}</button
                  >
                {/if}
              {/if}
            </div>
          </div>
        {:else if d.waivers}
          <p class="text-sm text-ink-2" data-testid="waivers-zero">Next: <a class="font-semibold text-accent underline" href={`/waivers?league=${encodeURIComponent(league)}${me != null ? `&team=${me}` : ""}`}>see who is on the wire</a>.</p>
        {/if}
      </Card>
    </section>

    <!-- ================================================================== Awards -->
    <section id="awards" class="scroll-mt-14 space-y-3" aria-labelledby="h-awards" data-testid="section-awards">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="h-awards" tabindex="-1" class="ll-display text-xl text-ink outline-none">Awards</h2>
        {#if images}<ExportImage section={images.awards} season={d.season} />{/if}
      </div>
      <Card title="League superlatives" testid="recap-superlatives">
        {#if awards.length}
          <p class="mb-2 text-xs text-ink-3">Tap an award for the numbers behind it.</p>
          <Awards items={awards} {isYou} />
        {:else if mine}
          <p class="text-sm text-ink-2" data-testid="awards-zero">0 awards for your team this season. <button type="button" class="font-semibold text-accent underline" onclick={() => setQ({ mine: null })}>Show the league's</button>.</p>
        {:else}
          <p class="text-sm text-ink-2">No award yet: nothing has been scored.</p>
        {/if}
      </Card>
    </section>

    <!-- ================================================================== History -->
    <section id="history" class="scroll-mt-14 space-y-3" aria-labelledby="h-history" data-testid="section-history">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="h-history" tabindex="-1" class="ll-display text-xl text-ink outline-none">History</h2>
        {#if images}<ExportImage section={images.history} season={d.season} />{/if}
      </div>
      <Card title="Franchise history" testid="recap-history">
        {#if d.history?.available}
          <p class="mb-2 text-sm text-ink-3">{d.history.words} One line per roster, every manager who held it named.</p>
          <div class="overflow-x-auto">
            <table class="w-full text-sm tabnum">
              <thead class="ll-label text-left"><tr><th class="py-1 pr-2">Franchise</th><th class="py-1 pr-2 text-right">Seasons</th><th class="py-1 pr-2 text-right">W–L</th><th class="py-1 pr-2 text-right">Win %</th><th class="hidden py-1 pr-2 text-right sm:table-cell">Points</th><th class="py-1 text-right">Titles</th></tr></thead>
              <tbody class="divide-y divide-line">
                {#each lead(historyRows, 5, me, allHistory) as a (a.roster_id)}
                  <tr data-testid="history-row" data-you={isYou(a.roster_id) || undefined} class={isYou(a.roster_id) ? "font-semibold text-accent" : ""}>
                    <td class="max-w-[11rem] py-1 pr-2 sm:max-w-none"><div class="truncate">{a.team_name ?? a.manager_name}</div>{#if managersWord(a.managers)}<div class="truncate text-xs font-normal text-ink-3">{managersWord(a.managers)}</div>{/if}</td>
                    <td class="py-1 pr-2 text-right">{a.seasons}</td>
                    <td class="py-1 pr-2 text-right whitespace-nowrap">{rec(a.wins, a.losses, a.ties)}</td>
                    <td class="py-1 pr-2 text-right">{a.win_pct == null ? "—" : (a.win_pct * 100).toFixed(0)}</td>
                    <td class="hidden py-1 pr-2 text-right sm:table-cell">{n1(a.points_for, 0)}</td>
                    <td class="py-1 text-right">{a.titles}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
          {#if historyRows.length > 6}<button type="button" class="inline-flex min-h-9 items-center text-sm font-semibold text-accent underline" aria-expanded={allHistory} onclick={() => (allHistory = !allHistory)} data-testid="history-all">{allHistory ? "Show fewer" : `View all ${historyRows.length} franchises`}</button>{/if}
          <p class="mt-2 text-xs text-ink-3">
            Champions: {d.history.seasons.map((s) => `${s.season}: ${s.champion_known ? s.champion_team_name : "not known"}`).join(" · ")}. Sleeper only records a champion once the next season's league exists.
          </p>
        {:else}
          <p class="text-sm text-ink-2">Not known: Sleeper holds no earlier season for this league.</p>
        {/if}
      </Card>

      <details class="rounded-lg border border-line bg-surface p-inset text-sm" data-testid="recap-method">
        <summary class="ll-label min-h-9 cursor-pointer">How this is built</summary>
        <ul class="mt-2 space-y-1.5 text-ink-2">
          <li><span class="font-semibold text-ink">Read from Sleeper when you open the page</span>, kept for an hour.</li>
          <li><span class="font-semibold text-ink">Regular season only</span> for standings, starter points and MVPs: the weeks with an opponent. A bye is not a game.</li>
          <li><span class="font-semibold text-ink">Not known is not zero.</span> Where Sleeper did not record something, the card says so.</li>
          {#if d.mvp?.available && d.mvp.basis === "starters"}<li data-testid="method-mvp"><span class="font-semibold text-ink">An MVP's share</span> is {d.mvp.numerator_words} divided by {d.mvp.denominator_words}.</li>{/if}
          {#if d.trades?.available}<li data-testid="method-trades"><span class="font-semibold text-ink">Trades:</span> {d.trades.basis_words}.</li>{/if}
          {#if showDraftReturns && d.draft_returns?.available}<li data-testid="method-draft"><span class="font-semibold text-ink">The draft:</span> {d.draft_returns.baseline_words}</li>{/if}
          {#if showRookies && d.rookie_drafts?.available}
            <li data-testid="method-rookies"><span class="font-semibold text-ink">Rookie picks</span> are judged by today's dynasty market price ({valuesWord(d.values_source)}). {d.rookie_drafts.hit_words}{d.rookie_drafts.coverage?.unpriced_picks ? ` A player the value list does not carry is unpriced: left out of every measure, never counted as 0. So ${d.rookie_drafts.coverage.threshold_words}.` : ""}</li>
            <li><span class="font-semibold text-ink">Franchises</span> follow the roster across seasons; {d.rookie_drafts.scope_words}.</li>
          {/if}
        </ul>
      </details>
    </section>
  {/if}
</main>
