<script lang="ts">
  // UX-1: Matchups. In the Trenches and WR vs CB are the two research views, My players a shortcut into both, and the full
  // slate by position stays a tap away. Only the view on screen is mounted, so only its data is asked for.
  import type { NextPageProps } from "../../lib/next/pages";
  import { matchupMode, MODE_PATH, type MatchupMode } from "../../lib/next/matchups";
  import { entering } from "../../lib/next/events";
  import { withContext } from "../../lib/md";
  import { isRef } from "../../lib/refleague";
  import { navigate, route } from "../../lib/router.svelte";
  import CoveragePanel from "../../components/next/coverage/CoveragePanel.svelte";
  import TrenchesPanel from "../../components/next/trenches/TrenchesPanel.svelte";
  import MyMatchups from "../../components/next/coverage/MyMatchups.svelte";
  import Icon from "../../components/next/Icon.svelte";

  let { options, league, team, onauth }: NextPageProps = $props();
  const connected = $derived(!isRef(league) && team !== null);
  const asked = $derived(matchupMode(route.current.params));
  const mode = $derived<MatchupMode>(asked === "mine" && !connected ? "coverage" : asked); // a visitor has no players of their own
  let week = $state<number | null>(null); // the panel says it, from its own answer

  const views = $derived<{ key: MatchupMode; label: string }[]>([
    { key: "trenches", label: "In the Trenches" },
    { key: "coverage", label: "WR vs CB" },
    ...(connected ? [{ key: "mine" as const, label: "My players" }] : []),
  ]);
  const href = (k: MatchupMode) => withContext(MODE_PATH[k], { league, team });
  const loadSlate = () => import("../Matchups.svelte");
  const slate = $derived(mode === "slate" ? loadSlate() : null);
  function go(e: MouseEvent, k: MatchupMode) {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (k === mode) return;
    if (k === "trenches" || k === "coverage") entering(k, "tab");
    week = null;
    navigate(href(k), { keepScroll: true });
  }
</script>

<main class="nx nx-width" data-testid="next-matchups" data-mode={mode}>
  <header class="mb-1 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
    <h1 class="nx-h1">Matchups</h1>
    <p class="nx-cap" data-testid="matchups-week">NFL{week ? ` / Week ${week}` : ""}</p>
  </header>
  <nav class="nx-tabs mb-3 [scrollbar-width:none] max-[429px]:gap-x-3.5 max-[429px]:overflow-x-auto" aria-label="Matchups views" data-testid="matchup-views">
    {#each views as v (v.key)}<a class="max-[429px]:text-[13px]" href={href(v.key)} onclick={(e) => go(e, v.key)} aria-current={mode === v.key ? "page" : undefined} data-testid="view-{v.key}">{v.label}</a>{/each}
    <a class="nx-sky ml-auto gap-1 max-[429px]:text-xs" href={href("slate")} onclick={(e) => go(e, "slate")} aria-current={mode === "slate" ? "page" : undefined} data-testid="view-slate" aria-label="Full slate, every position">Slate<Icon name="right" size={14} /></a>
  </nav>

  {#if mode === "trenches"}
    <TrenchesPanel {league} {team} {onauth} bind:week />
  {:else if mode === "coverage"}
    <CoveragePanel {league} {team} {onauth} bind:week />
  {:else if mode === "mine"}
    <MyMatchups {league} {team} {onauth} bind:week />
  {:else if slate}
    {#await slate}
      <div class="ll-skel h-64" role="status"><span class="sr-only">Loading…</span></div>
    {:then m}
      <m.default {options} {league} {team} {onauth} embedded />
    {/await}
  {/if}
</main>
