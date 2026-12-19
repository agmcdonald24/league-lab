<script lang="ts">
  // ---- MW-2 (ISAF mobile navigation, PR 2): a redraft team the playoff BRACKET has eliminated (never inferred from
  // rank) — the season wrap-up leads: Season Recap, this season's lineup decisions (Team's "Your calls this season")
  // and Draft History. The week's matchup and lineup stay on the page below.
  import type { WeekContext } from "../../lib/api";
  import { withContext } from "../../lib/md";

  // ---- WK-A (brief § A, the consolation state): `compact` — one short list (recap, lineup history, draft history)
  // that follows the decision, in place of the three large tiles
  let { c, league, team, compact = false, note = null }: { c: WeekContext; league: string; team: number; compact?: boolean; note?: string | null } = $props();
  const ctx = $derived({ league, team });
  const LINKS = [
    { href: "/recap", title: "Season Recap", sub: "The standings, the season's swings, the awards", id: "recap" },
    { href: "/team", title: "Your lineup decisions", sub: "Every close call this season, week by week", id: "calls" },
    { href: "/draft", title: "Draft History", sub: "Who took whom, and each manager's tendencies", id: "draft" },
  ];
  const lead = $derived(
    note ? note : c.season_over || c.phase === "offseason"
      ? "Your season is over. Here is how it went."
      : "You're out of the title race. Your remaining games still count — here is how the season went.",
  );
</script>

{#if compact}
<section class="rounded-lg border border-line bg-surface px-inset py-3" style="box-shadow:var(--ll-shadow)" data-testid="season-wrap" data-compact="true">
  <h2 class="text-lg leading-tight font-bold">Your season</h2>
  <p class="text-xs leading-snug text-ink-3" data-testid="season-wrap-lead">{lead}</p>
  <ul class="mt-1 divide-y divide-line">
    {#each LINKS as l (l.id)}
      <li>
        <a class="flex min-h-11 items-center justify-between gap-2 py-1 hover:text-accent" href={withContext(l.href, ctx)} data-testid={`season-wrap-${l.id}`}>
          <span class="min-w-0 text-sm font-semibold text-ink" title={l.sub}>{l.title}</span>
          <span class="text-accent" aria-hidden="true">›</span>
        </a>
      </li>
    {/each}
  </ul>
</section>
{:else}
<section class="space-y-2 rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)" data-testid="season-wrap">
  <h2 class="text-xl leading-tight font-bold">Your season</h2>
  <p class="text-base leading-snug text-ink-2" data-testid="season-wrap-lead">{lead}</p>
  <ul class="grid grid-cols-1 gap-2 sm:grid-cols-3">
    {#each LINKS as l (l.id)}
      <li>
        <a class="flex min-h-11 flex-col justify-center rounded-md border border-line-strong px-3 py-2 hover:bg-raised" href={withContext(l.href, ctx)}
          data-testid={`season-wrap-${l.id}`}>
          <span class="text-base font-semibold text-ink">{l.title} <span class="text-accent">›</span></span>
          <span class="text-xs text-ink-3">{l.sub}</span>
        </a>
      </li>
    {/each}
  </ul>
</section>
{/if}
