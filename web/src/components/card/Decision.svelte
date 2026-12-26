<script lang="ts">
  // ISAF player profiles, revision 2 (the build brief § 1 rows 3–4, § 2): the roster decision and its forecast, shared by
  // the drawer and the full page. Where he is in the submitted lineup ("Sleeper · Bench") sits apart from what ISAF
  // would do ("Start Washington at WR2"), so the current and the suggested slot are never confused; one reason; the
  // three numbers (projected · middle 50 % · season points per game); ONE primary action. Locked: no swap action, the
  // pregame projection labelled as such, the latest sourced game update. No `decision` from the API (an older deploy,
  // no week): the roster words in a neutral box with no action, never "Starts for you". No league (a reference scoring):
  // a neutral role summary under the reference scoring's name, no ownership.
  import type { PlayerCard } from "../../lib/api";
  import { newsLine, projLabel, pts1 } from "../../lib/card";
  import { plain } from "../../lib/md";
  import { forecastOf, neutralRosterWords, rangeHelp, rangeWords } from "../../lib/player-top";
  import { isRef, refScoringLabel } from "../../lib/refleague";
  import { navigate } from "../../lib/router.svelte";

  let {
    d,
    league,
    team = null,
    onreview,
    testid = "card-decision",
  }: { d: PlayerCard; league: string | null; team?: number | null; onreview?: () => void; testid?: string } = $props();

  const dec = $derived(d.decision ?? null);
  const ref = $derived(isRef(league));
  const locked = $derived(dec ? dec.state === "locked" || dec.call?.kind === "locked" : !!d.locked);
  const f = $derived(forecastOf(d));
  const pregame = $derived(locked || !!f.pregame);
  const range = $derived(rangeWords(f));
  const week = $derived(d.game?.week ?? d.week ?? null);
  let rangeOpen = $state(false);

  const cap = $derived(ref ? `${refScoringLabel(league)} · reference` : locked ? "Game status" : dec?.call ? "ISAF pick" : "ISAF");
  const sleeper = $derived.by(() => {
    if (ref) return null;
    if (dec?.sleeper?.words) return dec.sleeper.words;
    if (dec) return null;
    return d.roster_line && ["starter", "bench"].includes(d.roster_line.kind) ? "Lineup unavailable" : null;
  });
  const roleSummary = $derived.by(() => {
    const t = (d.sections.role?.blocks ?? []).find((b) => b.text)?.text;
    return t ? plain(t) : null;
  });
  const headline = $derived(
    dec?.call?.headline ?? (ref && d.position !== "DEF" ? `${d.player_name.split(" ").slice(-1)[0]}'s role${week ? ` · Week ${week}` : ""}` : week ? `Week ${week} outlook` : "This week"),
  );
  const reason = $derived(dec?.call ? dec.call.reason : ref ? (d.evidence?.takeaway ?? roleSummary) : neutralRosterWords(d.roster_line?.words));

  // the ONE primary action: My Week's review, or a comparison; none once his game has started or without a decision
  const compareHref = $derived.by(() => {
    const c = dec?.comparison;
    if (!c?.other.gsis_id || !league) return null;
    return `/compare?a=${encodeURIComponent(d.gsis_id)}&b=${encodeURIComponent(c.other.gsis_id)}&league=${encodeURIComponent(league)}${team ? `&team=${team}` : ""}`;
  });
  const action = $derived.by(() => {
    const a = dec?.action;
    if (locked || ref || !a?.label) return null;
    if (a.href) return { label: a.label, href: a.href };
    if (a.kind === "compare" && compareHref) return { label: a.label, href: compareHref };
    if (a.kind === "review_changes" && onreview) return { label: a.label, href: null };
    return null;
  });
  const update = $derived(locked ? newsLine(d) : null);
</script>

<section
  class="rounded-lg border border-accent/40 bg-surface p-3.5"
  style="background:linear-gradient(160deg, color-mix(in oklab, var(--ll-accent) 9%, var(--ll-surface)) 0%, var(--ll-surface) 70%)"
  aria-labelledby={`${testid}-h`}
  data-testid={testid}
  data-kind={dec?.call?.kind ?? (ref ? "reference" : "fallback")}
