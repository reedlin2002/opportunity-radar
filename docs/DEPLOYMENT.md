# 部署

Radar 是 Modular Monolith：同一個映像檔以 `radar serve`（API）或 `radar worker`（排程與工作）啟動，加上 PostgreSQL 17 + pgvector 與一個靜態前端。**本文件不會、也不應自動建立任何付費雲端資源**；所有雲端指令都需要你自己確認專案、區域與費用後再執行。

## 本機（Docker Compose）

```sh
cp .env.example .env        # 選填：GITHUB_TOKEN、AI Provider 金鑰
docker compose up -d --build
```

| 服務 | 網址 | 說明 |
|---|---|---|
| web | http://127.0.0.1:8080 | nginx 提供前端並反向代理 `/api`，含 CSP 等安全標頭 |
| api | http://127.0.0.1:8000/api/health | 啟動時自動執行 Migration |
| worker | — | 排程、收集、分析、報告；關閉瀏覽器後仍持續執行 |
| db | 127.0.0.1:5433 | 資料存於 `pgdata` volume |

所有埠只綁定 `127.0.0.1`。Embedding 模型（約 220 MB）第一次使用時下載到 `models` volume。容器內使用主機上的 Ollama 時，設定 `OLLAMA_BASE_URL=http://host.docker.internal:11434`。

常用操作：

| 目的 | 指令 |
|---|---|
| 查看日誌 | `docker compose logs -f api worker` |
| 立即同步全部來源 | 介面右上角「同步全部來源」，或 `docker compose exec worker radar sync` |
| 備份資料庫 | `docker compose exec db pg_dump -U radar radar > radar.sql` |
| 還原資料庫 | `docker compose exec -T db psql -U radar radar < radar.sql` |
| 更新版本 | `git pull && docker compose up -d --build`（Migration 自動執行） |

不要用 `docker compose down -v`，那會刪除資料庫 volume。

## 本機開發（不使用容器跑應用程式）

需要 Python 3.12（uv 會自動安裝）、Node.js 22、pnpm 11、Docker（只跑資料庫）。

```sh
docker compose up -d db
cd backend && uv sync && uv run radar migrate
uv run radar serve --with-worker        # API + 內嵌 Worker，http://127.0.0.1:8000
cd ../frontend && pnpm install && pnpm dev   # http://localhost:5180
```

也可以分開執行 `uv run radar serve` 與 `uv run radar worker`。其他 CLI：`radar sync [source]`、`radar process`、`radar analyze`、`radar report [daily|weekly|monthly]`、`radar tick`、`radar rebuild --yes`。

## 雲端方案

### 方案 A：單台小型 VM（最省錢、最簡單）

一台 2 vCPU／2–4 GB 記憶體的 VM（GCE e2-small／e2-medium、Lightsail、Hetzner 等）直接執行 Docker Compose。Worker 常駐，排程與目前完全相同。

- 前面放 HTTPS 反向代理（Caddy 或 Cloudflare Tunnel），並加上驗證（例如 Cloudflare Access、Google IAP、Basic Auth）。P0 沒有帳號系統，**不要把未加驗證的實例公開到網際網路**。
- 用主機的排程備份 `pg_dump` 到物件儲存。

### 方案 B：GCP Cloud Run + Cloud SQL + Cloud Scheduler

| 元件 | 服務 | 設定重點 |
|---|---|---|
| API | Cloud Run（後端映像，`radar serve`） | `--no-allow-unauthenticated`，前面接 IAP；設定 `DATABASE_URL`、金鑰放 Secret Manager |
| 前端 | Cloud Run（前端映像）或 Cloud Storage + CDN | nginx 的 `proxy_pass` 改指向 API 服務網址 |
| 資料庫 | Cloud SQL for PostgreSQL 17 | 啟用 `vector` 與 `pg_trgm` extension；最小規格即可起步 |
| 排程 | Cloud Scheduler → `POST /api/internal/tick` | 每 10–15 分鐘；Header `Authorization: Bearer $RADAR_INTERNAL_TOKEN`；在請求內完成到期排程與佇列中的工作（每次最多 45 秒） |
| 長時間工作 | Cloud Run Jobs（選用） | 以 `radar tick` 或 `radar sync` 執行較久的同步，避免請求逾時 |

