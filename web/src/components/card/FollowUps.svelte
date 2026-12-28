<script lang="ts">
  // ISAF player profiles, revision 2 (the build brief § 1 row 6, § 2): only the follow-ups that apply, each behind one
  // tap — the action's complete set of slot changes (and the whole action's gain, never one swap's share), the
  // projection-only replacement chain (labelled hypothetical; the weekly suggestion leads when they differ), one
  // same-slot comparison (both projections, one more decimal when rounding would hide the margin), the matchup with its
  // scoring basis, dynasty value (dynasty leagues only: no market words in a redraft view) and his player details.
  import type { Snippet } from "svelte";
  import type { PlayerCard } from "../../lib/api";
  import { cardHeadLine, pts1 } from "../../lib/card";
  import { cardIsDynasty, dynastyRank, lastName, marginWords, matchupOf, opponentName } from "../../lib/player-top";
  import { isRef } from "../../lib/refleague";
  import { navigate } from "../../lib/router.svelte";
  import TrenchesLink from "../matchups/TrenchesLink.svelte"; // ---- TR-1

  let {
    d,
    league,
    team = null,
    changesOpen = $bindable(false),
    prefix = "pane",
    testid = "card-more",
    noTrenches = false, // ---- UX-1: the action under the film already goes there
  }: { noTrenches?: boolean; d: PlayerCard; league: string | null; team?: number | null; changesOpen?: boolean; prefix?: string; testid?: string } = $props();

  const dec = $derived(d.decision ?? null);
  const locked = $derived(dec ? dec.state === "locked" || dec.call?.kind === "locked" : !!d.locked);
  const changes = $derived(!locked ? (dec?.changes ?? []) : []);
  const chain = $derived(!locked && dec?.chain?.moves?.length ? dec.chain : null);
  const cmp = $derived(!locked ? (dec?.comparison ?? null) : null);
  const matchup = $derived(matchupOf(d));
  const opp = $derived(opponentName(d));
  // ---- TR-1: a back with a game this week: his line and the front he faces (the view finds the game from the offense)
  const trench = $derived(!noTrenches && d.position === "RB" && d.team && d.game?.opponent && d.game.state !== "bye" ? { offense: d.team, week: d.game.week } : null);
  const dynasty = $derived(!isRef(league) && !!d.dynasty?.words && cardIsDynasty(d));
  const rank = $derived(dynastyRank(d));
  const details = $derived([d.position !== "DEF" ? (d.bio?.words ?? null) : null, cardHeadLine(d) || null].filter((x): x is string => !!x));

  const who = (p: { gsis_id: string | null; name: string }) => (p.gsis_id === d.gsis_id ? lastName(p.name) : p.name);
  const slotWords = (s: string) => (s === "BN" ? "the bench" : s);
  const changesTitle = $derived(changes.length === 2 ? "Review both lineup changes" : changes.length === 1 ? "Review the lineup change" : `Review all ${changes.length} lineup changes`);
  const cmpWords = $derived(cmp ? marginWords(cmp.me.proj, cmp.other.proj, cmp.margin) : null);
  const cmpTitle = $derived(
    cmp ? (dec?.action?.kind === "compare" && cmp.slot ? `Compare the ${cmp.slot} option` : `Compare with ${lastName(cmp.other.name)}`) : "",
  );
  const compareHref = $derived(
    cmp?.other.gsis_id && league
      ? `/compare?a=${encodeURIComponent(d.gsis_id)}&b=${encodeURIComponent(cmp.other.gsis_id)}&league=${encodeURIComponent(league)}${team ? `&team=${team}` : ""}`
      : null,
  );
</script>

