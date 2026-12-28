<script lang="ts">
  import DecisionNews from "../../components/news/DecisionNews.svelte"; // ---- JA-4
  import type { ChangedLine } from "../../lib/api"; // ---- JA-4
  // IB-2 (Wave I-B): one claim, short — the unit Waivers leads with (the three strongest moves) and lists in its views.
  // The free agent (headshot, name, position, team, this week's projection) with the lineup gain as the number, ONE
  // reason (a fact: the role, the bye, the slot), the claim's cost ("Drop Croskey-Merritt: he sits anyway" — the drop is
  // named once); when the drop starts for you this week or next, the warning and the best claim that keeps him
  // (`keep_alternative`) — never one without the other.
  // `compact`: a list row (the views), no card frame. The name opens the research pane (IB-1) when it is in the build.
  import type { WaiverCard } from "../../lib/api";
  import { withContext, type LinkContext } from "../../lib/md";
  import { f1, paneAt, s1 } from "../../lib/decisions";
  import { team as teamColors } from "../../lib/theme";
  import { windowTitle } from "../../lib/waiverWords"; // ---- ISAF C3
  import Card from "../../components/Card.svelte";
  import Headshot from "../../components/Headshot.svelte";
  import PosBadge from "../../components/PosBadge.svelte";
  import TeamBadge from "../../components/TeamBadge.svelte";
  import Face from "../../components/next/Face.svelte"; // ---- UX-1

  let {
    card: c,
    ctx,
    rank = null,
    compact = false,
    focus = false,
    testid = "claim",
    news = null,
    kicker = null,
    kickerKey = null,
    kickerTestid = "claim-kicker",
    week = null,
    last = null,
    lead = false,
  }: {
    card: WaiverCard;
    ctx: LinkContext;
    rank?: number | null;
    compact?: boolean;
    focus?: boolean;
    testid?: string;
    news?: ChangedLine[] | null;
    kicker?: string | null; // the card's kind in the context line ("Helps this week"; default "Claim")
    kickerKey?: string | null; // its key (`data-horizon`), the accent when it helps now
    kickerTestid?: string;
    week?: number | null; // ---- ISAF C3: the decision week and horizon_last_week: the window said as "Next 4 NFL weeks (15–18)"
    last?: number | null;
    lead?: boolean; // ---- UX-1: the one claim the redesign's Waivers opens with: who to add, who to drop, what it is worth
  } = $props();
  // ---- ISAF C3: the claims' window is a run of NFL weeks (none after the league's final) — say so where the label is it
  const win = (gl: string) => (week != null && last != null && last > week && gl === `weeks ${week}–${last}` ? windowTitle(week, last) : null);
  const total = (gl: string) => win(gl) ?? `${gl} in total`;

  const m = $derived(c.move);
  // the number: the bye week's gain in Bye coverage, else the horizon's; this week's beside it when it differs
  // ---- IE-1 (the casual-user review: "make waiver horizons visually unambiguous"): with the API's `lead` the number is
  // THIS week's starter gain (label "this week"); the window's total is the second line, said to be cumulative
  const thisWeekFirst = $derived(!!c.lead && c.week_gain == null && (c.this_week ?? 0) >= 0.05);
  const big = $derived(thisWeekFirst ? c.this_week : (c.week_gain ?? c.gain ?? m.horizon_gain));
  const bigLabel = $derived(thisWeekFirst ? "this week" : (c.week_gain_label ?? (c.lead && c.total_words ? total(c.gain_label) : (win(c.gain_label) ?? c.gain_label))));
  // the redesign's second tile: the window's total under a this-week lead, else this week beside a window's gain
  const second = $derived.by<{ label: string; value: number | null } | null>(() => {
    if (thisWeekFirst) {
      const v = c.gain ?? m.horizon_gain;
      return v != null ? { label: total(c.gain_label), value: v } : null;
    }
    if (c.this_week != null && c.this_week >= 0.05 && Math.abs(c.this_week - (big ?? 0)) >= 0.05) return { label: "this week", value: c.this_week };
    return null;
  });
  // ---- end IE-1
  const href = (g: string | null | undefined) => (g ? withContext(`/player/${g}`, ctx) : null);
  // ---- ISAF C2: one precision — the gain is the tiles' (or the row's) number, never "about 2" beside "+1.7"; the line
  // says only who he starts over (the move's own fields)
  const startsOver = $derived(
    m.displaced?.player_name ? `Starts over ${m.displaced.player_name}` : m.fills_empty_slot ? `Starts in an empty ${m.add_slot ?? "slot"}` : null,
  );
  // ---- UX-1: beside the drop's own name the cost starts at its fact ("Drop Vaki: he sits anyway." → "He sits anyway.")
  const costWords = $derived.by(() => {
    const own = `Drop ${m.drop?.player_name}: `;
    const w = m.drop && c.cost?.startsWith(own) ? c.cost.slice(own.length) : (c.cost ?? "");
    return w.charAt(0).toUpperCase() + w.slice(1);
  });
  const lowerFirst = (t: string | null | undefined) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : "");
  const paneOpts = $derived({ from: "waiver" as const, context: { add: m.add.sleeper_id, drop: m.drop?.sleeper_id ?? null, name: m.add.player_name } });
