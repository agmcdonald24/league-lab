import { defineConfig, devices } from "@playwright/test";
import { classicState } from "./playwright.classic";

// DY-11: the college game log and the College Film Room on the hand-written fixtures (e2e/dy11/college.spec.ts) at
// 320, 390 (phones: the sheet) and 1280 px (the player beside the log). Its own preview port (DY11_PORT, default 8611)
// so it never reuses another worktree's server:
//   npm run build && npx playwright test --config playwright.dy11.config.ts        (screenshots: SHOTS_DIR)
const port = Number(process.env.DY11_PORT ?? 8611);
const phone = { ...devices["iPhone 13"], browserName: "chromium" as const, serviceWorkers: "block" as const, deviceScaleFactor: 2 };
export default defineConfig({
  testDir: "e2e",
  testMatch: "**/dy11/*.spec.ts",
  workers: 1,
  timeout: 60_000,
  reporter: [["list"]],
  use: { baseURL: `http://localhost:${port}`, storageState: classicState(`http://localhost:${port}`), trace: "off", serviceWorkers: "block" },
  webServer: { command: `npx vite preview --port ${port} --strictPort`, url: `http://localhost:${port}/`, reuseExistingServer: false, timeout: 60_000 },
  projects: [
    { name: "phone-320", use: { ...phone, viewport: { width: 320, height: 700 } } },
    { name: "phone-390", use: { ...phone, viewport: { width: 390, height: 844 } } },
    { name: "desktop-1280", use: { browserName: "chromium", viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2, serviceWorkers: "block" } },
  ],
});
