<script lang="ts">
  // ---- WK-A (brief § A.3 One decision area, § A.4 Details): the single presentation of the week's lineup decision, in
  // place of MW-2's Next move card and the first roster alert that repeated it. Per slot that differs from the
  // submitted lineup: the slot, who is in it in the provider now, the suggested player, and beside the affected player
  // whether it is locked, an injury, a toss-up — a swap and a toss-up told apart. Moves the API grouped into one action
  // depend on each other and are shown together. The count is of slots that change (`recommended.rows[].now_in`), not
  // of alert objects; the lock is the earliest affected kickoff; the projected difference is the API's (`actions[].gain`).
  // With the submitted lineup unknown there is no provider column at all. The exact reasons, the injury sources and
  // freshness, the alternatives and the model's record sit in one disclosure. ISAF never submits a lineup: the words say
  // "suggested", and the link opens the provider.
  import type { MyWeek, WeekAction, ReviewLine } from "../../lib/api";
  import type { ChangeRow, Decision } from "../../lib/weekView";
  import { withContext, type LinkContext } from "../../lib/md";
  import { ACTION_WORD, cardCall, cardSlots, cardStatus, compareHref, whyBlocks } from "../../lib/week";
  import DecisionNews from "../news/DecisionNews.svelte";
  import Headshot from "../Headshot.svelte";
  import Md from "../Md.svelte";

  let {
    dec,
    data,
    ctx,
    checked = "",
    closed = null,
    onreview,
    dim = false,
  }: {
    dec: Decision;
    data: MyWeek;
    ctx: LinkContext;
    checked?: string;
    closed?: string | null; // the week's games are over / a bye / no opponent: no lock, no countdown
    onreview?: () => void;
    dim?: boolean;
  } = $props();

  const pid = (g: string | null) => (g ? withContext(`/player/${g}`, ctx) : null);
  const reviewN = $derived(dec.focus.size); // the lineup's focused view: the changed rows and the close calls
  // the cards (the analysis) behind the shown actions and toss-ups, once each
  const shownActions = $derived<WeekAction[]>([...dec.groups.map((g) => g.action).filter((a): a is WeekAction => !!a), ...dec.loose, ...dec.claims]);
  const cardIx = $derived([...new Set([...shownActions.flatMap((a) => a.cards ?? []), ...(data.review ?? []).flatMap((r) => r.cards ?? [])])].filter((i) => data.cards[i]));
  const tone = $derived(closed ? "set" : dec.state);
  const BORDER: Record<string, string> = { moves: "border-t-warn", tossups: "border-t-line-strong", set: "border-t-good", none: "border-t-line-strong" };
  const empty = $derived(!closed && dec.state === "none" && !dec.notice && !dec.loose.length && !dec.claims.length && !dec.watch.length);
  function reviewHref(r: ReviewLine): string | null {
    return r.compare ? withContext(`/compare?a=${encodeURIComponent(r.compare.a)}&b=${encodeURIComponent(r.compare.b)}`, ctx) : null;
  }
  const initialsOf = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");
  const KIND: Record<string, string> = { change: `⚠︎ ${ACTION_WORD.change}`, close: `≈ ${ACTION_WORD.close}`, move: `+ ${ACTION_WORD.move}` };
</script>

