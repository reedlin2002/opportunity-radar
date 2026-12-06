# 資料模型

定義於 `backend/radar/models.py`，以 Alembic 管理（`backend/migrations`）。PostgreSQL 17 + `vector`（pgvector）＋ `pg_trgm`。

## 規格實體對照

| 規格中的實體 | 資料表 | 說明 |
|---|---|---|
| DataSource | `data_sources` | 每個可自動蒐集的來源一列；健康狀態、連續失敗次數、增量 cursor、來源設定 |
| CollectionJob | `jobs`（`job_type = collect`） | 同一張表也承載 `process`、`analyze`、`report` 工作；`schedules` 存排程 |
| RawSignal | `raw_signals` | 來源回傳內容（只保留允許保存的欄位）、內容雜湊、取得時間、所屬工作或匯入批次 |
| NormalizedSignal | `signals` | 統一格式的市場觀察，加上最新一次分析結果與 384 維向量 |
| Entity | `entities`、`signal_entities` | 公司、產品、Repo、模型、論文、技術主題，與訊號多對多 |
| Startup | `startups` | Launch HN 偵測或手動匯入 |
| Technology | `technologies` | 模型、開源專案、論文；授權、硬體估算、成熟度 |
| PainPoint | `pain_points` | 每則訊號最多一個問題敘述，**必須附逐字引述** |
| PainPointCluster | `pain_point_clusters` | 語意群組：質心向量、討論數、作者數、來源數、每週趨勢、動能 |
| Opportunity | `opportunities` | 由痛點群組形成；敘述欄位、評估、工作區與驗證狀態 |
| OpportunityEvidence | `opportunity_evidence` | 機會與訊號的連結，分 `demand`／`competition`／`feasibility`，含相似度與引述 |
| OpportunityScore | `opportunity_scores` | 評分快照（只增不改），每個維度的分數、可信度、理由、證據 ID 與計算輸入 |
| OpportunityHistory | `opportunity_history` | 建立、新增證據、分數變化、狀態變更、合併、AI 敘述更新等事件 |
| Watchlist | `watchlist`、`alerts` | 追蹤項目與彙整後的提醒（`dedupe_key` 唯一） |
| Report | `reports` | 每日／每週／每月 Markdown 與結構化資料，同一期間唯一 |
| ResearchNote | `research_notes` | 工作區研究筆記 |
| UserSettings | `user_settings` | 可在介面調整的非機密設定；不存任何 API Key |
| — | `bookmarks`、`import_batches`、`api_usage_daily`、`ai_usage` | 收藏、手動匯入出處、API 用量、AI Token 與成本 |

## 關聯

```mermaid
erDiagram
    data_sources ||--o{ raw_signals : "取得"
    import_batches ||--o{ raw_signals : "匯入"
    raw_signals ||--|| signals : "正規化"
    signals ||--o{ signal_classifications : "分類歷史"
    signals ||--o| pain_points : "擷取"
    signals }o--o{ entities : "signal_entities"
    pain_point_clusters ||--o{ pain_points : "聚類"
    pain_point_clusters ||--o| opportunities : "形成"
    opportunities ||--o{ opportunity_evidence : "證據"
    signals ||--o{ opportunity_evidence : "被引用"
    opportunities ||--o{ opportunity_scores : "評分快照"
    opportunities ||--o{ opportunity_history : "事件"
    opportunities ||--o{ research_notes : "筆記"
    watchlist ||--o{ alerts : "提醒"
```

## 追溯與歷史規則

1. **每個分析結果都能回到原始資料**：`opportunity_evidence.signal_id → signals.raw_signal_id → raw_signals`（外部 ID、URL、內容雜湊、取得時間、工作或匯入批次）。
2. **只增不改**：分類結果寫入 `signal_classifications`；評分寫入 `opportunity_scores`（分數或可信度有變才新增快照）；機會的每次變化寫入 `opportunity_history`。`signals` 與 `opportunities` 上的欄位只是最新值的快取。
3. **重複不刪除**：跨來源重複的訊號以 `duplicate_of_id` 指向最早的一則，並記錄原因（`content`、`url`、`semantic`），在列表與證據中預設隱藏。
4. **痛點必須有引述**：`pain_points.quote` 一定是原文片段；LLM 給的引述會經 `verify_quote` 比對，比對不到就不建立痛點。
5. **工作與用量可稽核**：`jobs` 保留觸發方式、嘗試次數、錯誤與統計；`api_usage_daily`、`ai_usage` 記錄外部呼叫。

## 索引與搜尋

| 用途 | 索引 |
|---|---|
| 語意搜尋、相似訊號、近重複 | `signals.embedding` HNSW（cosine） |
| 痛點聚類 | `pain_point_clusters.centroid` HNSW（cosine） |
| 英文關鍵字 | `signals.search_vector`（`to_tsvector('simple', …)` 產生欄位）GIN |
| 中文與子字串 | `signals.title` `gin_trgm_ops` |
| 工作佇列 | `uq_jobs_active_dedupe`（`status IN ('queued','running')` 部分唯一索引）、`ix_jobs_claim` |

## 維護

- 遷移：`radar migrate`（Alembic，使用 advisory lock，API 與 Worker 同時啟動也安全）。
- 重新計算衍生資料：`radar rebuild --yes` 會刪除痛點、機會、評分、歷史與研究筆記後重新分析，保留原始與正規化訊號；這是破壞性操作，只在 Pipeline 或模型變更後使用。
