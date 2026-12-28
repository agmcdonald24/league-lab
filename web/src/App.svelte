<script lang="ts">
  import { APP_NAME } from "./lib/brand";
  import { onMount } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { drawer } from "./lib/player-drawer.svelte";
  import { focusNewScreen, focusMain } from "./lib/focus";
  import { ApiError, clearCache, forget, get, paths, Unauthorized, type League, type Roster, type Status, type UserLeagues } from "./lib/api";
  import { leagueOptions, type LeagueOption } from "./lib/leagues";
  import { leagueNames } from "./lib/names.svelte";
  import { prefs } from "./lib/prefs";
  import { interceptLinks, navigate, route, setParams } from "./lib/router.svelte";
  import Login from "./components/Login.svelte";
  import ErrorCard from "./components/ErrorCard.svelte"; // ---- IH-1
  import { failureOf, type Failure } from "./lib/remote.svelte"; // ---- IH-1
  import PlayerPane from "./components/PlayerPane.svelte";
  import { withContext } from "./lib/md";
  import { platformOf } from "./lib/providers"; // PO 2026-10-05: Yahoo's attribution line under a Yahoo league's screens
  import TopBar from "./components/TopBar.svelte";
  import { destOf } from "./lib/nav"; // ---- ISAF nav: the one route → destination map
  import { ui } from "./lib/ui.svelte"; // ---- UX-1: the redesign's flag (docs/UX_OVERHAUL.md)
  import { isNextPage, nextPage } from "./lib/next/pages";
  let nextBarChunk: Promise<typeof import("./components/next/NextBar.svelte")> | null = null;
  const nextBar = () => (nextBarChunk ??= import("./components/next/NextBar.svelte"));
  // ---- end UX-1
  import LeaguesPage from "./routes/Leagues.svelte";
  import MyWeekPage from "./routes/MyWeek.svelte";
  import PlayerPage from "./routes/Player.svelte";
  import RosPage from "./routes/Ros.svelte";
  // ---- IK-4: the account (sign in by email, the saved leagues) loads on first use, like About
  let accountPage: ReturnType<typeof loadAccountPage> | null = null;
  const loadAccountPage = () => import("./routes/Account.svelte");
  const accountChunk = () => (accountPage ??= loadAccountPage());
  // ---- G4 decisions: the four screens, each loaded on first use (src/lib/decisionPages.ts)
  import { decisionPage, isDecision } from "./lib/decisionPages";
  import { countView } from "./lib/usage"; // ---- U-1: usage tracking (one count per screen view)
  import { pause as gaPause, screenView, trackLogin } from "./lib/analytics"; // ---- INF-1: Google Analytics
  import { INVITE_WORDS, isRef, NEEDS_LEAGUE, REF_DEFAULT, refScoringLabel } from "./lib/refleague"; // ---- IM-3: no league
  import { normPath } from "./lib/ssr"; // ---- ISAF build review §2: the tab title (lib/title.svelte.ts)
  import { pageTitle, routeTitle, serverTitle, SETUP_TITLE } from "./lib/title.svelte";
  // ---- IN-1 (Wave I-N): the home page (in the first bundle: it is a stranger's first screen) and the blog (its chunk)
  import HomePage from "./routes/Home.svelte";
  const loadBlog = () => import("./routes/Blog.svelte");
  let blogChunk: ReturnType<typeof loadBlog> | null = null;
  const blogPage = () => (blogChunk ??= loadBlog());
  // ---- end IN-1
  // ---- SEO-1: a public page the app has no screen for (the server's page in the frame; its own chunk)
  const loadPublic = () => import("./routes/PublicPage.svelte");
  let publicChunk: ReturnType<typeof loadPublic> | null = null;
  const publicPage = () => (publicChunk ??= loadPublic());
  // ---- IO-3 (Wave I-O): the blog's editor (its own chunk; only an editor gets past its first call)
  const loadEditor = () => import("./routes/BlogEditor.svelte");
  let editorChunk: ReturnType<typeof loadEditor> | null = null;
  const editorPage = () => (editorChunk ??= loadEditor());
  // ---- end IO-3
  // the research screens and About load on first use (their own chunks): My Week's first screen stays small
  const LAZY = {
    trends: () => import("./routes/Trends.svelte"),
    matchups: () => import("./routes/Matchups.svelte"),
    players: () => import("./routes/Players.svelte"),
    receivers: () => import("./routes/Receivers.svelte"),
    compare: () => import("./routes/CompareMode.svelte"),
    about: () => import("./routes/About.svelte"),
    watchlist: () => import("./routes/Watchlist.svelte"), // ---- IL-5: the watchlist, in the league frame (the drawer)
    dfs: () => import("./routes/Dfs.svelte"), // ---- IM-5: DFS (in the frame with a league; alone without one, below)
    rankings: () => import("./routes/Rankings.svelte"), // ---- IP-2: the rankings for everyone (in the frame; Half PPR without a league)
    draft: () => import("./routes/Draft.svelte"), // ---- DY-1 (Iteration 39): the draft history and each manager's tendencies
  dynasty: () => import("./routes/Dynasty.svelte"), // ---- DY-3: dynasty values from DynastyProcess
  rookies: () => import("./routes/Rookies.svelte"), // ---- DY-5: the dynasty rookie board
  prospects: () => import("./routes/Prospects.svelte"), // ---- DY-7: our prospect board
  recap: () => import("./routes/Recap.svelte"), // ---- DY-2: the season recap
  film: () => import("./routes/Film.svelte"), // ---- DY-8b: the Film Room
  } as const;
  type LazyName = keyof typeof LAZY;
  const isLazy = (n: string): n is LazyName => n in LAZY;
  // ---- II-2 (Wave I-I): one promise per screen — a new import() promise on every route change (the drawer's
  // `?pane=`, a filter) re-mounted the screen and lost its state (a "Show all", the pick, the focused name)
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a plain cache, never observed
  const lazyLoaded = new Map<LazyName, ReturnType<(typeof LAZY)[LazyName]>>();
  const lazy = (n: LazyName) => lazyLoaded.get(n) ?? lazyLoaded.set(n, LAZY[n]()).get(n)!;
  // ---- end II-2

  let phase = $state<"loading" | "login" | "ready" | "error">("loading");
  let house = $state<League[]>([]);
  // the user's leagues (sign in with a Sleeper username): remembered on this phone, refreshed in the background
  let mine = $state<UserLeagues | null>(prefs.userLeagues());
  let status = $state<Status | null>(null);
  let failure = $state<Failure | null>(null); // ---- IH-1: the boot's failure as a kind (the API down: a card, Try again)
  // ---- IH-1: a 401 after this browser was signed in (the cookie expired, the password changed) says so on the
  // password screen; a first visit sees the plain screen. "Signed in before" = the app was on screen in this tab, or
  // a league was picked on this browser (only possible once signed in).
  const SIGNED_OUT = "Signed out — sign in again.";
  let loginNotice = $state<string | null>(null);
  function toLogin() {
    loginNotice = phase === "ready" || prefs.league() !== null ? SIGNED_OUT : null;
    phase = "login";
  }
  // the status line (the stale banner, the footer) is read again when the app comes back to the screen after 10
  // minutes away, and every 15 minutes while it stays on screen: a phone or a desktop tab that kept the app open
  // overnight must not show yesterday's "fresh"
  let statusAt = 0;
  function loadStatus(force = false) {
    if (!force && Date.now() - statusAt < 10 * 60_000) return;
    statusAt = Date.now();
    if (force) forget(paths.status());
    get<Status>(paths.status())
      .then((s) => (status = s))
      .catch(() => {});
  }
  // ---- end IH-1

  const r = $derived(route.current);
  // ---- ISAF build review §2: the tab's title on every route change — a screen's own (a profile, a post, a player), else
  // the server's for the public path it rendered, else the route's default (lib/title.svelte.ts)
  $effect(() => {
    document.title = setup ? SETUP_TITLE : pageTitle() ?? serverTitle(normPath(r.path), r.params) ?? routeTitle(r.name, r.params);
  });
  // under 1024 px the player pane covers the screen: the bar and the screen behind it take no focus and no taps until it
  // closes (PlayerPane has the dialog's half); from 1024 px it is a panel beside a live screen
  const wide = new MediaQuery("min-width: 64rem");
  const covered = $derived(!!drawer.key && !wide.current);
  // a link inside a screen takes the focused element away with the old screen: the new one's heading gets the focus
  let shownPath: string | null = null;
  $effect(() => {
    const p = r.path;
    const moved = shownPath !== null && shownPath !== p;
    shownPath = p;
    if (moved) return focusNewScreen();
  });
  // ---- IN-1: the screens anyone opens without a league — the home, the blog, a post: in the frame (the tabs, the search,
  // the drawer) on the league in the URL or remembered, else on the reference league (Half PPR)
  // ---- SEO-1: + the public pages and the screens their canonical paths open (Dynasty, Rookies, Prospects: a search
  // result lands there, and a chip moves to the screen's own path): at once, on the reference league without one
  // + a player's page, the research screens, the trade calculator and About: they are in the sitemap or linked from the
  // public pages, so a visitor (or a crawler running the app) sees the page, not the setup screen. The URL stays as it was
  // opened, and the reference league is never remembered. The screens that need a team keep the setup (NEEDS_LEAGUE).
  const PUBLIC_DOORS: readonly string[] = ["public", "dynasty", "rookies", "prospects", "film", "player", "players", "receivers", "compare", "trends", "trade-calc", "about", "notfound"]; // ---- DY-8b: + film
  const openDoor = $derived(r.name === "home" || r.name === "blog" || r.name === "post" || r.name === "write" || PUBLIC_DOORS.includes(r.name)); // ---- IO-3: + write

  // ---- IN-5 (Wave I-N): the boundaries below (a render error shows ErrorCard, never a blank screen) start again when
  // the screen changes (another tab, another player): a boundary that failed leaves its reset here
  const resets: Record<"app" | "screen", (() => void) | null> = { app: null, screen: null };
  function crashed(e: unknown, reset: () => void, where: "app" | "screen") {
    console.error(e);
    resets[where] = reset;
  }
  $effect(() => {
    void `${r.name}|${r.gsis ?? ""}`;
    for (const k of ["app", "screen"] as const) {
      const f = resets[k];
      resets[k] = null;
      f?.();
    }
  });
  // ---- end IN-5

  // league: the URL's (a shared link: ANY Sleeper league, the API serves it on demand), else the one picked on this
  // phone. None → the sign-in screen (a Sleeper username → the league picker).
  const league = $derived(r.params.get("league") || prefs.league() || null);
  const frameLeague = $derived(league ?? REF_DEFAULT); // ---- IN-1: the frame without a league (the home, the blog)
  const options = $derived<LeagueOption[]>(leagueOptions(mine, house, league, leagueNames));
  // ---- ISAF nav: the league's season (My Team Film opens on it): the user's list, else the house leagues' (unknown: none)
  const season = $derived<number | null>(
    (league && (mine?.leagues.find((l) => l.league_id === league)?.season ?? house.find((l) => l.league_id === league)?.season)) || null,
  );
  // the foot's "About the numbers" under the screens that were My Team's (Week, Season, Team, League)
  const MYTEAM_FOOT: ReadonlySet<string> = new Set(["week", "ros", "team", "league"]);
  // team: the URL's (it belongs to the URL's league), else the one picked in this league on this phone, else the
  // user's own team in that league (pre-selected from the username's league list).
  const team = $derived.by(() => {
    if (!league || isRef(league)) return null; // ---- IM-3: a reference key has no teams
    const t = r.params.get("team");
    const urlLeague = r.params.get("league");
    if (t && /^\d+$/.test(t) && (!urlLeague || urlLeague === league)) return Number(t);
    return prefs.team(league) ?? mine?.leagues.find((l) => l.league_id === league)?.roster_id ?? null;
  });

  // ---- IM-3 + IM-5 (/dfs), IN-3 (/matchups), IP-2 (/rankings): with no league at all → the same screen on the reference
  // league, written in the URL (a shared link opens for anyone)
  const REF_IN_URL: readonly string[] = ["dfs", "matchups", "rankings"];
  $effect(() => {
    if (phase === "ready" && REF_IN_URL.includes(r.name) && !league) setParams({ league: REF_DEFAULT });
  });
  // the setup screen stands in for a screen that needs a league (My Week, Team, Waivers …)
  const setup = $derived(!league && !openDoor && !REF_IN_URL.includes(r.name) && r.name !== "leagues" && r.name !== "account");

  // remember the pick, once the league is known to exist: its rosters are read first (the bar reads the same answer), so
  // a link to a league or a team that is not there never becomes this device's own. A league that cannot be read just now
  // is not remembered either; what the device had stays.
  const holdsPick = $derived(phase === "ready" && !!league && !["leagues", "player", "account", "notfound"].includes(r.name)); // ---- IK-4: account
  let known = $state<{ league: string; teams: number[] } | null>(null);
  $effect(() => {
    const l = league;
    if (!holdsPick || !l || isRef(l)) return; // ---- IM-3: a reference key (`ref:half`) is never a remembered league
    get<Roster[]>(paths.rosters(l))
      .then((rows) => (known = { league: l, teams: rows.map((x) => x.roster_id) }))
      .catch((e) => {
        // the platform says there is no such league: one remembered from an old link is let go
        const gone = e instanceof ApiError && e.status === 404 && (e.body as { code?: string } | null)?.code === "sleeper_league_unknown";
        if (gone && prefs.league() === l) prefs.forgetLeague(l);
      });
  });
  $effect(() => {
    if (!holdsPick || !league || known?.league !== league) return;
    prefs.setLeague(league);
    if (!known.teams.length) return;
    let mineHere = prefs.team(league);
    if (mineHere !== null && !known.teams.includes(mineHere)) {
      // remembered from an old link, and not a team of this league
      prefs.setTeam(league, null);
      if (r.params.get("team") === String(mineHere)) return setParams({ team: null });
      mineHere = null;
    }
    // the first team seen here is remembered; a link to another team shows it for the visit and changes nothing (My team
    // changes in the switcher and on the setup screen)
    const own = mine?.leagues.find((l) => l.league_id === league)?.roster_id ?? null;
    if (mineHere === null && team !== null && known.teams.includes(team) && (own === null || own === team)) prefs.setTeam(league, team);
  });
  // keep the URL shareable (replace: no extra Back step)
  $effect(() => {
    if (!holdsPick || !league) return;
    const want = { league, team: team === null ? null : String(team) };
    if (r.params.get("league") !== want.league || r.params.get("team") !== want.team) setParams(want);
  });

  // ---- U-1: count the screen on screen (route, league, team) once signed in; never blocks rendering (lib/usage.ts)
  const screenName = $derived(league || openDoor ? r.name : "leagues"); // ---- IN-1: home / blog / post are their own
  $effect(() => void (phase === "ready" && countView(screenName, league, team)));
  // ---- INF-1: Google Analytics beside it (lib/analytics.ts: page_view, screen_view, ids only); silent on the sign-in screen
  // IN-1: a post's page view carries its own path (/blog/<slug>): one page_view per post
  $effect(() => {
    gaPause(phase === "login");
    void r.slug; // ---- IN-1: a post to another post is a new page (the same screen name)
    void r.path; // ---- SEO-1: so is one public page to another
    if (phase === "ready") screenView(screenName, league, team);
  });

  // ---- II-3: /receivers is the Stats screen's WR / TE preset now (old links and bookmarks land there, league and team
  // kept); the receivers' role cards stay at /receivers?view=cards
  $effect(() => {
    if (r.name !== "receivers" || r.params.get("view") === "cards") return;
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for the redirect, never observed
    const qs = new URLSearchParams(r.params);
    qs.set("position", "WRTE");
    for (const k of ["limit", "context", "weeks", "players"]) qs.delete(k);
    navigate(`/players?${qs.toString()}`, { replace: true });
  });

  async function boot() {
    try {
      house = await get<League[]>(paths.leagues());
      phase = "ready";
      loadStatus(true); // ---- IH-1
      refreshMine();
    } catch (e) {
      if (e instanceof Unauthorized) toLogin(); // ---- IH-1
      else {
        phase = "error";
        failure = failureOf(e); // ---- IH-1
      }
    }
  }

  /** Re-read the remembered user's leagues (a new league this season, a renamed team). Quiet on failure. */
  function refreshMine() {
    const u = prefs.user();
    if (!u) return;
    get<UserLeagues>(paths.userLeagues(u))
      .then((v) => {
        mine = v;
        prefs.setUserLeagues(v);
      })
      .catch((e) => {
        if (e instanceof Unauthorized) toLogin(); // ---- IH-1
        else if (e instanceof ApiError && e.status === 404) {
          prefs.forgetUser();
          mine = null;
        }
      });
  }

  function signedInUser(v: UserLeagues | null) {
    mine = v;
  }

  function needLogin() {
    toLogin(); // ---- IH-1: "Signed out — sign in again" when the cookie expired mid-session
  }

  function signedIn() {
    trackLogin(); // ---- INF-1: GA `login` (the password was accepted; nothing about it is sent)
    clearCache();
    phase = "loading";
    boot();
  }

  onMount(() => {
    boot();
    // ---- IH-1: back on screen after a while → the status line again (the stale banner)
    const onVisible = () => document.visibilityState === "visible" && phase === "ready" && loadStatus();
    document.addEventListener("visibilitychange", onVisible);
    const every = setInterval(onVisible, 15 * 60_000); // a tab that stays on screen all day (a desktop)
    const stop = interceptLinks(document.body);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      clearInterval(every);
      stop();
    };
  });
