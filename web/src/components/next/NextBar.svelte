<script lang="ts">
  // UX-1: the redesign's bar. The mark, five fixed destinations (the phone's bottom bar, the top bar from 1024 px), one
  // search for people and tools, one league switch, and ⋯ for the rest of the site. A destination with several screens
  // shows them as one short row on its own screens; Team and Matchups carry theirs in the page, so nothing stacks twice.
  import { get, paths, peek, PROSPECT_CLASSES, rookiesPath, decisionPaths, Unauthorized, type LeagueRules, type Rookies, type Roster, type Team } from "../../lib/api";
  import { account, loadStatus as loadAccount } from "../../lib/account.svelte";
  import { APP_NAME } from "../../lib/brand";
  import { tradeDeadline } from "../../lib/decisions";
  import type { LeagueOption } from "../../lib/leagues";
  import { withContext } from "../../lib/md";
  import { isDynasty } from "../../lib/nav";
  import { NEXT_BROWSE, NEXT_DESTS, nextDestOf, nextScreenKey, nextScreens, type NextDest } from "../../lib/next/nav";
  import { prefs } from "../../lib/prefs";
  import { isRef } from "../../lib/refleague";
  import { navigate, route, setParams } from "../../lib/router.svelte";
  import { setUi } from "../../lib/ui.svelte";
  import { checkEditor, editor } from "../blog/editor.svelte";
  import LeagueSwitcher, { OTHER } from "../nav/LeagueSwitcher.svelte";
  import ScoringPicker from "../scoring/ScoringPicker.svelte";
  import Icon from "./Icon.svelte";
  import NextSearch from "./NextSearch.svelte";

  let { options, league, team, season = null, onauth }: { options: LeagueOption[]; league: string; team: number | null; season?: number | null; onauth: () => void } = $props();

  let rosters = $state<Roster[]>([]);
  $effect(() => {
    const l = league;
    if (isRef(l)) {
      rosters = [];
      return;
    }
    rosters = peek<Roster[]>(paths.rosters(l)) ?? [];
    get<Roster[]>(paths.rosters(l))
      .then((r) => league === l && (rosters = r))
      .catch((e) => e instanceof Unauthorized && onauth());
  });

  // a switch keeps the task (the screen, the week, the game, the receiver) and drops what belongs to the league left
  // behind: another manager's roster, the open card, the trade on the table
  const LEAGUE_ONLY = { roster: null, partner: null, give: null, get: null };
  function pickLeague(l: string) {
    if (l === OTHER) return navigate("/leagues");
    prefs.setLeague(l);
    const t = prefs.team(l) ?? options.find((o) => o.league_id === l)?.roster_id ?? null;
    const card: Record<string, null> = params.has("pane") ? { pane: null, from: null, tab: null, vs: null, v: null, t: null } : {};
    setParams({ ...LEAGUE_ONLY, ...card, league: l, team: t === null ? null : String(t) });
  }
  function pickTeam(t: number | null) {
    prefs.setTeam(league, t);
    setParams({ ...LEAGUE_ONLY, league, team: t === null ? null : String(t) });
  }

  const params = $derived(route.current.params);
  const here = $derived(route.current.name);
  const browsing = $derived(isRef(league));
  const href = (path: string) => withContext(path, { league, team });
  const dests = $derived(browsing ? NEXT_BROWSE : NEXT_DESTS);
  // a player's page and About belong to no destination: the one you came from stays lit
  let last = $state<NextDest | null>(null);
  const at = $derived(nextDestOf(here, params, browsing, route.current.path));
  $effect(() => {
    if (at) last = at;
  });
  const dest = $derived(at ?? (here === "player" || here === "about" ? last : null));

  // the league's rules: read when the switch opens or on Moves (the trade deadline); Team usually has them cached
  let hub = $state<Team | null>(null);
  let switcherWanted = $state(false);
  $effect(() => {
    const l = league;
    const t = team;
    void route.current;
    if (browsing || t === null) {
      hub = null;
      return;
    }
    const path = decisionPaths.team(l, t);
    const hit = peek<Team>(path);
    if (hit) {
      hub = hit;
      return;
    }
    if (hub && (hub.league_id !== l || hub.roster_id !== t)) hub = null;
    if (dest === "moves" || switcherWanted)
      get<Team>(path)
        .then((v) => league === l && team === t && (hub = v))
        .catch(() => {});
  });
  const rules = $derived<LeagueRules | null>(hub?.rules ?? null);
  const opt = $derived(options.find((o) => o.league_id === league) ?? null);
  const dynasty = $derived(!browsing && isDynasty(rules?.league_type, opt?.scoring_label));
  const deadline = $derived(tradeDeadline(rules, hub?.week ?? null));

  // the class years come from the boards themselves (never a fixed year), and only once Players is open
  let rookieYear = $state<number | null>(null);
  let classYear = $state<number | null>(null);
  $effect(() => {
    if (dest !== "players") return;
    if (!browsing)
      get<Rookies>(rookiesPath(league, team))
        .then((v) => (rookieYear = v.class_year ?? null))
        .catch(() => {});
    get<{ classes?: number[]; class_year: number | null }>(PROSPECT_CLASSES)
      .then((v) => (classYear = v.classes?.[0] ?? v.class_year ?? null))
      .catch(() => {});
  });

  const screenKey = $derived(nextScreenKey(here, params, route.current.path));
  const ownRow = $derived((dest === "team" && screenKey === "team") || dest === "matchups" || here === "player" || here === "about");
  const screens = $derived(ownRow || browsing && dest !== "players" ? { main: [], more: [] } : nextScreens(dest, { season, watchlist: !!account.status?.enabled, rookies: rookieYear, prospects: classYear }));
  const inMore = $derived(screens.more.find((s) => s.key === screenKey) ?? null);
  const groups = $derived([...new Set(screens.more.map((s) => s.group))]);

  let searchOpen = $state(false);
  let moreOpen = $state(false); // the Players row's More
  let menuOpen = $state(false); // ⋯
  let moreBox = $state<HTMLElement | null>(null);
  let menuBox = $state<HTMLElement | null>(null);
  let moreBtn = $state<HTMLButtonElement | null>(null);
  let menuBtn = $state<HTMLButtonElement | null>(null);
  $effect(() => void loadAccount());
  $effect(() => void (account.status?.signed_in && account.me ? checkEditor() : null));
  $effect(() => {
    void route.current;
    moreOpen = false;
    menuOpen = false;
  });

  function onKey(e: KeyboardEvent) {
    if (e.key === "Escape") {
      if (menuOpen && menuBox?.contains(document.activeElement)) menuBtn?.focus();
      if (moreOpen && moreBox?.contains(document.activeElement)) moreBtn?.focus();
      menuOpen = moreOpen = false;
      return;
    }
    if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented) return;
    const el = e.target as HTMLElement | null;
    if (el?.closest?.("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open]")) return;
    e.preventDefault();
    searchOpen = true;
  }
  function outside(e: MouseEvent) {
    if (menuOpen && !menuBox?.contains(e.target as Node)) menuOpen = false;
    if (moreOpen && !moreBox?.contains(e.target as Node)) moreOpen = false;
  }
  const leaving = (box: HTMLElement | null, e: FocusEvent) => !!e.relatedTarget && !box?.contains(e.relatedTarget as Node);

  const menu = $derived([
    { key: "about", label: "About the numbers", path: href("/about"), on: here === "about" },
    { key: "leagues", label: "Other leagues", path: "/leagues", on: false },
    ...(account.status?.enabled ? [{ key: "account", label: account.status.signed_in ? "Your account" : "Sign in to save your leagues", path: "/account", on: false }] : []),
    ...(account.status?.enabled ? [{ key: "watchlist", label: "Watchlist", path: href("/watchlist"), on: here === "watchlist" }] : []),
    ...(browsing ? [] : [{ key: "home", label: "Home", path: href("/home"), on: here === "home" }]),
    { key: "blog", label: "Blog", path: "/blog", on: here === "blog" || here === "post" },
    { key: "research", label: "Public research", path: "/research", on: route.current.path.startsWith("/research") },
    { key: "nfl", label: "NFL player stats", path: "/nfl", on: route.current.path.startsWith("/nfl") },
    { key: "dfs", label: "DFS", path: href("/dfs"), on: here === "dfs" },
    ...(editor.on ? [{ key: "write", label: "Write", path: "/blog/new", on: here === "write" }] : []),
  ]);
  const drop = "absolute top-full right-0 z-40 mt-1 max-h-[calc(100dvh-9rem)] w-60 overflow-y-auto overscroll-contain rounded-lg border border-line-strong bg-surface shadow-lg";
  const item = "flex min-h-11 items-center px-4 py-2.5 text-sm hover:bg-raised hover:text-accent";
