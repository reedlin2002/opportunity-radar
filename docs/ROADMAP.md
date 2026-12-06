# Roadmap

狀態以 2026-12-06 的實作為準。「完成」表示有程式與測試；「部分」表示有可用版本但有明確限制。

## P0 — Core MVP

| 項目 | 狀態 | 備註 |
|---|---|---|
| Overview | 完成 | 指標、機會、痛點、技術主題、追蹤變化、來源健康、30 天訊號量 |
| Signal Feed | 完成 | 搜尋（關鍵字＋語意）、類型／來源／地區／日期／主題篩選、排序、收藏、Table／List／Split、已存檢視、鍵盤操作 |
| Hacker News | 完成 | 官方 API＋Algolia 搜尋；Launch HN 新創偵測 |
| GitHub Issues／Repositories | 完成 | Search API；Rate Limit 退避 |
| YC 合法資料匯入 | 完成 | 條款禁止擷取，改為 Markdown／CSV 手動匯入；URL 匯入會拒絕 ycombinator.com |
| URL／Markdown 匯入 | 完成 | SSRF 防護、robots.txt、匯入批次出處 |
| 資料庫與歷史 | 完成 | 分類、評分、機會事件只增不改 |
| AI 訊號分類 | 完成（規則）／部分（LLM） | 規則模式完整；LLM 模式以 Ollama 實測，雲端 Provider 只有模擬測試 |
| 痛點聚類 | 完成 | 增量聚類＋每日合併 |
| Opportunity 生成與詳細頁 | 完成 | 六維度可解釋評分、證據、歷史、筆記 |
| Watchlist | 完成 | 關鍵字、技術、痛點、機會；彙整提醒 |
| 排程與手動同步 | 完成 | Worker、防重、重試、退避、故障復原 |
| Product Brief 匯出 | 完成 | Markdown，含證據清單與給 AI Coding Agent 的指示 |
| Settings | 完成 | AI Provider、成本上限、權重、門檻、排程 |
| Responsive UI | 完成 | 390px 至桌機，深淺主題 |

## P1 — Intelligence Expansion

| 項目 | 狀態 | 下一步 |
|---|---|---|
| Hugging Face | 完成 | 加入 Spaces 與資料集 |
| arXiv | 完成 | 依使用者關注主題調整查詢 |
| 台灣資料 | 部分 | 已有 iThome RSS 與手動匯入；評估政府資料開放平臺 API、政府採購開放資料、更多願意被 AI 讀取的 RSS |
| Startup Explorer | 部分 | Launch HN＋手動匯入；需要更多合法的新創資料來源（例如官方授權資料集） |
| Technology Radar | 完成 | 加入授權相容性提示、硬體需求的實測資料 |
| 自動情報報告 | 完成 | 加入 LLM 撰寫的可引用摘要段落 |
| 追蹤變化提醒 | 完成 | Email／Webhook 通知（目前只在介面） |
| 競品分析 | 部分 | 目前以語意相似比對已蒐集資料；需要專門的競品搜尋 |
| Product Hunt、Reddit | 未開始 | 需先取得授權（見 DATA_SOURCES.md） |

## Agent Integration（2026-12 完成）

- [x] 唯讀 Agent API `/api/agent/v1`（14 個端點、Token、Rate Limit、唯讀交易、白名單投影）
- [x] radar-intelligence Skill（Copilot、Claude Code、Codex），標準函式庫 CLI 與 stdio MCP Server
- [x] Agent 整合頁、繁體中文說明中心；機會／痛點／訊號頁的核心結論與資訊階層
- [ ] 遠端 MCP 傳輸（Streamable HTTP），讓雲端 Agent 不必在自己的環境執行 Python
- [ ] 多 Token 的用量統計與個別撤銷介面

## P2 — Platform Expansion

多使用者帳號與權限、Custom Research Agents、進階市場分析、Team Workspace、公開分享、寫入型 Agent 工具（需明確授權）、完整通知系統。

## 已知限制

- **規則模式的品質上限**：沒有 LLM 時，痛點句子以詞庫判斷，HN 留言中的一般意見可能被當成痛點；機會名稱取自原文句子，讀起來不像產品名稱。啟用 LLM 後由 AI 改寫並附引用。
- **小型本機模型**：qwen3:4b 在 GTX 1650 Ti 上約 16 秒處理一則訊號，有時不遵守語言指示或漏掉欄位；Schema 驗證會擋下並退回規則結果。
- **聚類門檻**以第一次真實同步校準，資料量變大後需要重新校準；可在設定頁調整。
- **競品比對**只涵蓋已蒐集的來源，找不到不代表市場上沒有競品，介面與 Brief 都會註明。
- **Claude、OpenAI、Gemini** 的程式路徑只有單元測試，尚未以真實 API Key 驗證。
- P0 沒有帳號系統，只適合本機或放在驗證層之後使用。
- 資料保存期限尚未自動化：原始與正規化訊號目前永久保存（只含各來源允許的欄位），需要時請手動清理或在 P1 加入保存期限設定。
