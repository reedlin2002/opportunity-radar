# AI Intelligence Pipeline

Pipeline 的目標不是「讓 LLM 想出點子」，而是把公開討論整理成**可回查的證據**。沒有任何 LLM 時它也能完整運作；LLM 只是讓擷取與敘述更好，且每個輸出都要通過驗證。

## 流程

```mermaid
flowchart TB
    A["1. Collection<br/>Adapter.fetch（增量 cursor）"] --> B["2. Normalization<br/>SignalDraft：標題、摘要、URL、作者、時間、互動數"]
    B --> C["3. Deduplication<br/>來源內唯一 → 內容雜湊 → 正規化 URL → 語意 ≥ 0.96"]
    C --> D["4. Classification<br/>規則分類（永遠執行）＋ LLM 精修（選用）"]
    D --> E["5. Entity Extraction<br/>Repo、模型、論文、Launch HN 新創、技術主題"]
    E --> F["6. Embedding<br/>384 維、本機 ONNX 多語模型"]
    F --> G["7. Pain Point<br/>逐字引述 + 類型 + 族群 + 嚴重度"]
    G --> H["8. Semantic Clustering<br/>增量指派（≥ 0.62）＋ 每日合併（≥ 0.80）"]
    H --> I["9. Evidence Analysis<br/>需求、競品（≥ 0.58）、可行性（≥ 0.52）"]
    I --> J["10. Opportunity Discovery<br/>建立或更新、評估、評分快照、歷史"]
    J --> K["11. Continuous Tracking<br/>Watchlist 比對、彙整提醒、報告"]
```

程式入口：`radar.pipeline.runner.process_pending`（每次收集後與每 30 分鐘）與 `radar.pipeline.runner.analyze`（每日）。

## 各階段

| 階段 | 方法 | 輸出 |
|---|---|---|
| 正規化 | 各 Adapter 把來源格式轉為 `SignalDraft`；HTML 轉純文字、清除 Issue 模板、截斷長文、URL 正規化 | `raw_signals`、`signals` |
| 去重 | 同來源同 ID 以唯一鍵防止；跨來源以內容雜湊與正規化 URL；同類型 7 天內語意相似度 ≥ 0.96 視為近重複 | `duplicate_of_id`、`duplicate_reason` |
| 分類 | 中英文規則詞庫（`pipeline/lexicon.py`）：訊號類型、10 種痛點類型、技術主題、產業、受影響族群、地區；每條命中的規則都寫進理由 | `signal_type`、`classification_rationale`、`signal_classifications` |
| LLM 精修（選用） | 每批 8 則，Schema `SignalAnalysisBatch`；已標記疑似提示注入的訊號不送入 LLM | 同上，`classification_method = llm:<provider>:<model>` |
| 實體 | GitHub Repo、HF 模型、arXiv 論文、`Launch HN: X (YC W26)` 解析、文字中的 GitHub 連結、技術主題；LLM 模式另擷取公司 | `entities`、`startups`、`technologies` |
| 嵌入 | fastembed `paraphrase-multilingual-MiniLM-L12-v2`（中英共用空間）；無法載入時改用雜湊向量並在介面顯示「語意搜尋已降級」 | `signals.embedding` |
| 痛點 | 規則模式取含痛點詞的原文句子（跳過以「>」開頭的引用、標題與表格）；Issue 以標題為敘述；LLM 模式取 `problem_statement` + `evidence_quote`，引述必須在原文中找得到 | `pain_points` |
| 聚類 | 先移除「is there a tool」「I wish」等查詢片語再嵌入，避免依句型而非問題聚類；最近質心 ≥ 門檻則加入，否則新建；標題取最具代表性的原文句子（medoid） | `pain_point_clusters` |
| 證據 | 以群組質心搜尋供給端訊號：新創發表與產品為競品；開源專案依相似度分為競品或可行性；模型與論文為可行性 | `opportunity_evidence` |
| 機會 | 群組達 2 則討論且 2 位不同作者時建立；之後的新訊號持續加入證據並重新評分 | `opportunities`、`opportunity_scores`、`opportunity_history` |
| 追蹤 | 關鍵字、技術、實體、痛點、機會；同一變化只提醒一次 | `alerts` |

門檻是以第一次真實同步的資料校準的（見下方），可在設定頁調整。

## 門檻校準紀錄（2026-12-05，第一次真實同步）

