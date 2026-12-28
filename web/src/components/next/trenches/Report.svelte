<script lang="ts">
  // MR-1 (docs/MATCHUP_READS.md): the first screen is one back and one decision: his projection, the takeaway, his role
  // beside the run defense. His card is asked apart, so the line and the field never wait for it.
  // UX-1: one offense in one game: the field, what changed; beside it the missing work,
  // the backs and the run game. Keyed by game and offense, so a scenario dies with the matchup it was about.
  import { paths, trenchesGamePath, type GameVenue, type PlayerCard, type TrGame, type TrReport, type TrSlateRow } from "../../../lib/api";
  import { changeOwner, featured, lineRow, localStamp, markOf, person, TONE, whenWords } from "../../../lib/next/trenches";
  import { allowedRead, cardFits, lineRead, nick, readOf, runRead, usageOf, type Phase, type Read } from "../../../lib/next/matchupRead";
  import { lastName } from "../../../lib/player-top";
  import { openPlayer } from "../../../lib/player-drawer.svelte";
  import { Remote } from "../../../lib/remote.svelte";
  import { teamLabel } from "../../../lib/theme";
  import { reportMissing, type MineMap, type Scenario } from "../../../lib/trenches";
  import TrenchesHistory from "../../matchups/TrenchesHistory.svelte";
  import Face from "../Face.svelte";
  import GameHead from "../GameHead.svelte";
  import Icon from "../Icon.svelte";
  import Sheet from "../Sheet.svelte";
  import Allowed from "../read/Allowed.svelte";
  import LineNote from "../read/LineNote.svelte";
  import RolePanel from "../read/RolePanel.svelte";
  import RunPanel from "../read/RunPanel.svelte";
  import Stat from "../read/Stat.svelte";
  import Takeaway from "../read/Takeaway.svelte";
  import Backfield from "./Backfield.svelte";
  import Exposure from "./Exposure.svelte";
  import Field from "./Field.svelte";
  import ManSheet from "./ManSheet.svelte";
  import RunContext from "./RunContext.svelte";
  import SplitsAndSources from "./SplitsAndSources.svelte";
  import TrenchEvidence from "../evidence/TrenchEvidence.svelte";

  let {
    row,
    place,
    season,
    week,
    deciding,
    league,
    team,
    mine,
    asked,
    onauth,
    slateSnapshot,
    onflip,
    onstale,
    onreport,
  }: {
    row: TrSlateRow;
    place: GameVenue | null; // HF-1: where this game is played
    season: number;
    week: number;
    deciding: boolean; // the week being decided: the only one his card speaks for
    league: string;
    team: number | null;
    mine: MineMap;
    asked: string | null; // the back a link was about
    onauth: () => void;
    slateSnapshot: string | null;
    onflip: (() => void) | null;
    onstale: () => void;
    onreport: () => void;
  } = $props();

  const g = new Remote<TrGame>();
  $effect.pre(() => g.load(trenchesGamePath(row.game_id, row.offense), onauth, true));
  const d = $derived(g.data);
  $effect(() => {
    if (d) onreport();
  });
  const off = $derived(teamLabel(row.offense));
  const def = $derived(teamLabel(row.defense));
  let scenario = $state<Scenario>({});
  const back = $derived(d ? featured(d.backs, mine, asked) : null);
  // he is on this team but has not touched the ball lately: say so, never quietly show another back as his
  const askedIdle = $derived(!!asked && !!d && !d.backs.some((b) => b.gsis_id === asked) && (row.back_ids ?? []).includes(asked));

  // ---- MR-1: whose decision this is, from the list's own row, so it is on screen before the report is
  const him = $derived.by((): { gsis_id: string; player_name: string | null } | null => {
    if (asked && (row.back_ids ?? []).includes(asked) && !row.backs.some((b) => b.gsis_id === asked)) return { gsis_id: asked, player_name: null };
    return featured(row.backs.length ? row.backs : (d?.backs ?? []), mine, asked);
  });
  const hisId = $derived(him?.gsis_id ?? null);
  const c = new Remote<PlayerCard>();
  $effect.pre(() => c.load(deciding && hisId ? paths.player(hisId, league, team) : null, onauth));
  const card = $derived(cardFits(c.data, { season, week, opponent: row.defense }) ? c.data : null);
  const name = $derived(him?.player_name ?? c.data?.player_name ?? null);
  const phase = $derived<Phase>(row.state === "final" ? "final" : row.state === "started" || card?.locked ? "started" : "open");
  const waiting = $derived(deciding && !!hisId && !c.data && !c.failure);
  const run = $derived(d ? runRead(d) : null);
  const line = $derived(d ? lineRead(d) : null);
  const usage = $derived(usageOf(card, week));
  const read = $derived.by((): Read | null => {
    if (card && name) return readOf({ name, position: "RB", card, week, phase });
    if (waiting || c.failure) return null;
    if (!d) return null;
    // another week, or nobody has carried it yet: the matchup itself, as it stood before kickoff
    const when = d.basis === "retrospective" ? "rebuilt after the game" : d.basis === "pregame_snapshot" ? "as it stood before kickoff" : "early look";
    const label = deciding ? "Team read" : `Week ${week} · ${when}`;
    return { label, title: run?.title ?? line?.title ?? "There is not enough data yet.", body: run?.words ?? null, limit: "These numbers describe whole teams, not one back." };
  });

  let man = $state<string | null>(null);
  let opener = $state<HTMLElement | null>(null);
  const look = (id: string, el: HTMLElement) => ((opener = el), (man = id));
  let more = $state<"line" | "sources" | null>(null);

  // what could make this report wrong, said above the field
  const bad = $derived<{ team: string | null; r: TrReport | null }[]>(d ? [{ team: off, r: d.reports.offense }, { team: def, r: d.reports.defense }].filter((x) => reportMissing(x.r)) : []);
  const REPORT = { pending: "not published yet", practice_only: "practice only, no game designations yet", stale: "out of date", in: "" } as const;
  const newer = $derived(!!d?.snapshot_id && !!slateSnapshot && d.snapshot_id !== slateSnapshot);
  const changes = $derived(row.changes.map((c) => ({ ...c, who: d ? person(d, changeOwner(c.key)) : null })));
  // only the marks that are on this field
  const LEGEND = [
    { mark: "Q", tone: "text-warn", words: "questionable" },
    { mark: "D", tone: "text-warn", words: "doubtful" },
    { mark: "OUT", tone: "text-bad", words: "confirmed out" },
    { mark: "NEW", tone: "nx-sky", words: "not in last game's five" },
    { mark: "MOVE", tone: "nx-sky", words: "at a different spot than last game" },
    { mark: "?", tone: "text-ink-2", words: "status not confirmed" },
  ];
  const legend = $derived.by(() => {
    if (!d) return [];
    const on = new Set([...d.front.spots.map((p) => markOf(p.availability)?.text), ...lineRow(d).men.map((p) => markOf(p.availability, p.change)?.text), markOf(back?.availability)?.text]);
    return LEGEND.filter((l) => on.has(l.mark));
  });
  /** The latest games first in view: the table is wider than a phone, and only has a width once the sheet is up. */
  const toLatest = (el: HTMLElement) => {
    requestAnimationFrame(() => {
      const t = el.querySelector<HTMLElement>("[data-testid=trenches-table]");
      if (t) t.scrollLeft = t.scrollWidth;
    });
  };
  /** The sentence cut around his name, so the name can stand out. */
  const cut = (words: string, name: string | undefined): [string, string, string] => {
    const i = name ? words.indexOf(name) : -1;
    return i < 0 ? [words, "", ""] : [words.slice(0, i), name!, words.slice(i + name!.length)];
  };
  const readAt = $derived(d ? (d.reports.defense?.fetched_at ?? d.reports.offense?.fetched_at ?? d.updated_at) : null);
