// ---- ISAF build review 2026-12-19 §2: the browser tab's title, set on EVERY route change (App.svelte's one effect).
// Before this, only a few screens wrote document.title and nothing reset it: a prospect's profile title stayed on
// Dynasty Values and Team after leaving it. Now:
//   * a screen that names its own page (a prospect's profile, a blog post, a public page, a player's card) asks for it
//     with setPageTitle() inside an $effect and returns the cleanup — leaving the screen (or the profile) drops it;
//   * otherwise the route's default ("Dynasty Values · isuckatfantasy");
//   * a public path the server rendered keeps the server's own title while that path is on screen (SEO-1: the title
//     crawlers indexed is the one the reader sees), unless a screen names a more specific one.
import { APP_NAME } from "./brand";
import type { RouteName } from "./router.svelte";
import { isTrenches } from "./trenches";

const LABELS: Record<RouteName, string | null> = {
  week: "My Week",
  player: "Player",
  leagues: "Your leagues",
  ros: "Season outlook",
  about: "About the numbers",
  trends: "Trends",
  matchups: "Player Matchups",
  players: "Player Stats",
  receivers: "Receivers",
  compare: "Compare",
  waivers: "Waivers",
  trades: "Trade Finder",
  team: "Team",
  league: "Standings",
  "trade-calc": "Trade Calculator",
  account: "Account",
  watchlist: "Watchlist",
  dfs: "DFS",
  home: null, // the product's name alone
  blog: "Blog",
  post: "Blog",
  write: "Write a post",
  rankings: "Rankings",
  draft: "Draft History",
  dynasty: "Dynasty Values",
  rookies: "NFL Rookies",
  prospects: "Draft Class",
  recap: "Season Recap",
  film: "Film Room",
  public: null,
  notfound: "Not found",
};

/** The tab's title while the setup screen stands in for a screen that needs a league. */
export const SETUP_TITLE = `Open your league · ${APP_NAME}`;

/** The route's own title: "<screen> · isuckatfantasy" (the home and an unknown page: the name alone). */
export function routeTitle(name: RouteName, params: URLSearchParams): string {
  let label = LABELS[name] ?? null;
  if (name === "film" && params.get("scope") === "my_team") label = "Team Film";
  if (name === "matchups" && isTrenches(params)) label = "In the Trenches"; // ---- TR-1
  if (name === "prospects" && /^\d{4}$/.test(params.get("class") ?? "")) label = `${params.get("class")} Draft Class`;
  return label ? `${label} · ${APP_NAME}` : APP_NAME;
}

// a screen's own title (the latest asker wins; its cleanup clears only its own)
let page = $state<{ token: number; text: string } | null>(null);
let seq = 0;
/** Name this page in the tab; call inside an $effect and return the result (the cleanup). */
export function setPageTitle(text: string): () => void {
  const token = ++seq;
  page = { token, text };
  return () => {
    if (page?.token === token) page = null;
  };
}
export const pageTitle = (): string | null => page?.text ?? null;

// SEO-1: the server's title for the public path it rendered (main.ts → lib/ssr.ts captureSsr)
// or the preview it wrote in the head (/players, /rankings?position=RB …). It names the page as it was asked for: once the
// reader picks another position or view, the route's own title is the true one.
const NAMED_IN_TITLE = ["position", "view"];
let server: { path: string; title: string; asked: (string | null)[] } | null = null;
const askedOf = (params: URLSearchParams) => NAMED_IN_TITLE.map((k) => params.get(k));
export function keepServerTitle(path: string, title: string, params: URLSearchParams): void {
  if (title.trim() && title !== APP_NAME) server = { path, title, asked: askedOf(params) };
}
export const serverTitle = (path: string, params: URLSearchParams): string | null =>
  server && server.path === path && askedOf(params).every((v, i) => v === server?.asked[i]) ? server.title : null;
