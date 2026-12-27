<script lang="ts">
  // ---- TR-1: the field: the front's regulars by role group above the ball, the projected five below it, the offense at
  // the bottom. A tap opens the player's evidence under the field; Escape closes it and returns to him. The groups say
  // where a player is listed, so the row is never drawn as a formation; five linemen without sure slots are only names.
  import type { TrAvailability, TrDefender, TrGame, TrLinePlayer } from "../../lib/api";
  import { drawer } from "../../lib/player-drawer.svelte";
  import { teamLabel } from "../../lib/theme";
  import { availClass, availTag, gamesWords, ofWords, pctWords, projectedFive, surname, weekWords, type Scenario } from "../../lib/trenches";
  import Headshot from "../Headshot.svelte";

  let { d, scenario }: { d: TrGame; scenario: Scenario } = $props();

  const off = $derived(teamLabel(d.offense));
  const def = $derived(teamLabel(d.defense));
  const five = $derived(projectedFive(d.line));
  const groups = $derived(
    (["edge", "interior"] as const).map((k) => ({ key: k, label: k === "edge" ? "Edge" : "Interior", spots: d.front.spots.filter((s) => s.group === k) })).filter((x) => x.spots.length),
  );
  const CHANGE = { new: "New", returning: "Back", moved: "Moved" } as const;

  let open = $state<string | null>(null); // "d:<id>" or "o:<id>"
  let root = $state<HTMLElement | null>(null);
  const defender = $derived(open?.startsWith("d:") ? ([...d.front.spots, ...d.front.rotation].find((x) => `d:${x.gsis_id}` === open) ?? null) : null);
  const blocker = $derived(open?.startsWith("o:") ? (five.find((x) => `o:${x.gsis_id}` === open) ?? null) : null);
  const toggle = (k: string) => (open = open === k ? null : k);
  function close() {
    const k = open;
    open = null;
    if (k) root?.querySelector<HTMLElement>(`[data-spot="${CSS.escape(k)}"]`)?.focus({ preventScroll: true });
  }
  function onkey(e: KeyboardEvent) {
    if (e.key === "Escape" && open && !drawer.key) close();
  }
  const past = (id: string) =>
    d.line.history.map((h) => {
      const p = h.players.find((x) => x.gsis_id === id);
      return { key: h.game_id, week: h.week, opponent: teamLabel(h.opponent), words: p ? `${h.has_slots && p.slot ? `${p.slot}, ` : ""}${p.offense_snaps ?? "unknown"}${h.team_snaps != null ? ` of ${h.team_snaps}` : ""} snaps` : "not among the five snap leaders" };
    });
  const edgeColor = (a: TrAvailability) => (a.tone === "out" ? "border-bad" : a.tone === "q" ? "border-warn border-dashed" : a.tone === "unknown" ? "border-line-strong border-dashed" : "border-line-strong");
</script>

<svelte:window onkeydown={onkey} />

