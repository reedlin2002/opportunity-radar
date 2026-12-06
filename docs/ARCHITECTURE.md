# 架構

Radar 採 **Modular Monolith**：一個 Python 程式庫提供 API 與 Worker 兩種執行模式，PostgreSQL（含 pgvector）是唯一的狀態儲存。前端是獨立的 React SPA。整套可以在一台筆電上以 Docker Compose 啟動，也能原封不動搬到 Cloud Run + Cloud SQL。

## 系統組成

```mermaid
flowchart TB
    subgraph Sources["外部來源（依條款）"]
        HN["Hacker News API"]
        GH["GitHub Search API"]
        HF["Hugging Face Hub API"]
        AX["arXiv API"]
        RSS["RSS（iThome）"]
        MAN["手動匯入<br/>Markdown / URL / CSV"]
    end

    subgraph Worker["radar worker"]
        SCH["Scheduler<br/>到期排程 → 佇列"]
        Q["Job Queue<br/>SKIP LOCKED"]
        AD["Source Adapters"]
        PL["Intelligence Pipeline"]
        RP["Report Generator"]
    end

    subgraph Store["PostgreSQL 17 + pgvector"]
        DB[("訊號・痛點・機會<br/>證據・歷史・工作")]
    end

    subgraph AI["可替換 AI Provider（選用）"]
        LLM["Claude / OpenAI / Gemini<br/>Ollama / OpenAI 相容"]
        EMB["本機 Embedding<br/>fastembed ONNX"]
    end

    API["radar api<br/>FastAPI /api"]
    WEB["Web SPA<br/>React + Vite"]

    Sources --> AD
    SCH --> Q --> AD --> DB
    Q --> PL --> DB
    Q --> RP --> DB
    PL -.-> LLM
    PL --> EMB
    MAN --> API
    API <--> DB
    WEB <--> API
```

| 模組 | 路徑 | 責任 |
|---|---|---|
| `config` | `backend/radar/config.py` | 環境變數（pydantic-settings）；API Key 只從這裡讀 |
| `models` | `backend/radar/models.py` | SQLAlchemy ORM，見 [DATA_MODEL.md](DATA_MODEL.md) |
| `sources` | `backend/radar/sources/` | Adapter 介面、各來源實作、HTTP 用戶端（Rate Limit、Backoff、robots、SSRF 防護）、來源政策登錄 |
| `pipeline` | `backend/radar/pipeline/` | 去重、分類、實體擷取、嵌入、痛點聚類、機會生成、評分、追蹤提醒 |
| `ai` | `backend/radar/ai/` | LLM 與 Embedding Provider、Prompt、輸出 Schema、Prompt Injection 防護、用量與成本 |
| `jobs` | `backend/radar/jobs/` | 佇列、排程、Worker 迴圈、工作處理器 |
| `reports` | `backend/radar/reports.py` | 每日／每週／每月報告與 Product Brief 匯出 |
| `api` | `backend/radar/api/` | REST 路由；`serializers.py` 含 Agent API 的白名單投影；`agent.py` 是唯讀 Agent API；`trends.py` 是總覽與 Agent 共用的趨勢計算 |
| Skill | `skills/radar-intelligence/` | 給 Copilot／Claude Code／Codex 的 Agent Skill、標準函式庫 CLI 與 MCP Server（Agent API 的用戶端） |
| Web | `frontend/src/` | App Shell、各功能頁、元件、API 用戶端 |

## 技術決策

