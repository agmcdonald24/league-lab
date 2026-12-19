<script lang="ts">
  // ---- WK-A (brief § A.4): the week's news further down — the distinct items only. Repeated reports of one event are
  // shown once (the same event id or the same words), the items already shown with a call (its "Why" disclosure) are
  // left out, and the rest are grouped by player, each player linked to the player card. Game recaps after the
  // developments, league-wide items last. Each item keeps II-4's parts: the decision status, the fact with its source
  // and time, why it matters here, the forecast status, the next step.
  import type { ChangedLine } from "../../lib/api";
  import { ago } from "../../lib/card";
  import { DECISION_CHIP, DECISION_MARK, NEWS_FEED, nextHref, splitLead, splitRecaps } from "../../lib/feed";
  import { withContext, type LinkContext } from "../../lib/md";
  import { newsGroups } from "../../lib/weekView";

  let { lines, skip, ctx }: { lines: ChangedLine[]; skip: Set<string>; ctx: LinkContext } = $props();

  const parts = $derived(splitRecaps(lines));
  const groups = $derived(newsGroups(parts.developments, skip));
  const recaps = $derived(newsGroups(parts.recaps, skip).flatMap((g) => g.lines));
  const SEP = " · ";
  function when(iso: string | null): { ago: string; exact: string } | null {
    if (!iso) return null;
    const t = new Date(iso);
    if (Number.isNaN(t.getTime())) return null;
    const exact = t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    return { ago: ago(iso), exact: `${exact} ET` };
  }
</script>

{#snippet item(l: ChangedLine, named: boolean)}
  {@const w = when(l.at)}
  {@const t = splitLead(l.text, 180)}
  {@const nx = nextHref(l)}
  <li class="space-y-1 text-sm leading-snug" data-testid="changed-line" data-kind={l.kind} data-decision={l.decision_status ?? ""} data-forecast={l.forecast_status ?? ""}>
    {#if l.decision_status && l.decision_words}
      <span class="inline-block rounded-sm px-1.5 py-0.5 text-xs font-bold {DECISION_CHIP[l.decision_status]}" data-testid="changed-decision">{DECISION_MARK[l.decision_status]}{l.decision_words}</span>
    {/if}
    <p>
      {#if named && l.player_name}<span class="font-semibold">{l.player_name}:</span>{/if}
      <span class={l.kind === "status" ? "text-warn" : "text-ink"}>{t.lead}</span>
      <span class="text-ink-3"
        >{#if l.source || l.url}{SEP}{#if l.url}<a class="ll-link" href={l.url} target="_blank" rel="noopener noreferrer">{l.source ?? "source"} ↗</a>{:else}{l.source}{/if}{/if}{#if w}{SEP}<time
            datetime={l.at}
            title={w.exact}>{w.ago}</time
          >{/if}</span
      >
    </p>
    {#if t.rest}
      <details class="text-ink-2" data-testid="changed-more">
        <summary class="inline-flex min-h-8 cursor-pointer items-center gap-1 text-xs font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>More</summary>
        <p class="mt-0.5">{t.rest}</p>
      </details>
    {/if}
    {#if l.why_here || l.forecast_words}
      <p class="text-xs text-ink-3" data-testid="changed-context">
        {#if l.why_here}<span data-testid="changed-why">{l.why_here}</span>{/if}{#if l.why_here && l.forecast_words}{SEP}{/if}{#if l.forecast_words}<span data-testid="changed-forecast">{l.forecast_words}</span>{/if}
      </p>
    {/if}
    {#if nx && l.next_step}
      <a class="inline-flex min-h-8 items-center text-xs font-semibold text-accent" href={withContext(nx, ctx)} data-testid="changed-next">{l.next_step.label} ›</a>
    {/if}
  </li>
{/snippet}

{#if groups.length || recaps.length}<!-- IX-4: no news, no card -->
  <section class="space-y-2 rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)" data-testid="what-changed">
    <h2 class="ll-label" data-testid="news-feed-title">{NEWS_FEED}</h2>
    <ul class="space-y-3">
      {#each groups as g (g.key)}
        <li class="space-y-1" data-testid="news-group" data-player={g.gsis_id ?? ""}>
          {#if g.player}
            <p class="text-sm font-bold">
              {#if g.gsis_id}<a class="ll-link" href={withContext(`/player/${g.gsis_id}`, ctx)} data-testid="news-player">{g.player}</a>{:else}<span data-testid="news-player">{g.player}</span>{/if}
              {#if g.lines.length > 1}<span class="font-normal text-ink-3"> · {g.lines.length} reports</span>{/if}
            </p>
          {:else}
            <p class="ll-label text-ink-3">Around the league</p>
          {/if}
          <ul class="space-y-2 border-l-2 border-line pl-2.5">{#each g.lines as l, i (i)}{@render item(l, !g.player)}{/each}</ul>
        </li>
      {/each}
    </ul>
    {#if recaps.length}
      <h3 class="ll-label pt-1 text-ink-3" data-testid="changed-recaps">Game recaps</h3>
      <ul class="space-y-2.5">{#each recaps as l, i (i)}{@render item(l, true)}{/each}</ul>
    {/if}
  </section>
{/if}
