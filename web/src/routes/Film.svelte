<script lang="ts">
  // ---- DY-8b: the Film Room (/film, Research → Film Room), organised by player-game (round 3, docs/FILM_ROOM.md §
  // "Round 3 contract"; GET /api/film/groups). One row per player-game (or season reel, multi-game cut, unresolved
  // upload) with its distinct upload count; the API groups and pages, the browser never collapses raw uploads.
  // * Desktop (from 801 px): search and filters across the top, the list left with the selected row marked, and on the
  //   right the player, his team at game time, the season, matchup and week, the source picker (the lead first), ONE
  //   video (youtube-nocookie, keyed), the credit, our box score for the game and his other games.
  // * Phone: NFL / College, the player, the week or opponent, Filters, the active filters and the results first; a pick
  //   opens a focused viewing panel with "Back to results" on top, which returns to the same scroll and row.
  // * URL: level, season, week (or week=all), auto (1: the week was the automatic default), player (canonical id), q
  //   (titles, uploaders, opponents), opponent, school, class_year, coverage, phase, position, type, channel, scope; the
  //   pick is who (the player's id), vs (the game id, else the group key), v (the upload). A pick is a new history entry;
  //   filters rewrite the entry in place. A deep link finds its game even past page one (the player's own groups).
  // * NFL opens on the latest week with film (auto=1, "All weeks" in plain view); a player or text search widens an
  //   automatic week to the season; an explicit week stays and, if empty, offers "Show all weeks for <name>".
  // * League scopes (All players · My team · Watchlist · Free agents · My opponent) only with a league and team (the
  //   watchlist only when signed in); a change of league or team drops the old results at once. Roster and watchlist
  //   contents never enter the URL: only the scope's name and the league / team ids the app's URLs already carry.
  // * PR 1 (Team Film): Team's "Team Film" opens NFL · the selected season · scope=my_team · week=all (no automatic
  //   week); the general room keeps its latest-week default. "All weeks" carries the season's count (the answer's
  //   `all_weeks`, else a remembered every-week answer of the same filters), a zero-result week included; a week the
  //   user picked stays. The heading counts games apart from reels, both apart from the uploads.
  import { ui } from "../lib/ui.svelte"; // ---- UX-1
  import { filmGroupsPath, filmProspectsPath, Unauthorized, type CollegeLog, type FilmGroup, type FilmGroups, type FilmLevel, type FilmProspects, type FilmProspectSeason, type FilmRoomItem, type FilmScope, type FilmType } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { errorWords } from "../lib/remote.svelte";
  import { coverageLabel, getFilm, groupGameWords, groupWhen, isAbort, materialLabel, parsePlayerKey, peekFilm, playerKey, validId } from "../lib/film";
  import { allWeeksCount, countsOf, countWords, rememberAllWeeks } from "../lib/film"; // ---- PR 1: the archive's count
  import { isRef, refScoringLabel } from "../lib/refleague";
  import { navigate, restoreScroll, route, setParams } from "../lib/router.svelte";
  import { openPlayer } from "../lib/player-drawer.svelte";
  import { canWatch } from "../lib/watchlist.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import Tabs from "../components/Tabs.svelte";
  import Chips from "../components/Chips.svelte";
  import PosBadge from "../components/PosBadge.svelte";
  import FilmCredit from "../components/film/FilmCredit.svelte";
  import FilmGameLine from "../components/film/FilmGameLine.svelte";
  import FilmList from "../components/film/FilmList.svelte";
  import FilmMarkers from "../components/film/FilmMarkers.svelte";
  import FilmPlayer from "../components/film/FilmPlayer.svelte";
  import FilmRoomFilters, { type FilterValues } from "../components/film/FilmRoomFilters.svelte";
  import FilmSources from "../components/film/FilmSources.svelte";
  import CollegeLogView from "../components/film/CollegeLogView.svelte"; // ---- DY-11
  import { dateWords } from "../lib/college-log";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const PER_PAGE = 20;
  const P = (k: string) => route.current.params.get(k);
  const int = (v: string | null) => (v !== null && /^\d{1,4}$/.test(v) ? Number(v) : null);
  const text = (v: string | null, n = 80) => (v && v.trim() ? v.trim().slice(0, n) : null);
  const level = $derived<FilmLevel>(P("level") === "college" ? "college" : "nfl");
  const season = $derived(int(P("season")));
  // a week no season has (an old or mistyped link) is no week: every week, or the latest when nothing else is asked
  const weekRaw = $derived(level === "nfl" && !(Number(P("week")) > 30) ? P("week") : null);
  const week = $derived(level === "nfl" ? int(weekRaw) : null);
  const auto = $derived(level === "nfl" && P("auto") === "1" && week !== null);
  const player = $derived(parsePlayerKey(P("player")));
  const q = $derived(P("q") ?? "");
  const position = $derived(text(P("position"), 4));
  const type = $derived.by((): FilmType | null => {
    const t = P("type");
    return t === "highlights" || t === "game" || t === "season" ? t : null;
  });
  const channel = $derived(text(P("channel"), 40));
  const opponent = $derived(text(P("opponent")) ?? (level === "college" ? text(P("opp")) : null)); // opp: the older college box
  const school = $derived(level === "college" ? text(P("school")) : null);
  const classYear = $derived(level === "college" ? int(P("class_year")) : null);
  const coverage = $derived(text(P("coverage"), 40));
  const phase = $derived(level === "nfl" && ["regular", "post", "pre"].includes(P("phase") ?? "") ? P("phase") : null);
  // ---- DY-11: which college view (the list, a prospect's log, or the grouped game search; docs/COLLEGE_FILM.md § 4)
  const gameSearch = $derived(level === "college" && !!(opponent || type || channel || coverage || P("who")));
  const collegeWho = $derived.by((): { cy: number; aid: string } | null => {
    if (level !== "college" || gameSearch || !player) return null;
    const m = player.match(/^(\d{4}):([0-9A-Za-z]{1,20})$/);
    return m ? { cy: Number(m[1]), aid: m[2] } : null;
  });
  const collegeLanding = $derived(level === "college" && !gameSearch && !player);
  const grouped = $derived(!collegeWho && !collegeLanding);

  // ---- the league scopes: only with a real league and a team; the watchlist only when signed in
  const leagueCtx = $derived(!!league && !isRef(league) && team !== null);
  const scopes = $derived.by((): { key: FilmScope; label: string }[] => {
    if (!leagueCtx) return [];
    const out: { key: FilmScope; label: string }[] = [
      { key: "all", label: "All players" },
      { key: "my_team", label: "My team" },
    ];
    if (canWatch()) out.push({ key: "watchlist", label: "Watchlist" });
    out.push({ key: "free_agents", label: "Free agents" }, { key: "opponent", label: list?.scope_week ? `My opponent (Week ${list.scope_week})` : "My opponent" });
    return out;
  });
  const scope = $derived.by((): FilmScope => {
    const s = P("scope");
    return scopes.some((x) => x.key === s) ? (s as FilmScope) : "all";
  });
  const scoped = $derived(scope !== "all");

  // NFL with nothing asked: the latest week with film, once the first answer names it
  const wantLatest = $derived(level === "nfl" && season === null && weekRaw === null && !player && !q && !P("who"));
  // a player or text search widens an automatic week to the whole season; an explicit week stays
  const widened = $derived(auto && (!!player || !!q.trim()));
  const askWeek = $derived(level === "nfl" && !widened ? week : null);
  const query = $derived({
    level,
    season,
    week: askWeek,
    auto_week: auto && !widened,
    position,
    player,
    q,
    type,
    channel,
    opponent,
    school,
    class_year: classYear,
    phase,
    coverage,
    scope,
    league,
    team,
    per_page: collegeLanding ? 1 : PER_PAGE, // the college list wants this answer's menus (uploaders, opponents) only
  });
  const basePath = $derived(filmGroupsPath(query));

  // ---- the list: page 1 on every change; Load more appends the next page of GROUPS. A newer request aborts the older.
  let list = $state<FilmGroups | null>(null);
  let groups = $state<FilmGroup[]>([]);
  let page = $state(1);
  let loading = $state(false);
  let more = $state(false);
  let error = $state<string | null>(null);
  let listPath = $state<string | null>(null); // ---- PR 1: the request the answer on screen is for
  let moreCtl: AbortController | null = null;
  let lastCtx = "";

  $effect(() => {
    const path = basePath;
    const fresh = scoped;
    if (collegeWho) return; // a prospect's log: nothing of the grouped answer is on screen
    // a change of league, team or scope: the old answer is someone else's — gone at once, never shown while loading
    const ctx = `${scope}|${scoped ? `${league}|${team}` : ""}|${level}`;
    if (ctx !== lastCtx) {
      lastCtx = ctx;
      list = null;
      groups = [];
    }
    moreCtl?.abort();
    error = null;
    page = 1;
    more = false;
    const hit = fresh ? undefined : peekFilm<FilmGroups>(path);
    if (hit) {
      apply(hit, path);
      return;
    }
    loading = true;
    const ctl = new AbortController();
    getFilm<FilmGroups>(path, ctl.signal, { fresh })
      .then((d) => apply(d, path))
      .catch((e) => {
        if (isAbort(e)) return;
        loading = false;
        if (e instanceof Unauthorized) onauth();
        else error = errorWords(e);
      });
    return () => ctl.abort();
  });
  function apply(d: FilmGroups, path: string) {
    loading = false;
    rememberAllWeeks(path, d, askWeek); // ---- PR 1: what this answer says about every week of its filters
    if (wantLatest && d.latest) {
      setParams({ season: String(d.latest.season), week: String(d.latest.week), auto: "1" }); // in place: the default, no Back step
      return;
    }
    list = d;
    listPath = path;
    groups = (d.groups ?? []).filter((g) => g.lead && validId(g.lead.video_id));
    restoreScroll();
    requestAnimationFrame(returnToRow);
  }
  function loadMore() {
    if (!list || more) return;
    const next = page + 1;
    moreCtl?.abort();
    const ctl = (moreCtl = new AbortController());
    more = true;
    getFilm<FilmGroups>(filmGroupsPath({ ...query, page: next }), ctl.signal, { fresh: scoped })
      .then((d) => {
        more = false;
        page = next;
        const seen = new Set(groups.map((g) => g.key));
        groups = [...groups, ...(d.groups ?? []).filter((g) => g.lead && validId(g.lead.video_id) && !seen.has(g.key))];
      })
      .catch((e) => {
        if (isAbort(e)) return;
        more = false;
        if (e instanceof Unauthorized) onauth();
        else error = errorWords(e);
      });
  }
  const total = $derived(list?.total_groups ?? 0);
  // ---- PR 1: "All weeks" with the season's count, for the week asked (null: no week, or no count known yet)
  const allWeeks = $derived(level === "nfl" && askWeek !== null ? allWeeksCount(basePath, listPath === basePath ? list : null) : null);

  // ---- the pick: who (the player's id) · vs (the game id, else the group key) · v (the upload)
  let innerW = $state(1300);
  const phone = $derived(innerW <= 800);
  const who = $derived(parsePlayerKey(P("who")));
  const vs = $derived(text(P("vs"), 120));
  const v = $derived(P("v") && validId(P("v")) ? P("v") : null);
  const asked = $derived(!!(who || vs || v));
  // the picked player's own groups (all his games: "Other games of …", and a deep link past page one)
  let mine = $state<FilmGroup[]>([]);
  let mineFor = $state<string | null>(null);
  let mineDone = $state(false);
  const wantWho = $derived(who ?? (!phone && !asked && groups[0] ? playerKey(groups[0].player) : null));
  $effect(() => {
    const w = grouped ? wantWho : null; // the college list and a prospect's log have no pick
    const lv = level;
    mine = [];
    mineFor = null;
    mineDone = false;
    if (!w) return;
    const ctl = new AbortController();
    getFilm<FilmGroups>(filmGroupsPath({ level: lv, player: w, per_page: 50 }), ctl.signal)
      .then((d) => {
        mine = d.available ? (d.groups ?? []).filter((g) => g.lead && validId(g.lead.video_id)) : [];
        mineFor = w;
        mineDone = true;
      })
      .catch((e) => {
        if (isAbort(e)) return;
        mineDone = true;
        if (e instanceof Unauthorized) onauth();
      });
    return () => ctl.abort();
  });
  const legacySeason = $derived(vs && /^\d{4}$/.test(vs) ? Number(vs) : null); // the older links: vs = the season
  function matches(g: FilmGroup): boolean {
    if (who && playerKey(g.player) !== who) return false;
    if (vs && legacySeason === null && g.game_id !== vs && g.key !== vs) return false;
    if (legacySeason !== null && g.season !== legacySeason) return false;
    if (v && (!vs || legacySeason !== null) && !g.sources.some((s) => s.video_id === v)) return false;
    return true;
  }
  const picked = $derived.by((): FilmGroup | null => {
    if (!grouped) return null; // ---- DY-11: the college list and a prospect's log have no grouped pick
    if (asked) return groups.find(matches) ?? (mineFor === who || !who ? mine.find(matches) : undefined) ?? null;
    return phone ? null : (groups[0] ?? null);
  });
  const lost = $derived(grouped && asked && !picked && (!who || (mineFor === who && mineDone)) && !!list);
  const source = $derived(picked && v ? (picked.sources.find((s) => s.video_id === v) ?? null) : null);
  const gone = $derived(!!(picked && v && !source)); // the deep-linked upload has left the group
  const video = $derived<FilmRoomItem | null>(source ?? picked?.lead ?? null);
  const pickedWho = $derived(picked ? playerKey(picked.player) : null);
  // ---- DY-11: a college team broadcast (kind "condensed") is never one of HIS games: listed apart, said as such
  const othersAll = $derived(mineFor && mineFor === pickedWho ? mine.filter((g) => g.key !== picked?.key) : []);
  const others = $derived(othersAll.filter((g) => g.kind !== "condensed"));
  const otherCondensed = $derived(othersAll.filter((g) => g.kind === "condensed"));
  let start = $state(0);
  $effect(() => {
    void video?.video_id;
    start = 0;
  });
  // the drawer is open over the room: its film plays there, never a second frame here
  const paneOpen = $derived(!!P("pane"));

  // ---- the player's name for the selector's chip (from any answer that has him, else the pick that set it)
  let chosenName = $state<{ id: string; name: string } | null>(null);
  const playerName = $derived.by(() => {
    if (!player) return null;
    const g = groups.find((x) => playerKey(x.player) === player) ?? mine.find((x) => playerKey(x.player) === player);
    return g?.player.name ?? (chosenName?.id === player ? chosenName.name : null);
  });

  // ---- focus and scroll
  let playerHead = $state<HTMLElement | null>(null);
  let resultsBox = $state<HTMLElement | null>(null);
  // a phone's way back to the results: the scroll and the row it left from
  let returnTo: { y: number; key: string } | null = null;
  let pendingReturn = false;

  function pick(g: FilmGroup) {
    const id = playerKey(g.player);
    if (!id) return;
    if (phone) returnTo = { y: window.scrollY, key: g.key };
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for the link, never observed
    const qs = new URLSearchParams(route.current.params);
    qs.set("who", id);
    qs.set("vs", g.game_id ?? g.key);
    qs.set("v", g.lead.video_id);
    navigate(`/film?${qs.toString()}`, { keepScroll: true, state: { filmPick: true } }); // a new entry: Back returns
    // after the frame paints (not tick(): see the router — a microtask here can remount the screen and drop the focus)
    requestAnimationFrame(() => {
      if (phone) playerHead?.scrollIntoView({ behavior: "auto", block: "start" });
      playerHead?.focus({ preventScroll: true });
    });
  }
  function pickSource(id: string) {
    setParams({ v: id }); // the same game: in place, so Back still leaves the game for the results
  }
  function backToResults() {
    pendingReturn = true;
    if (history.state?.filmPick === true) history.back();
    else setParams({ who: null, vs: null, v: null });
  }
  // the results are on screen again: the same scroll, the same row focused
  function returnToRow() {
    if (!pendingReturn || !phone || picked) return;
    pendingReturn = false;
    const r = returnTo;
    returnTo = null;
    if (!r) return;
    window.scrollTo(0, r.y);
    const row = resultsBox?.querySelector<HTMLElement>(`[data-key="${CSS.escape(r.key)}"]`);
    row?.focus({ preventScroll: true });
  }
  $effect(() => {
    // a Back (the button or the browser's) that lands on the results
    if (phone && !picked && returnTo) {
      pendingReturn = true;
      requestAnimationFrame(returnToRow);
    }
  });

  // ---- filters: in the URL, rewritten in place; a filter drops the pick
  const FILTERS = ["season", "week", "auto", "position", "q", "type", "channel", "opponent", "school", "class_year", "coverage", "phase", "player"];
  function filter(updates: Record<string, string | null>) {
    setParams({ ...updates, who: null, vs: null, v: null, opp: null });
  }
  function onplayer(id: string | null, name: string | null) {
    chosenName = id && name ? { id, name } : null;
    filter({ player: id, q: null });
  }
  function clearAll() {
    const u: Record<string, string | null> = {};
    for (const k of FILTERS) u[k] = null;
    if (level === "nfl") u.week = "all"; // every week, not the latest
    filter(u);
  }
  function mode(k: string) {
    if (k === level) return;
    const u: Record<string, string | null> = { level: k === "college" ? "college" : null, log: null };
    for (const f of FILTERS) u[f] = null;
    filter(u);
  }
  const values = $derived<FilterValues>({
    season,
    week,
    auto,
    widened,
    position,
    type,
    channel,
    opponent,
    school,
    classYear,
    coverage,
    phase,
    q,
    player,
    playerName,
  });

  // ---- DY-11 (docs/COLLEGE_FILM.md § 4): the College Film Room. With nothing asked, the player-season list
  // (GET /api/film/prospects: search, class, position, school, season); a prospect opens his reel and game log (the
  // same view as his page: season, vs, v in the URL); an explicit game search (an opponent, a type, an uploader, a
  // coverage, or a grouped pick) keeps the grouped view. NFL is unchanged.
  const LAND_PER = 20;
  let land = $state<FilmProspects | null>(null);
  let landItems = $state<FilmProspectSeason[]>([]);
  let landPage = $state(1);
  let landLoading = $state(false);
  let landMore = $state(false);
  let landError = $state<string | null>(null);
  const landQuery = $derived({ class_year: classYear, position, school, season, q, per_page: LAND_PER });
  $effect(() => {
    if (!collegeLanding) return;
    const path = filmProspectsPath(landQuery);
    landError = null;
    landPage = 1;
    const hit = peekFilm<FilmProspects>(path);
    if (hit) {
      land = hit;
      landItems = hit.items ?? [];
      restoreScroll();
      return;
    }
    landLoading = true;
    const ctl = new AbortController();
    getFilm<FilmProspects>(path, ctl.signal)
      .then((d) => {
        landLoading = false;
        land = d;
        landItems = d.items ?? [];
        restoreScroll();
      })
      .catch((e) => {
        if (isAbort(e)) return;
        landLoading = false;
        if (e instanceof Unauthorized) onauth();
        else landError = errorWords(e);
      });
    return () => ctl.abort();
  });
  function landLoadMore() {
    if (!land || landMore) return;
    const next = landPage + 1;
    landMore = true;
    getFilm<FilmProspects>(filmProspectsPath({ ...landQuery, page: next }))
      .then((d) => {
        landMore = false;
        landPage = next;
        const seen = new Set(landItems.map((x) => `${playerKey(x.player)}|${x.season}`));
        landItems = [...landItems, ...(d.items ?? []).filter((x) => !seen.has(`${playerKey(x.player)}|${x.season}`))];
      })
      .catch((e) => {
        landMore = false;
        if (e instanceof Unauthorized) onauth();
        else landError = errorWords(e);
      });
  }
  const landFacets = $derived.by(() => {
    const base = list?.facets ?? { seasons: [], weeks: [], positions: [], channels: [] };
    if (!collegeLanding && !collegeWho) return list?.facets ?? null;
    const f = land?.facets;
    if (!f) return base;
    return { ...base, class_years: f.class_years, positions: f.positions?.length ? f.positions : base.positions, schools: f.schools, seasons: f.seasons?.length ? f.seasons : base.seasons };
  });
  function openProspect(x: FilmProspectSeason, e: MouseEvent) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    navigate(prospectHref(x), { state: { collegeOpen: true } }); // a new entry: Back returns to the list
  }
  function prospectHref(x: FilmProspectSeason): string {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for the link, never observed
    const qs = new URLSearchParams(route.current.params);
    qs.set("level", "college");
    qs.set("player", playerKey(x.player) ?? "");
    qs.set("season", String(x.season));
    for (const k of ["vs", "v", "who", "log"]) qs.delete(k);
    return `/film?${qs.toString()}`;
  }
  let collegeLog = $state<CollegeLog | null>(null);
  let collegeNone = $state(false); // a 404: no such prospect on the board
  $effect(() => {
    void collegeWho?.aid;
    collegeLog = null;
    collegeNone = false;
  });
  function backToCollegeList() {
    if (history.state?.collegeOpen === true) history.back();
    else setParams({ player: null, season: null, vs: null, v: null, log: null });
  }
  // the prospect page keeps what is on screen: the resolved season, the game (vs), the upload (v) and the filter
  const collegeProspectPath = $derived.by(() => {
    if (!collegeWho) return null;
    const base = collegeLog?.player?.path ?? `/prospects/${collegeWho.cy}/${collegeWho.aid}`;
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for the link, never observed
    const qs = new URLSearchParams();
    const season = collegeLog?.season ? String(collegeLog.season) : P("season");
    if (season && /^\d{4}$/.test(season)) qs.set("season", season);
    for (const k of ["vs", "v", "log"]) {
      const val = P(k);
      if (val) qs.set(k, val);
    }
    const q = qs.toString();
    return q ? `${base}?${q}` : base;
  });

  const scoring = $derived(isRef(league) ? refScoringLabel(league) : (options.find((o) => o.league_id === league)?.name ?? null));
  const head = $derived.by(() => {
    if (collegeLanding) return land ? `${land.total} prospect season${land.total === 1 ? "" : "s"} with film · college${season ? ` · the ${season} season` : ""}` : "";
    if (collegeWho) return collegeLog ? `${collegeLog.player.name} · ${collegeLog.season ?? ""} season reel and game log` : "";
    if (!list) return "";
    const where =
      level === "nfl"
        ? season
          ? `${season}${askWeek ? `, Week ${askWeek}${auto ? " (latest with film)" : ""}` : ", every week"}`
          : "every season"
        : season
          ? `the ${season} season`
          : "every season";
    // ---- PR 1: distinct games apart from reels, both apart from the uploads ("158 games · 3 reels · 412 videos")
    return `${countWords(countsOf(list) ?? { groups: total })} · ${list.total_videos} video${list.total_videos === 1 ? "" : "s"} · ${level === "nfl" ? "NFL" : "college"} · ${where}`;
  });
  // the empty answer of an explicit week with a player: the season is one tap away
  const hintWords = $derived.by(() => {
    const h = list?.empty_hint;
    if (!h) return null;
    return typeof h === "string" ? h : (h.words ?? null);
  });
  const allWeeksFor = $derived(level === "nfl" && !!player && week !== null && !auto && !!list && groups.length === 0);
  const prospectPath = $derived(picked?.player.class_year && picked.player.athlete_id ? `/prospects/${picked.player.class_year}/${picked.player.athlete_id}` : null);
  function openCard() {
    const gsis = picked?.player.gsis_id;
    if (!gsis || !video) return;
    // the drawer reads the same who / vs / v keys; its Film tab plays this upload (one frame: ours is gone under it).
    // The room's selection is written in place first, then the drawer opens straight on its Film tab (one history entry).
    setParams({ who: gsis, vs: picked?.game_id ?? picked?.key ?? null, v: video.video_id });
    openPlayer(gsis, { origin: "film", section: "film" });
  }
  const teamThen = $derived(picked?.team ?? picked?.player.team ?? picked?.player.school ?? null);
