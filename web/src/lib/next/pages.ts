// UX-1: the redesign's own screens, each in its own chunk, so the classic app downloads none of them. A route that is not
// here keeps its classic screen inside the new shell.
import type { Component } from "svelte";
import type { UserLeagues, Status } from "../api";
import type { LeagueOption } from "../leagues";
import type { RouteName } from "../router.svelte";

export interface NextPageProps {
  options: LeagueOption[];
  league: string;
  team: number | null;
  mine: UserLeagues | null;
  status: Status | null;
  onauth: () => void;
}
type Page = Component<NextPageProps>;
const loaders: Partial<Record<RouteName, () => Promise<{ default: Page }>>> = {
  week: () => import("../../routes/next/Team.svelte"),
  team: () => import("../../routes/next/Team.svelte"),
  matchups: () => import("../../routes/next/Matchups.svelte"),
};
// one promise per screen file: "/" and "/team" are the same workspace, so moving between them never remounts it
const loaded = new Map<string, Promise<Page>>();
export const nextKey = (n: RouteName): string => (n === "week" ? "team" : n);
export const isNextPage = (n: RouteName): boolean => n in loaders;
export function nextPage(n: RouteName): Promise<Page> {
  const k = nextKey(n);
  let p = loaded.get(k);
  if (!p) {
    p = loaders[n]!().then((m) => m.default);
    p.catch(() => loaded.delete(k)); // a chunk that failed to load is asked for again
    loaded.set(k, p);
  }
  return p;
}
