<script lang="ts">
  import { competing } from "../lib/feed"; // ---- II-4: competing claims
  import { claimsIntro, kickerOf, windowLabel, windowTitle } from "../lib/waiverWords"; // ---- ISAF C2/C3: the window as NFL weeks
  // Waivers (plan G4; app/pages/2_Waiver_Wire.py on GET /api/waivers). IB-2 (Wave I-B): short — the answer first, the
  // three strongest moves (one card each: the move, the lineup gain, one reason, the claim's cost; a drop who starts
  // for you carries the best claim that keeps him), then ONE view at a time behind chips: Help now (this week's lineup
  // gain) · Bye coverage (the next bye the roster cannot cover) · Stashes (the upside stash) · All available (the free
  // agents by position — list on the left, the picked one on the right on desktop). The view and the position are the
  // URL (?view=, ?position=; rewritten in place, no Back step); one answer carries every view, so a chip switches at
  // once. ?add=<sleeper id>[&drop=] (the research pane's "Evaluate add / drop") shows the claim for him first.
  import { get, peek, Unauthorized, decisionPaths, type FreeAgent, type WaiverCard, type Waivers } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { md, withContext } from "../lib/md";
  import { failureOf, type Failure } from "../lib/remote.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import { f1, rangeWords, s1, slotLabel, waiverAnswer, waiverHeadline } from "../lib/decisions";
  import { openPlayer, VIEW_TABS, viewOf } from "../lib/decisions";
  import { restoreScroll, route, setParams } from "../lib/router.svelte";
  import { fmt } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import ProvenanceLine from "../components/provenance/ProvenanceLine.svelte"; // ---- IT-3
  import type { DecisionCaveat, Provenance } from "../lib/api"; // ---- IT-3
  import type { ChangedLine } from "../lib/api"; // ---- JA-4
  import Chips from "../components/Chips.svelte";
  import Expander from "../components/Expander.svelte";
  import ListDetail from "../components/ListDetail.svelte";
  import Md from "../components/Md.svelte";
  import Meter from "../components/Meter.svelte";
  import PlayerCard from "../components/PlayerCard.svelte";
  import PlayerRow from "../components/PlayerRow.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Tabs from "../components/Tabs.svelte";
  import ClaimCard from "./decisions/ClaimCard.svelte";
  import RangeBar from "./decisions/RangeBar.svelte";
  import WaiverTop from "../components/next/WaiverTop.svelte"; // ---- UX-1
  import { ui } from "../lib/ui.svelte";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  let data = $state<Waivers | null>(null);
  // ---- IT-3: provenance and the starter caveats the answer carries since IS-2
  const prov = (d: Waivers | null) => d as (Waivers & { provenance?: Provenance | null; caveats?: DecisionCaveat[] | null }) | null;
  let failure = $state<Failure | null>(null);
  let again = $state(0); // Try again: the fetch below runs anew
  let picked = $state<string | null>(null);

  const ctx = $derived({ league, team });
  const position = $derived((route.current.params.get("position") ?? "ALL").toUpperCase());
  // "in League of Scrubs scoring" (WORDS.md: name the league's scoring); a league the picker does not know: "your league's"
  const scoring = $derived.by(() => {
    const n = options.find((o) => o.league_id === league)?.name;
    return n && n !== "This league" ? `${n} scoring` : "your league's scoring";
  });

  $effect(() => {
    const l = league;
    const t = team;
    const p = position;
    void again;
    failure = null;
    if (t === null) {
      data = null;
      return;
    }
    const path = decisionPaths.waivers(l, t, p);
    const hit = peek<Waivers>(path);
    if (hit) {
      data = hit;
      restoreScroll();
      return;
    }
    if (data && (data.league_id !== l || data.roster_id !== t)) data = null; // another team: no stale answer
    get<Waivers>(path)
      .then((d) => {
        if (league !== l || team !== t || position !== p) return;
        data = d;
        restoreScroll();
      })
      .catch((e) => {
        if (league !== l || team !== t || position !== p) return;
        if (e instanceof Unauthorized) onauth();
        else failure = failureOf(e);
      });
  });

  // ---- IB-2: the three strongest moves, the views
  const top3 = $derived(data?.top3 ?? []);
  const gradedN = $derived(top3.filter((c) => !c.guide).length); // ---- IX-5: kickers and defenses are not counted among the strongest
  const views = $derived(data?.views ?? null);
  // ---- UX-1: the redesign says "hold" once and then opens a list that has someone in it; the address still wins
  const filled = (k: string) => k === "all" || (k === "stash" ? !!views?.stash.count : !!(k === "help" ? views?.help : views?.bye)?.moves.length);
  const fallback = $derived.by(() => {
    const d = data?.default_view ?? "help";
    return !ui.next || filled(d) ? d : (["help", "bye", "stash", "all"] as const).find(filled)!;
  });
  const view = $derived(viewOf(route.current.params.get("view"), fallback));
  // ---- IE-1: the answer is not the first card's move again (the API's `answer`: "The three strongest claims are below …")
  // ---- ISAF C2: nothing worth a roster spot → "Hold your roster" once, the best alternative in one line below
  const hold = $derived(!top3.length && data?.no_worthwhile_move ? data.no_worthwhile_move : null);
  const lead = $derived(
    data
      ? hold
        ? "**Hold your roster.**"
        : top3.length
          ? `**${claimsIntro(top3, data.week ?? 0, data.horizon_last_week ?? data.week ?? 0)}**` /* ---- II-4: the horizon, honest; ISAF C3: NFL weeks */
          : data.answer
            ? `**${data.answer}**`
            : waiverAnswer(data)
      : "",
  );
  // a view's line that only repeats the no-claim answer is not said twice
  const repeats = (line: string | null | undefined) => !!line && !!data && (line === hold?.words || line === data.answer);
  void waiverHeadline; // ---- II-4: IE-1's first-card headline gave way to topIntro
  const rivals = $derived(competing(top3)); // ---- II-4
  const chips = $derived(
    VIEW_TABS.filter((t) => !ui.next || t.key === view || filled(t.key)).map((t) => ({ key: t.key, label: t.key === "stash" && views?.stash.count ? `${t.label} (${views.stash.count})` : t.label })),
  );
  // the research pane's "Evaluate add / drop" (?add=, ?drop=): the claim for him (any view's card, else the paged
  // moves), else the free agent picked in All available
  const focusAdd = $derived(route.current.params.get("add"));
  const focusDrop = $derived(route.current.params.get("drop"));
  const focus = $derived.by<WaiverCard | null>(() => {
    if (!focusAdd || !data) return null;
    const pool = [...top3, ...(views?.help.moves ?? []), ...(views?.bye.moves ?? [])];
    const hit =
      pool.find((c) => c.move.add.sleeper_id === focusAdd && (!focusDrop || c.move.drop?.sleeper_id === focusDrop)) ?? pool.find((c) => c.move.add.sleeper_id === focusAdd);
    if (hit) return hit;
    const m = data.moves.find((x) => x.add.sleeper_id === focusAdd);
    if (!m) return null;
    const cost = m.drop ? `Drop ${m.drop.player_name}.` : "No drop: you have an open roster spot.";
    return { move: m, reason: m.words?.why ?? "", cost, gain: m.horizon_gain, gain_label: span > 1 ? `weeks ${wk}–${last}` : `week ${wk}`, this_week: m.weekly_gain };
  });
  const focusFa = $derived(focusAdd && !focus ? ((data?.free_agents ?? []).find((f) => f.sleeper_id === focusAdd) ?? null) : null);
  // ---- JA-4 (Wave J-A): the news about the players claimed (the three strongest and the one in focus) — asked AFTER the
  // claims show, one small read (`/api/news/players`, the feed's cache); it arrives or it does not, and nothing reads it
  let claimNews = $state<Record<string, ChangedLine[]>>({});
  const claimIds = $derived(
    [...new Set([...top3, ...(focus ? [focus] : [])].map((c) => c.move.add.gsis_id).filter((g): g is string => !!g))].slice(0, 4).sort().join(","),
  );
  $effect(() => {
    const ids = claimIds;
    claimNews = {};
    if (!ids) return;
    get<{ lines: Record<string, ChangedLine[]> }>(`/api/news/players?ids=${encodeURIComponent(ids)}`)
      .then((r) => claimIds === ids && (claimNews = r.lines ?? {}))
      .catch(() => {});
  });
  const newsOf = (c: WaiverCard) => (c.move.add.gsis_id ? (claimNews[c.move.add.gsis_id] ?? null) : null);
  // ---- end JA-4
  $effect(() => {
    if (focusFa) picked = focusFa.gsis_id ?? focusFa.sleeper_id ?? null;
  });
  // a free agent's row: the detail on the right (desktop); on a phone (no room for it) the research pane, when in the build
  function pickFa(f: FreeAgent) {
    picked = f.gsis_id ?? f.sleeper_id ?? null;
    if (typeof matchMedia === "function" && !matchMedia("(min-width: 64rem)").matches)
      openPlayer(f.gsis_id, { from: "waiver", context: { add: f.sleeper_id, name: f.player_name } }, () => {});
  }
  const one = (c: WaiverCard) => `${c.move.add.sleeper_id ?? ""}|${c.move.drop?.sleeper_id ?? ""}`;
  // the lineup line under the answer (it replaces Wave G's four tiles: the screen is short)
  const closest = $derived.by(() => {
    const w = data?.weakest;
    if (!w?.slot) return "";
    const who = w.player?.player_name;
    if (!who) return ` · closest call ${slotLabel(w.slot)}`;
    return w.replacement_name
      ? ` · closest call ${slotLabel(w.slot)}, ${who} over ${w.replacement_name} by ${f1(w.margin)}`
      : ` · closest call ${slotLabel(w.slot)}, ${who} (nobody on the bench can fill in)`;
  });
  // ---- end IB-2
  // UX-1: a player whose game has started cannot help this week: after everyone who still can
  const fas = $derived.by(() => {
    const all = data?.free_agents ?? [];
    return ui.next ? [...all.filter((f) => !f.game_started), ...all.filter((f) => f.game_started)] : all;
  });
  const fa = $derived<FreeAgent | null>(fas.find((f) => (f.gsis_id ?? f.sleeper_id) === picked) ?? fas[0] ?? null);
  const scale = $derived(Math.max(10, ...fas.map((f) => f.p90 ?? f.projection ?? 0)));
  // the free-agent tabs: the positions the league starts (requested of G2: `positions`); else the four, plus K / DEF
  // when the list has them
  const tabs = $derived.by(() => {
    const extra = ["K", "DEF"].filter((p) => fas.some((f) => f.position === p) || position === p);
    const ps = data?.positions?.length ? data.positions : ["QB", "RB", "WR", "TE", ...extra];
    return ["ALL", ...ps].map((p) => ({ key: p, label: p === "ALL" ? "All" : p }));
  });
  const wk = $derived(data?.week ?? 0);
  const last = $derived(data?.horizon_last_week ?? wk);
  const span = $derived(last - wk + 1);
  // ---- ISAF C2: before any recommendation — when claims process, when players lock, how long a dropped player stays
  // on waivers, and what this roster can claim with (an open spot or a drop; MFL's balance / order when sent)
  const dl = $derived(data?.deadline ?? null);
  const spots = $derived(top3[0]?.move.open_roster_spots ?? data?.moves?.[0]?.open_roster_spots ?? null);
  const claimWith = $derived.by(() => {
    const bits: string[] = [];
    if (spots != null) bits.push(spots > 0 ? `${spots} open roster spot${spots === 1 ? "" : "s"}` : "roster full: each claim needs a drop");
    // an MFL league's Claims row already reads MFL's line, which names the balance / the place in the order: once
    const claimsLine = dl && !dl.runs_words && dl.platform === "mfl" ? (dl.words ?? "") : "";
    if (dl?.budget_left != null && !claimsLine.includes("blind-bid balance")) bits.push(`$${dl.budget_left} blind-bid budget left`);
    if (dl?.waiver_order != null && !claimsLine.includes("in the waiver order")) bits.push(`waiver order #${dl.waiver_order}`);
    return bits.join(" · ");
  });

  // 2_Waiver_Wire.py's "How to read this", the screen's own words
  const HOWTO =
    "- **What a claim is worth**: we try every free agent against every player you could drop, rebuild your best lineup each time, and show how many points it adds. Same projections and same lineup as the rest of the app.\n" +
    "- **This week** (the big number on a card) is what the claim adds to this week's starters; **in total** adds up this week and the next three, so covering a bye counts, and so do the games the dropped player would have started. It is a total over the weeks, not a number per week.\n" +
    "- **Each claim is weighed on its own** against your roster as it is: two claims do not simply add up (each may need its own drop, and two claims for the same spot help only once). **Instead of …** marks a claim for the same spot as one above.\n" +
    // ---- IG-3: the drop is the cheapest by its cost (IF-1), for the claims and the stashes alike
    "- **Who to drop**: the cheapest drop — the most of what dropping him costs your lineup over those four weeks, his worth as a backup, his later starts and his season points above the best free agent at his position. We never suggest dropping someone we have no projection for yet: unknown is not zero.\n" +
    "- **When claims run** (the line under the title): from your league's own settings on Sleeper, or MFL's waiver type (MFL does not share the time: see MFL). Players lock at their own kickoff.\n" +
    "- **Only the next four weeks count.** In a dynasty league, a young player's future is not in these numbers: look twice before dropping one.\n" +
    "- **Free agents** are ranked by this week's projection in your league's scoring. **Typical range** (the middle 50% of outcomes) is the band half his weeks land in; the thin line runs from the low-end to the high-end outcome (8 weeks in 10); the tick is the projection. **Rest of season** adds up every week left to your league's final.\n" +
    "- **The moves first** are the claims that add the most to your lineup over the next 4 weeks, one per position (two defenses compete for one spot). **Help now** lists the claims that raise this week's lineup; **Bye coverage** the next week a bye leaves a starting spot empty that your bench cannot fill; **Stashes** the upside stash; **All available** every free agent.\n" +
    "- **Before you drop a starter**: when the drop starts for you this week or next, the card says so and shows the best claim that keeps him (its drop sits), or says none does.\n" +
    "- **Upside stash**: a free agent whose role grew in his last one to three games (more snaps, targets or carries: a teammate out, a new starter) before his points caught up. **If it holds** is his projection with the bigger role: a what-if, not a forecast. **Lineup gain if it holds** adds up this week and the next three; most stashes add nothing yet, which is why they are stashes, not starters. A stash says **claim** only when, if the role holds, he is worth the roster spot after what the cheapest drop costs; otherwise **watch**.\n" +
    "- **Players scoring below or above their work** are on the Trades screen, next to the trades to ask about."; // ---- IP-3 fix round

  // ---- IS-2: the status block the API sends beside each free agent (null: no word)
  type GateNote = { status: string | null; why: string; sits: boolean; out_indefinitely: boolean; words: string | null };
  const gateNote = (f: FreeAgent): GateNote | null => (f as FreeAgent & { availability?: GateNote | null }).availability ?? null;
  function faContext(f: FreeAgent): string {
    const bits = [rangeWords(f.p25, f.p75, f.p10, f.p90), f.ros_points != null ? `rest of season ${fmt.whole(f.ros_points)}` : null];
    // ---- IS-2: the one definition's status with its source and date ("Out (ankle) · Sleeper, Oct 7"), and why his week is 0
    const gate = gateNote(f);
    if (gate) bits.unshift(gate.sits && gate.words ? `${gate.why}. ${gate.words}` : gate.why);
    else if (f.injury_status) bits.unshift(f.injury_status);
    if (f.game_started) bits.unshift("His game has started: no help this week");
    return bits.filter(Boolean).join(" · ");
  }
