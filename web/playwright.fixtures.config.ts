import { defineConfig, devices } from "@playwright/test";
import { classicState } from "./playwright.classic";

// The web app on fixtures (e2e/fixtures.spec.ts; plan F2): no API, no database, no Sleeper — every /api call is
// answered from web/fixtures/*.json by route interception (e2e/fixtures.ts). The built app (web/dist) is served by
// `vite preview` on :8584 (started here). Phone (iPhone 13 UA, 390 × 844, touch) and desktop (1300 × 900).
//   npm run build && npm run e2e:fixtures            (screenshots: SHOTS_DIR, default e2e/.out)
// FIXTURES_PORT: another port when :8584 is taken (several worktrees on one machine)
const port = Number(process.env.FIXTURES_PORT ?? 8584);
export default defineConfig({
  testDir: "e2e",
  testMatch: ["**/fixtures.spec.ts", "**/dy8b/card.spec.ts", "**/dy8b/room.spec.ts", "**/dy11/college.spec.ts", "**/pr1/team.spec.ts", "**/pr3/my-picks.spec.ts", "**/isaf-*/**/*.spec.ts", "**/week/week.spec.ts", "**/ms1/my-season.spec.ts"],
  workers: 1,
  timeout: 60_000,
  reporter: [["list"]],
  use: { baseURL: `http://localhost:${port}`, storageState: classicState(`http://localhost:${port}`), trace: "off", serviceWorkers: "block" },
  webServer: { command: `npx vite preview --port ${port} --strictPort`, url: `http://localhost:${port}/`, reuseExistingServer: true, timeout: 60_000 },
  projects: [
    { name: "phone", use: { ...devices["iPhone 13"], browserName: "chromium", viewport: { width: 390, height: 844 }, serviceWorkers: "block" } },
    { name: "desktop", use: { browserName: "chromium", viewport: { width: 1300, height: 900 }, serviceWorkers: "block" } },
  ],
});
