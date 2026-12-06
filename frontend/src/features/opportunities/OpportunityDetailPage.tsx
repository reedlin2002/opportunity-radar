import * as Tabs from "@radix-ui/react-tabs";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Download, NotebookPen, Radar, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";
import { TimeSeriesChart } from "@/components/Chart";
import { BookmarkButton, ConfidenceMeter, EmptyState, ErrorState, EvidenceTrace, ExternalLink, LoadingRows, Metrics, ScoreBar, Section, SourceLabel, TimeAgo, WatchButton } from "@/components/common";
import { Badge, Button, Field, IconButton, Input, Select, Textarea } from "@/components/ui";
import { api, download } from "@/lib/api";
import { formatDate, formatDateTime, formatPercent, formatShortDate } from "@/lib/format";
import { ASSESSMENT_LABELS, CONFIDENCE_LABELS, EVIDENCE_KINDS, MATURITY_LABELS, SOURCE_LABELS, TECH_KIND_LABELS, VALIDATION_STATUSES, VALUE_LABELS, WORKSPACE_STATUSES, methodLabel } from "@/lib/labels";
import type { Confidence, Note, OpportunityDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

const NOT_ANALYZED = "尚未分析：目前以規則模式運作。啟用 AI Provider 後按「重新分析」，或在研究筆記補充。";

const VERDICT: Record<Confidence, string> = {
  insufficient: "證據不足：需求討論少於 2 則，先觀察或補充研究，不建議據此開發。",
  low: "初步線索：需求證據有限，先驗證問題是否普遍，再投入開發。",
  medium: "值得研究：多位使用者提出這個問題，仍需驗證付費意願與現有方案。",
  high: "證據充分：多個來源持續提出這個問題，可以進入方案設計與驗證。",
};

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-[13px] font-semibold text-fg-2">{title}</h3>
      <div className="text-[13.5px] break-words">{children}</div>
    </div>
  );
}

function daysBetween(a: string | null, b: string | null): number | null {
  if (!a || !b) return null;
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 86400_000);
}

