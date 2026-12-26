<script lang="ts">
  // ---- DY-11: a prospect's season of film and games (docs/COLLEGE_FILM.md § 4), on his page and in the College Film
  // Room. GET /api/prospects/{class}/{athlete}/log?season= ; the featured season reel (its year always said), the
  // season's totals next to their year, and the game log (CollegeGameLog). ONE player on the screen:
  // * From 1024 px: the player sits beside the log (sticky); Watch on a row plays that game there.
  // * Below: no player inline; Watch (or "Watch season highlights") opens a sheet with the opponent, the stat line, the
  //   player, the credit and the other uploads in a selector. Closing it (or the browser's Back) returns to the row.
  // * URL: `season` (explicit; never switched silently), `vs` (the game id), `v` (the upload), `log=film` (the filter).
  //   Every game or reel link carries the RESOLVED season, also when the visitor never picked one: the default season
  //   moves when a newer reel arrives, and an unpinned `vs`/`v` would then open another season's log.
  //   A Watch is a new history entry (Back returns to the row, the scroll unchanged: the page never moves under the
  //   sheet); another upload of the same game, the filter and the season rewrite the entry in place.
  // * An embed that fails (FilmPlayer: YouTube's onError) offers the next source of the same selection, else the link
  //   to YouTube. A missing video never removes the stat line; a season with no reel says so and offers the older reel
  //   with its year.
  import { onMount } from "svelte";
  import { collegeLogPath, Unauthorized, type CollegeLog, type CollegeLogRow, type FilmRoomItem } from "../../lib/api";
  import { dateWords, gameHead, lineKeys, lineWords, opponentWords, resultWords, selectionSources, statusText, totalTiles } from "../../lib/college-log";
  import { channelHref, coverageLabel, getFilm, isAbort, validId, watchHref } from "../../lib/film";
  import { clipFailed } from "../../lib/film-selection.svelte";
  import { navigate, route, setParams } from "../../lib/router.svelte";
  import { errorWords } from "../../lib/remote.svelte";
  import CollegeGameLog from "./CollegeGameLog.svelte";
  import FilmCredit from "./FilmCredit.svelte";
  import FilmMarkers from "./FilmMarkers.svelte";
  import FilmPlayer from "./FilmPlayer.svelte";

  let {
    classYear,
    athleteId,
    name,
    onauth,
    onlog,
    showNewer = true,
  }: {
    classYear: number;
    athleteId: string;
    name: string;
    onauth: () => void;
    onlog?: (log: CollegeLog | null, failed: boolean) => void;
    showNewer?: boolean;
  } = $props();

  const P = (k: string) => route.current.params.get(k);
  const seasonParam = $derived.by(() => {
    const s = P("season");
    return s && /^\d{4}$/.test(s) ? Number(s) : null;
  });
  const vs = $derived.by(() => {
    const s = P("vs");
    return s && /^[0-9A-Za-z_:-]{1,60}$/.test(s) ? s : null;
  });
  const v = $derived(validId(P("v")) ? P("v") : null);
  const filter = $derived<"all" | "film">(P("log") === "film" ? "film" : "all");

  // ---- the answer: one per (prospect, season asked); a newer ask aborts the older
  let log = $state<CollegeLog | null>(null);
  let loading = $state(true);
  let error = $state<string | null>(null);
  const path = $derived(collegeLogPath(classYear, athleteId, seasonParam));
  $effect(() => {
    const p = path;
    error = null;
    loading = true;
    const ctl = new AbortController();
    getFilm<CollegeLog>(p, ctl.signal)
      .then((d) => {
        loading = false;
        log = d && d.available !== false ? d : null;
        onlog?.(log, false);
      })
      .catch((e) => {
        if (isAbort(e)) return;
        loading = false;
        log = null;
        if (e instanceof Unauthorized) onauth();
        else if ((e as { status?: number })?.status === 404) onlog?.(null, false);
        else {
          error = errorWords(e);
          onlog?.(null, true);
        }
      });
    return () => ctl.abort();
  });

  // ---- the layout: the player beside the log from 1024 px, a sheet below
  let innerW = $state(1300);
  const sheetMode = $derived(innerW < 1024);
  let mounted = $state(false);
  onMount(() => (mounted = true));

  // ---- the selection: a game (vs, with an upload v of its player film or its condensed game), else a reel (v)
  const rows = $derived(log?.rows ?? []);
  const selRow = $derived(vs ? (rows.find((r) => r.game_id === vs) ?? null) : null);
  const missingGame = $derived(!!(vs && log && !selRow));
  const condensedMode = $derived(!!(selRow && v && !selRow.film.sources.some((f) => f.video_id === v) && selRow.film.condensed.some((f) => f.video_id === v)));
  const reels = $derived(log?.featured ? [log.featured.item, ...(log.featured.alternates ?? [])].filter((f) => validId(f.video_id)) : []);
  const olderReel = $derived(log?.older_reel && validId(log.older_reel.item.video_id) ? log.older_reel : null);
  const lastFilmed = $derived([...rows].reverse().find((r) => !!r.film?.lead) ?? null);
  type Sel = { kind: "game"; row: CollegeLogRow; sources: FilmRoomItem[]; condensed: boolean } | { kind: "reel"; season: number; sources: FilmRoomItem[]; older: boolean };
  const selection = $derived.by((): Sel | null => {
    if (!log) return null;
    if (selRow) return { kind: "game", row: selRow, sources: selectionSources(selRow, condensedMode), condensed: condensedMode };
    if (v && !vs) {
      if (reels.some((f) => f.video_id === v)) return { kind: "reel", season: log.featured!.season, sources: reels, older: false };
      if (olderReel && olderReel.item.video_id === v) return { kind: "reel", season: olderReel.season, sources: [olderReel.item], older: true };
    }
    return null;
  });
  // what plays when nothing is asked: the season's reel, else its latest filmed game (a season with no reel)
  const fallback = $derived.by((): Sel | null => {
    if (!log) return null;
    if (reels.length) return { kind: "reel", season: log.featured!.season, sources: reels, older: false };
    if (lastFilmed) return { kind: "game", row: lastFilmed, sources: selectionSources(lastFilmed, false), condensed: false };
    return null;
  });
  const shownSel = $derived(selection ?? (sheetMode ? null : fallback));
  const asked = $derived(!!(vs || v));
  const gone = $derived(!!(selection && v && !selection.sources.some((f) => f.video_id === v)));
  const playing = $derived.by((): FilmRoomItem | null => {
    const s = shownSel;
    if (!s || !s.sources.length) return null;
    return (v ? s.sources.find((f) => f.video_id === v) : undefined) ?? s.sources.find((f) => !clipFailed(f.video_id)) ?? s.sources[0];
  });
  const next = $derived.by((): FilmRoomItem | null => {
    const s = shownSel;
    if (!s || !playing) return null;
    const i = s.sources.findIndex((f) => f.video_id === playing.video_id);
    return s.sources.slice(i + 1).find((f) => !clipFailed(f.video_id)) ?? s.sources.slice(0, i).find((f) => !clipFailed(f.video_id)) ?? null;
  });
  let start = $state(0);
  $effect(() => {
    void playing?.video_id;
    start = 0;
  });

  // ---- links and moves
  function hrefWith(updates: Record<string, string | null>): string {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy for a link, never observed
    const qs = new URLSearchParams(typeof location === "undefined" ? "" : location.search);
    for (const [k, val] of Object.entries(updates)) {
      if (val === null) qs.delete(k);
      else qs.set(k, val);
    }
    const s = qs.toString();
    return `${typeof location === "undefined" ? "" : location.pathname}${s ? `?${s}` : ""}`;
  }
  // the season the log on screen resolved to (the API's default when none was asked), pinned into every game/reel link
  const seasonKey = $derived(log?.season ? String(log.season) : seasonParam ? String(seasonParam) : null);
  const hrefFor = (r: CollegeLogRow, f: FilmRoomItem) => {
    void route.current; // a link that follows the URL on screen
    return hrefWith({ season: seasonKey, vs: r.game_id, v: f.video_id });
  };
  let lastGame: string | null = null;
  // the selection's heading takes the focus (the sheet's on a phone, the panel's beside the log)
  const focusHead = () =>
    requestAnimationFrame(() =>
      document.querySelector<HTMLElement>(`[data-testid="${sheetMode ? "cl-sheet" : "cl-panel"}"] [data-testid="cl-sel-head"]`)?.focus({ preventScroll: true }),
    );
  function watch(r: CollegeLogRow, f: FilmRoomItem) {
    lastGame = r.game_id;
    navigate(hrefFor(r, f), { keepScroll: true, state: { collegePick: true } }); // a new entry: Back returns to the row
    focusHead();
  }
  function watchReel(f: FilmRoomItem) {
    lastGame = null;
    navigate(hrefWith({ season: seasonKey, vs: null, v: f.video_id }), { keepScroll: true, state: { collegePick: true } });
    focusHead();
  }
  function pickSource(id: string) {
    setParams({ season: seasonKey, v: id }); // another upload of the same selection: in place (the season pinned)
  }
  function backToReel() {
    if (!reels.length) return;
    setParams({ season: seasonKey, vs: null, v: sheetMode ? reels[0].video_id : null });
  }
  function closeSheet() {
    if (history.state?.collegePick === true) history.back();
    else setParams({ vs: null, v: null });
  }
  function setFilter(f: "all" | "film") {
    setParams({ log: f === "film" ? "film" : null });
  }
  function setSeason(s: string) {
    setParams({ season: s || null, vs: null, v: null });
  }
  function openSeason(s: number) {
    navigate(hrefWith({ season: String(s), vs: null, v: null }), { keepScroll: true });
  }
  // a Back that closed the selection: the row it came from takes the focus (the page never scrolled)
  $effect(() => {
    if (asked || !lastGame || !mounted) return;
    const g = lastGame;
    lastGame = null;
    requestAnimationFrame(() => {
      const row = document.querySelector<HTMLElement>(`[data-testid="cl-row"][data-game="${CSS.escape(g)}"] [data-testid="cl-watch"]`);
      row?.focus({ preventScroll: true });
    });
  });
  function onkey(e: KeyboardEvent) {
    if (e.key === "Escape" && sheetMode && selection) closeSheet();
  }

  const tiles = $derived(log ? totalTiles(log) : []);
  const keys = $derived(lineKeys(log));
  const reelYear = $derived(log?.featured?.season ?? null);
  const sourceLabel = (f: FilmRoomItem) => [f.channel ?? "Uploader not checked yet", coverageLabel(f) ?? (f.clip_kind === "condensed_game" ? "Condensed game" : "Highlights"), f.length].filter(Boolean).join(" · ");
