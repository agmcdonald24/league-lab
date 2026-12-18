// The API on fixtures (web/fixtures/*.json, see web/README.md § "Fixtures"): every /api call of a browser context is
// answered here (Playwright route interception), so the e2e checks and the first-content measurement run with no
// API, no database and no Sleeper. The beta password gate is simulated (password FIXTURE_PASSWORD) when `gate` is on.
import {
  expect,
  type BrowserContext,
  type Locator,
  type Page,
  type Route,
} from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const FIXTURES = join(import.meta.dirname, "..", "fixtures");
export const FIXTURE_PASSWORD = "fixture-beta";
export const DYNASTY = "1321941740235550720";
export const SCRUBS = "1389709692405551104";
export const TEST_LEAGUE = "9000000000000000001";

export interface FixtureApi {
  calls: string[]; // every /api path + query asked, in order
  signedIn: boolean;
}

// ---- II-3: the Stats Explorer's answers, recorded from the API (api/tests/test_ii3.py::test_record_e2e_answers) and keyed
// by the request's path + sorted query; a key that was not recorded answers 404 (the spec says which ones it uses)
let ii3: Record<string, { status: number; body: unknown }> | null = null;
function statsFrame(q: URLSearchParams): string | null {
  if (ii3 === null) {
    const f = join(FIXTURES, "ii3", "api_ii3.json");
    ii3 = existsSync(f)
      ? (JSON.parse(readFileSync(f, "utf8")) as typeof ii3)
      : {};
  }
  const sorted = [...q.entries()].sort(([a], [b]) => a.localeCompare(b));
  const hit = ii3![`/api/players?${new URLSearchParams(sorted).toString()}`];
  return hit ? JSON.stringify(hit.body) : null;
}
// ---- end II-3

function file(name: string): string | null {
  const p = join(FIXTURES, name);
  return existsSync(p) ? readFileSync(p, "utf8") : null;
}

// ---- DY-8b: GET /api/film on fixtures — the level's catalog (web/fixtures/film/film_<level>.json, made by
// make_film_fixtures.py), filtered and paged the way docs/FILM_ROOM.md describes
interface FixtureFilm {
  season: number;
  week: number | null;
  section: string;
  channel_id: string;
  player: { name: string; position: string };
}
function filmList(q: URLSearchParams): string | null {
  const level = q.get("level") === "college" ? "college" : "nfl";
  const raw = file(`film/film_${level}.json`);
  if (raw === null) return null;
  const d = JSON.parse(raw) as { items: FixtureFilm[] };
  const num = (k: string) => (q.get(k) ? Number(q.get(k)) : null);
  const season = num("season");
  const week = num("week");
  const text = (q.get("q") ?? "").trim().toLowerCase();
  const items = d.items.filter(
    (f) =>
      (season === null || f.season === season) &&
      (week === null || f.week === week) &&
      (!q.get("position") || f.player.position === q.get("position")) &&
      (!q.get("type") || f.section === q.get("type")) &&
      (!q.get("channel") || f.channel_id === q.get("channel")) &&
      (!text || f.player.name.toLowerCase().includes(text)),
  );
  const page = num("page") ?? 1;
  const per = Math.min(num("per_page") ?? 20, 50);
  return JSON.stringify({ ...d, items: items.slice((page - 1) * per, page * per), total: items.length, page, per_page: per });
}
// ---- end DY-8b

const json = (route: Route, status: number, body: string) =>
  route.fulfill({
    status,
    contentType: "application/json",
    headers: { "Cache-Control": "private, max-age=120" },
    body,
  });

const err = (route: Route, status: number, error: string) =>
  json(route, status, JSON.stringify({ error }));