</script>

<article class="grid min-w-0 grid-cols-1 items-start gap-3 @min-[44rem]/nx:grid-cols-[minmax(0,1fr)_minmax(18.5rem,.75fr)] @min-[44rem]/nx:gap-4" aria-labelledby="nx-report-h" data-testid="trenches-report" data-game={row.game_id} data-offense={row.offense} data-ready={d ? "yes" : "no"}>
  <div class="col-span-full grid min-w-0 gap-3 @min-[44rem]/nx:gap-4">
    <section class="nx-panel">
      <GameHead {place} {season} kickoff={row.kickoff_at}>
        {#snippet title()}
          <p class="nx-cap" data-testid="report-title">{off} offense <span>{row.is_home ? "vs" : "at"}</span> {def}</p>
          <h2 id="nx-report-h" class="nx-h2 mt-1 text-balance @min-[44rem]/nx:text-[2.375rem]!" data-testid="report-player">{name ?? (hisId && waiting ? "…" : `${off} running game`)}</h2>
          <p class="when mt-1 text-xs text-ink-2">{whenWords(row)}</p>
        {/snippet}
        {#snippet action()}{#if onflip}<button type="button" class="nx-btn shrink-0 px-2.5!" onclick={onflip} aria-label={`Flip sides, to the ${def} offense`} data-testid="report-flip"><span class="@max-[22rem]/nx:hidden">Flip sides</span><Icon name="swap" size={16} /></button>{/if}{/snippet}
        {#snippet stat()}{#if hisId && deciding}<Stat proj={card?.forecast?.proj ?? null} p25={card?.forecast?.p25 ?? null} p75={card?.forecast?.p75 ?? null} pregame={phase !== "open"} loading={waiting} />{/if}{/snippet}
      </GameHead>
      <Takeaway {read} decision={card?.decision} gsis={hisId} position="RB" {phase} {league} {team} failure={deciding ? c.failure : null} onretry={() => c.retry()} oncard={(el) => hisId && openPlayer(hisId, { origin: "matchups", context: { name }, returnFocus: el })} jumps={d ? [{ label: "Usage", to: "nx-role-h" }, { label: "Run defense", to: "nx-rundef-h" }, { label: "Field and line", to: "nx-field-h" }, { label: "Backfield", to: "nx-backs-h" }] : []}>
        {#snippet note()}{#if line}<LineNote {line} />{/if}{/snippet}
      </Takeaway>
    </section>
    <div class="grid min-w-0 items-start gap-3 @min-[44rem]/nx:grid-cols-2 @min-[44rem]/nx:gap-4">
      <RolePanel id="nx-role-h" name={name ? lastName(name) : "Lead back"} {usage} state={waiting ? "loading" : c.failure && deciding ? "failed" : "ready"} absent={deciding ? null : "His usage and projection are shown only for the week being decided."} />
      {#if d}
        <RunPanel id="nx-rundef-h" {run}><Allowed a={card ? allowedRead(card.matchup_evidence, "RB") : null} extra={`Changes on the ${nick(row.offense)} line are extra context and add or take off nothing.`} /></RunPanel>
      {/if}
    </div>
  </div>

  <div class="grid min-w-0 gap-3 @min-[44rem]/nx:gap-4">
    <section class="nx-panel" aria-labelledby="nx-field-h">
      <h3 id="nx-field-h" tabindex="-1" class="nx-h2 scroll-mt-20 px-4 py-3.5 focus-visible:-outline-offset-3">The matchup up front</h3>
      {#if d}
        {#if bad.length || d.basis !== "live" || newer || g.error}
          <div class="space-y-0.5 border-t border-line px-4 py-2 text-xs leading-snug" data-testid="report-warnings">
            {#each bad as x (x.team)}
              <p class="text-warn" data-report={x.r?.status ?? "none"}><b>{x.team} injury report {x.r ? REPORT[x.r.status] : "unavailable"}.</b>{x.r?.fetched_at ? ` Checked ${localStamp(x.r.fetched_at)}.` : ""} Anyone unmarked may still be out.</p>
            {/each}
            {#if d.basis === "retrospective"}<p class="text-warn" data-testid="report-basis"><b>Rebuilt after the game.</b> {d.basis_words ?? ""}</p>
            {:else if d.basis === "pregame_snapshot"}<p class="text-ink-3" data-testid="report-basis"><b class="text-ink-2">As it stood before kickoff{d.saved_at ? `, ${localStamp(d.saved_at)}` : ""}.</b></p>{/if}
            {#if newer}<p class="text-ink-2" data-testid="report-newer">This report and the list were read at different times. <button type="button" class="nx-sky min-h-11 font-bold" onclick={() => (onstale(), g.retry())}>Refresh both</button></p>{/if}
            {#if g.error}<p class="text-warn" role="alert">Could not refresh: {g.error}</p>{/if}
          </div>
        {/if}
        <Field {d} {back} {scenario} onman={look} />
        <p class="px-4 py-2.5 text-xs leading-snug text-ink-3">{#each legend as l (l.mark)}<b class={l.tone}>{l.mark}</b>{` ${l.words}. `}{/each}Defenders are grouped by listed position; no blocking assignments are implied.</p>
      {:else if g.failure}
        <div class="space-y-3 border-t border-line p-4" role="alert" data-testid="report-error">
          <p><b>This report did not load.</b> {g.failure.words}</p>
          <button type="button" class="nx-btn" onclick={() => g.retry()} data-testid="report-retry">Try again</button>
        </div>
      {:else}
        <div role="status" data-testid="report-loading">
          <span class="sr-only">Loading the {off} offense against {def}…</span>
          <div class="ll-skel h-14 rounded-none"></div>
          <div class="h-[25.5rem]" style="background:var(--nx-field)"></div>
        </div>
      {/if}
    </section>

    {#if d}
      <section class="nx-panel" aria-labelledby="nx-changed-h" data-testid="changed">
        <h3 id="nx-changed-h" class="nx-h2 px-4 py-4">What changed</h3>
        <ul>
          {#each changes as c (c.key)}
            {@const [a, b, z] = cut(c.words, c.who?.player_name)}
            <li class="border-t border-line">
              {#if c.who}
                <button type="button" class="nx-row flex min-h-14 w-full items-center gap-3 px-4 py-2 text-left focus-visible:-outline-offset-3" onclick={(e) => look(c.who!.gsis_id, e.currentTarget)} aria-haspopup="dialog" data-testid="changed-row">
                  <Face url={c.who.headshot_url} name={c.who.player_name} size={38} />
                  <span class="min-w-0 flex-1 text-ink-2">{a}<b class="text-ink">{b}</b><span class={TONE[c.tone]}>{z}</span></span>
                  <span class="text-ink-3"><Icon name="right" size={15} /></span>
                </button>
              {:else}
                <p class="px-4 py-3 {TONE[c.tone]}" data-testid="changed-row">{c.words}</p>
              {/if}
            </li>
          {:else}
            <li class="border-t border-line px-4 py-3 text-ink-2" data-testid="changed-none">{bad.length ? "No change is known yet. An injury report is still missing." : "No change is known on either side since the last game."}</li>
          {/each}
        </ul>
        <button type="button" class="nx-action px-4" onclick={() => (more = "line")} data-testid="open-line"><span>Line, game by game{#if d.line.continuity}<small>{d.line.continuity.words}</small>{/if}</span><Icon name="right" size={16} /></button>
        <button type="button" class="nx-action px-4" onclick={() => (more = "sources")} data-testid="open-sources"><span>Definitions and sources{#if readAt}<small>Injury report read {localStamp(readAt)}</small>{/if}</span><Icon name="right" size={16} /></button>
      </section>
    {/if}
  </div>

  {#if d}
    <div class="grid min-w-0 gap-3 @min-[44rem]/nx:gap-4">
      <Exposure {d} bind:scenario />
      <Backfield {d} {mine} asked={asked && back?.gsis_id === asked ? asked : null} {askedIdle} />
      <RunContext {d} />
      <SplitsAndSources {d} show="splits" />
    </div>
    <!-- MX-3: the pass rush, the protection and the run direction, under both columns: their own request, asked when near the screen -->
    <div class="col-span-full min-w-0"><TrenchEvidence gameId={row.game_id} offense={row.offense} defense={row.defense} {onauth} /></div>
  {/if}
</article>

{#if d}
  <ManSheet {d} bind:id={man} {opener} {mine} {scenario} />
  <Sheet bind:open={() => more === "line", (v) => v || (more = null)} title={`${off} line, game by game`} testid="line-sheet">
    <div class="bare" {@attach toLatest}><TrenchesHistory {d} changes={row.changes} /></div>
  </Sheet>
  <Sheet bind:open={() => more === "sources", (v) => v || (more = null)} title="Definitions and sources" testid="sources-sheet">
    <SplitsAndSources {d} show="sources" />
  </Sheet>
{/if}

<style>
  /* the classic history table without its own card: the sheet is the frame, and says the title */
  .bare :global(> section) {
    border: 0;
    padding: 0;
    box-shadow: none !important;
  }
  .bare :global(.text-accent) {
    color: var(--nx-sky);
  }
  .bare :global(h4) {
    display: none;
  }
</style>
