// Where everything on the scatterplot goes: ticks, marks, photos, labels, lines. One layout, two painters — the page's
// SVG (ScatterChart.svelte) and the saved PNG (scatterPng.ts) — so the file cannot disagree with the screen. The scales
// always come from the whole field: hiding or pinning players never moves a point. A photo that would cover another is
// offset on a leader (a pin) or drops to a dot (anyone else); the player's own coordinate never moves.
import type { Metric } from "./compareResearch";
import type { Fit, Marks, Point } from "./scatter";

/** Four pins: a colour and a shape each. Checked for colour-blind separation on every pair (ΔE ≥ 12 dark, ≥ 14 light). */
export const PIN_DARK = ["#3295ff", "#c98500", "#b8429f", "#1bb08a"];
export const PIN_LIGHT = ["#1d5fc4", "#c98500", "#a81e6b", "#12a39a"];
export const PIN_SHAPE = ["circle", "square", "diamond", "triangle"] as const;
export function shapePath(i: number, x: number, y: number, r: number): string {
  const k = PIN_SHAPE[i];
  // each shape has the circle's area, so a pinned bubble still shows its volume
  if (k === "square") return `M${x - r * 0.886} ${y - r * 0.886}h${r * 1.772}v${r * 1.772}h${-r * 1.772}Z`;
  if (k === "diamond") return `M${x} ${y - r * 1.253}L${x + r * 1.253} ${y}L${x} ${y + r * 1.253}L${x - r * 1.253} ${y}Z`;
  if (k === "triangle") return `M${x} ${y - r * 1.385}L${x + r * 1.327} ${y + r * 0.981}L${x - r * 1.327} ${y + r * 0.981}Z`;
  return `M${x - r} ${y}a${r} ${r} 0 1 0 ${r * 2} 0a${r} ${r} 0 1 0 ${-r * 2} 0Z`;
}

export interface Mark {
  id: string;
  name: string;
  x: number;
  y: number;
  r: number;
  pin: number; // 0–3, or -1
  thin: boolean;
  mine: boolean;
  text: string | null; // the team, in the Teams style
  face: { url: string; x: number; y: number; r: number } | null; // x, y differ from the mark's: draw a leader
}
export interface Label {
  id: string;
  text: string;
  x: number;
  y: number;
  w: number;
  h: number;
  size: number;
  pin: number;
  from: [number, number] | null; // a leader back to the mark
}
export interface Scene {
  box: { left: number; right: number; top: number; bottom: number };
  xt: { at: number; text: string }[];
  yt: { at: number; text: string }[];
  marks: Mark[]; // back to front
  labels: Label[];
  guide: { x: number; y: number } | null;
  line: [number, number, number, number] | null;
  sizeKey: { r: number; n: number }[];
  corners: { text: string; x: number; y: number; end: boolean }[]; // the quadrants' words, where they fit
}
export interface SceneInput {
  points: Point[]; // the whole field: the scales
  shown: Set<string>;
  pins: string[];
  mine: Set<string>;
  thin: (q: Point) => boolean;
  x: Metric;
  y: Metric;
  guide: { x: number; y: number } | null;
  line: "equal" | Fit | null;
  marks: Marks;
  labels: "smart" | "pinned" | "off";
  corners: [string, string, string, string] | null; // top left, top right, bottom left, bottom right
  names: Map<string, string>; // the short label
  teams: Map<string, string>;
  size: (q: Point) => number; // the bubble's volume
  bad: Set<string>; // pictures that did not load
  width: number;
  height: number;
  file?: boolean;
}

const STEPS = [1, 2, 2.5, 5, 10];
function axis(vals: number[], lo: number, hi: number, count: number, m: Metric, padPart: number) {
  const a = Math.min(...vals);
  const b = Math.max(...vals);
  const d = b - a > 1e-9 ? b - a : Math.max(Math.abs(b) * 0.2, 0.01);
  const l = a - d * padPart;
  const u = b + d * padPart;
  const raw = (u - l) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = mag * STEPS.find((n) => n * mag >= raw - 1e-12)!;
  const pct = m.format === "pct";
  const unit = step * (pct ? 100 : 1);
  const places = [0, 1, 2, 3, 4].find((k) => Math.abs(unit * 10 ** k - Math.round(unit * 10 ** k)) < 1e-6) ?? 4;
  const map = (v: number) => lo + ((v - l) * (hi - lo)) / (u - l);
  const ticks: { at: number; text: string }[] = [];
  for (let i = Math.ceil(l / step); i * step <= u && ticks.length < 25; i++) {
    const v = i * step * (pct ? 100 : 1);
    ticks.push({ at: map(i * step), text: `${v < -1e-9 ? "−" : ""}${Math.abs(v).toFixed(places)}${pct ? "%" : ""}` });
  }
  return { map, ticks, l, u };
}

