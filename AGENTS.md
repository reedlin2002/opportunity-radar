# AGENTS.md

給在這個 Repo 工作的 AI Coding Agent 與維護者。使用繁體中文溝通；修改前先讀相關程式碼與 `docs/`。

## 專案架構

- `backend/`：Python 3.12、FastAPI、SQLAlchemy 2、Alembic、PostgreSQL 17 + pgvector。同一個套件提供 `radar serve`（API）與 `radar worker`（排程與工作）。
  - `radar/sources/`：Adapter（`fetch` 只回傳 `SignalDraft`，不碰資料庫）、HTTP（Rate Limit、退避、夾具重播）、`netguard`（SSRF、robots、條款封鎖）、`registry`（來源政策目錄）、`manual`（匯入）。
  - `radar/pipeline/`：`ingest`、`dedup`、`classify` + `lexicon`、`entities`、`cluster`、`opportunities`、`scoring`（純函式）、`tracking`、`runner`（入口）、`maintenance`。
  - `radar/ai/`：Provider、Embedding、Schema、`guard`（注入、引述驗證）、`service`（預算、驗證、重試）。
  - `radar/jobs/`：Postgres 佇列、排程、Worker、處理器。
  - `radar/api/`：路由與 `serializers.py`。
- `skills/radar-intelligence/`：給 Copilot／Claude Code／Codex 的 Agent Skill。`scripts/` 只能用 Python 標準函式庫（CLI、MCP Server、安裝程式共用 `radar_client.py` 的工具目錄）；`references/api.md` 由工具目錄產生。
- `frontend/`：React 19、Vite、TypeScript、Tailwind v4、Radix、TanStack Query／Table、ECharts、Lucide。頁面在 `src/features/`，共用元件在 `src/components/`，型別鏡像在 `src/lib/types.ts`。
- `docs/`：產品規格、架構、設計、資料來源、資料模型、AI Pipeline、測試、部署、Roadmap。

## 開發規範

- 新增或變更 API 回應時，同步更新 `frontend/src/lib/types.ts`。
- 資料庫變更一律走 Alembic：`uv run alembic revision --autogenerate -m "..."`，檢查產生的檔案後再提交。
- 分析結果只增不改：新的分類寫 `signal_classifications`、新的分數寫 `opportunity_scores`、機會變化寫 `opportunity_history`。
- 評分必須保持純函式且可解釋；不要讓 LLM 直接產生分數。
- 外部內容一律當作不可信資料：送進 LLM 前用 `untrusted_json`，輸出用 Pydantic Schema 驗證，痛點引述用 `verify_quote`。
- API Key 只從環境變數讀取（`radar/config.py`），不得寫入資料庫、日誌或 API 回應。
- Agent API（`/api/agent/v1`）只能新增 GET，並使用 `serializers.py` 的白名單投影；不得回傳研究筆記、收藏、追蹤、工作區／驗證狀態、來源設定、錯誤訊息或原始 payload。新增工具時同步更新 `skills/radar-intelligence/scripts/radar_client.py` 的 `TOOLS`。
- 對外請求一律經過 `SourceHttp`（User-Agent、Rate Limit、退避、用量統計）。

## 測試規範

- 後端：`cd backend && uv run ruff check radar tests scripts && uv run pytest`（需要 `docker compose up -d db`）。
- 前端：`cd frontend && pnpm typecheck && pnpm lint && pnpm test && pnpm build`。
- E2E：`cd frontend && pnpm test:e2e`（自動啟動隔離後端，使用錄製夾具，不連網）。
- 只在系統邊界替換（外部 HTTP、LLM）；資料庫使用真實 PostgreSQL。測試失敗要如實記錄，不得把未驗證的功能寫成已完成。
- 改了 UI 就重新執行 `pnpm exec playwright test -c playwright.screens.config.ts` 更新截圖與無障礙報告。

## UI／UX 規範

- 遵循 `docs/DESIGN.md`：只用語意 Token（`bg-surface`、`text-fg-2`、`text-accent`…），不寫死色碼；深淺主題都要檢查。
- 主色只用於主要操作、選取狀態、訊號與關鍵數值；不加漸層、玻璃擬態、Emoji 圖示、全大寫標籤、以「·」串接的中繼資料。
- 只有圖示的按鈕要有 `aria-label` 與 Tooltip；狀態要同時用圖示、文字與顏色；觸控目標至少 24px（行動裝置 44px）。
- 每個資料頁都要有 Loading、Empty、Error 狀態；篩選與選取寫入 URL。
- 文案：繁體中文、主動語態、按鈕說明結果；錯誤訊息說明如何修正。
- `.claude/commands/web-interface-guidelines.md` 是 UI Review 清單；`.claude/skills/frontend-design/` 是視覺設計指引。

## 資料真實性

- 正式資料庫不得放任何示範或捏造資料；空資料時顯示空狀態並引導同步。
- 不得捏造市場需求、競品、來源、統計數字或研究結論。證據不足就顯示「證據不足」或「未知」。
- AI 產生的內容必須標示方法（`llm:<provider>:<model>`）並附引用；規則產生的內容標示為規則。
- 分數只代表研究優先順序，不代表商業成功機率。

## 第三方資料來源限制

詳見 `docs/DATA_SOURCES.md`。重點：

- **Y Combinator**：條款禁止 scraping／robots／data mining；只能手動匯入。YC 新創改由 HN 官方 API 的 Launch HN 取得。
- **Product Hunt、Reddit**：需授權，商業使用有限制；未取得授權前不要實作自動蒐集。
- **Google Trends**：官方 API 為 alpha 且需核准；不使用非官方爬取套件。
- **robots.txt 或 Content-Signal 拒絕 AI 使用的網站**（例如 TechNews、INSIDE）不納入。
- 新增來源前完成 `DATA_SOURCES.md` 的檢查清單，並在 `radar/sources/registry.py` 登錄政策。

## 常見錯誤與避免方式

| 錯誤 | 避免方式 |
|---|---|
| 部分唯一索引的 `ON CONFLICT` 在 psycopg 自動 prepare 後失敗 | `index_where` 使用字面值 `text("status IN ('queued', 'running')")` |
| Windows 上 `localhost` 先試 IPv6 導致連線延遲 5 秒 | 預設使用 `127.0.0.1` |
| Windows 路徑不能有 `:`（例如 `rss:ithome`） | 用 `fixture_folder()` 轉換 |
| Issue 模板文字形成假群組 | Adapter 層清除模板（`clean_issue_body`） |
| HN 留言中以「>」開頭的引文被當成作者的痛點 | `_usable_sentence` 排除引文、標題與表格 |
| 測試或 CLI 意外觸發排程而呼叫真實 API | `Worker.drain()` 預設不跑排程；測試設定 `RADAR_SOURCE_FIXTURES_DIR` |
| 失敗的測試留下未關閉的 Session 卡住 TRUNCATE | `conftest.py` 每個測試後 `close_all_sessions()` 並設 `lock_timeout` |
| FastAPI 路由 `/reports/{id}` 攔截 `/reports/{id}.md` | 較具體的路由放在前面 |
| 用 heredoc 跑 Python 修改含 `\n` 的原始碼會被轉成真實換行 | 用編輯工具修改，或避免在 heredoc 中寫跳脫字元 |
| 小型本機模型不遵守語言或漏欄位 | Schema 驗證擋下並退回規則；在使用者訊息尾端重申要求 |
