// The words over a stadium photo, measured on the worst photo there is: plain white, so what is measured is the fade.
import type { Page } from "@playwright/test";

/** The texts inside `testid` that fall under 4.5 to 1 (3 to 1 from 24 px), each with its ratio. */
export async function lowOnWhite(page: Page, testid: string): Promise<string[]> {
  await page.addStyleTag({ content: `[data-testid=${testid}] .nx-scene{content:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='9' height='9'%3E%3Crect width='9' height='9' fill='white'/%3E%3C/svg%3E")!important;filter:none}` });
  const words = await page.getByTestId(testid).evaluate((el) => {
    const out: { text: string; x: number; y: number; w: number; h: number; color: number[]; big: boolean }[] = [];
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const px = document.createElement("canvas").getContext("2d")!;
    while (walk.nextNode()) {
      const t = walk.currentNode;
      if (!t.textContent!.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(t);
      const r = range.getBoundingClientRect();
      const p = t.parentElement!.getBoundingClientRect(); // a clamped name's hidden lines are not on screen
      const b = { x: r.x, y: Math.max(r.y, p.y), width: r.width, height: Math.min(r.bottom, p.bottom) - Math.max(r.y, p.y) };
      if (b.width < 2 || b.height < 2) continue;
      const c = getComputedStyle(t.parentElement!);
      px.fillStyle = c.color;
      px.fillRect(0, 0, 1, 1);
      out.push({ text: t.textContent!.trim(), x: b.x, y: b.y, w: b.width, h: b.height, color: [...px.getImageData(0, 0, 1, 1).data].slice(0, 3), big: parseFloat(c.fontSize) >= 24 });
    }
    return out;
  });
  await page.addStyleTag({ content: `[data-testid=${testid}] *{-webkit-text-fill-color:transparent!important} [data-testid=${testid}] .rounded-full{visibility:hidden}` });
  const shot = (await page.screenshot()).toString("base64");
  const low = await page.evaluate(async ([src, ws]) => {
    const img = new Image();
    img.src = `data:image/png;base64,${src}`;
    await img.decode();
    const cv = document.createElement("canvas");
    cv.width = img.width;
    cv.height = img.height;
    const g = cv.getContext("2d")!;
    g.drawImage(img, 0, 0);
    const lum = (c: ArrayLike<number>) => [0, 1, 2].map((i) => c[i] / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((a, v, i) => a + v * [0.2126, 0.7152, 0.0722][i], 0);
    const bad: string[] = [];
    for (const t of ws as { text: string; x: number; y: number; w: number; h: number; color: number[]; big: boolean }[]) {
      const d = g.getImageData(t.x, t.y, Math.max(1, t.w), Math.max(1, t.h)).data;
      let top = 0;
      for (let i = 0; i < d.length; i += 4) top = Math.max(top, lum(d.subarray(i, i + 3)));
      const ratio = (lum(t.color) + 0.05) / (top + 0.05);
      if (ratio < (t.big ? 3 : 4.5)) bad.push(`${t.text}: ${ratio.toFixed(2)}`);
    }
    return bad;
  }, [shot, words] as const);
  return low;
}
