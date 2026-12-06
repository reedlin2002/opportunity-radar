# Radar 產品規格（PRD）

> 版本 0.1 · 2026-12-05 · 依已安裝 `to-prd` skill 的 PRD 範本撰寫。專案尚無 issue tracker，因此寫入本檔而非發佈 issue。

**Tagline：Discover signals. Build what matters.**　發現市場訊號，打造真正有價值的產品。

## Problem Statement

獨立開發者與技術型創業者想找「值得做」的產品方向，但相關資訊散落在 Hacker News、GitHub Issues、模型與論文發布、新創發表與台灣產業新聞中。現況的問題：

1. **訊號分散且短命**：今天的抱怨串明天就沉下去，沒有人替你記得「這個問題三個月內被提了幾次、由幾個不同的人提出」。
2. **熱門不等於痛**：趨勢工具看搜尋量，點子工具給一句結論，兩者都很少附上可回查的原始證據；AI 生成的「需求」常常只是推測。
3. **可行性與競品要另外查**：知道痛點之後，還要自己找有沒有開源方案、新模型能不能在邊緣裝置跑、有沒有新創已經在做。
4. **平台依賴風險**：以 Reddit 為核心的研究工具 GummySearch 因無法取得 Reddit 商業 API 授權而關閉（2025-11 宣布，2026-12-01 全面停止）。只靠單一平台、或未確認授權就自動擷取，產品本身就不可持續。

## Solution

Radar 是一個會持續運作的市場情報系統：後端排程依各來源的條款蒐集公開資料，經過正規化、去重、分類、嵌入、語意聚類，把反覆出現的使用者痛點整理成 **Pain Point Cluster**，再結合技術（開源專案、模型、論文）與競品（新創發表、既有工具）證據形成 **Opportunity**。

每一個結論都能點回原始來源；評分是可解釋的公式，每個維度都附理由、證據與可信度，證據不足時顯示 Unknown 而不是猜一個分數。使用者可以收藏、追蹤、在工作區推進研究狀態，並把機會匯出成給 AI Coding Agent 使用的 Product Brief。

產品原則：**Do not build another AI wrapper. Build a continuously evolving intelligence system.**

| 不是 | 而是 |
|---|---|
| 聊天機器人、新聞聚合、點子產生器 | 有歷史、有證據、會追蹤的情報系統 |
| LLM 直接打分數 | 公式評分 + 證據 + 可信度分開呈現 |
| 一次性的研究報告 | 新訊號持續更新既有機會並留下歷史 |
| 綁定單一模型供應商 | 無 API Key 也能運作；Claude／OpenAI／Gemini／Ollama 可替換 |

## 競品研究摘要

| 類型 | 代表 | 做得好 | 缺口（Radar 的切入點） |
|---|---|---|---|
| 痛點挖掘／點子驗證 | IdeaHunt、Painstack、PainPoints.fast、BigIdeasDB、IdeaBrowser | 從 Reddit／HN 擷取抱怨並給出評分或 go/kill 判斷 | 多半停在「討論」本身；評分難回溯；建置者自述「有趣的痛點很便宜，被驗證的痛點很稀少」 |
| 趨勢偵測 | Exploding Topics、Glimpse、Treendly、Google Trends | 搜尋量與主題成長 | 看得到熱度，看不到誰在痛、為什麼痛、有沒有人在解 |
| Reddit 研究 | GummySearch（已關閉） | 社群受眾分析 | 平台授權風險：無法取得商業授權即停業 |
| 新創情報 | Crunchbase 類資料庫、FINDIT、Startup Island TAIWAN | 公司與募資資料 | 以投資人視角為主，不連結使用者痛點與技術可行性 |

