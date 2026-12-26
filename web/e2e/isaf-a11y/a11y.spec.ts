// Responsive layout and accessibility, on fixtures: the palette's contrast in both themes, the header on narrow phones,
// the player pane as a modal on a phone (and beside the page on a computer), the menu, the player search from the
// keyboard, focus on a new screen, form errors, the public pages' tables, reduced motion and print.
import { expect, test, type Page } from "@playwright/test";
import { DYNASTY, serveFixtures } from "../fixtures";

const REF = "ref:half";
const phoneOnly = () => test.skip(test.info().project.name !== "phone", "a phone behaviour");
const desktopOnly = () => test.skip(test.info().project.name !== "desktop", "a computer behaviour");
const focusInPane = (page: Page) => page.evaluate(() => !!document.activeElement?.closest("[data-drawer]"));

for (const scheme of ["light", "dark"] as const)
  test(`contrast, ${scheme}: text at 4.5, control borders at 3`, async ({ page, context }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await serveFixtures(context);
    await page.goto("/leagues");
    await page.getByTestId("username-form").waitFor();
    const bad = await page.evaluate(() => {
      const c = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
      const css = getComputedStyle(document.documentElement);
      const rgb = (v: string) => {
        c.clearRect(0, 0, 1, 1);
        c.fillStyle = v;
        c.fillRect(0, 0, 1, 1);
        return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3);
      };
      const tok = (n: string) => rgb(css.getPropertyValue(`--ll-${n}`).trim());
      const mix = (a: number[], b: number[], p: number) => a.map((x, i) => x * p + b[i] * (1 - p));
      const lum = (v: number[]) => {
        const [r, g, b] = v.map((x) => ((x /= 255) <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const ratio = (a: number[], b: number[]) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);
      const out: string[] = [];
      const need = (n: string, a: number[], b: number[], min: number) => ratio(a, b) < min && out.push(`${n} ${ratio(a, b).toFixed(2)}`);
      for (const bg of ["page", "surface", "raised"]) {
        for (const t of ["good", "bad"]) need(`${t} on its 22% wash over ${bg}`, tok(t), mix(tok(t), tok(bg), 0.22), 4.5);
        need(`accent on ${bg}`, tok("accent"), tok(bg), 4.5);
        need(`line-strong on ${bg}`, tok("line-strong"), tok(bg), 3);
      }
      need("accent on accent-soft", tok("accent"), tok("accent-soft"), 4.5);
      need("on-accent on accent", tok("on-accent"), tok("accent"), 4.5);
      return out;
    });
    expect(bad).toEqual([]);
  });

test("a narrow phone's header: the scoring is readable and nothing covers the search", async ({ page, context }) => {
  phoneOnly();
  await serveFixtures(context);
  await page.goto(`/leagues`);
  for (const width of [320, 375, 390, 430]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto(`/rankings?league=${REF}`);
    await expect(page.getByTestId("ref-short")).toHaveText("Half PPR");
    const m = await page.evaluate(() => {
      const el = (t: string) => document.querySelector(`[data-testid="${t}"]`)!;
      const box = (t: string) => el(t).getBoundingClientRect();
      const s = box("search-open");
      return {
        label: el("ref-short").scrollWidth <= el("ref-short").clientWidth,
        order: box("ref-button").right <= box("ref-open").left && box("ref-open").right <= s.left && s.right <= box("overflow").left,
        hit: !!document.elementFromPoint(s.left + s.width / 2, s.top + s.height / 2)?.closest('[data-testid="search-open"]'),
        wide: document.documentElement.scrollWidth,
      };
    });
    expect(m, `${width} px`).toEqual({ label: true, order: true, hit: true, wide: width });
    await expect(page.getByTestId("ref-open")).toHaveAccessibleName(/open your league/i);
  }
});

test("phone: the player pane is a modal — focus stays in it, Escape and Back close it, focus returns", async ({ page, context }) => {
  phoneOnly();
  await serveFixtures(context);
  await page.goto(`/players?league=${DYNASTY}`);
  const name = page.locator('main a[href^="/player/"]').first();
  await name.waitFor();
  const href = await name.getAttribute("href");
  const pane = page.getByTestId("pane");
  for (const close of ["Escape", "Back"]) {
    await name.focus();
    await page.keyboard.press("Enter");
    await expect(pane).toBeVisible();
    await expect(pane).toHaveAttribute("role", "dialog");
    await expect(pane).toHaveAttribute("aria-modal", "true");
    await expect.poll(() => focusInPane(page)).toBe(true);
    // the page under it is out of reach
    expect(await page.evaluate(() => [...document.querySelectorAll('main, [data-testid="top-bar"]')].every((e) => !!e.closest("[inert]")))).toBe(true);
    for (let i = 0; i < 25; i++) {
      await page.keyboard.press("Tab");
      expect(await page.evaluate(() => document.activeElement === document.body || !!document.activeElement?.closest("[data-drawer]")), `Tab ${i + 1}`).toBe(true);
    }
    if (close === "Back") await page.goBack();
    else await page.keyboard.press("Escape");
    await expect(pane).toHaveCount(0);
    await expect.poll(() => page.evaluate(() => document.activeElement?.getAttribute("href"))).toBe(href);
    expect(await page.evaluate(() => document.querySelectorAll("[inert]").length)).toBe(0);
  }
});

test("computer: the pane sits beside a page that stays usable", async ({ page, context }) => {
  desktopOnly();
  await serveFixtures(context);
  await page.goto(`/players?league=${DYNASTY}`);
  await page.locator('main a[href^="/player/"]').first().click();
  const pane = page.getByTestId("pane");
  await expect(pane).toHaveAttribute("role", "complementary");
  await expect(pane).not.toHaveAttribute("aria-modal", /.*/);
  expect(await page.evaluate(() => !!document.querySelector("main")!.closest("[inert]"))).toBe(false);
});

test("the menu: every entry reachable on a short screen, Escape and a click elsewhere close it", async ({ page, context }) => {
  await page.setViewportSize({ width: 740, height: 360 });
  await serveFixtures(context);
  await page.goto(`/rankings?league=${REF}`);
  const button = page.getByTestId("overflow");
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  const menu = page.locator("#ll-more");
  const last = menu.locator("a, button").last();
  await last.focus();
  await expect(last).toBeInViewport({ ratio: 0.9 });
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(button).toBeFocused();
  await button.click();
  await expect(menu).toBeVisible();
  await page.mouse.click(300, 340 - 80);
  await expect(menu).toBeHidden();
});

test("player search from the keyboard: arrows choose, the count is said, Escape gives the focus back", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto(`/players?league=${DYNASTY}`);
  const phone = test.info().project.name === "phone";
  if (phone) await page.getByTestId("search-open").click();
  const box = page.getByTestId("search");
  await expect(box).toHaveAttribute("role", "combobox");
  await box.fill("ja");
  const hits = page.getByTestId("search-hit");
  await expect(hits.first()).toBeVisible();
  await expect(page.getByTestId("search-status")).toContainText(/\d+ /);
  await expect(box).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("ArrowDown");
  const active = await box.getAttribute("aria-activedescendant");
  expect(active).toBeTruthy();
  await expect(page.locator(`[id="${active}"]`)).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("Escape");
  await expect(hits).toHaveCount(0);
  if (phone) {
    if (await box.isVisible()) await page.keyboard.press("Escape");
    await expect(page.getByTestId("search-open")).toBeFocused();
  }
});

