<script lang="ts">
  // IA-2 (Wave I-A): the trade calculator, its own link in the Decisions row (it was the Trades screen's "Try a trade").
  // Pick a partner, tick players both ways (both rosters from GET /api/team); every change asks POST
  // /api/trades/evaluate (a 250 ms pause, so ticking two players asks once) and the dial swings to the other manager's
  // interest — by our numbers over the window — with your own gain beside it. The window (this week · next 4 · rest of
  // season · playoffs) is a segmented control with one line saying why; the lineups are shown once (yours, then theirs
  // under an expander). The package and the window are the URL (?partner=&give=&get=&window=), so a copied link opens
  // the same trade.
  // IB-2 (Wave I-B): the decision stays in view while you browse the rosters — once the dial's row scrolls away, the
  // verdict bar is pinned to the top of the screen: the package, the dial's label, your gain; on desktop open (the four
  // tiles and the verdict beside them), on a phone collapsed, a tap opens it. (Pinned with position: fixed — html / body
  // clip sideways with overflow-x: hidden, which turns off position: sticky for the whole page.) The page leads with the decision and
  // the lineup impact (this week / the window); the explanation (market, rest of season, ranks, roster size, week by
  // week) is behind "Why?" and both lineups behind "Lineups", collapsed. A name in the lists opens the research pane.
  import { ApiError, decisionPaths, evaluateIn, get, paths, peek, Unauthorized, type Roster, type Team, type TeamRosterRow, type TradeEval, type TradeLineupX, type TradeWindow } from "../../lib/api";
  import { unavailableOf, type UnavailableAsset } from "../../lib/api"; // ---- IE-0
  import type { LeagueOption } from "../../lib/leagues";
  import { md, withContext } from "../../lib/md";
  import { errorWords, f1, f2, names, parseIds, s1, slotLabel } from "../../lib/decisions";
  import { windowOf, windowWhy } from "../../lib/decisions";
  import { deadlineWords, tradeDeadline } from "../../lib/decisions"; // the redesign: the deadline notice
  import RosterPicker from "./RosterPicker.svelte"; // the redesign: the roster picker (a dialog, one commit)
  import { effectTone } from "../../lib/decisions"; // ---- IE-1
  import { publishedWords } from "../../lib/tradefive"; // ---- IZ-2
  import TradeFive from "./TradeFive.svelte"; // ---- IZ-2: the five questions (II-1's trade card is the Trade Finder's; the calculator says it in the sections)
  import { restoreScroll, route, setParams } from "../../lib/router.svelte";
  import { tick } from "svelte";
  import { fmt } from "../../lib/theme";
  import Bar from "../../components/Bar.svelte";
  import Card from "../../components/Card.svelte";
  import Expander from "../../components/Expander.svelte";
  import Md from "../../components/Md.svelte";
  import PosBadge from "../../components/PosBadge.svelte";
  import ScreenHead from "../../components/ScreenHead.svelte";
  import { ui } from "../../lib/ui.svelte"; // ---- UX-1
  import StatTile from "../../components/StatTile.svelte";
  import Dial from "./Dial.svelte";
  import WindowControl from "./WindowControl.svelte";
  import FreeTrade from "../../components/scoring/FreeTrade.svelte"; // ---- IN-2: the calculator without a league
  import { isRef } from "../../lib/refleague"; // ---- IN-2
  import ProvenanceLine from "../../components/provenance/ProvenanceLine.svelte"; // ---- IR-4

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const ctx = $derived({ league, team });
  const params = $derived(route.current.params);
  const win = $derived<TradeWindow>(windowOf(params.get("window")));

  let rosters = $state<Roster[]>([]);
  let mine = $state<Team | null>(null);
  let theirs = $state<Team | null>(null);
  let result = $state<TradeEval | null>(null);
  let resultKey = $state("");
  let evaluating = $state(false);
  let evalError = $state<string | null>(null);
  let error = $state<string | null>(null);

  function fail(e: unknown) {
    if (e instanceof Unauthorized) onauth();
    else error = errorWords(e);
  }

  function load<T>(path: string, set: (v: T) => void, still: () => boolean) {
    const hit = peek<T>(path);
    if (hit) {
      set(hit);
      return;
    }
    get<T>(path)
      .then((v) => still() && set(v))
      .catch((e) => still() && fail(e));
  }

  $effect(() => {
    const l = league;
    const t = team;
    error = null;
    mine = null;
    if (t === null) return;
    load<Team>(decisionPaths.team(l, t), (v) => (mine = v), () => league === l && team === t);
    load<Roster[]>(paths.rosters(l), (v) => (rosters = v), () => league === l);
  });

  const others = $derived(rosters.filter((r) => r.roster_id !== team));
  const partner = $derived.by(() => {
    const p = Number(params.get("partner"));
    if (p && others.some((r) => r.roster_id === p)) return p;
    return others[0]?.roster_id ?? null;
  });

  $effect(() => {
    const l = league;
    const p = partner;
    theirs = null;
    if (p === null) return;
    load<Team>(decisionPaths.team(l, p), (v) => (theirs = v), () => league === l && partner === p);
  });

  const playable = (rows: TeamRosterRow[] | undefined) =>
    (rows ?? []).filter((r) => r.role !== "empty" && r.sleeper_id).sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
  const myPlayers = $derived(playable(mine?.roster));
  const theirPlayers = $derived(playable(theirs?.roster));
  // ---- IE-0 (Wave I-E): the package is the URL's keys, every one kept — a key is opaque ("mfl:0682", the Houston
  // Texans QB unit, like "12490"). The review's P0 #1: `parseIds` dropped the colon and this filter dropped what was
  // left off the rosters, so the Finder's "Houston Texans QB + Tuten for Rice" opened as Tuten alone. Now the request
  // carries every key; one the API cannot analyse comes back named (`unavailable`) and shows instead of a verdict.
  const give = $derived(parseIds(params.get("give")));
  const getIds = $derived(parseIds(params.get("get")));
  const loaded = $derived(mine !== null && theirs !== null && mine.roster_id === team && theirs.roster_id === partner);
  let unavailable = $state<UnavailableAsset[]>([]);
  const rowOf = (side: "give" | "get", key: string) => (side === "give" ? myPlayers : theirPlayers).find((r) => r.sleeper_id === key);
  const nameOf = (side: "give" | "get", key: string) => rowOf(side, key)?.player_name ?? unavailable.find((u) => u.key === key)?.name ?? key;
  const isUnitRow = (r: TeamRosterRow | undefined) => !!r && (r.unit === true || r.position === "TMQB" || r.position === "TMPK");
  // ---- end IE-0
  const pkgKey = $derived(
    partner !== null && loaded && give.length && getIds.length ? `${league}|${team}|${partner}|${[...give].sort()}|${[...getIds].sort()}|${win}` : "",
  );

  // evaluate on every change (a 250 ms pause, so ticking two players asks once); the last answer stays on screen while
  // the next one is asked, so the dial swings from where it was
  $effect(() => {
    const key = pkgKey;
    if (!key || team === null || partner === null) {
      result = null;
      evalError = null;
      unavailable = [];
      return;
    }
    if (key === resultKey && result) return;
    const body = { league, team, partner, give: [...give], get: [...getIds] };
    const w = win;
    const timer = setTimeout(() => {
      evaluating = true;
      evalError = null;
      evaluateIn(body, w)
        .then((r) => {
          if (pkgKey !== key) return;
          result = r;
          resultKey = key;
          unavailable = [];
          restoreScroll();
        })
        .catch((e) => {
          if (pkgKey !== key) return;
          result = null;
          unavailable = unavailableOf(e); // ---- IE-0: named, never dropped
          if (e instanceof Unauthorized) onauth();
          else if (unavailable.length) evalError = null;
          else evalError = e instanceof ApiError && e.status === 404 ? "This trade cannot be evaluated: a player is not on these rosters any more." : errorWords(e);
        })
        .finally(() => {
          if (pkgKey === key) evaluating = false;
        });
    }, 250);
    return () => clearTimeout(timer);
  });


  const teamName = (id: number | null) => rosters.find((r) => r.roster_id === id)?.team_name ?? `Team ${id}`;
  // ---- IR-2 (Wave I-R): every primary number and sentence below is the answer's `decision` (one basis: against realistic
  // replacements); the roster-only result is its `unfilled` explanation, labelled as such
  const verdictLess = (r: TradeEval) => (r.decision ? r.decision.headline.replace(r.decision.verdict, "") : `**You give ${names(r.give)}; you get ${names(r.get)}.**`).trim();
  const shown = $derived(pkgKey && result ? result : null); // the answer on screen (the last one while the next is asked)
  const weekly = $derived(
    shown?.decision
      ? shown.decision.weeks.map((w, i) => ({ week: w, you_before: shown.decision!.mine.before.by_week[i], you_after: shown.decision!.mine.after.by_week[i], them_before: shown.decision!.theirs.before.by_week[i], them_after: shown.decision!.theirs.after.by_week[i] }))
      : [],
  ); // ---- IR-2: the decision's weeks
  const mmax = $derived(Math.max(1, shown?.market.give ?? 0, shown?.market.get ?? 0));
  const rmax = $derived(Math.max(1, shown?.ros?.give ?? 0, shown?.ros?.get ?? 0));
  const href = (g: string | null | undefined) => (g ? withContext(`/player/${g}`, ctx) : null);
  const span = $derived(shown?.span ?? null);
  // ---- the redesign (December 2026): the rosters are behind the picker (RosterPicker: a side panel from 1024 px, the
  // full screen on a phone); "Add N players" commits one side at once, so the URL — and the evaluation — change once
  let pickerOpen = $state<"give" | "get" | null>(null);
  let opener: HTMLElement | null = null; // the button that opened the picker: focus goes back to it
  function openPicker(side: "give" | "get", e: Event) {
    opener = e.currentTarget as HTMLElement;
    pickerOpen = side;
  }
  function closePicker() {
    pickerOpen = null;
    const el = opener;
    opener = null;
    tick().then(() => el?.focus());
  }
  function commitSide(side: "give" | "get", keys: string[]) {
    closePicker();
    setParams({ [side]: keys.length ? keys.join(",") : null });
  }
  function clearAll() {
    partnerNotice = null;
    setParams({ give: null, get: null });
  }
  // changing the partner keeps what you give and clears what you get — said once, in place
  let partnerNotice = $state<string | null>(null);
  function pickPartner(value: string) {
    partnerNotice = getIds.length ? `New partner: the players you were getting were cleared. What you give stays.` : null;
    setParams({ partner: value, get: null });
  }
  // the league's trade deadline against the week in play: the team hub's rules, else the card's (recorded answers:
  // the card's legal notes). Shown before any pick; the result is then a simulation only.
  const deadline = $derived(tradeDeadline(mine?.rules ?? shown?.card?.rules ?? null, mine?.week ?? null, shown?.card?.legal.notes ?? null));
  const platformName = $derived((mine?.rules?.platform ?? shown?.card?.rules?.platform) === "mfl" ? "MFL" : "Sleeper");
  // the roster fit, from the card: who must be cut on either side; a game that has started
  const fitNotes = $derived.by(() => {
    const c = shown?.card;
    if (!c) return null;
    const cuts = [...c.drops.mine.map((x) => x.words), ...c.drops.theirs.map((x) => x.words)];
    const other = c.legal.notes.filter((n) => !/trade deadline/i.test(n) && !cuts.includes(n));
    return [...cuts, ...other];
  });
  // the best claim beside the trade's advantage (the decision's alternative on the same basis)
  const claim = $derived.by(() => {
    const d = shown?.decision;
    const a = shown?.card?.waiver_alternative.mine ?? null;
    if (!d || !a) return null;
    const gain = d.window === "week" ? a.gain_week : a.gain_window;
    if (gain == null) return null;
    const cap = (w: string) => (w ? w[0].toUpperCase() + w.slice(1) : w);
    return { gain, words: cap(a.words), availability: cap(a.availability_words), beyond: d.alternative.beyond.mine, kind: a.kind };
  });
  // ---- end the redesign
  // the bar (a phone) shows the dial's reading only while the dial itself is off screen (no number twice)
  let dialInView = $state(true);
  let barOpen = $state(false);
  let wideNow = $state(false);
  $effect(() => {
    if (dialInView) barOpen = false;
  });
  $effect(() => {
    if (typeof matchMedia !== "function") return;
    const mq = matchMedia("(min-width: 64rem)");
    const set = () => (wideNow = mq.matches);
    set();
    mq.addEventListener("change", set);
    return () => mq.removeEventListener("change", set);
  });
  // ---- IB-2: the package in a few words for the bar ("Jefferson → Lloyd + Pacheco")
  const lastName = (n: string | null | undefined) => {
    const p = (n ?? "").trim().split(/\s+/);
    return p.length > 1 && !/^(Jr\.|Sr\.|II|III|IV)$/.test(p[p.length - 1]) ? p[p.length - 1] : p.length > 2 ? p[p.length - 2] : (n ?? "");
  };
  // ---- IE-0: every key of the package, in the link's order; a unit by its short name ("Texans QB", not "QB")
  const shortOf = (side: "give" | "get", key: string) => {
    const r = rowOf(side, key);
    const n = nameOf(side, key);
    return isUnitRow(r) ? n.split(/\s+/).slice(-2).join(" ") : r ? lastName(n) : n;
  };
  const pkgWords = $derived(`${give.map((k) => shortOf("give", k)).join(" + ")} → ${getIds.map((k) => shortOf("get", k)).join(" + ")}`);
  function drop(side: "give" | "get", key: string) {
    const next = (side === "give" ? give : getIds).filter((x) => x !== key);
    setParams({ [side]: next.length ? next.join(",") : null });
  }
  const labelTone = (l: string) => effectTone(l); // ---- IE-1: the effect on their starters' tone
  // ---- IE-2: the result through the starting lineup — the package's names with positions, a starter's points in one
  // decimal, the lineup rows' per-player change (the answer's; a slot move is none)
  const posOf = (p: { position?: string | null; team?: string | null }) => [p.position, p.team].filter(Boolean).join(" · ");
  const lx = (l: TradeEval["lineups"]["mine"]) => l as TradeLineupX;
  // ---- end IE-2
  // ---- end IB-2
  function watchDial(el: HTMLElement) {
    // "away" once the result has scrolled up past the top of the screen — not while it is still below (on a phone the
    // editor comes first, and the bar must not cover the top bar before the result has been seen). A scroll listener,
    // not an IntersectionObserver: a jump from below the screen to above it never crosses a threshold.
    let raf = 0;
    const measure = () => {
      raf = 0;
      dialInView = el.getBoundingClientRect().bottom > 0;
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(measure);
    };
    measure();
    addEventListener("scroll", onScroll, { passive: true });
    addEventListener("resize", onScroll, { passive: true });
    return () => {
      removeEventListener("scroll", onScroll);
      removeEventListener("resize", onScroll);
      if (raf) cancelAnimationFrame(raf);
      dialInView = true;
    };
  }
