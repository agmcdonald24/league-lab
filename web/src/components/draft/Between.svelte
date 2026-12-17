<script lang="ts">
  // "Between my picks" (GET /api/draft-intel's `between`; league_lab.manager_scout.between_view): the selections
  // between two of my picks in the league's next open draft, in order, a manager who picks twice listed twice. Each
  // row: the owner (trades resolved), the roster's need by position, and his past picks at comparable cost with the
  // sample. Then which positions face the most competition before my next turn — as counts of managers and prior
  // drafts, never a probability. A confirmed order is the draft object's; an unsettled one lists nothing until the
  // reader chooses a scenario, and then every selection is marked simulated. No slot is ever chosen for him.
  import type { DraftBetween, DraftOrderPick, DraftPosition } from "../../lib/api";
  import { positionColor } from "../../lib/theme";

  let {
    b,
    gap,
    busy = false,
    ongap,
    onscenario,
  }: {
    b: DraftBetween;
    gap: number | null; // the gap picked (an index into b.gaps); null: the default
    busy?: boolean; // a scenario is loading
    ongap: (i: number) => void;
    onscenario: (s: { order?: "last"; slot?: number } | null) => void;
  } = $props();

  const POS: DraftPosition[] = ["QB", "RB", "WR", "TE"];
  const color = (p: string) => positionColor(p);
  const at = $derived(gap !== null && gap >= 0 && gap < b.gaps.length ? gap : (b.default_gap ?? 0));
  const g = $derived(b.gaps[at] ?? null);
  const last = $derived(b.scenarios.find((s) => s.key === "last"));
  const slots = $derived(b.scenarios.find((s) => s.key === "slot"));
  const WHY: Record<string, string> = {
    no_prior_draft: "no earlier draft to repeat",
    no_prior_order: "the last draft carries no order",
    rosters_changed: "the teams are not the same as in the last draft",
    traded_picks: "a traded pick cannot be placed from one slot alone",
    no_rounds: "the draft's rounds are not known",
  };
  const ORDER_WORD = { confirmed: "Confirmed order", simulated: "Simulated: a scenario", unsettled: "Order unsettled" } as const;
  const poss = (n: string | null) => (n ? (n.endsWith("s") ? `${n}'` : `${n}'s`) : "another team's");
  const ownerWords = (p: DraftOrderPick) => (p.owner ? `${p.owner.team_name} (${p.owner.display_name})` : `Slot ${p.slot}: manager not set`);
</script>

