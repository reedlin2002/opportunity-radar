# radar-intelligence Skill

讓 GitHub Copilot、Claude Code、Codex 在產品發想、市場研究、需求驗證、競品分析與 MVP 規劃時，先查詢 Radar 的真實市場情報，並以可追溯的證據產出 Product Brief。

- 符合 [Agent Skills 規範](https://agentskills.io/specification)：`SKILL.md`（frontmatter：`name`、`description`、`compatibility`、`metadata`）＋ `references/`、`scripts/`、`examples/`。
- 腳本只用 Python 標準函式庫（3.9+），安裝到任何專案都不需要額外套件。
- 對 Radar 只有唯讀存取；查不到或連不上時明確回報，不捏造結果。

## 安裝

在 Radar 儲存庫根目錄執行：

| Agent | 使用者層級（所有專案） | 專案層級 |
|---|---|---|
| Claude Code | `python skills/radar-intelligence/scripts/install.py --target claude` | `... --target claude --project <專案路徑>` |
| GitHub Copilot（Cloud Agent、CLI、VS Code Agent 模式） | `... --target copilot` | `... --target copilot --project <專案路徑>`（寫入 `.github/skills/`） |
| Codex | `... --target agents` | `... --target agents --project <專案路徑>`（寫入 `.agents/skills/`，Copilot 也會讀取） |

更新已安裝版本加上 `--force`；`--dry-run` 只顯示目的地。也可以直接複製整個 `radar-intelligence` 資料夾（資料夾名稱必須保持不變）。

## 設定

| 環境變數 | 預設 | 說明 |
|---|---|---|
| `RADAR_API_URL` | `http://127.0.0.1:8000` | Radar 位址（可含或不含 `/api`） |
| `RADAR_API_TOKEN` | — | 伺服器設定 `RADAR_AGENT_API_TOKENS` 時需要 |
| `RADAR_TIMEOUT` | `20` | 每次請求秒數 |

確認連線：

```bash
python skills/radar-intelligence/scripts/radar_cli.py status
```

## MCP Server（選用）

`python scripts/install.py --print-mcp claude|codex|copilot-cli|vscode|copilot-cloud` 會輸出填好絕對路徑的設定。範例：

```bash
claude mcp add radar --scope user -e RADAR_API_URL=http://127.0.0.1:8000 -- python "/abs/path/radar-intelligence/scripts/radar_mcp.py"
codex mcp add radar --env RADAR_API_URL=http://127.0.0.1:8000 -- python "/abs/path/radar-intelligence/scripts/radar_mcp.py"
```

14 個工具全部唯讀並標示 `readOnlyHint: true`。Cloud Agent 連不到你電腦上的 `127.0.0.1`，需要把 Radar（建議用 `RADAR_AGENT_ONLY=true` 的唯讀部署）放在可連線的網址並設定 Token，詳見 `references/setup.md`。

## 使用

不需要特別呼叫：在對話中提出產品機會、痛點、競品、需求驗證、Edge AI、技術趨勢或 MVP 規劃的需求，Agent 會依 `description` 自動載入。也可以明確指定，例如 Claude Code 的 `/radar-intelligence`、Copilot 的 `/radar-intelligence`、Codex 的 `$radar-intelligence`。

真實使用範例見 [`examples/`](examples/)。

## 測試

```bash
python -m unittest discover -s skills/radar-intelligence/tests -v   # 結構、規範、腳本（離線）
python skills/radar-intelligence/evals/run_trigger_eval.py            # 實際以 claude -p 測試觸發（需要 Claude Code CLI）
```

與 Radar 後端的整合測試在 `backend/tests/test_agent_integration.py`。

## 檔案

```text
radar-intelligence/
├── SKILL.md                     Agent 讀取的主要指示
├── references/                  證據判讀、研究流程、Brief 範本、API、安裝
├── scripts/
│   ├── radar_client.py          共用用戶端與工具目錄（CLI 與 MCP 共用）
│   ├── radar_cli.py             命令列查詢
│   ├── radar_mcp.py             stdio MCP Server
│   └── install.py               安裝與 MCP 設定
├── examples/                    6 組對真實 Radar 的使用紀錄
├── evals/                       Skill Creator 評估與觸發測試
└── tests/                       離線單元測試
```