</script>

{#snippet lineup(l: TradeEval["lineups"]["mine"], who: string, week: number)}
  <Card title={`${who}, week ${week}`} pad={false} testid="lineup-after">
    <ul class="divide-y divide-line">
      {#each l.slots as row, i (`${row.slot}-${i}`)}
        {@const isNew = (row.player_name ?? "").endsWith(" (new)")}
        <li class="grid min-h-11 grid-cols-[4.5rem_minmax(0,1fr)_3.25rem_3.25rem] items-center gap-2 px-3 py-1 {isNew ? 'bg-accent-soft' : ''}">
          <span class="text-sm font-semibold text-ink-3">{slotLabel(row.slot)}</span>
          <span class="min-w-0 truncate text-base">
            {#if href(row.gsis_id)}<a class="ll-name" href={href(row.gsis_id)}>{row.player_name ?? "—"}</a>{:else}{row.player_name ?? "—"}{/if}
          </span>
          <span class="tabnum text-right text-base" title={row.value == null && row.player_name ? "no projection" : undefined}>{f2(row.value)}</span><!-- IG-1 -->
          <span class="tabnum text-right text-sm {row.change == null ? 'text-ink-3' : row.change > 0 ? 'text-good' : 'text-bad'}">{row.change == null ? "" : s1(row.change)}</span>
        </li>
      {/each}
    </ul>
    <!-- ---- IE-2: the starters who left (their points as the change), the slot moves as detail (no points) -->
    {#if lx(l).out?.length}
      <ul class="divide-y divide-line border-t border-line" data-testid="lineup-out">
        {#each lx(l).out ?? [] as row, i (`out-${i}`)}
          <li class="grid min-h-11 grid-cols-[4.5rem_minmax(0,1fr)_3.25rem_3.25rem] items-center gap-2 px-3 py-1 text-ink-2">
            <span class="text-sm font-semibold">{row.slot}</span>
            <span class="min-w-0 truncate text-base"><s>{row.player_name}</s> <span class="text-sm">({row.why})</span></span>
            <span class="tabnum text-right text-base">{f2(row.value)}</span>
            <span class="tabnum text-right text-sm text-bad">{s1(row.change)}</span>
          </li>
        {/each}
      </ul>
    {/if}
    {#if lx(l).total}<p class="px-4 pt-2 text-sm text-ink" data-testid="lineup-total">Lineup total: {f2(lx(l).total!.before)} → {f2(lx(l).total!.after)} ({s1(lx(l).total!.change)}). The changes are by player: a starter who only moves to another {lx(l).reshuffled?.length ? "numbered slot" : "slot"} shows none.</p>{/if}
    {#if lx(l).reshuffled?.length}<p class="px-4 pt-1 text-sm text-ink-2" data-testid="lineup-reshuffled">Slot moves only (no points): {lx(l).reshuffled!.join("; ")}.</p>{/if}
    <!-- ---- end IE-2 -->
    {#each l.notes as note, i (i)}<p class="px-4 pt-2 text-sm text-ink-2">{note}</p>{/each}
    {#if l.closest_call}<p class="px-4 py-2 text-sm text-ink-2">Closest call after: {l.closest_call}.</p>{/if}
  </Card>
{/snippet}

<!-- ---- IN-2 (Wave I-N): browsing without a league (`ref:` keys) the calculator is FreeTrade; the league path below is
     unchanged -->
{#if isRef(league)}
  <FreeTrade {league} {onauth} />
{:else}
<main class="space-y-5" data-testid="trade-calc">
  {#if ui.next && (team === null || error)}<ScreenHead title="Trade calculator" />{/if}<!-- UX-1 -->
  {#if team === null}
    <p class="ll-empty" data-testid="pick-team-first">Pick your team above: the calculator then shows what a trade does to both lineups, and how much the other team would want it.</p>
  {:else if error}
    <p class="ll-error" data-testid="error">{error}</p>
  {:else}
    <ScreenHead eyebrow="Trades · calculator" title="Trade calculator">
      {#snippet answer()}
        {#if shown}
          <p data-testid="trade-headline"><Md text={verdictLess(shown)} {ctx} /></p>
        {:else}
          <p>Compare both starting lineups against keeping the same rosters.</p>
        {/if}
      {/snippet}
      {#snippet aside()}
        <!-- the window: which weeks the trade is priced over, and why -->
        {#if !ui.next}<div class="wide:w-[26rem]">
          <WindowControl current={win} span={shown?.window === win ? shown.span : null} onpick={(w) => setParams({ window: w === "next4" ? null : w })} />
        </div>{/if}
      {/snippet}
    </ScreenHead>

    <!-- the deadline: always visible once known; the result is then a simulation -->
    {#if deadline?.passed && ui.next}
      <!-- ---- UX-1: said once, here -->
      <p class="text-sm font-semibold text-warn" role="status" data-testid="deadline-notice">The trade deadline passed in week {deadline.week}: anything you try here is a simulation.</p>
    {:else if deadline?.passed}
      <div class="ll-warning flex flex-wrap items-center justify-between gap-x-4 gap-y-1" role="status" data-testid="deadline-notice">
        <span class="text-warn"><strong>Trade deadline passed in Week {deadline.week}.</strong> {deadlineWords(deadline, "calc").split(". ")[1]}</span>
        <span class="ll-label text-warn" data-testid="simulation-only">Simulation only</span>
      </div>
    {/if}

    <div class="grid gap-gap wide:grid-cols-[5fr_7fr] wide:items-start" data-testid="trade-layout">
      <!-- ---- the editor: the partner, both sides of the package, the fit -->
      <Card title="Your trade" testid="trade-editor">
        {#snippet action()}
          {#if give.length || getIds.length}
            <button type="button" class="ll-link font-semibold" onclick={clearAll} data-testid="clear-all">Clear all</button>
          {/if}
        {/snippet}
        <div class="space-y-5">
          <label class="block">
            <span class="ll-label block pb-1.5">Trade partner</span>
            <select class="ll-input min-h-11 w-full" value={partner === null ? "" : String(partner)} onchange={(e) => pickPartner(e.currentTarget.value)} data-testid="partner">
              {#each others as r (r.roster_id)}<option value={String(r.roster_id)}>{r.team_name}{r.manager_name ? ` (${r.manager_name})` : ""}</option>{/each}
            </select>
          </label>
          {#if partnerNotice}<p class="text-sm text-ink-2" role="status" data-testid="partner-notice">{partnerNotice}</p>{/if}

          {#each [["give", give, myPlayers, "You give", "Choose a player to give"], ["get", getIds, theirPlayers, "You get", "Choose a player to receive"]] as [side, picked, rows, label, placeholder] (side)}
            {@const s = side as "give" | "get"}
            {@const keys = picked as string[]}
            {@const list = rows as TeamRosterRow[]}
            <section class="space-y-2" data-testid={`side-${s}`}>
              <div class="flex items-center justify-between gap-3">
                <h3 class="ll-label">{label}</h3>
                <button type="button" class="ll-control min-h-10 px-3 text-sm" onclick={(e) => openPicker(s, e)} disabled={!list.length} data-testid={`add-${s}`}>+ Add player</button>
              </div>
              {#if keys.length}
                <ul class="flex flex-wrap gap-2" data-testid={`picked-${s}`}>
                  {#each keys as k (k)}
                    {@const r = rowOf(s, k)}
                    <li class="inline-flex min-h-11 max-w-full items-center gap-2 rounded-md border border-line bg-raised py-1 pr-1 pl-2" data-testid={`chip-${s}`} data-id={k}>
                      {#if r}<PosBadge pos={r.position} />{/if}
                      <span class="min-w-0 truncate text-base font-semibold" data-testid="chip-name">{nameOf(s, k)}</span>
                      {#if r?.team && r.position !== "DEF"}<span class="text-xs text-ink-3">{r.team}</span>{/if}
                      {#if list.length && !r}<span class="text-xs text-bad">(not on this roster)</span>{/if}
                      <button type="button" class="grid h-9 w-9 shrink-0 place-items-center rounded-sm text-ink-2 hover:bg-page hover:text-ink" aria-label={`Remove ${nameOf(s, k)}`} onclick={() => drop(s, k)} data-testid="chip-remove">×</button>
                    </li>
                  {/each}
                </ul>
              {:else}
                <button type="button" class="flex min-h-12 w-full items-center rounded-md border border-dashed border-line-strong px-3 text-left text-base text-ink-2 hover:border-accent hover:text-ink" onclick={(e) => openPicker(s, e)} disabled={!list.length} data-testid={`empty-${s}`}>{placeholder}</button>
              {/if}
            </section>
          {/each}

          <!-- the fit: roster limits and what must go (from the answer), the platform never written to -->
          {#if fitNotes}
            {#if fitNotes.length}
              <ul class="space-y-1 text-sm text-warn" data-testid="fit-line">
                {#each fitNotes as n, i (i)}<li class="flex gap-2"><span aria-hidden="true">!</span><span>{n}</span></li>{/each}
              </ul>
            {:else}
              <p class="flex items-center gap-2 text-sm text-insight" data-testid="fit-line"><span aria-hidden="true">✓</span>Both rosters fit. No drops needed.</p>
            {/if}
          {/if}
          <p class="text-sm text-ink-3">Changes here never update {platformName}.</p>
        </div>
      </Card>

      <!-- ---- the result: one region, the last answer kept while the next one is asked -->
      <div class="min-h-[18rem] space-y-4" aria-live="polite" aria-busy={evaluating} data-testid="trade-result-region">
        {#if ui.next}<WindowControl current={win} span={shown?.window === win ? shown.span : null} onpick={(w) => setParams({ window: w === "next4" ? null : w })} />{/if}<!-- UX-1: the picks first, then the weeks they are priced over -->
        {#if !give.length || !getIds.length}
          <Card testid="trade-result-empty" class="min-h-[18rem]">
            <p class="ll-label">Projected starter points{span ? ` · ${span}` : ""}</p>
            <p class="mt-3 text-lg leading-snug text-ink-2" data-testid="tick-both">
              {#if !give.length && !getIds.length}Add at least one player on each side: the result compares both starting lineups against keeping the rosters as they are.
              {:else if !give.length}Add a player you give: the result then compares both starting lineups.
              {:else}Add a player you get from {teamName(partner)}: the result then compares both starting lineups.{/if}
            </p>
          </Card>
        {:else if unavailable.length}
          <!-- IE-0: an asset the analysis cannot use is named, with why, and there is no verdict (never a silent one-for-one) -->
          <div class="ll-error space-y-2" role="alert" data-testid="unavailable">
            {#each unavailable as u (u.side + u.key)}
              <p class="flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="unavailable-row" data-key={u.key}>
                <span>Can't analyse <strong>{u.name ?? u.key}</strong> ({u.side === "give" ? "you give" : "you get"}): {u.why}.</span>
                <button type="button" class="ll-control min-h-10 px-3 text-sm" onclick={() => drop(u.side, u.key)} data-testid="unavailable-remove">Take out of the trade</button>
              </p>
            {/each}
            <p class="text-sm">No verdict until every player in the trade can be analysed.</p>
          </div>
        {:else if evalError}
          <p class="ll-error" data-testid="eval-error">{evalError} Your picks are kept: change one, or try again.</p>
        {:else if !shown}
          <Card testid="evaluating" class="min-h-[18rem]">
            <p class="ll-label">Projected starter points</p>
            <div class="mt-3 space-y-3" aria-label="Re-solving both lineups"><div class="ll-skel h-7 w-2/3"></div><div class="grid grid-cols-2 gap-3"><div class="ll-skel h-20"></div><div class="ll-skel h-20"></div></div><div class="ll-skel h-5 w-1/2"></div></div>
          </Card>
        {:else if !shown.decision}
          <p class="ll-error" data-testid="eval-error">This answer has no verdict: ask again.</p>
        {:else}
          {@const r = shown}
          {@const d = shown.decision}
          {@const pub = publishedWords(r.provenance?.words)}
          {@const plaus = r.card?.plausibility ?? null}
          <Card testid="trade-result">
            <div data-testid="dial-row" {@attach watchDial}>
              <p class="ll-label">Projected starter points · {d.span}</p>
              <p class="mt-2 text-xl leading-snug font-bold text-ink" data-testid="verdict">{d.verdict}</p>
              <div class="mt-4 grid gap-3 wide:grid-cols-[minmax(0,1fr)_11rem] wide:items-start">
                <div class="min-w-0">
                  <div class="grid grid-cols-2 gap-3" data-testid="fit-tiles">
                    <StatTile label="You · this week" value={s1(d.mine.gain_week)} caption={`${f2(d.mine.before.this_week)} → ${f2(d.mine.after.this_week)}`} size="sm" />
                    <StatTile label={d.window === "week" ? `You · ${d.span}` : `You · ${d.span} in total`} value={s1(d.mine.gain_window)} caption={`${f1(d.mine.before.window)} → ${f1(d.mine.after.window)}`} size="sm" />
                    <StatTile label={`${r.partner_team} · this week`} value={s1(d.theirs.gain_week)} caption={`${f2(d.theirs.before.this_week)} → ${f2(d.theirs.after.this_week)}`} size="sm" />
                    <StatTile label={d.window === "week" ? `${r.partner_team} · ${d.span}` : `${r.partner_team} · ${d.span} in total`} value={s1(d.theirs.gain_window)} caption={`${f1(d.theirs.before.window)} → ${f1(d.theirs.after.window)}`} size="sm" />
                  </div>
                  {#if d.unfilled.mine.before && d.unfilled.mine.after && (Math.abs(d.mine.before.this_week - d.unfilled.mine.before.this_week) >= 0.005 || Math.abs(d.mine.after.this_week - d.unfilled.mine.after.this_week) >= 0.005)}
                    <!-- IT-1: which total the tiles are (with the assumed pickups), the roster-only total other screens show beside it -->
                    <p class="mt-2 text-sm text-ink-2" data-testid="tile-totals">Totals with the assumed pickups for empty slots; your roster alone, as My Week's Team screen shows it: {f2(d.unfilled.mine.before.this_week)} → {f2(d.unfilled.mine.after.this_week)} this week.</p>
                  {/if}
                </div>
                <Dial score={d.dial.score} label={d.dial.label} caption={d.dial.caption} need={d.dial.need ?? null} you={d.dial.you} youLabel={`You · ${d.span}`} busy={evaluating} /><!-- IR-2: the decision's dial -->
              </div>
            </div>

            <!-- the best claim beside the trade's advantage: the same weeks, the same basis -->
            {#if claim}
              <div class="mt-4 rounded-md border border-line bg-raised p-4" data-testid="best-claim">
                <div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <span class="ll-label">{claim.kind === "stand_pat" ? "Your best alternative" : "Your best waiver alternative"}</span>
                  <strong class="tabnum text-lg text-ink">{s1(claim.gain)} pts</strong>
                </div>
                <p class="mt-1 text-sm text-ink-2">{claim.words} {claim.availability}</p>
                <p class="mt-1 text-sm font-semibold {claim.beyond > 0.05 ? 'text-ink' : 'text-warn'}" data-testid="claim-vs-trade">
                  {#if claim.beyond > 0.05}The trade adds {f1(claim.beyond)} more points than the claim.{:else if claim.beyond < -0.05}The claim gives {f1(-claim.beyond)} more points than the trade.{:else}The trade and the claim give the same points.{/if}
                </p>
              </div>
            {/if}

            <p class="mt-4 text-sm text-ink-2" data-testid="basis"><span class="font-semibold text-ink">{d.basis_label}.</span> {d.basis_words}</p>
            <!-- ---- IZ-2: three things kept apart, by name, each with its unit (lineup points · market price with its source
                 and date · plausibility); a low lineup value is a number of points, never "free" -->
            <dl class="mt-2 space-y-1 text-sm leading-snug" data-testid="three-apart">
              <div data-testid="apart-lineup"><dt class="inline font-semibold text-ink">Lineup points</dt> <dd class="inline text-ink-2">(your best lineup each week): you {s1(d.mine.gain_window)}{d.window === "week" ? ` in ${d.span}` : ` over ${d.span} (${s1(d.mine.gain_week)} this week)`}; {r.partner_team} {s1(d.theirs.gain_window)}{d.window === "week" ? "" : ` (${s1(d.theirs.gain_week)} this week)`}.</dd></div>
              <div data-testid="apart-market"><dt class="inline font-semibold text-ink">Market price</dt> <dd class="inline text-ink-2">(season value above replacement, in season points): you give {r.market.give ?? "—"}, you get {r.market.get ?? "—"}. From our own rest-of-season projections{pub ? `, data published ${pub}` : ""}.</dd></div>
              {#if r.dynasty && r.dynasty.give !== null}<div data-testid="apart-dynasty"><dt class="inline font-semibold text-ink">Dynasty value</dt> <dd class="inline text-ink-2">(the dynasty market's long-run price, {r.dynasty.flavour_words}, not part of the verdict): you give {r.dynasty.give?.toLocaleString()}, you get {r.dynasty.get?.toLocaleString()}. {r.dynasty.source.name}, from FantasyPros, {r.dynasty.source.date_words ?? ""}.</dd></div>{/if}<!-- ---- DY-4 -->
              {#if plaus}<div data-testid="apart-plausibility"><dt class="inline font-semibold text-ink">Plausibility</dt> <dd class="inline text-ink-2"><span data-testid="five-plausibility">{plaus.label}</span>{plaus.reasons.length ? `: ${plaus.reasons[0]}` : ""}.</dd></div>{/if}
            </dl>
            <p class="mt-3 text-base leading-snug {d.recommendation.credible ? 'text-good' : 'text-ink'}" data-testid="recommendation"><span class="font-semibold">{d.recommendation.label}:</span> {d.recommendation.words.replace(`${d.recommendation.label}: `, "")}</p>
            {#if deadline?.passed && !ui.next}<p class="mt-1 text-sm text-warn" data-testid="simulation-note">Simulation only: the deadline has passed, so no deal can be submitted this season.</p>{/if}
            <div class="mt-2"><ProvenanceLine p={r.provenance} caveats={r.caveats} testid="trade-provenance" /></div><!-- ---- IR-4: beta, what is verified, the starter caveats -->
            {#if r.sanity}
              <p class="mt-2 rounded-md bg-warn-soft p-2 text-sm text-ink" data-testid="sanity">We would not suggest this one: {r.sanity}.</p>
            {/if}
          </Card>

          <!-- ---- the evidence, behind three disclosures (IZ-2's five questions split over the first two; the arithmetic third) -->
          <div class="space-y-3" data-testid="trade-story">
            <Expander title="Who changes slots?" caption={`Week ${d.this_week ?? r.week}${d.strip.weeks.length > 1 ? " and weekly totals" : ""}`} testid="lineups-x">
              <div class="space-y-5">
                <dl class="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-2 gap-y-1 text-base" data-testid="trade-assets">
                  <dt class="font-semibold text-ink-2">You give</dt>
                  <dd class="min-w-0">{#each r.give as p, i (p.sleeper_id)}{i ? ", " : ""}<strong>{p.player_name}</strong> <span class="text-sm text-ink-2">({posOf(p)})</span>{/each}</dd>
                  <dt class="font-semibold text-ink-2">You get</dt>
                  <dd class="min-w-0">{#each r.get as p, i (p.sleeper_id)}{i ? ", " : ""}<strong>{p.player_name}</strong> <span class="text-sm text-ink-2">({posOf(p)})</span>{/each}</dd>
                </dl>
                <TradeFive {r} {ctx} mineRows={mine?.roster ?? []} theirRows={theirs?.roster ?? []} only={[1, 2]} />
                {#if r.lineups}
                  <div class="grid grid-cols-1 gap-3" data-testid="lineups">
                    {@render lineup(r.lineups.mine, "Your lineup", r.week)}
                    <Expander title={`${r.partner_team}'s lineup, week ${r.week}`} testid="lineup-theirs">
                      {@render lineup(r.lineups.theirs, `${r.partner_team}'s lineup`, r.week)}
                    </Expander>
                  </div>
                {/if}
              </div>
            </Expander>
            <Expander title="Depth, risk and market value" caption="Roster cost, the other ways there, what could change the answer" testid="depth-x">
              <div class="space-y-5">
                <TradeFive {r} {ctx} mineRows={mine?.roster ?? []} theirRows={theirs?.roster ?? []} only={[3, 4, 5]} />
                <Expander title={d.unfilled.label} testid="unfilled">
                  <p class="text-base leading-snug" data-testid="unfilled-words">{d.unfilled.words}</p>
                </Expander>
              </div>
            </Expander>
            <Expander title="How this was calculated" caption={[r.provenance?.model_version ? `Model ${r.provenance.model_version}` : null, pub ? `data published ${pub}` : null].filter(Boolean).join(" · ") || null} testid="why">
              {#if verdictLess(r)}<p class="mb-3 text-base leading-snug" data-testid="why-headline"><Md text={verdictLess(r)} {ctx} /></p>{/if}
              <Card testid="trade-details">
                <div class="grid gap-4 wide:grid-cols-2">
                  <div data-testid="market">
                    <div class="ll-label mb-2">{r.values?.season_value.label ?? "Projected value above available replacements"}</div><!-- IF-2 -->
                    <div class="space-y-2">
                      <Bar label="You give" value={r.market.give} max={mmax} display={fmt.whole(r.market.give)} color="var(--ll-div-hot)" />
                      <Bar label="You get" value={r.market.get} max={mmax} display={fmt.whole(r.market.get)} />
                    </div>
                    {#if r.values?.season_value.words}<p class="mt-2 text-sm text-ink-2" data-testid="season-value-words">{r.values.season_value.words} The fairness test.</p>
                    {:else if r.market.words}<p class="mt-2 text-sm text-ink-2"><Md text={r.market.words} {ctx} /></p>{/if}<!-- IF-2 -->
                  </div>
                  {#if r.dynasty}
                    <!-- ---- DY-4: the dynasty market (DynastyProcess, from FantasyPros) beside our season value, never blended -->
                    <div data-testid="dynasty">
                      <div class="ll-label mb-2">Dynasty value · {r.dynasty.flavour_words}</div>
                      {#if r.dynasty.give !== null && r.dynasty.get !== null}
                        <div class="space-y-2">
                          <Bar label="You give" value={r.dynasty.give} max={Math.max(1, r.dynasty.give, r.dynasty.get)} display={r.dynasty.give.toLocaleString()} color="var(--ll-div-hot)" />
                          <Bar label="You get" value={r.dynasty.get} max={Math.max(1, r.dynasty.give, r.dynasty.get)} display={r.dynasty.get.toLocaleString()} />
                        </div>
                      {/if}
                      <p class="mt-2 text-sm text-ink-2" data-testid="dynasty-words">{r.dynasty.words}</p>
                    </div>
                  {/if}
                  {#if r.ros}
                    <div data-testid="ros">
                      <div class="ll-label mb-2">{r.values?.ros_points.label ?? "Rest of season"}{r.ros.window ? ` · ${r.ros.window}` : ""}</div><!-- IF-2 -->
                      <div class="space-y-2">
                        <Bar label="You give" value={r.ros.give} max={rmax} display={fmt.whole(r.ros.give)} color="var(--ll-div-hot)" />
                        <Bar label="You get" value={r.ros.get} max={rmax} display={fmt.whole(r.ros.get)} />
                      </div>
                      <p class="mt-2 text-sm text-ink-2">
                        All positions added up — not a fairness test: a kicker's points and a receiver's count the same here, and a free agent could replace either. The fairness test is the season value above replacement.<!-- IF-2 -->
                      </p>
                    </div>
                  {/if}
                </div>
                {#if r.decision?.fit_words}<p class="mt-3 text-sm text-ink-2" data-testid="fit-words"><Md text={r.decision.fit_words} {ctx} /></p>{/if}
                {#if r.ranks?.words}<p class="mt-3 text-sm text-ink-2" data-testid="rank-change"><Md text={r.ranks.words} {ctx} /></p>{/if}
                {#if r.size_words}<p class="mt-2 text-sm text-ink-2" data-testid="roster-size"><Md text={r.size_words} {ctx} /></p>{/if}
              </Card>
              {#if weekly.length > 1}
                <div class="mt-3" data-testid="weekly">
                  <div class="ll-label mb-1">Week by week ({r.span})</div>
                  <table class="w-full table-fixed text-base" data-testid="weekly-table">
                    <thead>
                      <tr class="text-left text-label font-semibold tracking-[0.08em] text-ink-3 uppercase">
                        <th class="w-12 py-1">Week</th><th class="py-1 text-right">You now</th><th class="py-1 text-right">You after</th><th class="py-1 text-right">Them now</th><th class="py-1 text-right">Them after</th>
                      </tr>
                    </thead>
                    <tbody>
                      {#each weekly as w (w.week)}
                        <tr class="border-t border-line">
                          <td class="py-1.5">{w.week}</td><td class="tabnum text-right">{f1(w.you_before)}</td><td class="tabnum text-right font-semibold">{f1(w.you_after)}</td><td class="tabnum text-right">{f1(w.them_before)}</td><td class="tabnum text-right font-semibold">{f1(w.them_after)}</td>
                        </tr>
                      {/each}
                    </tbody>
                  </table>
                  <p class="mt-2 text-sm text-ink-3">Each week is re-solved on its own: byes, injuries and taxi squads as in that week's lineup, an empty starting slot filled with the best free agent for that week.</p>
                </div>
              {/if}
            </Expander>
            <Expander title="How to read this" testid="howto">
              <div class="text-base leading-snug">
                {@html md(
                  "- **Effect on their starters** is what *their* best lineup gains over the weeks you picked, by our numbers: **Makes their lineup weaker** (it loses points), **About even** (under 2 points), **Improves their lineup** (2 to 6), **Improves it a lot** (more than 6). It describes their lineup, not their answer: we cannot know how another manager rates his players.\n" +
                    "- **You** under it is what *your* best lineup gains over the same weeks: the improvement to your starting lineup, the best lineup each week, added up (+9.5 over weeks 4–7 is in total, not per week).\n" +
                    "- **One basis for every number** (against realistic replacements): an empty starting slot (a bye, a cut, a player traded away) is filled with the best free agent who can play it that week, for both teams, never the same free agent for both. Those pickups are assumed, not sure: another team can add the player first. **If empty slots were left empty** shows the result with nobody added, as an explanation.\n" +
                    `- **The weeks**: ${windowWhy(win, span)} Pick another span above: this week, the next four, the rest of the season (every week to this league's final) or the playoffs.\n` +
                    "- **The answer, in five questions** (in this order, each one sentence first and the detail under it): **1 · What changes in your starters** — the lineup panel: each slot that changes this week, who leaves it (before), who takes it (after) and the points it changes, then the weeks; **2 · What they get** — the same for their lineup, and why they might say no (reasons from the numbers, never a chance that they accept); **3 · What it costs beyond the players named** — who is cut, the bench depth, bye cover and roster spots; **4 · Could you get there another way** — keeping your roster, your best claim and this trade side by side, on one basis; **5 · What could change the answer** — the injury and starter notes on everyone in the trade, how sure the numbers are for their positions, what is missing. A starter who only moves from one numbered slot to another (WR/TE 2 to WR/TE 3) is not a change.\n" +
                    "- **Three things, never mixed**: **lineup points** (what your best lineup gains, week by week), **market price** (season value above replacement, from our rest-of-season projections, with the date they were published) and **plausibility** (whether the offer makes sense for them: a kicker for a starter does not).\n" +
                    "- **Four numbers, never added together** (IF-2): **projected points** (one player, one week), **starter points** (what enters your best legal lineup over the weeks), **backup coverage** (your bench's best lineup) and **season value above replacement** (rest-of-season projected points above the best free agent at the position: the fairness test). **Rest-of-season projected points** with all positions added up are shown for reference only: not a fairness test.\n" +
                    "- **Against your best waiver move**: the same weeks, the same scoring — the best claim (a free agent for an open spot, or for the player you would drop). A trade that does not beat it says so, and names any other reason the numbers give.\n" +
                    "- **Roster size**: if a team gets more players than it gives, it has to cut someone: the player it would miss least, and that loss is in the numbers.\n" +
                    "- Copy the page's link to share a trade: the link opens the same trade, over the same weeks.",
                )}
              </div>
            </Expander>
          </div>
        {/if}
      </div>
    </div>

    <!-- IB-2: the verdict bar — pinned to the top once the dial has scrolled away (fixed: nothing in the flow moves when
         it appears); open on desktop, a tap opens it on a phone -->
    {#if shown?.decision && give.length && getIds.length && !dialInView}
      {@const r = shown}
      {@const d = shown.decision}
      {@const open = barOpen || wideNow}
      <div class="pointer-events-none fixed inset-x-0 top-0 z-30 pt-[env(safe-area-inset-top)]" data-testid="verdict-bar-slot">
        <div class="mx-auto max-w-content px-3">
          <div class="pointer-events-auto rounded-b-lg border border-t-0 border-line-strong bg-surface shadow-lg" data-testid="verdict-bar" aria-live="polite">
            <button type="button" class="flex min-h-12 w-full items-center gap-2 px-3 py-2 text-left text-sm" aria-expanded={open} onclick={() => (barOpen = !barOpen)} data-testid="verdict-bar-toggle">
              <span class="min-w-0 flex-1 truncate font-semibold text-ink" data-testid="verdict-bar-package">{pkgWords}</span>
              <span class="flex shrink-0 items-center gap-1.5" data-testid="dial-chip">
                <strong class={labelTone(d.dial.label)}>{d.dial.label}</strong><!-- IE-1: no 0–100 score; IR-2: the decision's -->
                <span class="ll-label">You</span><strong class="tabnum">{s1(d.dial.you)}</strong>
              </span>
              <span class="chev shrink-0 text-ink-3 wide:hidden {open ? 'rotate-90' : ''}" aria-hidden="true">›</span>
            </button>
            {#if open}
              <div class="max-h-[60vh] overflow-y-auto border-t border-line px-3 pt-2 pb-3" data-testid="verdict-bar-detail">
                <div class="grid grid-cols-2 gap-2 wide:grid-cols-4">
                  <StatTile label="You · this week" value={s1(d.mine.gain_week)} caption={`${f2(d.mine.before.this_week)} → ${f2(d.mine.after.this_week)}`} size="sm" />
                  <StatTile label={`You · ${d.span}`} value={s1(d.mine.gain_window)} caption={`${f1(d.mine.before.window)} → ${f1(d.mine.after.window)}`} size="sm" />
                  <StatTile label={`${r.partner_team} · this week`} value={s1(d.theirs.gain_week)} size="sm" />
                  <StatTile label={`${r.partner_team} · ${d.span}`} value={s1(d.theirs.gain_window)} size="sm" />
                </div>
                <p class="mt-2 text-base leading-snug font-semibold text-ink">{d.verdict}</p>
                <p class="mt-1 text-sm text-ink" data-testid="bar-recommendation">{d.recommendation.label}.</p>
                {#if r.sanity}<p class="mt-1 text-sm text-ink-2">We would not suggest this one: {r.sanity}.</p>{/if}
              </div>
            {/if}
          </div>
        </div>
      </div>
    {/if}

    <!-- the roster pickers (one dialog per side; closed they render nothing visible) -->
    <RosterPicker side="give" open={pickerOpen === "give"} rows={myPlayers} picked={give} teamName={teamName(team)} week={mine?.week ?? null} onclose={closePicker} oncommit={(k) => commitSide("give", k)} />
    <RosterPicker side="get" open={pickerOpen === "get"} rows={theirPlayers} picked={getIds} teamName={teamName(partner)} week={theirs?.week ?? null} onclose={closePicker} oncommit={(k) => commitSide("get", k)} />
  {/if}
</main>
{/if}
<!-- ---- end IN-2 -->
