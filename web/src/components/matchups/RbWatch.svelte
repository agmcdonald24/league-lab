<script lang="ts">
  // ---- RB-W (docs/RB_MATCHUPS.md; the owner's brief "RB matchups to watch" § 1): the weekly feature under the RB
  // selector — one lead story and up to two more headlines, all inside one "Matchups to watch" summary that can be
  // closed when the manager wants the table (the choice kept on this device). "My backs · All backs" when a team is
  // picked and one of its backs has a story. A tap on the name opens the standard player drawer (video at its top); "See
  // the evidence" opens the story inline (RbStory, fetched only then). Research only: nothing here moves a projection.
  import type { RbFeature, RbStoryCard } from "../../lib/api";
  import { openPlayer } from "../../lib/player-drawer.svelte";
  import { fmtValue, gameWords, kickoffWords, leadOf, readOpen, writeOpen } from "../../lib/rbwatch";
  import Chips from "../Chips.svelte";
  import Headshot from "../Headshot.svelte";
  import RbStory from "./RbStory.svelte";

  let {
    feature,
    league,
    team,
    onauth,
    game = "",
    q = "",
  }: { feature: RbFeature; league: string; team: number | null; onauth: () => void; game?: string; q?: string } = $props();

  let open = $state(readOpen());
  function toggle() {
    open = !open;
    writeOpen(open);
  }

  // the board's own filters hold here too: a picked game, a searched name
  const keep = (s: RbStoryCard) =>
    (!game || s.game_id === game) && (q.trim().length < 2 || s.players.some((p) => p.player_name.toLowerCase().includes(q.trim().toLowerCase())));
  const all = $derived((feature.stories ?? []).filter(keep).slice(0, 3));
  const mine = $derived(team === null ? [] : (feature.mine ?? []).filter(keep).slice(0, 3));
  let pick = $state<"mine" | "all" | null>(null); // null: My backs when they have a story
  const whose = $derived(mine.length === 0 ? "all" : (pick ?? "mine"));
  const stories = $derived(whose === "mine" ? mine : all);

  let expanded = $state<string | null>(null);
  $effect(() => {
    void whose;
    expanded = null;
  });

  const count = $derived(`${stories.length} ${stories.length === 1 ? "story" : "stories"}`);
</script>

{#if all.length > 0 || mine.length > 0}
  <section class="rounded-lg border border-line bg-surface" style="box-shadow:var(--ll-shadow)" data-testid="rbwatch" data-open={open}>
    <h2 class="m-0">
      <button
        type="button"
        class="flex min-h-12 w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left"
        aria-expanded={open}
        aria-controls="rbwatch-body"
        onclick={toggle}
        data-testid="rbwatch-toggle"
      >
        <span class="min-w-0 flex-1">
          <span class="block text-base font-bold leading-tight">Matchups to watch</span>
          <span class="block text-sm text-ink-3" data-testid="rbwatch-caption"
            >{feature.week != null ? `Week ${feature.week} · ` : ""}{count}{whose === "mine" ? " about your backs" : ""} · research only</span
          >
        </span>
        <span class="shrink-0 text-xl leading-none text-ink-3 transition-transform {open ? 'rotate-90' : ''}" aria-hidden="true">›</span>
      </button>
    </h2>
    {#if open}
      <div id="rbwatch-body" class="space-y-3 border-t border-line px-3 pt-3 pb-3" data-testid="rbwatch-body">
        {#if mine.length > 0}
          <Chips
            items={[
              { key: "mine", label: "My backs" },
              { key: "all", label: "All backs" },
            ]}
            current={whose}
            label="Whose backs"
            testid="rbwatch-whose"
            onpick={(k) => (pick = k === "all" ? "all" : "mine")}
          />
        {/if}
        {#if stories.length === 0}
          <p class="text-sm text-ink-3" data-testid="rbwatch-none">No story about these backs this week.</p>
        {:else}
          <ol class="grid grid-cols-1 gap-3 wide:grid-cols-2" data-testid="rbwatch-list">
            {#each stories as s, i (s.id)}
              {@render card(s, i === 0)}
            {/each}
          </ol>
        {/if}
        {#if feature.words}<p class="text-xs leading-snug text-ink-3" data-testid="rbwatch-words">{feature.words}</p>{/if}
      </div>
    {/if}
  </section>
{/if}

{#snippet card(s: RbStoryCard, lead: boolean)}
  {@const p = leadOf(s)}
  {@const isOpen = expanded === s.id}
  <li
    class="min-w-0 rounded-lg border border-line bg-page p-3 {lead || isOpen ? 'wide:col-span-2' : ''} {lead ? 'border-l-4 border-l-accent' : ''}"
    data-testid="rbwatch-card"
    data-story={s.id}
    data-lead={lead}
    data-angle={s.angle}
  >
    <article class="space-y-2" aria-label={s.headline}>
      <p class="ll-context" data-testid="rbwatch-angle">{s.angle_label}</p>
      {#if p}
        <div class="flex min-w-0 items-center gap-2.5">
          <Headshot url={p.headshot_url} name={p.player_name} team={s.offense} size={lead ? 44 : 36} />
          <div class="min-w-0 flex-1">
            <button
              type="button"
              class="ll-name inline-flex min-h-11 max-w-full items-center text-left text-base font-bold"
              onclick={(e) => openPlayer(p.gsis_id, { origin: "matchups", returnFocus: e.currentTarget, context: { name: p.player_name } })}
              data-testid="rbwatch-name"><span class="truncate">{p.player_name}</span></button
            >
            <p class="-mt-1.5 text-sm text-ink-3" data-testid="rbwatch-game">
              {gameWords(s)}{#if kickoffWords(s.kickoff_at)}{` · ${kickoffWords(s.kickoff_at)}`}{/if}{#if p.mine}&nbsp;· <span class="font-semibold text-accent">Yours</span>{/if}
            </p>
          </div>
        </div>
      {/if}
      <h3 class="{lead ? 'text-lg' : 'text-base'} leading-snug font-bold text-ink" data-testid="rbwatch-headline">{s.headline}</h3>
      <p class="{lead ? 'text-base' : 'text-sm'} leading-snug text-ink-2" data-testid="rbwatch-preview">{s.preview}</p>
      <dl class="grid grid-cols-3 gap-2" data-testid="rbwatch-values">
        {#each s.values.slice(0, 3) as v (v.key)}
          <div class="min-w-0 rounded-md bg-raised px-2 py-1.5" data-key={v.key}>
            <dt class="text-xs leading-tight font-semibold text-ink-3">{v.label}</dt>
            <dd class="tabnum text-lg font-bold text-ink">{fmtValue(v.value)}</dd>
          </div>
        {/each}
      </dl>
      <button
        type="button"
        class="ll-control w-full sm:w-auto"
        aria-expanded={isOpen}
        aria-controls={`rbstory-${s.id}`}
        onclick={() => (expanded = isOpen ? null : s.id)}
        data-testid="rbwatch-evidence">{isOpen ? "Hide the evidence" : "See the evidence"}</button
      >
      {#if isOpen}
        <div id={`rbstory-${s.id}`}>
          <RbStory {league} {team} {onauth} gsis={s.lead_gsis_id} card={s} />
        </div>
      {/if}
    </article>
  </li>
{/snippet}
