<script lang="ts">
  // ---- DY-8b: the Film Room (/film, Research → Film Room). Two modes, NFL and College; filters for season, week (NFL)
  // or opponent (college), position, player, type and source; a compact list and ONE player (docs/FILM_ROOM.md: one
  // keyed youtube-nocookie frame per screen, the credit under it, then the chapters, then our own game line apart,
  // labelled ISAF data). Filters and the pick live in the URL: typing and filters rewrite it in place, a pick is a new
  // history entry, so Back returns to the last video, then to where you came from. NFL opens on the latest week with
  // film (the API's `latest`); from Prospects (?level=college) on College. From 801 px the list sits left and the
  // player right; on a phone the player comes first, "Browse film ↓" jumps to the list and "↑ Back to the player"
  // returns. GET /api/film (paginated: Load more) and the player's own film for "More of …"; a newer request cancels an
  // older one. No league needed; a league only prices the game line.
  import {
    filmListPath,
    playerFilmPath,
    prospectFilmPath,
    Unauthorized,
    type FilmItem,
    type FilmLevel,
    type FilmList as FilmAnswer,
    type FilmType,
    type PlayerFilm,
    type ProspectFilm,
  } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { errorWords } from "../lib/remote.svelte";
  import { getFilm, isAbort, itemKey, peekFilm, scrollBehavior, TYPE_WORDS, validId, whenWords } from "../lib/film";
  import { withContext } from "../lib/md";
  import { isRef, refScoringLabel } from "../lib/refleague";
  import { navigate, restoreScroll, route, setParams } from "../lib/router.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import Tabs from "../components/Tabs.svelte";
  import PosBadge from "../components/PosBadge.svelte";
  import FilmCredit from "../components/film/FilmCredit.svelte";
  import FilmGameLine from "../components/film/FilmGameLine.svelte";
  import FilmList from "../components/film/FilmList.svelte";
  import FilmMarkers from "../components/film/FilmMarkers.svelte";
  import FilmPlayer from "../components/film/FilmPlayer.svelte";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const PER_PAGE = 20;
  const P = (k: string) => route.current.params.get(k);
  const int = (v: string | null) => (v !== null && /^\d{1,4}$/.test(v) ? Number(v) : null);
  const level = $derived<FilmLevel>(P("level") === "college" ? "college" : "nfl");
  const season = $derived(int(P("season")));
  const weekRaw = $derived(P("week"));
  const week = $derived(level === "nfl" ? int(weekRaw) : null);
  const position = $derived(P("position"));
  const q = $derived(P("q") ?? "");
  const type = $derived.by((): FilmType | null => {
    const t = P("type");
    return t === "highlights" || t === "game" || t === "season" ? t : null;
  });
  const channel = $derived(P("channel"));
  const opp = $derived(level === "college" ? (P("opp") ?? "") : "");
  // NFL with no season and no week asked: the latest week with film (set once the first answer names it)
  const wantLatest = $derived(level === "nfl" && season === null && weekRaw === null);

  // ---- the list (page 1 on every filter change; Load more appends) — a newer request aborts the older
  const basePath = $derived(filmListPath({ level, season, week, position, q, type, channel, per_page: PER_PAGE }));
  let list = $state<FilmAnswer | null>(null);
  let items = $state<FilmItem[]>([]);
  let page = $state(1);
  let loading = $state(false);
  let more = $state(false);
  let error = $state<string | null>(null);
  let moreCtl: AbortController | null = null;

  $effect(() => {
    const path = basePath;
    moreCtl?.abort();
    error = null;
    page = 1;
    more = false;
    const hit = peekFilm<FilmAnswer>(path);
    if (hit) {
      apply(hit);
      return;
    }
    loading = true;
    const ctl = new AbortController();
    getFilm<FilmAnswer>(path, ctl.signal)
      .then((d) => apply(d))
      .catch((e) => {
        if (isAbort(e)) return;
        loading = false;
        if (e instanceof Unauthorized) onauth();
        else error = errorWords(e);
      });
    return () => ctl.abort();
  });
  function apply(d: FilmAnswer) {
    loading = false;
    if (wantLatest && d.latest) {
      setParams({ season: String(d.latest.season), week: String(d.latest.week) }); // in place: the default, no Back step
      return;
    }
    list = d;
    items = d.items.filter((f) => validId(f.video_id));
    restoreScroll();
  }
  function loadMore() {
    if (!list || more) return;
    const next = page + 1;
    moreCtl?.abort();
    const ctl = (moreCtl = new AbortController());
    more = true;
    getFilm<FilmAnswer>(filmListPath({ level, season, week, position, q, type, channel, per_page: PER_PAGE, page: next }), ctl.signal)
      .then((d) => {
        more = false;
        page = next;
        const seen = new Set(items.map(itemKey));
        items = [...items, ...d.items.filter((f) => validId(f.video_id) && !seen.has(itemKey(f)))];
      })
      .catch((e) => {
        if (isAbort(e)) return;
        more = false;
        if (e instanceof Unauthorized) onauth();
        else error = errorWords(e);
      });
  }
  // the college opponent box narrows what is loaded (the API has no opponent filter)
  const oppNorm = $derived(opp.trim().toLowerCase());
  const shown = $derived(oppNorm ? items.filter((f) => (f.opponent ?? "").toLowerCase().includes(oppNorm)) : items);
  const total = $derived(list?.total ?? 0);
  const ready = $derived(!!list && list.available !== false && shown.length > 0);

  // ---- the pick: ?v=<video>&who=<gsis | class-athlete>&vs=<season>; none → the list's first
  const v = $derived(P("v"));
  const who = $derived(P("who"));
  const vs = $derived(int(P("vs")));
  const whoKey = (f: FilmItem) => (f.level === "college" || level === "college" ? `${f.player?.class_year ?? ""}-${f.player?.athlete_id ?? ""}` : (f.player?.gsis_id ?? ""));
  // the picked player's own film ("More of …"; also finds a pick that is not on this page of the list)
  let mine = $state<FilmItem[]>([]);
  let mineFor = $state<string | null>(null);
  let college = $state<PlayerFilm["college"]>(null);
  // whose film to read: the pick's player, else the list's first (never through `picked`, which reads the answer)
  const wantWho = $derived(who ?? (shown[0] ? whoKey(shown[0]) : null));
  const wantSeason = $derived(who ? vs : (shown[0]?.season ?? null));
  $effect(() => {
    const w = wantWho;
    const lv = level;
    mine = [];
    mineFor = null;
    college = null;
    if (!w) return;
    let path: string | null = null;
    if (lv === "nfl" && /^[0-9A-Za-z-]{4,20}$/.test(w)) path = playerFilmPath(w, wantSeason);
    const m = w.match(/^(\d{4})-([0-9A-Za-z]{1,20})$/);
    if (lv === "college" && m) path = prospectFilmPath(Number(m[1]), m[2]);
    if (!path) return;
    const ctl = new AbortController();
    getFilm<PlayerFilm | ProspectFilm>(path, ctl.signal)
      .then((d) => {
        if (!d.available) return;
        mine = d.items.filter((f) => validId(f.video_id));
        mineFor = w;
        college = "college" in d ? d.college : null;
      })
      .catch((e) => {
        if (!isAbort(e) && e instanceof Unauthorized) onauth();
      });
    return () => ctl.abort();
  });
  const picked = $derived.by((): FilmItem | null => {
    if (v && validId(v)) {
      const hit =
        items.find((f) => f.video_id === v && (!who || whoKey(f) === who)) ??
        (mineFor === who ? mine.find((f) => f.video_id === v) : undefined) ??
        items.find((f) => f.video_id === v);
      if (hit) return hit;
    }
    return shown[0] ?? null;
  });
  const pickedWho = $derived(picked ? (who && v === picked.video_id ? who : whoKey(picked)) : null);
  const playerName = $derived(picked?.player?.name ?? (mineFor === who ? mine[0]?.player?.name : null) ?? "this player");
  const others = $derived(mineFor && mineFor === pickedWho ? mine.filter((f) => f.video_id !== picked?.video_id) : []);
  let start = $state(0);
  $effect(() => {
    void picked?.video_id;
    start = 0;
  });

  // ---- focus and scroll: a pick focuses the player's heading (a phone scrolls to it); Browse jumps back to the row
  let playerHead = $state<HTMLElement | null>(null);
  let resultsHead = $state<HTMLElement | null>(null);
  let resultsBox = $state<HTMLElement | null>(null);
  let innerW = $state(1300);
  const phone = $derived(innerW <= 800);

  function pick(f: FilmItem) {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for the link, never observed
    const qs = new URLSearchParams(route.current.params);
    qs.set("v", f.video_id);
    qs.set("who", whoKey(f));
    if (f.season) qs.set("vs", String(f.season));
    else qs.delete("vs");
    navigate(`/film?${qs.toString()}`, { keepScroll: true }); // a new entry: Back returns to the last pick
    // after the frame paints (not tick(): a microtask queued before the router's re-render lets App's {#await} show its
    // pending branch for a moment, which would mount the screen afresh and drop the focus)
    requestAnimationFrame(() => {
      if (phone) playerHead?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
      playerHead?.focus({ preventScroll: true });
    });
  }
  function browse() {
    const row = picked ? resultsBox?.querySelector<HTMLElement>(`[data-key="${CSS.escape(itemKey(picked))}"]`) : null;
    (row ?? resultsHead)?.scrollIntoView({ behavior: scrollBehavior(), block: row ? "center" : "start" });
    (row ?? resultsHead)?.focus({ preventScroll: true });
  }
  function toPlayer() {
    playerHead?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
    playerHead?.focus({ preventScroll: true });
  }

  // ---- filters: in the URL, rewritten in place (typing waits a moment); a pick goes when the filters change
  const FILTERS = ["season", "week", "position", "q", "type", "channel", "opp"];
  function filter(updates: Record<string, string | null>) {
    setParams({ ...updates, v: null, who: null, vs: null });
  }
  function clearAll() {
    const u: Record<string, string | null> = { v: null, who: null, vs: null };
    for (const k of FILTERS) u[k] = null;
    if (level === "nfl") u.week = "all"; // every week, not the latest
    setParams(u);
    qText = "";
    oppText = "";
  }
  const anyFilter = $derived(FILTERS.some((k) => P(k) !== null && !(k === "week" && P(k) === "all")));
  function mode(k: string) {
    if (k === level) return;
    const u: Record<string, string | null> = { level: k === "college" ? "college" : null, v: null, who: null, vs: null };
    for (const f of FILTERS) u[f] = null;
    setParams(u);
    qText = "";
    oppText = "";
  }
  let qText = $state(P("q") ?? "");
  let oppText = $state(P("opp") ?? "");
  let timer: ReturnType<typeof setTimeout> | undefined;
  function typed(k: "q" | "opp", text: string) {
    clearTimeout(timer);
    timer = setTimeout(() => filter({ [k]: text.trim() || null }), 300);
  }
  // Back / a link changes the URL: the boxes follow it
  $effect(() => {
    const a = q;
    const b = opp;
    if (document.activeElement?.getAttribute("data-testid") !== "film-q") qText = a;
    if (document.activeElement?.getAttribute("data-testid") !== "film-opp") oppText = b;
  });

  const facets = $derived(list?.facets ?? { seasons: [], weeks: [], positions: [], channels: [] });
  const scoring = $derived(isRef(league) ? refScoringLabel(league) : (options.find((o) => o.league_id === league)?.name ?? null));
  const head = $derived.by(() => {
    if (!list) return "";
    const where = level === "nfl" ? (season ? `${season}${week ? `, Week ${week}` : ", every week"}` : "every season") : season ? `the ${season} season` : "every season";
    return `${total} upload${total === 1 ? "" : "s"} of ${level === "nfl" ? "NFL" : "college"} players · ${where}`;
  });
  const prospectPath = $derived.by(() => {
    if (level !== "college" || !pickedWho) return null;
    const m = pickedWho.match(/^(\d{4})-([0-9A-Za-z]{1,20})$/);
    return m ? `/prospects/${m[1]}/${m[2]}` : null;
  });
  const collegePath = $derived(college && /^\/prospects\/\d{4}\/[0-9A-Za-z]+(-[a-z0-9-]*)?$/.test(college.path) ? college.path : null);
  const ctx = $derived({ league, team });
