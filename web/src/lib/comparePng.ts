// CMP-1 · Compare's research charts as a PNG: drawn on a canvas at a fixed size (1440 px wide), so the file is the same
// from a phone or a desktop. The colours are the dark theme's (app.css): a graphic has one look wherever it is posted.
import { APP_NAME } from "./brand";
import { markPath, plotOf, type Line } from "./compareGroup";
import { scaleOf, type ChartRow } from "./compareResearch";

export type PngLine = Line & { total: string };

const C = { page: "#0b1017", panel: "#141b26", line: "#303b4a", ink: "#f6f8fc", dim: "#abb9cd", accent: "#3dde78", first: "#3295ff", second: "#ff9c37" };
const W = 1440;
const FONT = '"Avenir Next","Segoe UI",system-ui,sans-serif';
const FOOT = `${APP_NAME}.io  /  Compare`;

function sheet(height: number) {
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = height;
  const g = canvas.getContext("2d")!;
  const box = (x: number, y: number, w: number, h: number, fill: string) => {
    g.fillStyle = fill;
    g.fillRect(x, y, w, h);
  };
  const text = (s: string, x: number, y: number, size: number, o: { fill?: string; right?: boolean; center?: boolean; max?: number } = {}) => {
    const max = o.max ?? W - 120;
    let px = size;
    g.font = `bold ${px}px ${FONT}`;
    // a long line is set smaller, never squeezed: the letters keep their shape
    while (px > 14 && g.measureText(s).width > max) g.font = `bold ${--px}px ${FONT}`;
    g.fillStyle = o.fill ?? C.ink;
    g.textAlign = o.center ? "center" : o.right ? "right" : "left";
    g.fillText(s, x, y, max);
  };
  box(0, 0, W, height, C.page);
  box(0, 0, W, 9, C.accent);
  return { canvas, g, box, text };
}
export function save(blob: Blob, filename: string): void {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
const png = (canvas: HTMLCanvasElement, filename: string) => canvas.toBlob((b) => b && save(b, filename), "image/png");

function square(box: (x: number, y: number, w: number, h: number, fill: string) => void, x: number, y: number) {
  box(x - 11, y - 11, 22, 22, C.first);
}
function dot(g: CanvasRenderingContext2D, x: number, y: number) {
  g.beginPath();
  g.arc(x, y, 12, 0, 2 * Math.PI);
  g.fillStyle = C.second;
  g.fill();
}

export function chartPng(o: { rows: ChartRow[]; title: string; context: string; heads: [string, string, string]; note: string; filename: string }): void {
  const { rows } = o;
  const top = 312;
  const { canvas, g, box, text } = sheet(top + rows.length * 135 + 130);
  text("COMPARE PLAYERS", 60, 74, 25, { fill: C.accent });
  text(o.title, 60, 150, 54);
  text(o.context, 60, 203, 27, { fill: C.dim });
  const cols = [960, 1165, 1370];
  text("Player", 70, 283, 23, { fill: C.dim });
  o.heads.forEach((h, i) => h && text(h, cols[i], 283, 23, { fill: C.dim, right: true, max: 150 }));
  if (o.heads[0]) square(box, 430, 275);
  if (o.heads[0]) text(o.heads[0], 452, 283, 21, { fill: C.dim, max: 130 });
  dot(g, o.heads[0] ? 600 : 430, 275);
  text(o.heads[1], o.heads[0] ? 622 : 452, 283, 21, { fill: C.dim, max: 130 });
  const pct = scaleOf(rows.flatMap((r) => [r.a, r.b]));
  const x = (v: number) => 430 + pct(v) * 3.1;
  rows.forEach((r, i) => {
    const y = top + 135 * i;
    box(50, y, 1340, 120, C.panel);
    text(r.name, 70, y + 51, 33, { max: 335 });
    text(r.detail, 70, y + 94, 22, { fill: C.dim, max: 335 });
    box(430, y + 57, 310, 6, C.line);
    if (r.a !== null && r.b !== null) box(Math.min(x(r.a), x(r.b)), y + 57, Math.abs(x(r.a) - x(r.b)), 6, C.dim);
    if (r.a !== null) square(box, x(r.a), y + 60);
    if (r.b !== null) dot(g, x(r.b), y + 60);
    r.text.forEach((v, j) => v && text(v, cols[j], y + 73, 36, { right: true, max: 185 }));
  });
  text(o.note, 60, canvas.height - 72, 22, { fill: C.dim });
  text(FOOT, 60, canvas.height - 29, 23, { fill: C.accent });
  png(canvas, o.filename);
}

const PLAYERS = ["#3295ff", "#e07b1f", "#2bb595", "#c93a80"]; // --ll-player-1…4, dark

/** The week-by-week chart: the lines as on the screen, each name with its number for the whole window. */
export function timelinePng(o: { lines: PngLine[]; pct: boolean; title: string; context: string; window: string; note: string; inPlay: number | null; filename: string }): void {
  const { canvas, g, box, text } = sheet(1000);
  text("COMPARE PLAYERS  /  BY WEEK", 60, 70, 24, { fill: C.accent });
  text(o.title, 60, 138, 52);
  text(o.context, 60, 184, 26, { fill: C.dim });
  const color = (l: PngLine) => (l.ref ? C.dim : PLAYERS[l.slot]);
  const mark = (l: PngLine, x: number, y: number, r: number, hollow = false) => {
    const p = new Path2D(markPath(l.ref ? 0 : l.slot, x, y, r));
    g.fillStyle = hollow ? C.page : color(l);
    g.strokeStyle = hollow ? color(l) : C.page;
    g.lineWidth = 4;
    g.stroke(p);
    g.fill(p);
  };
  const w = 1320 / o.lines.length;
  o.lines.forEach((l, i) => {
    const x = 60 + i * w;
    if (l.ref) {
      g.strokeStyle = C.dim;
      g.lineWidth = 4;
      g.setLineDash([9, 7]);
      g.beginPath();
      g.moveTo(x, 236);
      g.lineTo(x + 30, 236);
      g.stroke();
      g.setLineDash([]);
    } else mark(l, x + 14, 236, 11);
    text(l.name, x + 42, 245, 26, { max: w - 60 });
    text(`${o.window}: ${l.total}`, x + 42, 279, 21, { fill: C.dim, max: w - 60 });
  });
  const p = plotOf(o.lines, o.pct, { w: 1320, h: 560, l: 76, r: 24, t: 16, b: 48 });
  g.save();
  g.translate(60, 316);
  for (const t of p.ticks) {
    box(76, p.y(t), 1220, t === 0 ? 2 : 1, t === 0 ? C.dim : C.line);
    text(`${t}${o.pct ? "%" : ""}`, 62, p.y(t) + 7, 20, { fill: C.dim, right: true });
  }
  p.weeks.forEach((week, i) => {
    text(`W${week}`, p.x(i), 552, 20, { fill: C.dim, center: true });
  });
  for (const l of [...o.lines].reverse()) {
    g.strokeStyle = color(l);
    g.lineWidth = l.ref ? 4 : 5;
    g.lineJoin = g.lineCap = "round";
    g.setLineDash(l.ref ? [12, 10] : []);
    g.stroke(new Path2D(p.path(l)));
    g.setLineDash([]);
    p.points(l).forEach((q) => q.y !== null && mark(l, q.x, q.y, l.ref ? 5 : 10, q.week === o.inPlay));
  }
  g.restore();
  text(o.note, 60, 924, 21, { fill: C.dim });
  text(FOOT, 60, 968, 23, { fill: C.accent });
  png(canvas, o.filename);
}