</script>

{#snippet head()}
  <div class="flex gap-3 {compact ? 'items-center' : 'items-start'}"><!-- II-6: a card's headshot sits beside the name, not mid-block -->
    {#if rank !== null && compact}<span class="tabnum w-4 shrink-0 text-sm font-bold text-ink-3">{rank}</span>{/if}
    <Headshot url={m.add.headshot_url} name={m.add.player_name ?? ""} team={m.add.team} size={compact ? 40 : 48} />
    <!-- ---- II-6 (Wave I-J): the name wins: it wraps, never cut; a list row (`compact`) keeps the gain on the right (the
         list scans down that column). The redesign (PDF p. 4): a card puts the gains in two tiles under the name. -->
    <div class="min-w-0 flex-1">
      <div class={compact ? "flex items-center gap-3" : ""}>
        <div class="min-w-0 flex-1">
          {#if href(m.add.gsis_id)}
            <a class="ll-name block leading-tight font-bold break-words {compact ? 'text-base wide:text-lg' : 'text-xl wide:text-2xl'}" href={href(m.add.gsis_id)} {@attach paneAt(m.add.gsis_id, paneOpts)} data-testid="claim-add">{m.add.player_name}</a>
          {:else}
            <span class="block leading-tight font-bold break-words {compact ? 'text-base wide:text-lg' : 'text-xl wide:text-2xl'}" data-testid="claim-add">{m.add.player_name}</span>
          {/if}
          <div class="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-sm text-ink-3" data-testid="claim-meta">
            <PosBadge pos={m.add.position} />
            {#if m.add.position !== "DEF"}<TeamBadge team={m.add.team} />{/if}
            <span class="min-w-0 truncate">{m.add.projection != null ? `projects ${f1(m.add.projection)}` : "no projection yet"}</span>
          </div>
        </div>
        {#if compact}
          <div class="shrink-0 text-right" data-testid="claim-gain-box">
            <div class="tabnum text-2xl leading-none font-extrabold {big != null && big >= 0.05 ? 'text-good' : 'text-ink'}" data-testid="claim-gain">{s1(big)}</div>
            <div class="ll-label mt-1">{bigLabel}</div>
          </div>
        {/if}
      </div>
    </div>
    <!-- ---- end II-6 -->
  </div>
{/snippet}

{#snippet tail()}
  {#if c.lead}
    <!-- ---- IE-1: this week's starter gain first, the window's total second and cumulative; an alternative says so.
         ISAF C2: the numbers are the tiles' (card) or the row's (list) — the line names who he starts over, once -->
    {#if compact && (startsOver || c.alternative_to)}
      <p class="mt-2 text-base leading-snug font-semibold text-ink" data-testid="claim-lead">
        {#if c.alternative_to}<span class="font-normal text-ink-2" data-testid="claim-alternative">Instead of {c.alternative_to}{startsOver ? ": " : ""}</span>{/if}{startsOver ?? ""}{startsOver ? "." : ""}
      </p>
    {:else if !compact && c.alternative_to}
      <p class="mt-2 text-base leading-snug font-semibold text-ink" data-testid="claim-lead"><span class="font-normal text-ink-2" data-testid="claim-alternative">Instead of {c.alternative_to}:</span> claim one of the two.</p>
    {/if}
  {/if}
  <p class="mt-2 text-base leading-snug text-ink" data-testid="claim-reason">{c.reason}</p>
  {#if c.guide}<p class="mt-1 text-sm leading-snug text-ink-2" data-testid="claim-guide">{c.guide}</p>{/if}<!-- IX-5 -->
  {#if compact}<p class="mt-1 text-sm leading-snug text-ink-3" data-testid="claim-cost">
    {c.cost}{#if compact && !c.lead && c.this_week != null && c.this_week >= 0.05 && Math.abs(c.this_week - (big ?? 0)) >= 0.05}<span class="ml-1">{`· this week ${s1(c.this_week)}`}</span>{/if}
  </p>{:else if !m.drop && !m.open_roster_spots && c.cost}<p class="mt-1 text-sm leading-snug text-ink-3" data-testid="claim-cost">{c.cost}</p>{/if}
  <!-- ---- JA-4: the news about the player claimed (the feed's line, asked after the claims show; nothing reads it) -->
  {#if news?.length}<div class="mt-2" data-testid="claim-news"><DecisionNews lines={news} names={false} /></div>{/if}
  {#if m.drop_starts}
    <div class="mt-2 rounded-md bg-warn-soft px-3 py-2 text-sm leading-snug text-ink" data-testid="keep-alt">
      <strong>{m.drop_starts.text}.</strong>
      {m.keep_alternative?.line ?? ""}
    </div>
  {/if}
{/snippet}

{#if lead}
  <!-- ---- UX-1: the lead claim (flag only) -->
  <section class="nx-panel" data-testid={testid} data-add={m.add.sleeper_id}>
    <p class="nx-cap border-b border-line px-4 py-2.5" data-testid={kickerTestid} data-horizon={kickerKey}>{kicker ?? (focus ? "The claim you asked about" : "Best claim")}</p>
    <div class="grid sm:grid-cols-2 sm:divide-x sm:divide-line">
      <div class="flex items-center gap-3 p-4">
        <Face url={m.add.headshot_url} name={m.add.player_name ?? ""} size={64} tone="lime" eager />
        <div class="min-w-0">
          <p class="nx-cap">Add</p>
          {#if href(m.add.gsis_id)}<a class="nx-num block py-1 text-[28px] break-words hover:text-accent" href={href(m.add.gsis_id)} {@attach paneAt(m.add.gsis_id, paneOpts)} data-testid="claim-add">{m.add.player_name}</a>
          {:else}<span class="nx-num block py-1 text-[28px] break-words" data-testid="claim-add">{m.add.player_name}</span>{/if}
          <p class="text-[13px] text-ink-3" data-testid="claim-meta">{[m.add.position, m.add.position === "DEF" ? null : m.add.team, m.add.projection != null ? `projects ${f1(m.add.projection)}` : "no projection yet"].filter(Boolean).join(" · ")}</p>
        </div>
      </div>
      <div class="flex items-center gap-3 border-t border-line p-4 sm:border-t-0">
        {#if m.drop}
          <Face url={m.drop.headshot_url} name={m.drop.player_name ?? ""} size={64} />
          <div class="min-w-0">
            <p class="nx-cap">Drop</p>
            {#if href(m.drop.gsis_id)}<a class="nx-num block py-1 text-[28px] break-words hover:text-accent" href={href(m.drop.gsis_id)} {@attach paneAt(m.drop.gsis_id, { from: "waiver", context: { name: m.drop.player_name } })} data-testid="claim-drop">{m.drop.player_name}</a>
            {:else}<span class="nx-num block py-1 text-[28px] break-words" data-testid="claim-drop">{m.drop.player_name}</span>{/if}
            {#if costWords}<p class="text-[13px] leading-snug text-ink-3" data-testid="claim-cost">{costWords}</p>{/if}
          </div>
        {:else}
          <div>
            <p class="nx-cap">Drop</p>
            <p class="nx-num py-1 text-[28px]" data-testid="claim-drop">{m.open_roster_spots ? "Nobody" : "Not named"}</p>
            {#if costWords}<p class="text-[13px] leading-snug text-ink-3" data-testid="claim-cost">{costWords}</p>{/if}
          </div>
        {/if}
      </div>
    </div>
    <div class="flex flex-wrap items-end gap-x-8 gap-y-3 border-t border-line px-4 py-3.5" data-testid="claim-gain-box">
      <p><span class="nx-num text-[34px]" data-testid="claim-gain">{s1(big)}</span> <span class="text-[13px] text-ink-3">starter points, {lowerFirst(bigLabel)}</span></p>
      {#if second}<p><span class="nx-num text-[22px]" data-testid="claim-gain-2">{s1(second.value)}</span> <span class="text-[13px] text-ink-3">{lowerFirst(second.label)}</span></p>{/if}
      {#if startsOver}<p class="text-[13px] text-ink-2" data-testid="claim-displaced">{startsOver}</p>{/if}
    </div>
    <div class="border-t border-line px-4 pt-1.5 pb-4">{@render tail()}</div>
  </section>
{:else if compact}
  <div class="px-3 py-3" data-testid={testid} data-add={m.add.sleeper_id}>{@render head()}{@render tail()}</div>
{:else}
  <!-- the redesign's claim card: the rank as the context line, the player, two gain tiles, who he starts over and the
       drop (both named before a claim: p. 4's note), a rule, then the sentence and its reasons -->
  <Card accent={teamColors(m.add.team).accent} tone={focus ? "accent" : "plain"} testid={testid}>
    <p class="ll-context mb-1 flex flex-wrap items-center gap-x-2" data-testid="claim-eyebrow">
      {#if rank !== null}<span class="tabnum">{String(rank).padStart(2, "0")}</span><span class="text-ink-3" aria-hidden="true">/</span>{/if}
      {#if kicker}
        <span class={kickerKey === "now" && !c.guide ? "" : "text-ink-3"} data-testid={kickerTestid} data-horizon={kickerKey}>{kicker}</span>
      {:else}
        <span>{focus ? "The claim you asked about" : "Claim"}</span>
      {/if}
    </p>
    {@render head()}
    <div class="mt-2.5 grid grid-cols-2 gap-2" data-testid="claim-gain-box">
      <div class="min-w-0 rounded-md bg-raised px-3 py-2">
        <div class="ll-label leading-tight">{bigLabel}</div>
        <div class="mt-0.5 flex flex-wrap items-baseline gap-x-2">
          <span class="tabnum text-xl leading-none font-extrabold wide:text-2xl {big != null && big >= 0.05 ? 'text-good' : 'text-ink'}" data-testid="claim-gain">{s1(big)}</span>
          <span class="text-[11px] whitespace-nowrap text-ink-3">starter pts</span>
        </div>
      </div>
      {#if second}
        <div class="min-w-0 rounded-md bg-raised px-3 py-2">
          <div class="ll-label leading-tight">{second.label}</div>
          <div class="mt-0.5 flex flex-wrap items-baseline gap-x-2">
            <span class="tabnum text-xl leading-none font-extrabold text-ink wide:text-2xl" data-testid="claim-gain-2">{s1(second.value)}</span>
            <span class="text-[11px] whitespace-nowrap text-ink-3">starter pts</span>
          </div>
        </div>
      {/if}
    </div>
    {#if m.displaced?.player_name || m.fills_empty_slot || m.drop || m.open_roster_spots}
      <dl class="mt-2 space-y-1 text-base leading-snug">
        {#if m.displaced?.player_name}
          <div class="flex items-baseline justify-between gap-3">
            <dt class="shrink-0 text-ink-2">Starts over</dt>
            <dd class="min-w-0 text-right font-semibold text-ink" data-testid="claim-displaced">
              {m.displaced.player_name}{#if m.displaced.projection != null && m.add.projection != null}<span class="font-normal text-ink-3">&nbsp;· {f1(m.displaced.projection)} to {f1(m.add.projection)}</span>{/if}
            </dd>
          </div>
        {:else if m.fills_empty_slot}
          <div class="flex items-baseline justify-between gap-3">
            <dt class="shrink-0 text-ink-2">Starts in</dt>
            <dd class="min-w-0 text-right font-semibold text-ink" data-testid="claim-displaced">an empty {m.add_slot ?? "slot"}</dd>
          </div>
        {/if}
        {#if m.drop}
          <!-- ---- ISAF C2: one add / drop block — the drop's why sits under the drop (its own full-width dd) -->
          <div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <dt class="shrink-0 text-ink-2">Suggested drop</dt>
            <dd class="min-w-0 text-right font-semibold text-ink" data-testid="claim-drop">{m.drop.player_name}</dd>
            {#if c.cost}<dd class="basis-full text-sm leading-snug text-ink-3" data-testid="claim-cost">{c.cost}</dd>{/if}
          </div>
        {:else if m.open_roster_spots}
          <div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <dt class="shrink-0 text-ink-2">Suggested drop</dt>
            <dd class="min-w-0 text-right text-ink-2" data-testid="claim-drop">none: an open roster spot</dd>
            {#if c.cost}<dd class="basis-full text-sm leading-snug text-ink-3" data-testid="claim-cost">{c.cost}</dd>{/if}
          </div>
        {/if}
      </dl>
    {/if}
    <div class="mt-2 border-t border-line">{@render tail()}</div>
  </Card>
{/if}
