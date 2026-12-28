<script lang="ts">
  // UX-1, WR vs CB: the corners' ranks, kept neutral: a rank is where he stands, not a verdict on the receiver (the graded
  // calls moved no score: docs/METRICS.md § "The context record"). A change in the secondary comes before any rank, and
  // the team's defense is its own line. One corner's detail opens in a sheet.
  import type { BoardRow, CbMatchup, CornerEvidence as Evidence } from "../../../lib/api";
  import { callOf, cornerId, historyOf, namedOf, personnelOf, rankWords, sideWords, type Locations } from "../../../lib/coverage";
  import { surname } from "../../../lib/personName";
  import { teamLabel } from "../../../lib/theme";
  import DefenseOut from "../../DefenseOut.svelte";
  import CornerEvidence from "./CornerEvidence.svelte";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";
  import Sheet from "../Sheet.svelte";

  let { row, mine = null, season, week = null, onauth = () => {}, chosen = $bindable(null), evidence = null, at = null }: { row: BoardRow; mine?: CbMatchup | null; season: number; week?: number | null; onauth?: () => void; chosen?: number | null; evidence?: Evidence | null; at?: Locations | null } = $props();
  const named = $derived(namedOf(row));
  const n = $derived(row.cb_detail?.n_ranked ?? null);
  const opp = $derived(teamLabel(row.opponent));
  const changed = $derived(personnelOf(row));
  // no corner named: who the report expects there instead, as information only
  const expected = $derived(named.length ? [] : (row.matchup_evidence?.changed.expected ?? []));
  const EXPECTED_SIDE: Record<string, string> = { LCB: "Left CB", RCB: "Right CB", NB: "Slot CB" };
  const history = $derived(historyOf(row));
  const ev = $derived(row.matchup_evidence?.history ?? null);

  const out = $derived(row.matchup_evidence?.defense_out ?? null); // UH-2: who the defense is missing; it moves nothing

  const open = $derived(chosen !== null ? (named[chosen] ?? null) : null);
  let sheet = $state(false);
  $effect(() => {
    if (open) sheet = true;
  });
  $effect(() => {
    if (!sheet) chosen = null;
  });
  // MX-1: the explanation, when the board carries this corner by id; an older answer keeps the one line below
  const openId = $derived(open ? cornerId(open, row, mine) : null);
  const explained = $derived(!!(openId && evidence?.corners[openId] && Object.keys(evidence.corners[openId].windows).length));
  // his numbers behind the rank, when the overlay has this corner by id
  const line = $derived.by(() => {
    const id = openId;
    const c = id ? mine?.corners?.find((x) => x.gsis_id === id) : null;
    if (!c || c.targets == null || c.coverage_snaps == null) return null;
    const more = [c.yards_per_target_allowed != null ? `${c.yards_per_target_allowed.toFixed(1)} yards a target` : "", c.passer_rating_allowed != null ? `a ${c.passer_rating_allowed.toFixed(1)} passer rating` : ""].filter(Boolean);
    return `Since the start of ${season - 1}: ${c.targets} targets on ${Math.round(c.coverage_snaps)} coverage snaps${more.length ? `, allowing ${more.join(" and ")}` : ""}.`;
  });
</script>

