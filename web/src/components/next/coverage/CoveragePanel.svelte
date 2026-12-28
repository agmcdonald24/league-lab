<script lang="ts">
  // UX-1 (docs/UX_OVERHAUL.md § WR vs CB): one receiver and the corner who may be across from him. The football is the
  // public board (GET /api/matchups/board), the same for everyone; the manager's own receivers are a second, private
  // answer that only adds badges, his filter and (from an older server) the raw counts. Everything shown is in the
  // address (`wr cq cg cmine cm`): choosing a receiver is a step Back undoes, a filter rewrites the entry in place.
  import { untrack } from "svelte";
  import { boardIdsPath, boardPath, get, paths, researchPaths, Unauthorized, type BoardRow, type CbMatchups, type MatchupBoard, type PlayerCard } from "../../../lib/api";
  import { badgesOf, CALL_LABEL, callOf, callSentence, flipTo, locationsOf, myDefault, passesFilters, possessive, readCoverage } from "../../../lib/coverage";
  import { withContext } from "../../../lib/md";
  import { allowedRead, cardFits, coverRead, readOf, usageOf, type Phase } from "../../../lib/next/matchupRead";
  import { lastName } from "../../../lib/player-top";
  import { panelFlipped, panelOpened, panelReturned } from "../../../lib/next/events";
  import { openPane } from "../../../lib/pane.svelte";
  import { surname } from "../../../lib/personName";
  import { kickoffWords } from "../../../lib/rbwatch";
  import { isRef } from "../../../lib/refleague";
  import { Remote } from "../../../lib/remote.svelte";
  import { navigate, route, setParams } from "../../../lib/router.svelte";
  import { toCb } from "../../../lib/shapes";
  import { fmt, teamLabel } from "../../../lib/theme";
  import ErrorCard from "../../ErrorCard.svelte";
  import Face from "../Face.svelte";
  import GameHead from "../GameHead.svelte";
  import Icon from "../Icon.svelte";
  import PanelLink from "../PanelLink.svelte";
  import Sheet from "../Sheet.svelte";
  import ReceiverEvidence from "../evidence/ReceiverEvidence.svelte";
  import CoverPanel from "../read/CoverPanel.svelte";
  import RolePanel from "../read/RolePanel.svelte";
  import Stat from "../read/Stat.svelte";
  import Takeaway from "../read/Takeaway.svelte";
  import CornerPanel from "./CornerPanel.svelte";
  import Pairing from "./Pairing.svelte";
  import ReceiverList, { type ReceiverItem } from "./ReceiverList.svelte";
  import TargetSides from "./TargetSides.svelte";

  let { league, team, onauth, week = $bindable(null) }: { league: string; team: number | null; onauth: () => void; week?: number | null } = $props();
  const LIMIT = 25;
  const view = $derived(readCoverage(route.current.params));
  const connected = $derived(!isRef(league) && team !== null);
  const mineOnly = $derived(view.mine && connected);

  // ---- the manager's receivers: never asked for a visitor, and gone the moment the league or the team changes
  const cb = new Remote<CbMatchups>(toCb);
  $effect.pre(() => cb.load(connected ? researchPaths.cb(league, team!) : null, onauth));
  const overlay = $derived(connected ? (cb.data?.matchups ?? []).filter((m) => m.position === "WR") : []);
  const badges = $derived(badgesOf(overlay));
  const cbSettled = $derived(!connected || !!cb.data || !!cb.error);
  const myIds = $derived([...badges.keys()]);

  // ---- the list: one page of every receiver, or all of mine by id. A league that changed never keeps the old rows
  let page = $state({ key: "", offset: 0 });
  const pageKey = $derived(`${league}|${view.q}|${view.game}`);
  const offset = $derived(page.key === pageKey ? page.offset : 0);
  const list = new Remote<MatchupBoard>();
  let listLeague: string | null = null;
  $effect.pre(() => {
    const path = `${boardPath(league, { position: "WR", q: view.q, game: view.game, tone: "", sort: "", offset, limit: LIMIT })}&show=all`;
    list.load(mineOnly ? null : path, onauth, listLeague === league);
    listLeague = league;
  });
  const own = new Remote<MatchupBoard>();
  $effect.pre(() => own.load(myIds.length && (mineOnly || !view.wr) ? boardIdsPath(league, myIds) : null, onauth));
  const ownSettled = $derived(cbSettled && (!myIds.length || !!own.data || !!own.error));

  // ---- who is on screen: the address, else the first choice for this league, which a filter does not move
  let first = $state<{ league: string; id: string } | null>(null); // the top of the list as it first came
  $effect(() => {
    const top = list.data?.rows[0]?.gsis_id;
    if (top && list.data?.league_id === league) untrack(() => first?.league !== league && (first = { league, id: top }));
  });
  const fallback = $derived.by(() => {
    if (!connected) return first?.league === league ? first.id : null;
    if (!ownSettled) return null;
    return myDefault(own.data?.rows ?? [], badges) ?? (first?.league === league ? first.id : null);
  });
  const id = $derived(view.wr ?? fallback);

  // ---- his row: from the lists, else asked for by id, so an address works whatever page he is on. A server that does not
  // know `gsis` answers with its first hundred: the next hundred is asked before he is called missing
  const listed = $derived([...(list.data?.league_id === league ? list.data.rows : []), ...(own.data?.rows ?? [])].find((r) => r.gsis_id === id) ?? null);
  let held = $state.raw<{ key: string; row: BoardRow; from: MatchupBoard } | null>(null); // he stays while the list pages past him
  const key = $derived(`${league}|${id}`);
  const one = new Remote<MatchupBoard>();
  let deeper = $state<{ key: string; offset: number }>({ key: "", offset: 0 });
  $effect.pre(() => {
    const need = id && !listed && held?.key !== key;
    one.load(need ? boardIdsPath(league, [id], deeper.key === key ? deeper.offset : 0) : null, onauth);
  });
  const found = $derived(listed ?? one.data?.rows.find((r) => r.gsis_id === id) ?? null);
  const row = $derived(found ?? (held?.key === key ? held.row : null));
  const source = $derived(listed ? ((list.data?.rows.includes(listed) ? list.data : own.data) ?? null) : one.data);
  $effect(() => {
    if (found && source) held = { key, row: found, from: source };
  });
  const more = $derived(!!one.data && !found && !one.data.gsis && !one.data.not_playing?.some((x) => x.gsis_id === id) && one.data.offset + one.data.limit < one.data.total);
  $effect(() => {
    if (more) deeper = { key, offset: one.data!.offset + one.data!.limit };
  });
  const board = $derived(source ?? (held?.key === key ? held.from : null) ?? list.data ?? own.data ?? one.data);
  $effect(() => {
    if (board?.week != null) week = board.week;
  });

  // why he has no matchup: said by the server, or (an older one) by its own "Not playing" list
  const absent = $derived.by(() => {
    if (!id || row || !one.data || more) return null;
    const a = one.data.absent?.find((x) => x.gsis_id === id);
    const out = one.data.not_playing?.find((x) => x.gsis_id === id);
    const name = a?.player_name ?? out?.player_name ?? null;
    const who = name ?? "This player";
    const wk = one.data.week ? `week ${one.data.week}` : "this week";
    const words =
      a?.why === "bye" ? `${who} is on a bye in ${wk}.`
      : a?.why === "not playing" || out ? `${who} is not expected to play in ${wk}${a?.words || out?.why ? `: ${a?.words ?? out?.why}` : ""}.`
      : a?.why === "position" ? `${who} is not a wide receiver. This view covers wide receivers only.`
      : a?.why === "no team" ? `${who} is not on a team.`
      : `${who} has no receiver matchup in ${wk}.`; // prettier-ignore
    return { name, words, url: a?.headshot_url ?? out?.headshot_url ?? null };
  });

  // ---- the filters
  const askedQ = $derived(view.q); // a string of its own: another filter's change does not undo what is being typed
  let q = $derived(askedQ);
  let timer: ReturnType<typeof setTimeout> | undefined;
  let picker = $state(false);
  // the phone's sheet holds a history entry of its own: what was filtered in it is written again once it is closed
  let typed: Record<string, string | null> = {};
  function filter(u: Record<string, string | null>) {
    if (picker) typed = { ...typed, ...u };
    setParams(u);
  }
  $effect(() => {
    if (picker || !Object.keys(typed).length) return;
    setParams(typed);
    typed = {};
  });
  function onq() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const s = q.trim();
      if (s.length !== 1) filter({ cq: s || null }); // one letter is not a search yet
    }, 250);
  }
  $effect(() => () => clearTimeout(timer));
  function onmine(on: boolean) {
    // "My WR" shows one of mine: a receiver who is not gives way to the first who is
    filter({ cmine: on ? "1" : null, ...(on && view.wr && !badges.has(view.wr) ? { wr: null } : {}) });
  }

  let detail = $state<HTMLElement | null>(null);
  /** A step in history: Back undoes it. The search typed a moment ago goes with it. */
  function pick(gsis: string, updates: Record<string, string | null> = {}) {
    clearTimeout(timer);
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy of the query string
    const p = new URLSearchParams(location.search);
    for (const [k, v] of Object.entries({ cq: q.trim().length > 1 ? q.trim() : null, ...updates, wr: gsis })) {
      if (v) p.set(k, v);
      else p.delete(k);
    }
    const href = `/matchups?${p.toString()}`;
    if (href !== location.pathname + location.search) navigate(href, { keepScroll: true });
    else picker = false;
    if (detail && detail.getBoundingClientRect().top < 0) detail.scrollIntoView({ block: "start" });
  }

  // ---- flip sides
  let flipping = $state<string | null>(null);
  let flipNote = $state<{ key: string; words: string } | null>(null);
  async function flip(r: BoardRow) {
    const from = key;
    flipping = from;
    flipNote = null;
    try {
      const b = await get<MatchupBoard>(`${boardPath(league, { position: "WR", q: "", game: r.game_id, tone: "", sort: "", offset: 0, limit: 100 })}&show=all`);
      if (key !== from) return; // he chose someone else meanwhile
      const to = flipTo(b.rows, r, badges);
      if (!to) return void (flipNote = { key: from, words: `${teamLabel(r.opponent)} has no receiver on this week’s board.` });
      const off = [
        ...(mineOnly && !badges.has(to.gsis_id) ? ["My WR"] : []),
        ...(q.trim() && !passesFilters(to, q, "") ? ["Search"] : []),
        ...(view.game && view.game !== to.game_id ? ["The game filter"] : []),
      ];
      panelFlipped("coverage");
      pick(to.gsis_id, { ...(off.includes("My WR") ? { cmine: null } : {}), ...(off.includes("Search") ? { cq: null } : {}), ...(off.includes("The game filter") ? { cg: null } : {}) });
      if (off.length) flipNote = { key: `${league}|${to.gsis_id}`, words: `${off.join(" and ")} cleared to show ${to.player_name}. Back undoes it.` };
    } catch (e) {
      if (e instanceof Unauthorized) onauth();
      else if (key === from) flipNote = { key: from, words: "The other side did not load. Try again." };
    } finally {
      if (flipping === from) flipping = null;
    }
  }

  // ---- what is said about him
  const mine = $derived(row ? (overlay.find((m) => m.gsis_id === row.gsis_id) ?? null) : null);
  const at = $derived(row && board ? locationsOf(row, board.season, board.week, mine) : null);
  const kind = $derived(row ? callOf(row) : "none");
  const sentence = $derived(row && at ? callSentence(row, at) : "");
  // MR-1: his usage and the roster call come from his own card, asked for him alone; the board's row is on screen before it
  const his = new Remote<PlayerCard>();
  const hisId = $derived(row?.gsis_id ?? null);
  $effect.pre(() => his.load(hisId ? paths.player(hisId, league, team) : null, onauth));
  const fits = $derived(row && board && cardFits(his.data, { season: board.season, week: board.week, opponent: row.opponent }) ? his.data : null);
  const phase = $derived<Phase>(row?.game_state === "final" ? "final" : row?.game_state === "started" || fits?.locked ? "started" : "open");
  const cover = $derived(row ? coverRead(row) : null);
  const usage = $derived(usageOf(fits, board?.week ?? null));
  // a card that answers for another week or game is no failure: the read says there is nothing to compare
  const read = $derived.by(() => {
    if (!row || !cover || !his.data) return null;
    const card = fits ?? { ...his.data, evidence: null, decision: null };
    return readOf({ name: row.player_name, position: "WR", card, week: board?.week ?? null, phase, limit: cover.limit });
  });
  let corner = $state<number | null>(null);
  let how = $state(false);
  const compareHref = $derived(row ? withContext(`/compare?mode=research&position=WR&a=${encodeURIComponent(row.gsis_id)}`, { league, team }) : "");
  const card = (r: { gsis_id: string; player_name: string | null }) => openPane(r.gsis_id, { from: "list", context: { name: r.player_name } });

  // ---- the list's rows
  const STATE = { final: "Final", started: "Started" } as const;
  const item = (r: BoardRow): ReceiverItem => ({
    id: r.gsis_id, name: r.player_name, url: r.headshot_url, team: r.team, badge: badges.get(r.gsis_id) ?? null,
    line: `${teamLabel(r.team)} ${r.is_home === false ? "at" : "vs"} ${teamLabel(r.opponent)} · ${CALL_LABEL[callOf(r)]}${r.game_state ? ` · ${STATE[r.game_state]}` : ""}`,
    status: r.report_status && r.report_status !== "Active" ? r.report_status : null,
  }); // prettier-ignore
  const items = $derived.by((): ReceiverItem[] => {
    if (!mineOnly) {
      const rows = list.data?.rows ?? [];
      // the one on screen stays in the list while it pages past him; a filter he does not pass takes him off
      const pin = row && list.data && !rows.some((r) => r.gsis_id === row.gsis_id) && passesFilters(row, view.q, view.game);
      return [...(pin ? [row] : []), ...rows].map(item);
    }
    const rows = new Map((own.data?.rows ?? []).map((r) => [r.gsis_id, r]));
    return overlay
      .filter((m) => passesFilters(m, q, view.game))
      .map((m) => {
        const r = rows.get(m.gsis_id);
        const out = own.data?.not_playing?.find((x) => x.gsis_id === m.gsis_id);
        return r ? item(r) : { id: m.gsis_id, name: m.player_name, url: m.headshot_url, team: m.team, badge: badges.get(m.gsis_id) ?? null, line: `${teamLabel(m.team)} ${m.is_home === false ? "at" : "vs"} ${teamLabel(m.opponent)}${out ? " · Not playing" : ""}`, status: null };
      });
  });
  const listState = $derived.by((): "loading" | "error" | "ready" => {
    if (mineOnly) return cb.error || own.error ? "error" : !ownSettled ? "loading" : "ready";
    return list.data ? "ready" : list.error ? "error" : "loading";
  });
  const empty = $derived(
    mineOnly && !myIds.length ? "None of your receivers has a game this week."
    : view.q ? `No receiver named “${view.q}” ${mineOnly ? "on your team" : "with a game this week"}${view.game ? " in this game" : ""}.`
    : (list.data?.notice ?? "No receivers match these filters."),
  ); // prettier-ignore
  const pager = $derived(!mineOnly && list.data ? { from: list.data.total ? list.data.offset + 1 : 0, to: list.data.offset + list.data.rows.length, total: list.data.total } : null);
  const games = $derived((list.data ?? own.data ?? one.data)?.games ?? []);
  const retryList = () => {
    if (!mineOnly) return list.retry();
    if (cb.error) cb.retry();
    else own.retry();
  };

  // ---- the counts: the first complete report, and leaving by Back
  const report = panelOpened("coverage");
  $effect(() => {
    if (row && at) report();
  });
  let popped = false;
  $effect(() => {
    const onpop = () => {
      popped = true;
      setTimeout(() => (popped = false));
    };
    window.addEventListener("popstate", onpop, true); // ahead of the router's own listener
    return () => {
      window.removeEventListener("popstate", onpop, true);
      if (popped) panelReturned("coverage");
    };
  });
  const failed = $derived(!row && !absent ? (one.failure ?? (id ? null : mineOnly ? (cb.failure ?? own.failure) : list.failure)) : null);
  const none = $derived(!id && ownSettled && (mineOnly || (!!list.data && !list.data.rows.length))); // nobody to show: the reason
