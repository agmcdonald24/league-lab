// The scatterplot as a file: 2280 × 1540, dark, the same size from a phone or a desktop. It says everything a reader
// needs when it is posted alone: both stats, scoring, season, weeks, who qualifies, how many, what the lines mean, the
// sources. A photo is drawn only when its host lets a page copy it; otherwise the player's initials stand in.
import { APP_MARK, APP_NAME } from "./brand";
import { save } from "./comparePng";
import { sizedHeadshot } from "./headshot";
import { PIN_DARK, shapePath, type Scene } from "./scatterScene";
import { splitName } from "./theme";

const C = { page: "#0b1017", panel: "#141b26", grid: "#222c3a", ink: "#f6f8fc", dim: "#abb9cd", accent: "#3dde78", line: "#ffc168", raised: "#1a2331" };
const FONT = '"Avenir Next","Segoe UI",system-ui,sans-serif';
export const PNG_W = 1140;
export const PNG_H = 770;
export const PLOT = { x: 24, y: 142, w: 1092, h: 552 };

const load = (url: string) =>
  new Promise<HTMLImageElement | null>((done) => {
    const im = new Image();
    im.crossOrigin = "anonymous"; // without the host's leave it fails here, and the canvas stays savable
    const late = setTimeout(() => done(null), 5000);
    im.onload = () => (clearTimeout(late), done(im));
    im.onerror = () => (clearTimeout(late), done(null));
    im.src = url;
  });
export const initials = (name: string) => splitName(name).map((s) => s.charAt(0)).join("").toUpperCase(); // prettier-ignore

