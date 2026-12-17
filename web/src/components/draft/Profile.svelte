<script lang="ts">
  // One profile (a manager or a franchise) on the Draft screen. The lead is the observed action with its sample —
  // "QB by Round 3 in 3 of 3 drafts" — never a personality label; beside it the league's rate for the SAME action, then
  // the picks behind it (player, overall pick, round and board slot, year, and the next players taken at the position:
  // the ones still on the board). A rookie-draft chain counts the first round by opportunity (firsts used, years with
  // and without a first, missing data) and lists the firsts and the verified pick moves instead of repeat players.
  // Unknown is not zero: a draft with no pick at the position says so; fewer than two drafts is "Limited history".
  import type { DraftIntel, DraftManager, DraftPickRow, DraftPosition } from "../../lib/api";
  import { positionColor } from "../../lib/theme";

  let { m, d, name }: { m: DraftManager; d: DraftIntel; name: string } = $props();

  const POS_WORD: Record<DraftPosition, string> = { RB: "RB", WR: "WR", QB: "QB", TE: "TE", other: "K / DEF" };
  const ORDER: DraftPosition[] = ["QB", "RB", "WR", "TE", "other"];
  const color = (p: DraftPosition) => (p === "other" ? "var(--ll-ink-3)" : positionColor(p));
  const h = $derived(m.headline);
  const mine = $derived(h.of ? h.n / h.of : null);
  const pct = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)}%`);
  const where = (p: DraftPickRow) => `pick ${p.pick_no ?? "?"} overall · R${p.round}${p.draft_slot != null ? `, slot ${p.draft_slot}` : ""}`;
  const multi = $derived(new Set(m.firsts_by_draft.map((f) => f.season)).size < m.firsts_by_draft.length); // two drafts in one season
  const draftLabel = (f: { season: number; draft_id: string }) => (multi ? `${f.season} (${m.firsts_by_draft.filter((x) => x.season === f.season).findIndex((x) => x.draft_id === f.draft_id) + 1})` : String(f.season));
  const o = $derived(m.opportunity);
  const poss = (n: string | null) => (n ? (n.endsWith("s") ? `${n}'` : `${n}'s`) : "another team's");
</script>

<div data-testid="profile-body" data-key={m.key}>
  <!-- the lead: the observed action and its sample -->
  <p class="text-lg leading-snug font-bold text-ink" data-testid="profile-headline">{h.words}</p>
  <p class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-3" data-testid="profile-sample">
    {#if h.limited}<span class="inline-flex rounded-sm bg-sunken px-1.5 text-[11px] leading-[18px] font-bold tracking-wide text-ink uppercase" data-testid="profile-limited">Limited history</span>{/if}
    <span>{h.sample_words}{m.seasons.length ? ` (${m.seasons.join(", ")})` : ""}</span>
  </p>

  <!-- the league's rate for the same action -->
  <div class="mt-3 grid grid-cols-[6.5rem_minmax(0,1fr)_4.5rem] items-center gap-x-2 gap-y-1 text-sm" data-testid="profile-compare">
    <span class="truncate text-ink-2">{name}</span>
    <span class="block h-3 overflow-hidden rounded-sm bg-sunken"><span class="block h-full rounded-sm bg-accent" style="width:{Math.round((mine ?? 0) * 100)}%"></span></span>
    <span class="tabnum text-right font-semibold text-ink">{h.n} of {h.of}</span>
    <span class="text-ink-2">League</span>
    <span class="block h-3 overflow-hidden rounded-sm bg-sunken"><span class="block h-full rounded-sm bg-ink-3" style="width:{Math.round((h.league.share ?? 0) * 100)}%"></span></span>
    <span class="tabnum text-right font-semibold text-ink">{h.league.n} of {h.league.of}</span>
  </div>
  <p class="mt-1 text-xs text-ink-3" data-testid="profile-league-rate">{h.league.words} ({pct(h.league.share)}); {name === "You" ? "you" : name}: {pct(mine)}. The same action, counted the same way.</p>

  <!-- the picks behind it -->
  <h3 class="ll-label mt-4">The picks behind it</h3>
  {#if h.evidence.length}
    <ul class="mt-1.5 divide-y divide-line border-y border-line" data-testid="profile-picks">
      {#each h.evidence as e, i (`${e.draft_id}-${i}`)}
        <li class="py-1.5 text-sm" data-testid="profile-pick" data-hit={e.hit}>
          <div class="flex flex-wrap items-baseline gap-x-2">
            <span class="tabnum w-10 shrink-0 text-ink-3">{e.season}</span>
            {#if e.pick}
              <span class="font-semibold text-ink">{e.pick.player_name}</span>
              <span class="inline-flex items-center gap-1 text-ink-2"><span class="inline-block h-2 w-2 rounded-sm" style="background:{color(e.pick.position)}"></span>{POS_WORD[e.pick.position]}</span>
              <span class="tabnum text-ink-2">{where(e.pick)}</span>
              {#if !e.hit}<span class="text-ink-3">(not this action)</span>{/if}
            {:else}
              <span class="text-ink-3">{e.note ?? "no pick"}</span>
            {/if}
          </div>
          {#if e.pick?.next_at_position.length}
            <p class="mt-0.5 pl-12 text-xs text-ink-3" data-testid="profile-next">
              Still on the board, next {POS_WORD[e.pick.position]}s taken: {e.pick.next_at_position.map((x) => `${x.player_name} (pick ${x.pick_no})`).join(", ")}
            </p>
          {/if}
        </li>
      {/each}
    </ul>
  {:else}
    <p class="mt-1 text-sm text-ink-3">No pick to show for this action.</p>
  {/if}

  <dl class="mt-4 grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-2 text-sm">
    <dt class="ll-label self-start pt-0.5">{m.scope === "franchise" ? "Managers" : "Tenure"}</dt>
    <dd class="text-ink-2" data-testid="profile-tenure">
      {#if m.scope === "franchise" && m.tenure.managers}
        <ul class="space-y-0.5">
          {#each m.tenure.managers as t (t.user_id)}
            <li>{t.display_name} <span class="text-ink-3">{t.words}{t.current ? ", now" : ""} · {t.picks} pick{t.picks === 1 ? "" : "s"} counted</span></li>
          {/each}
        </ul>
      {:else}
        {m.tenure.words}{m.drafts ? ` · ${m.drafts} draft${m.drafts === 1 ? "" : "s"} counted` : ""}
      {/if}
      <span class="block text-xs text-ink-3">Seasons, not dates: Sleeper does not say when a roster changed hands.</span>
    </dd>

    {#if o}
      <!-- a rookie-draft chain: the first round by opportunity -->
      <dt class="ll-label self-start pt-0.5">Firsts</dt>
      <dd class="text-ink-2" data-testid="profile-opportunity">
        <div class="grid grid-cols-2 gap-x-3 gap-y-0.5 tabular-nums">
          <span><strong class="text-ink">{o.picks_used}</strong> first{o.picks_used === 1 ? "" : "s"} used</span>
          <span><strong class="text-ink">{o.years_with_pick}</strong> of {o.drafts_in_scope} years with a first</span>
          <span><strong class="text-ink">{o.years_without_pick}</strong> without one{o.seasons_without_pick.length ? ` (${o.seasons_without_pick.join(", ")})` : ""}</span>
          <span><strong class="text-ink">{o.missing.length}</strong> with missing data</span>
        </div>
        <p class="mt-1" data-testid="profile-qb-firsts">{o.by_position.QB.words}.</p>
        {#if o.picks_used}
          <p class="mt-1 flex flex-wrap gap-x-3 gap-y-0.5" data-testid="profile-first-positions">
            <span class="text-ink-3">Positions selected:</span>
            {#each ORDER as p (p)}
              {#if o.positions[p]}<span class="inline-flex items-center gap-1 tabular-nums"><span class="inline-block h-2 w-2 rounded-sm" style="background:{color(p)}"></span>{o.positions[p]} {POS_WORD[p]}</span>{/if}
            {/each}
          </p>
        {/if}
        {#if o.missing.length}<p class="mt-1 text-xs text-ink-3">Missing: {o.missing.map((x) => x.words).join("; ")}.</p>{/if}
      </dd>
      <dt class="ll-label self-start pt-0.5">Pick moves</dt>
      <dd class="text-ink-2" data-testid="profile-moves">
        {#if m.pick_moves.length}
          <ul class="space-y-0.5">
            {#each m.pick_moves as x (`${x.direction}-${x.season}-${x.pick_no}`)}
              <li>
                <span class="tabnum text-ink-3">{x.season} R{x.round}</span>
                {#if x.direction === "acquired"}Used {poss(x.original_team)} pick (pick {x.pick_no}) on {x.player_name}{:else}{x.by_team} used this team's pick (pick {x.pick_no}) on {x.player_name}{/if}
                <span class="text-xs {x.verified ? 'text-good' : 'text-ink-3'}">{x.verified ? "verified by the draft's order" : "inferred, not verified"}</span>
              </li>
            {/each}
          </ul>
        {:else}
          No pick changed hands before it was used, as far as the drafts' own rows show.
        {/if}
      </dd>
    {:else}
      <dt class="ll-label self-center">First QB</dt>
      <dd class="tabnum text-ink-2" data-testid="profile-first-qb">
        {#each m.firsts_by_draft as f, i (f.draft_id)}{i ? " / " : ""}<span title="{f.season}: {f.qb_round == null ? 'no quarterback drafted' : `first quarterback in round ${f.qb_round}`}"
            ><span class="text-ink-3">{draftLabel(f)}</span> {f.qb_round == null ? "none" : `R${f.qb_round}`}</span
          >{/each}
      </dd>
      <dt class="ll-label self-center">First TE</dt>
      <dd class="tabnum text-ink-2" data-testid="profile-first-te">
        {#each m.firsts_by_draft as f, i (f.draft_id)}{i ? " / " : ""}<span title="{f.season}: {f.te_round == null ? 'no tight end drafted' : `first tight end in round ${f.te_round}`}"
            ><span class="text-ink-3">{draftLabel(f)}</span> {f.te_round == null ? "none" : `R${f.te_round}`}</span
          >{/each}
      </dd>
      <dt class="ll-label self-start pt-0.5">Repeat picks</dt>
      <dd class="text-ink-2" data-testid="profile-repeats">
        {#if m.repeat_picks?.length}
          <ul class="space-y-0.5">
            {#each m.repeat_picks as p (p.player_name)}
              <li>{p.player_name} <span class="text-ink-3">({p.seasons.join(", ")})</span> <span class="tabnum font-semibold text-ink">×{p.seasons.length}</span></li>
            {/each}
          </ul>
        {:else if m.drafts > 1}
          No player drafted twice.
        {:else}
          One draft read.
        {/if}
      </dd>
      {#if m.pick_moves.length}
        <dt class="ll-label self-start pt-0.5">Pick moves</dt>
        <dd class="text-ink-2" data-testid="profile-moves">
          {m.pick_moves.length} pick{m.pick_moves.length === 1 ? "" : "s"} changed hands before use ({m.pick_moves.map((x) => `${x.season} R${x.round}${x.verified ? "" : ", inferred"}`).join("; ")}).
        </dd>
      {/if}
    {/if}
  </dl>
  {#if o && m.first_round?.length}
    <h3 class="ll-label mt-4">Every first used</h3>
    <ul class="mt-1.5 divide-y divide-line border-y border-line text-sm" data-testid="profile-firsts">
      {#each m.first_round as p (`${p.draft_id}-${p.pick_no}`)}
        <li class="flex flex-wrap items-baseline gap-x-2 py-1.5">
          <span class="tabnum w-10 shrink-0 text-ink-3">{p.season}</span>
          <span class="font-semibold text-ink">{p.player_name}</span>
          <span class="inline-flex items-center gap-1 text-ink-2"><span class="inline-block h-2 w-2 rounded-sm" style="background:{color(p.position)}"></span>{POS_WORD[p.position]}</span>
          <span class="tabnum text-ink-2">{where(p)}</span>
        </li>
      {/each}
    </ul>
  {/if}
  <p class="mt-3 text-sm leading-snug text-ink-3" data-testid="profile-tendency">{m.tendency}</p>
  {#if d.scopes}<p class="mt-1 text-xs text-ink-3">{d.scopes.words[m.scope]}</p>{/if}
</div>
