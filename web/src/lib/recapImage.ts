// The Recap screen's standalone images: one PNG (or several, "1 of 3") per section, drawn on a <canvas> from the
// recap's own answer — never a screenshot of the page, so what is in the image is exactly what is listed here:
// the league's name, the season and the week it runs through, the section's measure and its unit, the date of the
// prices where prices appear, every row of the section, and the product's name. It is the LEAGUE view: no
// navigation, no account, no note, no "you" — the builders below never read `you`, `story` or `roster_id`.
//
// Deterministic: a fixed width (IMAGE_WIDTH), a fixed light palette, no clock in the picture. A long section is cut
// into pages on row boundaries (a trade's rows stay together); no row is ever dropped. A long team name wraps onto
// more lines; a cell is ellipsized only when it is still too long after its allowed lines, and that is counted
// (`clipped`) so a test can see it.
//
// Nothing here touches the network: `pngBlob` is canvas → blob, and the caller hands the blob to the browser's own
// download. No share, no post.
import type { Recap, RecapTrade } from "./api";
import { APP_MARK, APP_NAME } from "./brand";
import { n0, n1, pct, rec, seasonsWord, signed, signed0, valuesWord } from "./recap";

export const IMAGE_WIDTH = 1080;
export const IMAGE_MAX_HEIGHT = 1500; // a page is never taller: more rows go to the next page
export const SITE_WORD = "isuckatfantasy.io";

export interface ImageColumn {
  label: string;
  weight: number; // its share of the table's width
  align?: "left" | "right";
  lines?: number; // how many lines a cell may wrap onto (default 1 for numbers, 3 for text)
  strong?: boolean;
}
export type ImageRow = { cells: string[]; group?: string } | { note: string; group?: string };
export type ExportId = "overview" | "performance" | "draft" | "transactions" | "awards" | "history";
export interface ImageSection {
  id: ExportId;
  title: string; // "Standings"
  metric: string; // what is measured
  unit: string; // and its unit
  dates: string[]; // the season and week; the prices' date where prices appear
  columns: ImageColumn[];
  rows: ImageRow[];
  empty: string | null; // why there is nothing to export (then rows is empty and no image is offered)
  league: string;
}

const FONT = '"Helvetica Neue", system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
const C = { page: "#f2f4f7", surface: "#ffffff", sunken: "#e9edf2", line: "#d6dce5", ink: "#0b1017", ink2: "#39455a", ink3: "#5c6579", accent: "#15803d", accentSoft: "#e3f5ea" };
const PAD = 56;
const INNER = IMAGE_WIDTH - PAD * 2;
const CELL_PAD = 14;
const ROW_FONT = 26;
const ROW_LINE = 34;
const ROW_PAD = 13;
const HEAD_H = 50;
const FOOT_H = 96;

const font = (px: number, weight = 400) => `${weight} ${px}px ${FONT}`;

// ------------------------------------------------------------------------------------------------ the sections' rows
function dates(d: Recap, prices: boolean): string[] {
  const weeks = d.weeks_scored ?? [];
  const through = weeks.length ? Math.max(...weeks) : null;
  const out = [`${d.season ?? ""} season${through != null ? ` · ${d.regular_season_done ? "regular season, weeks 1–" + Math.min(through, (d.playoff_week_start ?? through + 1) - 1) : "through week " + through}` : ""}`];
  if (prices && d.values_source) out.push(`Prices: ${valuesWord(d.values_source)}`);
  return out;
}

