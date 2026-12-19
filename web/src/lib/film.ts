// ---- DY-8b: the film pieces' arithmetic (docs/FILM_ROOM.md, the display rules). Every YouTube URL on the site is built
// here from a validated video id — never taken as is from an answer — so a bad id draws nothing; text is never HTML.
import { ApiError, Unauthorized, type FilmFacetOption, type FilmGroup, type FilmItem, type FilmMarker, type FilmPlayerRef, type FilmRoomItem } from "./api";

export const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;
const CHANNEL_ID = /^UC[A-Za-z0-9_-]{22}$/;

export const validId = (id: string | null | undefined): id is string => typeof id === "string" && VIDEO_ID.test(id);
const startOf = (s: number | null | undefined) => (typeof s === "number" && Number.isFinite(s) && s > 0 ? Math.floor(s) : 0);

/** The player's frame: youtube-nocookie, an optional whole-second start, nothing else (no autoplay). */
export function embedSrc(id: string, start = 0): string | null {
  if (!validId(id)) return null;
  const t = startOf(start);
  return `https://www.youtube-nocookie.com/embed/${id}${t ? `?start=${t}` : ""}`;
}

/** Watch on YouTube, at a second when given. */
export function watchHref(id: string, start = 0): string | null {
  if (!validId(id)) return null;
  const t = startOf(start);
  return `https://www.youtube.com/watch?v=${id}${t ? `&t=${t}s` : ""}`;
}

/** The uploader's channel: from its id, else the answer's channel link when it is a YouTube channel link. */
export function channelHref(f: Pick<FilmItem, "channel_url"> & { channel_id?: string | null }): string | null {
  if (f.channel_id && CHANNEL_ID.test(f.channel_id)) return `https://www.youtube.com/channel/${f.channel_id}`;
  const u = f.channel_url ?? "";
  return /^https:\/\/www\.youtube\.com\/(channel\/UC[A-Za-z0-9_-]{22}|@[A-Za-z0-9._-]{1,100})$/.test(u) ? u : null;
}

/** "3:51", "1:02:07" */
export function clock(s: number): string {
  const t = startOf(s);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const sec = String(t % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

export const markerAt = (m: FilmMarker) => m.at || clock(m.start_s);

export const TYPE_WORDS: Record<FilmItem["section"], string> = { highlights: "Highlights", game: "Game film", season: "Season cut", condensed: "Condensed game", other: "Other film" };

/** "Week 12 vs HOU" (NFL), "vs Texas" (college), "Season" when the upload is not one game. */
export function gameWords(f: FilmItem): string {
  if (f.scope !== "game" && f.week == null && !f.opponent) return f.section === "highlights" ? "Season highlights" : "Season";
  const post = f.phase === "post" ? "Postseason " : "";
  const wk = f.week != null ? `${post}Week ${f.week}` : post.trim();
  return [wk, f.opponent ? `vs ${f.opponent}` : null].filter(Boolean).join(" ");
}

/** One row's when: "2026 · Week 12 vs HOU". */
export const whenWords = (f: FilmItem) => [f.season, gameWords(f)].filter((v) => v !== null && v !== "").join(" · ");

/** The selection's key in a list: the video and the player it was approved for (one upload can show two players). */
export const itemKey = (f: FilmItem) => `${f.video_id}|${f.player?.gsis_id ?? f.player?.athlete_id ?? ""}`;

// ---- a GET that a newer one can cancel (AbortController), with a short cache so Back renders at once
const cache = new Map<string, { at: number; data: unknown }>();
const TTL = 5 * 60_000;
export function peekFilm<T>(path: string): T | undefined {
  const hit = cache.get(path);
  return hit && Date.now() - hit.at < TTL ? (hit.data as T) : undefined;
}
export async function getFilm<T>(path: string, signal?: AbortSignal, opts: { fresh?: boolean } = {}): Promise<T> {
  // fresh: a private answer (a roster / watchlist scope) is never served from, nor kept in, this cache
  const hit = opts.fresh ? undefined : peekFilm<T>(path);
  if (hit !== undefined) return hit;
  const res = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, signal });
  if (res.status === 401) throw new Unauthorized("sign in");
  if (!res.ok) {
    let detail = res.statusText;
    let body: unknown = null;
    try {
      body = await res.json();
      const b = body as { error?: string; detail?: string };
      detail = b.error ?? b.detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail, body);
  }
  const data = (await res.json()) as T;
  if (!opts.fresh) cache.set(path, { at: Date.now(), data });
  return data;
}
export const isAbort = (e: unknown) => e instanceof DOMException && e.name === "AbortError";

