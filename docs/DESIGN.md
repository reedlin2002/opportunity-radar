# Radar 設計系統

設計定位：**Modern Intelligence Workspace**。使用者打開 Radar 時，應該像坐進一個安靜、精準、隨時更新的情報工作站：資訊密度高，但每一個邊框、顏色與動畫都在傳達資訊。

## 設計流程與 Skills

| Skill | 來源與授權 | 審查結果 | 用法 |
|---|---|---|---|
| frontend-design | anthropics/skills，Apache-2.0 | 純文字指引，無腳本 | 依其「先寫設計計畫、對照 brief 檢查、再實作、截圖自評」流程；避開其列出的生成式介面慣性。已放入 `.claude/skills/frontend-design/` 供後續維護使用 |
| UI UX Pro Max | nextlevelbuilder/ui-ux-pro-max-skill，MIT | Python 腳本只讀取本地 CSV，無網路、無子程序；未執行官方安裝程式 | 在暫存區唯讀執行 `search.py`：採用其 Data-Dense + Drill-Down 模式與交付前檢查清單；其配色與字型建議被品牌規格覆蓋 |
| Web Interface Guidelines | vercel-labs/web-interface-guidelines，MIT | `install.sh` 會把同一份 Markdown 寫進多個全域工具目錄 | 不執行安裝腳本，改放專案內 `.claude/commands/web-interface-guidelines.md`，作為 UI Review 清單 |

### 設計計畫自我審查

依 frontend-design 的要求，先檢查計畫是否落入通用預設：

- 品牌已指定深底 + 青綠主色，這屬於「近黑底配單一亮色」的常見組合。保留品牌規格，但把主色限制在選取狀態、主要操作、訊號與關鍵數值，大面積只用中性色。
- 不使用每頁一張 KPI 大數字卡、漸層、玻璃擬態、全大寫小標、以「·」串接的中繼資料字串、連結後綴「→」。
- 單色等寬字只用在真正的技術資訊（Repo 名稱、模型 ID、雜湊、URL、工作 ID），不當作一般標籤的裝飾。
- **唯一的記憶點：Evidence Trace**。每個痛點與機會旁有一條細時間軸，每筆證據是一個點，依時間落在軸上、依類型區分形狀與顏色。它就是雷達上的光點，也同時回答「需求是否持續、最近是否增加」。其他元素保持安靜。

## Color Tokens

語意 Token 定義在 `frontend/src/styles/tokens.css`，元件只使用語意 Token，不直接寫色碼。

| Token | Dark | Light | 用途 |
|---|---|---|---|
| `--bg` | `#0B0F14` | `#F5F7FA` | 頁面背景 |
| `--surface` | `#111820` | `#FFFFFF` | 側欄、表格、面板 |
| `--elevated` | `#18212B` | `#FFFFFF` + 陰影 | 浮層、選取列、對話框 |
| `--sunken` | `#0E141B` | `#EEF2F6` | 輸入框、程式碼區 |
| `--border` | `#263241` | `#D5DCE4` | 分隔線 |
| `--border-strong` | `#3A4A5D` | `#AEB9C6` | 輸入框、焦點外的控制項邊界 |
| `--text` | `#E6EDF3` | `#0D1722` | 主要文字 |
| `--text-secondary` | `#8B98A8` | `#4A5869` | 次要文字 |
| `--text-tertiary` | `#8794A6` | `#536173` | 時間戳等低權重文字；在選取列的淡主色底上仍 ≥ 4.5:1 |
| `--accent` | `#39D9B8` | `#0B7D69` | 主要操作、選取、訊號 |
| `--accent-strong` | `#5FE3C7` | `#08705E` | 主色 hover |
| `--on-accent` | `#0B0F14` | `#FFFFFF` | 主色上的文字 |
| `--success` | `#34D399` | `#137A4B` | 成功、健康 |
| `--warning` | `#FBBF24` | `#8A5A00` | 警告、降級 |
| `--error` | `#F87171` | `#C0362C` | 錯誤、失敗 |
| `--info` | `#7AA2F7` | `#2F5BD3` | 資訊、技術類證據 |

淺色主題不是把背景換成白色：主色改為深青綠 `#0B7D69`（白底 5.06:1），狀態色全部重新調整為可在白底閱讀的深色版本，浮層以陰影而非亮度區分。