</script>

<svelte:window bind:innerWidth={innerW} onkeydown={onkey} />

{#snippet selectionBody(s: Sel, inSheet: boolean)}
  {#if s.kind === "game"}
    {@const r = s.row}
    <header class="mb-2">
      <p class="ll-label" data-testid="cl-sel-when">{[dateWords(r.date), r.home_away === "neutral" ? "Neutral" : null, r.round].filter(Boolean).join(" · ")}</p>
      <h3 tabindex="-1" class="text-xl leading-tight font-bold text-ink outline-none" id={inSheet ? "cl-sheet-h" : undefined} data-testid="cl-sel-head">
        {name} {opponentWords(r)}
      </h3>
      <p class="tabnum text-sm text-ink-2" data-testid="cl-sel-line">
        {[resultWords(r), r.status === "played" ? (lineWords(r.stats, keys) ?? "No stat line") : statusText(r)].filter(Boolean).join(" · ") || "No stat line"}
      </p>
      {#if s.condensed}<p class="mt-1 text-xs font-semibold text-ink-3" data-testid="cl-sel-condensed">Condensed game — a whole-team broadcast, not {name}'s own film.</p>{/if}
      {#if !selection}<p class="mt-1 text-xs text-ink-3">No {log?.season} season reel yet: his latest game with film.</p>{/if}
    </header>
  {:else}
    <header class="mb-2">
      <p class="ll-label" data-testid="cl-sel-when">{s.older ? "An older season" : "Season reel"}{playing?.length ? ` · ${playing.length}` : ""}</p>
      <h3 tabindex="-1" class="text-xl leading-tight font-bold text-ink outline-none" id={inSheet ? "cl-sheet-h" : undefined} data-testid="cl-sel-head">
        {s.season} season highlights
      </h3>
    </header>
  {/if}
  {#if gone}
    <p class="mb-2 rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="cl-gone">That upload is no longer available. Here is another of the same {s.kind === "game" ? "game" : "season"}.</p>
  {/if}
  {#if playing}
    <FilmPlayer
      item={playing}
      {start}
      title={`${name}: ${playing.title ?? (s.kind === "game" ? gameHead(s.row) : `${s.season} season highlights`)} (YouTube)`}
      testid="cl-frame"
      linkTestid="cl-linkonly"
      {next}
      onnext={(f) => pickSource(f.video_id)}
    />
    <FilmCredit item={playing} {start} prefix="cl-film" />
    <FilmMarkers item={playing} {start} onpick={(t) => (start = t)} testid="cl-markers" />
    {#if s.sources.length > 1}
      <label class="mt-3 flex flex-col gap-1 text-sm">
        <span class="ll-label">{s.sources.length} {s.kind === "game" ? (s.condensed ? "broadcasts" : "uploads of this game") : "reels"} · pick one</span>
        <select class="ll-input min-h-11 py-1.5 text-sm" value={playing.video_id} onchange={(e) => pickSource(e.currentTarget.value)} data-testid="cl-source-select">
          {#each s.sources as f (f.video_id)}<option value={f.video_id}>{sourceLabel(f)}</option>{/each}
        </select>
      </label>
    {/if}
  {:else}
    <p class="rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="cl-sel-nofilm">No video for this game: the stat line above is from the box score.</p>
  {/if}
  {#if s.kind === "game" && !s.condensed && s.row.film.condensed.length}
    <div class="mt-3" data-testid="cl-sel-condensed-group">
      <h4 class="ll-label mb-1">Condensed game</h4>
      <ul class="space-y-1">
        {#each s.row.film.condensed as f (f.video_id)}
          {@const ch = channelHref(f)}
          <li class="text-sm">
            <button type="button" class="ll-link" onclick={() => pickSource(f.video_id)}>▶ {f.title ?? "Condensed game"}</button>
            <span class="text-xs text-ink-3">{#if f.channel}· {#if ch}<a class="ll-link" href={ch} rel="noopener" target="_blank">{f.channel}</a>{:else}{f.channel}{/if}{/if}{f.length ? ` · ${f.length}` : ""}</span>
          </li>
        {/each}
      </ul>
    </div>
  {/if}
  {#if s.kind === "game" && reels.length && selection}
    <button type="button" class="ll-control mt-3 text-sm" onclick={backToReel} data-testid="cl-back-reel">Back to {reelYear} season reel</button>
  {/if}
{/snippet}

{#snippet tilesBlock()}
  {#if log?.totals && tiles.length}
    <div class="mt-3" data-testid="cl-totals">
      <p class="ll-label mb-1" data-testid="cl-totals-year">{log.totals.season} season · from the box scores</p>
      <dl class="grid rounded-lg border border-line bg-surface py-3 text-center" style={`grid-template-columns: repeat(${tiles.length}, minmax(0, 1fr))`}>
        {#each tiles as t, i (t.key)}
          <div class={i ? "border-l border-line" : ""}>
            <dd class="tabnum text-xl font-bold text-ink sm:text-2xl">{t.value}</dd>
            <dt class="ll-label text-[10px]">{t.label}</dt>
          </div>
        {/each}
      </dl>
    </div>
  {/if}
{/snippet}

<div data-testid="cl-view" data-season={log?.season ?? ""}>
  {#if loading && !log}
    <div class="space-y-3" role="status" data-testid="cl-loading"><span class="sr-only">Loading…</span><div class="ll-skel h-24"></div><div class="ll-skel h-48"></div></div>
  {:else if error}
    <p class="ll-error" data-testid="cl-error">{error}</p>
  {:else if log}
    <!-- the season: chosen explicitly; a newer season with game film is its own action, never a silent switch -->
    <div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
      {#if log.seasons.length > 1}
        <label class="flex items-center gap-2 text-sm">
          <span class="ll-label">Season</span>
          <select class="ll-input min-h-11 py-1.5 text-sm" value={String(log.season ?? "")} onchange={(e) => setSeason(e.currentTarget.value)} data-testid="cl-season">
            {#each log.seasons as s (s.season)}<option value={String(s.season)}>{s.season}{s.schools.length ? ` · ${s.schools.join(" / ")}` : ""}</option>{/each}
          </select>
        </label>
      {/if}
      {#if showNewer && log.newer_game_log && log.newer_game_log.season !== log.season}
        <button type="button" class="ll-control text-sm" onclick={() => openSeason(log!.newer_game_log!.season)} data-testid="cl-newer"
          >{log.newer_game_log.season} game log · {log.newer_game_log.games_with_film} game{log.newer_game_log.games_with_film === 1 ? "" : "s"} with film</button
        >
      {/if}
    </div>
    {#if !log.featured && olderReel}
      <p class="mb-3 text-sm text-ink-2" data-testid="cl-no-reel">
        No {log.season} season reel yet.
        <a class="ll-link font-semibold" href={hrefWith({ season: String(olderReel.season), vs: null, v: null })} onclick={(e) => { e.preventDefault(); openSeason(olderReel.season); }} data-testid="cl-older-reel"
          >Watch the {olderReel.season} season highlights (an older season) ›</a
        >
      </p>
    {/if}
    {#if missingGame}
      <p class="mb-3 rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="cl-missing-game">That game is not in the {log.season} log. Pick another season or game.</p>
    {/if}

    <div class="grid gap-6 wide:grid-cols-[minmax(0,41fr)_minmax(0,59fr)] wide:items-start">
      <!-- left: the player (from 1024 px) or the reel's card (a phone), and the season's totals -->
      <aside class="min-w-0 wide:sticky wide:top-4" data-testid="cl-side">
        {#if !sheetMode && shownSel}
          <div class="rounded-lg border border-line bg-surface p-3" data-testid="cl-panel">
            {@render selectionBody(shownSel, false)}
          </div>
        {:else if sheetMode && reels.length}
          <div class="rounded-lg border border-line bg-surface p-4" data-testid="cl-feature">
            <p class="ll-context">{reelYear}{reels[0].length ? ` · ${reels[0].length}` : ""}</p>
            <h3 class="mt-1 mb-3 text-2xl leading-tight font-bold text-ink">{reelYear} season highlights</h3>
            {#if log.featured?.link_only}
              <!-- the reel may not play on other sites: a link to YouTube, said as such -->
              <a class="ll-control primary" href={watchHref(reels[0].video_id)} rel="noopener" target="_blank" data-testid="cl-watch-reel"
                ><span aria-hidden="true">▶</span> Watch season highlights on YouTube <span aria-hidden="true">↗</span></a
              >
            {:else}
              <a class="ll-control primary" href={hrefWith({ season: seasonKey, vs: null, v: reels[0].video_id })} onclick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); watchReel(reels[0]); }} data-testid="cl-watch-reel"
                ><span aria-hidden="true">▶</span> Watch season highlights</a
              >
            {/if}
            {#if reels[0].channel}
              {@const ch = channelHref(reels[0])}
              <p class="mt-2 text-xs text-ink-3">Uploaded by {#if ch}<a class="ll-link" href={ch} rel="noopener" target="_blank">{reels[0].channel}</a>{:else}{reels[0].channel}{/if} on YouTube</p>
            {/if}
          </div>
        {:else if !shownSel && !sheetMode}
          <p class="ll-empty" data-testid="cl-nofilm-season">No film of {name} in {log.season} yet: the schedule and stats are here.</p>
        {/if}
        {@render tilesBlock()}
      </aside>
      <!-- right: the season's games -->
      <CollegeGameLog {log} {filter} selected={selection?.kind === "game" ? selection.row.game_id : null} {name} {hrefFor} onfilter={setFilter} onwatch={(r, f) => watch(r, f)} />
    </div>

    <!-- a phone: the selection in a sheet over the page (one player); Back or the close button returns to the row -->
    {#if sheetMode && selection}
      <div class="fixed inset-0 z-[70] overflow-y-auto bg-page" role="dialog" aria-modal="true" aria-labelledby="cl-sheet-h" data-testid="cl-sheet">
        <div class="mx-auto max-w-2xl px-4 pt-2 pb-10">
          <button type="button" class="mb-2 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-accent" onclick={closeSheet} data-testid="cl-sheet-close"
            ><span aria-hidden="true">←</span> Back to the {log.season} game log</button
          >
          {@render selectionBody(selection, true)}
        </div>
      </div>
    {/if}
  {/if}
</div>
