<p align="center">
  <img src="frontend/public/app-icon.svg" width="72" height="72" alt="Radar">
</p>

<h1 align="center">Radar</h1>

> **Discover signals. Build what matters.**　發現市場訊號，打造真正有價值的產品。
>
> Radar 是一個會持續運作的市場情報系統：依各來源的條款蒐集公開討論、Issue、新創發表、模型與論文，把反覆出現的使用者痛點整理成**有原文證據、可解釋評分、會隨新訊號更新**的產品機會，並匯出給 AI Coding Agent 使用的 Product Brief。不是聊天機器人、新聞聚合或點子產生器。

## 目錄

- [核心價值](#核心價值)
- [功能](#功能)
- [畫面](#畫面)
- [系統架構](#系統架構)
- [Intelligence Pipeline](#intelligence-pipeline)
- [資料來源](#資料來源)
- [技術與模型](#技術與模型)
- [快速開始](#快速開始)
- [API](#api)
- [測試與驗證](#測試與驗證)
- [限制](#限制)
- [Roadmap](#roadmap)
- [專案結構](#專案結構)
- [文件](#文件)

## 核心價值

| 原則 | 做法 |
|---|---|
| 每個結論都能回查 | 機會 → 證據 → 訊號 → 原始紀錄（外部 ID、URL、內容雜湊、取得時間）；痛點一定附**逐字引述** |
| 分數可以解釋 | 六個維度的公式評分，每維附理由、證據與可信度；證據不足顯示「證據不足」，不給 0 分也不猜高分 |
| 持續演進 | 排程每 6 小時蒐集；新訊號自動加入既有機會並留下評分快照與事件歷史 |
| 合法來源優先 | 只用官方 API、RSS 與手動匯入；YC 條款禁止擷取就不擷取 |
| 不綁定模型 | 沒有任何 API Key 也能完整運作；Claude、OpenAI、Gemini、Ollama、OpenAI 相容端點可替換 |

## 功能

| 頁面 | 能做什麼 |
|---|---|
| 總覽 | 今日／7 天新訊號、新痛點、值得研究的機會、快速成長的技術主題、追蹤變化、台灣市場、來源健康與 30 天訊號量 |
| 市場訊號 | 關鍵字＋語意搜尋；類型、來源、地區、日期、主題篩選；Table／List／Split View；已存檢視；J／K 鍵瀏覽；相似訊號與來源追溯 |
| 痛點 | 語意聚類的問題群組：討論數、獨立作者與來源、首次／最近出現、12 週趨勢、原文引述、候選現有方案 |
| 產品機會 | 六維度評分與可信度、證據時間軸、競品與開源資源、額外評估（單人可行、Edge AI、開源模型、公益價值…）、歷史與研究筆記 |
| 新創 | Launch HN 偵測（含 YC Batch）與手動匯入的新創名單 |
| 技術雷達 | Hugging Face 模型、GitHub 專案、arXiv 論文；授權、硬體需求估算、成熟度、連結到相關機會 |
| 追蹤 | 關鍵字、技術、痛點、機會；彙整且不重複的提醒 |
| 報告 | 每日／每週／每月情報，每一項都附來源，可匯出 Markdown |
| 工作區 | Discovered → Researching → Validating → Planned → Building → Launched／Rejected；匯出 Product Brief |
| 資料來源 | 啟用／停用、同步頻率、立即同步、條款與限制、工作紀錄、API 用量、Markdown／URL／CSV 匯入 |
| 設定 | AI Provider 與模型、24 小時成本與呼叫上限、評分權重、聚類門檻、排程 |
| Agent 整合 | Copilot、Claude Code、Codex 的 Skill 安裝、API 與 MCP 設定範本、連線測試、工具清單 |
| 說明中心 | 繁體中文的名詞、評分與可信度、證據判讀、資料來源、隱私與常見問題 |

全站支援 Cmd/Ctrl+K 指令面板、深淺主題、鍵盤操作與 390px 以上的 Responsive 版面。

## 畫面

以下都是本機實際瀏覽器截圖，資料來自真實同步（2026-12-05）。

| 總覽（深色） | 產品機會評分（淺色） |
|---|---|
| ![總覽](docs/screenshots/overview-dark.png) | ![評分](docs/screenshots/opportunity-score-light.png) |
| **市場訊號 Split View** | **產品機會詳細** |
| ![訊號](docs/screenshots/signals-split-dark.png) | ![機會](docs/screenshots/opportunity-detail-dark.png) |

更多畫面（含行動版）在 [`docs/screenshots/`](docs/screenshots/)。

## AI Agent 整合

`skills/radar-intelligence/` 是一個符合 [Agent Skills 規範](https://agentskills.io/specification) 的 Skill：在 GitHub Copilot、Claude Code 或 Codex 裡提出產品機會、痛點、競品、需求驗證、Edge AI、技術趨勢或 MVP 規劃的需求時，Agent 會先查 Radar 的真實資料，依證據強度判讀，並輸出每項主張都有來源的 Product Brief。

```sh
python skills/radar-intelligence/scripts/install.py --target claude    # 或 copilot、agents（Codex）
python ~/.claude/skills/radar-intelligence/scripts/radar_cli.py status
```

- 唯讀的 Agent API `/api/agent/v1`、只用標準函式庫的 CLI 與 stdio MCP Server（14 個工具）。
- 實測：Skill 觸發 20/20（真實 `claude -p`，應觸發 30/30 次、近似需求 0/30 次）；功能評估有 Skill 15/15、無 Skill 5/15。
- 安裝、MCP、雲端部署與真實範例見 [AGENT_INTEGRATION.md](docs/AGENT_INTEGRATION.md)。

## 系統架構

```mermaid
flowchart TB
    subgraph Sources["公開來源（依條款）"]
        S1["Hacker News・GitHub<br/>Hugging Face・arXiv・iThome"]
        S2["手動匯入<br/>Markdown・URL・CSV"]
    end
    subgraph Worker["radar worker"]
        W1["Scheduler"] --> W2["Job Queue<br/>Postgres SKIP LOCKED"]
        W2 --> W3["Source Adapters"]
        W2 --> W4["Intelligence Pipeline"]
        W2 --> W5["Reports"]
    end
    DB[("PostgreSQL 17<br/>+ pgvector")]
    API["radar api<br/>FastAPI"]
    WEB["Web<br/>React + Vite"]
    AI["AI Provider（選用）<br/>Claude・OpenAI・Gemini・Ollama"]
    S1 --> W3 --> DB
    S2 --> API
    W4 --> DB
    W4 -.-> AI
    API <--> DB
    WEB <--> API
```

Modular Monolith：一個 Python 程式庫提供 API 與 Worker，PostgreSQL 同時承擔關聯資料、向量搜尋、全文搜尋與工作佇列，不需要 Redis 或訊息佇列。細節與決策理由見 [ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## Intelligence Pipeline

```mermaid
flowchart TB
    A["Collection"] --> B["Normalization"] --> C["Deduplication"]
    C --> D["Classification<br/>規則（永遠）＋ LLM（選用）"]
    D --> E["Entity Extraction"] --> F["Embedding<br/>本機多語模型"]
    F --> G["Pain Point<br/>逐字引述"] --> H["Semantic Clustering"]
    H --> I["Evidence Analysis<br/>需求・競品・可行性"] --> J["Opportunity Discovery<br/>評分快照・歷史"]
    J --> K["Continuous Tracking<br/>提醒・報告"]
```

| 評分維度 | 權重 | 證據不足時 |
|---|---|---|
| Demand Evidence | 25% | 少於 2 則討論 |
| Problem Severity | 20% | 少於 2 則討論 |
| Market Momentum | 15% | 觀察期 < 14 天或 < 3 則 |
| Competitive Gap | 15% | 可比對產品 < 20 筆 |
| Technical Feasibility | 15% | 找不到相關資源 |
| Solo Developer Fit | 10% | 規則無法判斷 |

LLM 只負責擷取與敘述：外部內容以 JSON 資料傳入、輸出經 Schema 驗證、引述必須在原文中找得到、引用 ID 必須屬於輸入。詳見 [AI_PIPELINE.md](docs/AI_PIPELINE.md)。

## 資料來源

| 來源 | 方式 | 狀態 |
|---|---|---|
| Hacker News | 官方 Firebase API＋Algolia 搜尋 | 自動 |
| GitHub Issues／Repositories | Search API（可選 `GITHUB_TOKEN`） | 自動 |
| Hugging Face | Hub API 熱門模型 | 自動 |
| arXiv | 官方 API（每 3 秒 1 次） | 自動 |
| iThome（台灣） | RSS（Content-Signal 允許 AI 輸入） | 自動 |
| Y Combinator RFS／Directory | 條款禁止擷取 → 手動匯入；YC 新創改由 Launch HN 取得 | 手動 |
| Product Hunt、Reddit、Google Trends、FINDIT、政府採購網… | 需授權或無 API | 手動或未提供 |

每個來源的驗證日期、Rate Limit、條款與保存範圍見 [DATA_SOURCES.md](docs/DATA_SOURCES.md)。

## 技術與模型

| 層 | 技術 |
|---|---|
| 後端 | Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic、httpx、feedparser |
| 資料 | PostgreSQL 17、pgvector（HNSW）、pg_trgm、全文搜尋 |
| 前端 | React 19、Vite 7、TypeScript、Tailwind CSS v4、Radix、TanStack Query／Table、ECharts、Lucide、cmdk |
| 測試 | pytest、respx、Vitest、Playwright、axe-core |
| 部署 | Docker Compose、nginx（CSP）、GitHub Actions |

| 模型 | 用途 | 執行位置 |
|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2`（fastembed／ONNX，384 維） | 嵌入、語意搜尋、聚類、去重 | 本機 CPU |
| Claude（預設 `claude-opus-5-5`）／OpenAI／Gemini | 選用的擷取與敘述 | 雲端，需 API Key |
| Ollama（已驗證 `qwen3:4b`） | 選用的擷取與敘述 | 本機 GPU |

## 快速開始

需要 Docker Desktop。

```sh
cp .env.example .env          # 全部選填
docker compose up -d --build
```

開啟 http://127.0.0.1:8080 → 資料來源 → **同步全部來源**。之後 Worker 會每 6 小時自動蒐集、每日分析並產生報告，關閉瀏覽器也會持續執行。

本機開發、CLI 與雲端部署（VM 或 Cloud Run + Cloud SQL + Cloud Scheduler）見 [DEPLOYMENT.md](docs/DEPLOYMENT.md)。

## API

FastAPI 自動文件：http://127.0.0.1:8000/docs

| 群組 | 代表端點 |
|---|---|
| 系統 | `GET /api/health`、`GET /api/overview`、`GET /api/search`、`GET /api/integrations` |
| Agent（唯讀） | `GET /api/agent/v1/status`、`/opportunities`、`/pain-points`、`/signals`、`/trends`…（[完整清單](docs/AGENT_INTEGRATION.md#agent-api-參考)） |
| 訊號 | `GET /api/signals`、`GET /api/signals/{id}` |
| 痛點與機會 | `GET /api/pain-points`、`GET /api/opportunities/{id}`、`PATCH /api/opportunities/{id}`、`GET /api/opportunities/{id}/brief.md` |
| 追蹤與報告 | `POST /api/watchlist`、`GET /api/alerts`、`POST /api/reports/generate` |
| 來源與工作 | `POST /api/sync`、`POST /api/sources/{key}/sync`、`GET /api/jobs` |
| 匯入與設定 | `POST /api/imports/markdown`、`POST /api/imports/url`、`PUT /api/settings` |

完整清單見 [ARCHITECTURE.md](docs/ARCHITECTURE.md#api)。

## 測試與驗證

| 套件 | 結果 |
|---|---|
| 後端 pytest（Unit、API、Pipeline、去重、排程、Schema） | 60 passed |
| 前端 Vitest | 5 passed |
| Playwright E2E（同步、去重、搜尋篩選、追溯、收藏追蹤、匯出、主題、行動版） | 10 passed |
| axe WCAG 2.2 AA（11 頁 × 深淺主題） | 0 serious／critical |
| 真實資料同步 | 5 個來源、583 則訊號、0 個失敗工作 |

測試使用真實 PostgreSQL 與錄製的真實 API 回應，不連網。對照表見 [TEST_PLAN.md](docs/TEST_PLAN.md)。

## 限制

- **規則模式的品質上限**：沒有 LLM 時以詞庫判斷痛點，HN 留言中的一般意見可能被當成痛點，機會名稱取自原文句子。啟用 LLM 後由 AI 改寫並附引用。
- **雲端 LLM 尚未實測**：Claude、OpenAI、Gemini 只有模擬測試；本機 Ollama 已實際驗證，但 4B 模型在 GTX 1650 Ti 上約 16 秒／則，且偶爾不遵守語言或漏欄位（會被 Schema 擋下並退回規則）。
- **競品比對範圍**只限已蒐集的來源；找不到不代表沒有競品。
- **台灣來源**目前只有 iThome RSS 與手動匯入。
- **沒有帳號系統**：只適合本機或放在驗證層之後。

## Roadmap

| 階段 | 內容 |
|---|---|
| P0 | 已完成：見上方功能表 |
| P1 | 更多台灣來源（政府開放資料、採購開放資料）、專門的競品搜尋、Email／Webhook 通知、報告的 LLM 摘要 |
| Agent | 已完成：唯讀 Agent API、radar-intelligence Skill、CLI 與 MCP Server |
| P2 | 多使用者、Custom Research Agents、Team Workspace、公開分享、遠端 MCP 傳輸 |

完整狀態與已知限制見 [ROADMAP.md](docs/ROADMAP.md)。

## 專案結構

```text
.
├── backend/                 FastAPI + Worker（Python）
│   ├── radar/
│   │   ├── api/             REST 路由
│   │   ├── ai/              Provider、Embedding、Schema、注入防護
│   │   ├── jobs/            佇列、排程、Worker
│   │   ├── pipeline/        去重、分類、聚類、機會、評分、追蹤
│   │   └── sources/         Adapter、HTTP、來源政策、匯入
│   ├── migrations/          Alembic
│   ├── scripts/             夾具錄製、E2E 後端
│   └── tests/               pytest 與錄製的 API 回應
├── frontend/                React + Vite
│   ├── src/features/        各頁面
│   ├── src/components/      App Shell、指令面板、共用元件
│   └── e2e/                 Playwright
├── docs/                    規格、架構、設計、資料、測試、部署、截圖、品牌
├── skills/radar-intelligence/  Agent Skill：SKILL.md、references、CLI、MCP Server、範例、評估
├── infra/db/                資料庫初始化
└── docker-compose.yml
```

## 文件

[產品規格](docs/PRODUCT_SPEC.md) ・ [Agent 整合](docs/AGENT_INTEGRATION.md) ・ [架構](docs/ARCHITECTURE.md) ・ [設計系統](docs/DESIGN.md) ・ [資料來源](docs/DATA_SOURCES.md) ・ [資料模型](docs/DATA_MODEL.md) ・ [AI Pipeline](docs/AI_PIPELINE.md) ・ [測試](docs/TEST_PLAN.md) ・ [部署](docs/DEPLOYMENT.md) ・ [Roadmap](docs/ROADMAP.md) ・ [Agent 指南](AGENTS.md)
