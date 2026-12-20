<script lang="ts">
  // ---- MS-1 (My Season): the rookie class — every selection this roster made in the season's rookie draft, its starts
  // for this team and its starting points (the basis named on every comparison), the totals, the top share, the picks
  // that came by trade, and this roster's own original slots another roster used. A row opens its weeks.
  import type { RookieStory } from "../../lib/api";
  import { withContext } from "../../lib/md";
  import { pts, slotLabel } from "./format";

  let { rookies, league, team }: { rookies: RookieStory; league: string; team: number } = $props();
  const ctx = $derived({ league, team });
  const rows = $derived(rookies.rows ?? []);
  const top = $derived(rookies.top ? (rows.find((r) => r.player_id === rookies.top?.player_id) ?? null) : null);
  const startingBasis = $derived(rookies.basis !== "players_points");
  // the API's own sentence when it sends one; else the basis code in words
  const basisWord = $derived(
    rookies.basis && /\s/.test(rookies.basis)
      ? rookies.basis
      : startingBasis
        ? "Starting points: points scored while in your starting lineup. Rostered points: points scored while on your roster, started or not"
        : "Rostered points: points scored while on your roster, started or not",
  );
  let open = $state<string | null>(null);
  const href = (id: string) => withContext(`/player/${encodeURIComponent(id)}`, ctx);
</script>

<section class="space-y-3" data-testid="rookies">
  {#if !rookies.available}
    <p class="text-base text-ink-2" data-testid="rookies-unavailable">{rookies.words ?? "No rookie draft to read for this season."}</p>
  {:else}
    {#if top && rookies.top}
      <p class="text-lg leading-snug font-bold" data-testid="rookies-top">
        {top.name} scored {Math.round(rookies.top.share * 100)}% of your class's {startingBasis ? "starting" : "rostered"} points.
      </p>
    {/if}
    <p class="text-sm text-ink-3" data-testid="rookies-basis">{rookies.season} rookie draft · {basisWord.replace(/\.$/, "")}.</p>

    <table class="tabnum w-full table-fixed text-sm" data-testid="rookies-table">
      <thead class="ll-label text-left">
        <tr>
          <th class="w-11 py-1">Pick</th>
          <th class="py-1">Player</th>
          <th class="w-12 py-1 text-right">Starts</th>
          <th class="w-16 py-1 pl-1 text-right">Start pts</th>
          <th class="w-11 py-1"><span class="sr-only">Weeks</span></th>
        </tr>
      </thead>
      <tbody>
        {#each rows as r (r.player_id)}
          {@const isOpen = open === r.player_id}
          <tr class="border-t border-line" data-testid="rookie-row" data-pick={r.pick}>
            <td class="py-2 font-semibold">{r.pick}</td>
            <td class="min-w-0 py-2 pl-1">
              <a class="ll-link block truncate font-semibold" href={href(r.player_id)}>{r.name}</a>
              <span class="block text-xs leading-snug text-ink-3"
                >{r.position}{r.via_trade ? "" : " · own pick"}{#if r.via_trade}<span class="ml-1 rounded-sm bg-raised px-1 font-semibold text-ink-2" data-testid="rookie-via-trade"
                    >via trade</span
                  >{r.original_team_name ? ` from ${r.original_team_name}` : ""}{/if}</span
              >
            </td>
            <td class="py-2 text-right">{r.starts}</td>
            <td class="py-2 text-right font-semibold">{pts(r.starting_points, 1)}</td>
            <td class="py-1 text-right">
              <button
                type="button"
                class="inline-flex h-11 w-11 items-center justify-center rounded-md text-accent hover:bg-raised"
                aria-expanded={isOpen}
                aria-label="{isOpen ? 'Hide' : 'Show'} {r.name}'s weeks"
                onclick={() => (open = isOpen ? null : r.player_id)}
                data-testid="rookie-expand"><span class="chev inline-block transition-transform {isOpen ? 'rotate-90' : ''}" aria-hidden="true">›</span></button
              >
            </td>
          </tr>
          {#if isOpen}
            <tr class="bg-raised" data-testid="rookie-weeks">
              <td colspan="5" class="px-2 py-2">
                <p class="mb-1 text-xs text-ink-2" data-testid="rookie-rostered">Rostered points (started or not): <span class="tabnum font-semibold">{pts(r.rostered_points, 1)}</span> · starting points: <span class="tabnum font-semibold">{pts(r.starting_points, 1)}</span></p>
                <table class="tabnum w-full text-xs">
                  <thead class="ll-label text-left"><tr><th class="py-0.5">Week</th><th class="py-0.5">Slot</th><th class="py-0.5">Started</th><th class="py-0.5 text-right">Points</th></tr></thead>
                  <tbody>
                    {#each r.weeks.filter((w) => w.on_roster) as w (w.week)}
                      <tr class={w.started ? "font-semibold text-ink" : "text-ink-3"} data-testid="rookie-week">
                        <td class="py-0.5">{w.week}</td>
                        <td class="py-0.5">{w.started ? slotLabel(w.slot) : "Bench"}</td>
                        <td class="py-0.5">{w.started ? "Yes" : "No"}</td>
                        <td class="py-0.5 text-right">{pts(w.points, 1)}</td>
                      </tr>
                    {/each}
                  </tbody>
                </table>
              </td>
            </tr>
          {/if}
        {/each}
      </tbody>
      <tfoot>
        <tr class="border-t-2 border-line-strong font-bold" data-testid="rookies-totals">
          <td class="py-2" colspan="2">{rookies.totals.selections} selection{rookies.totals.selections === 1 ? "" : "s"}</td>
          <td class="py-2 text-right">{rookies.totals.starts}</td>
          <td class="py-2 text-right">{pts(rookies.totals.starting_points, 1)}</td>
          <td></td>
        </tr>
      </tfoot>
    </table>

    {#if rookies.own_picks_elsewhere?.length}
      <div class="rounded-md bg-sunken px-3 py-2 text-sm" data-testid="rookies-elsewhere">
        <p class="ll-label mb-1">Your own picks, used by others</p>
        <ul class="space-y-0.5">
          {#each rookies.own_picks_elsewhere as o (o.pick)}
            <li class="text-ink-2">Your original {o.pick} became <a class="ll-link" href={href(o.player_id)}>{o.name}</a> on {o.team_name ? `${o.team_name}'s` : "another"} roster.</li>
          {/each}
        </ul>
      </div>
    {/if}
  {/if}
</section>
