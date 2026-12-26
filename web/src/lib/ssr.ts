// SEO-1: the page the server rendered inside `#app` for a public path (api/league_lab_api/public/render.py: a
// `<div class="ssr" data-ssr="<family>">` with the site links, the breadcrumb and `<main>`: the h1, the "Data as of"
// line, the body). main.ts takes it out before the app mounts (the app shows its own screens, never the page twice)
// and keeps it here in the shape of `GET /api/public/page`, so the public screen (routes/PublicPage.svelte) opened on
// that same path shows it at once instead of asking the API again.

export interface PublicPageData {
  path: string;
  title: string;
  h1: string;
  body: string; // server-escaped HTML (api/league_lab_api/public/markup.py is its only writer)
  updated: string | null;
  breadcrumbs: { name: string; path: string }[];
}

import { keepServerTitle } from "./title.svelte";

let captured: PublicPageData | null = null;

export const normPath = (p: string): string => p.replace(/\/+$/, "") || "/";

/** Take the server-rendered page out of `target` (if any) and keep it; `target` is left empty for the app. */
export function captureSsr(target: HTMLElement): void {
  keepServerTitle(normPath(location.pathname), document.title, new URLSearchParams(location.search)); // ISAF build review §2: the tab keeps it on this path
  const ssr = target.querySelector<HTMLElement>(".ssr");
  const main = ssr?.querySelector("main");
  if (ssr && main) {
    const h1 = main.querySelector("h1");
    const meta = main.querySelector(":scope > p.meta");
    const updated = meta?.querySelector("time")?.getAttribute("datetime") ?? null;
    h1?.remove();
    meta?.remove();
    const crumbs = [...ssr.querySelectorAll<HTMLElement>(".crumbs li")].map((li) => ({
      name: li.textContent?.trim() ?? "",
      path: li.querySelector("a")?.getAttribute("href") ?? normPath(location.pathname),
    }));
    captured = { path: normPath(location.pathname), title: document.title, h1: h1?.textContent?.trim() ?? "", body: main.innerHTML, updated, breadcrumbs: crumbs };
  }
  target.replaceChildren();
}

/** The captured page when it was rendered for `path` (once: a later visit to the path asks the API, fresher). */
export function takeSsr(path: string): PublicPageData | null {
  if (!captured || captured.path !== normPath(path)) return null;
  const got = captured;
  captured = null;
  return got;
}