</script>

{#snippet selector(testid: string)}
  <ReceiverList
    {items}
    current={id}
    {connected}
    mine={mineOnly}
    bind:q
    game={view.game}
    {games}
    state={listState}
    {empty}
    {pager}
    {onmine}
    {onq}
    ongame={(g) => filter({ cg: g || null })}
    onpage={(by) => (page = { key: pageKey, offset: Math.max(0, offset + by * LIMIT) })}
    onpick={(g) => pick(g)}
    onretry={retryList}
    {testid}
  />
{/snippet}

<div class="cover" data-testid="coverage" data-wr={id}>
  <aside class="nx-panel side" aria-label="Receivers">
    <h2 class="nx-cap px-3.5 pt-4 pb-2.5">Receivers{week ? ` · Week ${week}` : ""}</h2>
    {@render selector("wr-list")}
  </aside>
  <button type="button" class="nx-panel picker flex min-h-14 w-full items-center gap-3 px-3 py-2 text-left hover:bg-raised" onclick={() => (picker = true)} aria-haspopup="dialog" data-testid="wr-picker">
    <Face url={row?.headshot_url ?? absent?.url} name={row?.player_name ?? absent?.name ?? ""} size={39} />
    <span class="min-w-0 flex-1"><b class="block truncate">{row?.player_name ?? absent?.name ?? (none ? "Choose a receiver" : "Loading…")}</b><small class="block text-xs text-ink-3">{mineOnly ? "My WR" : "All WR"} · Change receiver</small></span>
    <Icon name="down" size={16} />
  </button>

  <div class="main" bind:this={detail}>
    {#if row && at}
      <section class="nx-panel" aria-labelledby="duel-h" data-testid="coverage-report">
        <GameHead kickoff={row.kickoff_at} place={board?.games.find((g) => g.game_id === row.game_id)?.venue} season={board?.season ?? 0}>
          {#snippet title()}
            <p class="nx-cap">{teamLabel(row.team)} offense <span>{row.is_home === false ? "at" : "vs"}</span> {teamLabel(row.opponent)}</p>
            <h2 id="duel-h" class="nx-h2 mt-1 text-balance break-words @min-[44rem]/nx:text-[2.375rem]!" data-testid="coverage-player">{row.player_name}</h2>
            <p class="when mt-1 text-xs text-ink-2" data-testid="coverage-game">{row.game_state ? STATE[row.game_state] : kickoffWords(row.kickoff_at) || "This week"}</p>
          {/snippet}
          {#snippet action()}<button type="button" class="nx-btn shrink-0 px-2.5" onclick={() => flip(row)} disabled={flipping === key} aria-label="Flip sides to {teamLabel(row.opponent)} receivers" data-testid="coverage-flip"><Icon name="swap" size={16} />Flip sides</button>{/snippet}
          {#snippet stat()}<Stat proj={row.proj_points} p25={row.p25} p75={row.p75} pregame={phase !== "open"} />{/snippet}
        </GameHead>
        {#if flipNote?.key === key}<p class="px-3 pb-2.5 text-xs text-ink-2 sm:px-4" role="status" data-testid="flip-note">{flipNote.words}</p>{/if}
        <Takeaway {read} decision={fits?.decision} gsis={row.gsis_id} position="WR" {phase} {league} {team} failure={his.failure} onretry={() => his.retry()} oncard={() => card(row)} jumps={[{ label: "Usage", to: "nx-role-h" }, { label: "Coverage", to: "nx-cover-h" }, { label: "Target sides", to: "nx-sides-h" }]} />
      </section>
      <div class="pair">
        <RolePanel id="nx-role-h" name={lastName(row.player_name)} {usage} state={his.data ? "ready" : his.failure ? "failed" : "loading"} />
        {#if cover}<CoverPanel id="nx-cover-h" {cover} team={teamLabel(row.opponent) ?? row.opponent} call={CALL_LABEL[kind]} words={sentence} allowed={allowedRead(row.matchup_evidence, "WR")} oncorner={(i) => (corner = i)} />{/if}
      </div>
      <section class="nx-panel" aria-labelledby="nx-sides-h">
        <!-- nobody to draw across from him: no empty opponent, his targets and the team numbers above carry it -->
        {#if kind === "likely" || kind === "either"}<Pairing {row} onplayer={() => card(row)} oncorner={(i) => (corner = i)} />{/if}
        <TargetSides {at} called={kind === "likely"} count={view.count} oncount={(on) => setParams({ cm: on ? null : "share" })} />
      </section>
    {:else if absent}
      <section class="nx-panel p-4" data-testid="coverage-absent">
        <h2 class="nx-h2">{absent.name ?? "No matchup"}</h2>
        <p class="mt-2 text-sm text-ink-2" role="status">{absent.words}</p>
        <p class="mt-1 text-sm text-ink-2">Pick another receiver to see his matchup.</p>
        {#if absent.name && id}<button type="button" class="nx-btn mt-4" onclick={() => card({ gsis_id: id, player_name: absent.name })}>Player card</button>{/if}
      </section>
    {:else if failed}
      <ErrorCard failure={failed} onretry={() => (one.failure ? one.retry() : retryList())} />
    {:else if none}
      <p class="ll-empty" data-testid="coverage-none">{empty}</p>
    {:else}
      <div class="nx-panel" role="status" data-testid="coverage-loading"><span class="sr-only">Loading the matchup…</span><div class="ll-skel h-16"></div><div class="ll-skel mt-px h-44"></div><div class="ll-skel mt-px h-56"></div></div>
    {/if}
  </div>

  {#if row && board}
    <aside class="extra" aria-label="Corners and next steps">
      <CornerPanel {row} {mine} season={board.season} week={board.week} {onauth} bind:chosen={corner} evidence={board.corner_evidence ?? cb.data?.corner_evidence ?? null} {at} />
      <section class="nx-panel" aria-labelledby="him-h" data-testid="receiver-panel">
        <div class="p-3 sm:px-4">
          <h2 id="him-h" class="nx-h2 break-words">{row.player_name}</h2>
          <p class="mt-1 text-xs text-ink-3">{badges.get(row.gsis_id) === "Your team" ? "On your team" : badges.has(row.gsis_id) ? `Your team · ${badges.get(row.gsis_id)}` : `Receiver · ${teamLabel(row.team)}`}{#if row.report_status && row.report_status !== "Active"}&nbsp;· <b class="text-warn">{row.report_status}</b>{/if}</p>
          <p class="mt-3 flex items-end justify-between gap-3">
            <span class="text-sm">Projection<small class="block text-xs text-ink-3">{board.scoring}{#if row.p10 != null && row.p90 != null}<span class="block" data-testid="coverage-wide">Middle 80% of outcomes · {fmt.pts(row.p10, 1)} to {fmt.pts(row.p90, 1)}</span>{/if}</small></span>
            <span class="nx-num text-[34px]" data-testid="coverage-proj">{row.proj_points == null ? "—" : fmt.pts(row.proj_points, 1)}</span>
          </p>
        </div>
        <div class="px-3 pb-1 sm:px-4">
          <button type="button" class="nx-action" onclick={() => card(row)} data-testid="coverage-card">Player card<Icon name="right" size={14} /></button>
          <a class="nx-action" href={compareHref} data-testid="coverage-compare">Compare weekly usage<Icon name="right" size={14} /></a>
          {#if row.team}
            <PanelLink id="coverage:{row.gsis_id}" panel="trenches" target={{ offense: row.team, game_id: row.game_id, week: board.week }} {league} {team} class="nx-action" testid="coverage-trenches">
              <span>In the Trenches<small>{teamLabel(row.team)} run game {row.is_home === false ? "at" : "vs"} {teamLabel(row.opponent)}</small></span><Icon name="right" size={14} />
            </PanelLink>
          {/if}
          <button type="button" class="nx-action" onclick={() => (how = true)} data-testid="coverage-how">How coverage works<Icon name="right" size={14} /></button>
        </div>
      </section>
    </aside>
    <!-- MX-3: the deep ball against this defense and his disrupted targets: under the matchup on a wide screen, after the corners on a phone -->
    {#if row.opponent}
      <div class="more">
        {#key `${row.gsis_id}|${row.opponent}`}<ReceiverEvidence receiver={row.gsis_id} name={row.player_name} defense={row.opponent} season={board.season} week={board.week} {onauth} />{/key}
      </div>
    {/if}
  {/if}
</div>

<Sheet bind:open={picker} title="Receivers" testid="wr-sheet">
  <div class="-mx-4 -mb-4">{@render selector("wr-sheet-list")}</div>
</Sheet>
<Sheet bind:open={how} title="How coverage works" testid="how-sheet">
  <div class="grid gap-3 text-sm leading-relaxed text-ink-2">
    <p><b class="text-ink">Likely</b>: one corner lines up on the side most of {row ? possessive(surname(row.player_name)) : "his"} targets go. It does not mean that corner follows him.</p>
    <p><b class="text-ink">Either corner</b>: his targets are too even to pick a side, so both are shown.</p>
    <p><b class="text-ink">Coverage unclear</b>: the side is open and only one corner is listed.</p>
    <p><b class="text-ink">No call</b>: too few targets, no depth chart yet, or the listed corner is not expected to play. Missing numbers stay blank.</p>
    <p>Left, middle and right are where the passes went, seen from the offense, for every team he played for in that time. The offense’s left faces the defense’s right corner. Corners move and defenses play zone.</p>
    <p>Corner ranks do not change a projection. On past weeks the corner calls made no measurable difference to a receiver’s points.</p>
  </div>
</Sheet>

<style>
  .cover {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    align-items: start;
  }
  .side {
    display: none;
  }
  .main {
    display: grid;
    gap: 12px;
    min-width: 0;
    scroll-margin-top: calc(var(--ll-bar-h) + 1rem);
  }
  .pair {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    align-items: start;
  }
  .extra {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .more {
    min-width: 0;
  }
  @container nx (min-width: 44rem) {
    .cover {
      grid-template-columns: 14rem minmax(0, 1fr);
      gap: 16px;
    }
    .main,
    .pair {
      gap: 16px;
    }
    .pair {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .side {
      display: block;
      grid-row: 1 / span 3;
      max-height: min(52rem, calc(100dvh - 2rem));
      overflow-y: auto;
    }
    .cover > :global(.picker) {
      display: none;
    }
    .extra {
      grid-column: 2;
      gap: 16px;
    }
    .more {
      grid-column: 2;
    }
  }
  @container nx (min-width: 68rem) {
    .cover {
      grid-template-columns: 14.5rem minmax(0, 1fr) 22.5rem;
    }
    .cover {
      grid-template-rows: auto 1fr;
    }
    .side {
      grid-row: 1 / span 2;
    }
    .main {
      grid-column: 2;
      grid-row: 1;
    }
    .extra {
      grid-column: 3;
      grid-row: 1 / span 2;
    }
    .more {
      grid-column: 2;
      grid-row: 2;
    }
  }
</style>