| 決策 | 選擇 | 理由 | 放棄的方案 |
|---|---|---|---|
| 架構 | Modular Monolith | 單人可維護；模組邊界清楚即可，不需要服務間通訊 | Microservices、Kubernetes |
| 後端 | Python 3.12、FastAPI、Pydantic v2 | 同一套 Pydantic 模型同時驗證 API 與 LLM 輸出；Python 有成熟的 Embedding 與 NLP 生態 | Node.js（Embedding 與資料處理生態較弱） |
| 資料庫 | PostgreSQL 17 + pgvector | 關聯資料、向量搜尋、全文搜尋、工作佇列都在同一處；Cloud SQL 支援 pgvector | SQLite（雲端遷移與並行寫入較弱）、獨立向量資料庫 |
| 工作佇列 | Postgres 資料表 + `FOR UPDATE SKIP LOCKED` | 不需 Redis；工作歷史天然持久化；部分唯一索引防重 | Celery + Redis、APScheduler（多程序防重困難） |
| Embedding | fastembed `paraphrase-multilingual-MiniLM-L12-v2`（384 維，ONNX，CPU） | 中英文都可用、本機執行、不需金鑰；實測同義中英句相似度 0.60、無關句 0.13 | 只用雲端 Embedding（有成本與資料外流） |
| LLM 存取 | 自寫 Provider 介面，以 httpx 直接呼叫 | 不被 SDK 版本綁住；OpenAI 相容端點同時涵蓋 vLLM、LM Studio、llama.cpp | 各家 SDK、LangChain |
| 前端 | React 19、Vite、TypeScript、Tailwind CSS v4、Radix、TanStack Query／Table、ECharts、Lucide | 依需求建議；shadcn 風格元件自寫，只保留實際用到的部分 | Next.js（不需要 SSR） |
| 套件管理 | uv（Python）、pnpm（前端） | 快速、可重現的鎖定檔 | pip、npm |

## Intelligence Pipeline

細節見 [AI_PIPELINE.md](AI_PIPELINE.md)。

```mermaid
flowchart TB
    C["Collection<br/>Adapter.fetch（增量 cursor）"] --> N["Normalization<br/>SignalDraft、URL 正規化、內容雜湊"]
    N --> D["Deduplication<br/>(source, external_id) → 內容雜湊 → 正規化 URL → 語意近重複"]
    D --> CL["Classification<br/>規則引擎；啟用 LLM 時以 Schema 驗證輸出"]
    CL --> E["Entity Extraction<br/>公司、產品、Repo、模型、技術"]
    E --> EM["Embedding<br/>384 維、pgvector"]
    EM --> P["Pain Point Extraction<br/>逐字引述，驗證存在於原文"]
    P --> SC["Semantic Clustering<br/>增量指派 + 每日合併"]
    SC --> EV["Evidence Analysis<br/>需求、競品、可行性、動能"]
    EV --> O["Opportunity Discovery<br/>建立或更新機會、評分快照、歷史"]
    O --> T["Continuous Tracking<br/>Watchlist 比對、彙整提醒"]
```

## 排程與工作佇列

| 工作 | 預設頻率 | 觸發 | 防重鍵 |
|---|---|---|---|
| `collect:<source>` | 每 6 小時（可依來源調整） | 排程、手動同步 | `collect:<source>` |
| `process` | 收集到新資料後；另每 30 分鐘保底 | 自動串接 | `process` |
| `analyze` | 每日 | 排程、手動 | `analyze` |
| `report` | 每日（缺漏的週報與月報會一併補產生） | 排程、手動 | `report:<kind>` |

```mermaid
stateDiagram-v2
    [*] --> queued: enqueue（同防重鍵已存在則回傳既有工作）
    queued --> running: claim（SKIP LOCKED）
    running --> succeeded
    running --> queued: 失敗且未達上限<br/>run_after = 指數退避 + jitter
    running --> queued: 遇到 Rate Limit<br/>run_after = 來源指定的重試時間
    running --> failed: 達到最大嘗試次數
    running --> queued: Heartbeat 逾時（Worker 當機復原）
    queued --> cancelled: 使用者取消
    succeeded --> [*]
    failed --> [*]
```

- **防重**：`jobs.dedupe_key` 在 `status IN ('queued','running')` 上有部分唯一索引；重複的手動同步會拿到既有工作。
- **退避**：`min(60s × 2^(attempt-1), 1h)` 加 ±20% jitter；HTTP 429 或 GitHub `X-RateLimit-Remaining: 0` 以標頭時間為準。
- **故障復原**：Worker 每 15 秒更新 Heartbeat；超過 3 分鐘未更新的 `running` 工作會被重新排入。
- **隔離**：每個來源是獨立工作；某來源失敗只影響自己的健康狀態（`healthy → degraded → failing`）。
- **雲端**：沒有常駐 Worker 時，可由 Cloud Scheduler 呼叫受 Token 保護的 `POST /api/internal/tick`，在請求內完成排程與工作。

