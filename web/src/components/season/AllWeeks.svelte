<script lang="ts">
  // ---- MS-1 (My Season): All weeks — every regular-season week of this roster (result, starters, bench) and the
  // user's own swap: a completed week, a starter out, a player from that week's roster in. The server checks the slot
  // fit (a 422's words are shown here and on the replay).
  import type { MySeasonReady } from "../../lib/api";
  import type { Scenario } from "./scenario.svelte";
  import { pts, slotLabel } from "./format";

  let { data, scenario }: { data: MySeasonReady; scenario: Scenario | null } = $props();
  const final = $derived(new Set(data.baseline.weeks));
  const weeks = $derived(data.weeks);
  let week = $state<number | null>(null);
  let out = $state("");
  let inn = $state("");
  const wk = $derived(weeks.find((w) => w.week === week) ?? null);
  const bench = $derived((wk?.bench ?? []).filter((p) => !p.reserve));
  const canAdd = $derived(!!scenario && wk !== null && out !== "" && inn !== "");
  function add() {
    if (!scenario || week === null || !out || !inn) return;
    scenario.addSwap({ week, out, in: inn });
    out = "";
    inn = "";
  }
  const problem = $derived(scenario?.problem?.kind === "invalid" ? scenario.problem : null);
</script>

<details class="rounded-lg border border-line bg-surface" data-testid="all-weeks">
  <summary class="flex min-h-12 cursor-pointer items-center gap-2 px-inset py-3 font-bold"><span class="chev" aria-hidden="true">›</span>All weeks</summary>
  <div class="space-y-4 border-t border-line px-inset py-3">
    {#if scenario}
      <form class="space-y-2 rounded-md bg-raised p-3" onsubmit={(e) => (e.preventDefault(), add())} data-testid="custom-swap">
        <p class="text-sm font-semibold">Try your own swap <span class="font-normal text-ink-3">(Hindsight: actual scores)</span></p>
        <div class="grid gap-2 sm:grid-cols-3">
          <label class="text-sm"
            ><span class="ll-label block">Week</span>
            <select class="ll-input mt-1 min-h-11 w-full" bind:value={week} onchange={() => ((out = ""), (inn = ""))} data-testid="custom-week">
              <option value={null}>Pick a week</option>
              {#each weeks.filter((w) => final.has(w.week)) as w (w.week)}<option value={w.week}>Week {w.week} · {w.result ?? "bye"}</option>{/each}
            </select>
          </label>
          <label class="text-sm"
            ><span class="ll-label block">Starter out</span>
            <select class="ll-input mt-1 min-h-11 w-full" bind:value={out} disabled={!wk} data-testid="custom-out">
              <option value="">Pick a starter</option>
              {#each wk?.starters ?? [] as p (p.player_id)}<option value={p.player_id}>{slotLabel(p.slot)} · {p.name} ({pts(p.points)})</option>{/each}
            </select>
          </label>
          <label class="text-sm"
            ><span class="ll-label block">Bench player in</span>
            <select class="ll-input mt-1 min-h-11 w-full" bind:value={inn} disabled={!wk} data-testid="custom-in">
              <option value="">Pick a bench player</option>
              {#each bench as p (p.player_id)}<option value={p.player_id}>{p.position} · {p.name} ({pts(p.points)})</option>{/each}
            </select>
          </label>
        </div>
        <button type="submit" class="ll-control text-sm" disabled={!canAdd} data-testid="custom-add">Add to the replay</button>
        {#if problem}
          <ul class="text-sm text-bad" role="alert">
            {#each problem.errors as e (e.index + e.code)}<li data-testid="custom-error">{e.words}</li>{/each}
          </ul>
        {/if}
      </form>
    {/if}

    <ul class="divide-y divide-line" data-testid="all-weeks-list">
      {#each weeks as w (w.week)}
        <li class="py-1" data-testid="all-week" data-week={w.week}>
          <details>
            <summary class="flex min-h-11 cursor-pointer items-center justify-between gap-2 text-sm">
              <span class="min-w-0 truncate"><span class="font-bold">Week {w.week}</span> <span class="text-ink-3">vs {w.opponent?.team_name ?? "bye"}</span>{#if w.adjusted}<span class="ml-1 text-xs text-warn">adjusted</span>{/if}</span>
              <span class="tabnum shrink-0"
                >{pts(w.points)}–{pts(w.opponent_points)}
                <span class="ml-1 inline-block w-4 text-right font-bold {w.result === 'W' ? 'text-good' : w.result === 'L' ? 'text-bad' : 'text-ink-2'}">{w.result ?? "—"}</span></span
              >
            </summary>
            <div class="grid gap-3 pb-2 text-sm sm:grid-cols-2">
              <div>
                <p class="ll-label mb-0.5">Starters</p>
                <ul>
                  {#each w.starters as p (p.player_id)}
                    <li class="flex items-baseline justify-between gap-2"><span class="min-w-0 truncate"><span class="ll-label mr-1 inline-block w-14">{slotLabel(p.slot)}</span>{p.name}</span><span class="tabnum">{pts(p.points)}</span></li>
                  {/each}
                </ul>
              </div>
              <div>
                <p class="ll-label mb-0.5">Bench</p>
                <ul>
                  {#each w.bench as p (p.player_id)}
                    <li class="flex items-baseline justify-between gap-2 text-ink-2">
                      <span class="min-w-0 truncate"><span class="ll-label mr-1 inline-block w-14">{p.position}</span>{p.name}{p.reserve ? " (IR)" : ""}</span><span class="tabnum">{pts(p.points)}</span>
                    </li>
                  {/each}
                </ul>
              </div>
            </div>
          </details>
        </li>
      {/each}
    </ul>
  </div>
</details>
