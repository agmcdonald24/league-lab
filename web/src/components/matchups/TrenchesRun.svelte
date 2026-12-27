<script lang="ts">
  // ---- TR-1: the run game over the last six games: the offense, what the opponent allowed, the league, the same two
  // rates on both sides with their counts. Context only: it is not adjusted for who is missing.
  import type { TrGame, TrRunSide } from "../../lib/api";
  import { teamLabel } from "../../lib/theme";
  import { gamesWords, ofWords, pctWords, weekWords } from "../../lib/trenches";

  let { d }: { d: TrGame } = $props();
  const sides = $derived<{ key: string; label: string; s: TrRunSide | null }[]>([
    { key: "offense", label: `${teamLabel(d.offense)} runs`, s: d.run.offense },
    { key: "defense", label: `Against ${teamLabel(d.defense)}`, s: d.run.defense },
    { key: "league", label: "League", s: d.run.league },
  ]);
  const ROWS = [
    { key: "success", label: "Successful", hint: "gained expected points", of: (s: TrRunSide | null) => [s?.success_n, s?.epa_known] as const },
    { key: "stuff", label: "Stopped", hint: "no gain or a loss", of: (s: TrRunSide | null) => [s?.stuff_n, s?.yards_known] as const },
  ];
</script>

<section class="space-y-2 rounded-lg border border-line bg-surface p-3 wide:p-4" style="box-shadow:var(--ll-shadow)" aria-labelledby="trenches-run-h" data-testid="trenches-run">
  <h4 id="trenches-run-h" class="text-lg font-bold">Recent run game</h4>
  {#if d.run.status === "missing"}
    <p class="ll-empty text-sm">Rushing numbers for these teams are not available yet.</p>
  {:else}
    <table class="w-full table-fixed text-sm">
      <thead>
        <tr class="align-bottom text-xs text-ink-3">
          <th scope="col" class="w-[27%] py-1 text-left font-semibold"><span class="sr-only">Share of runs</span></th>
          {#each sides as x (x.key)}<th scope="col" class="px-1 py-1 text-right font-semibold">{x.label}<span class="block font-normal">{x.key === "league" ? "" : gamesWords(x.s?.games)}</span></th>{/each}
        </tr>
      </thead>
      <tbody>
        {#each ROWS as r (r.key)}
          <tr class="border-t border-line align-top" data-testid={`trenches-run-${r.key}`}>
            <th scope="row" class="py-2 text-left font-semibold">{r.label}<span class="block text-xs font-normal text-ink-3">{r.hint}</span></th>
            {#each sides as x (x.key)}{@const [n, den] = r.of(x.s)}<td class="tabnum px-1 py-2 text-right" data-side={x.key}><strong>{pctWords(n, den)}</strong>{#if n != null && den}<span class="block text-xs text-ink-3">{ofWords(n, den)}</span>{/if}</td>{/each}
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="text-xs leading-snug text-ink-3">
      {#each sides.slice(0, 2) as x (x.key)}{#if x.s?.weeks?.length}{`${x.label}: ${weekWords(x.s.weeks)}. `}{/if}{/each}{d.run.definition ?? ""} Not adjusted for who is missing this week.
    </p>
  {/if}
</section>
