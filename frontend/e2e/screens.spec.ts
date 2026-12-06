import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), "../../docs/screenshots");
mkdirSync(OUT, { recursive: true });

async function settle(page: Page) {
  await page.waitForLoadState("networkidle");
  await expect(page.locator('[role="status"][aria-live="polite"] .animate-pulse')).toHaveCount(0);
  await page.waitForTimeout(400);
}

async function firstOpportunityId(page: Page): Promise<number> {
  const data = await (await page.request.get("/api/opportunities?page_size=1")).json();
  return data.items[0].id;
}

test("capture key pages with real data and record accessibility results", async ({ page }) => {
  const report: Record<string, string[]> = {};
  const opp = await firstOpportunityId(page);
  const cluster = (await (await page.request.get("/api/pain-points?page_size=1&sort=sources")).json()).items[0].id;
  const pages: [string, string, ((p: Page) => Promise<void>)?][] = [
    ["overview", "/"],
    ["signals-split", "/signals?view=split", async (p) => { await p.locator("body").press("j"); await p.waitForTimeout(800); }],
    ["pain-points", "/pain-points"],
    ["pain-point-detail", `/pain-points/${cluster}`],
    ["opportunities", "/opportunities"],
    ["opportunity-detail", `/opportunities/${opp}`],
    ["opportunity-score", `/opportunities/${opp}`, async (p) => { await p.getByRole("tab", { name: "評分" }).click(); }],
    ["technology", "/technology?sort=popular"],
    ["startups", "/startups"],
    ["sources", "/sources"],
    ["reports", "/reports"],
    ["settings", "/settings"],
    ["integrations", "/integrations"],
    ["help", "/help"],
  ];
  for (const theme of ["dark", "light"] as const) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate((t) => localStorage.setItem("radar-theme", t), theme);
    for (const [name, path, action] of pages) {
      await page.goto(path);
      await settle(page);
      if (action) await action(page);
      await page.waitForTimeout(300);
      await page.screenshot({ path: `${OUT}/${name}-${theme}.png` });
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
      report[`${name}-${theme}`] = results.violations.map(
        (v) => `${v.impact} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`,
      );
    }
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [name, path] of [["overview", "/"], ["signals", "/signals?view=list"], ["opportunity-detail", `/opportunities/${opp}`], ["integrations", "/integrations"]] as const) {
    await page.goto(path);
    await settle(page);
    await page.screenshot({ path: `${OUT}/mobile-${name}-light.png` });
  }
  await page.evaluate(() => localStorage.setItem("radar-theme", "dark"));
  writeFileSync(`${OUT}/a11y-report.json`, JSON.stringify(report, null, 2));
  const serious = Object.entries(report).flatMap(([k, v]) => v.filter((x) => x.startsWith("serious") || x.startsWith("critical")).map((x) => `${k}: ${x}`));
  console.log(serious.join("\n") || "no serious or critical violations");
});
