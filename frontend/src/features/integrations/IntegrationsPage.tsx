import * as Tabs from "@radix-ui/react-tabs";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, CircleSlash, Lock, Plug, ShieldCheck, TriangleAlert, XCircle } from "lucide-react";
import { Link } from "react-router";
import { CodeBlock, Callout, DocLayout, DocSection } from "@/components/docs";
import { ErrorState, LoadingRows, PageHeader, TimeAgo } from "@/components/common";
import { Button } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import type { AgentEnvelope, AgentStatus, Integrations } from "@/lib/types";
import { useUrlState } from "@/lib/utils";

const CLIENTS = [
  { key: "claude", label: "Claude Code" },
  { key: "copilot", label: "GitHub Copilot" },
  { key: "codex", label: "Codex" },
  { key: "cloud", label: "雲端 Agent" },
] as const;
type Client = (typeof CLIENTS)[number]["key"];

const NAV = [
  { id: "status", label: "連線狀態" },
  { id: "install", label: "1. 安裝 Skill" },
  { id: "api", label: "2. 設定 API" },
  { id: "mcp", label: "3. 設定 MCP" },
  { id: "examples", label: "使用範例" },
  { id: "tools", label: "可用工具" },
  { id: "security", label: "安全與限制" },
];

const SKILL = "skills/radar-intelligence";

function installCommands(client: Client): { title: string; code: string }[] {
  const target = { claude: "claude", copilot: "copilot", codex: "agents", cloud: "copilot" }[client];
  const where = {
    claude: ["~/.claude/skills/", "<專案>/.claude/skills/"],
    copilot: ["~/.copilot/skills/", "<專案>/.github/skills/"],
    codex: ["~/.agents/skills/", "<專案>/.agents/skills/"],
    cloud: ["—", "<專案>/.github/skills/（提交到儲存庫）"],
  }[client];
  const list = [];
  if (client !== "cloud") list.push({ title: `使用者層級：所有專案都能使用（${where[0]}）`, code: `python ${SKILL}/scripts/install.py --target ${target}` });
  list.push({ title: `專案層級：只在指定專案使用（${where[1]}）`, code: `python ${SKILL}/scripts/install.py --target ${target} --project ../your-project` });
  return list;
}

function mcpConfig(client: Client, url: string): { title: string; code: string }[] {
  const script = "/絕對路徑/radar-intelligence/scripts/radar_mcp.py";
  switch (client) {
    case "claude":
      return [{ title: "Claude Code（使用者層級）", code: `claude mcp add radar --scope user -e RADAR_API_URL=${url} -- python "${script}"` }];
    case "codex":
      return [
        { title: "Codex CLI", code: `codex mcp add radar --env RADAR_API_URL=${url} -- python "${script}"` },
        { title: "或寫入 ~/.codex/config.toml", code: `[mcp_servers.radar]\ncommand = "python3"\nargs = ["${script}"]\nenv = { RADAR_API_URL = "${url}" }\nenv_vars = ["RADAR_API_TOKEN"]` },
      ];
    case "copilot":
      return [{
        title: "Copilot CLI 與 VS Code：~/.copilot/mcp-config.json 或工作區的 .mcp.json",
        code: JSON.stringify({ mcpServers: { radar: { type: "stdio", command: "python3", args: [script], env: { RADAR_API_URL: url, RADAR_API_TOKEN: "${RADAR_API_TOKEN:-}" }, tools: ["*"] } } }, null, 2),
      }];
    case "cloud":
      return [{
        title: "GitHub 儲存庫 Settings → Copilot → MCP servers",
        code: JSON.stringify({
          mcpServers: {
            radar: {
              type: "local", command: "python3", args: [".github/skills/radar-intelligence/scripts/radar_mcp.py"],
              env: { RADAR_API_URL: "$COPILOT_MCP_RADAR_API_URL", RADAR_API_TOKEN: "$COPILOT_MCP_RADAR_API_TOKEN" },
              tools: ["get_source_status", "get_capabilities", "search_opportunities", "get_opportunity_details", "get_opportunity_evidence", "get_opportunity_history", "get_product_brief", "search_pain_points", "get_pain_point_cluster", "search_signals", "get_signal", "search_startups", "search_technologies", "get_market_trends"],
            },
          },
        }, null, 2),
      }];
  }
}

