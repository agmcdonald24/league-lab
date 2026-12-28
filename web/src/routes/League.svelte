<script lang="ts">
  import { APP_NAME } from "../lib/brand";
  // League (plan G4; app/pages/8_League.py on GET /api/league): the answer first (your schedule luck and your bench;
  // without a team, the league's luckiest and unluckiest), then IN-6's power rankings and rest of season, then the standings with the record against everyone, who
  // has been lucky (bars either side of 0), points left on the bench, the latest moves, the draft where Sleeper has it.
  import { get, peek, Unauthorized, decisionPaths, type LeagueView, type Team, type TransactionRow } from "../lib/api";
  import { weekOddsPath, type WeekOdds, type WeekOddsGame } from "../lib/api"; // ---- IH-3
  import type { LeagueOption } from "../lib/leagues";
  import { md, withContext } from "../lib/md";
  import { failureOf, type Failure } from "../lib/remote.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import { allPlayRecord, errorWords, f1, luckLine, moveKind, moveWords, s1 } from "../lib/decisions";
  import { restoreScroll, route } from "../lib/router.svelte";
  import Tabs from "../components/Tabs.svelte";
  import { ordinal } from "../components/league/outlook";
  import { fmt, seqFill, seqInk } from "../lib/theme";
  import Bar from "../components/Bar.svelte";
  import Card from "../components/Card.svelte";
  import Expander from "../components/Expander.svelte";
  import Headshot from "../components/Headshot.svelte";
  import Md from "../components/Md.svelte";
  import PosBadge from "../components/PosBadge.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import { gapLine } from "../lib/providers"; // ---- II-5: "Transactions: not available for MFL leagues yet"
  import Outlook from "../components/league/Outlook.svelte"; // ---- IN-6: power rankings + the rest of the season
  // ---- IO-2 (Wave I-O): a link a league-mate can open — Share (Sleeper and MyFantasyLeague leagues only: anyone can
  // read them; never an ESPN or Yahoo league read with someone's own connection) and, opened with no team, the guest
  // strip "Is this your league? Pick your team"
  import type { LeagueOutlookMoved } from "../lib/api";
  import { untrack } from "svelte";
  import { platformOf } from "../lib/providers";
  import { isRef } from "../lib/refleague";
  import { setParams } from "../lib/router.svelte";
  import LeagueHome from "../components/next/LeagueHome.svelte"; // ---- UX-1
  import { ui } from "../lib/ui.svelte";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  let data = $state<LeagueView | null>(null);
  let failure = $state<Failure | null>(null);
  let again = $state(0); // Try again: the fetch below runs anew
  const ctx = $derived({ league, team });
  // ---- IO-2: the share link and the guest strip (the imports above)
  let outlookInfo = $state<LeagueOutlookMoved | null>(null);
  // the outlook's answer for THIS league only (the canonical key: lower-case, no padding)
  const info = $derived(outlookInfo && outlookInfo.league_id.toLowerCase() === league.trim().toLowerCase() ? outlookInfo : null);
  const shareable = $derived(!isRef(league) && (platformOf(league) === "sleeper" || platformOf(league) === "mfl") && info?.shareable !== false);
  // the link opens the power rankings view (the share line's promise)
  const shareUrl = $derived(`${location.origin}/league?league=${/^[A-Za-z0-9:]+$/.test(league) ? league : encodeURIComponent(league)}&view=power`);
  let shared = $state<"idle" | "copied" | "manual">("idle");
  async function share() {
    const url = shareUrl;
    // the phone's share sheet where there is one (a touch screen), else the clipboard, else the address to copy by hand
    if (typeof navigator.share === "function" && matchMedia("(pointer: coarse)").matches) {
      try {
        await navigator.share({ title: `${leagueName}: power rankings`, url });
        return;
      } catch (e) {
        if ((e as DOMException)?.name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      shared = "copied";
      setTimeout(() => (shared = "idle"), 2500);
    } catch {
      shared = "manual";
    }
  }
  const guest = $derived(team === null && !isRef(league));
  const guestTeams = $derived(
    data?.standings.map((s) => ({ roster_id: s.roster_id, team_name: s.team_name })) ??
      info?.power.rows.map((p) => ({ roster_id: p.roster_id, team_name: p.team_name })) ??
      [],
  );
  function pickTeam(v: string) {
    if (/^\d+$/.test(v)) setParams({ league, team: v });
  }
  // ---- end IO-2
  // ---- II-5 (Wave I-I): a platform whose moves League Lab does not read says so (never "No completed moves")
  let movesGap = $state<string | null>(null);
  $effect(() => {
    const l = league;
    movesGap = null;
    void gapLine(l, "transactions").then((v) => {
      if (l === league) movesGap = v;
    });
  });
  // ---- end II-5

  $effect(() => {
    const l = league;
    const t = team;
    void again;
    failure = null;
    const path = decisionPaths.league(l, t);
    const hit = peek<LeagueView>(path);
    if (hit) {
      data = hit;
      restoreScroll();
      return;
    }
    data = null;
    get<LeagueView>(path)
      .then((d) => {
        if (league !== l || team !== t) return;
        data = d;
        restoreScroll();
      })
      .catch((e) => {
        if (league !== l || team !== t) return;
        if (e instanceof Unauthorized) onauth();
        else failure = failureOf(e);
      });
  });

  // ---- IH-3: this week's odds per game, asked after the screen shows (one lineup per team: 1-5 s the first time);
  // information only — the lineup calls stay on My Week. Nothing is shown when the ask fails or has no numbers.
  let odds = $state<WeekOdds | null>(null);
  // ---- IO-2: the week's odds wait for the season outlook (both solve every roster's week: one at a time is faster on
  // one process — the MFL screen's power rankings 3.6 → 2.6 s), at most 6 s, not at all once it has failed
  let oddsAfter = $state(false);
  const outlookDone = $derived(!!info && !info.outlook.pending);
  $effect(() => {
    void league;
    oddsAfter = false;
    // the redesign: the outlook is only asked in its own view; on the others the odds need not wait for it
    if (view !== "power") {
      oddsAfter = true;
      return;
    }
    const t = setTimeout(() => (oddsAfter = true), 6000);
    return () => clearTimeout(t);
  });
  // ---- end IO-2
  $effect(() => {
    const l = league;
    const was = untrack(() => odds); // ---- IO-2: never another league's odds (read untracked: this effect writes them)
    if (was && String(was.league_id).toLowerCase() !== l.trim().toLowerCase()) odds = null;
    if (!data || !(oddsAfter || outlookDone || peek<WeekOdds>(weekOddsPath(l)))) return; // ---- IO-2: after the outlook
    const path = weekOddsPath(l);
    const hit = peek<WeekOdds>(path);
    if (hit) {
      odds = hit;
      return;
    }
    odds = null;
    get<WeekOdds>(path)
      .then((o) => {
        if (league === l) odds = o;
      })
      .catch(() => {
        if (league === l) odds = null;
      });
  });
  const oddsBy = $derived(new Map((odds?.games ?? []).filter((g) => g.p != null).map((g) => [g.matchup_id, g])));
  /** "53% · 120 expected" for one side of a game; "" without a number */
  function sideOdds(g: WeekOddsGame | undefined, rid: number): string {
    const sd = g ? (g.a.roster_id === rid ? g.a : g.b.roster_id === rid ? g.b : null) : null;
    if (!sd || sd.percent == null) return "";
    return `${sd.percent}%` + (sd.expected != null ? ` · ${Math.round(sd.expected)} expected` : "");
  }
  // a house league's screen has no "this week" games block (IC-4 serves the on-demand path): the odds bring their own
  const ownOdds = $derived(!!odds && odds.week != null && oddsBy.size > 0 && !(data?.matchups ?? []).some((m) => !m.played && m.week === odds?.week));
  // my game first, as IC-4's card orders them
  const ownGames = $derived(
    (odds?.games ?? []).filter((g) => g.p != null).sort((x, y) => Number(isMine(y)) - Number(isMine(x)) || x.matchup_id - y.matchup_id),
  );
  function isMine(g: WeekOddsGame): boolean {
    return team != null && (g.a.roster_id === team || g.b.roster_id === team);
  }
  // ---- end IH-3
  const allPlay = $derived(new Map((data?.all_play ?? []).map((r) => [r.roster_id, r])));
  const luck = $derived([...(data?.all_play ?? [])].filter((r) => r.luck_wins != null).sort((a, b) => (b.luck_wins ?? 0) - (a.luck_wins ?? 0)));
  const luckMax = $derived(Math.max(0.5, ...luck.map((r) => Math.abs(r.luck_wins ?? 0))));
  // the league's name from the picker (the API does not send it; a shared link to a league never opened here: "The league")
  const leagueName = $derived.by(() => {
    const n = options.find((o) => o.league_id === league)?.name;
    return n && n !== "This league" ? n : (info?.league_name ?? "The league"); // ---- IO-2: a shared link's league
  });
  // ---- the redesign (PDF p. 7; docs/DESIGN.md § "League"): standings first; projections, results, luck and the rest
  // in labelled views, one at a time (?view=; rewritten in place, as Waivers' views are)
  const LEAGUE_VIEWS = $derived([
    { key: "standings", label: "Standings" },
    { key: "power", label: "Power rankings" },
    { key: "matchups", label: "Matchups" },
    { key: "rosters", label: "Rosters" }, // ---- PR 1: "Every roster", moved here from Team
    { key: "insights", label: "Season insights" },
    { key: "activity", label: "Activity" },
    { key: "draft", label: data ? `${data.season} draft` : "Draft" }, // ISAF C5: this season's draft; history is /draft
  ]);
  const view = $derived.by(() => {
    const v = route.current.params.get("view");
    return LEAGUE_VIEWS.some((x) => x.key === v) ? (v as string) : "standings";
  });
  const viewName = $derived(view === "matchups" ? "Games and results" : view === "rosters" ? "Every roster" : (LEAGUE_VIEWS.find((x) => x.key === view)?.label ?? "Standings")); // ---- UX-1: the page's one heading
  // "Your season": the standing, the points rank and the schedule luck, from the rows the screen already has
  const mineRow = $derived(team == null ? null : (data?.standings.find((s) => s.roster_id === team) ?? null));
  const pointsRank = $derived.by(() => {
    if (!mineRow || mineRow.points_for == null) return null;
    const better = (data?.standings ?? []).filter((s) => s.points_for != null && (s.points_for as number) > (mineRow.points_for as number)).length;
    return better + 1;
  });
  const mineLuck = $derived(team == null ? null : (data?.all_play.find((r) => r.roster_id === team) ?? null));
  const scoringLabel = $derived(options.find((o) => o.league_id === league)?.scoring_label ?? null);
  // the week's projected points for my game, once the odds are in (information only; the calls stay on My Week)
  const myGame = $derived(odds && team != null ? (odds.games.find((g) => g.a.roster_id === team || g.b.roster_id === team) ?? null) : null);
  const mySide = $derived(myGame ? (myGame.a.roster_id === team ? myGame.a : myGame.b) : null);
  const theirSide = $derived(myGame ? (myGame.a.roster_id === team ? myGame.b : myGame.a) : null);
  // ---- end the redesign
  // ---- PR 1 (ISAF mobile navigation): "Every roster" lives on League now — each roster's best lineup this week (GET
  // /api/team's `league` rows: one league-wide answer, read through the selected team, else the standings' first), and
  // each roster opens on Team as another manager's roster (`/team?roster=<id>`) without changing My Team
  let rosters = $state<Team | null>(null);
  let rostersError = $state<string | null>(null);
  const rostersVia = $derived(team ?? data?.standings[0]?.roster_id ?? null);
  $effect(() => {
    if (view !== "rosters" || rostersVia === null || isRef(league)) return;
    const l = league;
    const t = rostersVia;
    const path = decisionPaths.team(l, t);
    rostersError = null;
    const hit = peek<Team>(path);
    if (hit) {
      rosters = hit;
      return;
    }
    rosters = null;
    get<Team>(path)
      .then((d) => {
        if (league === l && rostersVia === t) rosters = d;
      })
      .catch((e) => {
        if (league !== l || rostersVia !== t) return;
        if (e instanceof Unauthorized) onauth();
        else rostersError = errorWords(e);
      });
  });
  const rosterRows = $derived(
    rosters && rosters.league_id === league ? [...(rosters.league ?? [])].sort((a, b) => b.lineup_value - a.lineup_value) : [],
  );
  const rosterMax = $derived(Math.max(1, ...rosterRows.map((r) => r.lineup_value)));
  const managerOf = (rid: number) => data?.standings.find((s) => s.roster_id === rid)?.manager_name ?? null;
  // ---- end PR 1
  const bench = $derived([...(data?.profiles ?? [])].sort((a, b) => (b.total_bench_points_left ?? 0) - (a.total_bench_points_left ?? 0)));
  const benchMax = $derived(Math.max(1, ...bench.map((r) => r.total_bench_points_left ?? 0)));
  // one card per transaction (a trade or an add + drop is one move)
  const moves = $derived.by(() => {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch grouping inside a derived, never observed
    const by = new Map<string, TransactionRow[]>();
    for (const t of data?.transactions ?? []) by.set(t.transaction_id, [...(by.get(t.transaction_id) ?? []), t]);
    return [...by.values()].slice(0, 15);
  });
  const draftRounds = $derived(data?.draft ? [...new Set(data.draft.map((d) => d.round))] : []);
  const [showDraft, moreDraft] = $derived.by(() => {
    const d = data?.draft ?? [];
    const n = data ? data.standings.length * 2 : 20; // the first two rounds up front
    return [d.slice(0, n), d.slice(n)];
  });

  // weekly scoring rank (8_League.py's heatmap): teams by their average rank, one column per week; more = a better week
  const n = $derived(data?.standings.length ?? 0);
  const weekCols = $derived([...new Set((data?.all_play_week ?? []).map((w) => w.week))].sort((a, b) => a - b).map((w) => ({ key: String(w), label: `Wk ${w}` })));
  const rankRows = $derived.by(() => {
    const by: Record<number, { name: string; sum: number; k: number }> = {};
    for (const w of data?.all_play_week ?? []) {
      const r = (by[w.roster_id] ??= { name: w.team_name, sum: 0, k: 0 });
      r.sum += w.week_points_rank;
      r.k += 1;
    }
    return Object.entries(by)
      .sort((a, b) => a[1].sum / a[1].k - b[1].sum / b[1].k)
      .map(([id, r]) => ({ key: id, label: Number(id) === team ? `${r.name} (you)` : r.name }));
  });
  function rankCell(row: string, col: string) {
    const w = data?.all_play_week.find((x) => String(x.roster_id) === row && String(x.week) === col);
    if (!w) return { t: null, display: "—", title: "no score" };
    return {
      t: n > 1 ? (n - w.week_points_rank) / (n - 1) : 0.5,
      display: String(w.week_points_rank),
      title: `${w.team_name} · week ${w.week}: ${f1(w.points)} points, rank ${w.week_points_rank}${w.result ? `, ${w.result}` : ""}`,
    };
  }

  /** A week column older than the last 5 is hidden on a phone, older than the last 10 everywhere. */
  function colClass(i: number): string {
    const back = weekCols.length - i;
    return back > 10 ? "hidden" : back > 5 ? "hidden wide:block" : "";
  }

  function when(iso: string): string {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }
</script>

<main class="space-y-4" data-testid="league">
  <!-- ---- IO-2: opened from a shared link with no team: one strip, then the normal app once a team is picked -->
  {#if guest && guestTeams.length}
    <section class="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-accent bg-accent-soft px-4 py-3" data-testid="guest-strip">
      <p class="text-base font-semibold">Is this your league?</p>
      <label class="sr-only" for="ll-guest-team">Pick your team</label>
      <select
        id="ll-guest-team"
        class="ll-input min-h-11 max-w-full min-w-0 flex-1 py-1.5 text-base sm:max-w-xs"
        onchange={(e) => pickTeam(e.currentTarget.value)}
        data-testid="guest-team"
      >
        <option value="">Pick your team</option>
        {#each guestTeams as t, i (`${t.roster_id}-${i}`)}<option value={String(t.roster_id)}>{t.team_name}</option>{/each}
      </select>
    </section>
  {/if}
  {#if ui.next && (failure || !data)}<ScreenHead title={viewName} />{/if}<!-- UX-1 -->
  {#if failure}
    <div data-testid="error"><ErrorCard {failure} onretry={() => again++} /></div>
  {:else if !data}
    <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span>
      <div class="ll-skel h-24"></div>
    </div>
  {:else}
    <ScreenHead eyebrow={`League · ${data.season} · ${data.weeks_scored} week${data.weeks_scored === 1 ? "" : "s"} played${ui.next ? ` · ${leagueName}` : ""}`} title={ui.next ? viewName : leagueName}>
      {#if !ui.next}<p class="text-sm text-ink-3" data-testid="league-meta">{data.standings.length} teams{scoringLabel ? ` · ${scoringLabel}` : ""}</p>{/if}
      {#snippet aside()}
        {#if shareable && (!ui.next || view === "power")}
          <!-- ---- IO-2: the League link (no team) for the group chat — in the head's aside (the redesign) -->
          <div class="flex flex-wrap items-center gap-2">
            <button type="button" class="ll-control text-sm" onclick={share} data-testid="league-share"
              >{shared === "copied" ? "Link copied" : "Share rankings"} <span aria-hidden="true">›</span></button
            >
            {#if shared === "manual"}
              <label class="block w-full text-xs text-ink-3"
                >Copy this link:
                <input class="ll-input mt-1 w-full py-1.5 text-sm" readonly value={shareUrl} onfocus={(e) => e.currentTarget.select()} data-testid="league-share-url" /></label
              >
            {/if}
            <span class="sr-only" aria-live="polite">{shared === "copied" ? "Link copied" : ""}</span>
          </div>
        {/if}
      {/snippet}
    </ScreenHead>
  {/if}

  {#if data}
    <!-- the redesign: one view at a time; standings is the default (PDF p. 7) -->
    {#if ui.next}
      <!-- ---- UX-1: from 1024 px the views are a row; on a phone the standings list them, and another view has one picker -->
      <div class="hidden wide:block"><Tabs items={LEAGUE_VIEWS} current={view} onpick={(v) => setParams({ view: v === "standings" ? null : v })} size="sm" label="View" testid="league-views" /></div>
      {#if view !== "standings"}
        <label class="block wide:hidden"
          ><span class="sr-only">League page</span>
          <select class="ll-input min-h-11 w-full" value={view} onchange={(e) => setParams({ view: e.currentTarget.value === "standings" ? null : e.currentTarget.value })} data-testid="league-view-pick">
            {#each LEAGUE_VIEWS as v (v.key)}<option value={v.key}>{v.label}</option>{/each}
          </select></label
        >
      {/if}
    {:else}
    <Tabs items={LEAGUE_VIEWS} current={view} onpick={(v) => setParams({ view: v === "standings" ? null : v })} size="sm" label="View" testid="league-views" />
    {/if}

    {#if view === "standings" && ui.next}
      <LeagueHome {data} {league} {team} {odds} />
    {:else if view === "standings"}
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] wide:items-start" data-testid="view-standings">
      <!-- ISAF C5: the tab is the one visible "Standings" label; the list keeps an accessible name -->
      <Card pad={false} testid="standings">
        <h2 class="sr-only">Standings</h2>
        <div class="grid grid-cols-[1.25rem_minmax(0,1fr)_2.75rem_3.25rem] min-[360px]:grid-cols-[1.75rem_minmax(0,1fr)_3.25rem_3.75rem_3.75rem] items-center gap-x-2 px-3 pt-1 pb-1.5 text-label font-semibold tracking-[0.08em] text-ink-3 uppercase">
          <span class="text-right">#</span><span>Team</span><span class="text-right">W-L</span><span class="text-right">Points</span><span class="hidden text-right min-[360px]:block" title="Your record if you had played every team every week">All-play</span>
        </div>
        <ol class="divide-y divide-line">
          {#each data.standings as s (s.roster_id)}
            {@const yours = s.roster_id === team}
            {@const ap = allPlay.get(s.roster_id)}
            <li
              class="relative grid min-h-12 grid-cols-[1.25rem_minmax(0,1fr)_2.75rem_3.25rem] min-[360px]:grid-cols-[1.75rem_minmax(0,1fr)_3.25rem_3.75rem_3.75rem] items-center gap-x-2 px-3 py-1.5 {yours ? 'bg-accent-soft' : ''}"
              data-testid="standing-row"
              data-yours={yours ? "1" : undefined}
            >
              {#if yours}<span class="absolute inset-y-1 left-0 w-1 rounded-r bg-accent" aria-hidden="true"></span>{/if}
              <span class="tabnum text-right text-sm font-semibold text-ink-3">{s.standing}</span>
              <span class="min-w-0">
                <span class="line-clamp-2 block text-base leading-tight font-semibold break-words">{s.team_name}</span>
                <span class="block truncate text-xs text-ink-3"
                  >{#if yours}<span class="mr-1 rounded-sm bg-accent px-1 font-bold text-on-accent uppercase" data-testid="standing-you">You</span>{/if}{s.manager_name ?? ""}</span
                >
                <!-- under 360 px the all-play record moves under the name, so the name keeps its width -->
                <span class="tabnum block text-xs text-ink-3 min-[360px]:hidden">All-play {ap ? allPlayRecord(ap) : "—"}</span>
              </span>
              <span class="tabnum text-right text-base font-semibold">{s.wins}-{s.losses}{s.ties ? `-${s.ties}` : ""}</span>
              <span class="tabnum text-right text-base">{f1(s.points_for)}</span>
              <span class="tabnum hidden text-right text-sm text-ink-2 min-[360px]:block">{ap ? allPlayRecord(ap) : "—"}</span>
            </li>
          {/each}
        </ol>
      </Card>


        <div class="space-y-gap">
          {#if mineRow}
            <Card title="Your season" testid="your-season">
              <dl class="divide-y divide-line">
                <div class="flex items-start justify-between gap-3 py-2.5 first:pt-0">
                  <div><dt class="text-base font-semibold text-ink">Standing</dt><dd class="text-sm text-ink-3">Regular-season standings</dd></div>
                  <dd class="tabnum text-2xl font-extrabold text-ink" data-testid="season-standing">{ordinal(mineRow.standing)}</dd>
                </div>
                {#if pointsRank}
                  <div class="flex items-start justify-between gap-3 py-2.5 last:pb-0">
                    <div><dt class="text-base font-semibold text-ink">Points scored</dt><dd class="tabnum text-sm text-ink-3">{fmt.whole(mineRow.points_for)} points over {data.weeks_scored} week{data.weeks_scored === 1 ? "" : "s"}</dd></div>
                    <dd class="tabnum text-2xl font-extrabold text-ink" data-testid="season-points-rank">{ordinal(pointsRank)}</dd>
                  </div>
                {/if}
              </dl>
              <!-- ISAF C5: schedule luck and the bench live under Season insights now -->
              <button type="button" class="mt-1 inline-flex min-h-11 items-center text-sm font-semibold text-accent" onclick={() => setParams({ view: "insights" })} data-testid="to-insights"
                >Schedule luck and bench <span aria-hidden="true">›</span></button
              >
            </Card>
          {/if}
          {#if myGame && mySide && theirSide && odds?.week != null && mySide.expected != null && theirSide.expected != null}
            <Card testid="week-projection">
              <p class="ll-context">Week {odds.week} <span class="text-ink-3" aria-hidden="true">/</span> Projected points</p>
              <dl class="mt-2 space-y-1.5">
                <div class="flex items-baseline justify-between gap-3"><dt class="text-base font-semibold text-ink">You</dt><dd class="tabnum text-xl font-extrabold text-ink">{Math.round(mySide.expected)}</dd></div>
                <div class="flex items-baseline justify-between gap-3"><dt class="min-w-0 truncate text-base font-semibold text-ink">{theirSide.team_name ?? "Opponent"}</dt><dd class="tabnum text-xl font-extrabold text-ink">{Math.round(theirSide.expected)}</dd></div>
              </dl>
              {#if mySide.percent != null}<p class="mt-1 text-sm text-ink-3">{mySide.percent}% to win, from both best lineups' ranges.</p>{/if}
              <a class="mt-3 inline-flex min-h-9 items-center text-sm font-semibold text-accent" href={withContext("/", ctx)}>Review lineup <span aria-hidden="true">›</span></a>
            </Card>
          {/if}
        </div>
      </div>
    {:else if view === "power"}
      <!-- ---- IN-6 (Wave I-N): power rankings and the rest of the season. IO-2: asked at once, the power rankings first -->
      <div data-testid="view-power"><Outlook {league} {team} {onauth} onload={(d) => (outlookInfo = d)} onfail={() => (oddsAfter = true)} /></div>
    {:else if view === "matchups"}
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-2 wide:items-start" data-testid="view-matchups">
      <!-- ---- IC-4 (Wave I-D): this week's matchups and the last scored week's, each game once (both games of a double header) -->
      {#each data.matchups ?? [] as m (m.week)}
        <Card title={m.played ? `Week ${m.week} results` : `Week ${m.week} matchups`} pad={false} testid={m.played ? "league-results" : "league-matchups"}>
          {#if m.double_header}
            <p class="px-3 pb-1 text-sm text-ink-2" data-testid="double-header">A double header: every team plays two games this week, each against its own opponent.</p>
          {/if}
          <ul class="divide-y divide-line">
            {#each m.games as g (g.matchup_id)}
              <li class="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-x-2 px-3 py-1.5 {g.mine ? 'bg-accent-soft' : ''}" data-testid="league-game" data-mine={g.mine ? "1" : undefined}>
                {#each [g.a, g.b] as sd, j (j)}
                  {#if j === 1}<span class="text-xs text-ink-3">vs</span>{/if}
                  <span class="min-w-0 {j === 1 ? 'text-right' : ''}">
                    <span class="line-clamp-2 text-base leading-tight break-words {sd.roster_id === team ? 'font-bold' : sd.result === 'W' ? 'font-semibold' : ''}">{sd.team_name}</span>
                    {#if sd.points != null}<span class="tabnum block text-xs text-ink-3">{f1(sd.points)}{sd.result ? ` · ${sd.result}` : ""}</span>{/if}
                    {#if !m.played && sd.live != null}<span class="tabnum block text-xs text-ink-3" data-testid="game-live">{f1(sd.live)} so far</span>{/if}<!-- IL-2 -->
                    {#if !m.played && sideOdds(oddsBy.get(g.matchup_id), sd.roster_id)}<span class="tabnum block text-xs text-ink-3" data-testid="game-odds">{sideOdds(oddsBy.get(g.matchup_id), sd.roster_id)}</span>{/if}<!-- IH-3 -->
                  </span>
                {/each}
              </li>
            {/each}
          </ul>
          {#if !m.played && oddsBy.size}<p class="px-3 pt-1 pb-2 text-xs text-ink-3" data-testid="odds-note">How often each team wins, from both best lineups' ranges ({odds?.assumptions}).</p>{/if}<!-- IH-3 -->
        </Card>
      {/each}
      <!-- ---- end IC-4 -->
      <!-- ---- IH-3: a house league's games this week with both teams' chance (the on-demand path's sit in IC-4's card above) -->
      {#if ownOdds && odds}
        <Card title={`Week ${odds.week} matchups`} pad={false} testid="league-odds">
          <ul class="divide-y divide-line">
            {#each ownGames as g (g.matchup_id)}
              {@const mine = isMine(g)}
              <li class="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-x-2 px-3 py-1.5 {mine ? 'bg-accent-soft' : ''}" data-testid="league-game" data-mine={mine ? "1" : undefined}>
                {#if g.label}<span class="ll-label col-span-3 text-ink-3" data-testid="game-label">{g.label}</span>{/if}
                {#each [g.a, g.b] as sd, j (j)}
                  {#if j === 1}<span class="text-xs text-ink-3">vs</span>{/if}
                  <span class="min-w-0 {j === 1 ? 'text-right' : ''}">
                    <span class="line-clamp-2 text-base leading-tight break-words {sd.roster_id === team ? 'font-bold' : ''}">{sd.team_name}</span>
                    <span class="tabnum block text-xs text-ink-3" data-testid="game-odds">{sideOdds(g, sd.roster_id)}</span>
                  </span>
                {/each}
              </li>
            {/each}
          </ul>
          <p class="px-3 pt-1 pb-2 text-xs text-ink-3" data-testid="odds-note">How often each team wins, from both best lineups' ranges ({odds.assumptions}).</p>
        </Card>
      {/if}
      <!-- ---- end IH-3 -->
      </div>
    {:else if view === "insights"}
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-2 wide:items-start" data-testid="view-insights">
        <div class="min-w-0 space-y-gap">
        <!-- ISAF C5: the schedule-luck and bench summary (was the screen's answer and a "Your season" row) -->
        <Card title={mineRow ? "Your season so far" : "The season so far"} testid="insights-summary">
          <p class="text-base leading-snug text-ink-2" data-testid="league-answer"><Md text={luckLine(data, team)} {ctx} /></p>
          {#if mineLuck?.luck_wins != null}
            <dl class="mt-2 border-t border-line pt-2">
                {#if mineLuck?.luck_wins != null}
                  <div class="flex items-start justify-between gap-3 py-2.5 pb-0">
                    <div><dt class="text-base font-semibold text-ink">Schedule luck</dt><dd class="tabnum text-sm text-ink-3">{mineLuck.wins} win{mineLuck.wins === 1 ? "" : "s"} vs. {mineLuck.expected_wins != null ? f1(mineLuck.expected_wins) : "—"} expected from all-play</dd></div>
                    <dd class="tabnum text-2xl font-extrabold {mineLuck.luck_wins < -0.05 ? 'text-warn' : mineLuck.luck_wins > 0.05 ? 'text-good' : 'text-ink'}" data-testid="season-luck">{s1(mineLuck.luck_wins)} wins</dd>
                  </div>
                {/if}
            </dl>
          {/if}
        </Card>
        <Card title="Who has been lucky" testid="luck">
          <div class="space-y-2">
            {#each luck as r (r.roster_id)}
              {@const yours = r.roster_id === team}
              <div class={yours ? "rounded-md bg-accent-soft px-2 py-1" : "px-2"} data-testid="luck-bar" data-yours={yours ? "1" : undefined}>
                <Bar
                  label={r.team_name + (yours ? " (you)" : "")}
                  value={r.luck_wins}
                  min={-luckMax}
                  max={luckMax}
                  display={`${s1(r.luck_wins)} wins`}
                  color="var(--ll-div-hot)"
                  negColor="var(--ll-div-due)"
                  thick={6}
                />
              </div>
            {/each}
          </div>
          <p class="mt-3 text-xs text-ink-3">Right of the line: more wins than the points deserve (a soft schedule). Left: fewer (a hard one). Past luck says nothing about the weeks left: they depend on your points and the schedule ahead.</p><!-- II-4 -->
        </Card>

        {#if data.profiles}
        <Card title="Points left on the bench (hindsight)" testid="bench"><!-- ---- II-4: hindsight labelled -->
            <div class="space-y-2">
              {#each bench as r (r.roster_id)}
                {@const yours = r.roster_id === team}
                <div class={yours ? "rounded-md bg-accent-soft px-2 py-1" : "px-2"} data-testid="bench-bar">
                  <Bar label={r.team_name + (yours ? " (you)" : "")} value={r.total_bench_points_left} max={benchMax} display={f1(r.total_bench_points_left)} thick={6} color={yours ? "var(--ll-accent)" : "var(--ll-series-1)"} />
                </div>
              {/each}
            </div>
            <p class="mt-3 text-xs text-ink-3">How much a better lineup would have added, {data.weeks_scored} week{data.weeks_scored === 1 ? "" : "s"}. High numbers mark managers who don't sweat start / sit: useful to know when you trade with them.</p>
          </Card>
        {:else}
          <p class="ll-empty text-sm" data-testid="no-profiles">Points left on the bench need every lineup of the league's past weeks: they show for the leagues {APP_NAME} Lab keeps every night.</p>
        {/if}
        </div>
        <div class="min-w-0 space-y-gap">
      {#if weekCols.length}
        <Card title="Weekly scoring rank" testid="week-ranks">
          <!-- the last 5 weeks on a phone, the last 10 from 1024 px: the grid never scrolls sideways -->
          <div
            class="grid grid-cols-[minmax(0,1fr)_repeat(var(--cp),2.25rem)] gap-[2px] wide:grid-cols-[minmax(0,11rem)_repeat(var(--cw),minmax(2.25rem,3.5rem))]"
            style="--cp:{Math.min(5, weekCols.length)};--cw:{Math.min(10, weekCols.length)}"
            data-testid="rank-grid"
          >
            <span></span>
            {#each weekCols as c, i (c.key)}<span class="ll-label pb-1 text-center {colClass(i)}">{c.label}</span>{/each}
            {#each rankRows as r (r.key)}
              {@const yours = Number(r.key) === team}
              <span class="truncate pr-2 text-sm leading-8 {yours ? 'font-bold text-ink' : 'text-ink-2'}" data-testid="rank-row">{r.label}</span>
              {#each weekCols as c, i (c.key)}
                {@const x = rankCell(r.key, c.key)}
                <span
                  class="tabnum h-8 rounded-sm text-center text-sm leading-8 font-semibold {yours ? 'ring-2 ring-accent ring-inset' : ''} {colClass(i)}"
                  style="background:{x.t === null ? 'var(--ll-sunken)' : seqFill(0.08 + x.t * 0.92)};color:{x.t === null ? 'var(--ll-ink-3)' : seqInk(0.08 + x.t * 0.92)}"
                  title={x.title}>{x.display}</span
                >
              {/each}
            {/each}
          </div>
          <p class="mt-2 text-xs text-ink-3">Where each team's score ranked that week (1 = the week's top score; darker = higher). A team that keeps landing near the top but keeps losing is unlucky; the opposite is riding a soft schedule.</p>
        </Card>
      {/if}
        </div>
      </div>
    {:else if view === "rosters"}
      <!-- ---- PR 1: every roster's best lineup this week; a tap opens that roster on Team (not My Team) -->
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] wide:items-start" data-testid="view-rosters">
        <Card title={`Every roster${rosters ? ` · ${rosters.value.week_label}` : ""}`} testid="team-league">
          {#if rostersError}
            <p class="ll-error" data-testid="rosters-error">{rostersError}</p>
          {:else if isRef(league)}
            <p class="ll-empty text-sm">Rosters belong to a real league: open yours to see them.</p>
          {:else if !rosterRows.length}
            <div class="space-y-2" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8"></div><div class="ll-skel h-8"></div><div class="ll-skel h-8"></div></div>
          {:else}
            <ul class="space-y-1.5">
              {#each rosterRows as r, ix (`${r.roster_id}#${ix}`)}
                {@const yours = r.roster_id === team}
                <li>
                  <a
                    class="block rounded-md px-2 py-1.5 hover:bg-sunken {yours ? 'bg-accent-soft' : ''}"
                    href={withContext(yours ? "/team" : `/team?roster=${r.roster_id}`, ctx)}
                    data-testid="league-bar"
                    data-roster={r.roster_id}
                    data-yours={yours ? "1" : undefined}
                  >
                    <Bar label={r.team_name + (yours ? " (you)" : "")} value={r.lineup_value} max={rosterMax} display={f1(r.lineup_value)} color={yours ? "var(--ll-accent)" : "var(--ll-series-1)"} thick={6} />
                    {#if managerOf(r.roster_id)}<span class="mt-0.5 block text-xs text-ink-3">{managerOf(r.roster_id)} · view roster ›</span>{/if}
                  </a>
                </li>
              {/each}
            </ul>
            <p class="mt-3 text-xs text-ink-3">Each roster's best lineup this week, in this league's scoring. Tap one to see its players; your own team stays My Team.</p>
          {/if}
        </Card>
      </div>
    {:else if view === "activity"}
      <div class="grid grid-cols-1 gap-gap wide:grid-cols-2 wide:items-start" data-testid="view-activity">
      <Card title="Latest moves" pad={false} testid="moves">
        {#if !moves.length && movesGap}
          <p class="px-4 pb-4 text-base text-ink-2" data-testid="moves-unavailable">{movesGap}.</p><!-- II-5 -->
        {:else if !moves.length}
          <p class="px-4 pb-4 text-base text-ink-2">No completed moves yet this season.</p>
        {:else}
          <ul class="divide-y divide-line">
            {#each moves as tx (tx[0].transaction_id)}
              <li class="px-3 py-2" data-testid="move">
                <div class="flex items-baseline justify-between gap-2 text-sm">
                  <span class="min-w-0 truncate"><span class="font-semibold">{tx[0].team_name ?? "—"}</span> <span class="text-ink-3">· {moveKind(tx[0].transaction_type)}</span></span>
                  <span class="shrink-0 text-ink-3">{tx[0].week ? `Week ${tx[0].week} · ` : ""}{when(tx[0].created_at)}</span>
                </div>
                <ul class="mt-1 space-y-1">
                  {#each tx as t, i (`${t.sleeper_player_id}-${t.action}-${i}`)}
                    <li class="flex items-center gap-2">
                      <Headshot url={t.headshot_url} name={t.player_name ?? ""} team={t.team} size={28} />
                      <span class="w-11 shrink-0 text-xs font-semibold tracking-wide uppercase {t.action === 'add' ? 'text-good' : 'text-bad'}">{moveWords(t.transaction_type, t.action)}</span>
                      <span class="min-w-0 flex-1 truncate text-base">
                        {#if t.gsis_id}<a class="ll-name" href={withContext(`/player/${t.gsis_id}`, ctx)}>{t.player_name}</a>{:else}{t.player_name ?? "—"}{/if}
                        {#if t.transaction_type === "trade" && t.team_name !== tx[0].team_name}<span class="text-xs text-ink-3"> ({t.team_name})</span>{/if}
                      </span>
                      <PosBadge pos={t.position} />
                      {#if t.waiver_bid != null && t.action === "add"}<span class="tabnum shrink-0 text-sm text-ink-2">${t.waiver_bid}</span>{/if}
                    </li>
                  {/each}
                </ul>
              </li>
            {/each}
          </ul>
        {/if}
      </Card>

      </div>
    {:else if view === "draft"}
      <div data-testid="view-draft">
      <Card title={data.draft ? `${data.season} draft results · ${draftRounds.length} rounds` : `${data.season} draft results`} pad={false} testid="draft">
        <p class="px-4 pb-2 text-sm text-ink-3" data-testid="draft-scope">
          This season's draft only. <a class="inline-flex min-h-11 items-center font-semibold text-accent" href={withContext("/draft", ctx)} data-testid="draft-history-link">Draft history across seasons <span aria-hidden="true">›</span></a>
        </p>
        {#if !data.draft}
          <p class="px-4 pb-4 text-base text-ink-2" data-testid="no-draft">
            {data.source === "sleeper"
              ? `The draft review needs the league's history: it shows for the leagues ${APP_NAME} keeps every night.`
              : "No draft for this league this season yet."}
          </p>
        {:else}
          {#snippet pick(d: NonNullable<LeagueView["draft"]>[number])}
            <li class="flex items-center gap-2 px-3 py-1.5" data-testid="pick">
              <span class="tabnum w-12 shrink-0 text-sm font-semibold text-ink-3">{d.round}.{String(d.draft_slot ?? d.pick_no).padStart(2, "0")}</span>
              <Headshot url={d.headshot_url} name={d.player_name ?? ""} team={d.drafted_team} size={28} />
              <span class="min-w-0 flex-1">
                <span class="block truncate text-base">
                  {#if d.gsis_id}<a class="ll-name font-semibold" href={withContext(`/player/${d.gsis_id}`, ctx)}>{d.player_name}</a>{:else}<span class="font-semibold">{d.player_name}</span>{/if}
                </span>
                <span class="block truncate text-xs text-ink-3">{d.team_name ?? ""}{d.is_keeper ? " · keeper" : ""}</span>
              </span>
              <PosBadge pos={d.position} />
              <span class="tabnum w-24 shrink-0 text-right text-xs whitespace-nowrap text-ink-2" title="His rank at the position by draft pick → by points so far">
                {d.position_rank_by_pick != null ? `${d.position}${d.position_rank_by_pick}` : "—"} → {d.position_rank_by_points != null ? `${d.position}${d.position_rank_by_points}` : "—"}
              </span>
            </li>
          {/snippet}
          <ul class="divide-y divide-line">
            {#each showDraft as d (d.pick_no)}{@render pick(d)}{/each}
          </ul>
          {#if moreDraft.length}
            <div class="p-3">
              <Expander title={`The other ${moreDraft.length} picks`} testid="draft-more">
                <ul class="-mx-3 divide-y divide-line">
                  {#each moreDraft as d (d.pick_no)}{@render pick(d)}{/each}
                </ul>
              </Expander>
            </div>
          {/if}
          <p class="px-4 pb-3 text-xs text-ink-3">Pick → where he ranks at his position by points so far ({fmt.whole(data.weeks_scored)} weeks): a WR taken 8th among WRs who is 2nd was a steal.</p>
        {/if}
      </Card>
      </div>
    {/if}

    <Expander title="How to read this" testid="howto">
      <div class="text-base leading-snug">
        {@html md(
          "- **Who has been lucky**: each team's record if it had played every other team every week is what its points deserve; luck is the real wins minus those. A 2-0 team with a big minus is scoring like a 1-1 team.\n" +
            "- **All-play** is that record against everyone, every week.\n" +
            "- **Points left on the bench (hindsight)** is how much the best lineup *knowing the final scores* would have added: hindsight, not an avoidable mistake — before kickoff nobody knows the scores. High numbers over many weeks mark managers who don't sweat start / sit: useful when you trade with them.\n" + // ---- II-4
            "- **Latest moves**: completed claims, adds, drops and trades, newest first: who is chasing the same positions and what bids clear.\n" +
            "- **Draft** (this season's): every pick and where the player ranks at his position by points so far. **Draft History** compares every season's drafts and each manager's habits.",
        )}
      </div>
    </Expander>
  {/if}<!-- IO-2: the rest of the screen once its answer is in -->
</main>
