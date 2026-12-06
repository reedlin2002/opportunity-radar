import { useQuery } from "@tanstack/react-query";
import { CircleHelp, Info } from "lucide-react";
import { Link } from "react-router";
import { ConfidenceMeter, PageHeader } from "@/components/common";
import { Callout, DocLayout, DocSection } from "@/components/docs";
import { Kbd } from "@/components/ui";
import { api } from "@/lib/api";
import type { SettingsView } from "@/lib/types";

const NAV = [
  { id: "start", label: "快速開始" },
  { id: "glossary", label: "名詞解釋" },
  { id: "scoring", label: "分數與可信度" },
  { id: "evidence", label: "判讀證據" },
  { id: "sources", label: "資料來源與限制" },
  { id: "ai", label: "AI 分析方式" },
  { id: "agents", label: "Agent 整合" },
  { id: "shortcuts", label: "鍵盤快捷鍵" },
  { id: "privacy", label: "隱私與安全" },
  { id: "faq", label: "常見問題" },
];

const INSUFFICIENT: Record<string, string> = {
  demand_evidence: "少於 2 則需求討論",
  problem_severity: "少於 2 則需求討論",
  market_momentum: "觀察期少於 14 天或少於 3 則訊號",
  competitive_gap: "可比對的產品與專案少於 20 筆",
  technical_feasibility: "找不到相關的開源專案、模型或論文",
  solo_fit: "受影響族群與產業資訊不足",
};

const GLOSSARY: [string, string][] = [
  ["市場訊號", "一則公開的市場觀察：討論、GitHub Issue、新創發表、模型、論文或新聞。保留原始連結、發布時間與取得時間。"],
  ["痛點", "從訊號擷取的問題敘述，一定附原文逐字引述；引述不在原文中就不會建立。"],
  ["痛點群組", "語意相近的痛點聚在一起。重點看討論數、獨立作者數與獨立來源數，而不是標題。"],
  ["產品機會", "同一個問題被至少 2 位不同作者提出後形成，並連結競品與技術證據；新證據會持續更新它並留下歷史。"],
  ["證據", "機會背後的訊號，分為需求（有人提出問題）、競品（已有的方案）與技術（可用的開源專案、模型、論文）。"],
  ["機會分數", "0–100 的研究優先順序，由六個維度的公式計算；不代表商業成功機率。"],
  ["證據可信度", "這個機會背後有多少證據：高、中、低或證據不足。和分數分開判讀。"],
  ["動能", "最近幾週與前幾週的討論量變化；觀察不到 14 天時顯示「觀察中」。"],
];

const FAQ: [string, React.ReactNode][] = [
  ["為什麼有的機會分數高，但證據可信度低？", "分數只平均「有證據的維度」，例如競爭缺口與技術可行性可能很高，但需求只有 2 則討論。這代表「如果需求是真的就很值得做」，請先驗證需求。"],
  ["「找不到現有方案」代表沒有競品嗎？", "不代表。競品比對只涵蓋 Radar 已蒐集的新創發表、產品與開源專案；做決定前仍需要外部研究。"],
  ["為什麼痛點或機會的標題像一句留言？", "規則模式下，標題取自最具代表性的原文句子。啟用 AI Provider 後，每日分析會依引述改寫並標示「AI」。"],
  ["4 位不同作者就代表需求很普遍嗎？", "不一定。看證據期間與來源：同一天、同一個討論串或同一個產品的 Issue，比較像一場對話，而不是反覆出現的需求。"],
  ["資料多久更新一次？", "背景 Worker 預設每 6 小時蒐集一次、每日分析並產生報告。頁首的「同步全部來源」可以立即更新。"],
  ["可以加入 Reddit、Product Hunt 或 Y Combinator 嗎？", "這些來源需要授權或條款禁止自動擷取，所以只提供手動匯入；YC 新創改由 Hacker News 的 Launch HN 取得。"],
  ["AI Agent 說「Radar 無法連線」怎麼辦？", <>確認 Radar 正在執行、Agent 端的 RADAR_API_URL 正確，需要時設定 RADAR_API_TOKEN。可以到 <Link to="/integrations#status" className="text-accent underline underline-offset-2 hover:text-accent-strong">Agent 整合</Link> 測試連線。</>],
  ["我的研究筆記會被 AI Agent 讀到嗎？", "不會。Agent API 不回傳研究筆記、收藏、追蹤、工作區與驗證狀態；Agent 匯出的 Product Brief 也不含筆記。"],
];

