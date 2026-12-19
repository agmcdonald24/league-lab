// ---- DY-8b round 3 (the Film Room implementation brief § 1, § 5): the player card's film — ONE store outside the
// conditionally mounted panels (the drawer's Overview / Film / Game log tabs, the full page's sections), so:
//  * the player's season film is read once (GET /api/player/{gsis}/film?season=) and indexed by its `games[game_id]`;
//  * the selection — player, season, game id, video id, chapter start — survives tab switches and the trip to the Film
//    Room and back; a new player or season clears it; an obsolete request is aborted;
//  * a game's sources are ordered the same way everywhere: source priority (lower leads: Curtain Call 10, others 50,
//    search uploaders 90), playable before restricted, newest, video id; the manager's explicit pick sticks;
//  * a clip the YouTube player refused here (onError 100 / 101 / 150) is marked for this tab only — never reported;
//  * one frame on screen: the latest FilmPlayer to mount owns it, any other shows a placeholder.
// Games are joined by the actual game id with season and phase checks: a game without film has no play action, and a
// neighbouring week is never put in its place.
import { SvelteSet } from "svelte/reactivity";
import { playerFilmPath, Unauthorized, type FilmItem, type FilmItemR3Fields, type FilmPlayback, type PlayerFilm } from "./api";
import { getFilm, isAbort, peekFilm, validId } from "./film";

export type CardFilmItem = FilmItem & FilmItemR3Fields;

const GAME_ID = /^\d{4}_\d{2}_[A-Z]{2,3}_[A-Z]{2,3}$/;
export const isGameId = (s: string | null | undefined): s is string => typeof s === "string" && GAME_ID.test(s);

const st = $state<{
  gsis: string | null;
  season: number | null;
  data: PlayerFilm | null;
  loading: boolean;
  failed: boolean;
}>({ gsis: null, season: null, data: null, loading: false, failed: false });

/** The selection: the game and upload on screen, its chapter, and what a link asked for that is not there any more. */
export const sel = $state<{
  game: string | null; // a game id, or "s" (the season's reels)
  video: string | null; // the manager's explicit pick (null: the game's lead)
  start: number;
  missing: string | null; // a requested upload that is gone (said, with the game's other sources offered)
  missingGame: boolean; // … and its game has no film of him at all (nothing is put in its place)
}>({ game: null, video: null, start: 0, missing: null, missingGame: false });

// a selection asked for by a URL before the film is read (applied once it is)
let wanted: { gsis: string; game: string | null; video: string | null; start: number } | null = null;
let ctl: AbortController | null = null;
let onauthFn: (() => void) | null = null;

const failedClips = new SvelteSet<string>();

function clearSel(): void {
  sel.game = null;
  sel.video = null;
  sel.start = 0;
  sel.missing = null;
  sel.missingGame = false;
}

function load(gsis: string, season: number | null): void {
  ctl?.abort();
  st.gsis = gsis;
  st.season = season;
  st.failed = false;
  const path = playerFilmPath(gsis, season);
  const hit = peekFilm<PlayerFilm>(path);
  if (hit) {
    st.data = hit;
    st.loading = false;
    applyWanted();
    return;
  }
  st.data = null;
  st.loading = true;
  const c = new AbortController();
  ctl = c;
  getFilm<PlayerFilm>(path, c.signal)
    .then((d) => {
      if (ctl !== c) return;
      st.data = d;
      st.loading = false;
      applyWanted();
    })
    .catch((e) => {
      if (isAbort(e) || ctl !== c) return;
      st.loading = false;
      st.failed = true; // film is extra: a failure never gets in the way of the card
      if (e instanceof Unauthorized) onauthFn?.();
    });
}

/** The card on screen is `gsis` (its season `season`): read his film once. The same player keeps its season and
 *  selection; another player starts clean (and aborts the last one's request). */