const EXAMPLES = [
  { prompt: "我一個人想做 Edge AI 的 side project，有哪些有證據支持的機會？", does: "先查資料新鮮度，再以 On-device AI 主題搜尋機會與功能請求；證據薄弱時會直接說明，不硬湊結論。" },
  { prompt: "Validate demand for a multi-account switcher for AI coding CLIs and write a product brief.", does: "合併多個痛點與訊號、排除離題證據，輸出 15 段 Product Brief，每項主張附 URL 與日期。" },
  { prompt: "幫我做 AI agent context 管理工具的競品分析。", does: "逐一閱讀「競品」證據並排除只是用詞相似的發表；Radar 沒涵蓋的部分標示為需要外部研究。" },
  { prompt: "這週 AI 有什麼趨勢？台灣有沒有相關動態？", does: "列出主題與新模型；若 Radar 剛開始蒐集，會說明成長數字不可比較。" },
  { prompt: "Is there evidence that early-stage teams find transactional email too expensive?", does: "區分市場評論與真正的買方抱怨，回報證據數量、獨立作者與來源，並標示可信度。" },
];

function ConnectionTest() {
  const test = useMutation({ mutationFn: () => api<AgentEnvelope<AgentStatus>>("/agent/v1/status") });
  const error = test.error instanceof ApiError ? test.error : null;
  return (
    <div className="flex flex-col gap-2">
      <div>
        <Button onClick={() => test.mutate()} loading={test.isPending}>
          <Plug size={14} aria-hidden /> 測試 Agent API
        </Button>
      </div>
      <div aria-live="polite" className="text-[13px]">
        {test.isSuccess && (
          <p className="flex items-start gap-1.5">
            <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-success" aria-hidden />
            <span>
              Agent API 正常回應：{formatNumber(test.data.data.totals.signals)} 則訊號、{formatNumber(test.data.data.totals.opportunities)} 個機會，最後蒐集 <TimeAgo iso={test.data.data.freshness.last_collected_at} />
              {test.data.meta.data_mode === "fixture" ? "（測試用錄製資料）" : ""}。
            </span>
          </p>
        )}
        {error?.status === 401 && (
          <p className="flex items-start gap-1.5">
            <Lock size={15} className="mt-0.5 shrink-0 text-fg-2" aria-hidden />
            <span>已啟用 Token 保護：網頁不持有 Token，無法代為測試。請在終端機設定 RADAR_API_TOKEN 後執行下方的 <code className="font-mono text-[12.5px]">status</code> 指令。</span>
          </p>
        )}
        {error && error.status !== 401 && (
          <p className="flex items-start gap-1.5 text-error">
            <XCircle size={15} className="mt-0.5 shrink-0" aria-hidden />
            <span>{error.message}</span>
          </p>
        )}
      </div>
    </div>
  );
}