資料來源：[Indie Hackers 建置者心得](https://www.indiehackers.com/post/i-spent-a-month-building-a-tool-that-reads-reddit-hn-forstartup-ideas-heres-what-real-pain-actually-looks-like-d961673b21)、[GummySearch 關閉公告](https://gummysearch.com/closing-time/)、[Exploding Topics alternatives](https://explodingtopics.com/blog/exploding-topics-alternatives)、[Product Hunt：PainPoints.fast](https://www.producthunt.com/products/painpoints-fast)。上述產品資訊多為廠商自述，僅作定位參考。

**差異化**：證據帳本（每個結論可回查）、持續追蹤與歷史、技術可行性連結（GitHub／Hugging Face／arXiv）、台灣來源、Local-first 與可替換 LLM、合法來源優先。

## 目標使用者

第一階段：獨立開發者與技術型創業者（全球與台灣，預設關注 AI，特別是 Edge AI、On-device AI、AI Agents、Computer Vision、Private AI、Physical AI、開源模型與社會應用）。之後擴展至 PM、AI Engineer、市場研究員與 VC Analyst。

## User Stories

1. 身為獨立開發者，我想在總覽頁看到今天新增的訊號、痛點與機會，以便五分鐘內知道市場有什麼變化。
2. 身為使用者，我想看到每個資料來源最後更新時間與健康狀態，以便判斷資訊是否新鮮。
3. 身為使用者，我想手動觸發同步，以便在研究前拿到最新資料。
4. 身為使用者，我想在同步已在執行時不重複建立工作，以便不浪費 API 額度。
5. 身為使用者，我想用關鍵字搜尋市場訊號，並以類型、來源、地區、日期篩選。
6. 身為使用者，我想以相關性、時間或互動熱度排序訊號。
7. 身為使用者，我想在右側面板看訊號細節，包括原始連結、發布時間、取得時間與分類理由。
8. 身為使用者，我想看到與目前訊號語意相近的其他訊號，以便發現同一個問題的其他說法。
9. 身為使用者，我想收藏訊號、痛點與機會，以便之後回來看。
10. 身為使用者，我想知道一則訊號是 AI 分類還是規則分類，以及可信度。
11. 身為使用者，我想看到被聚類的痛點，包括描述、受影響族群、討論數、獨立來源數、首次與最近出現時間與熱度變化。
12. 身為使用者，我想在痛點頁直接看到原文引述與連結，以便確認不是 AI 編出來的需求。
13. 身為使用者，我想看到某個痛點已有哪些候選解決方案（開源專案、新創、產品）。
14. 身為使用者，我想看到由痛點形成的產品機會清單，依分數、證據量或更新時間排序。
15. 身為使用者，我想在機會詳細頁看到六個評分維度各自的分數、理由、證據、可信度與更新時間。
16. 身為使用者，我想在證據不足時看到 Unknown／Insufficient Evidence，而不是零分或假的高分。
17. 身為使用者，我想調整評分權重，以符合自己的偏好（例如更重視單人可行性）。
18. 身為使用者，我想看到機會的額外評估：是否適合單人、是否需要大量資金或特殊資料、能否用 Edge AI 或開源模型、是否具公益價值。
19. 身為使用者，我想看到機會的歷史：何時建立、何時加入新證據、分數如何變化。
20. 身為使用者，我想把機會加入工作區並在 Discovered → Researching → Validating → Planned → Building → Launched／Rejected 間移動。
21. 身為使用者，我想替機會寫研究筆記與驗證結果。
22. 身為使用者，我想把機會匯出成 Markdown Product Brief，交給 Claude Code、Codex 或 Spec skills 繼續開發。
23. 身為使用者，我想追蹤關鍵字、技術、公司、痛點或機會，並在有新競品、需求增加、新開源方案時收到提醒。
24. 身為使用者，我想要提醒是彙整過的，避免重複與低價值通知。
25. 身為使用者，我想瀏覽新創（含從 Launch HN 偵測到的 YC 新創與手動匯入的資料），依產業、技術、Batch、地區篩選。
26. 身為使用者，我想瀏覽技術雷達：新模型、開源專案、論文，附授權、硬體需求與成熟度，並連到相關機會。
27. 身為使用者，我想產生每日、每週、每月情報報告，並匯出 Markdown，每一段都能回查來源。
28. 身為使用者，我想匯入 Markdown、URL 或 CSV/JSON（例如手動整理的 YC 資料），並保留匯入來源紀錄。
29. 身為使用者，我想在來源頁看到每個來源的授權、Rate Limit、條款重點與是否需要 API Key。
30. 身為使用者，我想選擇 AI Provider（無／Ollama／Claude／OpenAI／Gemini／OpenAI 相容端點）並設定每日成本上限。
31. 身為使用者，我想看到 API 呼叫量與 AI Token／成本統計。
32. 身為使用者，我想用 Cmd/Ctrl+K 搜尋所有內容與快速跳轉頁面。
33. 身為使用者，我想在深色與淺色主題間切換，且在手機與平板上也能閱讀。
34. 身為鍵盤使用者，我想不用滑鼠完成搜尋、篩選、開啟詳細資料與收藏。
35. 身為使用者，我想在離線、載入、空資料、錯誤時看到清楚的狀態與下一步。
36. 身為維護者，我想讓每個資料來源獨立啟用、停用、失敗，不影響其他來源。
37. 身為維護者，我想在關閉瀏覽器後，後端仍依排程每 6 小時蒐集、每日分析並產生報告。

## Implementation Decisions

- **Modular Monolith**：Python FastAPI API 與 Worker 共用同一個程式庫；PostgreSQL + pgvector 是唯一的狀態儲存（工作佇列、排程、向量與全文搜尋都在 Postgres），不引入 Redis 或訊息佇列。
- **深模組（可獨立測試）**：
  - `Source Adapter`：`fetch(cursor) -> FetchResult`、`normalize(raw) -> SignalDraft`。HTTP 層統一處理 Rate Limit、Retry、Backoff、robots 與 SSRF 防護。
  - `Pipeline`：`process_pending(session)` 單一入口，完成去重、分類、實體擷取、嵌入、痛點擷取、聚類、機會更新與追蹤提醒。
  - `Scoring`：純函式 `score(evidence_bundle, weights) -> ScoreCard`，不依賴 LLM。
  - `AI Provider`：`complete_json(prompt, schema) -> validated model`；Embedding Provider 另立介面。
  - `Job Queue`：`enqueue`／`claim`／`complete`／`fail`，以部分唯一索引防重、`FOR UPDATE SKIP LOCKED` 認領工作。
- **AI 使用方式**：預設 `heuristic`（規則 + 本機多語 Embedding），不需要任何金鑰即可完整運作。啟用 LLM 後，LLM 只負責「抽取與敘述」，輸出必須通過 Pydantic schema；痛點敘述必須附原文逐字引述並經程式驗證確實出現在來源中，否則丟棄。
- **評分**：六維度公式化評分，權重可調；總分只以「有證據的維度」加權計算並顯示覆蓋率；Demand Evidence 未知時總分為 Insufficient Evidence。
- **資料真實性**：正式資料庫不含任何種子或示範資料；測試使用錄製的真實 API 回應，只存在測試資料庫。
- **API 合約**：REST JSON，前綴 `/api`；完整端點見 [ARCHITECTURE.md](ARCHITECTURE.md)。
- **前端**：React + Vite + TypeScript + Tailwind CSS v4，shadcn 風格的自寫元件（Radix primitives）、TanStack Query／Table、ECharts（只用於時間序列）、Lucide 圖示。介面預設繁體中文。

## Testing Decisions

- 好的測試只驗證外部行為：透過 API、Pipeline 入口或 Adapter 公開介面，不測私有函式。
- 只在系統邊界 Mock：外部 HTTP（respx 或錄製回應）、LLM Provider。資料庫使用真實 PostgreSQL 測試庫。
- 測試涵蓋：Unit、API Integration、Pipeline、Deduplication、Scheduler、AI Output Schema Validation、Playwright E2E、axe 無障礙檢查、RWD 截圖。詳見 [TEST_PLAN.md](TEST_PLAN.md)。

## Out of Scope（P0）

多使用者帳號與權限、團隊工作區、公開分享、外部 API／MCP、Email／Slack 通知、Product Hunt 與 Reddit 自動蒐集（需授權）、Google Trends 自動蒐集（無公開 API）、政府電子採購網自動擷取、雲端資源的實際建立。

## Further Notes

- 分數只代表研究優先順序，不代表商業成功機率；介面上會明示。
- 新增資料來源前必須在 [DATA_SOURCES.md](DATA_SOURCES.md) 記錄 API、驗證方式、Rate Limit、條款與保存限制。
- 路線圖見 [ROADMAP.md](ROADMAP.md)。