{#snippet person(p: { name: string; gsis_id: string | null }, cls: string, tid: string)}
  {@const href = pid(p.gsis_id)}
  <!-- ISAF Week & Team: the full name (the slot has its own line now, so the name has the row's width) -->
  {#if href}<a class="ll-link {cls}" {href} data-testid={tid}>{p.name}</a>{:else}<span class={cls} data-testid={tid}>{p.name}</span>{/if}
{/snippet}

{#snippet changeRow(r: ChangeRow)}
  <!-- ---- ISAF Week & Team: the full slot on its own line ABOVE the incoming player (the 2.75rem slot track let
       SUPERFLEX run into Willis's name), the face, "For <submitted player>", the projection right-aligned under PROJ. -->
  <li class="border-b border-line py-2.5 last:border-0" data-testid="decision-row" data-kind={r.kind} data-change={r.change} data-slot={r.slot} data-locked={String(r.locked || r.change === "locked")}>
    <p class="ll-label text-ink-2" data-testid="decision-slot"><span class="sr-only">Slot </span>{r.slot}</p>
    <div class="mt-1 flex min-w-0 items-center gap-2.5">
      {#if r.headshot}<Headshot url={r.headshot} team={r.team} size={40} />{:else}<span class="grid h-10 w-10 flex-none place-items-center rounded-md bg-accent-soft text-sm font-extrabold text-accent italic" aria-hidden="true">{initialsOf(r.suggested.name)}</span>{/if}
      <div class="min-w-0 flex-1">
        <p class="text-base leading-tight font-bold break-words text-ink" data-testid="decision-suggested"><span class="sr-only">Suggested: </span>{@render person(r.suggested, "font-bold", "decision-suggested-name")}</p>
        {#if dec.known}
          <p class="text-sm leading-snug break-words text-ink-2" data-testid="decision-submitted">{#if r.change === "reseat"}<span class="sr-only">In {dec.platform} now: </span>{r.changeWords ?? "Changes slot"}{:else if r.submitted}<span class="sr-only">In {dec.platform} now: </span>For {@render person(r.submitted, "text-ink-2", "decision-submitted-name")}{:else}<span class="sr-only">In {dec.platform} now: </span>Fills an open slot{/if}</p>
        {/if}
      </div>
      {#if r.suggested.value !== null}
        <p class="tabnum text-right text-lg leading-none font-extrabold text-ink" data-testid="decision-proj">{r.suggested.value.toFixed(1)}<span class="ll-label mt-0.5 block text-[0.6rem] text-ink-3">Proj.</span></p>
      {/if}
    </div>
    {#if r.kind === "tossup" || r.locked || r.change === "locked" || r.flag || r.alt || r.injury || r.check}
      <p class="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs leading-snug">
        {#if r.kind === "tossup"}<span class="rounded-sm bg-raised px-1.5 py-0.5 font-bold text-ink-2" data-testid="decision-kind">≈ Toss-up{r.margin !== null ? ` · ${r.margin.toFixed(1)} pts apart` : ""}</span>{/if}
        {#if r.change === "locked"}<span class="rounded-sm bg-raised px-1.5 py-0.5 font-bold text-ink-2" data-testid="decision-locked">🔒 {r.changeWords ?? "Locked"}</span>
        {:else if r.locked}<span class="rounded-sm bg-raised px-1.5 py-0.5 font-bold text-ink-2" data-testid="decision-locked">🔒 Locked</span>{/if}
        {#if r.flag}<span class="rounded-sm bg-warn-soft px-1.5 py-0.5 font-semibold text-warn" data-testid="decision-flag">⚠︎ {r.flag}</span>{/if}
        {#if r.alt}
          <span class="text-ink-2" data-testid="decision-alt"
            >≈ Toss-up with {r.alt.name}{#if r.injury && r.injury.name === r.alt.name}{r.injury.status ? ` (${r.injury.status})` : ""}: the healthy player starts{:else if r.alt.margin !== null}, {r.alt.margin.toFixed(1)} pts apart{/if}</span
          >
        {:else if r.injury}
          <span class="text-ink-2" data-testid="decision-alt">In for {r.injury.name}{r.injury.status ? ` (${r.injury.status}, unresolved at this check)` : ""}</span>
        {/if}
        {#if r.check}<span class="text-ink-2" data-testid="decision-check">{r.check}</span>{/if}
        {#if r.compare && r.kind === "tossup"}<a class="ll-link inline-flex min-h-11 items-center px-1 font-semibold" href={withContext(r.compare, ctx)} data-testid="decision-compare">Compare ›</a>{/if}
      </p>
    {/if}
  </li>
{/snippet}

<section
  class="scroll-mt-24 space-y-1.5 rounded-lg border border-t-2 border-line {BORDER[tone]} bg-surface p-inset"
  style="box-shadow:var(--ll-shadow)"
  class:opacity-60={dim}
  id="week-actions"
  data-testid="week-decision"
  data-state={closed ? "closed" : dec.state}
  data-known={String(dec.known)}
  data-swaps={dec.swaps}
  data-tossups={dec.tossups}
>
  {#if !closed && (dec.state === "moves" || dec.state === "tossups") && (dec.lock || (dec.state === "moves" && dec.gain !== null))}
    <div class="flex flex-wrap items-baseline justify-between gap-x-2 text-xs font-bold">
      {#if dec.lock}<span class="ll-label text-warn" data-testid="decision-lock" data-kickoff={dec.lockAt ?? ""}>Locks {dec.lock}</span>{:else}<span></span>{/if}
      {#if dec.state === "moves" && dec.gain !== null}<span class="text-good" data-testid="decision-gain">{dec.gain >= 0 ? "+" : "−"}{Math.abs(dec.gain).toFixed(1)} proj. pts{dec.swaps > 1 ? " total" : ""} vs submitted</span>{/if}
    </div>
  {/if}
  <div class="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-1">
    <h2 class="text-lg leading-tight font-bold wide:text-xl" data-testid="review-title">
      {#if !closed && dec.state === "set"}<span class="text-good" aria-hidden="true">✓ </span>{/if}{closed ? "This week" : dec.title}
    </h2>
  </div>
  {#if closed}
    <p class="text-base leading-snug text-ink-2" data-testid="decision-closed">{closed}</p>
  {:else}
    {#if dec.sub}<p class="text-sm leading-snug text-ink-2" data-testid="decision-sub">{dec.sub}</p>{/if}
    <!-- the API's own line when it has no calls (no proposed lineup yet; nobody on the bench can play): it explains the
         empty area, so "No changes suggested" / "We can't see your submitted lineup" are not shown with it -->
    {#if dec.notice}<p class="rounded-md bg-raised px-3 py-2 text-sm leading-snug text-ink-2" data-testid="decision-notice"><Md text={dec.notice} {ctx} /></p>{/if}
    {#if empty}<p class="text-sm leading-snug text-ink-3" data-testid="decision-empty">No change to suggest from our projections.</p>{/if}

    {#if dec.groups.length}
      <div class="space-y-1" data-testid="decision-groups">
        {#each dec.groups as g (g.id)}
          {@const main = g.rows.filter((r) => r.change !== "reseat")}
          {@const seats = g.rows.filter((r) => r.change === "reseat")}
          <div class={g.linked ? "rounded-md border border-line-strong/60 px-2.5" : ""} data-testid="decision-group" data-linked={String(g.linked)}>
            {#if g.linked}<p class="ll-label pt-2 text-ink-3" data-testid="decision-linked">Linked · make these {main.length} together{seats.length ? `, ${seats.length} starter${seats.length === 1 ? "" : "s"} change slot` : ""}</p>{/if}
            <ul>{#each main as r (r.slot)}{@render changeRow(r)}{/each}</ul>
            {#if seats.length}
              <ul class="border-t border-dashed border-line" data-testid="decision-reseats">{#each seats as r (r.slot)}{@render changeRow(r)}{/each}</ul>
            {/if}
          </div>
        {/each}
      </div>
    {/if}

    <!-- an action with no lineup row to show (an open slot, a call to re-check, an answer without the provider's
         lineup, a waiver claim): the API's own sentence, its slot and its lock; the reason stays in the disclosure -->
    {#each [...dec.loose, ...dec.claims] as a, i (i)}
      <div class="border-t border-line pt-2" data-testid="action-card" data-kind={a.kind} data-submitted={a.submitted === null ? "unknown" : String(a.submitted)}>
        <p class="flex flex-wrap items-center gap-1.5 text-xs">
          <span class="rounded-sm px-1.5 py-0.5 font-bold {a.kind === 'change' ? 'bg-warn-soft text-warn' : a.kind === 'move' ? 'bg-accent-soft text-accent' : 'bg-raised text-ink-2'}" data-testid="action-kind">{KIND[a.kind]}</span>
          {#if a.slot_label}<span class="ll-label text-ink-2" data-testid="action-slot">{a.slot_label}</span>{/if}
          {#if a.lock && !closed}<span class="ml-auto font-semibold text-ink-2" data-testid="action-lock">{a.lock.words}</span>{/if}
        </p>
        <p class="mt-1 text-base leading-snug font-semibold" data-testid="action-text"><Md text={a.action} {ctx} /></p>
        {#if a.submitted_words && (dec.known || a.kind === "move")}
          <p class="mt-0.5 text-sm leading-snug font-semibold {a.submitted ? 'text-good' : 'text-ink-2'}" data-testid="action-submitted">{a.submitted ? "✓ " : "→ "}{a.submitted_words}</p>
        {/if}
        {#if a.href}<a class="ll-link inline-flex min-h-11 items-center text-sm font-semibold" href={withContext(a.href, ctx)} data-testid="action-open">{a.href_label ?? "See it on Moves"} ›</a>{/if}
      </div>
    {/each}
    <!-- ISAF Week & Team: ONE primary action right after the changes (into the lineup review); the provider link beside -->
    {#if reviewN || data.edit_link}
      <div class="flex flex-wrap items-center gap-2 pt-1" data-testid="where-to-change">
        {#if reviewN && onreview}
          <button type="button" class="ll-control {dec.state === 'moves' ? 'primary' : ''} min-h-11 flex-1 justify-between" onclick={onreview} data-testid="decision-review"
            >{dec.state === "moves" ? (dec.swaps === 1 ? "Review the change" : "Review changes") : "Review the calls"} <span aria-hidden="true">→</span></button
          >
        {/if}
        {#if data.edit_link}
          <a class="ll-control min-h-11 {dec.state === 'moves' && !(reviewN && onreview) ? 'primary' : ''}" href={data.edit_link.url} target="_blank" rel="noopener noreferrer" data-testid="edit-link">{data.edit_link.label} ↗</a>
        {/if}
      </div>
    {/if}
    {#if data.set_line && dec.state !== "none"}
      <p class="text-sm leading-snug text-ink-2" data-testid="set-line"><span class="text-good" aria-hidden="true">✓ </span>{data.set_line}</p>
    {/if}
    {#if dec.watch.length}
      <ul class="space-y-1 border-t border-line pt-2" data-testid="decision-watch">
        {#each dec.watch as r, i (i)}
          {@const href = reviewHref(r)}
          <li class="text-sm leading-snug text-ink-2" data-testid="review-line" data-uncertain={String(r.matchup_uncertain)}>
            <span class="mr-1 rounded-sm bg-raised px-1.5 py-0.5 text-xs font-bold text-ink-2" data-testid="review-kind">≈ No clear upgrade</span><span data-testid="review-words"><Md text={r.words} {ctx} /></span>
            {#if href}<a class="ll-link ml-1 inline-flex min-h-11 items-center px-1 align-middle font-semibold" {href} data-testid="review-compare">Compare ›</a>{/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if shownActions.length || cardIx.length || dec.watch.length || checked}
      <details class="border-t border-line" data-testid="decision-why">
        <summary class="inline-flex min-h-11 cursor-pointer items-center gap-1 text-sm font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>{dec.state === "moves" ? "Why these moves?" : "Why? Reasons and sources"}</summary>
        <div class="space-y-3 pb-2 text-sm leading-snug text-ink-2">
          {#each shownActions as a, i (i)}
            <div class="space-y-1.5" data-testid="decision-reason">
              {#if a.reason}<p data-testid="action-reason"><Md text={a.reason} {ctx} /></p>{/if}
              {#if a.caveat?.words}<p class="text-warn" data-testid="decision-caveat">{a.caveat.words}</p>{/if}
              {#if a.sleeper_lean}<p data-testid="sleeper-lean">{a.sleeper_lean}</p>{/if}
              {#if a.news?.length}<DecisionNews lines={a.news} />{/if}
              {#if a.news_more?.length}<DecisionNews lines={a.news_more} testid="decision-news-more" />{/if}
              {#if dec.known && a.submitted_words && dec.groups.some((g) => g.action === a)}<p class="font-semibold {a.submitted ? 'text-good' : 'text-warn'}" data-testid="action-submitted">{a.submitted ? "✓ " : "→ "}{a.submitted_words}</p>{/if}
            </div>
          {/each}
          {#each (data.review ?? []).filter((r) => !dec.watch.includes(r)) as r, i (i)}
            <div class="space-y-1.5" data-testid="decision-reason">
              <p><Md text={r.words} {ctx} /></p>
              {#if r.sleeper_lean}<p data-testid="sleeper-lean">{r.sleeper_lean}</p>{/if}
              {#if r.news?.length}<DecisionNews lines={r.news} />{/if}
              {#if r.news_more?.length}<DecisionNews lines={r.news_more} testid="decision-news-more" />{/if}
            </div>
          {/each}
          {#each cardIx as k (k)}
            {@const c = data.cards[k]}
            {@const cmp = compareHref(c)}
            <div class="space-y-1 border-t border-line pt-2" data-testid="action-call">
              <p class="text-ink"><span class="ll-label mr-1 text-ink-3">{cardSlots(c)}</span><Md text={cardCall(c, cardStatus(c, data.lineup_full))} {ctx} />{#if c.alt_slot_label && c.chain_words} <span class="text-sm text-ink-2" data-testid="card-chain">({c.chain_words})</span>{/if}</p>
              {#if c.why}<p><Md text={c.why} {ctx} /></p>{/if}
              {#each whyBlocks(c) as b, j (j)}<p class="text-ink-3"><Md text={b.text} {ctx} /></p>{/each}
              {#if cmp}<a class="ll-link inline-flex min-h-8 items-center font-semibold" href={withContext(cmp, ctx)}>Compare these players ›</a>{/if}
            </div>
          {/each}
          <p class="border-t border-line pt-2 text-xs text-ink-3" data-testid="decision-fresh">
            {#if checked}<span data-testid="injuries-checked">{checked}.</span>{/if}
            <a class="ll-link ml-1 font-semibold" href={withContext("/about", ctx)} data-testid="decision-record">How our calls have done ›</a>
          </p>
        </div>
      </details>
    {/if}

    {#if data.nothing_submitted}<p class="text-xs leading-snug text-ink-3" data-testid="nothing-submitted">{data.nothing_submitted}</p>{/if}
  {/if}
</section>