/** The first thing to read: what the evidence supports, how independent it is, and what to doubt. */
function CoreConclusion({ o }: { o: OpportunityDetail }) {
  const ev = o.evidence_summary;
  const demand = o.evidence.filter((e) => e.kind === "demand");
  const quote = demand.find((e) => e.quote) ?? demand[0];
  const span = daysBetween(ev?.first_evidence_at ?? null, ev?.last_evidence_at ?? null);
  const caveats: string[] = [];
  if (ev && ev.demand_mentions >= 2 && span !== null && span <= 1) caveats.push("所有需求證據都在 1 天內出現，可能是同一場討論，而不是反覆出現的需求。");
  if (ev && ev.independent_sources === 1 && ev.demand_mentions > 0) caveats.push(`需求證據只來自 ${SOURCE_LABELS[ev.demand_sources[0]] ?? ev.demand_sources[0]} 一個來源，可能只反映特定社群。`);
  if (o.score_total !== null && o.score_total >= 55 && (o.evidence_confidence === "low" || o.evidence_confidence === "insufficient"))
    caveats.push("分數偏高主要來自其他維度；需求證據偏少，請把它當作待驗證的線索。");
  if (o.narrative_method.startsWith("llm")) caveats.push("問題敘述與 MVP 等欄位由 AI 依引用證據草擬，屬於推論，需要驗證。");
  return (
    <section aria-labelledby="core-conclusion" className="border-b border-border px-4 py-3 md:px-6">
      <h2 id="core-conclusion" className="text-[12.5px] font-medium text-fg-2">核心結論</h2>
      <p className="mt-1 flex items-start gap-2 text-[15px] leading-6 font-medium">
        <ConfidenceMeter value={o.evidence_confidence} showLabel={false} />
        <span>{VERDICT[o.evidence_confidence]}</span>
      </p>
      {ev ? (
        <p className="tabular mt-1 text-[13px] text-fg-2">
          需求證據 {ev.demand_mentions} 則，來自 {ev.independent_authors} 位獨立作者、{ev.independent_sources} 個來源
          {ev.demand_sources.length ? `（${ev.demand_sources.map((s) => SOURCE_LABELS[s] ?? s).join("、")}）` : ""}
          {ev.first_evidence_at ? `；證據期間 ${formatDate(ev.first_evidence_at)} 至 ${formatDate(ev.last_evidence_at)}` : ""}。
        </p>
      ) : null}
      {quote ? (
        <blockquote className="mt-2 max-w-4xl border-l-2 border-accent pl-3 text-[13.5px] break-words">
          「{quote.quote ?? quote.signal.title}」
          <span className="ml-1 inline-flex flex-wrap items-center gap-x-2 text-[12.5px] text-fg-3">
            <ExternalLink href={quote.signal.url}>{quote.signal.author ?? "原文"}</ExternalLink>
            <SourceLabel sourceKey={quote.signal.source?.key} name={quote.signal.source?.name} />
            <TimeAgo iso={quote.signal.published_at ?? quote.signal.fetched_at} />
          </span>
        </blockquote>
      ) : null}
      {caveats.length ? (
        <ul className="mt-2 flex flex-col gap-1">
          {caveats.map((c) => (
            <li key={c} className="flex items-start gap-1.5 text-[13px] text-fg-2">
              <AlertTriangle size={14} className="mt-0.5 shrink-0 text-warning" aria-hidden />
              <span>{c}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

/** Compact rule-based assessments: known values with their reason, unknown ones folded into one line. */
function Assessments({ o }: { o: OpportunityDetail }) {
  const entries = Object.entries(ASSESSMENT_LABELS).map(([key, label]) => [key, label, o.assessments[key]] as const).filter(([, , a]) => a);
  const known = entries.filter(([, , a]) => a!.value !== "unknown");
  const unknown = entries.filter(([, , a]) => a!.value === "unknown");
  return (
    <Section title="額外評估（規則推估）" id="assessments">
      <dl className="divide-y divide-border rounded-md border border-border bg-surface">
        {known.map(([key, label, a]) => (
          <div key={key} className="px-3 py-2">
            <dt className="flex items-center justify-between gap-2 text-[13px]">
              <span>{label}</span>
              <Badge tone={a!.value === "yes" || a!.value === "low" ? "success" : a!.value === "no" || a!.value === "high" ? "warning" : "neutral"}>{VALUE_LABELS[a!.value] ?? a!.value}</Badge>
            </dt>
            <dd className="mt-0.5 line-clamp-2 text-[12.5px] text-fg-2" title={a!.rationale}>{a!.rationale}</dd>
          </div>
        ))}
        {unknown.length > 0 && (
          <div className="px-3 py-2 text-[12.5px] text-fg-2">
            <dt className="sr-only">未知</dt>
            <dd>證據不足以判斷：{unknown.map(([, label]) => label).join("、")}</dd>
          </div>
        )}
      </dl>
    </Section>
  );
}

function NotesPanel({ opp }: { opp: OpportunityDetail }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<{ kind: Note["kind"]; title: string; body: string }>({ kind: "note", title: "", body: "" });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["opportunity", String(opp.id)] });
  const add = useMutation({
    mutationFn: () => api<Note>(`/opportunities/${opp.id}/notes`, { method: "POST", json: draft }),
    onSuccess: () => {
      toast.success("已新增研究筆記");
      setDraft({ kind: "note", title: "", body: "" });
      refresh();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api(`/notes/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("已刪除筆記");
      refresh();
    },
  });
  const kinds: Record<Note["kind"], string> = { note: "研究筆記", validation: "驗證結果", competitor: "競品分析", idea: "開發構想" };
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form
        className="flex flex-col gap-3 rounded-md border border-border bg-surface p-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.title.trim()) add.mutate();
        }}
      >
        <h3 className="text-[14px] font-semibold">新增筆記</h3>
        <Field label="類型" htmlFor="note-kind">
          <Select id="note-kind" value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value as Note["kind"] })}>
            {Object.entries(kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="標題" htmlFor="note-title">
          <Input id="note-title" name="note-title" autoComplete="off" required value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} placeholder="例如：訪談 3 位使用者的結果…" />
        </Field>
        <Field label="內容（Markdown）" htmlFor="note-body">
          <Textarea id="note-body" rows={6} value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
        </Field>
        <div className="flex justify-end">
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!draft.title.trim()}>
            新增筆記
          </Button>
        </div>
      </form>
      <div className="flex flex-col gap-3">
        {opp.notes.length ? (
          opp.notes.map((n) => (
            <article key={n.id} className="rounded-md border border-border bg-surface p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <Badge>{kinds[n.kind]}</Badge>
                  <h4 className="mt-1 text-[14px] font-semibold break-words">{n.title}</h4>
                </div>
                <IconButton label="刪除筆記" size="sm" onClick={() => { if (window.confirm("確定刪除這則筆記？刪除後無法復原。")) remove.mutate(n.id); }}>
                  <Trash2 size={15} aria-hidden />
                </IconButton>
              </div>
              <p className="mt-2 text-[13.5px] whitespace-pre-wrap break-words text-fg-2">{n.body || "（無內容）"}</p>
              <p className="mt-2 text-[12.5px] text-fg-3">{formatDateTime(n.created_at)}</p>
            </article>
          ))
        ) : (
          <EmptyState icon={NotebookPen} title="還沒有研究筆記" description="記錄訪談、驗證結果與競品觀察，會一併匯出到 Product Brief。" />
        )}
      </div>
    </div>
  );
}

export default function OpportunityDetailPage() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["opportunity", id], queryFn: () => api<OpportunityDetail>(`/opportunities/${id}`) });
  const update = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<OpportunityDetail>(`/opportunities/${id}`, { method: "PATCH", json: body }),
    onSuccess: (data) => {
      queryClient.setQueryData(["opportunity", id], data);
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["workspace"] });
      toast.success("已更新狀態");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const analyze = useMutation({
    mutationFn: () => api<{ result: { ai_used: boolean; ai_enabled: boolean }; opportunity: OpportunityDetail }>(`/opportunities/${id}/analyze`, { method: "POST" }),
    onSuccess: (data) => {
      queryClient.setQueryData(["opportunity", id], data.opportunity);
      toast.success(data.result.ai_used ? "已用 AI 重新分析並更新敘述" : data.result.ai_enabled ? "已重新計算證據與分數（AI 未產生新敘述）" : "已重新計算證據與分數（規則模式）");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const exportBrief = useMutation({
    mutationFn: () => download(`/opportunities/${id}/brief.md`, `radar-brief-${id}.md`),
    onSuccess: () => toast.success("已匯出 Product Brief"),
    onError: (e: Error) => toast.error(e.message),
  });

  if (query.isLoading) return <LoadingRows rows={10} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const o = query.data!;
  const ai = o.narrative_method.startsWith("llm");
  const groups = { demand: o.evidence.filter((e) => e.kind === "demand"), competition: o.evidence.filter((e) => e.kind === "competition"), feasibility: o.evidence.filter((e) => e.kind === "feasibility") };
  const evidenceById = new Map(o.evidence.map((e) => [e.signal.id, e]));
  const demandRationale = o.score?.dimensions.find((d) => d.key === "demand_evidence")?.rationale;
  const notAnalyzed = [
    !o.differentiation && "差異化",
    !o.business_model && "商業模式",
    !o.mvp_scope.length && "MVP 範圍",
  ].filter(Boolean) as string[];
  const sectionLinks = [
    ["ov-problem", "問題與需求"],
    ["ov-solutions", "現有方案"],
    ["ov-feasibility", "解法與可行性"],
    ["ov-business", "商業與風險"],
    ["assessments", "額外評估"],
  ];

  return (
    <div>
      <div className="border-b border-border px-4 py-3 md:px-6">
        <Link to="/opportunities" className="inline-flex items-center gap-1 text-[13px] text-fg-2 hover:text-fg">
          <ArrowLeft size={14} aria-hidden /> 產品機會
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 max-w-3xl">
            <h1 className="flex items-start gap-2 text-[20px] leading-7 font-semibold break-words">
              <Radar size={18} className="mt-1 shrink-0 text-fg-2" aria-hidden />
              {o.name}
            </h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-fg-3">
              <span>首次發現 {formatDate(o.first_seen_at)}</span>
              <span>最近證據 <TimeAgo iso={o.last_evidence_at} /></span>
              <span>敘述：{methodLabel(o.narrative_method)}</span>
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <BookmarkButton type="opportunity" id={o.id} active={o.bookmarked} size="md" invalidate={[["opportunity", String(o.id)], ["opportunities"]]} />
            <WatchButton kind="opportunity" targetId={o.id} watchId={o.watch_id} label={o.name.slice(0, 120)} />
            <label htmlFor="ws-status" className="sr-only">工作區狀態</label>
            <Select
              id="ws-status"
              value={o.workspace_status ?? ""}
              onChange={(e) => update.mutate(e.target.value ? { workspace_status: e.target.value } : { clear_workspace: true })}
              aria-label="工作區狀態"
            >
              <option value="">加入工作區…</option>
              {WORKSPACE_STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </Select>
            <Button onClick={() => analyze.mutate()} loading={analyze.isPending}>
              <Sparkles size={14} aria-hidden /> 重新分析
            </Button>
            <Button variant="primary" onClick={() => exportBrief.mutate()} loading={exportBrief.isPending}>
              <Download size={14} aria-hidden /> 匯出 Product Brief
            </Button>
          </div>
        </div>
      </div>

      <CoreConclusion o={o} />

      <div className="grid gap-px border-b border-border bg-border sm:grid-cols-2 xl:grid-cols-4">
        <div className="bg-surface px-4 py-3 md:px-6">
          <p className="text-[12.5px] text-fg-2">證據可信度</p>
          <div className="mt-1"><ConfidenceMeter value={o.evidence_confidence} /></div>
          <p className="mt-1 line-clamp-2 text-[12px] text-fg-3" title={demandRationale}>{demandRationale ?? "尚未評分"}</p>
        </div>
        <div className="bg-surface px-4 py-3">
          <p className="text-[12.5px] text-fg-2">機會分數</p>
          <div className="mt-1"><ScoreBar score={o.score_total} /></div>
          <p className="mt-1 text-[12px] text-fg-3">研究優先順序（維度覆蓋率 {formatPercent(o.score_coverage)}），不代表成功機率</p>
        </div>
        <div className="bg-surface px-4 py-3">
          <p className="text-[12.5px] text-fg-2">證據</p>
          <p className="tabular mt-1 text-[13.5px]">需求 {o.counts.demand}、競品 {o.counts.competition}、技術 {o.counts.feasibility}</p>
          <EvidenceTrace points={o.trace} width={220} />
        </div>
        <div className="bg-surface px-4 py-3">
          <label htmlFor="val-status" className="text-[12.5px] text-fg-2">驗證狀態</label>
          <Select id="val-status" className="mt-1 w-full" value={o.validation_status} onChange={(e) => update.mutate({ validation_status: e.target.value })}>
            {Object.entries(VALIDATION_STATUSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </div>
      </div>

      <Tabs.Root defaultValue="overview" className="px-4 py-4 md:px-6">
        <Tabs.List aria-label="機會內容" className="mb-4 flex gap-1 overflow-x-auto border-b border-border">
          {[
            ["overview", "概覽"],
            ["score", "評分"],
            ["evidence", `證據（${o.evidence.length}）`],
            ["history", "歷史"],
            ["notes", `研究筆記（${o.notes.length}）`],
          ].map(([value, label]) => (
            <Tabs.Trigger
              key={value}
              value={value}
              className="-mb-px cursor-pointer border-b-2 border-transparent px-3 py-2 text-[13.5px] whitespace-nowrap text-fg-2 hover:text-fg data-[state=active]:border-accent data-[state=active]:text-fg"
            >
              {label}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        <Tabs.Content value="overview" className="grid gap-6 xl:grid-cols-3">
          <div className="flex min-w-0 flex-col gap-5 xl:col-span-2">
            <nav aria-label="概覽段落" className="flex flex-wrap gap-1">
              {sectionLinks.map(([href, label]) => (
                <a key={href} href={`#${href}`} className="inline-flex min-h-7 items-center rounded-sm border border-border px-2 text-[12.5px] text-fg-2 hover:bg-row-hover hover:text-fg pointer-coarse:min-h-11">
                  {label}
                </a>
              ))}
            </nav>
            <section id="ov-problem" aria-labelledby="ov-problem-title" className="flex scroll-mt-4 flex-col gap-4">
              <h2 id="ov-problem-title" className="text-[14px] font-semibold">問題與需求</h2>
              <Block title="問題">
                <blockquote className="border-l-2 border-accent pl-3">{o.problem_statement || "—"}</blockquote>
              </Block>
              <div className="grid gap-4 md:grid-cols-2">
                <Block title="目標使用者">{o.target_audience.length ? o.target_audience.join("、") : <span className="text-fg-2">未知（證據未明確指出受影響族群）</span>}</Block>
                <Block title="市場需求">{o.market_demand || "—"}</Block>
              </div>
              <Block title={`摘要${ai ? "（AI 草擬，附引用）" : "（規則產生）"}`}>{o.summary || "—"}</Block>
            </section>
            <section id="ov-solutions" aria-labelledby="ov-solutions-title" className="flex scroll-mt-4 flex-col gap-4">
            <h2 id="ov-solutions-title" className="sr-only">現有方案</h2>
            <Block title="現有方案與競品">
              {o.existing_solutions.length ? (
                <ul className="flex flex-col gap-1">
                  {o.existing_solutions.map((s) => (
                    <li key={s.signal_id} className="flex flex-wrap items-center gap-2">
                      <ExternalLink href={s.url}>{s.name}</ExternalLink>
                      <SourceLabel sourceKey={s.source} />
                      <span className="tabular text-[12.5px] text-fg-3">相似度 {s.similarity?.toFixed(2)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <span className="text-fg-2">尚未在已蒐集的資料中找到相似方案；這不代表市場上沒有競品。</span>
              )}
            </Block>
            </section>
            <section id="ov-feasibility" aria-labelledby="ov-feasibility-title" className="flex scroll-mt-4 flex-col gap-4">
            <h2 id="ov-feasibility-title" className="text-[14px] font-semibold">解法與可行性</h2>
            {o.differentiation ? <Block title="差異化">{o.differentiation}</Block> : null}
            <Block title="技術可行性">{o.technical_feasibility ?? "—"}</Block>
            <Block title="開源資源">
              {o.oss_resources.length ? (
                <ul className="flex flex-col gap-1">
                  {o.oss_resources.map((r) => (
                    <li key={r.signal_id} className="flex flex-wrap items-center gap-2">
                      <ExternalLink href={r.url}><span className={r.kind !== "paper" ? "font-mono text-[12.5px]" : undefined}>{r.name}</span></ExternalLink>
                      <Badge>{TECH_KIND_LABELS[r.kind] ?? r.kind}</Badge>
                      <span className="text-[12.5px] text-fg-3">授權 {r.license ?? "未標示"}，{MATURITY_LABELS[r.maturity ?? "unknown"]}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <span className="text-fg-2">尚未找到相關開源專案、模型或論文。</span>
              )}
            </Block>
            {o.suggested_technology.length > 0 && <Block title="建議技術方向">{o.suggested_technology.join("、")}</Block>}
            </section>
            <details id="ov-business" open={!notAnalyzed.length || ai} className="group scroll-mt-4 rounded-md border border-border bg-surface">
              <summary className="flex cursor-pointer items-center justify-between gap-2 px-3 py-2 text-[14px] font-semibold">
                <span>商業模式、MVP 與風險</span>
                <span className="text-[12.5px] font-normal text-fg-3">{notAnalyzed.length ? `${notAnalyzed.join("、")}尚未分析` : "展開或收合"}</span>
              </summary>
              <div className="flex flex-col gap-4 border-t border-border px-3 py-3">
                {notAnalyzed.length ? <p className="text-[13px] text-fg-2">{NOT_ANALYZED}</p> : null}
                {o.business_model ? <Block title="潛在商業模式">{o.business_model}</Block> : null}
                {o.mvp_scope.length ? (
                  <Block title="MVP 範圍（草案）"><ul className="list-disc pl-5">{o.mvp_scope.map((m) => <li key={m}>{m}</li>)}</ul></Block>
                ) : null}
                <Block title="風險">
                  {o.risks.length ? <ul className="list-disc pl-5">{o.risks.map((r) => <li key={r}>{r}</li>)}</ul> : "尚未識別風險。"}
                </Block>
              </div>
            </details>
          </div>
          <aside className="flex min-w-0 flex-col gap-4">
            <Assessments o={o} />
            {o.assessments.validation_steps?.items?.length ? (
              <Section title="驗證步驟（AI 草擬）">
                <ol className="list-decimal pl-5 text-[13.5px]">{o.assessments.validation_steps.items.map((s) => <li key={s}>{s}</li>)}</ol>
              </Section>
            ) : null}
          </aside>
        </Tabs.Content>

        <Tabs.Content value="score" className="flex flex-col gap-6">
          {o.score ? (
            <>
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {o.score.dimensions.map((d) => (
                  <article key={d.key} className="flex flex-col gap-2 rounded-md border border-border bg-surface p-4">
                    <header className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-[14px] font-semibold">{d.label}</h3>
                        <p className="tabular text-[12px] text-fg-3">權重 {o.score!.weights[d.key]}%</p>
                      </div>
                      <ScoreBar score={d.score} />
                    </header>
                    <ConfidenceMeter value={d.confidence} />
                    <p className="text-[13px] text-fg-2">{d.rationale}</p>
                    {d.evidence_ids.length > 0 && (
                      <ul className="flex flex-col gap-1 text-[12.5px]">
                        {d.evidence_ids.map((sid) => {
                          const ev = evidenceById.get(sid);
                          return (
                            <li key={sid} className="min-w-0">
                              <ExternalLink href={ev?.signal.url} truncate>{ev?.signal.title ?? `訊號 #${sid}`}</ExternalLink>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                    <details className="text-[12.5px] text-fg-3">
                      <summary className="cursor-pointer">計算輸入</summary>
                      <pre className="mt-1 font-mono text-[12px] whitespace-pre-wrap">{JSON.stringify(d.inputs, null, 1)}</pre>
                    </details>
                  </article>
                ))}
              </div>
              <p className="text-[12.5px] text-fg-3">
                最後計算 {formatDateTime(o.score.created_at)}（評分版本 {o.score.version}）。總分只平均有證據的維度；需求證據不足或覆蓋率低於 50% 時不給總分。權重可在設定頁調整。
              </p>
              <Section title="分數歷史">
                <div className="rounded-md border border-border bg-surface px-2 pt-2">
                  <TimeSeriesChart kind="line" points={o.score_history.map((h) => ({ label: formatShortDate(h.created_at), value: h.total === null ? null : Math.round(h.total), detail: `可信度：${CONFIDENCE_LABELS[h.confidence]}` }))} ariaLabel="機會分數的歷史變化" height={150} />
                </div>
              </Section>
            </>
          ) : (
            <EmptyState title="尚未評分" />
          )}
        </Tabs.Content>

        <Tabs.Content value="evidence" className="flex flex-col gap-6">
          {(Object.keys(groups) as (keyof typeof groups)[]).map((kind) => (
            <Section key={kind} title={`${EVIDENCE_KINDS[kind]}證據（${groups[kind].length}）`}>
              {groups[kind].length ? (
                <ul className="divide-y divide-border rounded-md border border-border bg-surface">
                  {groups[kind].map((e) => (
                    <li key={e.id} className="px-4 py-3">
                      {e.quote ? <blockquote className="mb-1 border-l-2 border-accent pl-3 text-[13.5px] break-words">「{e.quote}」</blockquote> : null}
                      <ExternalLink href={e.signal.url} className="text-[13.5px] break-words">{e.signal.title}</ExternalLink>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span className="text-[12.5px] text-fg-2">{e.signal.type_label}</span>
                        <SourceLabel sourceKey={e.signal.source?.key} name={e.signal.source?.name} />
                        <span className="text-[12.5px] text-fg-3">{e.signal.author ?? ""}</span>
                        <TimeAgo iso={e.signal.published_at ?? e.signal.fetched_at} />
                        <Metrics metrics={e.signal.metrics} />
                        {e.similarity !== null && <span className="tabular text-[12.5px] text-fg-3">相似度 {e.similarity.toFixed(2)}</span>}
                        <span className="text-[12.5px] text-fg-3">加入於 {formatDate(e.added_at)}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="rounded-md border border-border bg-surface px-4 py-6 text-center text-[13px] text-fg-3">沒有這類證據。</p>
              )}
            </Section>
          ))}
        </Tabs.Content>

        <Tabs.Content value="history">
          <ol className="relative ml-2 border-l border-border">
            {o.history.map((h) => (
              <li key={h.id} className="relative pb-4 pl-5">
                <span aria-hidden className={cn("absolute top-1.5 -left-[5px] size-2.5 rounded-full border-2 border-bg", h.event_type === "created" ? "bg-accent" : h.event_type === "score_changed" ? "bg-info" : "bg-border-strong")} />
                <p className="text-[13.5px]">{h.summary}</p>
                <p className="text-[12.5px] text-fg-3">{formatDateTime(h.created_at)}</p>
              </li>
            ))}
          </ol>
        </Tabs.Content>

        <Tabs.Content value="notes">
          <NotesPanel opp={o} />
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