function tradeRows(t: RecapTrade, priced: boolean): ImageRow[] {
  const g = t.transaction_id;
  const rows: ImageRow[] = t.sides.map((s) => {
    const got = [...s.players.map((p) => p.player_name), ...s.picks.map((p) => p.label)].join(", ") || "nothing";
    // a side of picks alone has no points and no player price: said, never 0
    const pts = !s.players.length ? "no player" : s.immediate.starter_points != null ? n1(s.immediate.starter_points) : s.immediate.available && s.immediate.rostered_points != null ? `${n1(s.immediate.rostered_points)} rostered` : "not known";
    const cells = [`${t.week}`, s.team_name, got, pts];
    if (priced) cells.push(!s.players.length ? "picks only" : s.market.available ? (s.market.players_value != null ? n0(s.market.players_value) : "unpriced") : "—");
    return { cells, group: g };
  });
  const state = t.overall_winner_roster_id != null ? `Ahead so far: ${t.overall_winner_team_name}` : t.complete ? (t.verdict_words?.startsWith("Split") ? "Split: no overall winner" : "No winner") : `Open, not settled: ${t.unresolved.length} unresolved`;
  rows.push({ note: state, group: g });
  return rows;
}

/** The six sections of a recap as images: each with its rows, or the reason it has none. */
export function recapImageSections(d: Recap): Record<ExportId, ImageSection> {
  const league = d.league_name ?? "League";
  const base = (id: ExportId, title: string, metric: string, unit: string, prices = false) => ({ id, title, metric, unit, dates: dates(d, prices), league, columns: [] as ImageColumn[], rows: [] as ImageRow[], empty: null as string | null });
  const num = (label: string, weight: number): ImageColumn => ({ label, weight, align: "right", lines: 1 });
  const team = (weight: number, label = "Team"): ImageColumn => ({ label, weight, lines: 3, strong: true });

  // ---- Overview: the standings
  const st = base("overview", "Standings", "Regular-season record, points for and against, and the all-play record", "wins–losses; fantasy points");
  st.columns = [num("#", 0.6), team(4.2), num("W–L", 1.3), num("PF", 1.5), num("PA", 1.5), num("All-play", 1.7)];
  if (d.standings?.available && d.standings.rows.length) st.rows = d.standings.rows.map((r) => ({ cells: [`${r.standing}`, r.team_name ?? "", rec(r.wins, r.losses, r.ties), n1(r.points_for, 1), n1(r.points_against, 1), `${r.all_play_wins}–${r.all_play_losses}`] }));
  else st.empty = "there are no standings to draw yet";

  // ---- Performance: starter points by position
  const sp = d.starter_points;
  const byStarters = sp?.basis === "starters";
  const pf = base("performance", byStarters ? "Starter points by position" : "Points by position while rostered", byStarters ? "Points scored in each team's starting lineup, by position" : "Points of every rostered player, by position (Sleeper did not carry who started)", "fantasy points");
  pf.columns = [team(3.4), num("QB", 1), num("RB", 1), num("WR", 1), num("TE", 1), num("K", 0.8), num("DEF", 0.9), num("Total", 1.3)];
  if (sp?.available && sp.rows.length) pf.rows = sp.rows.map((r) => ({ cells: [r.team_name ?? "", n0(r.QB), n0(r.RB), n0(r.WR), n0(r.TE), n0(r.K), n0(r.DEF), n0(r.total)] }));
  else pf.empty = "Sleeper carried no player points for these weeks, so there are no points by position";

  // ---- Draft: the rookie-draft grades (dynasty / keeper) or this season's draft returns (redraft)
  let dr: ImageSection;
  const rd = d.rookie_drafts;
  const ret = d.draft_returns;
  if (rd?.applies !== false && d.league_type !== "redraft") {
    const byValue = rd?.lens === "value";
    const cov = byValue ? rd?.coverage : null;
    const part = cov?.unpriced_picks ? `, over the ${cov.priced_picks} of ${cov.picks} picks the value list prices (an unpriced pick is left out, never counted as 0; under ${cov.grade_min_priced} priced picks or a third priced, no grade)` : "";
    dr = base("draft", "Rookie-draft grades", byValue ? `Each franchise's rookie picks: hits (top of the class today) and value over the going rate of the slot, per priced pick${part}` : "Each franchise's rookie picks: hits (top of the class by points) and places gained against the pick number", byValue ? "grade; picks; DynastyProcess value" : "grade; picks; places", byValue);
    dr.columns = [num("#", 0.6), team(3.8), num("Grade", 1), num(cov?.unpriced_picks ? "Priced" : "Picks", 1), num("Hits", 1), num(byValue ? "Over slot" : "Slots", 1.5)];
    if (rd?.available && rd.franchises.length)
      dr.rows = rd.franchises.map((f) => ({
        cells: [f.rank != null ? `${f.rank}` : "–", f.team_name ?? "", f.grade ?? "–", cov?.unpriced_picks ? `${f.priced_picks ?? 0} of ${f.picks}` : `${f.picks}`, `${f.hits}`, byValue ? signed0(f.avg_value_over_slot) : signed(f.avg_slots)],
      }));
    else dr.empty = rd?.words ?? "no rookie draft of this league could be graded";
  } else {
    dr = base("draft", "Draft returns by manager", "This season's draft: each pick's points against the average of its round, summed per team; and the points those picks scored in the drafting team's lineup", "fantasy points");
    dr.columns = [num("#", 0.6), team(4), num("Picks", 1), num("vs round", 1.6), num("Started", 1.6)];
    if (ret?.available && ret.by_manager?.length) dr.rows = ret.by_manager.map((m) => ({ cells: [`${m.rank}`, m.team_name ?? "", `${m.picks}`, signed(m.over_round), m.team_starter_points != null ? n1(m.team_starter_points) : "not known"] }));
    else dr.empty = ret?.words ?? "there is no draft with picks to read this season";
  }

  // ---- Transactions: the trade results
  const tr = d.trades;
  const priced = !!tr?.priced;
  const tx = base("transactions", "Trade results", priced ? "Each side apart: the points its new players scored in its lineup since the deal, and their market value today. Picks are not priced here. No winner while a deal is open" : "Each side apart: the points its new players scored in its lineup since the deal", priced ? "fantasy points; DynastyProcess value" : "fantasy points", priced);
  tx.columns = [num("Wk", 0.6), team(2.6), { label: "Received", weight: 4, lines: 4 }, num("Points", 1.3), ...(priced ? [num("Value", 1.2)] : [])];
  if (tr?.available && tr.rows.length) tx.rows = tr.rows.flatMap((t) => tradeRows(t, priced));
  else tx.empty = "no trade was made this season";

  // ---- Awards
  const aw = base("awards", "Awards", "The season's awards, each with what decided it", "each award names its own measure");
  aw.columns = [{ label: "Award", weight: 2.4, lines: 2, strong: true }, team(3, "Winner"), { label: "Decided by", weight: 4.2, lines: 3 }];
  if (d.superlatives?.length) aw.rows = d.superlatives.map((s) => ({ cells: [s.title, s.team_name ?? "—", s.why] }));
  else aw.empty = "no award could be decided from what Sleeper carried";

  // ---- History
  const hi = d.history;
  const hs = base("history", "Franchise history", "Every season of the league by franchise: record, win rate, points for and titles", "wins–losses; fantasy points");
  if (hi?.seasons?.length) hs.dates = [`Seasons ${seasonsWord(hi.seasons.map((s) => s.season))}`];
  hs.columns = [team(3.8), num("Seasons", 1.2), num("W–L", 1.4), num("Win %", 1.2), num("PF", 1.6), num("Titles", 1)];
  if (hi?.available && hi.all_time.length) hs.rows = hi.all_time.map((r) => ({ cells: [r.team_name ?? "", `${r.seasons}`, rec(r.wins, r.losses, r.ties), pct(r.win_pct), n0(r.points_for), `${r.titles}`] }));
  else hs.empty = hi?.words ?? "Sleeper carries no earlier season of this league";

  return { overview: st, performance: pf, draft: dr, transactions: tx, awards: aw, history: hs };
}