</script>

<main class="space-y-4" data-testid="waivers">
  {#if ui.next && (team === null || failure || !data)}<ScreenHead title="Waivers" />{/if}<!-- UX-1: the page says what it is while it loads -->
  {#if team === null}
    <p class="ll-empty" data-testid="pick-team-first">Pick your team above: this screen then opens with the claims that improve that roster's lineup, each with the player to drop.</p>
  {:else if failure}
    <div data-testid="error"><ErrorCard {failure} onretry={() => again++} /></div>
  {:else if !data}
    <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span>
      <div class="ll-skel h-24"></div>
      <div class="ll-skel h-48"></div>
    </div>
  {:else if data.week == null}
    <!-- the league's final is played (or the season is over): the API's sentence, no claims -->
    <h1 class="ll-display text-2xl leading-tight text-ink wide:text-3xl">Waivers</h1>
    <p class="ll-empty" data-testid="waivers-over">{data.notice ?? "No waiver claims left."}</p>
  {:else}
    {#if ui.next}
      <!-- ---- UX-1: the claim (or the hold) first, once; when it can be made beside it -->
      <WaiverTop {data} {ctx} {hold} {closest} {scoring} {claimWith} {newsOf} {rivals} focus={focus} />
    {:else}
    <ScreenHead eyebrow={`Waivers · week ${data.week}`} title={`Best claims for ${data.team_name ?? "your team"}`}>
      <!-- ---- ISAF C2: the deadline and what you can claim with come before the recommendation; claims processing,
           player lock and dropped players' waiver days kept apart (IG-3's settings, each on its own row) -->
      {#if dl?.words}
        <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 rounded-md border border-line bg-surface px-3 py-2 text-sm leading-snug" data-testid="waiver-timing">
          <dt class="text-ink-3">{dl.runs_words ? "Claims process" : "Claims"}</dt>
          <dd class="min-w-0 text-ink" data-testid="waiver-deadline">
            {#if dl.runs_words}
              {#if dl.runs_at}<time datetime={dl.runs_at}>{dl.runs_words}</time>{:else}{dl.runs_words}{/if}{dl.kind_words ? ` (${dl.kind_words})` : ""}
            {:else}{dl.words}{/if}
          </dd>
          {#if dl.runs_words && dl.lock}
            <dt class="text-ink-3">Players lock</dt>
            <dd class="min-w-0 text-ink" data-testid="waiver-lock">at their own kickoff · next game <time datetime={dl.lock.kickoff}>{dl.lock.words}</time></dd>
          {/if}
          {#if dl.platform === "sleeper" && dl.clear_days != null && dl.clear_days > 0}
            <dt class="text-ink-3">Dropped players</dt>
            <dd class="min-w-0 text-ink" data-testid="waiver-clear">on waivers {dl.clear_days} day{dl.clear_days === 1 ? "" : "s"} before anyone can add them</dd>
          {/if}
          {#if claimWith}
            <dt class="text-ink-3">You claim with</dt>
            <dd class="min-w-0 text-ink" data-testid="waiver-eligibility">{claimWith}</dd>
          {/if}
        </dl>
      {/if}
      <div class="text-base leading-snug text-ink-2" data-testid="answer">
        <p data-testid="waiver-answer"><Md text={lead} {ctx} /></p>
        {#if hold}
          <!-- ---- ISAF C2: the best alternative, one line (net of what the drop costs, as the API sends it) -->
          <p class="mt-1 text-sm leading-snug text-ink-2" data-testid="waiver-hold-alt">
            Best alternative: {#if hold.add}<strong class="text-ink">{hold.add}{hold.drop ? ` for ${hold.drop}` : ""}</strong>&#32;·&#32;{/if}<span class="tabnum">{s1(hold.best_net_week)}</span> this week · <span class="tabnum">{s1(hold.best_net_horizon)}</span> over {last > wk ? "the " : ""}{windowLabel(wk, last)}, after what the drop costs — not worth the roster spot.
          </p>
        {/if}
      </div>
      <p class="text-sm text-ink-3" data-testid="waiver-lineup">
        Your lineup this week: <strong class="tabnum text-ink">{f1(data.lineup_value)}</strong> in {scoring}{closest}.
      </p>
    </ScreenHead>
    {/if}

    {#if data.inputs_current === false || data.on_current_lineup === false}
      <p class="rounded-lg bg-warn-soft p-3 text-sm text-ink" data-testid="stale">
        These claims were computed before the latest {data.inputs_current === false ? "rosters or injury reports" : "lineup"}: a player may already be gone. They refresh with the nightly update.
      </p>
    {/if}

    {#if focus && !ui.next}
      <!-- the research pane's "Evaluate add / drop" (?add=): the claim for him, first -->
      <section class="space-y-2" data-testid="claim-focus">
        <h2 class="ll-label">The claim you asked about</h2>
        <ClaimCard card={focus} {ctx} focus testid="claim-focused" news={newsOf(focus)} week={wk} {last} />
      </section>
    {:else if focusFa}
      <p class="rounded-lg bg-raised p-3 text-sm text-ink" data-testid="claim-focus">
        Claiming <strong>{focusFa.player_name}</strong> does not raise your lineup over {span > 1 ? `the ${windowLabel(wk, last)}` : `week ${wk}`}: every player you could drop is worth more to it. He is picked in All available.
      </p>
    {/if}

    {#if top3.length && !ui.next}
      <section class="space-y-2" data-testid="top3">
        <!-- ---- IX-5: a kicker or defense is never counted among the strongest (judged on this week, a rough guide, last) -->
        <h2 class="text-xl font-bold">{gradedN === 0 ? "This week's kicker and defense claims" : gradedN === 1 ? "The strongest move" : `The ${gradedN === 2 ? "two" : "three"} strongest moves`}</h2>
        <div class="grid grid-cols-1 gap-3 wide:grid-cols-2 wide:gap-gap min-[90rem]:grid-cols-3">
          {#each top3 as c, i (`${one(c)}#${i}`)}
            <!-- ---- II-4: the horizon on each claim (helps this week / covers a bye / helps later / upside stash) -->
            {@const h = kickerOf(c, data.week ?? 0)}<!-- ISAF C2: the gain is said once, in the card's tiles -->
            <!-- the redesign: the horizon is the card's context line ("01 / HELPS THIS WEEK") -->
            <div data-testid="top-move-wrap">
              <ClaimCard card={c} {ctx} rank={i + 1} testid="top-move" news={newsOf(c)} kicker={h.label} kickerKey={h.key} kickerTestid="top-move-horizon" week={wk} {last} />
            </div>
          {/each}
        </div>
        {#each rivals as r, i (i)}<p class="text-sm leading-snug font-semibold text-ink" data-testid="top-compete">{r}</p>{/each}<!-- II-4 -->
        {#if data.not_additive}<p class="text-sm leading-snug text-ink-2" data-testid="not-additive">{data.not_additive}</p>{/if}<!-- IE-1 -->
        <!-- ---- IT-3: what the numbers are and what has been checked; a claim on a quarterback whose starter is unclear or disputed says so -->
        <ProvenanceLine p={prov(data)?.provenance} caveats={prov(data)?.caveats} testid="waivers-provenance" />
      </section>
    {/if}

    <!-- one view at a time (default: Help now, or Bye coverage when nothing helps this week) -->
    {#if chips.length > 1 || !ui.next}<Chips items={chips} current={view} onpick={(v) => setParams({ view: v === fallback ? null : v })} label="View" testid="views" />{/if}

    {#if view === "help" || view === "bye"}
      {@const v = view === "help" ? views?.help : views?.bye}
      <section class="space-y-2" data-testid={`view-${view}`}>
        {#if v?.line && !(repeats(v.line) && !v.moves.length) && !(ui.next && view === "help" && !v.moves.length)}<p class="text-base leading-snug text-ink-2" data-testid="view-line"><Md text={v.line} {ctx} /></p>{/if}<!-- ISAF C2: not the answer twice -->
        {#if v?.moves.length}
          <Card pad={false}>
            <ul class="divide-y divide-line" data-testid="view-list">
              {#each v.moves as c, ix (`${one(c)}#${ix}`)}<li><ClaimCard card={c} {ctx} compact testid="view-move" week={wk} {last} /></li>{/each}
            </ul>
          </Card>
        {:else if !views}
          <p class="ll-empty"><Md text={waiverAnswer(data)} {ctx} /></p>
        {/if}
      </section>
    {:else if view === "stash"}
      <!-- H1 (Wave H): the upside stash (2_Waiver_Wire.py's third card region) -->
      <section class="space-y-3" data-testid="upside">
        {#if data.upside}
          <p class="text-sm text-ink-3">{data.upside.title}.</p>
          {#if data.upside.stashes.length}
            <div class="grid grid-cols-1 gap-3 wide:grid-cols-3">
              {#each data.upside.stashes.slice(0, 3) as u, ix (`${u.add.sleeper_id ?? u.add.gsis_id}#${ix}`)}
                <Card testid="stash">
                  <PlayerRow
                    player={{ ...u.add, player_name: u.add.player_name ?? "" }}
                    href={u.add.gsis_id ? withContext(`/player/${u.add.gsis_id}`, ctx) : null}
                    pane={{ from: "waiver", context: { add: u.add.sleeper_id, name: u.add.player_name } }} /* II-2: the drawer, with Evaluate add / drop */
                    context={u.change_text ? `${u.change_text} since week ${u.since_week}` : null}
                    value={f1(u.scenario_value)}
                    valueLabel="If it holds"
                    testid="stash-player"
                  />
                  <p class="mt-2 text-base font-semibold leading-snug" data-testid="stash-headline"><Md text={u.headline} {ctx} /></p>
                  <ul class="mt-1 space-y-1 text-sm leading-snug text-ink-2" data-testid="stash-lines">
                    {#each u.lines as line, i (i)}<li><Md text={line} {ctx} /></li>{/each}
                  </ul>
                  <!-- ---- IF-1: a stash is a watchlist — no drop when the drop costs more than the scenario adds -->
                  {#if u.stash_action === "watch" && u.watch_words}
                    <p class="mt-2 rounded-md bg-accent-soft px-3 py-2 text-sm leading-snug text-ink" data-testid="stash-watch">{u.watch_words}</p>
                  {/if}
                  <!-- ---- end IF-1 -->
                  {#if u.holds_horizon_gain != null}
                    <div class="mt-2 grid grid-cols-2 gap-2">
                      <StatTile label="As he is" value={f1(u.base_value)} caption={`week ${wk}`} size="sm" />
                      <StatTile label="Lineup gain if it holds" value={s1(u.holds_horizon_gain)} caption={span > 1 ? windowTitle(wk, last) : `week ${wk}`} size="sm" />
                    </div>
                  {/if}
                </Card>
              {/each}
            </div>
            {#if data.upside.stashes.length > 3}
              <p class="text-sm text-ink-3" data-testid="stash-more">{data.upside.stashes.length - 3} more stashes: {data.upside.stashes.slice(3).map((u) => u.add.player_name).join(", ")}.</p>
            {/if}
          {/if}
          {#if data.upside.why}<p class="text-sm leading-snug text-ink-3" data-testid="stash-why">{data.upside.why}</p>{/if}
        {:else}
          <p class="ll-empty">No upside stash this week.</p>
        {/if}
      </section>
    {:else}
      <section class="space-y-3" data-testid="free-agents">
        {#if ui.next}<h2 class="nx-h2">Free agents</h2>{/if}
        <p class="text-sm text-ink-3">Week {wk} projection in {scoring}, with its range</p>
        <Tabs items={tabs} current={position} onpick={(p) => setParams({ position: p === "ALL" ? null : p })} size="sm" label="Position" testid="fa-pos" />
        {#if !fas.length}
          <p class="ll-empty">No free agent at this position has a projection this week.</p>
        {:else}
          <ListDetail>
            {#snippet list()}
              <Card pad={false} testid="fa-list">
                <ul class="divide-y divide-line">
                  {#each fas as f, i (`${f.gsis_id ?? f.sleeper_id ?? ""}#${i}`)}
                    <li>
                      <PlayerRow
                        player={{ ...f, player_name: f.player_name ?? "" }}
                        href={f.gsis_id ? withContext(`/player/${f.gsis_id}`, ctx) : null}
                        pane={{ from: "waiver", context: { add: f.sleeper_id, name: f.player_name } }} /* II-2: the drawer, with Evaluate add / drop */
                        rank={i + 1}
                        context={faContext(f)}
                        value={f1(f.projection)}
                        valueLabel={f.game_started ? "Locked" : `Wk ${wk}`}
                        selected={fa === f}
                        onselect={() => pickFa(f)}
                        testid="fa-row"
                      />
                      <div class="px-3 pb-2 pl-[4.75rem]"><RangeBar value={f.projection} p10={f.p10} p25={f.p25} p75={f.p75} p90={f.p90} max={scale} /></div>
                    </li>
                  {/each}
                </ul>
              </Card>
            {/snippet}
          {#snippet detail()}
            {#if fa}
              <div class="hidden wide:block">
                <PlayerCard
                  player={{ ...fa, player_name: fa.player_name ?? "" }}
                  number={f1(fa.projection)}
                  numberLabel={`Week ${wk}`}
                  context={fa.game_started ? "His game has started: no help this week" : (gateNote(fa)?.why ?? fa.injury_status)}
                  line={[
                    fa.p25 != null && fa.p75 != null ? `Typical range ${Math.round(fa.p25)}–${Math.round(fa.p75)} (the middle 50% of outcomes).` : null,
                    fa.p10 != null && fa.p90 != null ? `A bad week to a good week: ${Math.round(fa.p10)}–${Math.round(fa.p90)} (8 weeks in 10).` : null,
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  href={fa.gsis_id ? withContext(`/player/${fa.gsis_id}`, ctx) : null}
                  pane={{ from: "waiver", context: { add: fa.sleeper_id, name: fa.player_name } }} /* II-2: the drawer, with Evaluate add / drop */
                  testid="fa-detail"
                >
                  {#snippet extra()}
                    <RangeBar value={fa!.projection} p10={fa!.p10} p25={fa!.p25} p75={fa!.p75} p90={fa!.p90} max={scale} />
                    <div class="mt-3 grid grid-cols-3 gap-2">
                      <StatTile label="Rest of season" value={fmt.whole(fa!.ros_points)} caption={fa!.ros_rank_pos ? `${fa!.position}${fa!.ros_rank_pos} in this league` : null} size="sm" />
                      <StatTile label="Points per game" value={f1(fa!.ppg_std)} caption={fa!.games_played != null ? `${fa!.games_played} games` : null} size="sm" />
                      <StatTile
                        label="Expected per game"
                        value={f1(fa!.expected_per_game)}
                        caption={fa!.diff_per_game != null ? `${s1(fa!.diff_per_game)} scored vs his work` : "what his work is worth"}
                        size="sm"
                      />
                    </div>
                    {#if fa!.position !== "QB" && fa!.position !== "K" && fa!.position !== "DEF"}
                      <div class="mt-3 grid grid-cols-2 gap-4">
                        <Meter label="Target share, last 3" value={fa!.target_share_l3} />
                        <Meter label="Snaps, last 3" value={fa!.snap_pct_l3} />
                      </div>
                    {/if}
                  {/snippet}
                </PlayerCard>
              </div>
            {/if}
          {/snippet}
        </ListDetail>
        {/if}
      </section>
    {/if}

    <!-- ---- IL-2 (Wave I-L): every team's adds of this week and last, from the league's moves (MFL's export too) -->
    {#if data.recent_adds}
      {@const ra = data.recent_adds}
      {@const span = ra.weeks.length > 1 ? `weeks ${ra.weeks[0]}–${ra.weeks[ra.weeks.length - 1]}` : `week ${ra.weeks[0]}`}
      <Card title="Recently added in this league" pad={false} testid="recent-adds">
        {#if ra.unavailable}
          <p class="px-4 pb-4 text-base text-ink-2" data-testid="recent-adds-unavailable">{ra.unavailable}.</p>
        {:else if !ra.rows.length}
          <p class="px-4 pb-4 text-base text-ink-2" data-testid="recent-adds-none">No adds in {span}.</p>
        {:else}
          <ul class="divide-y divide-line">
            {#each ra.rows as r, i (i)}
              <li class="flex items-center gap-2 px-3 py-2 {r.mine ? 'bg-accent-soft' : ''}" data-testid="recent-add">
                <span class="min-w-0 flex-1 truncate text-base">
                  {#if r.gsis_id}<a class="ll-name" href={withContext(`/player/${r.gsis_id}`, ctx)}>{r.player_name}</a>{:else}{r.player_name ?? "—"}{/if}
                  <span class="text-sm text-ink-3"> · {r.position ?? "—"}</span>
                </span>
                <span class="shrink-0 text-right text-sm text-ink-2">{r.team_name ?? "—"}{r.mine ? " (you)" : ""} · week {r.week}{r.waiver_bid != null ? ` · $${r.waiver_bid}` : ""}</span>
              </li>
            {/each}
          </ul>
          <p class="px-3 pt-1 pb-2 text-xs text-ink-3" data-testid="recent-adds-note">{ra.total} add{ra.total === 1 ? "" : "s"} in {span}{ra.total > ra.rows.length ? `, the latest ${ra.rows.length} shown` : ""} · {ra.source}</p>
        {/if}
      </Card>
    {/if}
    <!-- ---- end IL-2 -->

    <!-- IA-2: buy low / sell high moved to Trades (they are trades to ask about, not claims) -->
    <p class="text-sm text-ink-3" data-testid="buy-sell-moved">
      Players scoring below or above their work are on <a class="ll-name font-semibold" href={withContext("/trades", ctx)}>Trades ›</a><!-- ---- IP-3 fix round -->
    </p>

    {#if ui.next}<ProvenanceLine p={prov(data)?.provenance} caveats={prov(data)?.caveats} testid="waivers-provenance" />{/if}
    <Expander title="How to read this" testid="howto">
      <div class="text-base leading-snug">{@html md(HOWTO)}</div>
    </Expander>
  {/if}
</main>