export function wantFilm(gsis: string | null | undefined, season: number | null | undefined, onauth?: () => void): void {
  if (onauth) onauthFn = onauth;
  if (!gsis) return;
  // a failed read is not retried by every component that asks (their effects read this state: that would be a loop)
  if (st.gsis === gsis && (st.data || st.loading || st.failed)) return;
  if (st.gsis !== gsis) clearSel();
  load(gsis, season ?? null);
}

/** Another season of the same player: a clean selection. */
export function pickSeason(season: number): void {
  if (!st.gsis || st.season === season) return;
  clearSel();
  load(st.gsis, season);
}

/** A link asked for this game / upload (`?pane=<gsis>&tab=film&vs=<game id>&v=<video>`): validated against the player
 *  and the game once his film is read. */
export function requestSelection(gsis: string, game: string | null, video: string | null, start = 0): void {
  const g = isGameId(game) ? game : null;
  const v = validId(video) ? video : null;
  if (!g && !v) return;
  if (st.gsis === gsis && st.data && sel.game === g && (sel.video === v || (!v && !sel.video))) return; // already on screen
  wanted = { gsis, game: g, video: v, start };
  if (st.gsis === gsis && st.data) applyWanted();
}

function applyWanted(): void {
  const w = wanted;
  if (!w || w.gsis !== st.gsis || !st.data) return;
  wanted = null;
  sel.missing = null;
  sel.missingGame = false;
  const items = filmItems();
  let game = w.game;
  if (!game && w.video) game = items.find((f) => f.video_id === w.video && f.game_id)?.game_id ?? null; // the upload's game
  if (game && !gameSources(game).length) {
    // the game has no film of him (any more): said; nothing else is put in its place
    sel.game = null;
    sel.video = null;
    sel.start = 0;
    sel.missing = w.video ?? game;
    sel.missingGame = true;
    return;
  }
  if (game) {
    sel.game = game;
    const ok = w.video ? gameSources(game).some((f) => f.video_id === w.video) : false;
    sel.video = ok ? w.video : null;
    sel.start = ok ? Math.max(0, Math.floor(w.start)) : 0;
    if (w.video && !ok) sel.missing = w.video;
    return;
  }
  if (w.video) {
    const reel = items.find((f) => f.video_id === w.video);
    if (reel) {
      sel.game = "s";
      sel.video = reel.video_id;
      sel.start = Math.max(0, Math.floor(w.start));
    } else {
      sel.missing = w.video;
      sel.missingGame = true;
    }
  }
}

// ---- reads

export const filmState = {
  get gsis() {
    return st.gsis;
  },
  get season() {
    return st.season;
  },
  get data() {
    return st.data;
  },
  get loading() {
    return st.loading;
  },
  get failed() {
    return st.failed;
  },
};

const PHASE_ORDER: Record<string, number> = { pre: 0, regular: 1, post: 2 };
const phaseRank = (f: FilmItem) => PHASE_ORDER[f.phase ?? "regular"] ?? 1;

/** His film in the season on screen (valid ids, the season checked). */
export function filmItems(): CardFilmItem[] {
  const d = st.data;
  if (!d?.available) return [];
  const season = st.season ?? d.season;
  return (d.items as CardFilmItem[]).filter((f) => validId(f.video_id) && (season == null || f.season == null || f.season === season));
}

const PLAY_RANK: Record<FilmPlayback, number> = { confirmed: 0, untested: 1, restricted: 2, unavailable: 3 };
/** Lower leads: the source's priority, playable here before restricted, newest, then the video id (stable). */
export function sourceOrder(a: CardFilmItem, b: CardFilmItem): number {
  const pa = a.source_priority ?? 50;
  const pb = b.source_priority ?? 50;
  if (pa !== pb) return pa - pb;
  const ra = PLAY_RANK[playbackOf(a)] ?? 1;
  const rb = PLAY_RANK[playbackOf(b)] ?? 1;
  if (ra !== rb) return ra - rb;
  const da = a.published ?? "";
  const db = b.published ?? "";
  if (da !== db) return da < db ? 1 : -1;
  return a.video_id < b.video_id ? -1 : a.video_id > b.video_id ? 1 : 0;
}