export interface ScatterPng {
  scene: Scene;
  title: string;
  context: string;
  who: string;
  lines: string;
  xLabel: string;
  yLabel: string;
  sources: string;
  sizeWord: string;
  filename: string;
}
export async function scatterPng(o: ScatterPng): Promise<void> {
  const { scene: s } = o;
  const urls = [...new Set(s.marks.flatMap((m) => (m.face ? [m.face.url] : [])))];
  const photos = new Map(await Promise.all(urls.map(async (u) => [u, await load(sizedHeadshot(u, 60) ?? u)] as const)));
  const canvas = document.createElement("canvas");
  canvas.width = PNG_W * 2;
  canvas.height = PNG_H * 2;
  const g = canvas.getContext("2d")!;
  g.scale(2, 2);
  const text = (t: string, x: number, y: number, size: number, k: { fill?: string; weight?: number; align?: CanvasTextAlign; max?: number } = {}) => {
    let px = size;
    const set = () => (g.font = `${k.weight ?? 500} ${px}px ${FONT}`);
    set();
    while (px > 8 && g.measureText(t).width > (k.max ?? PNG_W - 48)) { px -= 0.5; set(); } // prettier-ignore
    g.fillStyle = k.fill ?? C.ink;
    g.textAlign = k.align ?? "left";
    g.fillText(t, x, y);
  };
  const line = (x: number, y: number, a: number, b: number, color: string, dash: number[] = [], w = 1) => {
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(a, b);
    g.strokeStyle = color;
    g.lineWidth = w;
    g.setLineDash(dash);
    g.stroke();
    g.setLineDash([]);
  };
  const disc = (x: number, y: number, r: number, fill: string | null, stroke?: string, w = 1.5) => {
    g.beginPath();
    g.arc(x, y, r, 0, 2 * Math.PI);
    if (fill) {
      g.fillStyle = fill;
      g.fill();
    }
    if (stroke) {
      g.strokeStyle = stroke;
      g.lineWidth = w;
      g.stroke();
    }
  };
  const shape = (i: number, x: number, y: number, r: number) => {
    const p = new Path2D(shapePath(i, x, y, r));
    g.fillStyle = PIN_DARK[i];
    g.fill(p);
    g.strokeStyle = C.panel;
    g.lineWidth = 1.5;
    g.stroke(p);
  };

  g.fillStyle = C.page;
  g.fillRect(0, 0, PNG_W, PNG_H);
  g.fillStyle = C.accent;
  g.fillRect(0, 0, PNG_W, 5);
  text(`${APP_MARK.toUpperCase()}  /  SCATTERPLOT`, 24, 30, 12, { fill: C.accent, weight: 800 });
  const max = s.sizeKey.length ? PNG_W - 330 : PNG_W - 48;
  text(o.title, 24, 62, 27, { weight: 800, max });
  text(o.context, 24, 84, 13.5, { fill: C.dim, max });
  text(o.who, 24, 103, 13.5, { fill: C.dim, max });
  text(o.lines, 24, 122, 12.5, { fill: C.ink, max });
  // the size key, at the marks' own size
  let kx = PNG_W - 24;
  for (const k of [...s.sizeKey].reverse()) {
    text(String(k.n), kx, 78, 12, { fill: C.dim, align: "right" });
    kx -= 14 + String(k.n).length * 7 + k.r;
    disc(kx, 74, k.r, null, C.dim, 1.2);
    kx -= k.r + 16;
  }
  if (s.sizeKey.length) text(`Circle area: ${o.sizeWord}`, PNG_W - 24, 118, 12, { fill: C.dim, align: "right", max: 260 });
  g.fillStyle = C.panel;
  g.fillRect(PLOT.x - 12, PLOT.y - 10, PLOT.w + 24, PLOT.h + 22);

  g.save();
  g.translate(PLOT.x, PLOT.y);
  const b = s.box;
  text(`↑ ${o.yLabel}`, 0, 8, 12.5, { weight: 650 });
  for (const t of s.xt) {
    line(t.at, b.top, t.at, b.bottom, C.grid);
    text(t.text, t.at, b.bottom + 17, 11.5, { fill: C.dim, align: "center" });
  }
  for (const t of s.yt) {
    line(b.left, t.at, b.right, t.at, C.grid);
    text(t.text, b.left - 7, t.at + 4, 11.5, { fill: C.dim, align: "right" });
  }
  text(`${o.xLabel} →`, (b.left + b.right) / 2, PLOT.h - 8, 13, { weight: 650, align: "center" });
  if (s.guide) {
    line(s.guide.x, b.top, s.guide.x, b.bottom, C.dim, [3, 5]);
    line(b.left, s.guide.y, b.right, s.guide.y, C.dim, [3, 5]);
  }
  for (const c of s.corners) text(c.text, c.x, c.y, 11.5, { fill: C.dim, align: c.end ? "right" : "left" });
  if (s.line) {
    g.save();
    g.beginPath();
    g.rect(b.left, b.top, b.right - b.left, b.bottom - b.top);
    g.clip();
    line(...s.line, C.line, [9, 5], 1.6);
    g.restore();
  }
  let used = false;
  for (const m of s.marks) {
    const f = m.face;
    const color = m.pin >= 0 ? PIN_DARK[m.pin] : C.dim;
    if (f && (f.x !== m.x || f.y !== m.y)) line(m.x, m.y, f.x, f.y, C.dim);
    if (m.text) {
      disc(m.x, m.y, m.r, C.raised, m.pin >= 0 ? color : "#68798f", m.pin >= 0 ? 3 : 1);
      text(m.text, m.x, m.y + 4, 11, { weight: 700, align: "center" });
    } else if (m.pin >= 0) shape(m.pin, m.x, m.y, m.r);
    else if (m.thin) {
      g.setLineDash([2, 1.5]);
      disc(m.x, m.y, m.r, C.panel, C.dim, 1.4);
      g.setLineDash([]);
    } else {
      g.globalAlpha = 0.65;
      disc(m.x, m.y, m.r, C.dim);
      g.globalAlpha = 1;
      disc(m.x, m.y, m.r, null, C.panel, 1);
    }
    if (!f) continue;
    const im = photos.get(f.url);
    disc(f.x, f.y, f.r, C.raised);
    if (im) {
      used = true;
      g.save();
      g.beginPath();
      g.arc(f.x, f.y, f.r, 0, 2 * Math.PI);
      g.clip();
      const side = Math.min(im.naturalWidth, im.naturalHeight);
      g.drawImage(im, (im.naturalWidth - side) / 2, 0, side, side, f.x - f.r, f.y - f.r, f.r * 2, f.r * 2);
      g.restore();
    } else text(initials(m.name), f.x, f.y + f.r * 0.27, f.r * 0.75, { weight: 750, align: "center" });
    disc(f.x, f.y, f.r, null, m.pin >= 0 ? color : "#68798f", m.pin >= 0 ? 3 : 1.5);
    if (m.pin >= 0) shape(m.pin, f.x + f.r * 0.75, f.y + f.r * 0.75, 5.5);
  }
  for (const l of s.labels) {
    if (l.from) line(l.from[0], l.from[1], l.x, l.y, C.dim);
    g.fillStyle = `${C.panel}e0`;
    g.fillRect(l.x - l.w / 2, l.y - l.h / 2, l.w, l.h);
    text(l.text, l.x, l.y + l.size * 0.35, l.size, { weight: l.pin >= 0 ? 750 : 500, align: "center" });
  }
  g.restore();

  text(`Sources: ${o.sources}${used ? "; photos: NFL" : ""}`, 24, PNG_H - 36, 11, { fill: C.dim });
  text(`${APP_NAME}.io  /  Compare  /  Scatterplot`, 24, PNG_H - 14, 13, { fill: C.accent, weight: 700 });
  const pins = s.marks.filter((m) => m.pin >= 0).sort((a, z) => a.pin - z.pin);
  let px = PNG_W - 24;
  for (const m of pins.reverse()) {
    text(m.name, px, PNG_H - 14, 13, { weight: 700, align: "right" });
    px -= g.measureText(m.name).width + 12;
    shape(m.pin, px, PNG_H - 18.5, 5);
    px -= 20;
  }
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
  if (!blob) throw new Error("the picture could not be made");
  save(blob, o.filename);
}
