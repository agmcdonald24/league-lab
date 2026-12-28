<script lang="ts">
  // UX-1 · League opens on the standings: your team against the playoff line, the table (a team's name opens its roster),
  // this week's games, then the rest of the league's pages. The numbers are GET /api/league's rows, the playoff line and
  // your game's label GET /api/my-week's `context`; without a team (a shared link) there is no line, never a guessed one.
  import { get, paths, type LeagueView, type MyWeek, type WeekContext, type WeekOdds } from "../../lib/api";
  import { f1 } from "../../lib/decisions";
  import { withContext } from "../../lib/md";
  import { fmt } from "../../lib/theme";
  import { ordinal } from "../league/outlook";
  import Icon from "./Icon.svelte";

  let { data, league, team, odds }: { data: LeagueView; league: string; team: number | null; odds: WeekOdds | null } = $props();
  const ctx = $derived({ league, team });

  let context = $state<WeekContext | null>(null);
  $effect(() => {
    const [l, t] = [league, team];
    context = null;
    if (t === null) return;
    get<MyWeek>(paths.myWeek(l, t))
      .then((d) => l === league && t === team && (context = d.context ?? null))
      .catch(() => {}); // no line, the table stands on its own
  });

  const rows = $derived(data.standings);
  const mine = $derived(team === null ? null : (rows.find((s) => s.roster_id === team) ?? null));
  const cut = $derived(context?.playoff_teams && context.playoff_teams < rows.length ? context.playoff_teams : null);
  const rec = (s: { wins: number; losses: number; ties: number | null }) => `${s.wins}-${s.losses}${s.ties ? `-${s.ties}` : ""}`;
  const pointsRank = $derived(mine?.points_for == null ? null : 1 + rows.filter((s) => (s.points_for ?? 0) > mine.points_for!).length);
  /** Where he stands against the line, in games: the last team in when he is out, the first team out when he is in. */
  const gap = $derived.by(() => {
    if (!mine || !cut) return null;
    const inside = mine.standing <= cut;
    const other = rows.find((s) => s.standing === (inside ? cut + 1 : cut));
    if (!other) return null;
    const games = Math.abs(mine.wins - other.wins + (other.losses - mine.losses)) / 2;
    const pts = Math.abs((mine.points_for ?? 0) - (other.points_for ?? 0));
    const by = games ? `${games} game${games === 1 ? "" : "s"}` : `${f1(pts)} points`;
    return `${by} ${inside ? "ahead of" : "behind"} ${ordinal(other.standing)}`;
  });
  const games = $derived([...(odds?.games ?? [])].sort((x, y) => Number(has(y)) - Number(has(x)) || x.matchup_id - y.matchup_id));
  function has(g: WeekOdds["games"][number]): boolean {
    return team !== null && (g.a.roster_id === team || g.b.roster_id === team);
  }
  const teamHref = (id: number) => withContext(id === team ? "/team" : `/team?roster=${id}`, ctx);
  const cols = "grid-cols-[1.75rem_minmax(0,1fr)_3.25rem_4rem] sm:grid-cols-[2rem_minmax(0,1fr)_4rem_5rem_5rem]";
  const around = $derived([
    { path: "/league?view=power", label: "Power rankings", hint: "Today's rosters, by the points they should score" },
    { path: "/league?view=matchups", label: "Games and results", hint: "Every game, this week and last" },
    { path: "/league?view=rosters", label: "Every roster", hint: "Each manager's team and best lineup" },
    ...(team !== null ? [{ path: "/recap?view=mine", label: "My season in hindsight", hint: "Lineup replay, your rookies, your depth" }] : []),
    { path: "/recap", label: "Season recap", hint: "Awards, trades, past champions" },
    { path: "/draft", label: "Draft history and managers", hint: "Every draft, and how each manager picks" },
    { path: "/league?view=draft", label: `${data.season} draft results`, hint: "Pick by pick" },
    { path: "/league?view=insights", label: "Schedule luck and bench points", hint: "Who the schedule helped" },
    { path: "/league?view=activity", label: "Latest moves", hint: "Claims, drops and trades" },
  ]);
</script>