Cloud Run 沒有常駐 Worker，因此用 Cloud Scheduler 打 tick 端點；工作佇列、防重與重試邏輯完全相同。Embedding 模型建議在建置映像時預先下載，或掛載 Cloud Storage FUSE 作為 `RADAR_MODEL_CACHE_DIR`，避免冷啟動重複下載。

範例指令（**會產生費用，請先確認後自行執行**）：

```sh
gcloud run deploy radar-api --source backend --region asia-east1 --no-allow-unauthenticated \
  --set-env-vars RADAR_INTERNAL_TOKEN=... --set-secrets DATABASE_URL=radar-db-url:latest
gcloud scheduler jobs create http radar-tick --schedule "*/15 * * * *" \
  --uri https://<api-url>/api/internal/tick --http-method POST \
  --headers "Authorization=Bearer <token>"
```

### 成本控管

- 資料來源都免費；GitHub 與 Hugging Face 只需選用 Token 以提高額度。
- AI：預設規則模式不產生費用；啟用雲端 LLM 前先在設定頁設定 24 小時成本與呼叫上限。Ollama 等本機模型不計費，但會佔用本機 GPU。
- 雲端最低成本組合通常是方案 A；方案 B 的主要成本是 Cloud SQL 執行個體。

## Agent API（公開唯讀部署）

AI Agent（尤其是 Copilot Cloud Agent 等雲端 Agent）需要從網路連到 Radar。建議用同一個映像另外部署一個只提供 Agent API 的服務，完整 API 繼續放在私有網路或驗證層之後。

| 設定 | 值 |
|---|---|
| 指令 | `radar serve --host 0.0.0.0 --port 8080`（不需要 Worker） |
| `RADAR_AGENT_ONLY` | `true`：只掛載 `/api/agent/v1` 與 `/api/health`，啟動時不寫入資料庫 |
| `RADAR_ENV` | `production`：未設定 Token 時 Agent API 回 503 |
| `RADAR_AGENT_API_TOKENS` | 逗號分隔的長隨機字串；輪替時同時保留新舊兩組，Agent 端更新後再移除舊的 |
| `DATABASE_URL` | 建議使用只有 `SELECT` 權限的資料庫帳號（每個請求本來就在唯讀交易中執行） |
| `RADAR_AGENT_RATE_LIMIT_PER_MINUTE` | 依用量調整；以程序為單位計算，多個實例時各自計算 |

Cloud Run 範例（與方案 B 共用映像與 Cloud SQL）：

```sh
gcloud run deploy radar-agent-api --image <registry>/radar-backend \
  --set-env-vars RADAR_AGENT_ONLY=true,RADAR_ENV=production \
  --set-secrets RADAR_AGENT_API_TOKENS=radar-agent-tokens:latest,DATABASE_URL=radar-db-readonly:latest \
  --command radar --args serve,--host,0.0.0.0,--port,8080 --allow-unauthenticated
```

`--allow-unauthenticated` 只用在這個 Agent 服務：存取由 Bearer Token 控制。Agent 端設定見 [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md#雲端-agent-與公開部署)。

## 安全檢查清單

- [ ] 公開前加上驗證層（IAP、Access 或反向代理驗證）
- [ ] 修改 `POSTGRES_PASSWORD`，資料庫不對外開放
- [ ] API Key 只放在後端環境變數或 Secret Manager
- [ ] 設定 `RADAR_INTERNAL_TOKEN` 才會啟用 tick 端點
- [ ] 若要對外，將 `RADAR_CORS_ORIGINS` 改成實際網域
- [ ] 定期備份並測試還原