type Rect = [number, number, number, number];
const hits = (a: Rect, b: Rect) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
const DIRS = [[1, 0], [-1, 0], [0, -1], [0, 1], [0.75, -0.75], [-0.75, -0.75], [0.75, 0.75], [-0.75, 0.75]]; // prettier-ignore
export const textWidth = (s: string, size: number) => s.length * size * 0.56 + 10;

export function sceneOf(o: SceneInput): Scene | null {
  if (!o.points.length) return null;
  const small = o.width < 620;
  const box = { left: small ? 46 : 64, right: o.width - (small ? 12 : 24), top: 14, bottom: o.height - 50 };
  const X = axis(o.points.map((q) => q.x), box.left, box.right, small ? 4 : 8, o.x, small ? 0.12 : 0.09); // prettier-ignore
  const Y = axis(o.points.map((q) => q.y), box.bottom, box.top, small ? 6 : 7, o.y, 0.1); // prettier-ignore

  const guide = o.guide ? { x: X.map(o.guide.x), y: Y.map(o.guide.y) } : null;
  const corners: Scene["corners"] = [];
  if (guide && o.corners && !small)
    o.corners.forEach((text, i) => {
      const end = i % 2 === 1;
      if ((end ? box.right - guide.x : guide.x - box.left) > textWidth(text, 11.5) + 12) corners.push({ text, end, x: end ? box.right - 6 : box.left + 6, y: i > 1 ? box.bottom - 8 : box.top + 13 });
    });

  const maxSize = Math.max(1, ...o.points.map(o.size));
  const top = small ? 13 : 24;
  const area = (n: number) => Math.max(2, Math.sqrt(Math.max(0, n) / maxSize) * top);
  const marks: Mark[] = o.points
    .filter((q) => o.shown.has(q.p.gsis_id))
    .map((q) => {
      const id = q.p.gsis_id;
      const pin = o.pins.indexOf(id);
      const r = o.marks === "bubbles" ? area(o.size(q)) : o.marks === "teams" ? (small ? 11 : 15) : pin >= 0 ? (small ? 7 : 8) : o.points.length > 90 ? 4 : small ? 4.5 : 5.5;
      return { id, name: q.p.player_name, x: X.map(q.x), y: Y.map(q.y), r, pin, thin: o.thin(q), mine: o.mine.has(id), text: o.marks === "teams" ? (o.teams.get(id) ?? "FA") : null, face: null };
    });
  const urls = new Map(o.points.map((q) => [q.p.gsis_id, q.p.headshot_url]));
  // how far a player is from the average, in standard deviations: who gets a photo and a name first
  const spread = (vals: number[]) => {
    const mid = vals.reduce((a, b) => a + b, 0) / vals.length;
    return [mid, Math.sqrt(vals.reduce((a, b) => a + (b - mid) ** 2, 0) / vals.length) || 1];
  };
  const [mx, sx] = spread(marks.map((m) => m.x));
  const [my, sy] = spread(marks.map((m) => m.y));
  const far = (m: Mark) => Math.hypot((m.x - mx) / sx, (m.y - my) / sy);
  const byRank = [...marks].sort((a, b) => (a.pin >= 0 ? a.pin : 9) - (b.pin >= 0 ? b.pin : 9) || far(b) - far(a));

  const discs: { x: number; y: number; r: number }[] = [];
  if (o.marks === "spotlight" || o.marks === "faces") {
    const clear = (x: number, y: number, r: number) =>
      x - r >= box.left && x + r <= box.right && y - r >= box.top && y + r <= box.bottom && discs.every((d) => Math.hypot(d.x - x, d.y - y) > d.r + r + 1);
    let extra = o.marks === "faces" ? Infinity : small ? 3 : 6;
    for (const m of byRank) {
      const url = urls.get(m.id);
      if (!url || o.bad.has(url) || (m.pin < 0 && extra <= 0)) continue;
      const r = m.pin >= 0 ? (small ? 16 : 23) : small ? 11 : 16;
      const spots: [number, number][] = [[m.x, m.y]];
      if (m.pin >= 0) for (const k of [2.1, 3.2]) for (const [dx, dy] of DIRS) spots.push([m.x + dx * r * k, m.y + dy * r * k]);
      const at = spots.find(([x, y]) => clear(x, y, r));
      if (!at) continue;
      m.face = { url, x: at[0], y: at[1], r };
      discs.push({ x: at[0], y: at[1], r });
      if (m.pin < 0) extra--;
    }
  }

  const labels: Label[] = [];
  if (o.labels !== "off") {
    const taken: Rect[] = marks.flatMap((m) => {
      const own: Rect = [m.x - m.r, m.y - m.r, m.x + m.r, m.y + m.r];
      return m.face ? [own, [m.face.x - m.face.r, m.face.y - m.face.r, m.face.x + m.face.r, m.face.y + m.face.r] as Rect] : [own];
    });
    for (const c of corners) taken.push([c.end ? c.x - textWidth(c.text, 11.5) : c.x, c.y - 12, c.end ? c.x : c.x + textWidth(c.text, 11.5), c.y + 4]);
    const most = o.pins.length + (o.labels === "pinned" ? 0 : small ? 6 : 16);
    for (const m of byRank) {
      if (labels.length >= most || (m.pin < 0 && (o.labels === "pinned" || o.marks === "teams"))) continue;
      const size = small ? 11 : m.pin >= 0 ? 14 : 12;
      const text = m.pin >= 0 && !small ? m.name : (o.names.get(m.id) ?? m.name);
      const w = textWidth(text, size);
      const h = size + 7;
      const c = m.face ?? m;
      let done = false;
      for (const step of m.pin >= 0 ? [0, 16, 34, 56, 84] : [0, 9]) {
        for (const [dx, dy] of DIRS) {
          const x = c.x + Math.sign(dx) * (Math.abs(dx) * c.r + 5 + step + w / 2);
          const y = c.y + Math.sign(dy) * (Math.abs(dy) * c.r + 4 + step + h / 2);
          const rect: Rect = [x - w / 2, y - h / 2, x + w / 2, y + h / 2];
          if (rect[0] < box.left || rect[2] > box.right || rect[1] < box.top || rect[3] > box.bottom || taken.some((t) => hits(rect, t))) continue;
          labels.push({ id: m.id, text, x, y, w, h, size, pin: m.pin, from: step ? [c.x + dx * c.r, c.y + dy * c.r] : null });
          taken.push(rect);
          done = true;
          break;
        }
        if (done) break;
      }
    }
  }

  // one of the few photos with no room for its name says less than a dot: only a highlighted player keeps his
  if (o.marks === "spotlight" && o.labels === "smart") for (const m of marks) if (m.pin < 0 && !labels.some((l) => l.id === m.id)) m.face = null;

  let line: Scene["line"] = null;
  if (o.line) {
    const f = o.line === "equal" ? (v: number) => v : ((k: Fit) => (v: number) => k.slope * v + k.b)(o.line);
    line = [box.left, Y.map(f(X.l)), box.right, Y.map(f(X.u))];
  }
  const nice = (n: number) => {
    const k = 10 ** Math.floor(Math.log10(n));
    return Math.max(1, Math.floor(n / k) * k);
  };
  const sizeKey = o.marks === "bubbles" ? [...new Set([nice(maxSize / 4), nice(maxSize)])].map((n) => ({ n, r: area(n) })) : [];
  return { box, xt: X.ticks, yt: Y.ticks, marks: byRank.reverse(), labels, guide, line, sizeKey, corners };
}

/** The marks under a tap, nearest first. */
export function under(s: Scene, x: number, y: number, reach: number): Mark[] {
  const d = (m: Mark) => Math.min(Math.hypot(m.x - x, m.y - y) - m.r, m.face ? Math.hypot(m.face.x - x, m.face.y - y) - m.face.r : Infinity);
  return s.marks.filter((m) => d(m) <= reach).sort((a, b) => d(a) - d(b));
}