{#if mine}
  <a href={teamHref(mine.roster_id)} class="nx-panel nx-row on block px-4 py-3.5" data-testid="league-mine">
    <span class="flex flex-wrap items-center gap-x-6 gap-y-2">
      <span class="nx-num text-[40px]">{ordinal(mine.standing)}</span>
      <span class="min-w-0 flex-1 basis-44">
        <span class="nx-h3 nx-num block truncate text-[22px]">{mine.team_name}</span>
        <span class="mt-1 block text-sm text-ink-2">{rec(mine)} · {fmt.whole(mine.points_for)} points{pointsRank ? ` (${ordinal(pointsRank)})` : ""}</span>
      </span>
      {#if cut}
        <span class="text-sm sm:text-right" data-testid="league-line">
          <span class="block font-bold">{mine.standing <= cut ? "Inside" : "Outside"} the top {cut}</span>
          {#if gap}<span class="block text-ink-2">{gap}</span>{/if}
        </span>
      {/if}
    </span>
  </a>
{/if}

<div class="grid grid-cols-1 gap-4 wide:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] wide:items-start" data-testid="view-standings">
  <section class="nx-panel" aria-label="Standings" data-testid="standings">
    <div class="nx-cap grid {cols} items-center gap-x-2 border-b border-line px-3 py-2.5 sm:px-4">
      <span class="text-right">#</span><span>Team</span><span class="text-right">Rec</span><span class="text-right">PF</span><span class="hidden text-right sm:block">PA</span>
    </div>
    <ol>
      {#each rows as s, i (s.roster_id)}
        {#if cut && s.standing === cut + 1 && i > 0}
          <li class="flex items-center gap-3 border-b border-line px-4 py-1 text-xs font-bold text-ink-3" data-testid="playoff-line"><span class="h-px flex-1 bg-line-strong"></span>{cut} teams make the playoffs<span class="h-px flex-1 bg-line-strong"></span></li>
        {/if}
        <li class="nx-row border-b border-line last:border-b-0 {s.roster_id === team ? 'on' : ''}" data-testid="standing-row" data-yours={s.roster_id === team ? "1" : undefined}>
          <a href={teamHref(s.roster_id)} class="grid min-h-[60px] {cols} items-center gap-x-2 px-3 py-2 sm:px-4" data-testid="standing-team" data-roster={s.roster_id}>
            <span class="nx-num text-right text-lg text-ink-3">{s.standing}</span>
            <span class="min-w-0">
              <span class="block text-[15px] leading-tight font-bold break-words">{s.team_name}</span>
              <span class="mt-0.5 block truncate text-xs text-ink-3">{s.roster_id === team ? "You" : (s.manager_name ?? "")}</span>
            </span>
            <span class="tabnum text-right text-[15px] font-bold">{rec(s)}</span>
            <span class="tabnum text-right text-sm">{f1(s.points_for)}</span>
            <span class="tabnum hidden text-right text-sm text-ink-3 sm:block">{f1(s.points_against)}</span>
          </a>
        </li>
      {/each}
    </ol>
  </section>

  <div class="min-w-0 space-y-4">
    {#if games.length && odds?.week != null}
      <section class="nx-panel" data-testid="league-week">
        <h2 class="nx-h3 border-b border-line px-4 py-3">Week {odds.week} games</h2>
        <ul class="divide-y divide-line">
          {#each games as g (g.matchup_id)}
            <li class="px-4 py-2.5 {has(g) ? 'bg-accent-soft' : ''}" data-testid="league-week-game">
              {#if g.label}<p class="nx-cap mb-1">{g.label}</p>{/if}
              {#each [g.a, g.b] as sd (sd.roster_id)}
                <div class="flex items-baseline justify-between gap-3 text-sm">
                  <span class="min-w-0 truncate {sd.roster_id === team ? 'font-bold' : ''}">{sd.team_name}</span>
                  <span class="tabnum shrink-0 text-ink-2">{sd.expected != null ? Math.round(sd.expected) : "—"}{#if sd.percent != null}<span class="ml-3 inline-block w-9 text-right text-ink-3">{sd.percent}%</span>{/if}</span>
                </div>
              {/each}
            </li>
          {/each}
        </ul>
        <p class="border-t border-line px-4 py-2.5 text-xs text-ink-3">Expected points and chance to win, from each team's best lineup.</p>
      </section>
    {/if}
    <nav class="nx-panel" aria-label="More from the league" data-testid="league-more">
      <h2 class="nx-h3 px-4 py-3">More from the league</h2>
      {#each around as a (a.path)}
        <a class="nx-action px-4" href={withContext(a.path, ctx)}><span>{a.label}<small>{a.hint}</small></span><Icon name="right" /></a>
      {/each}
    </nav>
  </div>
</div>