<div class="space-y-4" data-testid="between" data-order={b.order} aria-busy={busy}>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
    <span
      class="inline-flex rounded-sm px-1.5 text-[11px] leading-[18px] font-bold tracking-wide text-ink uppercase {b.order === 'confirmed' ? 'bg-accent-soft' : 'bg-sunken'}"
      data-testid="between-order">{ORDER_WORD[b.order]}</span
    >
    <span class="text-sm text-ink-2" data-testid="between-draft">{b.draft.words}.</span>
  </div>
  <p class="text-base leading-snug text-ink-2" data-testid="between-words">{b.words}</p>

  {#if !b.available}
    <p class="text-sm text-ink-3">Choose your team in the bar above.</p>
  {:else}
    <!-- the scenario: only ever chosen by the reader, always labelled -->
    {#if b.scenario || b.order === "unsettled"}
      <div class="rounded-md border border-dashed border-line-strong p-3" data-testid="between-scenario">
        <h3 class="ll-label">Scenario {b.scenario ? "(on)" : "(none chosen)"}</h3>
        <p class="mt-1 text-sm text-ink-2">
          {b.scenario ? b.scenario.words : "A scenario is a what-if you choose. It is never the real order, and every selection it places is marked simulated."}
        </p>
        <div class="mt-2 flex flex-wrap items-center gap-2">
          {#if last}
            <button
              type="button"
              class="inline-flex min-h-9 items-center rounded-md border px-3 text-sm font-semibold {b.scenario?.kind === 'last' ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong bg-page text-ink-2 hover:border-accent'} disabled:opacity-50"
              disabled={!last.available}
              aria-pressed={b.scenario?.kind === "last"}
              onclick={() => onscenario({ order: "last" })}
              data-testid="scenario-last">{last.label}</button
            >
          {/if}
          {#if slots}
            <label class="inline-flex items-center gap-2 text-sm text-ink-2">
              <span>Hypothetical slot for me</span>
              <select
                class="min-h-9 rounded-md border border-line-strong bg-page px-2 text-sm text-ink disabled:opacity-50"
                disabled={!slots.available}
                value={b.scenario?.kind === "slot" ? String(b.scenario.slot) : ""}
                onchange={(e) => {
                  const v = e.currentTarget.value;
                  onscenario(v ? { slot: Number(v) } : null);
                }}
                data-testid="scenario-slot"
              >
                <option value="">none chosen</option>
                {#each slots.slots ?? [] as s (s)}<option value={String(s)}>slot {s}</option>{/each}
              </select>
            </label>
          {/if}
          {#if b.scenario}
            <button type="button" class="inline-flex min-h-9 items-center rounded-md border border-line-strong bg-page px-3 text-sm font-semibold text-ink-2 hover:border-accent" onclick={() => onscenario(null)} data-testid="scenario-clear"
              >Clear the scenario</button
            >
          {/if}
        </div>
        {#if (last && !last.available) || (slots && !slots.available)}
          <p class="mt-2 text-xs text-ink-3" data-testid="scenario-why">
            {[last && !last.available ? `"${last.label}" is not offered: ${WHY[last.reason ?? ""] ?? "not available"}` : "", slots && !slots.available ? `a slot of my own is not offered: ${WHY[slots.reason ?? ""] ?? "not available"}` : ""]
              .filter(Boolean)
              .join("; ")}.
          </p>
        {/if}
      </div>
    {/if}

    {#if b.order === "unsettled" && b.holdings.length && b.league_type !== "redraft"}
      <!-- no order yet, but who holds which pick is known -->
      <div data-testid="between-holdings">
        <h3 class="ll-label">Who holds the {b.draft.season} picks, by round (no order yet)</h3>
        <ul class="mt-1.5 divide-y divide-line border-y border-line text-sm">
          {#each b.holdings as h (h.round)}
            <li class="flex flex-wrap gap-x-3 gap-y-0.5 py-1.5" data-testid="holding-round">
              <span class="tabnum w-16 shrink-0 font-semibold text-ink">Round {h.round}</span>
              {#each h.owners as o (o.roster_id)}
                <span class={o.you ? "font-semibold text-accent" : "text-ink-2"}
                  >{o.team_name}{o.picks > 1 ? ` ×${o.picks}` : ""}{o.from.length ? ` (with ${o.from.map((x) => poss(x)).join(", ")})` : ""}</span
                >
              {/each}
            </li>
          {/each}
        </ul>
        <p class="mt-1 text-xs text-ink-3">A team missing from a round traded its pick away. Trades are read from Sleeper's traded picks.</p>
      </div>
    {/if}

    {#if b.gaps.length}
      <!-- which two of my picks -->
      <div>
        <h3 class="ll-label">Between which two of my picks</h3>
        <div class="mt-1.5 flex gap-2 overflow-x-auto pb-1 [scrollbar-width:thin]" role="group" aria-label="My picks" data-testid="between-gaps">
          {#each b.gaps as x, i (x.from_pick.pick_no)}
            <button
              type="button"
              class="inline-flex min-h-9 shrink-0 items-center gap-1 rounded-md border px-3 text-sm font-semibold tabular-nums {i === at ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong bg-page text-ink-2 hover:border-accent'}"
              aria-pressed={i === at}
              onclick={() => ongap(i)}
              data-testid="gap-pick">{x.from_pick.label} → {x.to_pick.label}<span class="font-normal text-ink-3">· {x.n}</span></button
            >
          {/each}
        </div>
      </div>
    {/if}

    {#if g}
      <div data-testid="between-gap">
        <p class="text-sm font-semibold text-ink" data-testid="gap-words">{g.words}</p>
        {#if g.picks.length}
          <ol class="mt-2 divide-y divide-line border-y border-line" data-testid="gap-picks">
            {#each g.picks as p (p.pick_no)}
              <li class="py-2 text-sm" data-testid="gap-row" data-status={p.status} data-traded={p.traded || undefined}>
                <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                  <span class="tabnum w-10 shrink-0 font-bold text-ink">{p.label}</span>
                  <span class="font-semibold {p.owner ? 'text-ink' : 'text-ink-3'}" data-testid="gap-owner">{ownerWords(p)}</span>
                  <span class="inline-flex rounded-sm px-1 text-[10px] leading-4 font-bold tracking-wide uppercase {p.status === 'confirmed' ? 'bg-accent-soft text-ink' : 'bg-sunken text-ink-2'}" data-testid="gap-status"
                    >{p.status}</span
                  >
                  {#if p.traded}<span class="text-xs text-ink-2" data-testid="gap-traded">{poss(p.original_team)} pick, traded</span>{/if}
                  {#if p.made && p.player_name}<span class="text-xs text-ink-2">took {p.player_name} ({p.position})</span>{/if}
                </div>
                {#if p.owner}
                  <div class="mt-1 grid gap-x-4 gap-y-1 pl-12 sm:grid-cols-2">
                    <p class="text-ink-2" data-testid="gap-need">
                      <span class="text-ink-3">Need:</span>
                      {#if p.need?.status === "known" && p.need.positions}
                        {p.need.words}
                        <span class="block text-xs text-ink-3 tabular-nums">{POS.map((q) => `${q} ${p.need?.positions?.[q]?.have ?? "?"}/${p.need?.positions?.[q]?.starters ?? "?"}`).join(" · ")} (have / own starting slots)</span>
                      {:else}
                        <span class="text-ink-3">unknown ({b.league_type === "redraft" ? "no roster before a redraft draft" : "roster not read"})</span>
                      {/if}
                    </p>
                    <div class="text-ink-2" data-testid="gap-history">
                      <span class="text-ink-3">At this cost before:</span>
                      {p.history?.words ?? "no history"}
                      {#if p.history?.picks}
                        <span class="flex flex-wrap gap-x-3 text-xs tabular-nums">
                          {#each POS as q (q)}
                            {#if p.history.positions[q]}<span class="inline-flex items-center gap-1"><span class="inline-block h-2 w-2 rounded-sm" style="background:{color(q)}"></span>{p.history.positions[q]} {q}</span>{/if}
                          {/each}
                          {#if p.history.positions.other}<span>{p.history.positions.other} K / DEF</span>{/if}
                        </span>
                        <details class="mt-0.5 text-xs">
                          <summary class="cursor-pointer text-accent">The {p.history.picks} pick{p.history.picks === 1 ? "" : "s"}</summary>
                          <ul class="mt-1 space-y-0.5 text-ink-2">
                            {#each p.history.rows as r (`${r.season}-${r.pick_no}`)}
                              <li class="tabular-nums">{r.season} R{r.round}, pick {r.pick_no}: {r.player_name} ({r.position === "other" ? "K / DEF" : r.position})</li>
                            {/each}
                          </ul>
                        </details>
                      {/if}
                    </div>
                  </div>
                {:else}
                  <p class="mt-1 pl-12 text-xs text-ink-3">Nobody is set in this slot, so there is no roster or history to read for it.</p>
                {/if}
              </li>
            {/each}
          </ol>
        {/if}

        {#if g.competition.length}
          <h3 class="ll-label mt-4">Positions facing the most competition before {g.to_pick.label}</h3>
          <ul class="mt-1.5 space-y-2" data-testid="competition">
            {#each g.competition as c (c.position)}
              <li class="grid grid-cols-[2.5rem_minmax(0,1fr)] items-center gap-x-2 text-sm" data-testid="competition-row" data-position={c.position}>
                <span class="inline-flex items-center gap-1 font-bold text-ink"><span class="inline-block h-2.5 w-2.5 rounded-sm" style="background:{color(c.position)}"></span>{c.position}</span>
                <span class="block h-2.5 overflow-hidden rounded-sm bg-sunken" aria-hidden="true"
                  ><span class="block h-full rounded-sm" style="width:{c.of_managers ? Math.round((c.managers / c.of_managers) * 100) : 0}%;background:{color(c.position)}"></span></span
                >
                <span></span>
                <span class="text-ink-2">{c.words}</span>
              </li>
            {/each}
          </ul>
          <p class="mt-2 text-xs text-ink-3" data-testid="competition-basis">
            {g.competition_basis === "all_other_managers" ? "Nobody is placed in the slots between, so this counts every other manager in the league. " : ""}{b.evidence_words}
            {#if g.missing_history.length}No prior pick at this cost for {g.missing_history.join(", ")}: missing history, counted as nothing.{/if}
          </p>
        {/if}
      </div>
    {:else if b.order !== "unsettled" && b.my_picks.length <= 1}
      <p class="text-sm text-ink-3" data-testid="between-none">{b.my_picks.length ? "One pick: no next turn to wait for." : "No pick of yours in this draft."}</p>
    {/if}

    <div class="space-y-1 border-t border-line pt-3 text-xs text-ink-3" data-testid="between-rules">
      <p>{b.history.words} {b.cost_words}</p>
      <p data-testid="between-needs">{b.needs_words}</p>
      {#if b.unread?.length}<p>Not read from Sleeper just now: {b.unread.join(", ")}.</p>{/if}
    </div>
  {/if}
</div>
