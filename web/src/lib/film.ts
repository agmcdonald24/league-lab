// ---- DY-8b: the film pieces' arithmetic (docs/FILM_ROOM.md, the display rules). Every YouTube URL on the site is built
// here from a validated video id — never taken as is from an answer — so a bad id draws nothing; text is never HTML.
import { ApiError, Unauthorized, type FilmItem, type FilmMarker } from "./api";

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

export const TYPE_WORDS: Record<FilmItem["section"], string> = { highlights: "Highlights", game: "Game film", season: "Season cut" };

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
export async function getFilm<T>(path: string, signal?: AbortSignal): Promise<T> {
  const hit = peekFilm<T>(path);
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
  cache.set(path, { at: Date.now(), data });
  return data;
}
export const isAbort = (e: unknown) => e instanceof DOMException && e.name === "AbortError";

/** Smooth only when the reader has not asked for less motion. */
export function scrollBehavior(): ScrollBehavior {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}
