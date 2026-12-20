<script lang="ts">
  // Team Hub (plan G4; app/pages/1_Team_Hub.py on GET /api/team). PR 1 (ISAF mobile navigation, "roster first"): /team
  // opens the selected roster with its STARTERS on the first screen at 390 × 844 — a compact head naming the team (My
  // Team, or another manager's roster: `?roster=<id>` views it without changing My Team; Team film and Watchlist are the
  // header's row), then Starters · Bench · IR · Taxi (when the league has one), the dynasty picks module (a "My picks"
  // jump link in the head; ISAF build review §2), and
  // under a collapsed "Analysis": the answer, the three values with their ranks, the closest call, strength by slot
  // against the league, the next four weeks, the decision record, the season line and "How to read this". Every
  // roster's lineup value moved to League (its "Rosters" view).
  import { get, peek, Unauthorized, decisionPaths, type Team, type TeamRosterRow } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { md, withContext } from "../lib/md";
  import { acquiredLine, closestCall, errorWords, f1, ordinal, slotLabel, teamAnswer } from "../lib/decisions";
  import { restoreScroll, route } from "../lib/router.svelte";
  import { isDynasty } from "../lib/nav"; // ---- ISAF build review §2: the picks module on a dynasty roster only
  import MyPicks from "../components/team/MyPicks.svelte";
  import { fmt } from "../lib/theme";
  import Bar from "../components/Bar.svelte";
  import Card from "../components/Card.svelte";
  import Expander from "../components/Expander.svelte";
  import Md from "../components/Md.svelte";
  import TeamLineupRow from "../components/team/TeamLineupRow.svelte";
  import StatTile from "../components/StatTile.svelte";
  import TeamBadge from "../components/TeamBadge.svelte"; // ---- IC-4: a team unit's badge
  import { recordTeamPath, type RecordAnswer } from "../lib/api"; // ---- V-2: "Your calls this season"
  import { Remote } from "../lib/remote.svelte"; // ---- V-2

  import { ago } from "../lib/card"; // ---- IH-2: the MFL roster freshness line
  import { waiversFor } from "../lib/week"; // ---- IN-5: an open spot's link to Waivers
  import { APP_NAME } from "../lib/brand"; // ---- IH-2

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  let data = $state<Team | null>(null);
  let error = $state<string | null>(null);
  const ctx = $derived({ league, team });

  // ---- PR 1: whose roster — My Team (the app's `team`), or another manager's (`?roster=<id>`, from League's Rosters)
  // without changing My Team; the page always says which
  const otherId = $derived.by(() => {
    const v = route.current.params.get("roster");
    const n = v !== null && /^\d{1,4}$/.test(v) ? Number(v) : null;
    return n !== null && n !== team ? n : null;
  });
  const viewed = $derived(otherId ?? team);
  const other = $derived(otherId !== null);
  const myName = $derived(
    data?.league?.find((r) => r.roster_id === team)?.team_name ?? options.find((o) => o.league_id === league)?.team_name ?? null,
  );

  $effect(() => {
    const l = league;
    const t = viewed;
    error = null;
    if (t === null) {
      data = null;
      return;
    }
    const path = decisionPaths.team(l, t);
    const hit = peek<Team>(path);
    if (hit) {
      data = hit;
      restoreScroll();
      return;
    }
    data = null;
    get<Team>(path)
      .then((d) => {
        if (league !== l || viewed !== t) return;
        data = d;
        restoreScroll();
      })
      .catch((e) => {
        if (league !== l || viewed !== t) return;
        if (e instanceof Unauthorized) onauth();
        else error = errorWords(e);
      });
  });

  const rank = (m: "lineup_value" | "horizon_value" | "bench_value") => data?.ranks?.[m] ?? null;
  const slotMax = $derived(Math.max(1, ...(data?.slot_strength ?? []).map((s) => Math.max(s.league?.best ?? 0, s.top?.value ?? 0))));
  const weekMax = $derived(Math.max(1, ...(data?.weekly ?? []).map((w) => Math.max(w.league?.best ?? 0, w.lineup_value ?? 0))));
  // ---- ISAF build review 2026-12-19 §1: the roster shows the lineup SUBMITTED in the provider by default (when we could
  // read it); our projected best lineup is the "Recommended" view, labelled as ours — never "starter" by projection
  let lineupView = $state<"submitted" | "recommended" | null>(null);
  const sub = $derived(data?.submitted ?? null);
  const showSubmitted = $derived(!!sub?.known && (lineupView ?? sub.default_view) === "submitted");
  // ---- ISAF Week & Team (2026-12-20): "Recommended" is My Week's recommendation, read from the API (`recommendation`,
  // the same one, the same as-of time) — never rebuilt here from projections. Without it the roster's own projected
  // best lineup (role starter) is shown and called what it is: "Highest projection".
  const shared = $derived(data?.recommendation?.available ? data.recommendation : null);
  const ourLabel = $derived(shared ? "Recommended" : "Highest projection");
  const recOrder = $derived(new Map((shared?.rows ?? []).map((x, i) => [String(x.key), i])));
  const isOurs = (r: TeamRosterRow) => (shared ? !!r.recommended : r.role === "starter");
  const starters = $derived(
    showSubmitted
      ? (data?.roster ?? []).filter((r) => r.submitted).sort((a, b) => (a.submitted_index ?? 99) - (b.submitted_index ?? 99))
      : shared
        ? (data?.roster ?? []).filter((r) => r.recommended).sort((a, b) => (recOrder.get(String(a.sleeper_id)) ?? 99) - (recOrder.get(String(b.sleeper_id)) ?? 99))
        : (data?.roster ?? []).filter((r) => r.role === "starter" || r.role === "empty"),
  );
  // the highest-projected lineup where it differs from the recommendation (kept in a disclosure)
  const highestDiff = $derived(
    shared ? { in: (data?.roster ?? []).filter((r) => r.highest && !r.recommended), out: (data?.roster ?? []).filter((r) => r.recommended && !r.highest) } : null,
  );
  function asOf(iso: string | null | undefined): string {
    if (!iso) return "";
    const t = new Date(iso);
    if (Number.isNaN(t.getTime())) return "";
    return `${t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", hour: "numeric", minute: "2-digit" })} ET`;
  }
  function subRead(s: typeof sub): string {
    if (!s?.known) return s?.words ?? "";
    if (!s.fetched_at) return s.words;
    const t = new Date(s.fetched_at);
    if (Number.isNaN(t.getTime())) return s.words;
    const clock = t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", hour: "numeric", minute: "2-digit" });
    return `${s.words.replace(/\.$/, "")}, read ${clock} ET.`;
  }
  // ---- end ISAF §1
  // ---- PR 1: the roster in its league's sections — the IR slot and the taxi squad apart; a bench player who cannot
  // play this week (bye, NFL IR, his game started) stays on the Bench with the reason beside him
  const slotOf = (r: TeamRosterRow) => (r.reason === "IR slot" ? "ir" : r.reason === "taxi squad" ? "taxi" : null);
  const bench = $derived(
    (data?.roster ?? []).filter((r) =>
      showSubmitted
        ? !r.submitted && r.role !== "empty" && !(r.role === "unplayable" && slotOf(r))
        : shared
          ? !r.recommended && r.role !== "empty" && !(r.role === "unplayable" && slotOf(r))
          : r.role === "bench" || (r.role === "unplayable" && !slotOf(r)),
    ),
  );
  const ir = $derived((data?.roster ?? []).filter((r) => r.role === "unplayable" && slotOf(r) === "ir" && !(showSubmitted ? r.submitted : isOurs(r))));
  const taxi = $derived((data?.roster ?? []).filter((r) => r.role === "unplayable" && slotOf(r) === "taxi" && !(showSubmitted ? r.submitted : isOurs(r))));
  const sections = $derived(
    [
      { key: "starters", title: "Starters", rows: starters },
      { key: "bench", title: "Bench", rows: bench },
      { key: "ir", title: "IR", rows: ir },
      { key: "taxi", title: "Taxi squad", rows: taxi },
    ].filter((s) => s.rows.length || s.key === "starters" || s.key === "bench"),
  );
  // ---- ISAF build review §2: the dynasty picks module (PR 3's MyPicks) under the roster, with a jump link in the head.
  // Dynasty from the answer's own rules (else the league's scoring line, as the header reads it); the link shows once
  // the module has something to show (a dynasty league outside Sleeper says so, a redraft roster fetches nothing).
  // (the answer must be this league's and this roster's: on a switch the old answer never mounts the module for the new one)
  const dynasty = $derived(
    data !== null &&
      String(data.league_id) === String(league) &&
      data.roster_id === viewed &&
      isDynasty(data.rules?.league_type, options.find((o) => o.league_id === league)?.scoring_label),
  );
  let picksShown = $state(false);
  function jumpToPicks(e: MouseEvent) {
    e.preventDefault(); // the router's URL stays as it is (no "#" entry); the section scrolls into view and takes focus
    const el = document.getElementById("team-picks");
    el?.scrollIntoView({ behavior: "smooth", block: "start" });
    el?.focus({ preventScroll: true });
  }
  const REASON: Record<string, string> = {
    "IR slot": "IR",
    "taxi squad": "Taxi",
    bye: "Bye",
    "NFL injured reserve": "NFL IR",
    "game started (bench)": "Locked · bench",
    "no NFL team": "No NFL team",
  };

  // ---- V-2 (Wave I-H): "Your calls this season" — this roster's weeks on the decision record (GET /api/record?team=
  // `decisions.team`): what you started, what our lineup would have scored, the best possible, Sleeper's projections
  // as a lineup when we have them, the close calls and how they landed. Nothing when the league keeps no record.
  const rec = new Remote<RecordAnswer>();
  $effect(() => rec.load(team === null || other ? null : recordTeamPath(league, team), onauth)); // PR 1: My Team's only
  const mine = $derived(rec.data?.decisions?.team ?? null);
  const callWeeks = $derived((mine?.weeks ?? []).filter((w) => w.calls.length));
  const rebuilt = $derived((mine?.weeks ?? []).some((w) => w.record_source === "reconstructed"));
  const pts = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toFixed(1));
  // ---- end V-2

  // 1_Team_Hub.py's "How to read this", the screen's own words
  const HOWTO =
    "- **Lineup value** is the projected points of the best lineup you can start this week, in your league's scoring, with FLEX and superflex filled by whoever is worth most there. The rank next to it is where that puts you in the league.\n" +
    "- **Margin** is how much your lineup loses without that starter. The smallest one is your **closest call**: check the news on those two players before kickoff.\n" +
    "- **Next 4 weeks** adds up your best lineup for each of the next four weeks, byes and injuries included. Low here but high this week? Look for cover now.\n" +
    "- **Depth (bench lineup)** is the best legal lineup your bench alone could field this week if every starter sat: usable depth, not raw bench points — a surplus at one position counts only as far as it fits a slot. Low depth means one injury hurts: a trade or a claim for a starter matters more to you than to most.\n" + // ---- II-4
    "- **By slot**: each starting slot apart (RB1 and RB2, each FLEX): the player you start there, his projected points, against the player every other team starts at the same slot — the league's average (the tick) and its best (the end of the scale). An orange bar is below the average: that is where a claim or a trade helps most. Under the bars: each position's starters added up, and usable depth — the best lineup your bench alone could field, not the bench's raw points."; // ---- II-0

  // ---- ISAF Week & Team: the row's slot column and its ONE status line (no "we'd start / bench him": the views say
  // which lineup this is; acquisition and margin are on the player card)
  function rowSlot(r: TeamRosterRow, section: string): string {
    if (section !== "starters") return section === "ir" ? "IR" : section === "taxi" ? "Taxi" : "BN";
    if (showSubmitted) return r.submitted_slot ? slotLabel(r.submitted_slot) : "Start";
    return shared ? (r.recommended_slot ?? slotLabel(r.slot)) : slotLabel(r.slot);
  }
  function rowStatus(r: TeamRosterRow): { words: string | null; warn: boolean } {
    const gate = (r as TeamRosterRow & { availability?: { why: string; sits: boolean } | null }).availability ?? null;
    if (gate) return { words: gate.why, warn: true }; // ---- IS-2: the one definition's status, source and date
    if (r.report_status && r.report_status !== "Active") return { words: r.report_status, warn: true }; // an unresolved status survives every view
    if (r.role === "unplayable") return { words: REASON[r.reason ?? ""] ?? r.reason ?? "Can't play", warn: true };
    if (r.is_locked) return { words: "Locked · game started", warn: false };
    if (r.no_projection) return { words: "No projection", warn: false }; // ---- IG-1
    const opp = (r as TeamRosterRow & { opponent?: string | null }).opponent;
    return { words: opp ? `vs ${opp}` : null, warn: false };
  }
  // ---- IH-2: an MFL league's roster freshness ("MFL rosters updated 4:05 AM ET ›", the exact day and time on tap) — My
  // Week's IG-3 line, on the page that shows the roster
  function rosterRead(iso: string | null | undefined): { clock: string; exact: string; ago: string } | null {
    if (!iso) return null;
    const t = new Date(iso);
    if (Number.isNaN(t.getTime())) return null;
    const exact = t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    const clock = t.toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" });
    return { clock: `${clock} ET`, exact: `${exact} ET`, ago: ago(iso) };
  }
  // ---- end IH-2