/** The status words' key: the API's `playback`, else "not embeddable" → restricted, else untested. */
export function playbackOf(f: CardFilmItem): FilmPlayback {
  if (f.playback && f.playback in PLAY_RANK) return f.playback;
  return f.embed ? "untested" : "restricted";
}

/** The uploads of one game: listed under `games[game_id]` AND carrying that game id (season and phase checked against
 *  the id's own season), deduplicated, in source order. */
export function gameSources(game: string): CardFilmItem[] {
  const d = st.data;
  if (!d || !isGameId(game)) return [];
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch value, never observed
  const ids = new Set(d.games?.[game] ?? []);
  const season = Number(game.slice(0, 4));
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch value, never observed
  const seen = new Set<string>();
  const out: CardFilmItem[] = [];
  for (const f of filmItems()) {
    if (f.game_id !== game || !ids.has(f.video_id) || seen.has(f.video_id)) continue;
    if (f.season != null && f.season !== season) continue;
    seen.add(f.video_id);
    out.push(f);
  }
  return out.sort(sourceOrder);
}

/** The games with film, latest first (phase, then week). */
export function filmGames(): { game: string; lead: CardFilmItem; count: number }[] {
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch value, never observed
  const byGame = new Map<string, CardFilmItem>();
  for (const f of filmItems()) if (f.game_id && isGameId(f.game_id) && !byGame.has(f.game_id)) byGame.set(f.game_id, f);
  const out: { game: string; lead: CardFilmItem; count: number }[] = [];
  for (const g of byGame.keys()) {
    const src = gameSources(g);
    if (src.length) out.push({ game: g, lead: src[0], count: src.length });
  }
  return out.sort((a, b) => phaseRank(b.lead) - phaseRank(a.lead) || (b.lead.week ?? 0) - (a.lead.week ?? 0) || (a.game < b.game ? 1 : -1));
}

/** The season's reels and other uploads that are not one game. */
export function reelItems(): CardFilmItem[] {
  return filmItems()
    .filter((f) => !(f.scope === "game" && f.game_id && isGameId(f.game_id) && gameSources(f.game_id).length))
    .sort(sourceOrder);
}

/** A game row of the game log has film when its id is in the index (season and phase checked). Never by week. */
export function hasGameFilm(game: string | null | undefined, season: number | null | undefined, phase?: string | null): boolean {
  if (!game || !isGameId(game) || st.season == null || season !== st.season) return false;
  const src = gameSources(game);
  if (!src.length) return false;
  if (phase) {
    const want = phase === "REG" ? "regular" : phase === "POST" ? "post" : phase === "PRE" ? "pre" : phase;
    if (src[0].phase && src[0].phase !== want) return false;
  }
  return true;
}

/** What is on screen: the game (the selection, else the latest game with film, else the reels), its sources, the
 *  upload playing (the explicit pick, else the first playable source) and the chapter. */
export function current(): { game: string | null; sources: CardFilmItem[]; playing: CardFilmItem | null; start: number } {
  const games = filmGames();
  const reels = reelItems();
  const game = sel.game ?? (games[0]?.game ?? (reels.length ? "s" : null));
  const sources = game === "s" ? reels : game ? gameSources(game) : [];
  const picked = sel.video ? sources.find((f) => f.video_id === sel.video) : undefined;
  const playing = picked ?? sources.find((f) => !failedClips.has(f.video_id) && playbackOf(f) !== "restricted") ?? sources[0] ?? null;
  return { game, sources, playing, start: picked ? sel.start : 0 };
}