對比度（實測）：深色主題主要文字 16.3:1、次要文字 6.6:1、主色文字 10.8:1；淺色主題主要文字 18.1:1、次要文字 7.3:1、主色文字 5.1:1。狀態一律同時使用圖示與文字，不只靠顏色。

## Typography

| 角色 | 字體 | 大小／行高 | 備註 |
|---|---|---|---|
| 頁面標題 | Inter + Noto Sans TC，600 | 20/28 | 工作站頁面沒有 Hero |
| 區塊標題 | 600 | 14/20 | 句首大寫，不用全大寫 |
| 內文 | 400 | 14/22 | 中文行高較寬 |
| 輔助文字 | 400 | 12.5/18 | 最小字級，不低於 12px |
| 數值 | `tabular-nums` | 依所在層級 | 表格數字靠右 |
| 技術資訊 | JetBrains Mono，400 | 12.5/18 | Repo、模型、雜湊、URL、Job ID |

字型以 `@fontsource-variable` 自行託管，不依賴 Google Fonts CDN；Noto Sans TC 依 unicode-range 分段載入。

## 空間、圓角與層次

- 4px 基礎網格；表格列高 36px，控制項高 32px；觸控裝置（`pointer: coarse`）命中區至少 44px。
- 圓角依層級：Badge 4px、控制項 6px、面板與對話框 8px。不是所有東西都同一個圓角。
- 以邊框區分層次；只有浮層（Popover、Dialog、Command Palette）使用陰影。
- 大部分內容放在表格與清單中，不切成一張張卡片。

## Iconography

Lucide，線寬 1.75，16px（導覽 18px）。功能圖示固定：

| 頁面 | 圖示 | 頁面 | 圖示 |
|---|---|---|---|
| 總覽 | `LayoutDashboard` | 追蹤 | `Bookmark` |
| 市場訊號 | `Activity` | 報告 | `FileChartColumn` |
| 痛點 | `Crosshair` | 工作區 | `FolderKanban` |
| 產品機會 | `Radar` | 資料來源 | `Database` |
| 新創 | `Rocket` | 設定 | `Settings` |
| 技術雷達 | `Cpu` | 搜尋／通知 | `Search`／`Bell` |
| Agent 整合 | `Plug` | 說明中心 | `CircleHelp` |

裝飾性圖示加 `aria-hidden`；只有圖示的按鈕必須有 `aria-label` 與 Tooltip。不使用 Emoji 作為功能圖示。

## Logo

原創幾何：外圈留一道缺口、內圈完整、從中心指向右上方的掃描線，以及一個偏離中心、落在掃描路徑上的訊號光點。缺口代表「訊號穿出的地方」，讓它和一般雷達圖示有所區別。

| 檔案 | 用途 |
|---|---|
| `frontend/public/favicon.svg` | Favicon（16px 簡化版：線寬加粗、移除內圈） |
| `frontend/public/app-icon.svg` | App Icon，深色圓角方形底 |
| `docs/brand/radar-mark.svg` | 標準版，`currentColor` 線條 + 主色光點 |
| `docs/brand/radar-mark-light.svg`／`radar-mark-dark.svg` | 淺底／深底固定色版本 |
| `docs/brand/radar-mark-mono.svg` | 單色版 |

在 16、32、64px 測試過辨識度（見 `docs/screenshots/brand-sizes.png`）。不使用機器人頭、大腦、魔杖或星光符號。

## 元件準則