test("the skip link goes to the page, and a new screen takes the focus when its link is gone", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto(`/leagues`);
  await page.goto(`/rankings?league=${REF}`);
  await page.locator("main h1").waitFor();
  await page.keyboard.press("Tab");
  await expect(page.getByTestId("skip")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  // the menu's link goes with the menu: the new screen's heading has the focus, not the top of the document
  await page.getByTestId("overflow").click();
  await page.getByTestId("menu-about").focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/about/);
  await expect(page.locator("main h1")).toBeFocused();
});

test("setup says what is missing, beside the field", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto("/leagues");
  const field = page.getByTestId("username");
  await field.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("username-error")).toHaveText("Type your Sleeper username, or paste a league link.");
  await expect(field).toHaveAttribute("aria-invalid", "true");
  await expect(field).toHaveAccessibleDescription(/Type your Sleeper username/);
  await page.setViewportSize({ width: 320, height: 700 });
  expect((await field.boundingBox())!.width).toBeGreaterThan(220);
});

test("matchups on a tablet: the two selects show their choice at every width", async ({ page, context }) => {
  desktopOnly();
  await serveFixtures(context);
  await page.goto(`/matchups?league=${DYNASTY}`);
  await page.getByTestId("board-sort").waitFor();
  const narrow: string[] = [];
  for (let width = 620; width <= 1080; width += 20) {
    await page.setViewportSize({ width, height: 900 });
    for (const t of ["board-game", "board-sort"]) {
      const w = (await page.getByTestId(t).boundingBox())!.width;
      if (w < 125) narrow.push(`${t} ${Math.round(w)} px at ${width}`);
    }
  }
  expect(narrow).toEqual([]);
});

