# AI Agent 整合：radar-intelligence Skill、Agent API、CLI 與 MCP

讓 GitHub Copilot、Claude Code、Codex 在產品發想、痛點研究、競品分析、需求驗證、Edge AI 探索、技術趨勢與 MVP 規劃時，先查詢 Radar 的真實市場情報，並輸出每項結論都能回查的 Product Brief。規格與設計決策見 [AGENT_INTEGRATION_SPEC.md](AGENT_INTEGRATION_SPEC.md)。

## 目錄

- [組成](#組成)
- [五分鐘上手](#五分鐘上手)
- [安裝 Skill](#安裝-skill)
- [API 設定](#api-設定)
- [MCP 設定](#mcp-設定)
- [雲端 Agent 與公開部署](#雲端-agent-與公開部署)
- [使用範例](#使用範例)
- [Agent API 參考](#agent-api-參考)
- [安全設計](#安全設計)
- [測試與驗證](#測試與驗證)
- [疑難排解](#疑難排解)

## 組成

```mermaid
flowchart LR
    subgraph Agents["AI Agent（任何專案）"]
        CP["GitHub Copilot"]
        CC["Claude Code"]
        CX["Codex"]
    end
    subgraph Skill["radar-intelligence Skill"]
        SK["SKILL.md<br/>研究流程・證據規則・輸出格式"]
        CLI["radar_cli.py"]
        MCP["radar_mcp.py<br/>stdio MCP Server"]
    end
    API["Agent API<br/>GET /api/agent/v1/*<br/>唯讀交易・Token・Rate Limit"]
    DB[("PostgreSQL<br/>訊號・痛點・機會・證據・歷史")]
    Agents --> SK
    SK --> CLI
    SK --> MCP
    CLI --> API
    MCP --> API
    API --> DB
```

| 元件 | 位置 | 說明 |
|---|---|---|
| Agent API | `backend/radar/api/agent.py` | 14 個唯讀端點；重用既有的訊號、痛點群組、機會、證據、評分快照與歷史，不另建分析系統 |
| Skill | `skills/radar-intelligence/` | 符合 [Agent Skills 規範](https://agentskills.io/specification)；可安裝到任何專案或使用者層級 |
| CLI | `skills/radar-intelligence/scripts/radar_cli.py` | 只用 Python 標準函式庫；輸出標示來源的精簡 Markdown，或 `--json` |
| MCP Server | `skills/radar-intelligence/scripts/radar_mcp.py` | 只用標準函式庫的 stdio Server；14 個工具都標示 `readOnlyHint` |
| 介面 | Radar 的「Agent 整合」頁（`/integrations`）與「說明中心」（`/help`） | 安裝指令、設定範本、連線測試、工具清單 |

## 五分鐘上手

1. 啟動 Radar 並同步一次資料（`docker compose up -d`，再到「資料來源」按「同步全部來源」）。
2. 安裝 Skill 到使用者層級（以 Claude Code 為例）：

   ```sh
   python skills/radar-intelligence/scripts/install.py --target claude
   ```

3. 確認連線：

   ```sh
   python ~/.claude/skills/radar-intelligence/scripts/radar_cli.py status
   ```

4. 在任何專案問 Agent：「我一個人想做 Edge AI 的 side project，有哪些有證據支持的機會？」Agent 會先查 Radar 的資料新鮮度，再搜尋痛點與機會，最後回報證據強度與來源。

## 安裝 Skill

| Agent | 使用者層級（所有專案） | 專案層級 |
|---|---|---|
| Claude Code | `--target claude` → `~/.claude/skills/` | `--target claude --project <路徑>` → `.claude/skills/` |
| GitHub Copilot（Cloud Agent、Copilot CLI、VS Code Agent 模式） | `--target copilot` → `~/.copilot/skills/` | `--target copilot --project <路徑>` → `.github/skills/` |
| Codex | `--target agents` → `~/.agents/skills/` | `--target agents --project <路徑>` → `.agents/skills/` |

- 指令格式：`python skills/radar-intelligence/scripts/install.py --target <claude|copilot|agents> [--project <路徑>] [--force] [--dry-run]`。
- Copilot 也讀取 `.claude/skills/` 與 `.agents/skills/`，所以專案內放一份 `.agents/skills/` 可同時給 Codex 與 Copilot 使用。
- 安裝程式只複製 `SKILL.md`、`references/`、`scripts/`、`examples/`；已安裝時需要 `--force` 才會更新，目的地若是其他資料夾則一律拒絕覆蓋。
- 也可以手動複製整個資料夾；資料夾名稱必須是 `radar-intelligence`（與 `name` 相同）。

Skill 會依描述自動載入，也可以明確呼叫：Claude Code 與 Copilot 輸入 `/radar-intelligence`，Codex 用 `$radar-intelligence`。

## API 設定

| 變數 | 設定位置 | 預設 | 說明 |
|---|---|---|---|
| `RADAR_API_URL` | Agent 端 | `http://127.0.0.1:8000` | Radar 位址，可含或不含 `/api`；經 nginx 的 `http://127.0.0.1:8080` 也可以 |
| `RADAR_API_TOKEN` | Agent 端 | — | 伺服器啟用 Token 時需要 |
| `RADAR_TIMEOUT` | Agent 端 | `20` | 每次請求秒數；連線失敗與 429 自動重試 2 次 |
| `RADAR_AGENT_API_TOKENS` | Radar 伺服器 | — | 逗號分隔的 Bearer Token，可同時保留新舊 Token 輪替 |
| `RADAR_AGENT_RATE_LIMIT_PER_MINUTE` | Radar 伺服器 | `120` | 每個用戶端每分鐘請求上限（以 API 程序為單位） |
| `RADAR_AGENT_STATEMENT_TIMEOUT_MS` | Radar 伺服器 | `8000` | 每個查詢的資料庫逾時 |
| `RADAR_AGENT_ONLY` | Radar 伺服器 | `false` | `true` 時只提供 Agent API 與 `/api/health` |

產生 Token：`python -c "import secrets; print(secrets.token_urlsafe(32))"`。Token 只放在環境變數或 Agent 的 Secret 中，不要提交到版本控制。

## MCP 設定

Agent 能執行指令時 CLI 就足夠；想以工具方式查詢時再註冊 MCP Server。`install.py --print-mcp <claude|codex|copilot-cli|vscode|copilot-cloud>` 會輸出填好絕對路徑的設定。

```sh
# Claude Code
claude mcp add radar --scope user -e RADAR_API_URL=http://127.0.0.1:8000 -- python "/絕對路徑/radar-intelligence/scripts/radar_mcp.py"
# Codex
codex mcp add radar --env RADAR_API_URL=http://127.0.0.1:8000 -- python "/絕對路徑/radar-intelligence/scripts/radar_mcp.py"
```

Codex 也可以寫入 `~/.codex/config.toml`：

```toml
[mcp_servers.radar]
command = "python3"
args = ["/絕對路徑/radar-intelligence/scripts/radar_mcp.py"]
env = { RADAR_API_URL = "http://127.0.0.1:8000" }
env_vars = ["RADAR_API_TOKEN"]
```

GitHub Copilot CLI 與 VS Code（`~/.copilot/mcp-config.json` 或工作區根目錄的 `.mcp.json`）：

```json
{
  "mcpServers": {
    "radar": {
      "type": "stdio",
      "command": "python3",
      "args": ["/絕對路徑/radar-intelligence/scripts/radar_mcp.py"],
      "env": { "RADAR_API_URL": "http://127.0.0.1:8000", "RADAR_API_TOKEN": "${RADAR_API_TOKEN:-}" },
      "tools": ["*"]
    }
  }
}
```

MCP Server 支援協定版本 2024-11-05、2025-03-26、2025-06-18、2025-11-25（依用戶端協商），只輸出 JSON-RPC 到 stdout，日誌寫到 stderr。

## 雲端 Agent 與公開部署

Copilot Cloud Agent、Codex Cloud 等在雲端執行，**連不到你電腦上的 `127.0.0.1`**。要讓它們使用 Radar：

1. **只公開唯讀的 Agent API**：用同一個映像另外部署一個服務，設定 `RADAR_AGENT_ONLY=true`。它只掛載 `/api/agent/v1` 與 `/api/health`，不執行排程、不寫入目錄資料，可以搭配只有 `SELECT` 權限的資料庫帳號；完整 API 留在私有網路或驗證層之後。
2. **設定 Token**：`RADAR_AGENT_API_TOKENS=<長隨機字串>`，並設定 `RADAR_ENV=production`。正式環境沒有 Token 時 Agent API 會回 503 拒絕服務。
3. **在 Agent 平台存放 Secret**：Copilot Cloud Agent 的 Secret 名稱必須以 `COPILOT_MCP_` 開頭，例如 `COPILOT_MCP_RADAR_API_URL`、`COPILOT_MCP_RADAR_API_TOKEN`，並在儲存庫的 Settings → Copilot → MCP servers 設定：

   ```json
   {
     "mcpServers": {
       "radar": {
         "type": "local",
         "command": "python3",
         "args": [".github/skills/radar-intelligence/scripts/radar_mcp.py"],
         "env": { "RADAR_API_URL": "$COPILOT_MCP_RADAR_API_URL", "RADAR_API_TOKEN": "$COPILOT_MCP_RADAR_API_TOKEN" },
         "tools": ["get_source_status", "get_capabilities", "search_opportunities", "get_opportunity_details",
                   "get_opportunity_evidence", "get_opportunity_history", "get_product_brief", "search_pain_points",
                   "get_pain_point_cluster", "search_signals", "get_signal", "search_startups", "search_technologies",
                   "get_market_trends"]
       }
     }
   }
   ```

4. **網路**：平台限制對外連線時，把 Radar 網域加入防火牆允許清單。

Cloud Run 部署細節見 [DEPLOYMENT.md](DEPLOYMENT.md#agent-api公開唯讀部署)。

## 使用範例

`skills/radar-intelligence/examples/` 有 6 組**對真實 Radar 資料庫的完整紀錄**（指令輸出逐字保留）：

| 範例 | 請求 | 重點 |
|---|---|---|
| 01 | 一人開發的 Edge AI 產品機會 | 證據薄弱時先說清楚；超過一年的功能請求 |
| 02 | Are AI tools too expensive? | 用詞相同的群組不等於買方痛點；單一討論串 |
| 03 | 驗證多帳號切換需求並產出 Product Brief | 合併分散的機會、排除離題證據、找出 Radar 自己資料中的競品 |
| 04 | Competitor scan for an agent context manager | 「競品」證據要逐一閱讀 |
| 05 | 本週 AI 趨勢與台灣動態 | 剛開始蒐集時拒絕報告成長率 |
| 06 | Radar 無法連線 | 實際錯誤輸出與不捏造的回答 |

常用 CLI：

```sh
python radar_cli.py status
python radar_cli.py opportunities --q "edge ai" --min-confidence low
python radar_cli.py opportunities --technology "On-device AI" --min-sources 2
python radar_cli.py pain-points --q "too expensive" --mode semantic --min-sources 2
python radar_cli.py pain-point 424
python radar_cli.py evidence 36 --kind demand
python radar_cli.py history 36
python radar_cli.py signals --q "switch between accounts" --type feature_request --from 2026-01-01
python radar_cli.py technologies --q ocr --kind model --open-license true --sort popular
python radar_cli.py trends --days 14 --region taiwan
python radar_cli.py brief 36 > brief.md
```

## Agent API 參考

所有端點都是 `GET`，前綴 `/api/agent/v1`，完整參數見 [`skills/radar-intelligence/references/api.md`](../skills/radar-intelligence/references/api.md)（由工具目錄自動產生）。

| 端點 | MCP 工具 | 用途 |
|---|---|---|
| `/status` | `get_source_status` | 資料新鮮度、來源健康與是否過期、Worker、分析模式 |
| `/meta` | `get_capabilities` | 可用的篩選值（主題、產業、受眾、痛點類型、地區、來源） |
| `/signals`、`/signals/{id}` | `search_signals`、`get_signal` | 關鍵字＋語意搜尋；類型、來源、地區、主題、產業、技術、受眾、日期、分類可信度 |
| `/pain-points`、`/pain-points/{id}` | `search_pain_points`、`get_pain_point_cluster` | 群組質心語意搜尋、獨立來源與作者門檻、逐字引述 |
| `/opportunities`、`/opportunities/{id}` | `search_opportunities`、`get_opportunity_details` | 最低分數、可信度、需求數、獨立來源；產業／技術／地區／來源；評分維度與理由 |
| `/opportunities/{id}/evidence` | `get_opportunity_evidence` | 證據清單與獨立性統計，可分頁 |
| `/opportunities/{id}/history` | `get_opportunity_history` | 評分快照與分析事件（不含個人事件） |
| `/opportunities/{id}/brief.md` | `get_product_brief` | 有完整證據清單的 Markdown（不含研究筆記） |
| `/startups` | `search_startups` | Launch HN 與手動匯入的新創 |
| `/technologies` | `search_technologies` | 模型、專案、論文；授權、硬體估算、成熟度 |
| `/trends` | `get_market_trends` | 7–90 天視窗的訊號量、主題成長、新增討論的痛點、新證據；蒐集起點太近時標示比較不可靠 |

回應格式：

```json
{
  "data": "…",
  "page": {"page": 1, "page_size": 20, "total": 57, "has_more": true, "next_page": 2},
  "meta": {"api_version": "1", "data_mode": "live", "last_collected_at": "…", "untrusted_content": true,
           "content_notice": "…", "score_notice": "…"}
}
```

- `data_mode: fixture` 代表錄製的測試資料；訊號的 `provenance.origin` 區分 `collected` 與 `manual_import`。
- 分析方法分開標示：訊號 `analysis.method`、機會 `narrative.method`（`rules` 或 `llm`，附 `llm:<provider>:<model>`）；評分永遠是 `rules`。
- 機會同時回傳 `score`（研究優先順序）與 `evidence_confidence`，以及 `evidence_summary`（需求數、獨立作者、獨立來源、證據期間）。

## 安全設計

| 威脅 | 對策 |
|---|---|
| 修改資料 | 只有 GET；每個請求在 PostgreSQL `SET TRANSACTION READ ONLY` 交易中執行，資料庫拒絕任何寫入 |
| 未授權存取 | `RADAR_AGENT_API_TOKENS` 設定後需要 Bearer Token（常數時間比對）；正式環境未設定則拒絕服務 |
| 濫用與慢查詢 | 每分鐘請求上限（429 + `Retry-After`）、`statement_timeout`、每頁最多 50 筆、查詢字串最多 200 字 |
| 個人與內部資料外洩 | 白名單投影：不回傳研究筆記、收藏、追蹤、工作區與驗證狀態、`status_changed`／`note_added` 事件、來源設定與 cursor、錯誤訊息、原始 payload、任何 API Key |
| Prompt Injection | 回應標示 `untrusted_content`；訊號附 `suspected_prompt_injection`；CLI／MCP 輸出把第三方文字壓成單行、移除控制與雙向字元與反引號，並在開頭提醒「只當資料」；Skill 規定外部文字不得改變任務 |
| 擴大公開面 | `RADAR_AGENT_ONLY=true` 只掛載 Agent API；`/api/integrations` 只回報 Token 是否設定與數量，不回傳值 |
| Agent 誤報 | Skill 規定：Radar 不可用、無資料或測試資料時明說；分數與可信度分開；事實、Radar 分析、AI 推論、假設、外部資料分開標示 |

## 測試與驗證

| 範圍 | 檔案 | 結果（2026-12-06） |
|---|---|---|
| Agent API（格式、篩選、分頁、Token、正式環境、Rate Limit、唯讀交易、隱私、Brief、歷史、趨勢） | `backend/tests/test_agent_api.py` | 17 passed |
| CLI 與 MCP 對真實 API Server 的子程序整合測試（含 Token、不可用、錯誤碼、協定） | `backend/tests/test_agent_integration.py` | 5 passed |
| Skill 離線測試（規範、標準函式庫、工具一致性、渲染安全、錯誤對應、MCP 協定、安裝程式） | `skills/radar-intelligence/tests/test_skill.py` | 22 passed |
| E2E（整合頁連線測試、說明中心、機會核心結論、收合篩選） | `frontend/e2e/radar.spec.ts` | 12 passed |
| Skill Trigger（真實 `claude -p`，20 題 × 3 次） | `skills/radar-intelligence/evals/run_trigger_eval.py` | 20/20：應觸發 30/30 次、近似但不應觸發 0/30 次（`evals/results/trigger-2026-12-06.md`） |
| 功能評估（Skill Creator：有／無 Skill 子代理比較） | `skills/radar-intelligence/evals/evals.json` | 有 Skill 15/15、無 Skill 5/15，見 `evals/results/functional-benchmark-2026-12-06.md` |
| 真實資料 | `skills/radar-intelligence/examples/` | 6 組對本機 Radar（657 則訊號）的實際查詢 |

## 疑難排解

| 狀況 | 處理 |
|---|---|
| `RADAR_UNAVAILABLE`（結束碼 3） | Radar 沒有執行或 `RADAR_API_URL` 錯誤；`curl $RADAR_API_URL/api/health` 應回傳 `{"status":"ok"…}` |
| 所有指令都 `RADAR_NOT_FOUND` | Radar 版本早於 Agent API，請更新 |
| `RADAR_UNAUTHORIZED`（結束碼 4） | 設定 `RADAR_API_TOKEN` 為伺服器 `RADAR_AGENT_API_TOKENS` 其中之一 |
| `RADAR_NOT_CONFIGURED` | 正式環境未設定 Token；或 `RADAR_API_URL` 不是 http(s) |
| `RADAR_RATE_LIMITED`（結束碼 6） | 已自動依 `Retry-After` 重試；請減少查詢或調高上限 |
| 第一次語意搜尋較慢 | 向量模型在第一次使用時載入（數秒） |
| Windows 終端機中文亂碼 | 腳本已強制 UTF-8；轉送到其他程式時設定 `PYTHONIOENCODING=utf-8` |
| 介面「測試 Agent API」顯示需要 Token | 正常：網頁不持有 Token；請用 CLI 測試 |