/** The source after the one playing that can play here (offered when a clip will not play here), else null. */
export function nextSource(now: { sources: CardFilmItem[]; playing: CardFilmItem | null }): CardFilmItem | null {
  if (!now.playing) return null;
  const i = now.sources.indexOf(now.playing);
  return now.sources.slice(i + 1).find((f) => f.embed && playbackOf(f) !== "restricted" && !clipFailed(f.video_id)) ?? null;
}

/** Owner request (film first on the card): does `gsis` have film to lead with? `null` while it is not known yet (not
 *  read, or loading) — the card keeps the film's place then, so nothing jumps when it arrives. A failed read: false. */
export function hasFilm(gsis: string): boolean | null {
  if (st.gsis !== gsis || st.loading) return null;
  if (!st.data?.available) return false;
  return filmGames().length > 0 || reelItems().length > 0;
}

/** The latest game with film (the Overview's "Watch film · Week N vs OPP"). */
export function latestGame(): { game: string; lead: CardFilmItem; count: number } | null {
  return filmGames()[0] ?? null;
}

// ---- writes

export function selectGame(game: string, video: string | null = null): void {
  sel.game = game;
  sel.video = video;
  sel.start = 0;
  sel.missing = null;
  sel.missingGame = false;
}
export function selectVideo(video: string): void {
  sel.video = video;
  sel.start = 0;
  sel.missing = null;
  sel.missingGame = false;
}
export function setStart(s: number): void {
  // a chapter belongs to the upload on screen: pin it so the chapter sticks
  const now = current();
  if (now.playing) sel.video = now.playing.video_id;
  sel.start = Math.max(0, Math.floor(s));
}
export function dismissMissing(): void {
  sel.missing = null;
  sel.missingGame = false;
}

// ---- playback (client-side only: one viewer's refusal is never reported to the server)
export function markFailed(video: string): void {
  // the clip on screen stays on screen as a link card (the next source is offered, never swapped in unasked)
  if (!sel.video && current().playing?.video_id === video) sel.video = video;
  failedClips.add(video);
}
export const clipFailed = (video: string) => failedClips.has(video);

// ---- one frame on screen: the latest player to mount owns it; when it goes, the one before it has it back
let frameSeq = 0;
const frame = $state<{ stack: number[] }>({ stack: [] });
export function claimFrame(): number {
  const id = ++frameSeq;
  frame.stack = [...frame.stack, id];
  return id;
}
export function releaseFrame(id: number): void {
  frame.stack = frame.stack.filter((x) => x !== id);
}
export const ownsFrame = (id: number) => frame.stack.length > 0 && frame.stack[frame.stack.length - 1] === id;

// ---- the URL: `vs` (the game id), `v` (the upload), `t` (the chapter's second) beside `pane` / `tab`
export function selectionParams(): { vs: string | null; v: string | null; t: string | null } {
  const now = current();
  const game = (sel.game || sel.video) && now.game && now.game !== "s" ? now.game : null;
  const v = sel.video && now.playing?.video_id === sel.video ? sel.video : null;
  return { vs: game, v, t: v && now.start ? String(now.start) : null };
}

/** "All film for <player>": the Film Room filtered by his stable id, with this game and upload selected. */
export function filmRoomHref(gsis: string, ctx: { league?: string | null; team?: number | string | null }): string {
  const now = current();
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch value, never observed
  const qs = new URLSearchParams();
  qs.set("who", gsis);
  qs.set("player", gsis);
  if (st.season) qs.set("season", String(st.season));
  if (now.game && now.game !== "s") qs.set("vs", now.game);
  if (now.playing) qs.set("v", now.playing.video_id);
  if (ctx.league) qs.set("league", String(ctx.league));
  if (ctx.team != null && ctx.team !== "") qs.set("team", String(ctx.team));
  return `/film?${qs.toString()}`;
}

/** Tests and a hard reset. */
export function resetFilmSelection(): void {
  ctl?.abort();
  ctl = null;
  wanted = null;
  st.gsis = null;
  st.season = null;
  st.data = null;
  st.loading = false;
  st.failed = false;
  clearSel();
}