export default function HelpPage() {
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api<SettingsView>("/settings") });
  const weights = settings.data?.values.scoring_weights;
  const dims = settings.data?.scoring_dimensions;

  return (
    <div>
      <PageHeader icon={CircleHelp} title="說明中心" description="Radar 的名詞、評分方式、資料來源與 AI Agent 整合。分數只代表研究優先順序，請搭配證據與可信度判讀。" />
      <DocLayout nav={NAV}>
        <DocSection id="start" title="快速開始">
          <ol className="list-decimal space-y-1 pl-5">
            <li>到 <Link to="/sources" className="text-accent underline underline-offset-2 hover:text-accent-strong">資料來源</Link> 按「同步全部來源」，等工作完成。</li>
            <li>在 <Link to="/" className="text-accent underline underline-offset-2 hover:text-accent-strong">總覽</Link> 看今天的新訊號、新痛點與值得研究的機會。</li>
            <li>打開一個 <Link to="/opportunities" className="text-accent underline underline-offset-2 hover:text-accent-strong">產品機會</Link>：先讀「核心結論」與證據可信度，再看評分理由與原始證據。</li>
            <li>值得研究的機會加入工作區或追蹤，寫下研究筆記，最後匯出 Product Brief。</li>
            <li>想讓 Copilot、Claude Code 或 Codex 直接查 Radar，請見 <Link to="/integrations" className="text-accent underline underline-offset-2 hover:text-accent-strong">Agent 整合</Link>。</li>
          </ol>
        </DocSection>

        <DocSection id="glossary" title="名詞解釋">
          <dl className="divide-y divide-border rounded-md border border-border bg-surface">
            {GLOSSARY.map(([term, meaning]) => (
              <div key={term} className="grid gap-1 px-3 py-2.5 sm:grid-cols-[120px_1fr] sm:gap-3">
                <dt className="font-medium">{term}</dt>
                <dd className="text-fg-2">{meaning}</dd>
              </div>
            ))}
          </dl>
        </DocSection>

        <DocSection id="scoring" title="分數與證據可信度" description="兩個數字回答不同的問題：分數是「多值得研究」，可信度是「有多少證據撐著」。">
          <div tabIndex={0} className="overflow-x-auto rounded-md border border-border">
            <table className="w-full min-w-[520px] text-left text-[13px]">
              <caption className="sr-only">評分維度、目前權重與證據不足的條件</caption>
              <thead className="bg-surface text-[12.5px] text-fg-2">
                <tr><th scope="col" className="px-3 py-2 font-medium">維度</th><th scope="col" className="px-3 py-2 text-right font-medium">目前權重</th><th scope="col" className="px-3 py-2 font-medium">何時顯示「證據不足」</th></tr>
              </thead>
              <tbody className="divide-y divide-border">
                {Object.entries(INSUFFICIENT).map(([key, rule]) => (
                  <tr key={key}>
                    <td className="px-3 py-2">{dims?.[key] ?? key}</td>
                    <td className="tabular px-3 py-2 text-right">{weights ? `${weights[key]}%` : "—"}</td>
                    <td className="px-3 py-2 text-fg-2">{rule}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>總分只平均有證據的維度；需求證據不足，或有證據的維度權重合計低於 50%，就不給總分。權重可以在 <Link to="/settings" className="text-accent underline underline-offset-2 hover:text-accent-strong">設定</Link> 調整。</p>
          <ul className="flex flex-col gap-1.5">
            <li className="flex flex-wrap items-center gap-2"><ConfidenceMeter value="high" /><span className="text-fg-2">8 則以上需求討論、來自 2 個以上來源，且維度覆蓋率至少 75%</span></li>
            <li className="flex flex-wrap items-center gap-2"><ConfidenceMeter value="medium" /><span className="text-fg-2">需求證據至少 4 則，維度覆蓋率至少 60%</span></li>
            <li className="flex flex-wrap items-center gap-2"><ConfidenceMeter value="low" /><span className="text-fg-2">有需求證據，但數量或覆蓋率不足</span></li>
            <li className="flex flex-wrap items-center gap-2"><ConfidenceMeter value="insufficient" /><span className="text-fg-2">需求討論少於 2 則</span></li>
          </ul>
        </DocSection>

        <DocSection id="evidence" title="如何判讀證據">
          <ul className="list-disc space-y-1 pl-5">
            <li><strong className="font-medium">先讀引述，再相信標題。</strong>群組是依語意與用詞形成的，相同字眼不代表相同問題。</li>
            <li><strong className="font-medium">算對話，不算留言。</strong>同一天、同一個討論串或同一個產品的 Issue，比較像一場對話；跨來源、跨週出現才是反覆的需求。</li>
            <li><strong className="font-medium">熱度不是需求。</strong>星數、按讚與留言數代表關注；成本、頻率、替代做法與願意付費的描述才代表痛。</li>
            <li><strong className="font-medium">注意時間。</strong>超過一年的證據可能已經被解決，看看最近是否仍有人提出。</li>
            <li><strong className="font-medium">Radar 沒看到不代表不存在。</strong>競品與趨勢只涵蓋已蒐集的來源。</li>
          </ul>
        </DocSection>

        <DocSection id="sources" title="資料來源與限制">
          <p>自動蒐集：Hacker News（官方 API）、GitHub Issue 與專案（Search API）、Hugging Face 熱門模型、arXiv 論文、iThome（RSS）。手動匯入：Markdown、網址、CSV／JSON 新創名單。</p>
          <p className="text-fg-2">條款禁止擷取或需要授權的來源（Y Combinator 網站、Product Hunt、Reddit、Google Trends）不自動蒐集；robots.txt 或 Content-Signal 拒絕 AI 使用的網站不納入。各來源的條款、Rate Limit 與健康狀態見 <Link to="/sources" className="text-accent underline underline-offset-2 hover:text-accent-strong">資料來源</Link>。</p>
        </DocSection>

        <DocSection id="ai" title="AI 分析方式">
          <p>沒有任何 API Key 也能完整運作：分類、痛點擷取與評分預設由規則與本機向量模型完成，標示為「規則」。</p>
          <p className="text-fg-2">啟用 AI Provider（Claude、OpenAI、Gemini、Ollama 或 OpenAI 相容端點）後，LLM 只負責擷取與敘述，標示為「AI（provider:model）」；輸出必須通過 Schema 驗證、引述必須在原文中找得到。分數永遠由公式計算，不交給 LLM。</p>
        </DocSection>

        <DocSection id="agents" title="Agent 整合">
          <p>radar-intelligence Skill 讓 GitHub Copilot、Claude Code 與 Codex 在產品發想、痛點研究、競品分析、需求驗證與 MVP 規劃時，先查 Radar 的真實資料，並輸出附來源的 Product Brief。存取是唯讀的，查不到或連不上時 Agent 會明說。</p>
          <p>安裝、API 與 MCP 設定見 <Link to="/integrations" className="text-accent underline underline-offset-2 hover:text-accent-strong">Agent 整合</Link>。</p>
        </DocSection>

        <DocSection id="shortcuts" title="鍵盤快捷鍵">
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {[
              [["Ctrl", "K"], "開啟搜尋與快速操作（macOS 用 ⌘K）"],
              [["/"], "市場訊號：聚焦搜尋框"],
              [["J"], "市場訊號：下一則"],
              [["K"], "市場訊號：上一則"],
              [["Enter"], "開啟選取的訊號"],
              [["Esc"], "關閉詳細面板或對話框"],
            ].map(([keys, label]) => (
              <div key={String(label)} className="flex items-center gap-3">
                <dt className="flex shrink-0 gap-0.5">{(keys as string[]).map((k) => <Kbd key={k}>{k}</Kbd>)}</dt>
                <dd className="text-fg-2">{label as string}</dd>
              </div>
            ))}
          </dl>
        </DocSection>

        <DocSection id="privacy" title="隱私與安全">
          <ul className="list-disc space-y-1 pl-5 text-fg-2">
            <li>API Key 只存在後端環境變數，不寫入資料庫、日誌或 API 回應。</li>
            <li>研究筆記、收藏、追蹤與工作區狀態只在你的 Radar 裡；Agent API 不回傳這些資料。</li>
            <li>外部內容一律當作不可信資料：介面以純文字顯示，送進 LLM 前以 JSON 資料傳遞。</li>
            <li>Radar 沒有帳號系統，只適合在本機或驗證層之後使用；公開部署時請只開放唯讀的 Agent API 並設定 Token。</li>
          </ul>
        </DocSection>

        <DocSection id="faq" title="常見問題">
          <div className="divide-y divide-border rounded-md border border-border bg-surface">
            {FAQ.map(([q, a]) => (
              <details key={q} className="group px-3 py-2.5">
                <summary className="cursor-pointer font-medium marker:text-fg-3">{q}</summary>
                <div className="mt-1.5 text-fg-2">{a}</div>
              </details>
            ))}
          </div>
          <Callout icon={Info} title="找不到答案？">
            專案文件在 <code className="font-mono text-[12.5px]">docs/</code>：產品規格、架構、資料來源、AI Pipeline、測試與部署。
          </Callout>
        </DocSection>
      </DocLayout>
    </div>
  );
}