</script>

<svelte:window bind:innerWidth={innerW} />

<main class="space-y-4" data-testid="film-room" data-level={level}>
  <ScreenHead eyebrow="Research · Film Room" title="Film Room" testid="film-head">
    {#snippet answer()}
      <span data-testid="film-answer">{head || "Film of NFL players and college prospects, from YouTube uploaders we credit under every video."}</span>
    {/snippet}
  </ScreenHead>

  <Tabs label="League level" testid="film-mode" current={level} onpick={mode} items={[{ key: "nfl", label: "NFL" }, { key: "college", label: "College" }]} />

  <!-- a phone: the player, then the filters and the list; from 801 px the filters across the top, the list left and
       the player right -->
  <div class="flex flex-col gap-4 min-[801px]:grid min-[801px]:grid-cols-[minmax(17rem,24rem)_minmax(0,1fr)] min-[801px]:items-start min-[801px]:gap-x-6">
      <!-- the player: first on a phone, right of the list from 801 px -->
      {#if ready && picked}
      <section class="order-1 min-w-0 max-w-[44rem] min-[801px]:col-start-2 min-[801px]:row-start-2" aria-labelledby="film-player-h" data-testid="film-player">
          <header class="mb-2 flex items-start gap-2">
            <span class="mt-1"><PosBadge pos={picked.player?.position} size="md" /></span>
            <div class="min-w-0 flex-1">
              <h2 id="film-player-h" bind:this={playerHead} tabindex="-1" class="text-xl leading-tight font-bold text-ink outline-none" data-testid="film-player-name">
                {picked.player?.name ?? "Unknown player"}
              </h2>
              <p class="text-sm text-ink-2" data-testid="film-player-when">
                {picked.team ?? picked.player?.team ?? picked.player?.school ?? ""}{picked.team ?? picked.player?.team ?? picked.player?.school ? " · " : ""}{whenWords(picked)} ·
                {TYPE_WORDS[picked.section]}
              </p>
            </div>
          </header>
          <FilmPlayer item={picked} {start} title={`${picked.player?.name ?? "Film"}: ${picked.title ?? whenWords(picked)} (YouTube)`} testid="film-frame" linkTestid="film-linkonly" />
          <FilmCredit item={picked} {start} prefix="film" />
          <FilmMarkers item={picked} {start} onpick={(s) => (start = s)} testid="film-markers" />
          {#if picked.coverage_words}
            <p class="mt-2 text-xs text-ink-3">{picked.coverage_words}{picked.verified ? " (checked by our editor)" : ""}.</p>
          {/if}
          {#if level === "nfl" && picked.player?.gsis_id}
            <FilmGameLine gsis={picked.player.gsis_id} {league} item={picked} {onauth} {scoring} testid="film-line" />
          {/if}
          <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
            {#if picked.player?.gsis_id}
              <a class="ll-link" href={withContext(`/player/${encodeURIComponent(picked.player.gsis_id)}`, ctx)} data-testid="film-player-card">His player card ›</a>
            {/if}
            {#if prospectPath}<a class="ll-link" href={prospectPath} data-testid="film-prospect">His prospect page ›</a>{/if}
            {#if collegePath}<a class="ll-link" href={collegePath} data-testid="film-college">College film ›</a>{/if}
          </div>
          {#if others.length}
            <div class="mt-4" data-testid="film-more">
              <h3 class="ll-label mb-1.5">More of {playerName}</h3>
              <FilmList items={others} selected={null} onselect={pick} showPlayer={false} testid="film-more-list" label={`More of ${playerName}`} />
            </div>
          {/if}
          <p class="mt-3 text-xs text-ink-3">
            Videos made and posted by others; they play from YouTube, which sets its own cookies once you press play. Which player and game a video shows is our
            call; the uploader does not endorse this site.
          </p>
          <div class="mt-3 min-[801px]:hidden">
            <button type="button" class="ll-control w-full text-sm" onclick={browse} data-testid="film-browse">Browse film <span aria-hidden="true">↓</span></button>
          </div>
      </section>
      {/if}

  <form class="order-2 flex flex-wrap items-end gap-2 min-[801px]:col-span-2 min-[801px]:row-start-1" role="search" aria-label="Filter film" data-testid="film-filters" onsubmit={(e) => e.preventDefault()}>
    <label class="flex min-w-0 flex-1 basis-48 flex-col gap-1">
      <span class="ll-label">Player</span>
      <input
        class="ll-input min-h-11 py-1.5 text-sm"
        type="search"
        placeholder="Search a name"
        autocomplete="off"
        bind:value={qText}
        oninput={() => typed("q", qText)}
        data-testid="film-q"
      />
    </label>
    <label class="flex flex-col gap-1">
      <span class="ll-label">Season</span>
      <select class="ll-input min-h-11 py-1.5 text-sm" value={season === null ? "" : String(season)} onchange={(e) => filter({ season: e.currentTarget.value || null, week: level === "nfl" ? "all" : null })} data-testid="film-season">
        <option value="">All seasons</option>
        {#each facets.seasons as s (s)}<option value={String(s)}>{s}</option>{/each}
        {#if season !== null && !facets.seasons.includes(season)}<option value={String(season)}>{season}</option>{/if}
      </select>
    </label>
    {#if level === "nfl"}
      <label class="flex flex-col gap-1">
        <span class="ll-label">Week</span>
        <select class="ll-input min-h-11 py-1.5 text-sm" value={week === null ? "all" : String(week)} onchange={(e) => filter({ week: e.currentTarget.value })} data-testid="film-week">
          <option value="all">All weeks</option>
          {#each facets.weeks as w (w)}<option value={String(w)}>Week {w}</option>{/each}
          {#if week !== null && !facets.weeks.includes(week)}<option value={String(week)}>Week {week}</option>{/if}
        </select>
      </label>
    {:else}
      <label class="flex min-w-0 basis-36 flex-col gap-1">
        <span class="ll-label">Opponent</span>
        <input class="ll-input min-h-11 py-1.5 text-sm" type="search" placeholder="e.g. Texas" autocomplete="off" bind:value={oppText} oninput={() => typed("opp", oppText)} data-testid="film-opp" />
      </label>
    {/if}
    <label class="flex flex-col gap-1">
      <span class="ll-label">Position</span>
      <select class="ll-input min-h-11 py-1.5 text-sm" value={position ?? ""} onchange={(e) => filter({ position: e.currentTarget.value || null })} data-testid="film-position">
        <option value="">All</option>
        {#each facets.positions as p (p)}<option value={p}>{p}</option>{/each}
        {#if position && !facets.positions.includes(position)}<option value={position}>{position}</option>{/if}
      </select>
    </label>
    <label class="flex flex-col gap-1">
      <span class="ll-label">Type</span>
      <select class="ll-input min-h-11 py-1.5 text-sm" value={type ?? ""} onchange={(e) => filter({ type: e.currentTarget.value || null })} data-testid="film-type">
        <option value="">All types</option>
        <option value="highlights">Highlights</option>
        <option value="game">Game film</option>
        <option value="season">Season cuts</option>
      </select>
    </label>
    {#if facets.channels.length || channel}
      <label class="flex min-w-0 flex-col gap-1">
        <span class="ll-label">Source</span>
        <select class="ll-input min-h-11 max-w-60 py-1.5 text-sm" value={channel ?? ""} onchange={(e) => filter({ channel: e.currentTarget.value || null })} data-testid="film-channel">
          <option value="">Every uploader</option>
          {#each facets.channels as c (c.channel_id)}<option value={c.channel_id}>{c.channel}</option>{/each}
          {#if channel && !facets.channels.some((c) => c.channel_id === channel)}<option value={channel}>This uploader</option>{/if}
        </select>
      </label>
    {/if}
    {#if anyFilter}
      <button type="button" class="ll-control min-h-11 text-sm" onclick={clearAll} data-testid="film-clear-top">Clear filters</button>
    {/if}
  </form>

      <!-- the results -->
      <section class="order-3 min-w-0 min-[801px]:col-start-1 min-[801px]:row-start-2" aria-labelledby="film-results-h" bind:this={resultsBox} data-testid="film-results">
        {#if error && !list}
          <p class="ll-error" data-testid="film-error">{error}</p>
        {:else if !list || (loading && !items.length)}
          <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-20"></div><div class="ll-skel h-20"></div></div>
        {:else if list.available === false}
          <p class="ll-empty" data-testid="film-unavailable">{list.words ?? "The film library is not available right now."}</p>
        {:else if !shown.length}
          <div class="rounded-lg border border-line bg-surface p-5 text-center" data-testid="film-empty">
            <p class="text-base text-ink-2">No film matches these filters.</p>
            <button type="button" class="ll-control mt-3" onclick={clearAll} data-testid="film-clear">Clear filters</button>
          </div>
        {:else}
          <div class="mb-1.5 flex items-center justify-between gap-2">
            <h2 id="film-results-h" bind:this={resultsHead} tabindex="-1" class="ll-label outline-none">
              {shown.length} of {oppNorm ? shown.length : total} shown
            </h2>
            {#if picked}
              <button type="button" class="text-sm font-semibold text-accent min-[801px]:hidden" onclick={toPlayer} data-testid="film-to-player"
                ><span aria-hidden="true">↑</span> Back to the player</button
              >
            {/if}
          </div>
          <FilmList items={shown} selected={picked ? itemKey(picked) : null} onselect={pick} testid="film-list" label="Film results" />
          {#if items.length < total}
            <button type="button" class="ll-control mt-3 w-full text-sm" disabled={more} onclick={loadMore} data-testid="film-more-btn">{more ? "Loading…" : `Load more (${total - items.length} left)`}</button>
          {/if}
          {#if error}<p class="ll-error mt-2">{error}</p>{/if}
          {#if list.words}<p class="mt-2 text-xs text-ink-3">{list.words}</p>{/if}
        {/if}
      </section>
  </div>
</main>
