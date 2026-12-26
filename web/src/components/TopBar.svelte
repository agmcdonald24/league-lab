<script lang="ts" module>
  import { APP_MARK, APP_NAME } from "../lib/brand";
  import type { AnyDest } from "../lib/nav";
  // the player's page and About keep the destination you came from lit (Back goes there)
  let lastDest: AnyDest | null = null;
</script>

<script lang="ts">
  // The app's bar (ISAF nav, PR 1): the mark, the primary destinations, the search, the league switcher, the overflow
  // menu (⋯). With a league the five destinations are the same for every league, in the same order — Week · Team ·
  // Moves · Research · League (lib/nav.ts is the one route → destination map); browsing without a league keeps the public
  // set (Home · Rankings · Research · Trades). On a phone they are the bottom bar (five equal cells: every label fits at
  // 320 px, nothing scrolls sideways); from 1024 px they sit in the top bar. Research opens the grouped tool chooser
  // (components/nav/ResearchChooser.svelte); a research screen names its tool under the bar with "All tools" beside it.
  // Team, Moves and League show their screens as a second row that wraps (never a sideways scroll). Picking a league or
  // team rewrites the URL in place (no Back step); a destination is a real link (one history entry).
  import { get, paths, peek, rookiesPath, Unauthorized, decisionPaths, type Hit, type LeagueRules, type Roster, type Rookies, type Team } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { comboMove, countWords } from "../lib/combo";
  import { openPane } from "../lib/pane.svelte";
  import { prefs } from "../lib/prefs";
  import { navigate, route, setParams } from "../lib/router.svelte";
  import { tradeDeadline } from "../lib/decisions";
  import {
    BROWSE_DESTINATIONS,
    DESTINATIONS,
    destOf,
    isDynasty,
    QUICK,
    screenKeyOf,
    screensOf,
    TEAM_DESTS,
    toolOf,
    tools as toolList,
  } from "../lib/nav";
  import LeagueSwitcher, { OTHER } from "./nav/LeagueSwitcher.svelte";
  import ResearchChooser from "./nav/ResearchChooser.svelte";
  import { account, loadStatus as loadAccount } from "../lib/account.svelte"; // ---- IK-4: the ⋯ menu's Account item
  import { checkEditor, editor } from "./blog/editor.svelte"; // ---- IO-3: the ⋯ menu's Write item (editors only)
  import { isRef } from "../lib/refleague"; // ---- IM-3: the reference picker
  import ScoringPicker from "./scoring/ScoringPicker.svelte"; // ---- IN-2: the scoring choices without a league

  let {
    options,
    league,
    team,
    season = null,
    onauth,
    rosters = $bindable([]),
  }: { options: LeagueOption[]; league: string; team: number | null; season?: number | null; onauth: () => void; rosters?: Roster[] } = $props();

  $effect(() => {
    const l = league;
    if (isRef(l)) {
      rosters = []; // ---- IM-3: a reference key has no teams (the API answers needs_league)
      return;
    }
    rosters = peek<Roster[]>(paths.rosters(l)) ?? [];
    get<Roster[]>(paths.rosters(l))
      .then((r) => {
        if (league === l) rosters = r;
      })
      .catch((e) => e instanceof Unauthorized && onauth());
  });

  function pickLeague(l: string) {
    if (l === OTHER) return navigate("/leagues");
    prefs.setLeague(l);
    const t = prefs.team(l) ?? options.find((o) => o.league_id === l)?.roster_id ?? null;
    setParams({ league: l, team: t === null ? null : String(t) }); // other parameters (the position) stay
  }

  function pickTeam(t: number | null) {
    prefs.setTeam(league, t);
    setParams({ league, team: t === null ? null : String(t) });
  }

  const ctx = $derived({ league, team });
  const here = $derived(route.current.name);
  const params = $derived(route.current.params);
  const browsing = $derived(isRef(league));
  // ---- SEO-1: the public screen stands for several pages (lib/router.svelte.ts `canonical`)
  const onPath = (p: string) => route.current.path === p || route.current.path.startsWith(`${p}/`);
  const href = (path: string) => withContext(path, ctx);

  // ---- the destination on screen (lib/nav.ts); a player's page, About, a public page keep the last one lit
  const dest = $derived.by((): AnyDest | null => {
    const d = destOf(here, params, browsing, route.current.path);
    if (d) lastDest = d;
    return d ?? (here === "player" || here === "about" ? lastDest : null);
  });
  const dests = $derived(browsing ? BROWSE_DESTINATIONS : DESTINATIONS);

  // ---- the team answer (GET /api/team: the Team screen reads the same one, so it is usually cached): the league's
  // rules (type, trade deadline), the week in play and the season. Read only where it is needed (Moves: the deadline)
  // or already in the cache; never the screen's error.
  let hub = $state<Team | null>(null);
  let switcherWanted = $state(false); // the switcher was opened: its rules line wants the answer
  $effect(() => {
    const l = league;
    const t = team;
    void route.current; // a screen may have filled the cache since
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
  const deadline = $derived(tradeDeadline(rules, hub?.week ?? null));
  const seasonNow = $derived(season ?? (hub as unknown as { season?: { season?: number } } | null)?.season?.season ?? null);
  const opt = $derived(options.find((o) => o.league_id === league) ?? null);
  const dynasty = $derived(!browsing && isDynasty(rules?.league_type, opt?.scoring_label));

  // ---- the second row (Team · Moves · League) and the research strip
  const screens = $derived(screensOf(dest, { season: seasonNow, watchlist: !!account.status?.enabled, browsing }));
  const screenKey = $derived(screenKeyOf(here, params));
  const tool = $derived(toolOf(here, params, route.current.path));
  const teamName = $derived(rosters.find((r) => r.roster_id === team)?.team_name ?? opt?.team_name ?? null);
  // another manager's roster on a team screen (`?roster=<id>` other than My team): said apart from My team
  const viewing = $derived.by(() => {
    const v = Number(params.get("roster"));
    if (!Number.isInteger(v) || v <= 0 || v === team) return null;
    return rosters.find((r) => r.roster_id === v)?.team_name ?? `Team ${v}`;
  });

  // ---- the Research chooser: the class years come from the boards themselves (never a fixed year)
  let toolsOpen = $state(false);
  let researchBtn = $state<HTMLButtonElement | null>(null);
  let allToolsBtn = $state<HTMLButtonElement | null>(null);
  let opener = $state<HTMLElement | null>(null);
  let rookieYear = $state<number | null>(null);
  let classYear = $state<number | null>(null);
  function loadYears() {
    if (!browsing) {
      const rp = rookiesPath(league, team);
      const r = peek<Rookies>(rp);
      if (r) rookieYear = r.class_year ?? null;
      else
        get<Rookies>(rp)
          .then((v) => (rookieYear = v.class_year ?? null))
          .catch(() => {});
    }
    type Classes = { classes?: number[]; class_year: number | null };
    const full = peek<Classes>("/api/prospects");
    const pick = (v: Classes) => (classYear = v.classes?.[0] ?? v.class_year ?? null);
    if (full) pick(full);
    else
      get<Classes>("/api/prospects?position=TE") // the smallest answer that names the classes
        .then(pick)
        .catch(() => {});
  }
  function openTools(from: HTMLElement | null) {
    opener = from;
    loadYears();
    toolsOpen = true;
  }
  const allTools = $derived(toolList({ rookies: rookieYear, prospects: classYear }, seasonNow).filter((t) => !t.needsTeam || (!browsing && team !== null)));
  const quick = $derived(browsing ? [] : QUICK[dynasty ? "dynasty" : "redraft"]);
  const toolLabel = $derived(allTools.find((t) => t.key === tool)?.label ?? null);
  // a class's own screen names its year in the strip (the screen's answer is usually in the cache already)
  $effect(() => {
    if (dest === "research" && (tool === "rookies" || tool === "prospects")) loadYears();
  });

  // ---- the search field: a player's name → the research pane
  let q = $state("");
  let hits = $state<Hit[]>([]);
  let searched = $state("");
  let searchOpen = $state(false); // under 1280 px the field opens from the magnifier
  let input = $state<HTMLInputElement | null>(null);
  let magnifier = $state<HTMLButtonElement | null>(null);
  let active = $state(0); // the hit the arrows are on (Enter opens it)
  let timer: ReturnType<typeof setTimeout> | undefined;

  function onInput() {
    clearTimeout(timer);
    const text = q.trim();
    if (text.length < 2) {
      hits = [];
      searched = "";
      return;
    }
    const l = league;
    timer = setTimeout(() => {
      get<Hit[]>(paths.search(l, text))
        .then((h) => {
          if (q.trim() !== text) return;
          hits = h;
          active = 0;
          searched = text;
        })
        .catch((e) => e instanceof Unauthorized && onauth());
    }, 150);
  }

  function clearSearch() {
    q = "";
    hits = [];
    searched = "";
    searchOpen = false;
  }

  // Escape / Cancel: under 1280 px the field goes, so focus goes back to the magnifier that opened it
  function leaveSearch() {
    const back = searchOpen;
    clearSearch();
    if (back) requestAnimationFrame(() => magnifier?.focus());
  }

  function searchKeys(e: KeyboardEvent) {
    const to = comboMove(e, active, hits.length);
    if (to !== null) {
      e.preventDefault();
      active = to;
      document.getElementById(`ll-search-${to}`)?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" && hits[active]) pick(hits[active]);
  }

  function pick(h: Hit) {
    clearSearch();
    input?.blur();
    openPane(h.gsis_id, { from: "search", context: { name: h.player_name } });
  }

  function openSearch() {
    searchOpen = true;
    requestAnimationFrame(() => input?.focus());
  }

  // ---- the overflow menu (⋯)
  let menuOpen = $state(false);
  let menuBox = $state<HTMLElement | null>(null);
  let menuBtn = $state<HTMLButtonElement | null>(null);
  $effect(() => void loadAccount()); // ---- IK-4: asked once per page load (lib/account.svelte.ts); quiet when off
  $effect(() => void (account.status?.signed_in && account.me ? checkEditor() : null)); // ---- IO-3: the Write entry
  $effect(() => {
    void route.current;
    menuOpen = false;
  });
</script>

<svelte:window
  onkeydown={(e) => {
    if (e.key === "Escape") {
      if (menuOpen && menuBox?.contains(document.activeElement)) menuBtn?.focus();
      menuOpen = false;
      if (searchOpen || searched) leaveSearch();
    }
  }}
  onclick={(e) => {
    if (menuOpen && !menuBox?.contains(e.target as Node)) menuOpen = false;
  }}
/>

{#snippet icon(key: string)}
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    {#if key === "home"}
      <path d="M3 11l9-8 9 8" /><path d="M5 10v10h14V10" />
    {:else if key === "week"}
      <rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" />
    {:else if key === "team"}
      <circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.4c1.8.8 3 2.8 3 5.6" />
    {:else if key === "moves" || key === "trades"}
      <path d="M4 8h13l-3-3M20 16H7l3 3" />
    {:else if key === "rankings"}
      <path d="M9 6h11M9 12h11M9 18h11" /><path d="M4 6h.01M4 12h.01M4 18h.01" stroke-width="3" />
    {:else if key === "research"}
      <rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" />
    {:else if key === "league"}
      <path d="M8 21h8M12 17v4" /><path d="M7 4h10v5a5 5 0 0 1-10 0V4z" /><path d="M7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3" />
    {:else if key === "search"}
      <circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" />
    {:else}
      <circle cx="5" cy="12" r="1.5" /><circle cx="12" cy="12" r="1.5" /><circle cx="19" cy="12" r="1.5" />
    {/if}
  </svg>
{/snippet}

<header class="border-b border-line bg-surface pt-[env(safe-area-inset-top)]" data-testid="top-bar">
  <div class="relative mx-auto flex max-w-content items-center gap-2 px-gutter max-[359px]:gap-1 py-2 wide:gap-3 wide:py-2.5">
    <!-- the wordmark: the mark at every width, the name from 1280 px -->
    <a href={href("/")} class="order-1 flex shrink-0 items-center gap-1.5 rounded-md text-sm font-extrabold tracking-tight uppercase focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus" aria-label="{APP_MARK} {APP_NAME}, {browsing ? 'home' : 'my week'}">
      <span class="grid h-8 w-8 place-items-center rounded-md bg-accent text-[11px] font-black text-on-accent">{APP_MARK}</span>
      <span class="ll-display hidden text-base xl:inline normal-case">{APP_NAME}</span>
    </a>

    <!-- the primary destinations: the bottom bar on a phone (equal cells, labels always whole), inline from 1024 px -->
    <nav
      class="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] wide:static wide:z-auto wide:order-2 wide:gap-1 wide:border-0 wide:bg-transparent wide:p-0"
      aria-label="Main"
      data-testid="tabs"
    >
      {#each dests as d (d.key)}
        {@const on = dest === d.key}
        {@const cls = `flex h-[var(--ll-bar-h)] min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-0.5 text-[11px] font-semibold focus-visible:outline-3 focus-visible:-outline-offset-3 focus-visible:outline-focus wide:h-10 wide:flex-none wide:flex-row wide:gap-0 wide:rounded-md wide:px-3.5 wide:text-sm wide:font-bold wide:focus-visible:outline-offset-2 ${
          on ? "text-accent wide:bg-accent wide:text-on-accent" : "text-ink-3 hover:text-ink wide:text-ink-2 wide:hover:bg-raised"
        }`}
        {#if d.key === "research"}
          <!-- Research opens the chooser (the page stays under it until a tool is picked) -->
          <button
            type="button"
            bind:this={researchBtn}
            class={cls}
            aria-haspopup="dialog"
            aria-expanded={toolsOpen}
            aria-current={on ? "page" : undefined}
            onclick={() => (toolsOpen ? null : openTools(researchBtn))}
            data-dest={d.key}
            data-testid={d.testid}
          >
            <span class="wide:hidden">{@render icon(d.key)}</span>
            <span class="max-w-full whitespace-nowrap" data-label>{d.label}</span>
          </button>
        {:else}
          <a href={href(d.path)} class={cls} aria-current={on ? "page" : undefined} data-dest={d.key} data-testid={d.testid}>
            <span class="wide:hidden">{@render icon(d.key)}</span>
            <span class="max-w-full whitespace-nowrap" data-label>{d.label}</span>
          </a>
        {/if}
      {/each}
    </nav>

    <ResearchChooser bind:open={toolsOpen} tools={allTools} {quick} current={tool} {href} {opener} />

    <!-- the search field: always open from 1280 px; a magnifier under that (the field then covers the bar's row) -->
    <button
      type="button"
      class="order-4 grid h-11 w-11 shrink-0 place-items-center rounded-md text-ink-2 hover:bg-raised hover:text-ink focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus xl:hidden"
      aria-label="Find a player"
      bind:this={magnifier}
      onclick={openSearch}
      data-testid="search-open">{@render icon("search")}</button
    >
    <div
      class="{searchOpen
        ? 'absolute inset-x-0 top-0 z-40 flex h-full items-center gap-2 bg-surface px-4'
        : 'hidden'} xl:relative xl:order-3 xl:z-auto xl:ml-auto xl:flex xl:h-auto xl:w-52 xl:shrink-0 xl:bg-transparent xl:px-0"
      data-testid="search-box"
    >
      <label class="sr-only" for="ll-search">Find a player</label>
      <input
        id="ll-search"
        bind:this={input}
        class="ll-input min-w-0 flex-1 py-1.5 text-sm"
        type="search"
        placeholder="Search players"
        autocomplete="off"
        enterkeyhint="search"
        bind:value={q}
        oninput={onInput}
        onkeydown={searchKeys}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={hits.length > 0}
        aria-controls="ll-search-hits"
        aria-activedescendant={hits.length ? `ll-search-${active}` : undefined}
        data-testid="search"
      />
      {#if searchOpen}
        <button type="button" class="min-h-11 shrink-0 px-1 text-sm font-semibold text-accent xl:hidden" onclick={leaveSearch} data-testid="search-cancel">Cancel</button>
      {/if}
      <span class="sr-only" role="status" data-testid="search-status">{searched ? countWords(hits.length) : ""}</span>
      {#if searched}
        <div
          class="absolute top-full right-4 left-4 z-40 max-h-[60vh] overflow-y-auto rounded-lg border border-line bg-surface shadow-lg xl:right-auto xl:left-0 xl:w-80"
          data-testid="search-results"
        >
          {#if hits.length === 0}
            <p class="p-3 text-sm text-ink-3">No QB, RB, WR, TE or K named like “{searched}” in this season's pool.</p>
          {/if}
          <ul id="ll-search-hits" role="listbox" aria-label="Players">
            {#each hits as h, ix (`${h.gsis_id}#${ix}`)}
              <li role="presentation">
                <a
                  id={`ll-search-${ix}`}
                  role="option"
                  aria-selected={ix === active}
                  tabindex="-1"
                  class="block min-h-11 px-3 py-2.5 text-base hover:bg-raised {ix === active ? 'bg-accent-soft' : ''}"
                  href={withContext(`/player/${h.gsis_id}`, ctx)}
                  onclick={(e) => {
                    e.preventDefault();
                    pick(h);
                  }}
                  data-testid="search-hit">{h.label}</a
                >
              </li>
            {/each}
          </ul>
        </div>
      {/if}
    </div>

    <!-- the league switcher: the league's name over its format; open, the team, the league and its rules in full -->
    <div class="order-3 flex min-w-0 flex-1 wide:ml-auto wide:w-[20rem] wide:flex-none xl:order-4 xl:ml-0 xl:w-[18rem]">
      {#if browsing}
        <!-- ---- IN-2: browsing without a league — the scoring picker ("Half PPR ▾") and the way in -->
        <ScoringPicker {league} />
      {:else}
        <LeagueSwitcher
          leagues={options}
          {league}
          {rosters}
          {team}
          {rules}
          {dynasty}
          leagueHref={href("/league")}
          onleague={pickLeague}
          onteam={pickTeam}
          onopen={() => (switcherWanted = true)}
        />
      {/if}
    </div>

    <!-- the overflow menu (a disclosure: a list of links the Tab key walks, never an ARIA menu): About the numbers, other leagues, the account, the public site -->
    <div
      class="relative order-5 shrink-0"
      bind:this={menuBox}
      onfocusout={(e) => {
        if (e.relatedTarget && !menuBox?.contains(e.relatedTarget as Node)) menuOpen = false; // tabbed out of it
      }}
    >
      <button
        type="button"
        bind:this={menuBtn}
        class="grid h-11 w-11 place-items-center rounded-md text-ink-2 hover:bg-raised hover:text-ink focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus {here === 'about' ? 'text-accent' : ''}"
        aria-label="More"
        aria-expanded={menuOpen}
        aria-controls="ll-more"
        onclick={() => (menuOpen = !menuOpen)}
        data-testid="overflow">{@render icon("more")}</button
      >
      <div class="{menuOpen ? '' : 'hidden'} absolute top-full right-0 z-40 mt-1 max-h-[calc(100dvh-var(--ll-bar-h)-4.5rem)] w-60 overflow-y-auto overscroll-contain rounded-lg border border-line bg-surface shadow-lg wide:max-h-[calc(100dvh-4.5rem)]" id="ll-more" data-testid="overflow-menu">
        <a
          href={href("/about")}
         
          class="block min-h-11 px-3 py-3 text-base hover:bg-raised {here === 'about' ? 'font-semibold text-accent' : ''}"
          aria-current={here === "about" ? "page" : undefined}
          data-testid="menu-about">About the numbers</a
        >
        <a href="/leagues" class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised" data-testid="menu-leagues">Other leagues</a>
        <!-- ---- IK-4: the account (only when the server has accounts on) -->
        {#if account.status?.enabled}
          <a href="/account" class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised" data-testid="menu-account"
            >{account.status.signed_in ? "Your account" : "Sign in to save your leagues"}</a
          >
        {/if}
        <!-- ---- IL-5: the watchlist (accounts on; signed out it says how to start one) -->
        {#if account.status?.enabled}
          <a
            href={href("/watchlist")}
           
            class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'watchlist' ? 'font-semibold text-accent' : ''}"
            aria-current={here === "watchlist" ? "page" : undefined}
            data-testid="menu-watchlist">Watchlist</a
          >
        {/if}
        <!-- ---- IN-1 (Wave I-N): the home page and the blog -->
        <a href={href("/home")} class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'home' ? 'font-semibold text-accent' : ''}" data-testid="menu-home">Home</a>
        <a href="/blog" class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'blog' || here === 'post' ? 'font-semibold text-accent' : ''}" data-testid="menu-blog">Blog</a>
        <!-- ---- SEO-1: the public pages (research studies and their datasets; NFL player stats). ISAF nav: "Public research",
             apart from the league's Research tools -->
        <a href="/research" class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'public' && onPath('/research') ? 'font-semibold text-accent' : ''}" aria-current={here === "public" && onPath("/research") ? "page" : undefined} data-testid="menu-research">Public research</a>
        <a href="/nfl" class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'public' && onPath('/nfl') ? 'font-semibold text-accent' : ''}" aria-current={here === "public" && onPath("/nfl") ? "page" : undefined} data-testid="menu-nfl">NFL stats</a>
        <!-- ---- IX-5: DFS left the tabs; its route is unchanged -->
        <a href={href("/dfs")} class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'dfs' ? 'font-semibold text-accent' : ''}" aria-current={here === "dfs" ? "page" : undefined} data-testid="menu-dfs">DFS</a>
        <!-- ---- IO-3: the blog's editor — only for an account the server lists as an editor -->
        {#if editor.on}<a href="/blog/new" class="block min-h-11 border-t border-line px-3 py-3 text-base hover:bg-raised {here === 'write' ? 'font-semibold text-accent' : ''}" data-testid="menu-write">Write</a>{/if}
      </div>
    </div>
  </div>

  {#if screens.length}
    <!-- the destination's screens (Team · Moves · League): one row that wraps (never a sideways scroll) -->
    <div class="mx-auto flex max-w-content flex-wrap items-center gap-x-3 gap-y-2 px-gutter pb-2">
      <!-- a phone: equal cells in one row (a long label takes two lines inside its cell, never a sideways scroll) -->
      <nav
        class="grid w-full auto-cols-fr grid-flow-col gap-1.5 wide:flex wide:w-auto wide:flex-wrap wide:items-center wide:gap-2"
        aria-label={dests.find((d) => d.key === dest)?.label ?? "Screens"}
        data-testid="subtabs"
      >
        {#each screens as s (s.key)}
          {@const lit = screenKey === s.key}
          {@const sim = dest === "moves" && !!deadline?.passed && (s.key === "trades" || s.key === "trade-calc")}
          <a
            href={href(s.path)}
            class="inline-flex min-h-11 min-w-0 flex-col items-center justify-center rounded-md border px-1.5 text-center text-[13px] leading-tight font-semibold focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus wide:min-h-9 wide:flex-row wide:gap-1.5 wide:px-3.5 wide:text-sm {lit
              ? 'border-accent bg-accent-soft text-ink'
              : 'border-line-strong bg-page text-ink-2 hover:border-accent hover:text-ink'}"
            aria-current={lit ? "page" : undefined}
            aria-label={sim ? `${s.label} (simulation: trades closed after Week ${deadline?.week})` : undefined}
            data-testid={`sub-${s.key}`}
            ><span>{s.label}</span>{#if sim}<span
                class="text-[10px] font-bold tracking-wide text-ink-3 uppercase"
                title="Trades closed after Week {deadline?.week}: the trade tools simulate deals"
                data-testid={s.key === "trades" ? "moves-sim" : undefined}>Simulation</span
              >{/if}</a
          >
        {/each}
      </nav>
      {#if !browsing && dest && TEAM_DESTS.has(dest) && teamName}
        <p class="ml-auto min-w-0 truncate text-sm text-ink-2" data-testid="context-team">
          {#if viewing && here === "team"}
            Viewing <span class="font-semibold text-ink">{viewing}</span> · My team: {teamName}
          {:else}
            My team: <span class="font-semibold text-ink">{teamName}</span>
          {/if}
        </p>
      {/if}
    </div>
  {:else if dest === "research" && tool}
    <!-- a research screen: the tool on screen and every tool one tap away -->
    <div class="mx-auto flex max-w-content items-center gap-2 px-gutter pb-2" data-testid="tool-strip">
      <span class="ll-label shrink-0 max-[429px]:sr-only">Research</span>
      <span
        class="inline-flex min-h-9 min-w-0 items-center py-1 leading-tight rounded-md border border-accent bg-accent-soft px-3 text-sm font-semibold text-ink"
        aria-current="page"
        data-testid={`sub-${tool}`}>{toolLabel}</span
      >
      <button
        type="button"
        bind:this={allToolsBtn}
        class="ml-auto inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-md border border-line-strong bg-page px-3.5 text-sm font-semibold text-ink-2 hover:border-accent hover:text-ink focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus wide:min-h-9"
        aria-haspopup="dialog"
        aria-expanded={toolsOpen}
        onclick={() => openTools(allToolsBtn)}
        data-testid="all-tools">{@render icon("research")}<span>All tools</span></button
      >
    </div>
  {/if}
</header>