- 同一問題的中英文改寫相似度約 0.60，無關句子約 0.13。
- 痛點與相關產品描述的相似度：真正相關約 0.58 以上；同領域但不相關的泛 AI 專案約 0.45–0.52。第一版門檻 0.45 讓可行性證據中位數只有 0.49，因此調高為競品 0.58、可行性 0.52、開源專案視為競品 0.64。
- GitHub Issue 模板（例如「Preflight Checklist」）彼此相似度高達 0.98，會形成假群組，因此在 Adapter 層清除模板文字。
- HN 留言常以「>」引用原文；引用句不能當成作者自己的痛點。

## 評分

`radar.pipeline.scoring` 是純函式，輸入證據、輸出六個維度與總分。

| 維度 | 預設權重 | 計算 | 證據不足條件 |
|---|---|---|---|
| Demand Evidence | 25% | 討論數（log）、獨立作者、獨立來源、互動數 | 少於 2 則 |
| Problem Severity | 20% | 嚴重度詞（挫折、重複作業、成本）比例與平均、留言密度 | 少於 2 則 |
| Market Momentum | 15% | 最近 14 天對比前 14 天；超過 30 天未再出現則上限 30 | 觀察期 < 14 天或 < 3 則 |
| Competitive Gap | 15% | 高相似現有方案數量與其星數／互動 | 可比對的產品與專案少於 20 筆 |
| Technical Feasibility | 15% | 相關資源數、開放授權比例、成熟度 | 找不到任何資源 |
| Solo Developer Fit | 10% | 規則評估：單人可行、資金需求、特殊資料 | 三項皆未知 |

- 總分 = 有證據維度的加權平均；**需求證據未知或覆蓋率 < 50% 時不給總分**，介面顯示「證據不足」。
- 證據可信度（高／中／低／證據不足）與分數分開計算與呈現。
- 每個維度保存：分數、可信度、理由文字、支持證據 ID、計算輸入、計算時間。
- 分數代表研究優先順序，不代表商業成功機率。

## LLM 使用與防護

| 用途 | Schema | 何時呼叫 |
|---|---|---|
| 訊號擷取 | `SignalAnalysisBatch` | 每次 `process`，非論文／模型／Repo 的訊號 |
| 群組摘要 | `ClusterSummary`（含引用 ID） | 每日分析，前 5 大群組 |
| 機會敘述 | `OpportunityNarrative`（含引用 ID、MVP、風險、驗證步驟） | 每日分析或「重新分析」，前 5 個有新證據的機會 |

Prompt Injection 與捏造的防護：

1. 外部內容只以 JSON 資料傳入，System Prompt 明確宣告其為不可信資料；LLM 沒有任何工具可用。
2. 疑似注入的文字（中英文規則）會被標記，不送入 LLM，並在介面提示。
3. 輸出必須通過 Pydantic Schema（列舉值、長度、數量）；不符合時重試一次，仍失敗則退回規則模式並記錄。
4. 痛點引述必須逐字出現在原文；引用 ID 必須屬於輸入集合；輸出中未出現在證據的網址會被移除。
5. 前端一律以純文字呈現外部內容；報告與筆記的 Markdown 不渲染原始 HTML。

## Provider

| Provider | 實作 | 結構化輸出 | 驗證狀態 |
|---|---|---|---|
| Claude | 官方 `anthropic` SDK，預設 `claude-opus-5-5`，`output_config.format` JSON Schema、`effort: low`、伺服器端 refusal fallback | 是 | 單元測試（替身用戶端）；無 API Key，未做真實呼叫 |
| OpenAI | Chat Completions `response_format: json_schema` | 是 | 單元測試（HTTP mock） |
| OpenAI 相容端點 | 同上，可指定 Base URL（vLLM、LM Studio、llama.cpp） | 視伺服器而定 | 單元測試（HTTP mock） |
| Gemini | `generateContent` + `responseJsonSchema`，不支援時退回 JSON mode | 是 | 單元測試（HTTP mock） |
| Ollama | `/api/chat`，`format` 帶 Schema、`think: false` | 是 | **本機真實執行**：qwen3:4b（GTX 1650 Ti）通過 Schema 驗證，約 16 秒／則 |

成本控管：每次呼叫寫入 `ai_usage`（Token、延遲、成功與否、估算成本）；設定頁可調整 24 小時成本上限、24 小時呼叫上限與單次執行上限，達到上限即退回規則模式。Claude 價格取自 Anthropic 公告（2026-11-03 快取）；其他雲端 Provider 的價格變動頻繁，請在設定中自行填入，未填時成本記為 0 並只以呼叫次數限制。

**不得把 Claude Code 訂閱當作後端 API 使用**：後端只接受各 Provider 的 API Key 或本機模型。
