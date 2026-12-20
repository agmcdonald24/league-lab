<script lang="ts">
  // ---- MS-1 (My Season): My Week's one compact season story, once the regular season is over. Fetched after My Week's
  // own content is on screen (never blocks it); quiet on an error or when there is nothing to say. Mounted twice by
  // My Week (`place`): high — right after the head — for a team that is out or eliminated; low — after the playoff
  // matchup — for a team still alive (or the champion). Both mounts share one request (lib/api's cache).
  import { onMount } from "svelte";
  import { get, mySeasonPath, type MySeason, type MySeasonReady, type WeekContext } from "../../lib/api";
  import SeasonStoryCard from "./SeasonStoryCard.svelte";
  import { storyHref } from "./format";

  // ISAF Week & Team (2026-12-20): mounted ONCE by My Week (it places the card: after an active game's decision, first
  // when nothing is left to decide); `place` stays accepted for other callers but no longer filters
  let { c, league, team }: { c: WeekContext | null; league: string; team: number; place?: "high" | "low" } = $props();
  const over = $derived(!!c && (c.season_over || c.phase === "playoffs" || c.phase === "offseason"));
  let d = $state<MySeasonReady | null>(null);
  let mounted = $state(false);
  onMount(() => {
    // after My Week's first paint
    const id = setTimeout(() => (mounted = true), 0);
    return () => clearTimeout(id);
  });
  $effect(() => {
    const l = league;
    const t = team;
    d = null;
    if (!mounted || !over) return;
    get<MySeason>(mySeasonPath(l, t))
      .then((x) => {
        if (league === l && team === t && x.available) d = x;
      })
      .catch(() => {});
  });
  const show = $derived(!!d?.lead);
</script>

{#if show && d?.lead}
  <SeasonStoryCard story={d.lead} href={storyHref(league, team, d.lead.action?.story ?? d.lead.key)} testid="week-season-story" />
{/if}