</script>

<!-- ---- IN-5: a render error anywhere shows ErrorCard ("This screen hit a problem" + Reload), never a blank page; the
     screens in the league frame have their own boundary below (the bar stays) -->
<svelte:boundary onerror={(e, reset) => crashed(e, reset, "app")}>
{#snippet failed()}<div class="mx-auto max-w-xl p-4" data-testid="app-crashed"><ErrorCard crashed={r.name} /></div>{/snippet}
<!-- ---- end IN-5 -->
{#if phase === "login"}
  <Login onok={signedIn} notice={loginNotice} />
{:else if phase === "error"}
  <!-- ---- IH-1: the API down at the first screen: a plain card with Try again (ErrorCard) -->
  <div class="mx-auto max-w-xl p-4" data-testid="boot-error">
    <ErrorCard failure={failure ?? { kind: "down", status: null, words: `Cannot reach ${APP_NAME} right now. Try again in a minute.` }} onretry={signedIn} />
  </div>
{:else if phase === "loading" && !league && !openDoor}<!-- IN-1: the home and the blog render at once -->
  <div class="mx-auto max-w-xl p-4"><div class="ll-skel h-40" role="status"><span class="sr-only">Loading…</span></div></div>
{:else if r.name === "account"}
  <!-- ---- IK-4: the account, outside the league frame like the setup screen -->
  {#await accountChunk()}
    <div class="mx-auto max-w-xl p-4"><div class="ll-skel h-40" role="status"><span class="sr-only">Loading…</span></div></div>
  {:then m}
    <m.default current={league} onauth={needLogin} />
  {/await}
<!-- ---- IM-5 + IM-3 (the PO's merge): DFS needs no league — without one it opens in the frame on the reference
     league (Half PPR), so the tabs stay and a player's name opens his card; the effect below writes the URL -->
<!-- ---- IP-2, IN-3: /rankings and /matchups the same way -->
{:else if REF_IN_URL.includes(r.name) && !league}
  <div class="mx-auto max-w-xl p-4"><div class="ll-skel h-40" role="status"><span class="sr-only">Loading…</span></div></div>
<!-- ---- end IM-5 -->
{:else if r.name === "leagues" || (!league && !openDoor)}<!-- IN-1: the home / blog without a league stay in the frame -->
  <LeaguesPage {mine} current={league} onuser={signedInUser} onauth={needLogin} />
{:else}
  {@const league = frameLeague}<!-- IN-1: the frame's league (the reference league on the home / blog without one) -->
  <!-- the league's screens: one bar (picker + tabs + search), then the screen, the research pane beside it (1024 px+) or
       over it (a phone). IB-1: a player's page sits in the same frame (the tab bar stays). -->
  <div inert={covered}>
    <a class="ll-skip" href="#content" onclick={(e) => (e.preventDefault(), focusMain())} data-testid="skip">Skip to content</a>
    {#if ui.next}
      <!-- ---- UX-1: the redesign's bar (its own chunk; the placeholder keeps its height) -->
      {#await nextBar()}<div class="h-[58px] border-b border-line bg-sunken wide:h-[70px]"></div>{:then m}<m.default {options} {league} {team} {season} onauth={needLogin} />{/await}
    {:else}
      <TopBar {options} {league} {team} {season} onauth={needLogin} />
    {/if}
  </div>
  <div class="wide:flex wide:items-start">
    <div class="ll-under-bar mx-auto w-full max-w-content min-w-0 px-gutter pt-3 wide:flex-1 wide:pt-6" inert={covered} data-section={destOf(r.name, r.params, isRef(league), r.path)}>
      <!-- ---- IN-5: each screen behind a boundary (a render error: ErrorCard, the bar stays; a new screen starts again) -->
      <svelte:boundary onerror={(e, reset) => crashed(e, reset, "screen")}>
      {#snippet failed()}<ErrorCard crashed={r.name} />{/snippet}
      <!-- ---- end IN-5 -->
      {#if r.name === "home"}
        <HomePage /><!-- ---- IN-1 -->
      {:else if r.name === "notfound"}
        <section class="space-y-2 rounded-lg border border-line bg-surface p-5" data-testid="not-found">
          <h1 class="text-xl font-bold">No page at that address.</h1>
          <p class="text-ink-2">
            Check the link, or start from <a class="ll-link" href="/home">the home page</a>, <a class="ll-link" href={withContext("/players", { league, team })}>every player's stats</a> or
            <a class="ll-link" href={withContext("/rankings", { league, team })}>the rankings</a>.
          </p>
        </section>
      {:else if r.name === "blog" || r.name === "post"}
        <!-- ---- IN-1: the blog's list and a post (their own chunk) -->
        {#await blogPage()}
          <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8 w-1/2"></div><div class="ll-skel h-40"></div></div>
        {:then m}
          <m.default slug={r.slug} {league} />
        {/await}
      {:else if r.name === "public"}
        <!-- ---- SEO-1: the server's public page (NFL stats, research, a rookie ranking per format) -->
        {#await publicPage()}
          <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8 w-1/2"></div><div class="ll-skel h-40"></div></div>
        {:then m}
          <m.default path={r.path} />
        {/await}
      {:else if r.name === "write"}
        <!-- ---- IO-3: the blog's editor (its own chunk) -->
        {#await editorPage()}
          <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8 w-1/2"></div><div class="ll-skel h-40"></div></div>
        {:then m}
          <m.default id={r.slug === "new" ? null : r.slug} {league} />
        {/await}
      {:else if isRef(league) && NEEDS_LEAGUE.has(r.name)}
        <!-- ---- IM-3: a screen that needs a league and a team, opened without one: the invitation, never an error -->
        <main class="mx-auto max-w-xl space-y-3 rounded-lg border border-line bg-surface p-5" style="box-shadow:var(--ll-shadow)" data-testid="invite-card">
          <h1 class="text-xl font-bold">{INVITE_WORDS}</h1>
          <p class="leading-snug text-ink-2">
            You are browsing without a league, in {refScoringLabel(league)} scoring. Open your league on Sleeper, MyFantasyLeague or ESPN and this
            screen shows your own team.
          </p>
          <div class="flex flex-wrap gap-2">
            <a href="/leagues" class="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-semibold text-on-accent" data-testid="invite-open">Open your league</a>
            <a href={withContext("/players", { league, team: null })} class="inline-flex min-h-11 items-center rounded-md border border-line px-4 font-semibold" data-testid="invite-browse"
              >Keep browsing players</a
            >
          </div>
        </main>
      {:else if ui.next && isNextPage(r.name)}
        <!-- ---- UX-1: the redesign's screens; a route without one keeps its classic screen below -->
        {#await nextPage(r.name)}
          <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8 w-1/2"></div><div class="ll-skel h-40"></div></div>
        {:then Page}
          <Page {options} {league} {team} {mine} {status} onauth={needLogin} />
        {/await}
      {:else if r.name === "player" && r.gsis}
        <PlayerPage gsis={r.gsis} {league} {team} onauth={needLogin} />
      {:else if r.name === "ros"}
        <RosPage {options} {league} {team} onauth={needLogin} />
      {:else if isLazy(r.name)}
        {#await lazy(r.name)}<!-- II-2: one promise per screen -->
          <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8 w-1/2"></div><div class="ll-skel h-40"></div></div>
        {:then m}
          <m.default {options} {league} {team} onauth={needLogin} />
        {/await}
      {:else if isDecision(r.name)}
        <!-- G4 decisions: Waivers, Trades, Team, League -->
        {#await decisionPage(r.name)}
          <div class="ll-skel h-40" role="status"><span class="sr-only">Loading…</span></div>
        {:then Page}
          <Page {options} {league} {team} onauth={needLogin} />
        {/await}
      {:else}
        <MyWeekPage {options} {league} {team} {mine} {status} onauth={needLogin} />
      {/if}
      </svelte:boundary><!-- ---- IN-5 -->
      {#if MYTEAM_FOOT.has(r.name) && !isRef(league) && !ui.next}
        <!-- IB-1: About the numbers left the tab bar: the overflow menu (⋯) and here, at the foot of My Team -->
        <footer class="mt-6 border-t border-line pt-3 text-sm" data-testid="myteam-foot">
          <a class="ll-link" href={withContext("/about", { league, team })} data-testid="foot-about">About the numbers and our record</a>
        </footer>
      {/if}
      {#if platformOf(league) === "yahoo"}
        <!-- PO 2026-10-05: Yahoo's attribution policy (docs/YAHOO_TERMS.md), under every screen of a Yahoo league -->
        <p class="mt-6 border-t border-line pt-3 text-sm text-ink-3" data-testid="yahoo-attribution">
          Fantasy data provided by <a class="ll-link" href="https://football.fantasysports.yahoo.com/" target="_blank" rel="noopener noreferrer">Yahoo Fantasy</a>
        </p>
      {/if}
    </div>
    <PlayerPane {league} {team} onauth={needLogin} />
  </div>
{/if}
</svelte:boundary><!-- ---- IN-5 -->