</script>

<svelte:window onkeydown={onKey} onclick={outside} />

<header class="border-b border-line bg-sunken pt-[env(safe-area-inset-top)]" data-testid="next-bar">
  <div class="mx-auto flex h-[58px] max-w-[84rem] items-center gap-2 px-3 sm:px-gutter wide:h-[70px] wide:gap-5">
    <a href={href("/")} class="nx-num flex shrink-0 items-center gap-2 text-[26px] italic wide:text-[31px]" aria-label="{APP_NAME}, home" data-testid="wordmark">
      <span class="flex gap-[3px]" aria-hidden="true"><i class="h-[21px] w-[5px] -skew-x-[13deg] bg-accent"></i><i class="h-[21px] w-[5px] -skew-x-[13deg] bg-accent"></i></span>ISAF
    </a>

    <nav
      class="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-sunken pb-[env(safe-area-inset-bottom)] wide:static wide:self-stretch wide:border-0 wide:bg-transparent wide:p-0"
      aria-label="Main"
      data-testid="tabs"
    >
      {#each dests as d (d.key)}
        {@const on = dest === d.key}
        <a
          href={href(d.path)}
          class="relative flex h-[var(--ll-bar-h)] min-w-0 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-bold focus-visible:-outline-offset-3 wide:h-auto wide:flex-none wide:px-3.5 wide:text-sm {on
            ? 'text-accent after:absolute after:inset-x-3 after:top-0 after:h-[3px] after:bg-accent wide:after:top-auto wide:after:bottom-0'
            : 'text-ink-3 hover:text-accent'}"
          aria-current={on ? "page" : undefined}
          data-dest={d.key}
          data-testid="nx-tab-{d.key}"
        >
          <span class="wide:hidden"><Icon name={d.key} size={21} /></span><span data-label>{d.label}</span>
        </a>
      {/each}
    </nav>

    <button type="button" class="ml-auto grid h-11 w-11 shrink-0 place-items-center hover:text-accent" aria-label="Search players and tools" aria-keyshortcuts="/" onclick={() => (searchOpen = true)} data-testid="search-open"
      ><Icon name="search" size={21} /></button
    >
    <div class="flex w-[46vw] max-w-[15rem] min-w-0 wide:w-[15rem]">
      {#if browsing}
        <ScoringPicker {league} />
      {:else}
        <LeagueSwitcher leagues={options} {league} {rosters} {team} {rules} {dynasty} leagueHref={href("/league")} onleague={pickLeague} onteam={pickTeam} onopen={() => (switcherWanted = true)} />
      {/if}
    </div>
    <div class="relative -mr-2 shrink-0" bind:this={menuBox} onfocusout={(e) => leaving(menuBox, e) && (menuOpen = false)}>
      <button type="button" bind:this={menuBtn} class="grid h-11 w-9 place-items-center text-ink-2 hover:text-accent wide:w-11" aria-label="More" aria-expanded={menuOpen} aria-controls="nx-menu" onclick={() => (menuOpen = !menuOpen)} data-testid="overflow"
        ><Icon name="more" size={21} /></button
      >
      <div id="nx-menu" class="{drop} divide-y divide-line" hidden={!menuOpen}>
        {#each menu as m (m.key)}<a href={m.path} class="{item} {m.on ? 'font-bold text-accent' : ''}" aria-current={m.on ? "page" : undefined} data-testid="menu-{m.key}">{m.label}</a>{/each}
        <button type="button" class="{item} w-full text-left text-ink-3" onclick={() => setUi("classic")} data-testid="menu-classic">Back to the classic design</button>
      </div>
    </div>
  </div>

  {#if screens.main.length}
    <div class="mx-auto max-w-[84rem] px-3 sm:px-gutter">
      <nav class="nx-tabs max-[359px]:gap-x-3.5" style="border:0" aria-label={dests.find((d) => d.key === dest)?.label ?? "Screens"} data-testid="subtabs">
        {#each screens.main as s (s.key)}
          {@const closed = dest === "moves" && !!deadline?.passed && s.key !== "waivers"}
          <a href={href(s.path)} aria-current={screenKey === s.key ? "page" : undefined} title={closed ? `Trades closed after Week ${deadline?.week}: this simulates a deal` : undefined} data-testid="sub-{s.key}"
            >{s.label}{#if closed}<span class="ml-1.5 text-[11px] font-normal text-ink-3" data-testid={s.key === "trades" ? "moves-sim" : undefined}>closed</span>{/if}</a
          >
        {/each}
        {#if screens.more.length}
          <div class="relative ml-auto" bind:this={moreBox} onfocusout={(e) => leaving(moreBox, e) && (moreOpen = false)}>
            <button type="button" bind:this={moreBtn} class="inline-flex min-h-12 items-center gap-1.5 text-sm font-bold whitespace-nowrap hover:text-accent {inMore ? 'text-accent' : 'text-ink-3'}" aria-expanded={moreOpen} aria-controls="nx-more" onclick={() => (moreOpen = !moreOpen)} data-testid="more-tools"
              >{inMore?.short ?? inMore?.label ?? "More"}<Icon name="down" size={15} /></button
            >
            <div id="nx-more" class={drop} hidden={!moreOpen}>
              {#each groups as g (g)}
                <p class="nx-cap px-4 pt-3 pb-1">{g}</p>
                {#each screens.more.filter((s) => s.group === g) as s (s.key)}<a href={href(s.path)} class="{item} {screenKey === s.key ? 'font-bold text-accent' : ''}" aria-current={screenKey === s.key ? "page" : undefined} data-testid="sub-{s.key}">{s.label}</a>{/each}
              {/each}
            </div>
          </div>
        {/if}
      </nav>
    </div>
  {/if}
</header>

<NextSearch bind:open={searchOpen} {league} {team} {onauth} />