// ------------------------------------------------------------------------------------------------ the layout
type Ctx = CanvasRenderingContext2D;
interface Wrapped {
  lines: string[];
  wrapped: boolean;
  clipped: boolean;
}

/** Break a text onto at most `max` lines of `width`; a word longer than a line breaks inside itself; what still does
 *  not fit ends in an ellipsis (`clipped`). */
export function wrapText(ctx: Ctx, text: string, width: number, max: number): Wrapped {
  const fits = (s: string) => ctx.measureText(s).width <= width;
  const words: string[] = [];
  for (const w of text.split(/\s+/).filter(Boolean)) {
    if (fits(w)) words.push(w);
    else {
      let part = "";
      for (const ch of w) {
        if (part && !fits(part + ch)) {
          words.push(part);
          part = ch;
        } else part += ch;
      }
      if (part) words.push(part);
    }
  }
  const lines: string[] = [];
  let line = "";
  for (const w of words) {
    const next = line ? `${line} ${w}` : w;
    if (fits(next)) line = next;
    else {
      if (line) lines.push(line);
      line = w;
    }
  }
  if (line) lines.push(line);
  if (lines.length <= max) return { lines: lines.length ? lines : [""], wrapped: lines.length > 1, clipped: false };
  const kept = lines.slice(0, max);
  let last = kept[max - 1];
  while (last && !fits(`${last}…`)) last = last.slice(0, -1);
  kept[max - 1] = `${last.trimEnd()}…`;
  return { lines: kept, wrapped: true, clipped: true };
}

