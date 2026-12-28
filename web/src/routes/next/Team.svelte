<script lang="ts">
  // UX-1 (docs/UX_OVERHAUL.md § My Team): the week and the roster on one screen — the score, one verdict on the lineup,
  // the players with the way into each one's matchup, and (on a desktop) the chosen player beside them. `/` and `/team`
  // are both this screen. Another manager's roster (`?roster=`), the analysis page and a league without a team keep the
  // classic screens. The week, the roster and the slate load apart: one failing never takes the others down.
  import { tick } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { decisionPaths, paths, teamPicksPath, trenchesPath, type MyWeek, type Team, type TeamPicks, type TrSlate } from "../../lib/api";
  import { account } from "../../lib/account.svelte";
  import { withContext } from "../../lib/md";
  import { learnLeagueName } from "../../lib/names.svelte";
  import { isDynasty, teamFilmPath } from "../../lib/nav";
  import { MODE_PATH } from "../../lib/next/matchups";
  import type { NextPageProps } from "../../lib/next/pages";
  import { gameOf, GROUP_LABEL, groupsOf, namesOnly, panelOf, submittedKnown, verdictOf, type GroupKey, type Row } from "../../lib/next/team";
  import { lineupPane, openPane, pane } from "../../lib/pane.svelte";
  import { Remote } from "../../lib/remote.svelte";
  import { route, setParams } from "../../lib/router.svelte";
  import { checkedLine, matchupOf, rankLine } from "../../lib/week";
  import { boardOf, callNewsKeys, decisionOf, identityOf, weekStateOf } from "../../lib/weekView";
  import ErrorCard from "../../components/ErrorCard.svelte";
  import Icon from "../../components/next/Icon.svelte";
  import Sheet from "../../components/next/Sheet.svelte";
  import PicksList from "../../components/next/team/PicksList.svelte";
  import Preview from "../../components/next/team/Preview.svelte";
  import RosterRow from "../../components/next/team/RosterRow.svelte";
  import Scoreboard from "../../components/next/team/Scoreboard.svelte";
  import StadiumPicker from "../../components/next/team/StadiumPicker.svelte";
  import { setStadium, stadiumPick } from "../../lib/stadium.svelte";
  import { choices, chosenVenue } from "../../lib/venues";
  import WeekDecision from "../../components/week/WeekDecision.svelte";
  import WeekNews from "../../components/week/WeekNews.svelte";

  let p: NextPageProps = $props();
  const league = $derived(p.league);
  const team = $derived(p.team);
  const params = $derived(route.current.params);
  const other = $derived(params.get("roster") !== null && params.get("roster") !== String(team));
  const classic = $derived(team === null || other || params.has("analysis"));
  const old = $derived(!classic ? null : route.current.name === "team" || other ? import("../Team.svelte") : import("../MyWeek.svelte"));

  const wk = new Remote<MyWeek>();
  const ro = new Remote<Team>();
  const sl = new Remote<TrSlate>();
  const pk = new Remote<TeamPicks>();
  $effect(() => wk.load(classic || team === null ? null : paths.myWeek(league, team), p.onauth));
  $effect(() => ro.load(classic || team === null ? null : decisionPaths.team(league, team), p.onauth));
  const d = $derived(wk.data);
  const t = $derived(ro.data);
  $effect(() => {
    if (d) learnLeagueName(d.league_id, d.league_name);
  });
  const week = $derived(d?.week ?? t?.week ?? null);
  $effect(() => sl.load(!classic && week !== null ? trenchesPath(String(week)) : null, p.onauth));
  const dynasty = $derived(isDynasty(d?.league_type ?? d?.context?.league_type ?? t?.rules?.league_type, d?.scoring_label));
  $effect(() => pk.load(!classic && team !== null && dynasty ? teamPicksPath(league, team) : null, p.onauth));

  // ---- the week
  const mu = $derived(d ? matchupOf(d) : null);
  const board = $derived(d ? boardOf(d, mu, rankLine(d)) : null);
  const wstate = $derived(d ? weekStateOf(d, mu) : null);
  const ident = $derived(d ? identityOf(d) : null);
  const dec = $derived(d && d.actions !== undefined ? decisionOf(d) : null);
  const eyebrow = $derived(d ? [String(d.season), ident?.eyebrow].filter(Boolean).join(" / ") : week ? `Week ${week}` : "");
  const points = $derived(d?.win?.points_in);

  // ---- the roster
  const roster = $derived(t?.roster?.length ? t.roster : wstate === "offseason" ? namesOnly(d?.lineup_full ?? []) : []);
  const known = $derived(submittedKnown(t));
  const groups = $derived(roster.length ? groupsOf(roster, known, d) : null);
  const game = (code: string | null) => gameOf(sl.data, week, code);
  const tabs = $derived<GroupKey[]>([
    ...(groups?.starters.length || !groups ? ["starters" as const] : []),
    ...(!groups || groups.bench.length ? ["bench" as const] : []),
    ...(groups?.ir.length ? ["ir" as const] : []),
    ...(groups?.taxi.length ? ["taxi" as const] : []),
    ...(dynasty && (!pk.data || pk.data.available) ? ["picks" as const] : []),
  ]);
  const asked = $derived(params.get("group") as GroupKey | null);
  const group = $derived<GroupKey>(asked && tabs.includes(asked) ? asked : (tabs[0] ?? "starters"));
  const rows = $derived<Row[]>(groups && group !== "picks" ? groups[group] : []);
  const tabWord = (k: GroupKey) => (k === "bench" && wstate === "offseason" && !groups?.starters.length ? "Roster" : GROUP_LABEL[k]);
  const verdict = $derived(d && wstate ? verdictOf({ week: d, state: wstate, board, dec, groups, game }) : null);

  // ---- the chosen player: the pane's while it is open, else the one picked on this screen (kept per team, so Back from a
  // matchup finds him), else the first with something to act on, else the first back or receiver
  const desktop = new MediaQuery("min-width: 64rem");
  let picked = $state<Record<string, string>>({ ...kept });
  const mineKey = $derived(`${league}|${team}`);
  const preview = $derived(desktop.current && !pane.gsis);
  const settled = $derived((d || wk.failure) && (sl.data || sl.failure || week === null));
  const chosen = $derived.by<Row | null>(() => {
    const open = rows.filter((r) => r.p?.gsis_id);
    if (pane.gsis) return open.find((r) => r.p!.gsis_id === pane.gsis) ?? null;
    if (!desktop.current || !settled) return null;
    return (
      open.find((r) => r.id === picked[mineKey]) ??
      open.find((r) => verdict?.gsis && r.p!.gsis_id === verdict.gsis) ??
      open.find((r) => panelOf(r.p!, game(r.p!.team))) ??
      open[0] ??
      null
    );
  });
  function toCard(r: Row) {
    if (!r.p?.gsis_id) return;
    const like = roster.map((x) => ({ ...x, slot: x.slot ?? "" }));
    openPane(r.p.gsis_id, lineupPane({ ...r.p, role: group === "starters" ? "starter" : "bench", slot: r.slotFull }, like));
  }
  function pick(r: Row) {
    if (preview) {
      kept[mineKey] = r.id;
      picked[mineKey] = r.id;
    } else toCard(r);
  }

  // ---- HF-1: the home stadium of this team, chosen by hand; nobody gets one they did not pick
  const venue = $derived(chosenVenue(stadiumPick(league, team)));
  const canChoose = choices().length > 0;
  let choosing = $state(false);
  async function choose(id: string) {
    setStadium(league, team!, id);
    choosing = false;
    await tick();
    document.querySelector<HTMLElement>("[data-stadium-trigger]")?.focus({ preventScroll: true }); // the button moves with the photo
  }

  // ---- what sits behind a tap, and the ways on
  let why = $state(false);
  let news = $state(false);
  $effect(() => {
    void mineKey;
    why = news = choosing = false;
  });
  const lines = $derived(d?.changed?.lines ?? []);
  const ctx = $derived({ league, team });
  const links = $derived([
    ...(venue ? [{ key: "matchups", label: "Matchups", sub: "Your backs and receivers this week", path: MODE_PATH.mine }] : []), // the photo took the heading's button
    ...(wstate === "offseason" ? [] : [{ key: "waivers", label: "Waivers", sub: "Players free in this league", path: "/waivers" }]),
    { key: "ros", label: "Season outlook", sub: "Projections for the weeks left", path: "/ros" },
    { key: "film", label: "Team film", sub: "Your players, every week", path: teamFilmPath(d?.season ?? null) },
    ...(account.status?.enabled ? [{ key: "watchlist", label: "Watchlist", sub: "Players you saved", path: "/watchlist" }] : []),
  ]);
