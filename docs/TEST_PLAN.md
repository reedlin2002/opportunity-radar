# 測試計畫與結果

最後執行：2026-12-06，Windows 11、Python 3.12.12、Node 22.14、PostgreSQL 17 + pgvector（Docker）。

## 原則

- 測試只驗證外部行為：API、Pipeline 入口、Adapter 與純函式的公開介面。
- 只在系統邊界替換：外部 HTTP 以**錄製的真實 API 回應**重播（`backend/tests/fixtures/http`，2026-12-05 錄製），LLM 以替身 Provider 或 HTTP mock。資料庫一律是真的 PostgreSQL（`radar_test`、`radar_e2e`），不使用 SQLite 或 mock。
- 測試資料只存在測試資料庫；正式資料庫沒有任何種子或示範資料。

## 指令

| 範圍 | 指令 | 位置 |
|---|---|---|
| 後端 Lint | `uv run ruff check radar tests scripts` | `backend/` |
| 後端測試（Unit、Integration、Pipeline、Scheduler、Schema） | `uv run pytest` | `backend/` |
| 前端型別、Lint、單元測試、建置 | `pnpm typecheck && pnpm lint && pnpm test && pnpm build` | `frontend/` |
| E2E（Playwright + axe） | `pnpm test:e2e` | `frontend/`，會自動啟動隔離的後端（8100）與前端（5190） |
| 驗收截圖與無障礙報告 | `pnpm exec playwright test -c playwright.screens.config.ts` | `frontend/`，對執行中的實例擷取 |
| 重新錄製夾具 | `uv run python scripts/record_fixtures.py` | `backend/`（會呼叫真實 API） |

## 結果

| 套件 | 結果 |
|---|---|
| 後端 pytest | **60 passed**（約 15–20 秒） |
| 後端 ruff | 無問題 |
| 前端 tsc／ESLint | 0 錯誤；1 個警告（TanStack Table 與 React Compiler 相容性提示，屬資訊性） |
| 前端 Vitest | **5 passed** |
| Playwright E2E | **10 passed**（約 54 秒） |
| axe（WCAG 2.0／2.1／2.2 A、AA） | E2E 與驗收截圖的 11 個頁面 × 深淺主題：**0 個 serious／critical**（完整結果：`docs/screenshots/a11y-report.json`） |

## 驗收項目對照

| # | 驗收條件 | 驗證方式 | 結果 |
|---|---|---|---|
| 1 | 使用者能啟動資料更新 | E2E 2：在介面按「同步全部來源」，等待 5 個收集工作與分析工作完成 | 通過 |
| 2 | 真實市場訊號成功儲存 | E2E 2（錄製的真實回應，146 則）；本機開發資料庫以即時 API 同步 583 則（見下） | 通過 |
| 3 | 重複資料不會被反覆新增 | E2E 3（再次同步數量不變）；`test_ingest_is_idempotent…`、`test_cross_source_duplicates…`、`test_duplicate_jobs_are_prevented` | 通過 |
| 4 | 來源失敗時不影響其他來源 | `test_one_failing_source_does_not_affect_others`：一個來源 HTTP 502、一個 Rate Limit、一個成功；成功者照常寫入並串接分析，失敗者依退避重試、健康狀態降級，API 用量仍被記錄 | 通過 |
| 5 | 搜尋及篩選市場訊號 | E2E 4（來源篩選、語意搜尋、Split View、J 鍵）；`test_signal_search_filters_and_detail` | 通過 |
| 6 | AI 分析來源資料並產生結構化結果 | `test_ai_layer.py`：Schema 驗證、無效輸出重試、未逐字引用即降級、預算上限、各 Provider 請求格式；**本機 Ollama qwen3:4b 實跑**：4 則真實訊號全部通過 Schema，5 個機會產生有引用的敘述 | 通過（雲端 Provider 只有模擬測試） |
| 7 | Opportunity 能追溯至原始證據 | E2E 5（證據連結指向 HN／GitHub／HF／arXiv／iThome）；`test_pipeline_builds_traceable_opportunity`（證據 → 訊號 → 原始紀錄完整鏈結、每個痛點引述都在原文中） | 通過 |
| 8 | 新訊號能更新既有 Opportunity | `test_new_signals_update_an_existing_opportunity`、`test_supply_signals_become_feasibility_or_competition_evidence` | 通過 |
| 9 | 收藏及追蹤產品機會 | E2E 6；`test_bookmarks_round_trip`、`test_watchlist_and_alerts`（含不重複提醒） | 通過 |
| 10 | 匯出 Product Brief | E2E 6（下載檔案含證據清單與來源網址）；`test_opportunity_detail_workspace_notes_and_brief` | 通過 |
| 11 | 無資料時顯示正確的 Empty State | E2E 1（總覽與機會頁） | 通過 |
| 12 | 深色及淺色主題正常顯示 | E2E 9（切換、持久化、兩種主題的 axe 檢查）；`docs/screenshots/*-dark.png`、`*-light.png` | 通過 |
| — | 排程 | `test_scheduler_enqueues_due_schedules_once…`、`test_claim_retry_backoff_and_final_failure`、`test_rate_limit_reschedules…`、`test_stale_running_jobs_are_recovered` | 通過 |
| — | Responsive | E2E 10（390px 四個頁面無水平捲動、行動選單）；`docs/screenshots/mobile-*.png` | 通過 |
| — | 安全 | URL 匯入拒絕 ycombinator.com、回送位址與非 http(s)；提示注入偵測；tick 端點未設 Token 時關閉 | 通過 |

## 真實資料驗證（開發資料庫）

2026-12-05 以即時 API 同步全部 5 個來源，之後依修正重建兩次：

| 來源 | 訊號 |
|---|---|
| Hacker News | 236 |
| GitHub | 235 |
| Hugging Face | 40 |
| arXiv | 40 |
| iThome | 30 |

處理結果：211 個痛點、194 個群組（13 個有 2 則以上討論）、12 個產品機會、0 個工作失敗。

2026-12-06 以 Docker Compose 部署的容器 Worker 再次即時同步：5 個收集工作全部成功（增量同步新增 23 則、更新 11 則、0 重複），分析工作在容器內首次下載 Embedding 模型（241 MB，存於 `models` volume）並處理 34 則訊號、新增 8 個痛點與 1 個機會，日誌無錯誤或降級。nginx 回應帶有 CSP、X-Frame-Options、X-Content-Type-Options 標頭。第一次同步發現並修正的問題：psycopg 自動 prepare 導致部分唯一索引的 `ON CONFLICT` 推斷失敗、GitHub Issue 模板形成假群組、HN 留言的「>」引文被當成痛點、HN 留言標題取第一句造成無意義標題、供給端證據門檻過低、單人開發評估誤用技術證據的主題。

## 未涵蓋與限制

- Claude、OpenAI、Gemini 沒有可用的 API Key，只驗證請求格式與回應解析（替身與 HTTP mock），沒有真實呼叫。
- 夾具是某一時間點的真實回應；來源 API 格式若變更，需以 `record_fixtures.py` 重新錄製，並以 `-m live` 類型的人工驗證確認。
- E2E 使用離線雜湊向量（速度與決定性）；語意品質以本機多語模型在開發資料庫驗證。
- 僅在 Chromium 測試；未測試 Safari／Firefox。
