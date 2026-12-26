// CMP-1 · Compare's research charts as a PNG: drawn on a canvas at a fixed size (1440 px wide), so the file is the same
// from a phone or a desktop. The colours are the dark theme's (app.css): a graphic has one look wherever it is posted.
import { APP_NAME } from "./brand";
import { scaleOf, type ChartRow, type WeekCell } from "./compareResearch";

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
  const text = (s: string, x: number, y: number, size: number, o: { fill?: string; right?: boolean; max?: number } = {}) => {
    const max = o.max ?? W - 120;
    let px = size;
    g.font = `bold ${px}px ${FONT}`;
    // a long line is set smaller, never squeezed: the letters keep their shape
    while (px > 14 && g.measureText(s).width > max) g.font = `bold ${--px}px ${FONT}`;
    g.fillStyle = o.fill ?? C.ink;
    g.textAlign = o.right ? "right" : "left";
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

export function weeksPng(o: { players: { name: string; cells: WeekCell[] }[]; title: string; context: string; filename: string }): void {
  const { canvas, box, text } = sheet(295 + o.players.length * 214);
  text("COMPARE PLAYERS  /  BY WEEK", 52, 60, 24, { fill: C.accent });
  text(o.title, 52, 129, 51);
  text(o.context, 52, 180, 27, { fill: C.dim });
  const pct = scaleOf(o.players.flatMap((p) => p.cells.map((c) => c.v)));
  const n = Math.max(1, ...o.players.map((p) => p.cells.length));
  const w = 1330 / n;
  o.players.forEach((p, j) => {
    const y = 235 + j * 214;
    text(p.name, 52, y, 28);
    p.cells.forEach((c, i) => {
      const x = 56 + i * w;
      text(`W${c.week}`, x, y + 35, 20, { fill: C.dim, max: w - 6 });
      if (c.v !== null) box(x, y + 135 - Math.max(pct(c.v), pct(0)) * 0.85, Math.min(w - 10, 160), Math.abs(pct(c.v) - pct(0)) * 0.85, C.first);
      text(c.word, x, y + 168, 23, { max: w - 6 });
    });
  });
  text(`${FOOT}   ·   One scale for every player. A dash: no number for that week.`, 52, canvas.height - 24, 22, { fill: C.dim });
  png(canvas, o.filename);
}