<section class="nx-panel" aria-labelledby="cover-h" data-testid="corner-panel">
  <div class="p-3 sm:px-4">
    <h2 id="cover-h" class="nx-h2">{opp} coverage</h2>
    <p class="mt-1 text-xs text-ink-3">No. 1 is the toughest to throw on</p>
  </div>
  {#if changed}
    <p class="border-t border-line bg-warn-soft px-3 py-2.5 text-[13px] leading-snug sm:px-4" data-testid="personnel"><b class="text-warn">Corners changed.</b> {changed}</p>
  {/if}
  {#each named as c, i (i)}
    <button type="button" class="flex min-h-15 w-full items-center gap-2.5 border-t border-line px-3 py-2 text-left hover:bg-raised focus-visible:-outline-offset-3" onclick={() => (chosen = i)} data-testid="corner-row">
      <Face url={c.headshot_url} name={c.name ?? ""} size={38} />
      <span class="min-w-0 flex-1"><b class="block break-words">{c.name}</b><small class="block text-xs text-ink-3">{sideWords(c.side)}</small></span>
      <b class="shrink-0 text-[13px]" data-testid="corner-rank">{rankWords(c.rank, n)}</b>
      <span class="text-ink-3"><Icon name="right" size={14} /></span>
    </button>
  {:else}
    <p class="border-t border-line px-3 py-3 text-sm text-ink-2 sm:px-4" data-testid="corner-none">No matchup estimate for this receiver.</p>
  {/each}
  {#if expected.length}
    <div class="border-t border-line px-3 py-2.5 sm:px-4" data-testid="corner-expected">
      <p class="nx-cap">Expected to play corner</p>
      {#each expected as e (e.gsis_id)}
        <p class="mt-1.5 flex items-baseline justify-between gap-3 text-[13px]">
          <span class="min-w-0"><b class="break-words">{e.name}</b> <span class="text-xs text-ink-3">{EXPECTED_SIDE[e.slot] ?? "CB"}</span></span>
          <span class="shrink-0 text-ink-2">{rankWords(e.rank, (e as { n_ranked?: number | null }).n_ranked)}</span>
        </p>
      {/each}
    </div>
  {/if}
  {#if history}
    <div class="border-t border-line px-3 py-2.5 sm:px-4" data-testid="history">
      <p class="nx-cap">Earlier meetings</p>
      <p class="mt-1 text-[13px] leading-snug text-ink-2">{history}</p>
    </div>
  {/if}
  {#if row.context.defense.words}
    <div class="border-t border-line px-3 py-2.5 sm:px-4" data-testid="team-defense">
      <p class="nx-cap">Whole defense vs receivers</p>
      <p class="mt-1 text-[13px] leading-snug text-ink-2">{row.context.defense.words}{ev?.period && ev.games ? ` (${ev.period}, ${ev.games} games)` : ""}. This part is in his projection.</p>
    </div>
  {/if}
  {#if out}
    <div class="border-t border-line px-3 py-2.5 sm:px-4" data-testid="cover-out">
      <p class="nx-cap mb-1">Who they are missing</p>
      <DefenseOut {out} />
    </div>
  {/if}
  <p class="border-t border-line px-3 py-2.5 text-xs leading-snug text-ink-3 sm:px-4">Who he faces can change from play to play. His projection does not move for the corner.</p>
</section>

<Sheet bind:open={sheet} title="{opp} corner" testid="corner-sheet" side>
  {#if open}
    <div class="flex items-center gap-3">
      <Face url={open.headshot_url} name={open.name ?? ""} size={64} tone="sky" />
      <div class="min-w-0"><h3 class="nx-h2 break-words">{open.name}</h3><p class="mt-1 text-sm text-ink-3">{opp} · {sideWords(open.side)}</p></div>
    </div>
    {#if !explained}
      <p class="nx-num mt-5 text-[34px]" data-testid="sheet-rank">{rankWords(open.rank, n)}</p>
      <p class="mt-2 text-sm leading-relaxed text-ink-2">
        {open.rank == null ? `Too few coverage snaps to rank him${n ? ` among the ${n} starting corners who qualify` : ""}. That says nothing about how good he is.` : `Among ${n ?? "the"} qualifying corners since the start of last season. No. 1 is the toughest to throw on.`}
      </p>
      {#if line}<p class="mt-3 text-sm leading-relaxed text-ink-2" data-testid="sheet-line">{line}</p>{/if}
    {/if}
    <CornerEvidence ev={evidence} id={openId} {row} {at} {season} {week} {onauth} />
    <p class="mt-3 border-t border-line pt-3 text-xs leading-relaxed text-ink-3">
      {callOf(row) === "likely" ? `The call leans to ${surname(open.name)} from the side ${surname(row.player_name)}’s targets go. It is not an assignment: nobody publishes who covers whom.` : `He is one of the corners who could be across from ${surname(row.player_name)}. Nobody publishes who covers whom.`}
    </p>
  {/if}
</Sheet>
