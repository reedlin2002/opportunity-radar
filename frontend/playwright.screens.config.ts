import { defineConfig, devices } from "@playwright/test";

// Captures acceptance screenshots and accessibility reports from a running instance with real data:
//   RADAR_SCREENS_URL=http://localhost:5180 pnpm exec playwright test -c playwright.screens.config.ts
export default defineConfig({
  testDir: "./e2e",
  testMatch: ["**/screens.spec.ts"],
  timeout: 180_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.RADAR_SCREENS_URL ?? "http://localhost:5180",
    locale: "zh-TW",
    timezoneId: "Asia/Taipei",
    reducedMotion: "reduce",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