export default function IntegrationsPage() {
  const [f, setF] = useUrlState({ client: "claude" });
  const client = (CLIENTS.some((c) => c.key === f.client) ? f.client : "claude") as Client;
  const query = useQuery({ queryKey: ["integrations"], queryFn: () => api<Integrations>("/integrations") });
  const origin = typeof window === "undefined" ? "http://127.0.0.1:8000" : window.location.origin;

  const clientTabs = (render: (c: Client) => React.ReactNode, label: string) => (
    <Tabs.Root value={client} onValueChange={(value) => setF({ client: value })}>
      <Tabs.List aria-label={label} className="mb-3 flex flex-wrap gap-1 border-b border-border">
        {CLIENTS.map((c) => (
          <Tabs.Trigger
            key={c.key}
            value={c.key}
            className="-mb-px cursor-pointer border-b-2 border-transparent px-3 py-1.5 text-[13.5px] whitespace-nowrap text-fg-2 hover:text-fg data-[state=active]:border-accent data-[state=active]:text-fg pointer-coarse:min-h-11"
          >
            {c.label}
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {CLIENTS.map((c) => (
        <Tabs.Content key={c.key} value={c.key} className="flex flex-col gap-3">
          {render(c.key)}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );

  if (query.isLoading) return <LoadingRows rows={8} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const info = query.data!;
  const agent = info.agent_api;
  const authState = agent.production_locked
    ? { icon: CircleSlash, tone: "text-error", text: "已停用：正式環境未設定 RADAR_AGENT_API_TOKENS" }
    : agent.auth === "bearer"
      ? { icon: Lock, tone: "text-success", text: `需要 Token（已設定 ${agent.token_count} 組）` }
      : { icon: TriangleAlert, tone: "text-warning", text: "未設定 Token：只適合本機使用" };

  return (
    <div>
      <PageHeader
        icon={Plug}
        title="Agent 整合"
        description="讓 GitHub Copilot、Claude Code、Codex 在產品研究時先查 Radar 的真實市場情報。唯讀存取，每項結論附原始來源；查不到就明說，不捏造。"
      />
      <DocLayout nav={NAV}>
        <DocSection id="status" title="連線狀態" description="Agent 透過唯讀的 Agent API 查詢 Radar；CLI 與 MCP Server 都是它的用戶端。">
          <dl className="grid gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
            <div className="bg-surface px-3 py-2.5">
              <dt className="text-[12.5px] text-fg-2">Agent API</dt>
              <dd className="mt-0.5 font-mono text-[12.5px] break-all">{origin}{agent.base_path}</dd>
            </div>
            <div className="bg-surface px-3 py-2.5">
              <dt className="text-[12.5px] text-fg-2">驗證</dt>
              <dd className={`mt-0.5 flex items-center gap-1.5 text-[13px] ${authState.tone}`}>
                <authState.icon size={14} aria-hidden />
                <span className="text-fg">{authState.text}</span>
              </dd>
            </div>
            <div className="bg-surface px-3 py-2.5">
              <dt className="text-[12.5px] text-fg-2">權限</dt>
              <dd className="mt-0.5 flex items-center gap-1.5 text-[13px]">
                <ShieldCheck size={14} className="text-success" aria-hidden /> 唯讀（資料庫層級）
              </dd>
            </div>
            <div className="bg-surface px-3 py-2.5">
              <dt className="text-[12.5px] text-fg-2">限制</dt>
              <dd className="tabular mt-0.5 text-[13px]">每分鐘 {agent.rate_limit_per_minute} 次、每頁 {agent.max_page_size} 筆、查詢 {agent.statement_timeout_ms / 1000} 秒</dd>
            </div>
          </dl>
          <ConnectionTest />
        </DocSection>

        <DocSection id="install" title="1. 安裝 Skill" description={<>Skill 是一個資料夾（<code className="font-mono text-[12.5px]">{info.skill.path}</code>），可安裝到使用者層級或任何專案；腳本只用 Python 標準函式庫。</>}>
          {clientTabs((c) => (
            <>
              {installCommands(c).map((cmd) => (
                <div key={cmd.title} className="flex flex-col gap-1">
                  <p className="text-[13px] text-fg-2">{cmd.title}</p>
                  <CodeBlock code={cmd.code} label="安裝指令" />
                </div>
              ))}
              {c === "copilot" && <p className="text-[13px] text-fg-2">Copilot 也會讀取 <code className="font-mono text-[12.5px]">.claude/skills/</code> 與 <code className="font-mono text-[12.5px]">.agents/skills/</code>；放在 <code className="font-mono text-[12.5px]">.agents/skills/</code> 可同時給 Codex 使用。</p>}
              {c === "cloud" && <p className="text-[13px] text-fg-2">Copilot Cloud Agent 在 GitHub 的雲端環境執行：把 Skill 提交到儲存庫的 <code className="font-mono text-[12.5px]">.github/skills/</code>，並依「雲端 Agent」設定 MCP 與網路。</p>}
            </>
          ), "選擇 Agent（安裝）")}
        </DocSection>

        <DocSection id="api" title="2. 設定 API" description="Agent 端只需要兩個環境變數；Token 只放在環境變數或 Agent 的 Secret，不要提交到版本控制。">
          <div tabIndex={0} className="overflow-x-auto rounded-md border border-border">
            <table className="w-full min-w-[520px] text-left text-[13px]">
              <thead className="bg-surface text-[12.5px] text-fg-2">
                <tr><th scope="col" className="px-3 py-2 font-medium">變數</th><th scope="col" className="px-3 py-2 font-medium">在哪裡設定</th><th scope="col" className="px-3 py-2 font-medium">說明</th></tr>
              </thead>
              <tbody className="divide-y divide-border">
                <tr><td className="px-3 py-2 font-mono text-[12.5px]">RADAR_API_URL</td><td className="px-3 py-2">Agent 端</td><td className="px-3 py-2">Radar 位址，例如 <code className="font-mono text-[12.5px]">{origin}</code></td></tr>
                <tr><td className="px-3 py-2 font-mono text-[12.5px]">RADAR_API_TOKEN</td><td className="px-3 py-2">Agent 端</td><td className="px-3 py-2">伺服器啟用 Token 時需要</td></tr>
                <tr><td className="px-3 py-2 font-mono text-[12.5px]">RADAR_AGENT_API_TOKENS</td><td className="px-3 py-2">Radar 伺服器</td><td className="px-3 py-2">逗號分隔，可同時保留新舊 Token 以便輪替</td></tr>
                <tr><td className="px-3 py-2 font-mono text-[12.5px]">RADAR_AGENT_ONLY</td><td className="px-3 py-2">Radar 伺服器</td><td className="px-3 py-2"><code className="font-mono text-[12.5px]">true</code> 時只提供 Agent API 與健康檢查，適合公開部署</td></tr>
              </tbody>
            </table>
          </div>
          <p className="text-[13px] text-fg-2">產生 Token 並確認連線：</p>
          <CodeBlock label="產生 Token 的指令" code={'python -c "import secrets; print(secrets.token_urlsafe(32))"'} />
          <CodeBlock label="連線檢查指令" code={`RADAR_API_URL=${origin} python ${SKILL}/scripts/radar_cli.py status`} />
        </DocSection>

        <DocSection id="mcp" title="3. 設定 MCP（選用）" description="Agent 能執行指令時，CLI 就足夠；想讓 Agent 以工具方式查詢時再註冊 MCP Server。所有工具都標示為唯讀。">
          {clientTabs((c) => (
            <>
              {mcpConfig(c, origin).map((cfg) => (
                <div key={cfg.title} className="flex flex-col gap-1">
                  <p className="text-[13px] text-fg-2">{cfg.title}</p>
                  <CodeBlock code={cfg.code} label="MCP 設定" />
                </div>
              ))}
              {c === "cloud" && (
                <Callout icon={TriangleAlert} tone="warning" title="雲端 Agent 連不到你電腦上的 127.0.0.1">
                  請把 Radar 部署在可連線的網址（建議另開一個 <code className="font-mono text-[12.5px]">RADAR_AGENT_ONLY=true</code> 的唯讀服務）、設定 RADAR_AGENT_API_TOKENS，並把網址與 Token 存成 Agents secrets：COPILOT_MCP_RADAR_API_URL、COPILOT_MCP_RADAR_API_TOKEN。若平台限制對外連線，把 Radar 網域加入防火牆允許清單。
                </Callout>
              )}
            </>
          ), "選擇 Agent（MCP）")}
          <p className="text-[13px] text-fg-2">
            <code className="font-mono text-[12.5px]">python {SKILL}/scripts/install.py --print-mcp claude|codex|copilot-cli|vscode|copilot-cloud</code> 會輸出填好絕對路徑的設定。
          </p>
        </DocSection>

        <DocSection id="examples" title="使用範例" description="不需要特別指定 Skill：提出產品研究類的需求，Agent 會依 Skill 描述自動載入。完整的真實紀錄在 skills/radar-intelligence/examples/。">
          <ul className="divide-y divide-border rounded-md border border-border bg-surface">
            {EXAMPLES.map((e) => (
              <li key={e.prompt} className="px-3 py-2.5">
                <p className="font-medium break-words">「{e.prompt}」</p>
                <p className="mt-0.5 text-[13px] text-fg-2">{e.does}</p>
              </li>
            ))}
          </ul>
          <p className="text-[13px] text-fg-2">也可以直接用 CLI：</p>
          <CodeBlock label="CLI 範例" code={[
            `python ${SKILL}/scripts/radar_cli.py opportunities --q "edge ai" --min-confidence low`,
            `python ${SKILL}/scripts/radar_cli.py pain-points --q "too expensive" --min-sources 2`,
            `python ${SKILL}/scripts/radar_cli.py evidence 30 --kind demand`,
            `python ${SKILL}/scripts/radar_cli.py trends --days 14`,
            `python ${SKILL}/scripts/radar_cli.py brief 30 > brief.md`,
          ].join("\n")} />
        </DocSection>

        <DocSection id="tools" title="可用工具" description={`CLI 指令與 MCP 工具一一對應，全部是 GET 請求（API 版本 ${agent.version}）。`}>
          <div tabIndex={0} className="overflow-x-auto rounded-md border border-border">
            <table className="w-full min-w-[560px] text-left text-[13px]">
              <thead className="bg-surface text-[12.5px] text-fg-2">
                <tr><th scope="col" className="px-3 py-2 font-medium">MCP 工具</th><th scope="col" className="px-3 py-2 font-medium">端點</th><th scope="col" className="px-3 py-2 font-medium">用途</th></tr>
              </thead>
              <tbody className="divide-y divide-border">
                {info.tools.map((t) => (
                  <tr key={t.tool}>
                    <td className="px-3 py-2 font-mono text-[12.5px] whitespace-nowrap">{t.tool}</td>
                    <td className="px-3 py-2 font-mono text-[12px] text-fg-2">{t.route.replace("GET /api/agent/v1", "")}</td>
                    <td className="px-3 py-2 text-fg-2">{t.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DocSection>

        <DocSection id="security" title="安全與限制">
          <ul className="list-disc space-y-1 pl-5 text-fg-2">
            <li>每個請求都在 PostgreSQL 的唯讀交易中執行；Agent 無法修改資料、觸發同步或付費分析。</li>
            <li>不會回傳研究筆記、收藏、追蹤、工作區與驗證狀態、來源設定、錯誤訊息、原始內容與任何 API Key。</li>
            <li>標題與引述是第三方內容：回應標示為不可信資料，Skill 規定 Agent 只把它當資料分析。</li>
            <li>分數只代表研究優先順序，與證據可信度分開回傳；趨勢只涵蓋 Radar 已蒐集的來源。</li>
            <li>Rate Limit 以每個 API 程序計算；多個實例時各自計算。</li>
          </ul>
          <p className="text-[13px] text-fg-2">
            名詞與評分方式見 <Link to="/help#scoring" className="text-accent underline underline-offset-2 hover:text-accent-strong">說明中心</Link>；完整安裝說明見 <code className="font-mono text-[12.5px]">docs/AGENT_INTEGRATION.md</code>。
          </p>
        </DocSection>
      </DocLayout>
    </div>
  );
}
