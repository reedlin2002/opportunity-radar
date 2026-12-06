import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ChevronRight, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { BookmarkButton, ErrorState, ExternalLink, LoadingRows, Metrics, SourceLabel, TimeAgo } from "@/components/common";
import { Badge, IconButton } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, formatPercent, metricSummary } from "@/lib/format";
import { EVIDENCE_KINDS, REGION_LABELS, methodLabel } from "@/lib/labels";
import type { SignalDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[88px_1fr] gap-2 py-1 text-[13px]">
      <dt className="text-fg-2">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  );
}

export function SignalInspector({ id, onClose, onSelect }: { id: number; onClose?: () => void; onSelect?: (id: number) => void }) {
  const query = useQuery({ queryKey: ["signal", id], queryFn: () => api<SignalDetail>(`/signals/${id}`) });
  const [expanded, setExpanded] = useState(false);
  if (query.isLoading) return <LoadingRows rows={5} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const s = query.data!;
  return (
    <article aria-labelledby={`signal-title-${s.id}`} className="flex flex-col">
      <header className="flex items-start gap-2 border-b border-border px-4 py-3">
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-1.5">
            <Badge tone="accent">{s.type_label}</Badge>
            <SourceLabel sourceKey={s.source?.key} name={s.source?.name} />
            {s.region === "taiwan" && <Badge>台灣</Badge>}
            {s.duplicate_of_id && <Badge tone="warning">重複訊號</Badge>}
          </div>
          <h2 id={`signal-title-${s.id}`} className="text-[15px] leading-6 font-semibold break-words">
            {s.title}
          </h2>
        </div>
        <BookmarkButton type="signal" id={s.id} active={s.bookmarked} invalidate={[["signals"], ["signal", String(s.id)]]} />
        {onClose ? (
          <IconButton label="關閉詳細資料" size="sm" onClick={onClose}>
            <X size={16} aria-hidden />
          </IconButton>
        ) : null}
      </header>

      <div className="flex flex-col gap-5 px-4 py-4">
        {s.injection_flag && (
          <p role="note" className="flex items-start gap-2 rounded-sm border border-warning/40 px-3 py-2 text-[13px] text-warning">
            <AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden />
            這則內容含有疑似對 AI 下指令的文字。Radar 只把它當資料處理，不會送入 LLM 產生敘述。
          </p>
        )}
        {s.pain_point && (
          <section aria-labelledby="pp">
            <h3 id="pp" className="mb-1.5 text-[13px] font-semibold">擷取的痛點</h3>
            <blockquote className="border-l-2 border-accent pl-3 text-[13.5px] break-words">「{s.pain_point.quote}」</blockquote>
            <p className="mt-1 text-[12.5px] text-fg-3">逐字引述自原文（{methodLabel(s.pain_point.method)}）</p>
            {s.pain_point.cluster && (
              <Link to={`/pain-points/${s.pain_point.cluster.id}`} className="mt-2 inline-flex items-center gap-1 text-[13px] text-accent hover:underline">
                所屬痛點群組（{s.pain_point.cluster.mention_count} 則討論）
                <ChevronRight size={14} aria-hidden />
              </Link>
            )}
          </section>
        )}

        <div>
          <ExternalLink href={s.url} className="text-[13.5px] font-medium">
            查看原始來源
          </ExternalLink>
          {s.summary ? (
            <>
              <p className={cn("mt-2 text-[13.5px] whitespace-pre-line break-words text-fg-2", !expanded && "line-clamp-6")}>{s.summary}</p>
              {s.summary.length > 400 && (
                <button type="button" onClick={() => setExpanded((v) => !v)} aria-expanded={expanded} className="mt-1 inline-flex min-h-6 cursor-pointer items-center text-[12.5px] text-accent hover:underline">
                  {expanded ? "收合內容" : "顯示全文"}
                </button>
              )}
            </>
          ) : null}
        </div>

        <dl>
          <Row label="作者">{s.author ?? "未知"}</Row>
          <Row label="發布時間">{formatDateTime(s.published_at)}</Row>
          <Row label="取得時間">{formatDateTime(s.fetched_at)}</Row>
          <Row label="地區">{REGION_LABELS[s.region] ?? s.region}</Row>
          {metricSummary(s.metrics).length > 0 && (
            <Row label="互動">
              <Metrics metrics={s.metrics} />
            </Row>
          )}
          {s.topics.length > 0 && <Row label="主題">{s.topics.join("、")}</Row>}
          {s.industries.length > 0 && <Row label="產業">{s.industries.join("、")}</Row>}
          {s.audience.length > 0 && <Row label="受影響族群">{s.audience.join("、")}</Row>}
        </dl>

        <section aria-labelledby="cls">
          <h3 id="cls" className="mb-1 text-[13px] font-semibold">分類依據</h3>
          <p className="text-[13px] text-fg-2">
            {s.type_label}：{methodLabel(s.classification.method)}，可信度 {formatPercent(s.classification.confidence)}
          </p>
          {s.classification.rationale.length > 0 && (
            <details className="mt-1 text-[13px] text-fg-2">
              <summary className="cursor-pointer text-[12.5px]">判斷理由（{s.classification.rationale.length}）</summary>
              <ul className="mt-1 list-disc pl-5">
                {s.classification.rationale.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </details>
          )}
        </section>

        {s.opportunities.length > 0 && (
          <section aria-labelledby="opps">
            <h3 id="opps" className="mb-1.5 text-[13px] font-semibold">作為證據的產品機會</h3>
            <ul className="flex flex-col gap-1">
              {s.opportunities.map((o) => (
                <li key={`${o.id}-${o.kind}`} className="flex items-center gap-2 text-[13px]">
                  <Badge>{EVIDENCE_KINDS[o.kind] ?? o.kind}</Badge>
                  <Link to={`/opportunities/${o.id}`} className="truncate hover:text-accent">
                    {o.name}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}

        {s.entities.length > 0 && (
          <section aria-labelledby="ents">
            <h3 id="ents" className="mb-1.5 text-[13px] font-semibold">擷取的實體</h3>
            <div className="flex flex-wrap gap-1.5">
              {s.entities.map((e) => (
                <Badge key={e.id} title={e.kind}>
                  <span className={e.kind === "repository" || e.kind === "model" ? "font-mono text-[12px]" : undefined}>{e.name}</span>
                </Badge>
              ))}
            </div>
          </section>
        )}

        {s.similar.length > 0 && (
          <section aria-labelledby="sim">
            <h3 id="sim" className="mb-1.5 text-[13px] font-semibold">語意相近的訊號</h3>
            <ul className="divide-y divide-border rounded-sm border border-border">
              {s.similar.map((x) => (
                <li key={x.id}>
                  <button type="button" onClick={() => onSelect?.(x.id)} className="w-full cursor-pointer px-3 py-2 text-left hover:bg-row-hover">
                    <span className="line-clamp-2 text-[13px] break-words">{x.title}</span>
                    <span className="mt-0.5 flex gap-3 text-[12.5px] text-fg-3">
                      <span>{x.type_label}</span>
                      <SourceLabel sourceKey={x.source?.key} />
                      <span className="tabular">相似度 {x.similarity?.toFixed(2)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {s.duplicates.length > 0 && (
          <section aria-labelledby="dups">
            <h3 id="dups" className="mb-1.5 text-[13px] font-semibold">其他來源的相同內容</h3>
            <ul className="flex flex-col gap-1 text-[13px]">
              {s.duplicates.map((d) => (
                <li key={d.id} className="flex items-center gap-2">
                  <SourceLabel sourceKey={d.source} />
                  <ExternalLink href={d.url} className="truncate">{d.title}</ExternalLink>
                </li>
              ))}
            </ul>
          </section>
        )}

        <details className="rounded-sm border border-border">
          <summary className="cursor-pointer px-3 py-2 text-[13px] font-medium">來源追溯資訊</summary>
          <dl className="border-t border-border px-3 py-2">
            <Row label="外部 ID"><code className="font-mono text-[12px]">{s.raw.external_id}</code></Row>
            <Row label="內容雜湊"><code className="font-mono text-[12px] break-all">{s.raw.content_hash}</code></Row>
            <Row label="正規化網址"><span className="font-mono text-[12px] break-all">{s.raw.canonical_url ?? "—"}</span></Row>
            <Row label="向量模型"><span className="font-mono text-[12px] break-all">{s.raw.embedding_model ?? "—"}</span></Row>
            <Row label="原始取得"><TimeAgo iso={s.raw.fetched_at} /></Row>
          </dl>
          <pre className="max-h-64 overflow-auto border-t border-border bg-sunken px-3 py-2 font-mono text-[12px] whitespace-pre-wrap break-all text-fg-2">
            {JSON.stringify(s.raw.payload, null, 2)}
          </pre>
        </details>
      </div>
    </article>
  );
}
