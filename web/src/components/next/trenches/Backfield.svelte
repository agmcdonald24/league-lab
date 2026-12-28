<script lang="ts">
  // UX-1: who has had the ball behind this line: carries, red-zone carries and snaps, each over the team's own total, and
  // how many of the team's games he was in. The back a link was about is marked, even when he is second. A row opens his card.
  import type { TrBack, TrGame } from "../../../lib/api";
  import { bigPct, markOf } from "../../../lib/next/trenches";
  import { openPlayer } from "../../../lib/player-drawer.svelte";
  import { teamLabel } from "../../../lib/theme";
  import { availClass, ofWords, pct, SLOT_WORDS, type MineMap } from "../../../lib/trenches";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";

  let { d, mine, asked, askedIdle }: { d: TrGame; mine: MineMap; asked: string | null; askedIdle: boolean } = $props();
  const games = $derived(d.backs.find((b) => b.team_games != null)?.team_games ?? null);
  const part = (n: number | null, den: number | null, what: string) => (n == null || !den ? `${what} unavailable` : `${ofWords(n, den)} ${what}`);
  const played = (b: TrBack) => (b.games == null ? null : b.team_games == null ? `${b.games} played` : `played ${b.games} of ${b.team_games}`);
</script>

<section class="nx-panel" aria-labelledby="nx-backs-h" data-testid="backfield">
  <div class="px-4 pt-4 pb-3">
    <h3 id="nx-backs-h" tabindex="-1" class="nx-h2 scroll-mt-20">{teamLabel(d.offense)} backfield</h3>
    <p class="mt-1 text-xs text-ink-3">{games ? `Last ${games} team game${games === 1 ? "" : "s"}` : "Recent team games"}. Team totals include games a back missed.</p>
    {#if askedIdle}<p class="mt-2 text-[13px] text-warn" data-testid="backfield-idle">The back you came from has no carry or snap in these games.</p>{/if}
  </div>
  <ul>
    {#each d.backs as b (b.gsis_id)}
      {@const own = mine.get(b.gsis_id)}
      {@const m = markOf(b.availability)}
      {@const p = pct(b.carries, b.team_rushes)}
      <li>
        <button type="button" class="nx-row flex w-full items-center gap-3 border-t border-line px-4 py-2.5 text-left focus-visible:-outline-offset-3" class:on={b.gsis_id === asked} onclick={(e) => openPlayer(b.gsis_id, { origin: "matchups", context: { name: b.player_name }, returnFocus: e.currentTarget })} data-testid="backfield-row" data-id={b.gsis_id} data-asked={b.gsis_id === asked ? "yes" : undefined}>
          <Face url={b.headshot_url} name={b.player_name} size={40} tone={m && m.tone !== "line" ? m.tone : own ? "lime" : "none"} mark={m?.text} />
          <span class="min-w-0 flex-1">
            <span class="flex items-end justify-between gap-2"><span class="flex min-w-0 flex-wrap items-baseline gap-x-2"><b>{b.player_name}</b>{#if own}<span class="text-xs text-accent">{SLOT_WORDS[own]}</span>{/if}{#if b.returning}<span class="nx-sky text-xs">Returning</span>{/if}{#if m}<span class="text-xs {availClass(b.availability)}">{b.availability?.label}</span>{/if}</span><span class="nx-num shrink-0 text-2xl" class:text-ink-3={p === null} data-testid="backfield-pct">{bigPct(b.carries, b.team_rushes)}</span></span>
            <span class="nx-bar mt-1" aria-hidden="true"><i style="width:{p ?? 0}%"></i></span>
            <span class="tabnum mt-1.5 block text-xs leading-snug text-ink-3">{part(b.carries, b.team_rushes, "carries")}{#if played(b)}, {played(b)}{/if}<br />{part(b.rz_carries, b.team_rz_rushes, "in the red zone")}, {part(b.offense_snaps, b.team_snaps, "snaps")}</span>
            {#if b.note}<span class="mt-0.5 block text-xs leading-snug text-ink-2">{b.note}</span>{/if}
          </span>
          <span class="text-ink-3"><Icon name="right" size={15} /></span>
        </button>
      </li>
    {:else}
      <li class="border-t border-line p-4 text-ink-2">No back has a carry or a snap in the games covered.</li>
    {/each}
  </ul>
</section>