</script>

<script lang="ts" module>
  // the last player picked per team, in memory: the screen unmounts when a matchup opens
  const kept: Record<string, string> = {};
</script>

{#if classic}
  {#await old}
    <div class="ll-skel h-64" role="status"><span class="sr-only">Loading…</span></div>
  {:then m}
    {#if m}<m.default {...p} />{/if}
  {/await}
{:else}
  <main class="nx nx-width" data-testid="next-team">
    {#if !(venue && d && verdict)}
    <header class="mb-3 flex items-end justify-between gap-3">
      <div class="min-w-0">
        <p class="nx-cap min-h-[1.2em]" data-testid="team-eyebrow">{eyebrow}</p>
        <h1 class="nx-h1 mt-1">My team</h1>
      </div>
      <div class="flex shrink-0 gap-2">
        {#if canChoose && d}<button type="button" class="nx-btn px-3" onclick={() => (choosing = true)} aria-haspopup="dialog" aria-label="Choose a home stadium" title="Home stadium" data-stadium-trigger data-testid="stadium-open"><Icon name="pin" size={16} /></button>{/if}
        <a class="nx-btn" href={withContext(MODE_PATH.mine, ctx)} data-testid="team-matchups"><Icon name="matchups" size={16} />Matchups</a>
      </div>
    </header>
    {/if}

    {#if wk.failure && !d}
      <ErrorCard failure={wk.failure} onretry={() => wk.retry()} />
    {:else if d && verdict && wstate}
      <Scoreboard {d} {board} state={wstate} {verdict} record={ident?.record ?? null} onwhy={() => (why = true)} {venue} {eyebrow} onchoose={() => (choosing = true)} />
    {:else}
      <div class="ll-skel h-40" role="status" data-testid="score-loading"><span class="sr-only">Loading…</span></div>
    {/if}

    <div class="cols mt-3.5">
      <section class="nx-panel self-start" aria-label="Roster" data-testid="roster" data-group={group}>
        <div class="nx-tabs overflow-x-auto px-4" role="group" aria-label="Roster groups" data-testid="roster-tabs">
          {#each tabs as k (k)}<button type="button" aria-pressed={group === k} onclick={() => setParams({ group: k === tabs[0] ? null : k })} data-testid="group-{k}">{tabWord(k)}</button>{/each}
        </div>
        {#if group === "picks"}
          <PicksList r={pk} {ctx} />
        {:else if groups}
          {#if group === "starters" && !known}<p class="px-4 py-2.5 text-xs text-ink-3" data-testid="suggested-note">Our suggested starters. We can't see the lineup you set.</p>{/if}
          <ul class="[&>li:first-child]:border-t-0">
            {#each rows as r (r.id)}
              {@const g = game(r.p?.team ?? null)}
              <RosterRow row={r} game={g} {points} {week} {league} team={team!} on={chosen?.id === r.id} {preview} onpick={() => pick(r)} />
            {/each}
          </ul>
        {:else if ro.failure}
          <div class="p-3"><ErrorCard failure={ro.failure} compact onretry={() => ro.retry()} /></div>
        {:else if !t || (wk.loading && !d)}
          <div class="space-y-2 p-3" role="status" data-testid="roster-loading"><span class="sr-only">Loading…</span>{#each [0, 1, 2, 3, 4, 5] as i (i)}<div class="ll-skel h-14"></div>{/each}</div>
        {:else}
          <p class="px-4 py-6 text-ink-3" data-testid="roster-none">{t.notice ?? "No players on this roster yet."}</p>
        {/if}
      </section>

      <div class="min-w-0 space-y-3.5">
        {#if preview && group !== "picks" && rows.length}
          {#if chosen?.p}
            <Preview row={chosen} game={game(chosen.p.team)} slate={sl.data} {week} season={d?.season ?? t?.value?.season ?? new Date().getFullYear()} {league} team={team!} onauth={p.onauth} oncard={() => toCard(chosen)} />
          {:else if !settled}<div class="ll-skel h-96" role="status"><span class="sr-only">Loading…</span></div>{/if}
        {/if}
        <nav class="nx-panel px-4 [&>:first-child]:border-t-0" aria-label="More for this team" data-testid="team-links">
          {#if lines.length}
            <button type="button" class="nx-action" onclick={() => (news = true)} data-testid="link-news"><span>What changed<small>{lines.length} update{lines.length === 1 ? "" : "s"} on your players</small></span><Icon name="right" size={16} /></button>
          {/if}
          {#each links as l (l.key)}
            <a class="nx-action" href={withContext(l.path, ctx)} data-testid="link-{l.key}"><span>{l.label}<small>{l.sub}</small></span><Icon name="right" size={16} /></a>
          {/each}
        </nav>
      </div>
    </div>

    <Sheet bind:open={choosing} title="Home stadium" testid="stadium-sheet" wide>
      <StadiumPicker team={d?.team_name ?? t?.team_name ?? "your team"} current={venue?.id ?? null} onpick={choose} />
    </Sheet>
    {#if d && dec}
      <Sheet bind:open={why} title="This week's lineup" testid="why">
        <div class="bare"><WeekDecision {dec} data={d} {ctx} checked={checkedLine(d.clocks?.injuries_checked)} /></div>
      </Sheet>
    {/if}
    {#if d && lines.length}
      <Sheet bind:open={news} title="What changed" testid="news">
        <div class="bare"><WeekNews {lines} skip={callNewsKeys(d)} {ctx} /></div>
      </Sheet>
    {/if}
  </main>
{/if}

<style>
  .cols {
    display: grid;
    gap: 0.875rem;
    grid-template-columns: minmax(0, 1fr);
  }
  @container nx (min-width: 58rem) {
    .cols {
      grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
      gap: 1.25rem;
    }
  }
  /* the classic pieces in a sheet: the sheet is the card */
  .bare > :global(section) {
    border: 0;
    background: none;
    padding: 0;
  }
</style>
