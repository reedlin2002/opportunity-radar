import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

// Serial user journey on a fresh database. Data comes from recorded real API responses (fixture mode).
test.describe.configure({ mode: "serial" });

const api = (page: Page, path: string) => page.request.get(`/api${path}`).then((r) => r.json());

async function expectNoSeriousA11yViolations(page: Page, label: string) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${label}: ${v.id} (${v.nodes.length}) ${v.help}`)).toEqual([]);
}

test("1. empty state guides the first sync", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "還沒有任何市場訊號" })).toBeVisible();
  await expect(page.getByText("測試模式")).toBeVisible();
  await expectNoSeriousA11yViolations(page, "empty overview");
  await page.getByRole("link", { name: "前往資料來源" }).click();
  await expect(page).toHaveURL(/\/sources$/);
  await page.goto("/opportunities");
  await expect(page.getByRole("heading", { name: "還沒有產品機會" })).toBeVisible();
});

test("2. user starts a sync and real signals are stored", async ({ page }) => {
  await page.goto("/sources");
  await page.getByRole("button", { name: /同步全部來源/ }).click();
  await expect(page.getByText(/已開始同步 5 個來源/)).toBeVisible();
  await expect
    .poll(async () => {
      const jobs = await api(page, "/jobs?limit=20");
      return jobs.items.filter((j: { status: string }) => j.status === "queued" || j.status === "running").length;
    }, { timeout: 90_000, intervals: [1000] })
    .toBe(0);
  const jobs = await api(page, "/jobs?limit=20");
  expect(jobs.items.every((j: { status: string }) => j.status === "succeeded")).toBe(true);
  const signals = await api(page, "/signals?page_size=1");
  expect(signals.total).toBeGreaterThan(100);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "總覽" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "值得研究的產品機會" })).toBeVisible();
});

test("3. syncing again does not duplicate stored signals", async ({ page }) => {
  const before = (await api(page, "/signals?page_size=1&include_duplicates=true")).total;
  await page.goto("/sources");
  await page.getByRole("button", { name: /同步全部來源/ }).click();
  await expect
    .poll(async () => (await api(page, "/jobs?limit=40")).active, { timeout: 90_000, intervals: [1000] })
    .toBe(0);
  const after = (await api(page, "/signals?page_size=1&include_duplicates=true")).total;
  expect(after).toBe(before);
});

test("4. search, filter and inspect signals with the keyboard", async ({ page }) => {
  await page.goto("/signals");
  await page.getByLabel("來源", { exact: true }).selectOption("huggingface");
  await expect(page).toHaveURL(/source=huggingface/);
  // Rows from the previous query stay visible while refetching; wait until every row is a Hugging Face row.
  await expect
    .poll(async () => {
      const texts = await page.locator("tbody tr").allInnerTexts();
      return texts.length > 0 && texts.every((t) => t.includes("Hugging Face"));
    })
    .toBe(true);

  await page.getByLabel("來源", { exact: true }).selectOption("");
  await page.getByRole("searchbox", { name: "搜尋訊號" }).fill("model");
  await expect(page).toHaveURL(/q=model/);
  await expect(page.getByText(/已包含語意相近的結果/)).toBeVisible();

  // Secondary filters stay folded until needed; an active one keeps the panel open and is counted.
  await expect(page.getByLabel("從")).toHaveCount(0);
  await page.getByRole("button", { name: /更多篩選/ }).click();
  await page.getByRole("checkbox", { name: "只看收藏" }).click();
  await expect(page).toHaveURL(/bookmarked=1/);
  await expect(page.getByRole("checkbox", { name: "只看收藏" })).toBeChecked();
  await expect(page.getByRole("button", { name: "更多篩選（1）" })).toHaveAttribute("aria-expanded", "true");
  await page.getByRole("checkbox", { name: "只看收藏" }).click();
  await expect(page).not.toHaveURL(/bookmarked=1/);
  await expect(page.getByRole("checkbox", { name: "只看收藏" })).not.toBeChecked();
  await expect(page.locator("tbody tr").first()).toBeVisible();

  await page.getByRole("radio", { name: "分割" }).click();
  await page.locator("body").press("j");
  await expect(page.getByRole("link", { name: "查看原始來源" })).toBeVisible();
  await expect(page.getByText("來源追溯資訊")).toBeVisible();
  await expectNoSeriousA11yViolations(page, "signals split view");
});

test("5. opportunities trace back to original evidence", async ({ page }) => {
  await page.goto("/opportunities");
  const first = page.locator("tbody tr").first().getByRole("link").first();
  await expect(first).toBeVisible();
  await first.click();
  await expect(page.getByText("機會分數")).toBeVisible();
  // The core conclusion comes first: confidence verdict, independence of the evidence, a verbatim quote.
  const conclusion = page.getByRole("region", { name: "核心結論" });
  await expect(conclusion).toBeVisible();
  await expect(conclusion).toContainText(/需求證據 \d+ 則，來自 \d+ 位獨立作者、\d+ 個來源/);
  await expect(conclusion.locator("blockquote")).toBeVisible();
  await page.getByRole("tab", { name: /證據/ }).click();
  const evidenceLinks = page.getByRole("tabpanel").getByRole("link");
  await expect(evidenceLinks.first()).toBeVisible();
  const href = await evidenceLinks.first().getAttribute("href");
  expect(href).toMatch(/^https:\/\/(news\.ycombinator\.com|github\.com|huggingface\.co|arxiv\.org|www\.ithome\.com\.tw)/);
  await page.getByRole("tab", { name: "評分" }).click();
  await expect(page.getByRole("heading", { name: "需求證據" })).toBeVisible();
  await expectNoSeriousA11yViolations(page, "opportunity detail");
});

test("6. bookmark, watch, add to workspace and export the product brief", async ({ page }) => {
  await page.goto("/opportunities");
  await page.locator("tbody tr").first().getByRole("link").first().click();
  await page.getByRole("main").getByRole("button", { name: "收藏", exact: true }).first().click();
  await expect(page.getByText("已收藏")).toBeVisible();
  await page.getByRole("button", { name: "追蹤", exact: true }).click();
  await expect(page.getByText(/已開始追蹤/)).toBeVisible();
  await page.getByLabel("工作區狀態").selectOption("researching");
  await expect(page.getByText("已更新狀態")).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "匯出 Product Brief" }).click();
  const download = await downloadPromise;
  const path = await download.path();
  const brief = readFileSync(path!, "utf-8");
  expect(brief).toContain("# Product Brief");
  expect(brief).toContain("## 證據清單");
  expect(brief).toMatch(/https:\/\//);

  await page.goto("/watchlist");
  await expect(page.getByText("產品機會").first()).toBeVisible();
  await page.goto("/workspace");
  await expect(page.getByRole("heading", { name: "研究中" })).toBeVisible();
  await page.goto("/opportunities?bookmarked=1");
  await expect(page.locator("tbody tr")).toHaveCount(1);
});

test("7. reports, technology, startups and pain points render real data", async ({ page }) => {
  await page.goto("/reports");
  await page.getByRole("button", { name: "產生每日報告" }).click();
  await expect(page.getByRole("heading", { name: /每日情報/ }).first()).toBeVisible();
  await page.goto("/technology");
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await page.goto("/startups");
  await expect(page.getByText("Launch HN").first()).toBeVisible();
  await page.goto("/pain-points?min=1");
  await expect(page.locator("tbody tr").first()).toBeVisible();
});

test("8. command palette searches and navigates", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Control+k");
  const dialog = page.getByRole("dialog", { name: "搜尋與快速操作" });
  await expect(dialog).toBeVisible();
  await page.keyboard.type("技術雷達");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/technology$/);
});

test("9. dark and light themes both pass accessibility checks", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expectNoSeriousA11yViolations(page, "overview dark");
  await page.getByRole("button", { name: "切換為淺色主題" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expectNoSeriousA11yViolations(page, "overview light");
  await page.goto("/sources");
  await expectNoSeriousA11yViolations(page, "sources light");
  await page.goto("/settings");
  await expectNoSeriousA11yViolations(page, "settings light");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light"); // persisted
});

test("10. mobile layout has no horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/", "/signals", "/opportunities", "/sources", "/integrations", "/help"]) {
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `horizontal overflow on ${path}`).toBeLessThanOrEqual(0);
  }
  await page.getByRole("button", { name: "開啟選單" }).click();
  await expect(page.getByRole("navigation", { name: "主要導覽" })).toBeVisible();
});

test("11. agent integration page explains setup and tests the read-only Agent API", async ({ page }) => {
  await page.goto("/integrations");
  await expect(page.getByRole("heading", { name: "Agent 整合", level: 1 })).toBeVisible();
  await expect(page.getByText("唯讀（資料庫層級）")).toBeVisible();
  await expect(page.getByText(/未設定 Token/)).toBeVisible();

  await page.getByRole("button", { name: "測試 Agent API" }).click();
  await expect(page.getByText(/Agent API 正常回應/)).toBeVisible();
  await expect(page.getByText(/測試用錄製資料/)).toBeVisible();

  // Client choice is part of the URL and switches both the install and MCP instructions.
  await page.getByRole("tablist", { name: "選擇 Agent（安裝）" }).getByRole("tab", { name: "Codex" }).click();
  await expect(page).toHaveURL(/client=codex/);
  await expect(page.getByText("install.py --target agents").first()).toBeVisible();
  await expect(page.getByText(/codex mcp add radar/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "複製安裝指令" }).first()).toBeVisible();

  const tools = page.getByRole("region", { name: "可用工具" });
  for (const tool of ["search_opportunities", "get_opportunity_evidence", "get_market_trends", "get_source_status"]) {
    await expect(tools.getByText(tool, { exact: true })).toBeVisible();
  }
  await page.getByRole("navigation", { name: "本頁導覽" }).getByRole("link", { name: "安全與限制" }).click();
  await expect(page).toHaveURL(/#security$/);
  await expectNoSeriousA11yViolations(page, "agent integration");
});

test("12. help center explains scores, confidence and agents in Traditional Chinese", async ({ page }) => {
  await page.goto("/help");
  await expect(page.getByRole("heading", { name: "說明中心", level: 1 })).toBeVisible();
  await page.getByRole("navigation", { name: "本頁導覽" }).getByRole("link", { name: "分數與可信度" }).click();
  await expect(page).toHaveURL(/#scoring$/);
  const scoring = page.getByRole("region", { name: "分數與證據可信度" });
  await expect(scoring.getByRole("cell", { name: "需求證據" })).toBeVisible();
  await expect(scoring.getByRole("cell", { name: "25%" })).toBeVisible();
  await page.getByText("我的研究筆記會被 AI Agent 讀到嗎？").click();
  await expect(page.getByText(/Agent API 不回傳研究筆記/)).toBeVisible();
  await page.getByRole("region", { name: "Agent 整合" }).getByRole("link", { name: "Agent 整合" }).click();
  await expect(page).toHaveURL(/\/integrations$/);
  await page.goto("/help");
  await expectNoSeriousA11yViolations(page, "help center");
});