// ---- DY-8b round 3 · the player card (web/fixtures/film/card, made by make_card_fixtures.py; docs/FILM_ROOM.md "Round 3
// contract"): Cook's and Purdy's card film (round-3 FilmItems: source_priority, playback), Cook's card and 2026 game rows,
// the box score GET /api/player/{gsis}/film/line computed from the game rows the way the API does (the game's numbers,
// the season average over his played games of that season and phase with the game included, null left out metric by
// metric), and a search over the league's players where no search file was recorded. null → the files above answer.
const LINE_METRICS: Record<string, [string, string][]> = {
  QB: [["attempts", "Attempts"], ["passing_yards", "Passing yards"], ["passing_tds", "Passing TDs"], ["passing_interceptions", "Interceptions"], ["rushing_yards", "Rushing yards"]],
  RB: [["carries", "Carries"], ["rushing_yards", "Rushing yards"], ["targets", "Targets"], ["receptions", "Catches"], ["receiving_yards", "Receiving yards"]],
  WR: [["targets", "Targets"], ["receptions", "Catches"], ["receiving_yards", "Receiving yards"], ["target_share", "Target share"], ["offense_snap_pct", "Snap share"]],
};
LINE_METRICS.TE = LINE_METRICS.WR;
type GameRowFx = Record<string, unknown> & { game_id?: string; season: number; season_type?: string; played?: boolean };
function cardRows(league: string | null, gsis: string): GameRowFx[] | null {
  const own = file(`film/card/games_${gsis}.json`);
  if (own !== null) return JSON.parse(own) as GameRowFx[];
  const all = JSON.parse(file(`games_${league}.json`) ?? "{}") as Record<string, GameRowFx[]>;
  return all[gsis] ?? null;
}
function cardOf(league: string | null, gsis: string): { position?: string; league_name?: string } | null {
  const raw = file(`player/${league}_${gsis}.json`) ?? file(`film/card/card_${gsis}.json`);
  return raw === null ? null : (JSON.parse(raw) as { position?: string; league_name?: string });
}
function cardFixture(p: string, q: URLSearchParams): { status: number; body: string } | null {
  let m: RegExpMatchArray | null;
  const ok = (body: string | null) => (body === null ? null : { status: 200, body });
  if ((m = p.match(/^\/api\/player\/([^/]+)\/film$/))) {
    const raw = file(`film/card/player_${decodeURIComponent(m[1])}.json`);
    if (raw === null) return null;
    const d = JSON.parse(raw) as { items: { season: number }[]; season: number | null };
    const season = Number(q.get("season")) || d.season;
    return ok(JSON.stringify({ ...d, season, items: d.items.filter((f) => f.season === season) }));
  }
  if ((m = p.match(/^\/api\/player\/([^/]+)\/games$/))) {
    const raw = file(`film/card/games_${decodeURIComponent(m[1])}.json`);
    if (raw === null) return null;
    const season = Number(q.get("season"));
    const rows = JSON.parse(raw) as GameRowFx[];
    return ok(JSON.stringify({ games: season ? rows.filter((r) => r.season === season) : rows }));
  }
  if ((m = p.match(/^\/api\/player\/([^/]+)\/film\/line$/))) {
    const gsis = decodeURIComponent(m[1]);
    const league = q.get("league");
    const gameId = q.get("game_id");
    const rows = cardRows(league, gsis);
    const c = cardOf(league, gsis);
    const game = rows?.find((r) => r.game_id === gameId && r.played !== false);
    if (!rows || !c || !game) return { status: 404, body: "No line for this game." };
    const pos = c.position ?? "";
    const same = rows.filter((r) => r.season === game.season && (r.season_type ?? "REG") === (game.season_type ?? "REG") && r.played !== false);
    const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null);
    const avg = (k: string) => {
      const xs = same.map((r) => num(r[k])).filter((v): v is number => v !== null);
      return xs.length ? Math.round((xs.reduce((a, b) => a + b, 0) / xs.length) * 1000) / 1000 : null;
    };
    const defs: [string, string][] = [...(LINE_METRICS[pos] ?? []), ["points", "Fantasy points"], ["expected_points", "Expected points"]];
    return ok(
      JSON.stringify({
        position: pos,
        scoring: c.league_name ?? null,
        game_id: gameId,
        season: game.season,
        phase: (game.season_type ?? "REG") === "POST" ? "post" : "regular",
        sample_n: same.length,
        metrics: defs.map(([key, label]) => ({ key, label, game: num(game[key]), season_avg: avg(key) })),
        words: null,
      }),
    );
  }
  if ((m = p.match(/^\/api\/player\/([^/]+)$/)) && file(`player/${q.get("league")}_${decodeURIComponent(m[1])}.json`) === null && q.get("league") === TEST_LEAGUE)
    return ok(file(`film/card/card_${decodeURIComponent(m[1])}.json`));
  if (p === "/api/search" && file(`search_${q.get("league")}.json`) === null) {
    const all = JSON.parse(file(`players_${q.get("league")}.json`) ?? "{}") as { players?: { gsis_id: string; player_name: string; position: string; teams?: string; rostered_by_team?: string | null }[] };
    const norm = (x: string) => x.toLowerCase().replace(/[^a-z ]/g, "");
    const want = norm(q.get("q") ?? "");
    const hits = (all.players ?? [])
      .filter((r) => want.length > 1 && norm(r.player_name).includes(want))
      .slice(0, 8)
      .map((r) => ({
        gsis_id: r.gsis_id,
        player_name: r.player_name,
        position: r.position,
        nfl_team: r.teams ?? null,
        rostered_by_team: r.rostered_by_team ?? null,
        is_free_agent: !r.rostered_by_team,
        label: [r.player_name, r.position, r.teams, r.rostered_by_team].filter(Boolean).join(" · "),
      }));
    return ok(JSON.stringify(hits));
  }
  return null;
}
// ---- end DY-8b round 3 · the player card

