# 資料來源與使用限制

> 驗證日期：2026-12-05。每個來源都以實際 HTTP 請求確認可用性，並查閱條款或 robots.txt。條款可能變動，新增或重新啟用來源前請重新確認並更新本表。

## 原則

1. **官方 API → RSS／Atom → 使用者手動匯入**，依序選擇。沒有合法穩定的取得方式就只提供手動匯入，不寫爬蟲、不使用未公開的內部 API。
2. **條款優先於 robots.txt**。robots.txt 允許不代表條款允許（例如 YC）。
3. **只存必要欄位**：標題、連結、作者代稱、發布時間、互動數與來源提供的摘要；不存新聞全文。每筆保留原始 URL、發布時間、取得時間與內容雜湊。
4. **明確識別**：所有請求帶 `User-Agent: Radar/<version> (+<RADAR_CONTACT_URL>)`，不偽裝瀏覽器。
5. **尊重 AI 使用聲明**：robots.txt 或 Content-Signal 明確拒絕 AI 使用的網站不納入預設來源。
6. **單一來源失敗不影響其他來源**；Rate Limit 由 HTTP 層統一處理（見 [ARCHITECTURE.md](ARCHITECTURE.md#排程與工作佇列)）。

## 自動蒐集來源（已實作）

| Key | 來源 | 取得方式 | 認證 | Rate Limit（官方／本系統自我限制） | 條款與授權重點 | 預設 |
|---|---|---|---|---|---|---|
| `hackernews` | Hacker News | [官方 Firebase API](https://github.com/HackerNews/API)（Ask／Show／Top）＋ [Algolia HN Search API](https://hn.algolia.com/api)（痛點關鍵句、Launch HN） | 無 | 官方文件：目前無限制／本系統每秒 ≤ 4 次 | HN 官方提供給開發者的 API；內容版權屬原作者，只存標題、摘要片段、連結與互動數 | 啟用 |
| `github` | GitHub Issues 與 Repositories | [REST Search API](https://docs.github.com/en/rest/search/search) | 選用 `GITHUB_TOKEN` | 未認證 10 次／分（已由回應標頭驗證），有 Token 30 次／分；本系統依 `X-RateLimit-*` 與 `Retry-After` 退避 | 遵守 GitHub API Terms；只存 Issue／Repo 中繼資料與內文前 2,000 字 | 啟用 |
| `huggingface` | Hugging Face Hub | [Hub API](https://huggingface.co/docs/hub/api) `GET /api/models?sort=trendingScore` | 選用 `HF_TOKEN` | Hub 有 Rate Limit／本系統每次同步 ≤ 3 次請求 | 模型授權以 Model Card 標籤為準並顯示於技術雷達 | 啟用 |
| `arxiv` | arXiv | [arXiv API](https://info.arxiv.org/help/api/)（Atom） | 無 | 官方：每 3 秒最多 1 次、單一連線／本系統遵守 | 中繼資料（含摘要）依 CC0 1.0 可自由使用；不下載 PDF | 啟用 |
| `rss:ithome` | iThome 新聞（台灣） | RSS `https://www.ithome.com.tw/rss` | 無 | 每 6 小時 1 次 | robots.txt 的 Content-Signal 為 `search=yes, ai-input=yes, ai-train=no`；本系統只做 AI 輸入分析、不訓練模型；只存標題、連結、RSS 摘要 | 啟用 |

## 手動匯入（已實作）

| 匯入類型 | 用途 | 保存的出處資訊 |
|---|---|---|
| Markdown | 貼上自行整理的文字，例如手動複製的 YC Requests for Startups、研究筆記、產業報告摘錄。以 `##` 標題切成多筆訊號 | 匯入批次、原始 URL（選填）、備註、匯入時間 |
| URL | 抓取單一網頁的標題與正文摘要。抓取前檢查 robots.txt 與「條款禁止自動擷取」清單，並阻擋私有網段（SSRF 防護） | 原始 URL、HTTP 狀態、取得時間 |
| 新創 CSV／JSON | 手動整理的新創名單（例如自行從 YC Directory 抄錄） | 每列的 `source_url` 與匯入批次 |

## 已評估但未自動蒐集

| 來源 | 結論 | 原因 |
|---|---|---|
| Y Combinator RFS／Startup Directory | **只能手動匯入** | robots.txt 允許 `/rfs`，但 [YC 網站條款](https://www.ycombinator.com/legal) 明文禁止「data mining, robots, scraping or similar data gathering or extraction methods」。沒有官方 API。替代做法：透過 HN 官方 API 的 `Launch HN: X (YC W26)` 貼文合法追蹤 YC 新創發表，並解析 Batch。URL 匯入功能會拒絕 `ycombinator.com` |
| Product Hunt | 未實作，預設停用 | [API v2](https://www.producthunt.com/v2/docs) 需 OAuth Token，且預設不得用於商業用途，需另向 Product Hunt 申請 |
| Reddit | 未實作，預設停用 | Data API 需 OAuth 與核准；免費額度僅限核准的非商業用途，商業用途需另簽協議。GummySearch 即因無法取得商業授權而關閉 |
| Google Trends | 手動參考 | 官方 [Trends API](https://developers.google.com/search/apis/trends) 仍為 alpha，僅限核准測試者；不使用非官方爬取套件 |
| FINDIT 台灣新創資訊平台 | 手動匯入 | 無公開 API；`/robots.txt` 未提供（回傳首頁） |
| Startup Island TAIWAN | 手動匯入 | 驗證當下連線失敗，無公開 API |
| 政府電子採購網 | 手動匯入（P1 再評估開放資料） | 無公開 API；網站有存取防護，不得繞過 |
| 政府資料開放平臺 data.gov.tw | P1 | 資料採政府資料開放授權條款；API v2 端點格式需再確認（測試時回傳 405） |
| 人工智慧科技基金會 aif.tw | 手動匯入 | robots.txt 全部允許，但未找到 RSS（`/feed`、`/rss.xml` 皆 404） |
| TechNews 科技新報、INSIDE | 不納入 | robots.txt 明確封鎖 GPTBot、ClaudeBot 等 AI 代理，視為不同意 AI 使用 |

## 新增來源檢查清單

- [ ] API 是否公開、是否有官方文件
- [ ] 認證方式與金鑰保存位置（只放後端環境變數）
- [ ] Rate Limit 與回應標頭
- [ ] Terms of Service：自動存取、商業使用、資料保存與刪除要求
- [ ] 著作權：可保存的欄位範圍
- [ ] robots.txt 與 AI 使用聲明（Content-Signal、AI 代理封鎖）
- [ ] 實際請求驗證並記錄日期
- [ ] 在 `backend/radar/sources/registry.py` 註冊政策中繼資料，於 Sources 頁顯示
