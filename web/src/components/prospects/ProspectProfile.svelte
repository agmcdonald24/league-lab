<script lang="ts">
  // ---- DY-10 (Iteration 39): one prospect, a page of its own (/prospects/<class>/<athlete id>-<slug>, the public page's
  // canonical path; a ranked player with no board row opens on /prospects?player=rk:<key>). Overview, Production,
  // Rankings, Film: only what the board has — nothing estimated. A provider's own rank appears only when its terms were
  // checked (rk.src carries only those); the NFL draft rank only when that source is cleared too.
  import { collegeLogPath, prospectFilmPath, type CollegeLog, type FilmItem, type Prospect, type ProspectFilm, type ProspectRankings, type RankFormat } from "../../lib/api";
  import { Remote } from "../../lib/remote.svelte";
  import Headshot from "../Headshot.svelte";
  import PosBadge from "../PosBadge.svelte";
  import FilmCredit from "../film/FilmCredit.svelte"; // ---- DY-8b: the shared film pieces
  import FilmMarkers from "../film/FilmMarkers.svelte";
  import FilmPlayer from "../film/FilmPlayer.svelte";
  import { getFilm, isAbort, scrollBehavior, validId } from "../../lib/film";
  import CollegeLogView from "../film/CollegeLogView.svelte"; // ---- DY-11: the reel, the season's totals and the game log
  import Tabs from "../Tabs.svelte";
  import { navigate, route, setParams } from "../../lib/router.svelte";

  let {
    x,
    classYear,
    rk,
    rf,
    onauth,
    onback,
  }: { x: Prospect; classYear: number; rk: ProspectRankings | null; rf: RankFormat; onauth: () => void; onback: () => void } = $props();

  const fmtWord = (f: RankFormat) => (f === "1qb" ? "1QB" : "Superflex");
  const n = (v: number | null | undefined, digits = 0) =>
    v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits });
  const ratio = (a: number | null, b: number | null, digits = 1) => (a !== null && b !== null && b > 0 ? n(a / b, digits) : "—");
  const games = (v: number | null) => `${n(v)} game${v === 1 ? "" : "s"}`;
  const onBoard = $derived(x.on_board !== false);
  const nflShown = $derived((rk?.sources ?? []).some((s) => s.shown && s.kind === "nfl_draft"));
  const shownSources = $derived((rk?.sources ?? []).filter((s) => s.shown && s.kind === "fantasy_rookie"));
  const hidden = $derived((rk?.sources ?? []).filter((s) => !s.shown));
  const eligibility = $derived(
    x.eligible === "yes" ? "Draft-eligible in " + classYear : x.eligible === "if redshirted" ? "Eligible only if redshirted (the roster file cannot say)" : null,
  );

  // Production: the season's line, with the efficiency numbers that line implies (no estimate added)
  type Stat = { label: string; value: string; hint?: string };
  // ---- DY-11: one total per season on this page: the board's line, which says its one source (`stats_source`: the
  // same box scores his game log adds up, else the play file whole). Only an answer from before the sources asks the
  // log for its totals.
  let seasonLog = $state<CollegeLog | null>(null);
  const seasonLogPath = $derived(!x.stats_source && x.games !== null && x.athlete_id && onBoard && x.season ? collegeLogPath(classYear, x.athlete_id, x.season) : null);
  $effect(() => {
    const p = seasonLogPath;
    seasonLog = null;
    if (!p) return;
    const ctl = new AbortController();
    getFilm<CollegeLog>(p, ctl.signal)
      .then((d) => (seasonLog = d && d.available !== false ? d : null))
      .catch(() => (seasonLog = null));
    return () => ctl.abort();
  });
  const boxTotals = $derived(seasonLog?.totals && seasonLog.totals.season === x.season && seasonLog.athlete_id === x.athlete_id ? seasonLog.totals : null);
  const L = $derived.by(() => {
    const t = boxTotals;
    if (!t) return { box: x.stats_source === "box", games: x.games, pass_cmp: x.pass_cmp, pass_att: x.pass_att, pass_yds: x.pass_yds, pass_td: x.pass_td, pass_int: x.pass_int, rush_att: x.rush_att, rush_yds: x.rush_yds, rush_td: x.rush_td, rec: x.rec, rec_yds: x.rec_yds, rec_td: x.rec_td };
    const v = (k: keyof typeof t.stats) => {
      const z = t.stats[k];
      return typeof z === "number" && Number.isFinite(z) ? z : 0;
    };
    return {
      box: true,
      games: t.games_with_stats,
      pass_cmp: v("pass_cmp"),
      pass_att: v("pass_att"),
      pass_yds: v("pass_yds"),
      pass_td: v("pass_td"),
      pass_int: v("pass_int"),
      rush_att: v("rush_att"),
      rush_yds: v("rush_yds"),
      rush_td: v("rush_td"),
      rec: v("rec"),
      rec_yds: v("rec_yds"),
      rec_td: v("rec_td"),
    };
  });
  // what the line rests on: "from box scores", with the coverage when a game's is missing
  const sourceWords = $derived(
    L.box
      ? x.box_games != null && x.team_games != null && x.box_games < x.team_games
        ? `from box scores, ${x.box_games} of the team's ${x.team_games} games`
        : "from box scores"
      : x.stats_source === "play" ? `from play-by-play${x.points === null ? "; touchdowns not known" : ""}` : null,
  );
  // the card's line: the box scores' in full, else the board's words
  const cardLine = $derived.by(() => {
    if (!L.box) return x.line;
    const catches = (v: number | null) => `${n(v)} ${v === 1 ? "catch" : "catches"}`;
    const parts =
      x.position === "QB"
        ? [`${n(L.pass_yds)} pass yds`, `${n(L.pass_td)} TD`, `${n(L.pass_int)} INT`]
        : x.position === "RB"
          ? [`${n(L.rush_yds)} rush yds`, `${n(L.rush_td)} TD`, L.rec ? catches(L.rec) : null]
          : [catches(L.rec), `${n(L.rec_yds)} yds`, `${n(L.rec_td)} TD`];
    return `${parts.filter(Boolean).join(", ")} in ${games(L.games)} · ${sourceWords}`;
  });
  const noTd = (v: number | null) => (v === null ? "the play-by-play file misses touchdowns" : undefined);
  const production = $derived.by((): { title: string; stats: Stat[] }[] => {
    const out: { title: string; stats: Stat[] }[] = [];
    if (L.pass_att)
      out.push({
        title: "Passing",
        stats: [
          { label: "Comp / Att", value: `${n(L.pass_cmp)} / ${n(L.pass_att)}` },
          { label: "Comp %", value: L.pass_cmp === null ? "—" : n((100 * L.pass_cmp) / L.pass_att, 1) },
          { label: "Yards", value: n(L.pass_yds) },
          { label: "Yards / att", value: ratio(L.pass_yds, L.pass_att) },
          { label: "TD", value: n(L.pass_td), hint: noTd(L.pass_td) },
          { label: "INT", value: n(L.pass_int) },
        ],
      });
    if (L.rush_att)
      out.push({
        title: "Rushing",
        stats: [
          { label: "Carries", value: n(L.rush_att) },
          { label: "Yards", value: n(L.rush_yds) },
          { label: "Yards / carry", value: ratio(L.rush_yds, L.rush_att) },
          { label: "TD", value: n(L.rush_td), hint: noTd(L.rush_td) },
        ],
      });
    if (L.rec)
      out.push({
        title: "Receiving",
        stats: [
          { label: "Catches", value: n(L.rec) },
          { label: "Yards", value: n(L.rec_yds) },
          { label: "Yards / catch", value: ratio(L.rec_yds, L.rec) },
          { label: "Yards / game", value: ratio(L.rec_yds, L.games) },
          { label: "TD", value: n(L.rec_td), hint: noTd(L.rec_td) },
        ],
      });
    return out;
  });

  // Film (DY-8): the hand-picked tape leads, then approved film; the list is read only when the library has some
  const fr = new Remote<ProspectFilm>();
  $effect(() => fr.load(x.athlete_id && (x.film ?? 0) > 0 ? prospectFilmPath(classYear, x.athlete_id) : null, onauth));
  // ---- DY-8b: the board's raw pin, when the library has nothing for him, is unchecked: a link to YouTube only, never
  // assumed embeddable (docs/FILM_ROOM.md); an id that fails the check draws nothing
  const pinOnly = (p: Prospect): FilmItem[] =>
    validId(p.youtube_id)
      ? [
          {
            video_id: p.youtube_id, kind: "pin", section: "highlights", title: null, channel: null, channel_url: null, published: null,
            length: null, season: null, phase: null, opponent: null, scope: null, coverage: null, coverage_words: null, verified: false,
            embed: false, watch_url: `https://www.youtube.com/watch?v=${p.youtube_id}`, markers: [],
          },
        ]
      : [];
  const films = $derived(
    (fr.data?.available && fr.data.athlete_id === x.athlete_id && fr.data.items.length ? fr.data.items : pinOnly(x)).filter((f) => validId(f.video_id)),
  );
  let pick = $state<string | null>(null);
  let start = $state(0);
  $effect(() => {
    void x.id;
    pick = null;
    start = 0;
  });
  const playing = $derived(films.find((f) => f.video_id === pick) ?? films[0] ?? null);
  const SECTIONS: [FilmItem["section"], string][] = [
    ["highlights", "Highlights"],
    ["game", "Game film"],
    ["season", "Season cuts"], // ---- DY-8b
  ];
  const filmWords = (f: FilmItem) =>
    [f.season, f.phase === "post" ? "postseason" : null, f.opponent ? `vs ${f.opponent}` : null, f.coverage_words, f.length]
      .filter((v) => v !== null && v !== "")
      .join(" · ");
  const choose = (f: FilmItem, at = 0) => {
    pick = f.video_id;
    start = at;
  };
  // ---- DY-8b round 3: his footage in the Film Room by canonical id (class:athlete), every game and reel of his
  // ---- DY-11: and the Film Room keeps what is on screen here: the resolved season, the game (vs), the upload (v), the filter
  const roomHref = $derived.by(() => {
    if (!x.athlete_id || !/^[0-9A-Za-z]{1,20}$/.test(x.athlete_id)) return null;
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for the link, never observed
    const qs = new URLSearchParams({ level: "college", player: `${classYear}:${x.athlete_id}` });
    const params = route.current.params;
    const season = hasLog && clog?.season ? clog.season : seasonAsked;
    if (season) qs.set("season", String(season));
    for (const k of ["vs", "v", "log"]) {
      const val = params.get(k);
      if (val) qs.set(k, val);
    }
    return `/film?${qs.toString()}`;
  });
  function toFilm(e: MouseEvent) {
    e.preventDefault();
    const h = document.getElementById("pr-film-h");
    h?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
    h?.focus({ preventScroll: true });
  }
  // ---- DY-11 (docs/COLLEGE_FILM.md § 4): his college game log. When the API has one, the first screen offers the
  // season reel (its year said) and the game log; Production holds Season totals / Game log; the log's view carries
  // the one player (the older Film section steps aside). No log (an older API, a ranked player off the board): the
  // page stays as it was.
  const seasonAsked = $derived.by(() => {
    const s = route.current.params.get("season");
    return s && /^\d{4}$/.test(s) ? Number(s) : null;
  });
  let clog = $state<CollegeLog | null>(null);
  let clogFor = $state<string | null>(null);
  const logPath = $derived(x.athlete_id && onBoard ? collegeLogPath(classYear, x.athlete_id, seasonAsked) : null);
  $effect(() => {
    const p = logPath;
    if (!p) {
      clog = null;
      clogFor = null;
      return;
    }
    const ctl = new AbortController();
    getFilm<CollegeLog>(p, ctl.signal)
      .then((d) => {
        clog = d && d.available !== false ? d : null;
        clogFor = x.athlete_id;
      })
      .catch((e) => {
        if (isAbort(e)) return;
        clog = null;
        clogFor = x.athlete_id;
      });
    return () => ctl.abort();
  });
  const hasLog = $derived(!!clog && clogFor === x.athlete_id);
  const prodTab = $derived(hasLog && route.current.params.get("prod") !== "totals" ? "log" : "totals");
  const reelItem = $derived(clog?.featured?.item && validId(clog.featured.item.video_id) ? clog.featured.item : null);
  const older = $derived(!reelItem && clog?.older_reel && validId(clog.older_reel.item.video_id) ? clog.older_reel : null);
  let innerW = $state(1300);
  function hrefWith(updates: Record<string, string | null>): string {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for a link, never observed
    const qs = new URLSearchParams(location.search);
    for (const [k, val] of Object.entries(updates)) {
      if (val === null) qs.delete(k);
      else qs.set(k, val);
    }
    const q = qs.toString();
    return `${location.pathname}${q ? `?${q}` : ""}`;
  }
  function toLog(focus: "log" | "player") {
    requestAnimationFrame(() => {
      const el = document.querySelector<HTMLElement>(focus === "player" ? '[data-testid="cl-panel"]' : "#cl-log-h") ?? document.getElementById("pr-prod");
      el?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
      (focus === "log" ? document.getElementById("cl-log-h") : el?.querySelector<HTMLElement>('[data-testid="cl-sel-head"]'))?.focus({ preventScroll: true });
    });
  }
  function watchReel(e: MouseEvent) {
    if (!reelItem || e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    if (innerW < 1024) {
      // a phone: the sheet opens on the reel (a new entry: Back closes it)
      navigate(hrefWith({ season: clog?.season ? String(clog.season) : null, prod: null, vs: null, v: reelItem.video_id }), { keepScroll: true, state: { collegePick: true } });
      return;
    }
    setParams({ prod: null, vs: null, v: null });
    toLog("player");
  }
  function openLog(e: MouseEvent) {
    e.preventDefault();
    setParams({ prod: null });
    toLog("log");
  }
  function openSeason(e: MouseEvent, season: number) {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    navigate(hrefWith({ season: String(season), prod: null, vs: null, v: null }), { keepScroll: true });
    toLog("log");
  }
  // "13 games with stats · 2 with film · 87 rec · 1,243 yds · 12 TD": a season's line, its totals when the log has them
  const seasonWords = (s: { season: number; games_with_stats: number; games_with_film: number }) => {
    const t = clog?.totals && clog.totals.season === s.season ? clog.totals.stats : boxTotals && boxTotals.season === s.season ? boxTotals.stats : s.season === x.season && L.box ? L : null;
    const line = !t
      ? null
      : clog?.line.includes("rec")
        ? `${n(t.rec)} rec · ${n(t.rec_yds)} yds · ${n(t.rec_td)} TD`
        : clog?.line.includes("rush_att")
          ? `${n(t.rush_att)} car · ${n(t.rush_yds)} yds · ${n(t.rush_td)} TD`
          : `${n(t.pass_yds)} pass yds · ${n(t.pass_td)} TD · ${n(t.pass_int)} INT`;
    return [`${games(s.games_with_stats)} with stats`, `${s.games_with_film} with film`, line].filter(Boolean).join(" · ");
  };
  const espn = $derived(x.athlete_id ? `https://www.espn.com/college-football/player/_/id/${encodeURIComponent(x.athlete_id)}` : null);
</script>

<svelte:window bind:innerWidth={innerW} />

<article class="space-y-5" data-testid="pr-profile" aria-labelledby="pr-profile-name">
  <button type="button" class="text-sm font-semibold text-accent hover:underline" data-testid="pr-profile-back" onclick={onback}>← {classYear} Rookie Big Board</button>

  <!-- Overview -->
  <header class="flex flex-wrap items-start gap-4" data-testid="pr-overview">
    <span class="sm:hidden"><Headshot url={x.headshot_url} name={x.name} size={64} eager /></span><span class="hidden sm:block"><Headshot url={x.headshot_url} name={x.name} size={88} eager /></span>
    <div class="min-w-0 flex-1">
      <h1 id="pr-profile-name" class="text-2xl leading-tight font-bold text-ink sm:text-3xl" data-testid="pr-profile-name">{x.name}</h1>
      <p class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-2">
        <PosBadge pos={x.position} size="md" />
        <span>{x.school ?? "School unknown"}{x.conference ? ` · ${x.conference}` : ""}{x.level ? ` (${x.level})` : ""}</span>
      </p>
      <dl class="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {#if x.year_word}<div class="flex gap-1.5"><dt class="text-ink-3">Class</dt><dd class="font-semibold text-ink">{x.year_word}</dd></div>{/if}
        {#if x.height_words}<div class="flex gap-1.5"><dt class="text-ink-3">Height</dt><dd class="font-semibold text-ink">{x.height_words}</dd></div>{/if}
        {#if x.weight_lb}<div class="flex gap-1.5"><dt class="text-ink-3">Weight</dt><dd class="font-semibold text-ink">{x.weight_lb} lb</dd></div>{/if}
        {#if eligibility}<div class="flex gap-1.5"><dt class="sr-only">Eligibility</dt><dd class="text-ink-2">{eligibility}</dd></div>{/if}
      </dl>
      {#if x.tier || x.notes}
        <p class="mt-2 text-sm text-ink-2" data-testid="pr-profile-scouting">
          <span class="ll-label mr-1">ISAF Scouting Board</span>{x.our_rank ? `#${x.our_rank}` : ""}{x.tier ? ` · tier ${x.tier}` : ""}{x.notes ? ` — ${x.notes}` : ""}
        </p>
      {/if}
      <!-- ---- DY-8b round 3: the way to his film from the first screen: the section below, and all of it in the Film Room -->
      {#if hasLog && clog}
        <!-- ---- DY-11: the season reel (its year said) and the game log, right under who he is -->
        <div class="mt-3 flex flex-wrap items-center gap-2" data-testid="pr-log-entry">
          {#if reelItem}
            <a class="ll-control primary text-sm" href={hrefWith({ season: clog.season ? String(clog.season) : null, prod: null, vs: null, v: reelItem.video_id })} onclick={watchReel} data-testid="pr-watch-reel"
              ><span aria-hidden="true">▶</span> Watch {clog.featured?.season} season highlights</a
            >
          {:else if older}
            <a class="ll-control text-sm" href={hrefWith({ season: String(older.season), prod: null, vs: null, v: null })} onclick={(e) => openSeason(e, older.season)} data-testid="pr-older-reel"
              >{older.season} season highlights (an older season) ›</a
            >
          {/if}
          <a class="ll-control text-sm" href={hrefWith({ prod: null })} onclick={openLog} data-testid="pr-game-log">{clog.season} game log</a>
          {#if clog.newer_game_log && clog.newer_game_log.season !== clog.season}
            <a class="ll-control text-sm" href={hrefWith({ season: String(clog.newer_game_log.season), prod: null, vs: null, v: null })} onclick={(e) => openSeason(e, clog!.newer_game_log!.season)} data-testid="pr-newer-log"
              >{clog.newer_game_log.season} game log</a
            >
          {/if}
          {#if roomHref}<a class="ll-link text-sm" href={roomHref} data-testid="pr-film-room-top">All his film in the Film Room ›</a>{/if}
        </div>
      {:else if playing || roomHref}
        <p class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm" data-testid="pr-film-entry">
          {#if playing}<a class="ll-link font-semibold" href="#pr-film-h" onclick={toFilm} data-testid="pr-film-jump">▶ Watch film</a>{/if}
          {#if roomHref && (playing || (x.film ?? 0) > 0)}<a class="ll-link" href={roomHref} data-testid="pr-film-room-top">All his film in the Film Room ›</a>{/if}
        </p>
      {/if}
    </div>
  </header>

  <dl class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="pr-profile-ranks">
    {#each [["superflex", "Superflex"], ["1qb", "1QB"]] as [f, label] (f)}
      {@const c = x.rk?.[f as RankFormat]}
      <div class="rounded-lg border p-3 {f === rf ? 'border-accent bg-accent-soft' : 'border-line bg-surface'}">
        <dt class="ll-label">ISAF Consensus · {label}</dt>
        <dd class="tabnum mt-0.5 font-bold {c?.rank ? 'text-2xl text-ink' : 'text-lg text-ink-2'}">{c?.rank ? `#${c.rank}` : "Unranked"}</dd>
        <dd class="text-xs text-ink-3">{c?.rank ? `ranked by ${c.n} of ${c.of} sources` : "no source ranks him"}</dd>
      </div>
    {/each}
    {#if nflShown}
      <div class="rounded-lg border border-dashed border-line-strong p-3">
        <dt class="ll-label">NFL Draft big board</dt>
        <dd class="tabnum mt-0.5 font-bold text-ink-2 {x.rk?.nfl ? 'text-2xl' : 'text-lg'}">{x.rk?.nfl ? `#${x.rk.nfl}` : "Unranked"}</dd>
        <dd class="text-xs text-ink-3">real-draft projection, not fantasy</dd>
      </div>
    {/if}
    {#if onBoard && x.games !== null}
      <div class="rounded-lg border border-line bg-surface p-3">
        <dt class="ll-label">{x.season} season</dt>
        <dd class="tabnum mt-0.5 text-2xl font-bold text-ink">{n(L.games)} <span class="text-sm font-semibold text-ink-3">{L.box ? (L.games === 1 ? "game with stats" : "games with stats") : L.games === 1 ? "game" : "games"}</span></dd>
        <dd class="text-xs text-ink-3" data-testid="pr-season-line">{cardLine}</dd>
      </div>
    {/if}
  </dl>

  <!-- Production -->
  <section aria-labelledby="pr-prod" data-testid="pr-production">
    <h2 id="pr-prod" class="mb-2 text-lg font-bold text-ink">Production</h2>
    {#if hasLog}
      <div class="mb-3">
        <Tabs
          items={[{ key: "totals", label: "Season totals" }, { key: "log", label: "Game log" }]}
          current={prodTab}
          size="sm"
          label="Production view"
          testid="pr-prod-tabs"
          onpick={(k) => setParams({ prod: k === "totals" ? "totals" : null, ...(k === "totals" ? { vs: null, v: null } : {}) })}
        />
      </div>
    {/if}
    {#if hasLog && prodTab === "log" && x.athlete_id}
      <CollegeLogView classYear={classYear} athleteId={x.athlete_id} name={x.name} {onauth} showNewer={false} />
    {:else if !onBoard}
      <p class="text-sm text-ink-2" data-testid="pr-sheet-offboard">
        No college line in our files for {x.name}: he is ranked by outside sources but not on the season's roster as listed (a transfer, a
        name the roster spells differently, or a player we have not linked yet).
      </p>
    {:else if !production.length}
      <p class="text-sm text-ink-2">{x.games === null ? `We have no complete stat line for him in the ${x.season} season's files.` : `No passing, rushing or receiving in the ${x.season} season's files.`}</p>
    {:else}
      {#if hasLog && clog}
        <p class="mb-2 text-sm text-ink-2"><span class="ll-label mr-1" data-testid="pr-totals-year">{x.season} season</span>{games(L.games)}{L.box ? " with stats" : ""}{sourceWords ? ` · ${sourceWords}` : ""}</p>
      {:else}
        <p class="mb-3 text-sm text-ink-3">The {x.season} college season ({games(L.games)}{sourceWords ? `, ${sourceWords}` : ""}). One season only: earlier seasons are not in our files yet.</p>
      {/if}
      <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" data-testid="pr-sheet-stats">
        {#each production as g (g.title)}
          <div class="rounded-lg border border-line bg-surface p-3">
            <h3 class="ll-label mb-1.5">{g.title}</h3>
            <dl class="space-y-1 text-sm">
              {#each g.stats as s (s.label)}
                <div class="flex justify-between gap-3 border-b border-line pb-1 last:border-0">
                  <dt class="text-ink-3">{s.label}{#if s.hint}<span class="ml-1 cursor-help text-ink-3" title={s.hint} aria-label={s.hint}>ⓘ</span>{/if}</dt>
                  <dd class="tabnum font-semibold text-ink">{s.value}</dd>
                </div>
              {/each}
            </dl>
          </div>
        {/each}
      </div>
      {#if hasLog && clog}
        <!-- ---- DY-11: every season of his log, each with its own year -->
        <ul class="mt-3 divide-y divide-line rounded-lg border border-line bg-surface text-sm" data-testid="pr-seasons">
          {#each clog.seasons as s (s.season)}
            <li class="flex flex-wrap items-baseline justify-between gap-x-3 px-3 py-2">
              <span><span class="font-semibold text-ink">{s.season}</span> <span class="text-ink-3">{s.schools.join(" / ")}</span></span>
              <span class="tabnum text-ink-2">{seasonWords(s)}</span>
            </li>
          {/each}
        </ul>
      {/if}
      {#if x.points !== null && (x.stats_source || !L.box)}
        <p class="mt-2 text-xs text-ink-3">College half-PPR points: {n(x.points, 1)} ({n(x.ppg, 1)} per game) — a summary of volume, not a measure of NFL talent.</p>
      {/if}
    {/if}
  </section>

  <!-- Rankings -->
  {#if rk}
    <section aria-labelledby="pr-rank" data-testid="pr-sheet-ranks">
      <h2 id="pr-rank" class="mb-2 text-lg font-bold text-ink">Rankings</h2>
      {#if x.rk}
        {@const c = x.rk[rf]}
        <p class="text-sm text-ink-2">
          In {fmtWord(rf)}, {c?.rank ? `${c.n} of ${c.of} sources rank him` : "no source ranks him"}{c?.best != null
            ? `; their ranks run from ${c.best} to ${c.worst}${c.sd != null ? ` (standard deviation ${n(c.sd, 1)})` : ""}`
            : ""}. Rankings collected {rk.snapshot_words}.
        </p>
        {#if shownSources.length}
          <table class="mt-2 w-full max-w-md text-sm" data-testid="pr-sheet-sources">
            <thead><tr class="border-b border-line text-left"><th class="ll-label py-1">Source</th><th class="ll-label py-1 text-right">1QB</th><th class="ll-label py-1 text-right">Superflex</th></tr></thead>
            <tbody class="divide-y divide-line">
              {#each shownSources as s (s.source_id)}
                <tr>
                  <td class="py-1">{#if s.url}<a class="ll-link" href={s.url} rel="noopener" target="_blank">{s.name}</a>{:else}{s.name}{/if}</td>
                  <td class="tabnum py-1 text-right">{s.formats.includes("1qb") ? (x.rk.src[s.source_id]?.["1qb"] ?? "Unranked") : "n/a"}</td>
                  <td class="tabnum py-1 text-right">{s.formats.includes("superflex") ? (x.rk.src[s.source_id]?.superflex ?? "Unranked") : "n/a"}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        {/if}
        {#if hidden.length}
          <p class="mt-2 text-xs text-ink-3">
            Also in the consensus, not shown one by one until we have their permission: {hidden.filter((s) => s.kind === "fantasy_rookie").map((s) => s.name).join(", ")}.
          </p>
        {/if}
        <p class="mt-1 text-xs text-ink-3">One snapshot so far: rank movement appears once a second one is loaded.</p>
      {:else}
        <p class="text-sm text-ink-2">No outside ranking has him in either format (collected {rk.snapshot_words}).</p>
      {/if}
    </section>
  {/if}

  <!-- Film -->
  <section aria-labelledby="pr-film-h" data-testid="pr-film-section">
    <h2 id="pr-film-h" tabindex="-1" class="mb-2 outline-none text-lg font-bold text-ink">Film</h2>
    {#if hasLog}
      <!-- ---- DY-11: his film plays in the game log above (one player on the page) -->
      <p class="text-sm text-ink-2" data-testid="pr-film-in-log">
        His season reel and game film play in the game log above.
        {#if roomHref}<a class="ll-link" href={roomHref} data-testid="pr-film-room">All film of {x.name} in the Film Room ›</a>{/if}
      </p>
    {:else if playing}
      <div data-testid="pr-film" class="max-w-3xl">
        <!-- ---- DY-8b: the shared player (one keyed frame: a new frame per pick, so Back steps the page, not the video),
             the credit under it and the chapters -->
        <FilmPlayer item={playing} {start} title={`${x.name}: ${playing.title ?? "highlight tape"}`} testid="pr-sheet-tape" linkTestid="pr-film-linkonly" />
        <FilmCredit item={playing} {start} prefix="pr-film" />
        <FilmMarkers item={playing} {start} onpick={(s) => choose(playing, s)} testid="pr-film-markers" />
        {#if films.length > 1}
          <div class="mt-3 grid gap-4 sm:grid-cols-2">
            {#each SECTIONS as [sec, label] (sec)}
              {@const list = films.filter((f) => f.section === sec)}
              {#if list.length}
                <div>
                  <h3 class="ll-label mb-1">{label}</h3>
                  <ul class="divide-y divide-line" data-testid={`pr-film-${sec}`}>
                    {#each list as f (f.video_id)}
                      <li>
                        <button
                          type="button"
                          class="w-full py-1.5 text-left hover:bg-sunken/60 {f.video_id === playing.video_id ? 'font-semibold' : ''}"
                          aria-pressed={f.video_id === playing.video_id}
                          data-testid="pr-film-item"
                          onclick={() => choose(f)}
                        >
                          <span class="block text-sm text-ink">{f.video_id === playing.video_id ? "▶ " : ""}{f.title ?? "Our pick of his tape"}</span>
                          <span class="block text-xs text-ink-3">{filmWords(f) || (f.kind === "pin" ? "picked by us" : "")}{f.channel ? ` · ${f.channel}` : ""}{f.embed ? "" : " · on YouTube only"}</span>
                        </button>
                      </li>
                    {/each}
                  </ul>
                </div>
              {/if}
            {/each}
          </div>
        {/if}
        <p class="mt-2 text-xs text-ink-3">
          Videos made and posted by others; they play from YouTube, which sets its own cookies once you press play. Which player and game a video shows is
          our call; how much of the game it covers is the uploader's word unless marked verified.
        </p>
        {#if roomHref}<p class="mt-1 text-sm"><a class="ll-link" href={roomHref} data-testid="pr-film-room">All film of {x.name} in the Film Room ›</a></p>{/if}
      </div>
    {:else}
      <p class="text-sm text-ink-2" data-testid="pr-film-none">No film for {x.name} in our library yet.</p>
    {/if}
  </section>

  {#if espn}
    <p class="text-xs text-ink-3">
      Research further: <a class="ll-link" href={espn} rel="noopener" target="_blank">ESPN player page</a> · photo from ESPN, statistics from cfbfastR-data{x.updated
        ? ` · our note last changed ${x.updated}`
        : ""}
    </p>
  {/if}
</article>
