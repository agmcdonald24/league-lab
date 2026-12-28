<script lang="ts">
  // UX-1: a tap on the field: his full name, where he is listed, his designation, his recent snaps and who says so. A
  // back also has the full card; the linemen do not, so nothing here pretends they do.
  import type { TrAvailability, TrGame } from "../../../lib/api";
  import { GROUP_WORDS, lineRow, localStamp } from "../../../lib/next/trenches";
  import { openPlayer } from "../../../lib/player-drawer.svelte";
  import { teamLabel } from "../../../lib/theme";
  import { availClass, gamesWords, ofWords, pctWords, SLOT_WORDS, weekWords, type MineMap, type Scenario } from "../../../lib/trenches";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";
  import Sheet from "../Sheet.svelte";

  let { d, id = $bindable(null), opener, mine, scenario }: { d: TrGame; id?: string | null; opener: HTMLElement | null; mine: MineMap; scenario: Scenario } = $props();

  const defender = $derived([...d.front.rotation, ...d.front.spots].find((x) => x.gsis_id === id) ?? null);
  const back = $derived(d.backs.find((x) => x.gsis_id === id) ?? null);
  const absent = $derived(d.line.absent.find((x) => x.gsis_id === id) ?? null);
  const blocker = $derived(lineRow(d).men.find((x) => x.gsis_id === id) ?? d.line.projected.find((x) => x.gsis_id === id) ?? null);
  const who = $derived(defender ?? back ?? blocker ?? (absent && { ...absent, headshot_url: null }));
  const a = $derived<TrAvailability | null>(who?.availability ?? null);
  const team = $derived(teamLabel(defender ? d.defense : d.offense));
  const spot = $derived(
    defender
      ? `${team} ${GROUP_WORDS[defender.group].toLowerCase()} defender${defender.listed ? `, listed at ${defender.listed}` : ""}`
      : back
        ? `${team} running back`
        : `${team} offensive line${blocker?.slot ? `, projected at ${blocker.slot}` : absent?.slot ? `, last at ${absent.slot}` : ", spot not certain"}`,
  );
  const games = $derived(
    d.line.history.map((h) => {
      const p = h.players.find((x) => x.gsis_id === id);
      return { key: h.game_id, label: `Week ${h.week}, ${teamLabel(h.opponent)}`, words: p ? `${p.offense_snaps ?? "unknown"}${h.team_snaps ? ` of ${h.team_snaps}` : ""} snaps${h.has_slots && p.slot ? ` at ${p.slot}` : ""}` : "not one of the five snap leaders" };
    }),
  );
  const own = $derived(id ? mine.get(id) : undefined);
</script>

<Sheet bind:open={() => id !== null && !!who, (v) => v || (id = null)} title={who?.player_name ?? ""} testid="man-sheet">
  {#if who}
    <div class="flex items-center gap-3.5">
      <Face url={who.headshot_url} name={who.player_name} size={64} tone={a?.tone === "out" ? "coral" : a?.tone === "q" ? "amber" : "line"} eager />
      <div class="min-w-0">
        <p class="font-bold">{spot}</p>
        {#if own}<p class="text-accent">{SLOT_WORDS[own]}</p>{/if}
      </div>
    </div>

    <dl class="facts" data-testid="man-facts">
      <div>
        <dt>Status</dt>
        <dd class="font-bold {availClass(a)}">{a?.label ?? "Unavailable"}{#if id && scenario[id] === "out"}<span class="block text-xs font-normal text-ink-2">Out in your scenario only.</span>{/if}</dd>
      </div>
      {#if a?.injury}<div><dt>Injury</dt><dd>{a.injury}</dd></div>{/if}
      {#if a?.practice}<div><dt>Practice</dt><dd>{a.practice === "DNP" ? "Did not practice" : a.practice}</dd></div>{/if}
      <div>
        <dt>Source</dt>
        <dd>{a?.source ?? "Not known"}{#if a?.as_of}<span class="block text-xs text-ink-3">Last update {localStamp(a.as_of)}</span>{/if}</dd>
      </div>
      {#if defender}
        <div>
          <dt>Recent work</dt>
          <dd class="tabnum" data-testid="man-work">
            {ofWords(defender.snaps, defender.group_snaps)}{defender.snaps != null && defender.group_snaps ? ` ${defender.group} snaps (${pctWords(defender.snaps, defender.group_snaps)})` : ""}
            <span class="block text-xs text-ink-3">{#if defender.games != null}Played in {gamesWords(defender.games)}{/if}{#if d.front.groups[defender.group].weeks.length}{`, ${weekWords(d.front.groups[defender.group].weeks)}`}{/if}</span>
          </dd>
        </div>
      {:else if back}
        <div>
          <dt>Recent work</dt>
          <dd class="tabnum">
            {ofWords(back.carries, back.team_rushes)}{back.carries != null ? " carries" : ""}<br />{ofWords(back.offense_snaps, back.team_snaps)}{back.offense_snaps != null ? " snaps" : ""}
            {#if back.games != null}<span class="block text-xs text-ink-3">Played in {back.games}{back.team_games != null ? ` of ${back.team_games} team games` : " games"}</span>{/if}
          </dd>
        </div>
      {:else}
        <div>
          <dt>Recent work</dt>
          <dd class="tabnum" data-testid="man-work">{#each games as g (g.key)}<span class="block"><span class="text-ink-3">{g.label}:</span> {g.words}</span>{:else}Unavailable{/each}</dd>
        </div>
      {/if}
    </dl>
    {#if blocker?.change_words}<p class="nx-callout mt-3">{blocker.change_words}</p>{:else if absent && !blocker && absent.words && absent.words !== a?.words}<p class="nx-callout mt-3">{absent.words}</p>{/if}
    {#if defender?.is_new}<p class="nx-callout mt-3">New since the last game, which he played.</p>{/if}
    {#if defender}<p class="mt-3 text-xs text-ink-3">Snaps by players listed in the group. Where he lined up on a play is not known.</p>{/if}
    {#if back}
      <button type="button" class="nx-go mt-4 w-full" onclick={() => openPlayer(back.gsis_id, { origin: "matchups", context: { name: back.player_name }, returnFocus: opener })} data-testid="man-card">Open player card <Icon name="right" size={16} /></button>
    {/if}
  {/if}
</Sheet>

<style>
  .facts {
    margin-top: 1rem;
    border-top: 1px solid var(--ll-line);
  }
  .facts > div {
    display: grid;
    grid-template-columns: 6.5rem minmax(0, 1fr);
    gap: 0.75rem;
    border-bottom: 1px solid var(--ll-line);
    padding: 0.625rem 0;
  }
  dt {
    color: var(--ll-ink-3);
  }
</style>