>
  <div class="flex items-baseline justify-between gap-3">
    <span class="ll-label {dec?.call && !locked ? 'text-accent!' : ''}" data-testid={`${testid}-cap`}>{cap}</span>
    {#if sleeper}<span class="text-right text-sm text-ink-2" data-testid="card-sleeper">{sleeper}</span>{/if}
  </div>
  <h3 id={`${testid}-h`} class="mt-1 text-xl leading-tight font-bold tracking-tight text-ink" data-testid="card-call">{headline}</h3>
  {#if reason}<p class="mt-1 text-sm leading-snug text-ink-2" data-testid="card-reason">{reason}</p>{/if}

  <div class="mt-3 grid {pregame ? 'grid-cols-2' : 'grid-cols-3'} items-end gap-2 border-t border-line pt-3" data-testid="card-forecast">
    <p class="flex flex-col">
      <span
        class="text-[1.625rem] leading-none font-extrabold tracking-tight text-ink"
        title={f.proj === null ? "No projection for him this week: unknown, not 0" : "A forecast, not a guarantee"}
        data-testid="card-number">{f.proj === null ? "—" : pts1(f.proj)}</span
      >
      <span class="mt-1 text-xs text-ink-3">{f.proj === null ? projLabel(week, null) : pregame ? "Pregame proj." : "Proj. points"}</span>
    </p>
    {#if !pregame}
      {#if range}
        <button
          type="button"
          class="-mx-1.5 -my-1 flex min-h-11 flex-col items-start rounded-md px-1.5 py-1 text-left hover:bg-raised"
          aria-expanded={rangeOpen}
          aria-controls={`${testid}-range-help`}
          onclick={() => (rangeOpen = !rangeOpen)}
          data-testid="card-range"
          ><span class="text-[1.625rem] leading-none font-extrabold tracking-tight text-ink">{range}</span><span class="mt-1 text-xs text-ink-3"
            >Middle 50% <span aria-hidden="true">ⓘ</span></span
          ></button
        >
      {:else}
        <p class="flex flex-col"><span class="text-[1.625rem] leading-none font-extrabold text-ink-3" title="No range for him this week: unknown, not 0">—</span><span class="mt-1 text-xs text-ink-3">Middle 50%</span></p>
      {/if}
    {/if}
    <p class="flex flex-col">
      <span class="text-[1.625rem] leading-none font-extrabold tracking-tight text-ink" data-testid="card-season">{f.season_ppg === null ? "—" : pts1(f.season_ppg)}</span>
      <span class="mt-1 text-xs text-ink-3">Season PPG</span>
    </p>
  </div>
  {#if rangeOpen && range}<p id={`${testid}-range-help`} class="mt-2 text-sm leading-snug text-ink-2" data-testid="card-range-help">{rangeHelp(f)}</p>{/if}

  {#if update}
    <div class="mt-3 border-t border-line pt-3 text-sm leading-snug" data-testid="card-update">
      <p class="ll-label">Latest game update</p>
      <p class="mt-1 text-ink">
        <a class="ll-link" href={update.url} target="_blank" rel="noopener noreferrer" title={update.full}>{update.headline}<span class="sr-only"> (opens in a new tab)</span></a>
      </p>
      <p class="text-ink-3">{update.source}{update.ago ? ` · ${update.ago}` : ""}</p>
    </div>
  {/if}

  {#if action}
    {#if action.href}
      <a
        href={action.href}
        class="mt-3 flex min-h-11 w-full items-center justify-center rounded-md bg-accent px-3.5 text-sm font-semibold text-on-accent"
        onclick={(e) => {
          e.preventDefault();
          navigate(action.href!);
        }}
        data-testid="card-action">{action.label}</a
      >
    {:else}
      <button
        type="button"
        class="mt-3 flex min-h-11 w-full items-center justify-center rounded-md bg-accent px-3.5 text-sm font-semibold text-on-accent"
        onclick={() => onreview?.()}
        data-testid="card-action">{action.label}</button
      >
    {/if}
  {/if}
</section>