test("a public table on a phone: the player's column stays, the box is a named stop for the keyboard", async ({ page, context }) => {
  phoneOnly();
  await serveFixtures(context);
  const cols = Array.from({ length: 12 }, (_, i) => i);
  await page.route("**/api/public/page**", (r) =>
    r.fulfill({
      json: {
        path: "/nfl/2026/wr", title: "t", h1: "Leaders", description: "d", updated: null, breadcrumbs: [],
        body: `<div class="tw" role="region" aria-label="Leaders" tabindex="0"><table><caption><span>Leaders</span></caption><thead><tr><th scope="col" class="num">Rank</th><th scope="col" class="text rh">Player</th>${cols.map((i) => `<th scope="col" class="num">Column ${i}</th>`).join("")}</tr></thead><tbody><tr><td class="num">1</td><th scope="row" class="text">Amon-Ra St. Brown</th>${cols.map((i) => `<td class="num">1,2${i}</td>`).join("")}</tr></tbody></table></div><dl class="facts"><dt>Height / weight</dt><dd>6 ft 0 in</dd></dl>`,
      },
    }),
  );
  await page.goto("/nfl/2026/wr");
  const box = page.getByRole("region", { name: "Leaders" });
  await expect(box).toHaveAttribute("tabindex", "0");
  const left = await box.evaluate((e) => {
    e.scrollLeft = 300;
    return e.querySelector("tbody th")!.getBoundingClientRect().left - e.getBoundingClientRect().left;
  });
  expect(Math.abs(left)).toBeLessThan(3);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test("print: dark text on white, no app chrome", async ({ page, context }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await serveFixtures(context);
  await page.goto(`/rankings?league=${REF}`);
  await page.locator("main h1").waitFor();
  await page.emulateMedia({ media: "print", colorScheme: "dark" });
  await expect(page.getByTestId("top-bar")).toBeHidden();
  const ink = await page.locator("main h1").evaluate((e) => getComputedStyle(e).color.match(/\d+(\.\d+)?/g)!.slice(0, 3).map(Number));
  expect(Math.max(...ink)).toBeLessThan(80);
});

test("a row that shows a player's details is a button for the keyboard, his name its own link", async ({ page, context }) => {
  desktopOnly();
  await serveFixtures(context);
  await page.goto(`/receivers?league=${DYNASTY}&view=cards`);
  const pick = page.getByTestId("receivers-list").getByTestId("row-pick").nth(1);
  await expect(pick).toHaveAccessibleName(/^Show .+'s details$/);
  await expect(pick).toHaveAttribute("aria-pressed", "false");
  await pick.focus();
  await page.keyboard.press("Enter");
  await expect(pick).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/pick=/);
});