{#snippet item(key: string, title: string, body: Snippet)}
  <details class="group border-t border-line" data-testid={`${testid}-${key}`}>
    <summary class="flex min-h-12 cursor-pointer list-none items-center gap-3 py-2 text-sm font-semibold text-ink [&::-webkit-details-marker]:hidden">
      <span class="min-w-0 flex-1">{title}</span>
      <span class="text-lg leading-none text-accent group-open:hidden" aria-hidden="true">+</span>
      <span class="hidden text-lg leading-none text-accent group-open:inline" aria-hidden="true">−</span>
    </summary>
    <div class="pb-3 text-sm leading-snug text-ink-2">{@render body()}</div>
  </details>
{/snippet}

<div class="border-b border-line" data-testid={testid}>
  {#if changes.length}
    <details class="group border-t border-line" bind:open={changesOpen} id={`${testid}-changes`} data-testid={`${testid}-changes`}>
      <summary class="flex min-h-12 cursor-pointer list-none items-center gap-3 py-2 text-sm font-semibold text-ink [&::-webkit-details-marker]:hidden">
        <span class="min-w-0 flex-1">{changesTitle}</span>
        <span class="text-lg leading-none text-accent group-open:hidden" aria-hidden="true">+</span>
        <span class="hidden text-lg leading-none text-accent group-open:inline" aria-hidden="true">−</span>
      </summary>
      <div class="space-y-2 pb-3 text-sm leading-snug text-ink-2">
        <ul class="space-y-1">
          {#each changes as c (c.slot + (c.in.gsis_id ?? c.in.name))}
            <li class="text-ink" data-testid={`${testid}-change`}>
              <span class="font-semibold">{c.slot}</span> · {who(c.in)}{c.out ? ` for ${who(c.out)}` : " into an empty slot"}
            </li>
          {/each}
        </ul>
        {#if dec?.gain !== null && dec?.gain !== undefined}
          <p>{changes.length > 1 ? "Together these changes add" : "This change adds"} {pts1(dec.gain)} projected points.</p>
        {/if}
        {#if dec?.chain?.differs_from_suggestion}<p class="text-ink-3">Both belong to My Week's suggestion, which accounts for injury status. The projection-only lineup can differ.</p>{/if}
      </div>
    </details>
  {/if}

  {#if chain}
    {#snippet chainBody()}
      <p class="ll-label mb-1 text-warn" data-testid={`${testid}-chain-label`}>Hypothetical · projections only</p>
      {#if chain.loss !== null}<p>Without him, your highest projected lineup loses about {pts1(chain.loss)} points.</p>{/if}
      <ul class="mt-1 space-y-1 text-ink">
        {#each chain.moves as m (m.name + m.to)}<li>{m.name} moves from {slotWords(m.from)} to {slotWords(m.to)}.</li>{/each}
      </ul>
      {#if chain.differs_from_suggestion}<p class="mt-1 text-ink-3">My Week's suggestion also checks injury status, so it can differ. The ISAF pick above follows the suggestion.</p>{/if}
    {/snippet}
    {@render item("chain", "See the replacement chain", chainBody)}
  {/if}

  {#if cmp && cmpWords}
    {#snippet cmpBody()}
      <table class="w-full">
        <tbody>
          <tr><th scope="row" class="py-0.5 text-left font-normal text-ink">{cmp.other.name}</th><td class="tabnum py-0.5 text-right font-semibold text-ink">{cmpWords.other}</td></tr>
          <tr><th scope="row" class="py-0.5 text-left font-normal text-ink">{cmp.me.name}</th><td class="tabnum py-0.5 text-right font-semibold text-ink">{cmpWords.me}</td></tr>
        </tbody>
      </table>
      <p class="mt-1">
        Projected points{cmp.slot ? ` for ${cmp.slot}` : ""}, same scoring and projection time.{#if cmpWords.margin}
          {` ${lastName((cmp.margin ?? 0) >= 0 ? cmp.other.name : cmp.me.name)} leads by ${cmpWords.margin}, computed before rounding.`}{/if}
      </p>
      {#if compareHref}
        <a
          class="ll-link mt-1 inline-flex min-h-11 items-center font-semibold"
          href={compareHref}
          onclick={(e) => (e.preventDefault(), navigate(compareHref))}
          data-testid={`${testid}-compare-link`}>Open Compare&nbsp;<span aria-hidden="true">›</span></a
        >
      {/if}
    {/snippet}
    {@render item("compare", cmpTitle, cmpBody)}
  {/if}

  {#if matchup || trench}
    {#snippet matchupBody()}
      {#if matchup}<p class="text-ink">{matchup.words}</p>{/if}
      {#if matchup?.basis}<p class="mt-1 text-ink-3">{matchup.basis}</p>{/if}
      {#if trench}<TrenchesLink id={`card:${d.gsis_id}`} target={trench} {league} {team} testid={`${testid}-trenches-link`} />{/if}
    {/snippet}
    {@render item("matchup", opp ? `Matchup · ${opp}` : "Matchup", matchupBody)}
  {/if}

  {#if dynasty}
    {#snippet dynastyBody()}
      <p data-testid={`${prefix}-dynasty-line`}>{d.dynasty?.words}</p>
      <p class="mt-1 text-ink-3">Long-term market value, separate from this week's projection.</p>
    {/snippet}
    {@render item("dynasty", rank ? `Dynasty · ${rank}` : "Dynasty value", dynastyBody)}
  {/if}

  {#if details.length}
    {#snippet detailsBody()}
      {#each details as t, i (i)}<p class={i ? "mt-1 text-ink-3" : ""} data-testid={i ? undefined : "card-bio"}>{t}</p>{/each}
    {/snippet}
    {@render item("details", "Player details", detailsBody)}
  {/if}
</div>