/** Answer /api/* from the fixture files. `gate`: start signed out (the password screen first). */
export async function serveFixtures(
  context: BrowserContext,
  opts: { gate?: boolean } = {},
): Promise<FixtureApi> {
  const api: FixtureApi = { calls: [], signedIn: !opts.gate };
  // headshots (static.www.nfl.com): never fetched by a test — the app falls back to the silhouette
  await context.route(/^https:\/\/static\.www\.nfl\.com\//, (route) =>
    route.abort(),
  );
  await context.route(/\/api\//, async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const p = url.pathname;
    const q = url.searchParams;
    api.calls.push(p + url.search);
    if (p === "/api/session")
      return json(
        route,
        200,
        JSON.stringify({ gate: !!opts.gate, signed_in: api.signedIn }),
      );
    if (p === "/api/login" && req.method() === "POST") {
      const body = req.postDataJSON() as { password?: string };
      if (body?.password !== FIXTURE_PASSWORD)
        return json(route, 401, JSON.stringify({ detail: "That is not it." }));
      api.signedIn = true;
      return json(route, 200, JSON.stringify({ ok: true, token: "fixture" }));
    }
    if (!api.signedIn)
      return json(
        route,
        401,
        JSON.stringify({
          detail: "Private beta. Enter the password from your invite.",
        }),
      );
    let m: RegExpMatchArray | null;
    let body: string | null = null;
    // ---- DY-8b round 3 · the player card: its own answers first (cardFixture below)
    const card = cardFixture(p, q);
    if (card) return card.status === 200 ? json(route, 200, card.body) : err(route, card.status, card.body);
    // ---- end DY-8b round 3 · the player card
    if (p === "/api/leagues") {
      const u = q.get("username");
      if (u === null) body = file("leagues.json");
      else if (u.trim().toLowerCase() === "sleeper_down")
        return err(route, 502, "Sleeper did not answer");
      else {
        body = file(`leagues_user_${u.trim().toLowerCase()}.json`);
        if (!body) return err(route, 404, "no such Sleeper user");
      }
    } else if ((m = p.match(/^\/api\/leagues\/(\d+)\/rosters$/)))
      body = file(`rosters_${m[1]}.json`);
    else if (p === "/api/my-week")
      body = file(`my-week_${q.get("league")}_${q.get("team")}.json`);
    else if ((m = p.match(/^\/api\/player\/([^/]+)$/)))
      body = file(`player/${q.get("league")}_${decodeURIComponent(m[1])}.json`);
    else if (p === "/api/search")
      body = file(`search_${q.get("league")}.json`) ?? "[]";
    else if (p === "/api/status") body = file("status.json");
    // ---- IB-3: "Value to my lineup" (view=lineup&team=&who=): its own files; a `who` without one filters the saved list
    else if (p === "/api/ros" && q.get("view") === "lineup") {
      const base = `ros-lineup_${q.get("league")}_${q.get("team")}_${(q.get("position") ?? "ALL").toUpperCase()}`;
      const who = q.get("who");
      body = file(`${base}${who && who !== "all" ? `_${who}` : ""}.json`);
      if (
        body === null &&
        who &&
        who !== "all" &&
        (body = file(`${base}.json`)) !== null
      ) {
        const d = JSON.parse(body) as { players: { lineup_kind?: string }[] };
        body = JSON.stringify({
          ...d,
          who,
          players: d.players.filter((r) => r.lineup_kind === who),
        });
      }
    } // ---- end IB-3
    // ---- II-4: My roster outlook / Potential upgrades from IB-3's saved lineup lists (outlook = yours, upgrades = the rest;
    // the same numbers — the API's split moves none); a `_mine` file when there is one
    else if (
      p === "/api/ros" &&
      (q.get("view") === "outlook" || q.get("view") === "upgrades")
    ) {
      const base = `ros-lineup_${q.get("league")}_${q.get("team")}_${(q.get("position") ?? "ALL").toUpperCase()}`;
      const outlook = q.get("view") === "outlook";
      const all = file(`${base}.json`);
      const src = outlook ? (file(`${base}_mine.json`) ?? all) : all;
      if (src !== null) {
        const d = JSON.parse(src) as { players: { lineup_kind?: string }[] };
        const who = q.get("who");
        const keep = (k?: string) =>
          outlook
            ? k === "mine"
            : k !== "mine" && (!who || who === "all" || k === who);
        body = JSON.stringify({
          ...d,
          view: q.get("view"),
          players: d.players.filter((r) => keep(r.lineup_kind)),
        });
      }
    } // ---- end II-4
    else if (p === "/api/ros")
      body = file(
        `ros_${q.get("league")}_${(q.get("position") ?? "ALL").toUpperCase()}.json`,
      );
    else if (p === "/api/record") body = file(`record_${q.get("league")}.json`);
    else if (p === "/api/about")
      body = file(`about_${q.get("league")}.json`); // H1 (Wave H)
    else if (p === "/api/draft-intel")
      body = file(`draft-intel_${q.get("league")}.json`); // ---- DY-1: the draft history
    else if (p === "/api/dynasty")
      body = file(`dynasty_${q.get("league")}.json`); // ---- DY-3: the values (one flavour recorded)
    else if (p === "/api/rookies")
      body = file(`rookies_${q.get("league")}.json`); // ---- DY-5: the rookie board
    else if (p === "/api/prospects")
      body = file("prospects.json"); // ---- DY-7: our prospect board (one class recorded)
    else if (p === "/api/prospects/2027/5220473/film")
      body = file("prospect_film.json"); // ---- DY-8: one prospect's film recorded
    // ---- DY-8b: the Film Room's catalog (filtered here like the API) and a player's own film (web/fixtures/film)
    else if (p === "/api/film") body = filmList(q);
    else if ((m = p.match(/^\/api\/player\/([^/]+)\/film$/))) {
      const raw = file(`film/player_${decodeURIComponent(m[1])}.json`);
      if (raw !== null) {
        const d = JSON.parse(raw) as { items: { season: number }[]; season: number | null };
        const season = Number(q.get("season")) || d.season;
        body = JSON.stringify({ ...d, season, items: d.items.filter((f) => f.season === season) });
      }
    } else if ((m = p.match(/^\/api\/prospects\/(\d{4})\/([^/]+)\/film$/)) && file(`film/prospect_${m[1]}_${m[2]}.json`) !== null)
      body = file(`film/prospect_${m[1]}_${m[2]}.json`);
    // ---- end DY-8b
    else if (p === "/api/recap")
      body = file(`recap_${q.get("league")}.json`); // ---- DY-2: the season recap
    // ---- G3 research routes (Wave G): one file per league (the screens filter and sort on the phone)
    else if (p === "/api/trends") body = file(`trends_${q.get("league")}.json`);
    else if (p === "/api/matchups/defense")
      body =
        file(`matchups_defense_${q.get("league")}_${q.get("team")}.json`) ??
        file(`matchups_defense_${q.get("league")}.json`);
    else if (p === "/api/matchups/cb")
      body = file(`matchups_cb_${q.get("league")}_${q.get("team")}.json`);
    else if (p === "/api/players" && q.get("window"))
      body = statsFrame(q); // ---- II-3: the Stats frame (recorded answers)
    else if (p === "/api/players")
      body = file(`players_${q.get("league")}.json`);
    else if (p === "/api/receivers")
      body = file(`receivers_${q.get("league")}.json`);
    else if (p === "/api/compare") {
      const sides = JSON.parse(
        file(`compare_${q.get("league")}.json`) ?? "{}",
      ) as Record<string, unknown>;
      const a = sides[q.get("a") ?? ""];
      const b = sides[q.get("b") ?? ""];
      if (!a || !b)
        return err(
          route,
          404,
          "No numbers for that player in this league yet.",
        );
      body = JSON.stringify({ ...(sides._meta as object), a, b }); // saved sides of real answers + the answer's league block
    } else if ((m = p.match(/^\/api\/player\/([^/]+)\/games$/))) {
      const all = JSON.parse(
        file(`games_${q.get("league")}.json`) ?? "{}",
      ) as Record<string, { season: number }[]>;
      const rows = all[decodeURIComponent(m[1])];
      if (!rows) return err(route, 404, "No games for that player.");
      const season = Number(q.get("season"));
      body = JSON.stringify({
        games: season ? rows.filter((r) => r.season === season) : rows,
      });
    }
    if (body === null)
      return err(route, 404, `no fixture for ${p}${url.search}`);
    return json(route, 200, body);
  });
  return api;
}

// ---- the trade calculator's roster picker (the December 2026 redesign): the rosters are behind "+ Add player" — a
// dialog per side with the package's keys ticked; "Add N players" commits the side at once (one URL change, one
// evaluation). `pickPlayers` ticks and unticks keys on one side and commits; `chipNames` reads the package's chips.
export async function pickPlayers(
  page: Page,
  side: "give" | "get",
  check: string[] = [],
  uncheck: string[] = [],
) {
  await page.getByTestId(`add-${side}`).click();
  const dialog = page.getByTestId("roster-picker");
  await expect(dialog).toBeVisible();
  for (const id of check)
    await dialog
      .locator(`[data-testid="${side}-option"][data-id="${id}"] input`)
      .check();
  for (const id of uncheck)
    await dialog
      .locator(`[data-testid="${side}-option"][data-id="${id}"] input`)
      .uncheck();
  await dialog.getByTestId("picker-commit").click();
  await expect(dialog).toHaveCount(0);
}
export const chipNames = (
  scope: Page | Locator,
  side: "give" | "get",
): Locator => scope.getByTestId(`picked-${side}`).getByTestId("chip-name");