{#snippet spot(key: string, pos: string, name: string, a: TrAvailability, tag: string | null, tagClass: string)}
  <button
    type="button"
    class="flex min-h-16 min-w-0 flex-1 flex-col items-center gap-1 rounded-md px-0 py-1.5 text-center hover:bg-raised aria-expanded:bg-raised"
    aria-expanded={open === key}
    aria-controls="trenches-spot"
    aria-label={`${name}, ${pos}${tag ? `, ${tag}` : ""}`}
    onclick={() => toggle(key)}
    data-spot={key}
    data-testid="trenches-spot-button"
  >
    <span class="grid h-9 min-w-10 place-items-center rounded-md border-2 bg-surface px-1.5 text-xs font-extrabold text-ink {edgeColor(a)}" aria-hidden="true">{pos}</span>
    <span class="w-full text-[11px] leading-tight font-semibold sm:text-xs break-words text-ink {a.confirmed_out ? 'line-through decoration-bad' : ''}">{surname(name)}</span>
    {#if tag}<span class="text-[11px] leading-tight font-bold {tagClass}">{tag}</span>{/if}
  </button>
{/snippet}

<div class="border-t border-line bg-sunken px-2 py-3 wide:px-4" bind:this={root} data-testid="trenches-field">
  <p class="mb-1.5 text-center text-xs text-ink-2"><strong class="text-ink">{def} front.</strong> Main rotation by listed role, not a formation.</p>
  {#if groups.length}
    <div class="flex flex-col gap-2 sm:flex-row" data-testid="trenches-front">
      {#each groups as grp (grp.key)}
        <div class="min-w-0 rounded-md border border-line px-1 pt-1" style="flex:{grp.spots.length} 1 0%" role="group" aria-label={`${def} ${grp.label.toLowerCase()}`}>
          <p class="ll-label text-center">{grp.label}</p>
          <div class="flex gap-0.5">
            {#each grp.spots as p (p.gsis_id)}
              {@const s = scenario[p.gsis_id]}
              {@render spot(`d:${p.gsis_id}`, p.listed ?? (grp.key === "edge" ? "Edge" : "DL"), p.player_name, p.availability, s ? `What if: ${s}` : availTag(p.availability), s ? "text-warn" : availClass(p.availability))}
            {/each}
          </div>
        </div>
      {/each}
    </div>
  {:else}
    <p class="rounded-md border border-dashed border-line-strong p-3 text-center text-sm text-ink-2" data-testid="trenches-front-missing">{d.front.reason ?? `${def}'s front is not available for this game.`}</p>
  {/if}

  <div class="my-2.5 flex items-center gap-3" aria-hidden="true"><span class="h-px flex-1 bg-line-strong"></span><span class="h-2.5 w-4 rotate-[-20deg] rounded-[50%] bg-warn"></span><span class="h-px flex-1 bg-line-strong"></span></div>

  {#if five.length}
    <div class="flex gap-0.5" role="group" aria-label={`${off} projected line`} data-testid="trenches-line" data-status={d.line.status}>
      {#each five as p (p.gsis_id)}
        {@const flag = availTag(p.availability) ?? (p.change ? CHANGE[p.change] : null)}
        {@render spot(`o:${p.gsis_id}`, p.slot ?? "OL", p.player_name, p.availability, flag, availTag(p.availability) ? availClass(p.availability) : "text-accent")}
      {/each}
    </div>
    <p class="mt-1.5 text-center text-xs text-ink-2"><strong class="text-ink">{off} projected line.</strong> {d.line.status === "names" ? (d.line.reason ?? "The slots are not certain, so these are names only.") : (d.line.projected_words ?? "From the latest depth chart.")}</p>
  {:else}
    <p class="rounded-md border border-dashed border-line-strong p-3 text-center text-sm text-ink-2" data-testid="trenches-line-missing">{d.line.reason ?? `${off}'s projected line is not available for this game.`}</p>
  {/if}
  {#if d.line.absent.length}
    <ul class="mt-2 space-y-1 text-center text-sm" data-testid="trenches-absent">
      {#each d.line.absent as a (a.gsis_id)}
        <li><span class="font-semibold text-ink">{a.player_name}</span>{#if a.slot}<span class="text-ink-3">{` (${a.slot})`}</span>{/if}<span class="text-ink-2">, a recent regular:&nbsp;</span><span class="font-semibold {availClass(a.availability)}">{a.words ?? a.availability.words}</span>{#if a.is_new}<span class="text-ink-2">&nbsp;· new this week</span>{/if}</li>
      {/each}
    </ul>
  {/if}

  <div id="trenches-spot" aria-live="polite">
    {#if defender}{@render defenderDetail(defender)}{:else if blocker}{@render blockerDetail(blocker)}{:else}<p class="mt-2 text-center text-xs text-ink-3">Tap a player for his snaps and status.</p>{/if}
  </div>
</div>

{#snippet head(p: TrDefender | TrLinePlayer, team: string, what: string)}
  <div class="flex items-center gap-3">
    <Headshot url={p.headshot_url} name="" {team} size={40} />
    <div class="min-w-0 flex-1">
      <p class="font-bold text-ink">{p.player_name}</p>
      <p class="text-xs text-ink-3">{what}</p>
    </div>
    <button type="button" class="ll-control px-3 text-sm" onclick={close} data-testid="trenches-spot-close">Close</button>
  </div>
  <p class="font-semibold {availClass(p.availability)}">{p.availability.words}{#if p.availability.practice && !p.availability.words.includes("practice")}<span class="font-normal text-ink-3">{` · practice: ${p.availability.practice}`}</span>{/if}</p>
{/snippet}

{#snippet defenderDetail(p: TrDefender)}
  <div class="mt-3 space-y-2 rounded-lg border border-line bg-surface p-3 text-sm leading-snug" data-testid="trenches-spot">
    {@render head(p, d.defense, `${def} · ${p.group === "edge" ? "Edge" : "Interior"}${p.listed ? `, listed ${p.listed}` : ""}`)}
    <p class="tabnum text-ink-2">{ofWords(p.snaps, p.group_snaps)} {p.group} snaps ({pctWords(p.snaps, p.group_snaps)}){d.front.groups[p.group]?.weeks?.length ? `, ${weekWords(d.front.groups[p.group].weeks)}` : ""}.{p.games != null ? ` He played in ${gamesWords(p.games)}.` : ""}</p>
    {#if p.is_new}<p class="text-ink-2">This is new: he played in the previous game.</p>{/if}
    <p class="text-xs text-ink-3">Snaps by players listed in the group. It does not say where he lined up on a play.</p>
  </div>
{/snippet}

{#snippet blockerDetail(p: TrLinePlayer)}
  <div class="mt-3 space-y-2 rounded-lg border border-line bg-surface p-3 text-sm leading-snug" data-testid="trenches-spot">
    {@render head(p, d.offense, `${off} · ${p.slot ? `projected at ${p.slot}` : "projected in the five, slot not certain"}`)}
    {#if p.change_words}<p class="text-ink-2">{p.change_words}</p>{/if}
    {#if d.line.history.length}
      <ul class="tabnum space-y-0.5 text-ink-2">
        {#each past(p.gsis_id) as h (h.key)}<li><span class="text-ink-3">Week {h.week} ({h.opponent}):</span> {h.words}</li>{/each}
      </ul>
    {/if}
  </div>
{/snippet}
