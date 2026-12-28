<script lang="ts">
  // UX-1: a dynasty team's rookie picks by year, each with whose pick it was (GET /api/team/picks).
  import type { TeamPick, TeamPicks } from "../../../lib/api";
  import { withContext, type LinkContext } from "../../../lib/md";
  import type { Remote } from "../../../lib/remote.svelte";
  import ErrorCard from "../../ErrorCard.svelte";
  import Icon from "../Icon.svelte";

  let { r, ctx }: { r: Remote<TeamPicks>; ctx: LinkContext } = $props();
  const d = $derived(r.data);
  const of = (list: TeamPick[] | undefined, s: number) => (list ?? []).filter((p) => p.season === s);
  const from = (p: TeamPick) => (p.origin === "acquired" ? `From ${p.original_team ?? `roster ${p.original_roster_id}`}` : "Your own");
</script>

{#if r.failure}
  <div class="p-3"><ErrorCard failure={r.failure} compact onretry={() => r.retry()} /></div>
{:else if !d}
  <div class="space-y-2 p-3" role="status"><span class="sr-only">Loading…</span><div class="ll-skel h-14"></div><div class="ll-skel h-14"></div></div>
{:else}
  {#if d.words}<p class="nx-callout m-3" data-testid="picks-words">{d.words}</p>{/if}
  {#each d.seasons ?? [] as s (s)}
    <section data-testid="picks-year" data-season={s} aria-label="{s} picks">
      <h3 class="nx-cap px-4 pt-4 pb-1.5">{s}</h3>
      <ul>
        {#each of(d.owned, s) as p (`${p.round}-${p.original_roster_id}`)}
          <li>
            <a class="nx-action px-4" href={withContext(p.board_href, ctx)} data-testid="pick">
              <span class="min-w-0"><span class="break-words">{p.pick_label}</span><small>{from(p)}{p.certain ? "" : " · not confirmed"}</small></span><Icon name="right" size={16} />
            </a>
          </li>
        {/each}
        {#each of(d.traded_away, s) as p (`away-${p.round}-${p.original_roster_id}`)}
          <li class="flex min-h-11 items-center border-t border-line px-4 py-2 text-xs text-ink-3" data-testid="pick-away">Your {p.pick_label} went to {p.owner_team ?? "another team"}</li>
        {/each}
        {#if !of(d.owned, s).length && !of(d.traded_away, s).length}<li class="border-t border-line px-4 py-3 text-ink-3">No {s} picks.</li>{/if}
      </ul>
    </section>
  {/each}
{/if}
