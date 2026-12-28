<script lang="ts">
  // UX-1: a link into In the Trenches or WR vs CB. Back returns to this very link: its scroll and its focus
  // (lib/trenches-return.ts), so `id` must be unique on the screen and stable across visits ("roster:<gsis>").
  // `target`: { offense, week, game_id, back } for the trenches, { wr, game_id } for coverage — ids only.
  import type { Snippet } from "svelte";
  import { coverageHref, type CoverageTarget } from "../../lib/coverage";
  import { entering, type Panel, type PanelSource } from "../../lib/next/events";
  import { navigate, route } from "../../lib/router.svelte";
  import { trenchesHref, type TrenchTarget } from "../../lib/trenches";
  import { rememberEntry } from "../../lib/trenches-return";

  let {
    id,
    panel,
    target,
    league,
    team,
    source = "link",
    class: cls = "nx-btn",
    label = undefined,
    testid = "panel-link",
    children,
  }: {
    id: string;
    panel: Panel;
    target: TrenchTarget & CoverageTarget;
    league: string | null;
    team: number | null;
    source?: PanelSource;
    class?: string;
    label?: string; // the accessible name when the visible words need the player's name
    testid?: string;
    children: Snippet;
  } = $props();

  const keep = $derived(route.current.name === "matchups" ? route.current.params : null);
  const href = $derived(panel === "trenches" ? trenchesHref(target, { league, team }, keep) : coverageHref(target, { league, team }, keep));
  function go(e: MouseEvent) {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    e.stopPropagation(); // a link inside a row that is itself a control
    rememberEntry(id);
    entering(panel, source);
    navigate(href);
  }
</script>

<a class={cls} {href} onclick={go} aria-label={label} data-trenches-entry={id} data-panel={panel} data-testid={testid}>{@render children()}</a>