</script>

<svelte:window bind:innerWidth={innerW} />

<main class="space-y-4" data-testid="film-room" data-level={level}>
  <div class:hidden={phone && !!picked}>
    <ScreenHead eyebrow={scope === "my_team" ? "Research · Film Room · Team Film" : "Research · Film Room"} title={ui.next && scope === "my_team" ? "Team film" : "Film Room"} testid="film-head">
      {#snippet answer()}
        <span data-testid="film-answer">{head || "Film of NFL players and college prospects, from YouTube uploaders we credit under every video."}</span>
      {/snippet}
    </ScreenHead>
  </div>

  <div class="flex flex-col gap-4 min-[801px]:grid min-[801px]:grid-cols-[minmax(18rem,26rem)_minmax(0,1fr)] min-[801px]:items-start min-[801px]:gap-x-6">
    <!-- search and filters: across the top -->
    <div class="min-w-0 space-y-3 min-[801px]:col-span-2" class:hidden={phone && !!picked}>
      <Tabs label="League level" testid="film-mode" current={level} onpick={mode} items={[{ key: "nfl", label: "NFL" }, { key: "college", label: "College" }]} />
      {#if collegeWho}
        <button type="button" class="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-accent" onclick={backToCollegeList} data-testid="film-college-back"
          ><span aria-hidden="true">←</span> All college film</button
        >
      {:else}
        <FilmRoomFilters {level} {values} facets={landFacets} league={league || null} {groups} allWeeks={allWeeks?.groups ?? null} onfilter={filter} {onplayer} {onauth} />
      {/if}
      {#if scopes.length && grouped}
        <Chips items={scopes} current={scope} label="Whose film" testid="film-scope" onpick={(k) => filter({ scope: k === "all" ? null : k })} />
      {/if}
      {#if widened && list}
        <p class="text-sm text-ink-2" data-testid="film-widened">
          Every week of {season ?? "the season"} for {player ? (playerName ?? "this player") : `“${q}”`} — the latest week was only the default.
          <button type="button" class="ll-link" onclick={() => filter({ auto: null })}>Keep Week {week}</button>
        </p>
      {/if}
    </div>

    {#if collegeLanding}
      <!-- ---- DY-11: the College Film Room's list, one row per prospect and playing season with film -->
      <section class="min-w-0 min-[801px]:col-span-2" aria-labelledby="film-college-h" data-testid="film-college-list">
        {#if landError && !land}
          <p class="ll-error" data-testid="film-error">{landError}</p>
        {:else if !land || (landLoading && !landItems.length)}
          <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-16"></div><div class="ll-skel h-16"></div><div class="ll-skel h-16"></div></div>
        {:else if land.available === false}
          <p class="ll-empty" data-testid="film-unavailable">{land.words ?? "The film library is not available right now."}</p>
        {:else if !landItems.length}
          <div class="rounded-lg border border-line bg-surface p-5 text-center" data-testid="film-empty">
            <p class="text-base text-ink-2">No prospect has film for these filters.</p>
            <button type="button" class="ll-control mt-3" onclick={clearAll} data-testid="film-clear">Clear filters</button>
          </div>
        {:else}
          <h2 id="film-college-h" class="ll-label mb-1.5" data-testid="film-college-count">{landItems.length} of {land.total} prospect seasons with film{landLoading ? " · updating…" : ""}</h2>
          <ul class="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface" aria-label="Prospects with film">
            {#each landItems as x (`${playerKey(x.player)}|${x.season}`)}
              <li>
                <a
                  href={prospectHref(x)}
                  onclick={(e) => openProspect(x, e)}
                  class="flex min-h-14 items-center gap-3 px-3 py-2.5 hover:bg-raised"
                  data-testid="film-college-row"
                  data-key={`${playerKey(x.player)}|${x.season}`}
                >
                  <PosBadge pos={x.player.position} size="md" />
                  <span class="min-w-0 flex-1">
                    <span class="block truncate font-semibold text-ink">{x.player.name}</span>
                    <span class="block truncate text-sm text-ink-3"
                      >{[x.school ?? x.player.school, x.player.class_year ? `${x.player.class_year} class` : null, x.consensus_rank ? `#${x.consensus_rank} ISAF consensus` : null]
                        .filter(Boolean)
                        .join(" · ")}</span
                    >
                    <span class="block text-sm text-ink-2 sm:hidden"
                      ><span class="font-semibold text-ink">{x.season} season</span>{x.reel ? " · Season reel" : ""}{x.games_with_film ? ` · ${x.games_with_film} game${x.games_with_film === 1 ? "" : "s"} with film` : ""}</span
                    >
                  </span>
                  <span class="hidden shrink-0 text-right text-sm sm:block">
                    <span class="block font-semibold text-ink" data-testid="film-college-season">{x.season} season</span>
                    <span class="block text-xs text-ink-3"
                      >{[x.reel ? "Season reel" : null, x.games_with_film ? `${x.games_with_film} game${x.games_with_film === 1 ? "" : "s"} with film` : null].filter(Boolean).join(" · ") ||
                        `${x.uploads} upload${x.uploads === 1 ? "" : "s"}`}</span
                    >
                  </span>
                </a>
              </li>
            {/each}
          </ul>
          {#if landItems.length < land.total}
            <button type="button" class="ll-control mt-3 w-full text-sm" disabled={landMore} onclick={landLoadMore} data-testid="film-college-more">{landMore ? "Loading…" : `Load more (${land.total - landItems.length} left)`}</button>
          {/if}
          <p class="mt-2 text-xs text-ink-3">Pick a game by opponent above to see every upload of that game across prospects.</p>
        {/if}
      </section>
    {:else if collegeWho}
      <!-- ---- DY-11: one prospect's reel and game log (the same view as his page) -->
      {#if collegeNone}
        <div class="rounded-lg border border-line bg-surface p-5 text-center min-[801px]:col-span-2" data-testid="film-college-none">
          <p class="text-base text-ink-2">No such prospect on our board: the link is old, or he is hidden.</p>
          <button type="button" class="ll-control mt-3" onclick={backToCollegeList}>All college film</button>
        </div>
      {/if}
      <section class="min-w-0 min-[801px]:col-span-2" class:hidden={collegeNone} aria-labelledby="film-college-player-h" data-testid="film-college-player">
        <header class="mb-3 flex flex-wrap items-end justify-between gap-2">
          <div class="flex min-w-0 items-start gap-2">
            {#if collegeLog?.player.position}<span class="mt-1"><PosBadge pos={collegeLog.player.position} size="md" /></span>{/if}
            <div class="min-w-0">
              <h2 id="film-college-player-h" class="text-2xl leading-tight font-bold text-ink" data-testid="film-player-name">{collegeLog?.player.name ?? "Prospect"}</h2>
              {#if collegeLog}<p class="text-sm text-ink-2">{[collegeLog.player.school, `${collegeLog.class_year} draft class`].filter(Boolean).join(" · ")}</p>{/if}
            </div>
          </div>
          {#if collegeProspectPath}<a class="ll-link text-sm" href={collegeProspectPath} data-testid="film-prospect">Prospect page ›</a>{/if}
        </header>
        {#key `${collegeWho.cy}:${collegeWho.aid}`}
          <CollegeLogView classYear={collegeWho.cy} athleteId={collegeWho.aid} name={collegeLog?.player.name ?? "this prospect"} {onauth} onlog={(l, failed) => {
              collegeLog = l;
              collegeNone = l === null && !failed;
            }}
          />
        {/key}
      </section>
    {:else}
    <!-- the results: left from 801 px; first on a phone -->
    <section class="min-w-0 min-[801px]:col-start-1" class:hidden={phone && !!picked} aria-labelledby="film-results-h" bind:this={resultsBox} data-testid="film-results">
      {#if error && !list}
        <p class="ll-error" data-testid="film-error">{error}</p>
      {:else if !list || (loading && !groups.length)}
        <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-20"></div><div class="ll-skel h-20"></div><div class="ll-skel h-20"></div></div>
      {:else if list.available === false}
        <p class="ll-empty" data-testid="film-unavailable">{list.words ?? "The film library is not available right now."}</p>
      {:else if !groups.length}
        <div class="rounded-lg border border-line bg-surface p-5 text-center" data-testid="film-empty">
          {#if allWeeksFor}
            <p class="text-base text-ink-2">{hintWords ?? `No film of ${playerName ?? "this player"} in Week ${week}.`}</p>
            <button type="button" class="ll-control mt-3" onclick={() => filter({ week: "all", auto: null })} data-testid="film-all-weeks-for"
              >Show all weeks for {playerName ?? "this player"}{allWeeks ? ` (${countWords(allWeeks)})` : ""}</button
            >
          {:else if allWeeks && allWeeks.groups > 0}
            <!-- ---- PR 1: a week with nothing for these filters, film in other weeks: the archive, one tap, with its count -->
            <p class="text-base text-ink-2" data-testid="film-empty-week">No film {scoped ? "for this group of players " : ""}in Week {askWeek}{auto ? " yet" : ""}.</p>
            <button type="button" class="ll-control mt-3" onclick={() => filter({ week: "all", auto: null })} data-testid="film-empty-all-weeks"
              >All weeks · {countWords(allWeeks)}</button
            >
          {:else}
            <p class="text-base text-ink-2">{hintWords ?? "No film matches these filters."}</p>
            {#if scoped}<p class="mt-1 text-sm text-ink-3">No film yet for anyone in this group of players.</p>{/if}
            <button type="button" class="ll-control mt-3" onclick={clearAll} data-testid="film-clear">Clear filters</button>
          {/if}
        </div>
      {:else}
        <h2 id="film-results-h" tabindex="-1" class="ll-label mb-1.5 outline-none" data-testid="film-count">
          {groups.length} of {total} shown{loading ? " · updating…" : ""}
        </h2>
        <FilmList {groups} selected={picked?.key ?? null} onselect={pick} testid="film-list" label="Film results" />
        {#if groups.length < total}
          <button type="button" class="ll-control mt-3 w-full text-sm" disabled={more} onclick={loadMore} data-testid="film-more-btn">{more ? "Loading…" : `Load more (${total - groups.length} left)`}</button>
        {/if}
        {#if error}<p class="ll-error mt-2">{error}</p>{/if}
        {#if list.words}<p class="mt-2 text-xs text-ink-3">{list.words}</p>{/if}
      {/if}
      {#if lost}
        <p class="mt-3 rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="film-lost">That game is no longer in the Film Room. Pick another from the list.</p>
      {/if}
    </section>

    <!-- the selected player-game: right from 801 px; on a phone a focused panel of its own -->
    {#if picked && video}
      <section class="min-w-0 max-w-[46rem] min-[801px]:col-start-2 min-[801px]:row-start-2" aria-labelledby="film-player-h" data-testid="film-player">
        {#if phone}
          <button type="button" class="mb-3 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-accent" onclick={backToResults} data-testid="film-back"
            ><span aria-hidden="true">←</span> Back to results</button
          >
        {/if}
        <header class="mb-2 flex items-start gap-2">
          <span class="mt-1"><PosBadge pos={picked.player?.position} size="md" /></span>
          <div class="min-w-0 flex-1">
            <h2 id="film-player-h" bind:this={playerHead} tabindex="-1" class="text-xl leading-tight font-bold text-ink outline-none" data-testid="film-player-name">
              {picked.player?.name ?? "Unknown player"}
            </h2>
            <p class="text-sm text-ink-2" data-testid="film-player-when">
              {[teamThen, groupWhen(picked), dateWords(picked.game_date)].filter(Boolean).join(" · ")}
            </p>
            {#if picked.stat_line}<p class="text-xs text-ink-3" data-testid="film-player-line">{picked.stat_line}</p>{/if}
            {#if picked.kind === "condensed"}
              <p class="mt-1 text-xs font-semibold text-ink-3" data-testid="film-condensed-note">Condensed game — a whole-team broadcast of {groupGameWords(picked)}, not {picked.player?.name ?? "his"}'s own film.</p>
            {/if}
          </div>
        </header>
        {#if gone}
          <p class="mb-2 rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="film-gone">
            That upload is no longer available. Here {picked.sources.length === 1 ? "is this game's other source" : "are this game's other sources"}.
          </p>
        {/if}
        {#if paneOpen}
          <p class="rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="film-in-card">Playing in the player card.</p>
        {:else}
          <FilmPlayer item={video} {start} title={`${picked.player?.name ?? "Film"}: ${video.title ?? groupGameWords(picked)} (YouTube)`} testid="film-frame" linkTestid="film-linkonly" />
        {/if}
        <FilmCredit item={video} {start} prefix="film" />
        <p class="mt-1 text-xs text-ink-3" data-testid="film-material">
          {materialLabel(video, picked.kind)}{coverageLabel(video) ? ` · ${coverageLabel(video)}` : ""}
        </p>
        <FilmMarkers item={video} {start} onpick={(s) => (start = s)} testid="film-markers" />
        <FilmSources group={picked} current={video.video_id} onpick={pickSource} />
        {#if level === "nfl" && picked.player?.gsis_id && picked.kind === "game"}
          <FilmGameLine gsis={picked.player.gsis_id} league={league || null} item={video} {onauth} {scoring} testid="film-line" />
        {/if}
        <div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {#if picked.player?.gsis_id}
            <button type="button" class="ll-link" onclick={openCard} data-testid="film-player-card">Player card ›</button>
          {/if}
          {#if prospectPath}<a class="ll-link" href={prospectPath} data-testid="film-prospect">Prospect page ›</a>{/if}
          {#if pickedWho && pickedWho !== player}
            <button type="button" class="ll-link" onclick={() => onplayer(pickedWho, picked?.player.name ?? null)} data-testid="film-only-player">All film for {picked.player.name} ›</button>
          {/if}
        </div>
        {#if others.length}
          <div class="mt-4" data-testid="film-more">
            <h3 class="ll-label mb-1.5">Other games of {picked.player.name}</h3>
            <FilmList groups={others} selected={null} onselect={pick} showPlayer={false} testid="film-more-list" label={`Other games of ${picked.player.name}`} />
          </div>
        {/if}
        {#if otherCondensed.length}
          <div class="mt-4" data-testid="film-more-condensed">
            <h3 class="ll-label mb-1.5">Condensed games of {picked.player.team ?? picked.player.school ?? picked.team ?? "his team"}</h3>
            <FilmList groups={otherCondensed} selected={null} onselect={pick} showPlayer={false} testid="film-more-condensed-list" label="Condensed games" />
          </div>
        {/if}
        <p class="mt-3 text-xs text-ink-3">
          Videos made and posted by others; they play from YouTube, which sets its own cookies once you press play. Which player and game a video shows is our call;
          how much it covers is the uploader's word unless marked checked. The uploader does not endorse this site.
        </p>
      </section>
    {:else if asked && !lost && list}
      <section class="min-w-0 min-[801px]:col-start-2 min-[801px]:row-start-2" data-testid="film-finding">
        {#if phone}
          <button type="button" class="mb-3 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-accent" onclick={backToResults} data-testid="film-back"
            ><span aria-hidden="true">←</span> Back to results</button
          >
        {/if}
        <div class="ll-skel h-48" role="status"><span class="sr-only">Loading…</span></div>
      </section>
    {/if}
    {/if}
  </div>
</main>