interface LaidRow {
  kind: "cells" | "note";
  cells: Wrapped[];
  height: number;
  group?: string;
}
interface Header {
  league: Wrapped;
  metric: Wrapped;
  dates: string[];
  height: number;
}
export interface ImageLayout {
  section: ImageSection;
  header: Header;
  widths: number[];
  pages: LaidRow[][];
  rows: number; // every row of the section, over all pages
  wrapped: number; // cells that needed more than one line
  clipped: number; // cells still too long after their lines: ellipsized
}

function measure(): Ctx {
  const ctx = document.createElement("canvas").getContext("2d");
  if (!ctx) throw new Error("no canvas");
  return ctx;
}

/** Where everything goes: the header's lines, each row's lines and height, and the pages. */
export function layoutImage(section: ImageSection, ctx: Ctx = measure()): ImageLayout {
  ctx.font = font(46, 700);
  const league = wrapText(ctx, section.league, INNER, 2);
  ctx.font = font(24);
  const metric = wrapText(ctx, `${section.metric}. Unit: ${section.unit}.`, INNER, 4);
  const header: Header = { league, metric, dates: section.dates, height: 0 };
  header.height = PAD + 44 + 22 + league.lines.length * 54 + 8 + section.dates.length * 34 + 26 + 46 + 10 + metric.lines.length * 32 + 22;
  // the columns: a number column is as wide as its widest number (a number is never cut), the text columns share
  // what is left by weight; if the numbers would leave the text under a third of the table, the weights decide
  const total = section.columns.reduce((a, c) => a + c.weight, 0) || 1;
  let widths = section.columns.map((c) => (INNER * c.weight) / total);
  const need = section.columns.map((c, i) => {
    if (c.align !== "right") return 0;
    ctx.font = font(21, 700);
    let w = ctx.measureText(c.label.toUpperCase()).width;
    ctx.font = font(ROW_FONT, c.strong ? 600 : 400);
    for (const r of section.rows) if ("cells" in r) w = Math.max(w, ctx.measureText(r.cells[i] ?? "").width);
    return Math.ceil(w) + CELL_PAD * 2 + 2;
  });
  const fixed = need.reduce((a, b) => a + b, 0);
  const flexWeight = section.columns.reduce((a, c) => a + (c.align === "right" ? 0 : c.weight), 0);
  if (flexWeight > 0 && INNER - fixed >= INNER / 3) widths = section.columns.map((c, i) => (c.align === "right" ? need[i] : ((INNER - fixed) * c.weight) / flexWeight));
  let wrapped = 0;
  let clipped = 0;
  const rows: LaidRow[] = section.rows.map((r) => {
    if ("note" in r) {
      ctx.font = font(23, 600);
      const w = wrapText(ctx, r.note, INNER - CELL_PAD * 2, 2);
      return { kind: "note", cells: [w], height: w.lines.length * 30 + 20, group: r.group };
    }
    const cells = section.columns.map((c, i) => {
      ctx.font = font(ROW_FONT, c.strong ? 600 : 400);
      const w = wrapText(ctx, r.cells[i] ?? "", widths[i] - CELL_PAD * 2, c.lines ?? (c.align === "right" ? 1 : 3));
      if (w.wrapped) wrapped += 1;
      if (w.clipped) clipped += 1;
      return w;
    });
    return { kind: "cells", cells, height: Math.max(...cells.map((c) => c.lines.length)) * ROW_LINE + ROW_PAD * 2, group: r.group };
  });
  // pages: rows of one group stay together (a trade's two sides and its result), unless a group alone is too tall
  const room = IMAGE_MAX_HEIGHT - header.height - HEAD_H - FOOT_H;
  const blocks: LaidRow[][] = [];
  for (const r of rows) {
    const last = blocks[blocks.length - 1];
    if (last && r.group !== undefined && last[0].group === r.group) last.push(r);
    else blocks.push([r]);
  }
  const pages: LaidRow[][] = [];
  let page: LaidRow[] = [];
  let used = 0;
  const flush = () => {
    if (page.length) pages.push(page);
    page = [];
    used = 0;
  };
  for (const b of blocks) {
    const h = b.reduce((a, r) => a + r.height, 0);
    if (h > room) {
      for (const r of b) {
        if (used + r.height > room) flush();
        page.push(r);
        used += r.height;
      }
      continue;
    }
    if (used + h > room) flush();
    page.push(...b);
    used += h;
  }
  flush();
  return { section, header, widths, pages, rows: rows.length, wrapped, clipped };
}