/** Smooth only when the reader has not asked for less motion. */
export function scrollBehavior(): ScrollBehavior {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

// ---- DY-8b round 3: the Film Room by player-game (GET /api/film/groups; docs/FILM_ROOM.md § "Round 3 contract")

/** The canonical player id the API filters on: the gsis id (NFL), else "CLASS:ATHLETE" (a prospect). */
export function playerKey(p: FilmPlayerRef | null | undefined): string | null {
  if (!p) return null;
  if (p.gsis_id) return p.gsis_id;
  return p.class_year && p.athlete_id ? `${p.class_year}:${p.athlete_id}` : null;
}
/** A canonical id from a URL: a gsis id ("00-0037248") or "2027:5079720" (the older "2027-5079720" is read too). */
export function parsePlayerKey(v: string | null | undefined): string | null {
  if (!v) return null;
  const m = v.match(/^(\d{4})[:-]([0-9A-Za-z]{1,20})$/);
  if (m) return `${m[1]}:${m[2]}`;
  return /^[0-9A-Za-z-]{4,20}$/.test(v) ? v : null;
}

const COVERAGE: Record<string, string> = {
  every_target: "Every target",
  every_touch: "Every touch",
  every_route: "Every route",
  every_snap: "Every snap",
  every_dropback: "Every dropback",
  every_pass: "Every pass",
  passes_and_runs: "Throws and runs",
  dropbacks_and_runs: "Dropbacks and runs",
  highlights: "Highlights",
};
export const coverageName = (c: string | null | undefined) => (c ? (COVERAGE[c] ?? c.replace(/_/g, " ").replace(/^./, (x) => x.toUpperCase())) : null);

/** How much of the game the upload shows: checked, or the uploader's word (a neutral label), never more. */
export function coverageLabel(f: FilmItem): string | null {
  const name = coverageName(f.coverage) ?? (f.coverage_words ? f.coverage_words.split(",")[0].trim() : null);
  if (!name || f.coverage === "highlights") return null;
  return f.verified ? `${name} (checked)` : `Uploader says: ${name.toLowerCase()}`;
}

/** The kind of material, kept apart: Highlights · Individual cutup · Game film · Season reel · Multi-game reel · Analysis. */
export function materialLabel(f: FilmRoomItem, kind?: FilmGroup["kind"]): string {
  if ((f.tags ?? []).some((t) => t === "qb_concepts" || t === "analysis")) return "Analysis";
  if (kind === "condensed" || f.section === "condensed") return "Condensed game";
  if (kind === "multi_game" || f.scope === "multi_game") return "Multi-game reel";
  if (kind === "season" || f.scope === "season" || f.section === "season") return f.section === "highlights" ? "Season highlights" : "Season reel";
  if (f.section === "highlights") return "Highlights";
  if (f.coverage && f.coverage !== "highlights") return "Individual cutup";
  return "Game film";
}
export const angleLabel = (f: FilmRoomItem) => (f.angle === "all22" ? "All-22" : f.angle === "endzone" ? "End zone" : f.angle === "broadcast" ? "Broadcast" : null);
export const tagLabels = (f: FilmRoomItem) => (f.tags ?? []).map((t) => (t === "qb_concepts" ? "QB passing concepts" : t.replace(/_/g, " ")));

/** Plays here, or on YouTube only (restricted, not embeddable). */
export const linkOnly = (f: FilmRoomItem) => !f.embed || f.playback === "restricted";

/** "Week 15 vs LAC", "Postseason Week 1 vs KC", "vs Texas", "2025 season". */
export function groupGameWords(g: FilmGroup): string {
  if (g.kind === "season" || g.kind === "multi_game") return `${g.season ?? ""} ${g.kind === "multi_game" ? "multi-game reel" : "season"}`.trim();
  const ph = g.phase === "post" ? "Postseason " : g.phase === "pre" ? "Preseason " : "";
  const wk = g.week != null ? `${ph}Week ${g.week}` : ph.trim();
  return [wk, g.opponent ? `vs ${g.opponent}` : null].filter(Boolean).join(" ") || (g.kind === "video" ? "Game not identified" : "");
}
export const groupWhen = (g: FilmGroup) => [g.season, groupGameWords(g)].filter((v) => v !== null && v !== "").join(" · ");

/** A title cut to tell two uploads of one channel apart. */
export const snip = (t: string | null | undefined, n = 70) => (!t ? "" : t.length > n ? `${t.slice(0, n - 1).trimEnd()}…` : t);

/** A facet list (plain values or {key, label}) as select options. */
export function facetOptions(list: FilmFacetOption[] | undefined): { value: string; label: string }[] {
  return (list ?? []).map((o) =>
    typeof o === "object" && o !== null ? { value: String(o.key), label: o.label ?? String(o.key) } : { value: String(o), label: String(o) },
  );
}
