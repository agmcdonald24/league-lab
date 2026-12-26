<script lang="ts">
  // CMP-1 · /compare holds the questions about the same players: Research (what they did, and with what work: history),
  // Scatterplot (a whole position on two stats: Research with `view=scatter`) and Start / sit (this week:
  // routes/Compare.svelte, unchanged). `mode` in the URL decides; a link with a player and no mode is an older start /
  // sit link and still opens there. The switch carries every choice across.
  import type { LeagueOption } from "../lib/leagues";
  import { isScatter, modeHref, modeOf } from "../lib/compareResearch";
  import { route } from "../lib/router.svelte";
  import Tabs from "../components/Tabs.svelte";
  import CompareResearch from "../components/research/CompareResearch.svelte";
  import CompareScatter from "../components/research/CompareScatter.svelte";
  import Compare from "./Compare.svelte";

  let props: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();
  const params = $derived(route.current.params);
  const current = $derived(isScatter(params) ? "scatter" : modeOf(params));
</script>

<div class="space-y-4">
  <Tabs
    size="sm"
    label="What to compare"
    testid="compare-mode"
    {current}
    items={[
      { key: "research", label: "Research", href: modeHref(params, "research", props.league, props.team) },
      { key: "scatter", label: "Scatterplot", href: modeHref(params, "research", props.league, props.team, "scatter") },
      { key: "start", label: "Who to start?", href: modeHref(params, "start", props.league, props.team) },
    ]}
  />
  {#if current === "scatter"}<CompareScatter {...props} />{:else if current === "research"}<CompareResearch {...props} />{:else}<Compare {...props} />{/if}
</div>