## API

所有端點前綴 `/api`，回應為 JSON（匯出端點為 Markdown）。

| 群組 | 端點 |
|---|---|
| 系統 | `GET /health`、`GET /overview`、`GET /search?q=`、`GET /usage` |
| 訊號 | `GET /signals`、`GET /signals/{id}` |
| 痛點 | `GET /pain-points`、`GET /pain-points/{id}` |
| 機會 | `GET /opportunities`、`GET /opportunities/{id}`、`PATCH /opportunities/{id}`、`GET /opportunities/{id}/brief.md`、`POST /opportunities/{id}/notes` |
| 筆記 | `PATCH /notes/{id}`、`DELETE /notes/{id}` |
| 新創／技術 | `GET /startups`、`GET /technologies` |
| 收藏 | `GET /bookmarks`、`POST /bookmarks`、`DELETE /bookmarks` |
| 追蹤 | `GET /watchlist`、`POST /watchlist`、`DELETE /watchlist/{id}`、`GET /alerts`、`POST /alerts/{id}/read`、`POST /alerts/read-all` |
| 報告 | `GET /reports`、`POST /reports/generate`、`GET /reports/{id}`、`GET /reports/{id}.md` |
| 工作區 | `GET /workspace` |
| 來源與工作 | `GET /sources`、`PATCH /sources/{key}`、`POST /sources/{key}/sync`、`POST /sync`、`GET /jobs`、`POST /jobs/{id}/cancel`、`POST /jobs/analyze` |
| 匯入 | `POST /imports/markdown`、`POST /imports/url`、`POST /imports/startups`、`GET /imports` |
| 設定 | `GET /settings`、`PUT /settings` |
| 內部 | `POST /internal/tick`（需 `RADAR_INTERNAL_TOKEN`） |
| 整合 | `GET /integrations`（Agent API 狀態，只回報 Token 是否設定） |
| Agent（唯讀） | `GET /agent/v1/status`、`/meta`、`/signals`、`/signals/{id}`、`/pain-points`、`/pain-points/{id}`、`/opportunities`、`/opportunities/{id}`、`/opportunities/{id}/evidence`、`/opportunities/{id}/history`、`/opportunities/{id}/brief.md`、`/startups`、`/technologies`、`/trends` |

FastAPI 自動文件：`http://localhost:8000/docs`。

### Agent API

`/api/agent/v1` 給 AI Agent（radar-intelligence Skill 的 CLI 與 MCP Server）使用，重用同一份資料與分析，只換成白名單投影：統一的 `{data, page, meta}` 回應、`data_mode`（live／fixture）、來源與分析方法標示、分數與證據可信度分開。每個請求在唯讀交易中執行，需要時以 Bearer Token 保護並限制頻率。`RADAR_AGENT_ONLY=true` 時同一個映像只提供 Agent API。詳見 [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md)。

## 安全邊界

- **Agent API**：只有 GET、資料庫唯讀交易、`statement_timeout`、每用戶端 Rate Limit、可輪替的 Bearer Token；正式環境未設定 Token 時拒絕服務；不回傳研究筆記、工作區狀態、設定、錯誤與原始內容。
- **單一使用者、本機優先**：P0 沒有帳號系統；Compose 只綁定 `127.0.0.1`。公開部署前必須放在 IAP、Cloud Run 驗證或反向代理驗證之後（見 [DEPLOYMENT.md](DEPLOYMENT.md)）。
- **金鑰**：只存在後端環境變數；API 只回報「是否已設定」，不回傳金鑰。
- **不可信內容**：外部文字只作為資料傳給 LLM，LLM 沒有工具可用、輸出必須通過 Schema；前端一律以純文字呈現外部內容（不使用 `dangerouslySetInnerHTML`）。
- **URL 匯入**：只允許 http/https 與標準埠、阻擋私有／回送／鏈路本地位址（每次重新導向都重新檢查）、限制大小與逾時、檢查 robots.txt 與條款封鎖清單。DNS rebinding（檢查與實際連線之間的解析結果變更）尚未完全防範；公開部署時請把 URL 匯入限制給受信任的使用者。