| 元件 | 準則 |
|---|---|
| Button | `primary`（主色底，每個畫面最多一個）、`secondary`（表面色＋邊框）、`ghost`、`danger`。文字說明結果，例如「同步全部來源」，不寫「送出」 |
| IconButton | 必須有 `aria-label` 與 Tooltip |
| Badge | 預設中性；分類以文字呈現，顏色只是輔助 |
| StatusPill | 工作與來源狀態：圖示＋文字＋顏色三者並用 |
| ConfidenceMeter | 四格：高／中／低／證據不足，附文字 |
| ScoreCell | 數字＋細長條；無分數時顯示「—」與「證據不足」，不顯示 0 |
| Evidence Trace | 時間軸上的證據點；需求為實心圓、競品為方形、可行性為菱形；附文字摘要供螢幕報讀器使用 |
| DataTable | 固定表頭、`aria-sort`、方向鍵移動列、Enter 開啟、數字靠右 |
| Inspector | 右側詳細面板；窄螢幕改為 Sheet；Esc 關閉並把焦點還給觸發列 |
| EmptyState | 說明為什麼是空的＋一個可執行的下一步 |
| ErrorState | 發生什麼事＋如何修正＋重試；不道歉、不含糊 |
| Skeleton | 與實際版面同形狀，避免版面跳動 |
| Toast | `aria-live="polite"`；動作名稱與按鈕一致（「已開始同步」對應「同步」） |
| 核心結論 | 機會與痛點詳細頁的第一個區塊：依證據可信度的一句結論、獨立作者與來源數、證據期間、一則逐字引述，以及具體的保留事項（同一天、單一來源、分數高但可信度低、AI 推論）。證據可信度放在分數之前 |
| 文件頁 | `DocLayout`：寬螢幕左側固定的本頁導覽（目前段落以主色淡底標示），窄螢幕改為換行的連結；段落內的連結加底線，不只靠顏色；可水平捲動的程式碼與表格可以用鍵盤聚焦 |
| 次要細節 | 尚未分析或次要的內容用 `<details>` 收合，並在摘要列說明收合了什麼（例如「商業模式、MVP 範圍尚未分析」） |

## 資訊架構

```mermaid
flowchart TB
    subgraph Intel["情報"]
        OV["總覽"]
        SG["市場訊號"]
        PP["痛點"]
        OP["產品機會"]
    end
    subgraph Explore["探索"]
        ST["新創"]
        TR["技術雷達"]
    end
    subgraph Mine["我的研究"]
        WL["追蹤與提醒"]
        RE["報告"]
        WS["工作區"]
    end
    subgraph Sys["系統"]
        DS["資料來源與工作"]
        SE["設定"]
    end
    OV --> SG & PP & OP
    PP --> OP
    OP --> WS
    OP --> WL
    TR --> OP
    ST --> OP
```

頂列固定提供：全域搜尋（Cmd/Ctrl+K）、同步狀態與「同步全部來源」、通知（Bell）、主題切換。所有篩選、排序、分頁、選取的項目都寫入 URL Query，可直接分享或重新整理。

## 主要使用流程

1. **第一次使用**：總覽顯示空狀態 → 前往資料來源 → 同步全部來源 → 工作清單顯示進度 → 總覽出現真實資料。
2. **發現機會**：總覽或機會清單 → 機會詳細 → 檢視評分理由與證據 → 開啟原始來源 → 加入工作區或追蹤 → 匯出 Product Brief。
3. **研究訊號**：市場訊號 → 搜尋與篩選 → 選取列（右側面板）→ 語意相似訊號 → 收藏。
4. **持續追蹤**：追蹤頁新增關鍵字 → 下次同步後產生彙整提醒 → 通知 → 前往目標。

## Responsive 規則

| 寬度 | 側欄 | 主要區域 | 詳細面板 |
|---|---|---|---|
| ≥ 1280px | 展開 224px，可收合 | 表格完整欄位 | 右側常駐 Split View（420px） |
| 1024–1279px | 預設收合為 56px 圖示列 | 隱藏次要欄位 | 右側覆蓋 Sheet |
| 768–1023px | 隱藏，選單按鈕開啟抽屜 | 表格改精簡欄位 | 全高 Sheet |
| < 768px | 抽屜 | 表格改為清單列，篩選收進 Sheet | 全螢幕 Sheet |

不出現水平捲動；長字串以 `truncate` 或 `break-words` 處理；Flex 子元素加 `min-w-0`。

## Motion

| 情境 | 時間 | 屬性 |
|---|---|---|
| Hover／按壓 | 120ms | color、background-color、opacity |
| 面板、Sheet、Popover | 200ms | transform、opacity |
| 新訊號提示 | 1.2s 一次性 | 背景色淡出 |
| Logo 掃描線 | 每圈 8s | 只在側欄 Logo；`prefers-reduced-motion` 時停止 |

不使用 `transition: all`，不做進場動畫。所有動畫在 `prefers-reduced-motion: reduce` 下停用。

## Accessibility

目標 WCAG 2.2 AA：語意 HTML、跳至主要內容連結、清楚的 `:focus-visible` 焦點環（2px 主色＋2px 偏移）、完整鍵盤操作、`aria-live` 狀態更新、表單標籤、對比度檢查、狀態不只靠顏色。每頁都有 Loading、Empty、Error 與 Offline 狀態。驗證方式見 [TEST_PLAN.md](TEST_PLAN.md)。
