import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Crosshair } from "lucide-react";
import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { TimeSeriesChart } from "@/components/Chart";
import { BookmarkButton, EmptyState, ErrorState, ExternalLink, LoadingRows, Metrics, Section, SourceLabel, TimeAgo, WatchButton } from "@/components/common";
import { Badge } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { methodLabel } from "@/lib/labels";
import type { ClusterDetail } from "@/lib/types";
import { Momentum } from "./PainPointsPage";

export default function PainPointDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["pain-point", id], queryFn: () => api<ClusterDetail>(`/pain-points/${id}`) });
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: () => api<{ items: { id: number; kind: string; target_id: number | null }[] }>("/watchlist") });
  useEffect(() => {
    if (query.data?.redirect_to) navigate(`/pain-points/${query.data.redirect_to}`, { replace: true });
  }, [query.data, navigate]);

  if (query.isLoading) return <LoadingRows rows={8} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const c = query.data!;
  if (c.redirect_to) return <LoadingRows rows={2} label="這個群組已合併，正在前往新的群組…" />;
  const watchId = watch.data?.items.find((w) => w.kind === "pain_cluster" && w.target_id === c.id)?.id ?? null;

  return (
    <div>
      <div className="border-b border-border px-4 py-3 md:px-6">
        <Link to="/pain-points" className="inline-flex items-center gap-1 text-[13px] text-fg-2 hover:text-fg">
          <ArrowLeft size={14} aria-hidden /> 痛點
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 max-w-3xl">
            <h1 className="flex items-start gap-2 text-[20px] leading-7 font-semibold break-words">
              <Crosshair size={18} className="mt-1 shrink-0 text-fg-2" aria-hidden />
              {c.title}
            </h1>
            {c.description ? <p className="mt-1 text-[13.5px] text-fg-2">{c.description}</p> : null}
            <p className="mt-1 text-[12.5px] text-fg-3">
              標題{c.label_method === "medoid" ? "取自最具代表性的原文句子" : `由 ${methodLabel(c.label_method)} 依引述整理`}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <BookmarkButton type="pain_cluster" id={c.id} active={c.bookmarked} size="md" invalidate={[["pain-point", String(c.id)], ["pain-points"]]} />
            <WatchButton kind="pain_cluster" targetId={c.id} watchId={watchId} label={c.title.slice(0, 120)} />
            {c.opportunity_id ? (
              <Link to={`/opportunities/${c.opportunity_id}`} className="inline-flex h-8 items-center rounded-sm bg-accent px-3 text-[13.5px] font-medium text-on-accent hover:bg-accent-strong">
                查看產品機會
              </Link>
            ) : null}
          </div>
        </div>
      </div>

      <div className="grid gap-6 px-4 py-4 md:px-6 xl:grid-cols-3">
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-2">
          <Section title={`原始證據（${c.mentions.length}）`}>
            <ul className="divide-y divide-border rounded-md border border-border bg-surface">
              {c.mentions.map((m) => (
                <li key={m.pain_point_id} className="px-4 py-3">
                  <blockquote className="border-l-2 border-accent pl-3 text-[13.5px] break-words">「{m.quote}」</blockquote>
                  {m.statement !== m.quote ? <p className="mt-1 text-[13px] text-fg-2">整理：{m.statement}</p> : null}
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
                    <ExternalLink href={m.signal.url} className="text-[12.5px]">
                      {m.signal.author ?? "原文"}
                    </ExternalLink>
                    <SourceLabel sourceKey={m.signal.source?.key} name={m.signal.source?.name} />
                    <TimeAgo iso={m.signal.published_at} />
                    <Metrics metrics={m.signal.metrics} />
                    <span className="text-[12.5px] text-fg-3">擷取方式：{methodLabel(m.method)}</span>
                  </div>
                </li>
              ))}
            </ul>
          </Section>

          <Section title="現有解決方案（候選）">
            {c.existing_solutions.length ? (
              <ul className="divide-y divide-border rounded-md border border-border bg-surface">
                {c.existing_solutions.map((s) => (
                  <li key={s.id} className="flex items-start justify-between gap-3 px-4 py-2.5">
                    <div className="min-w-0">
                      <ExternalLink href={s.url} className="text-[13.5px] break-words">{s.title}</ExternalLink>
                      <div className="mt-0.5 flex gap-3 text-[12.5px] text-fg-3">
                        <span>{s.type_label}</span>
                        <Metrics metrics={s.metrics} />
                      </div>
                    </div>
                    <span className="tabular shrink-0 text-[12.5px] text-fg-2">相似度 {s.similarity?.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="尚未找到相似的現有方案" description="比對範圍僅限已蒐集的新創發表、產品與開源專案；找不到不代表市場上沒有競品。" />
            )}
          </Section>
        </div>

        <aside className="flex min-w-0 flex-col gap-6">
          <Section title="摘要">
            <dl className="grid grid-cols-2 gap-3 rounded-md border border-border bg-surface p-4 text-[13px]">
              <div><dt className="text-fg-2">討論數</dt><dd className="tabular text-[18px] font-semibold">{c.mention_count}</dd></div>
              <div><dt className="text-fg-2">獨立作者</dt><dd className="tabular text-[18px] font-semibold">{c.author_count}</dd></div>
              <div><dt className="text-fg-2">獨立來源</dt><dd className="tabular text-[18px] font-semibold">{c.source_count}</dd></div>
              <div><dt className="text-fg-2">熱度變化</dt><dd><Momentum value={c.momentum} /></dd></div>
              <div><dt className="text-fg-2">首次發現</dt><dd>{formatDate(c.first_seen_at)}</dd></div>
              <div><dt className="text-fg-2">最近出現</dt><dd>{formatDate(c.last_seen_at)}</dd></div>
            </dl>
          </Section>
          <Section title="每週討論數">
            <div className="rounded-md border border-border bg-surface px-2 pt-2">
              <TimeSeriesChart points={c.weekly_counts.map((w) => ({ label: w.week.replace(/^\d{4}-/, ""), value: w.count }))} ariaLabel="最近 12 週每週討論數" height={140} valueSuffix=" 則" />
            </div>
          </Section>
          <Section title="受影響族群與類型">
            <div className="flex flex-wrap gap-1.5">
              {c.audience.length ? c.audience.map((a) => <Badge key={a} tone="info">{a}</Badge>) : <span className="text-[13px] text-fg-3">證據未明確指出受影響族群</span>}
              {c.categories.map((cat) => <Badge key={cat.key}>{cat.label}</Badge>)}
            </div>
            {c.keywords.length > 0 && <p className="mt-2 text-[12.5px] text-fg-3">關鍵詞：{c.keywords.join("、")}</p>}
          </Section>
          <Section title="尚未被解決的部分">
            <p className="text-[13px] text-fg-2">{c.unsolved ?? "尚未分析。啟用 AI Provider 後，每日分析會依引述整理現有方案未解決的部分。"}</p>
          </Section>
        </aside>
      </div>
    </div>
  );
}