</script>

<main class="space-y-4" data-testid="team" data-viewing={other ? "other" : "mine"}>
  {#if team === null}
    <p class="ll-empty" data-testid="pick-team-first">Pick your team above: this screen then shows where your roster ranks in the league, slot by slot.</p>
  {:else if error}
    <p class="ll-error" data-testid="error">{error}</p>
  {:else if !data}
    <div class="space-y-3" aria-label="Loading" data-testid="loading">
      <div class="ll-skel h-16"></div>
      <div class="ll-skel h-96"></div>
    </div>
  {:else}
    <!-- ---- PR 1: a compact head that names the team on screen — My Team, or clearly another manager's roster -->
    <header class="space-y-1" data-testid="team-head">
      <p class="ll-context" data-testid="team-label">
        {#if other}<span class="font-bold text-warn">Another manager's roster</span> · {/if}Week {data.value.week}
      </p>
      <div class="flex flex-wrap items-end justify-between gap-x-3 gap-y-1.5">
        <div class="min-w-0">
          <h1 class="ll-display text-2xl leading-tight text-ink wide:text-3xl" data-testid="team-name">{data.team_name}</h1>
          <p class="text-sm text-ink-2" data-testid="team-meta">
            {[data.manager_name, data.season ? `${data.season.wins}-${data.season.losses}` : null, data.season?.standing ? `${ordinal(data.season.standing)} in the standings` : null]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        <!-- ---- ISAF build review §2: Team film and Watchlist are the header's own row (Roster · Season outlook · Team film
             · Watchlist), so they are not repeated here; on a dynasty roster, one tap down to its picks -->
        {#if dynasty && picksShown}
          <nav class="flex flex-wrap gap-2" aria-label="Team shortcuts" data-testid="team-links">
            <a class="ll-control inline-flex min-h-11 items-center gap-1 text-sm font-semibold" href="#team-picks" onclick={jumpToPicks} data-testid="team-picks-link"
              >{other ? "Their picks" : "My picks"} <span aria-hidden="true">↓</span></a
            >
          </nav>
        {/if}
      </div>
    </header>
    {#if other}
      <p class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-warn bg-sunken px-3 py-2 text-sm text-ink-2" data-testid="team-other">
        <span>You are looking at {data.team_name}'s roster. My Team{myName ? ` is ${myName}` : ""} — viewing this roster does not change it.</span>
        <a class="ll-link font-semibold" href={withContext("/team", ctx)} data-testid="team-back-mine">Back to My Team ›</a>
      </p>
    {/if}

    <div class="grid grid-cols-1 gap-4 wide:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] wide:items-start">
      <div class="space-y-4">
        <Card pad={false} testid="team-roster">
          <!-- ---- ISAF §1: which lineup this is — the submitted one (and when it was read) or our recommended one -->
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3 py-2 text-sm" data-testid="roster-lineup-source">
            <p class="text-ink-2" data-testid="roster-lineup-words">
              {#if showSubmitted}<span class="font-semibold text-ink">Submitted</span> · {subRead(sub)}{:else if shared}<span class="font-semibold text-ink">Recommended</span> — the
                same lineup My Week suggests{sub?.known ? "" : "; we could not read the lineup you submitted"}.{:else}<span class="font-semibold text-ink">Highest projection</span> — the
                most projected points on paper{sub?.known ? "" : "; we could not read the lineup you submitted"}. The recommended lineup is not available right now.{/if}
            </p>
            {#if sub?.known}
              <div class="flex gap-1" role="group" aria-label="Which lineup">
                <button type="button" class="ll-control px-3 text-sm" aria-pressed={showSubmitted} onclick={() => (lineupView = "submitted")} data-testid="roster-view-submitted"
                  >Submitted</button
                >
                <button type="button" class="ll-control px-3 text-sm" aria-pressed={!showSubmitted} onclick={() => (lineupView = "recommended")} data-testid="roster-view-recommended"
                  >{ourLabel}</button
                >
              </div>
            {/if}
          </div>
          {#if shared?.as_of || data.value?.week}
            <p class="border-b border-line px-3 py-1.5 text-xs text-ink-3" data-testid="roster-as-of">
              {#if shared?.as_of}Recommendation as of {asOf(shared.as_of)}{:else}Projections for week {data.value.week}{/if}
            </p>
          {/if}
          {#each sections as sec (sec.key)}
            <section class="border-t border-line first:border-t-0" aria-labelledby={`roster-h-${sec.key}`} data-testid={`roster-section-${sec.key}`}>
              <h2 id={`roster-h-${sec.key}`} class="ll-label flex items-baseline justify-between px-3 pt-2.5 pb-1">
                <span>{sec.title} <span class="tabnum font-normal text-ink-3">{sec.rows.filter((r) => r.role !== "empty").length}</span></span><span class="w-12 text-right" data-testid="roster-proj-head">Proj</span>
              </h2>
              {#if !sec.rows.length}
                <p class="px-3 pb-2.5 text-sm text-ink-3">Nobody here this week.</p>
              {:else}
                <ul class="divide-y divide-line">
                  {#each sec.rows as r, i (`${r.role === "empty" || !r.sleeper_id ? "open" : r.sleeper_id}-${i}`)}
                    <li>
                      {#if r.role === "empty"}
                        <!-- ---- IN-5: an open spot's next step, as on My Week: Waivers at its position -->
                        <div class="flex min-h-14 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2 text-base text-ink-3" data-testid="roster-open">
                          <span>{slotLabel(r.slot)}: nobody can play it this week</span>
                          {#if !other}<a class="ll-link text-sm font-semibold" href={withContext(waiversFor(r.slot_type ?? r.slot), ctx)} data-testid="roster-open-waivers"
                              >Find one on Waivers ›</a
                            >{/if}
                        </div>
                      {:else}
                        {@const st = rowStatus(r)}
                        <TeamLineupRow
                          slot={rowSlot(r, sec.key)}
                          name={r.player_name ?? ""}
                          href={r.gsis_id ? withContext(`/player/${r.gsis_id}`, ctx) : r.unit && r.sleeper_id ? withContext(`/player/${encodeURIComponent(r.sleeper_id)}`, ctx) : null}
                          headshot={r.headshot_url ?? null}
                          team={r.team ?? null}
                          status={st.words}
                          warn={st.warn}
                          value={r.role === "unplayable" ? "—" : f1(r.value)}
                          testid={`roster-${r.role}`}
                        />
                      {/if}
                    </li>
                  {/each}
                </ul>
              {/if}
            </section>
          {/each}
          {#if highestDiff && (highestDiff.in.length || highestDiff.out.length || shared?.totals)}
            <details class="border-t border-line px-3 py-1 text-sm text-ink-2" data-testid="roster-highest">
              <summary class="inline-flex min-h-11 cursor-pointer items-center gap-1 font-semibold text-accent"><span class="chev" aria-hidden="true">›</span>Highest projection</summary>
              <div class="space-y-1 pb-2">
                {#if highestDiff.in.length}
                  <p data-testid="roster-highest-diff">On paper the most points start {highestDiff.in.map((r) => r.player_name).join(", ")}{highestDiff.out.length ? ` over ${highestDiff.out.map((r) => r.player_name).join(", ")}` : ""}.
                    The recommendation differs where a call (an injury, a lock) says so.</p>
                {:else}<p data-testid="roster-highest-same">The recommended lineup is also the highest-projected one.</p>{/if}
                {#if shared?.totals}<p class="tabnum" data-testid="roster-highest-totals">Recommended {f1(shared.totals.recommended)} · Highest projection {f1(shared.totals.highest)}{shared.totals.submitted !== null ? ` · Submitted ${f1(shared.totals.submitted)}` : ""}</p>{/if}
              </div>
            </details>
          {/if}
        </Card>
        <!-- ---- IH-2: an MFL league's own roster freshness, under the roster it qualifies (My Week's IG-3 words) -->
        {#if data.roster_updated_at}
          {@const mu = rosterRead(data.roster_updated_at)}
          {#if mu}
            <details class="-mt-2 text-xs leading-snug text-ink-3" data-testid="team-mfl-updated">
              <summary class="inline-flex min-h-9 cursor-pointer items-center gap-1"
                >{data.roster_source ?? "MFL"} rosters updated <time datetime={data.roster_updated_at} title={mu.exact} data-testid="team-mfl-updated-time">{mu.clock}</time>
                <span class="chev" aria-hidden="true">›</span></summary
              >
              <p class="mt-1" data-testid="team-mfl-updated-exact">
                This roster was read from MyFantasyLeague {mu.exact} ({mu.ago}); {APP_NAME} reads it again after 10 minutes. The projections are the morning build's.
              </p>
            </details>
          {/if}
        {/if}
        <!-- ---- end IH-2 -->
        <!-- ---- ISAF build review §2 (PR 3's mount): the dynasty-only picks module right after the roster — never on a redraft
             or keeper roster (nothing is fetched there); the viewed roster's picks, refetched on a league or roster change -->
        {#if dynasty && viewed !== null}
          <div id="team-picks" class="scroll-mt-28" tabindex="-1" data-testid="team-picks">
            <MyPicks {league} team={viewed} {onauth} dynasty={true} title={other ? `${data.team_name}'s picks` : "My picks"} {ctx} onshown={(v) => (picksShown = v)} />
          </div>
        {/if}
      </div>

      <div class="space-y-4">
        <!-- ---- PR 1: the analysis, collapsed: lineup strength, the season outlook and the decision history -->
        <Expander title="Analysis" caption="Lineup strength, season outlook, your calls" testid="team-analysis" initiallyOpen={route.current.params.get("analysis") === "1"}>
          <div class="space-y-4 pt-1">
            <p class="text-base leading-snug" data-testid="team-answer"><Md text={teamAnswer(data)} {ctx} /></p>
            <div class="grid grid-cols-2 gap-2" data-testid="team-tiles">
              <StatTile label="Lineup value" value={f1(data.value.lineup_value)} caption={rank("lineup_value") ? `${ordinal(rank("lineup_value")!.league_rank)} of ${rank("lineup_value")!.n_rosters} · ${data.value.week_label}` : null} size="lg" />
              <StatTile label={`Next ${data.value.horizon_weeks} weeks`} value={f1(data.value.horizon_value)} caption={rank("horizon_value") ? `${ordinal(rank("horizon_value")!.league_rank)} of ${rank("horizon_value")!.n_rosters} · ${data.value.horizon_label}` : null} size="lg" />
              <!-- ---- II-4: usable depth, defined (the best legal lineup the bench fields; not raw bench points) -->
              <StatTile label="Depth (bench lineup)" value={f1(data.value.bench_value)} caption={rank("bench_value") ? `${ordinal(rank("bench_value")!.league_rank)} of ${rank("bench_value")!.n_rosters} · best legal lineup from the bench` : "best legal lineup from the bench"} size="lg" />
              <StatTile
                label="Record"
                value={data.season ? `${data.season.wins}-${data.season.losses}` : "—"}
                caption={data.season?.standing ? `${ordinal(data.season.standing)} in the standings` : null}
                size="lg"
              />
            </div>
            <Card title="This week" testid="team-week">
              {#if closestCall(data)}<p class="text-base leading-snug"><Md text={closestCall(data)} {ctx} /></p>{/if}
              {#if data.value.worst_week != null && data.value.horizon_weeks > 1}
                <p class="mt-2 text-base text-ink-2">Toughest week ahead: week {data.value.worst_week} ({f1(data.value.worst_week_value)}).</p>
              {/if}
              {#if data.value.empty_slots || (data.value.n_questionable ?? 0) > 0}
                <p class="mt-2 text-sm text-warn">
                  Heads-up: {[data.value.empty_slots ? `nobody can play ${data.value.empty_slots} this week` : null, (data.value.n_questionable ?? 0) > 0 ? `${data.value.n_questionable} questionable starter${data.value.n_questionable === 1 ? "" : "s"}` : null]
                    .filter(Boolean)
                    .join("; ")}.
                </p>
              {/if}
              {#if acquiredLine(data)}<p class="mt-2 text-sm leading-snug text-ink-2"><Md text={acquiredLine(data)} {ctx} /></p>{/if}
            </Card>

            <!-- ---- II-0 (Wave I-I): strength by slot, one metric over one population — each starting slot apart (RB1, RB2,
            each FLEX), the player you start there against every roster's starter at the same slot; group totals and usable
            depth as the secondary lines (decisions.strength_by_slot; METRICS § "Strength by slot, fixed") -->
            {#if data.strength_by_slot?.slots?.length}
              {@const sb = data.strength_by_slot}
              {@const sbMax = Math.max(1, ...sb.slots.map((s) => Math.max(s.league.best ?? 0, s.value ?? 0)))}
              <Card title="Strength by slot vs the league" testid="team-slots">
                <div class="space-y-3">
                  {#each sb.slots as s, ix (`${s.slot}#${ix}`)}
                    {@const avg = s.league.avg}
                    <div data-testid="slot-bar" data-slot={s.slot}>
                      <Bar
                        value={s.value}
                        max={sbMax}
                        mark={avg}
                        markLabel="league average"
                        display={s.value == null ? "—" : s.league.rank ? `${f1(s.value)} · ${ordinal(s.league.rank)} of ${s.league.n}` : f1(s.value)}
                        color={avg == null || s.value == null || s.value >= avg ? "var(--ll-series-1)" : "var(--ll-div-hot)"}
                      >
                        {#snippet labelSnippet()}
                          <span class="font-semibold text-ink">{slotLabel(s.slot)}</span>
                          ·
                          {#if !s.player}<span class="text-warn">empty</span>
                          {:else if s.player.unit}<span class="inline-flex items-center gap-1 align-middle" data-testid="slot-unit"
                              ><TeamBadge team={s.player.team} /><a
                                class="ll-name"
                                href={withContext(`/player/${encodeURIComponent(s.player.sleeper_id ?? "")}`, ctx)}>{s.player.short_name ?? s.player.player_name}</a
                              ></span
                            >
                          {:else if s.player.gsis_id}<a class="ll-name" href={withContext(`/player/${s.player.gsis_id}`, ctx)}>{s.player.player_name}</a
                            >{:else}{s.player.player_name}{/if}
                          {#if s.is_locked}<span class="text-xs text-ink-3"> (locked)</span>{/if}
                        {/snippet}
                      </Bar>
                      <p class="mt-0.5 text-xs text-ink-3" data-testid="slot-league">
                        {#if avg != null}League average {f1(avg)}, best {f1(s.league.best)} at {slotLabel(s.slot)}{s.league.n_empty ? ` (${s.league.n_empty} empty)` : ""}.{/if}
                        {#if s.unvalued}No projection for him yet: not ranked.{/if}
                      </p>
                    </div>
                  {/each}
                </div>
                <p class="mt-3 text-xs text-ink-3" data-testid="slot-words">{sb.words} Orange: below the average.</p>
                <div class="mt-3 border-t border-line pt-2" data-testid="slot-groups">
                  <p class="text-sm text-ink-2">
                    <span class="font-semibold text-ink">By position, starters added up:</span>
                    {#each sb.groups.filter((g) => g.slots > 1) as g, i (`${g.slot_type}#${i}`)}{i ? " · " : " "}{slotLabel(g.slot_type)}
                      {f1(g.total)}{g.league.rank ? ` (${ordinal(g.league.rank)} of ${g.league.n}, average ${f1(g.league.avg)})` : ""}{/each}{sb.groups.some((g) => g.slots > 1) ? "." : " every position has one slot."}
                  </p>
                  {#if sb.depth.words}<p class="mt-1 text-sm text-ink-2" data-testid="slot-depth">{sb.depth.words}</p>{/if}
                </div>
              </Card>
            {:else}
            <!-- ---- end II-0 (the block below is the recorded answers' shape, before strength_by_slot) -->
            <Card title="Strength by slot vs the league" testid="team-slots">
              <div class="space-y-3">
                {#each data.slot_strength as s, ix (`${s.slot_type}#${ix}`)}
                  {@const v = s.top?.value ?? null}
                  {@const avg = s.league?.avg ?? null}
                  <div data-testid="slot-bar">
                    <Bar
                      value={v}
                      max={slotMax}
                      mark={avg}
                      markLabel="league average"
                      display={v == null ? "—" : s.league?.rank ? `${f1(v)} · ${ordinal(s.league.rank)}` : f1(v)}
                      color={avg == null || v == null || v >= avg ? "var(--ll-series-1)" : "var(--ll-div-hot)"}
                    >
                      {#snippet labelSnippet()}
                        <span class="font-semibold text-ink">{slotLabel(s.slot_type)}{s.slots > 1 ? ` ×${s.slots}` : ""}</span>
                        {#if s.top?.player_name}
                          ·
                          {#if s.top.unit}<!-- ---- IC-4: a team unit by its team: the badge, "Bengals QB" -->
                            <span class="inline-flex items-center gap-1 align-middle" data-testid="slot-unit"><TeamBadge team={s.top.team} /><a
                                class="ll-name"
                                href={withContext(`/player/${encodeURIComponent(s.top.sleeper_id ?? "")}`, ctx)}>{s.top.short_name ?? s.top.player_name}</a
                              ></span
                            >
                          {:else if s.top.gsis_id}<a class="ll-name" href={withContext(`/player/${s.top.gsis_id}`, ctx)}>{s.top.player_name}</a>{:else}{s.top.player_name}{/if}
                        {/if}
                      {/snippet}
                    </Bar>
                    <p class="mt-0.5 text-xs text-ink-3">
                      {#if s.league}League average {f1(s.league.avg)}, best {f1(s.league.best)}.{/if}
                      Next man up: {s.replacement_name ? `${s.replacement_short ?? s.replacement_name} (${f1(s.replacement_value)})` : s.top?.is_locked ? "locked" : "nobody"}.
                    </p>
                  </div>
                {/each}
              </div>
              <p class="mt-3 text-xs text-ink-3">The bar is your best starter at the slot this week; the tick is the league's average best starter there. Orange: below the average.</p>
            </Card>
            {/if}<!-- ---- II-0 -->

            <Card title={`The next ${data.weekly.length} weeks`} testid="team-horizon">
              <div class="space-y-3">
                {#each data.weekly as w, ix (`${w.week}#${ix}`)}
                  {@const mid = w.league?.median ?? null}
                  <div data-testid="week-bar">
                    <Bar
                      label={`Week ${w.week}`}
                      value={w.lineup_value}
                      max={weekMax}
                      mark={mid}
                      markLabel="league middle"
                      display={w.league?.rank ? `${f1(w.lineup_value)} · ${ordinal(w.league.rank)} of ${w.league.n}` : f1(w.lineup_value)}
                      color={mid == null || w.lineup_value == null || w.lineup_value >= mid ? "var(--ll-series-1)" : "var(--ll-div-hot)"}
                    />
                  </div>
                {/each}
              </div>
              <p class="mt-3 text-xs text-ink-3">Your best lineup each week, byes and injuries included; the tick is the league's middle team that week.</p>
            </Card>

            <!-- ---- V-2 (Wave I-H): your calls this season (GET /api/record?team= `decisions.team`; METRICS § "The decision record") -->
            {#if mine?.available && mine.season_totals}
              {@const tot = mine.season_totals}
              {@const market = tot.market !== null}
              <Card title="Your calls this season" testid="team-calls">
                <div class="space-y-2.5">
                  {#if mine.sentences.season}<p class="text-base leading-snug" data-testid="team-calls-season">{mine.sentences.season}</p>{/if}
                  <table class="w-full table-fixed border-collapse text-base" data-testid="team-calls-table">
                    <thead>
                      <tr class="ll-label border-b border-line text-left">
                        <th class="w-[3.5rem] py-1.5 font-semibold">Week</th>
                        <th class="py-1.5 pl-2 text-right font-semibold">You</th>
                        <th class="py-1.5 pl-2 text-right font-semibold">Ours</th>
                        <th class="py-1.5 pl-2 text-right font-semibold">Best</th>
                        {#if market}<th class="py-1.5 pl-2 text-right font-semibold">Sleeper</th>{/if}
                      </tr>
                    </thead>
                    <tbody>
                      {#each mine.weeks as w, ix (`${w.week}#${ix}`)}
                        <tr class="border-b border-line">
                          <td class="tabnum py-1.5">{w.week}{w.record_source === "reconstructed" ? "*" : ""}</td>
                          <td class="tabnum py-1.5 pl-2 text-right">{pts(w.submitted)}</td>
                          <td class="tabnum py-1.5 pl-2 text-right">{pts(w.app)}</td>
                          <td class="tabnum py-1.5 pl-2 text-right">{pts(w.optimum)}</td>
                          {#if market}<td class="tabnum py-1.5 pl-2 text-right">{pts(w.market)}</td>{/if}
                        </tr>
                      {/each}
                      <tr class="font-bold" data-testid="team-calls-total">
                        <td class="py-1.5">Season</td>
                        <td class="tabnum py-1.5 pl-2 text-right">{pts(tot.submitted)}</td>
                        <td class="tabnum py-1.5 pl-2 text-right">{pts(tot.app)}</td>
                        <td class="tabnum py-1.5 pl-2 text-right">{pts(tot.optimum)}</td>
                        {#if market}<td class="tabnum py-1.5 pl-2 text-right">{pts(tot.market)}</td>{/if}
                      </tr>
                    </tbody>
                  </table>
                  {#if mine.sentences.market}<p class="text-sm leading-snug text-ink-2" data-testid="team-calls-market">{mine.sentences.market}</p>{/if}
                  {#if mine.sentences.calls}<p class="text-sm leading-snug text-ink-2" data-testid="team-calls-calls">{mine.sentences.calls}</p>{/if}
                  {#if mine.sentences.news}<p class="text-sm leading-snug text-ink-2" data-testid="team-calls-news">{mine.sentences.news}</p>{/if}
                  {#if callWeeks.length}
                    <Expander title="The close calls, week by week" testid="team-calls-list">
                      <ul class="space-y-1.5 text-base leading-snug">
                        {#each callWeeks as w, ix (`${w.week}#${ix}`)}
                          {#each w.calls as c, jx (`${c.call_rank}#${jx}`)}
                            <li><span class="font-semibold">Week {w.week}:</span> {c.words}</li>
                          {/each}
                        {/each}
                      </ul>
                    </Expander>
                  {/if}
                  {#if rebuilt}<p class="text-xs leading-snug text-ink-3">* Played before this record existed: rebuilt after kickoff from the projections locked then, with the final injury report — kinder to us than a real Thursday call.</p>{/if}
                  <p class="text-xs text-ink-3"><a class="ll-link" href={withContext("/about", ctx)} data-testid="team-calls-league">The whole league's record</a></p>
                </div>
              </Card>
            {/if}
            <!-- ---- end V-2 -->
            {#if data.season}
              <p class="text-sm text-ink-2" data-testid="team-season">
                Season so far: {data.season.wins}-{data.season.losses}{data.season.all_play_win_pct != null ? ` · against everyone ${fmt.pct(data.season.all_play_win_pct)}` : ""}{data.season.luck_wins != null
                  ? ` · luck ${data.season.luck_wins > 0 ? "+" : ""}${data.season.luck_wins.toFixed(2)} wins`
                  : ""}{data.season.avg_bench_points_left != null ? ` · ${f1(data.season.avg_bench_points_left)} per week left on the bench (hindsight)` /* II-4 */ : ""}.
                <a class="ll-link" href={withContext("/league?view=rosters", ctx)} data-testid="team-every-roster">Every roster</a>
              </p>
            {/if}
            <Expander title="How to read this" testid="howto">
              <div class="text-base leading-snug">{@html md(HOWTO)}</div>
            </Expander>
          </div>
        </Expander>
      </div>
    </div>
  {/if}
</main>