export const pageHeight = (l: ImageLayout, page: number) => l.header.height + HEAD_H + (l.pages[page] ?? []).reduce((a, r) => a + r.height, 0) + FOOT_H;

function roundRect(ctx: Ctx, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/** Draw one page of a section on a canvas (sized here: IMAGE_WIDTH × the page's height). */
export function drawImage(canvas: HTMLCanvasElement, l: ImageLayout, page: number): void {
  const rows = l.pages[page] ?? [];
  const H = pageHeight(l, page);
  canvas.width = IMAGE_WIDTH;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const s = l.section;
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = C.page;
  ctx.fillRect(0, 0, IMAGE_WIDTH, H);
  ctx.fillStyle = C.accent;
  ctx.fillRect(0, 0, IMAGE_WIDTH, 12);
  // the product's mark and name
  let y = PAD;
  ctx.font = font(24, 800);
  const markW = ctx.measureText(APP_MARK).width + 28;
  ctx.fillStyle = C.accent;
  roundRect(ctx, PAD, y, markW, 44, 10);
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.fillText(APP_MARK, PAD + 14, y + 31);
  ctx.fillStyle = C.ink2;
  ctx.font = font(26, 700);
  ctx.fillText(APP_NAME, PAD + markW + 14, y + 31);
  ctx.textAlign = "right";
  ctx.font = font(22, 600);
  ctx.fillStyle = C.ink3;
  ctx.fillText("SEASON RECAP · LEAGUE VIEW", IMAGE_WIDTH - PAD, y + 30);
  ctx.textAlign = "left";
  y += 44 + 22;
  // the league, the season and the dates
  ctx.fillStyle = C.ink;
  ctx.font = font(46, 700);
  for (const line of l.header.league.lines) {
    y += 54;
    ctx.fillText(line, PAD, y - 10);
  }
  y += 8;
  ctx.fillStyle = C.ink2;
  ctx.font = font(25, 500);
  for (const line of l.header.dates) {
    y += 34;
    ctx.fillText(line, PAD, y - 8);
  }
  y += 26;
  // the section and its measure
  ctx.fillStyle = C.accent;
  ctx.font = font(36, 700);
  y += 46;
  ctx.fillText(s.title, PAD, y - 10);
  y += 10;
  ctx.fillStyle = C.ink2;
  ctx.font = font(24);
  for (const line of l.header.metric.lines) {
    y += 32;
    ctx.fillText(line, PAD, y - 8);
  }
  y += 22;
  // the table
  const tableH = HEAD_H + rows.reduce((a, r) => a + r.height, 0);
  ctx.fillStyle = C.surface;
  roundRect(ctx, PAD, y, INNER, tableH, 14);
  ctx.fill();
  ctx.save();
  roundRect(ctx, PAD, y, INNER, tableH, 14);
  ctx.clip();
  ctx.fillStyle = C.sunken;
  ctx.fillRect(PAD, y, INNER, HEAD_H);
  ctx.font = font(21, 700);
  ctx.fillStyle = C.ink3;
  let x = PAD;
  s.columns.forEach((c, i) => {
    ctx.textAlign = c.align === "right" ? "right" : "left";
    ctx.fillText(c.label.toUpperCase(), c.align === "right" ? x + l.widths[i] - CELL_PAD : x + CELL_PAD, y + 33);
    x += l.widths[i];
  });
  y += HEAD_H;
  rows.forEach((r, n) => {
    if (r.kind === "note") {
      ctx.fillStyle = C.accentSoft;
      ctx.fillRect(PAD, y, INNER, r.height);
      ctx.fillStyle = C.ink;
      ctx.font = font(23, 600);
      ctx.textAlign = "left";
      r.cells[0].lines.forEach((line, k) => ctx.fillText(line, PAD + CELL_PAD, y + 10 + 30 * (k + 1) - 8));
    } else {
      if (n > 0) {
        ctx.fillStyle = C.line;
        ctx.fillRect(PAD, y, INNER, 1);
      }
      x = PAD;
      s.columns.forEach((c, i) => {
        ctx.font = font(ROW_FONT, c.strong ? 600 : 400);
        ctx.fillStyle = c.strong ? C.ink : C.ink2;
        ctx.textAlign = c.align === "right" ? "right" : "left";
        r.cells[i].lines.forEach((line, k) => ctx.fillText(line, c.align === "right" ? x + l.widths[i] - CELL_PAD : x + CELL_PAD, y + ROW_PAD + ROW_LINE * (k + 1) - 9));
        x += l.widths[i];
      });
    }
    y += r.height;
  });
  ctx.restore();
  // the foot: where it came from, and which page this is
  ctx.textAlign = "left";
  ctx.font = font(24, 700);
  ctx.fillStyle = C.accent;
  ctx.fillText(SITE_WORD, PAD, H - 40);
  const siteW = ctx.measureText(SITE_WORD).width;
  ctx.font = font(22);
  ctx.fillStyle = C.ink3;
  ctx.fillText("built from the league's own scores and moves on Sleeper", PAD + siteW + 22, H - 40);
  ctx.textAlign = "right";
  ctx.font = font(24, 600);
  ctx.fillStyle = C.ink2;
  ctx.fillText(l.pages.length > 1 ? `${page + 1} of ${l.pages.length}` : "", IMAGE_WIDTH - PAD, H - 40);
  ctx.textAlign = "left";
}

/** One page as a PNG, made in the page: canvas → blob. No request leaves the browser. */
export function pngBlob(l: ImageLayout, page: number): Promise<Blob> {
  const c = document.createElement("canvas");
  drawImage(c, l, page);
  return new Promise((resolve, reject) => c.toBlob((b) => (b ? resolve(b) : reject(new Error("the image could not be made"))), "image/png"));
}

/** "isaf-recap-forever-unclean-2026-standings-1of2.png" */
export function imageFileName(l: ImageLayout, season: number | null | undefined, page: number): string {
  const slug = (v: string) =>
    v
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || "league";
  return `${APP_MARK}-recap-${slug(l.section.league)}-${season ?? "season"}-${slug(l.section.title)}${l.pages.length > 1 ? `-${page + 1}of${l.pages.length}` : ""}.png`;
}
