import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Database, LayoutDashboard, Minus } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { TimeSeriesChart } from "@/components/Chart";
import { ConfidenceMeter, EmptyState, ErrorState, EvidenceTrace, LoadingRows, Metrics, PageHeader, ScoreBar, Section, SourceLabel, StatusPill, TimeAgo } from "@/components/common";
import { api } from "@/lib/api";
import { formatNumber, formatShortDate } from "@/lib/format";
import type { Overview, Signal } from "@/lib/types";
import { cn } from "@/lib/utils";

function Stat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="min-w-0 px-4 py-3">
      <dt className="text-[12.5px] text-fg-2">{label}</dt>
      <dd className="tabular mt-0.5 text-[20px] leading-7 font-semibold">{formatNumber(value)}</dd>
      {hint ? <dd className="text-[12px] text-fg-3">{hint}</dd> : null}
    </div>
  );
}

function SignalList({ items, empty }: { items: Signal[]; empty: string }) {
  if (!items.length) return <p className="px-3 py-6 text-center text-[13px] text-fg-3">{empty}</p>;
  return (
    <ul className="divide-y divide-border">
      {items.map((s) => (
        <li key={s.id} className="px-3 py-2.5">
          <Link to={`/signals?selected=${s.id}`} className="line-clamp-2 text-[13.5px] break-words hover:text-accent">
            {s.title}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="text-[12.5px] text-fg-2">{s.type_label}</span>
            <SourceLabel sourceKey={s.source?.key} name={s.source?.name} />
            <TimeAgo iso={s.published_at ?? s.fetched_at} />
            <Metrics metrics={s.metrics} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function Panel({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("rounded-md border border-border bg-surface", className)}>{children}</div>;
}

export default function OverviewPage() {
  const query = useQuery({ queryKey: ["overview"], queryFn: () => api<Overview>("/overview"), refetchInterval: 60_000 });
  const data = query.data;

  const volume = useMemo(() => {
    if (!data) return [];
    const byDay = new Map<string, { total: number; parts: string[] }>();
    const reference = new Date(data.generated_at).getTime();
    for (let i = 29; i >= 0; i--) {
      const day = new Date(reference - i * 86400_000);
      const key = day.toLocaleDateString("sv-SE");
      byDay.set(key, { total: 0, parts: [] });
    }
    data.volume.forEach((v) => {
      const entry = byDay.get(v.day);
      if (entry) {
        entry.total += v.count;
        entry.parts.push(`${v.source} ${v.count}`);
      }
    });
    return [...byDay.entries()].map(([day, v]) => ({ label: formatShortDate(day), value: v.total, detail: v.parts.join("、") }));
  }, [data]);

  return (
    <div>
      <PageHeader
        icon={LayoutDashboard}
        title="總覽"
        description={
          data?.last_updated ? (
            <>
              最近一次取得資料 <TimeAgo iso={data.last_updated} />。分數代表研究優先順序，不代表商業成功機率。
            </>
          ) : (
            "持續蒐集公開市場訊號，把有證據的痛點整理成可追蹤的產品機會。"
          )
        }
      />
      {query.isLoading ? (
        <LoadingRows rows={10} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : data && data.counts.signals_total === 0 ? (
        <EmptyState
          icon={Database}
          title="還沒有任何市場訊號"
          description="Radar 不使用示範資料。前往資料來源執行第一次同步，後端會從 Hacker News、GitHub、Hugging Face、arXiv 與 iThome 取得真實資料。"
          action={
            <Link to="/sources" className="inline-flex h-8 items-center rounded-sm bg-accent px-3 text-[13.5px] font-medium text-on-accent hover:bg-accent-strong">
              前往資料來源
            </Link>
          }
        />
      ) : data ? (
        <div className="flex flex-col gap-6 px-4 py-4 md:px-6">
          <Panel>
            <dl className="grid grid-cols-2 divide-border sm:grid-cols-4 sm:divide-x xl:grid-cols-7 [&>div]:border-border max-sm:[&>div:nth-child(n+3)]:border-t">
              <Stat label="今日新訊號" value={data.counts.signals_today} />
              <Stat label="7 天新訊號" value={data.counts.signals_7d} />
              <Stat label="7 天新痛點" value={data.counts.pain_points_7d} />
              <Stat label="痛點群組" value={data.counts.clusters} hint="2 則以上討論" />
              <Stat label="產品機會" value={data.counts.opportunities} />
              <Stat label="7 天有新證據的機會" value={data.counts.opportunities_updated_7d} />
              <Stat label="台灣 7 天訊號" value={data.counts.taiwan_7d} />
            </dl>
          </Panel>

          <div className="grid gap-6 xl:grid-cols-3">
            <Section title="值得研究的產品機會" className="xl:col-span-2" actions={<Link to="/opportunities" className="text-[13px] text-fg-2 hover:text-accent">全部機會</Link>}>
              <Panel className="overflow-hidden">
                {data.top_opportunities.length ? (
                  <table className="w-full text-left text-[13.5px]">
                    <caption className="sr-only">依分數排序的前五個產品機會</caption>
                    <thead className="border-b border-border text-[12.5px] text-fg-2">
                      <tr>
                        <th scope="col" className="px-3 py-2 font-medium">機會</th>
                        <th scope="col" className="w-px px-3 py-2 font-medium whitespace-nowrap">分數</th>
                        <th scope="col" className="hidden w-px px-3 py-2 font-medium whitespace-nowrap md:table-cell">可信度</th>
                        <th scope="col" className="hidden w-px px-3 py-2 font-medium whitespace-nowrap lg:table-cell">證據時間軸（90 天）</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {data.top_opportunities.map((o) => (
                        <tr key={o.id} className="hover:bg-row-hover">
                          <td className="px-3 py-2.5">
                            <Link to={`/opportunities/${o.id}`} className="line-clamp-2 break-words hover:text-accent">
                              {o.name}
                            </Link>
                            <span className="text-[12.5px] text-fg-3">
                              需求 {o.counts.demand}、競品 {o.counts.competition}、技術 {o.counts.feasibility}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 whitespace-nowrap">
                            <ScoreBar score={o.score_total} compact />
                          </td>
                          <td className="hidden px-3 py-2.5 md:table-cell">
                            <ConfidenceMeter value={o.evidence_confidence} />
                          </td>
                          <td className="hidden px-3 py-2.5 lg:table-cell">
                            <EvidenceTrace points={o.trace} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="px-3 py-8 text-center text-[13px] text-fg-3">
                    還沒有形成產品機會。同一個問題需要至少 2 位不同作者提出，才會建立機會。
                  </p>
                )}
              </Panel>
            </Section>

            <Section title="資料來源狀態" actions={<Link to="/sources" className="text-[13px] text-fg-2 hover:text-accent">管理</Link>}>
              <Panel>
                <ul className="divide-y divide-border">
                  {data.sources.map((s) => (
                    <li key={s.key} className="flex items-center justify-between gap-3 px-3 py-2">
                      <span className="min-w-0 truncate text-[13.5px]">{s.name}</span>
                      <span className="flex shrink-0 items-center gap-3">
                        <TimeAgo iso={s.last_success_at} />
                        <StatusPill status={s.health} />
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="border-t border-border px-3 pt-2 pb-1">
                  <p className="text-[12.5px] text-fg-2">每日新增訊號（30 天）</p>
                  <TimeSeriesChart points={volume} ariaLabel="最近 30 天每日新增訊號數" height={130} valueSuffix=" 則" />
                </div>
              </Panel>
            </Section>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Section title="新浮現的痛點" actions={<Link to="/pain-points?sort=recent" className="text-[13px] text-fg-2 hover:text-accent">全部痛點</Link>}>
              <Panel>
                {data.new_pain_points.length ? (
                  <ul className="divide-y divide-border">
                    {data.new_pain_points.map((c) => (
                      <li key={c.id} className="px-3 py-2.5">
                        <Link to={`/pain-points/${c.id}`} className="line-clamp-2 text-[13.5px] break-words hover:text-accent">
                          {c.title}
                        </Link>
                        <p className="mt-1 text-[12.5px] text-fg-3">
                          {c.mention_count} 則討論、{c.source_count} 個來源，最近 <TimeAgo iso={c.last_seen_at} />
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="px-3 py-6 text-center text-[13px] text-fg-3">最近 14 天沒有重複出現的痛點。</p>
                )}
              </Panel>
            </Section>

            <Section title="快速成長的技術主題">
              <Panel>
                {data.trending_topics.length ? (
                  <table className="w-full text-[13.5px]">
                    <caption className="sr-only">技術主題在最近 7 天與前 7 天的訊號數</caption>
                    <thead className="border-b border-border text-[12.5px] text-fg-2">
                      <tr>
                        <th scope="col" className="px-3 py-2 text-left font-medium">主題</th>
                        <th scope="col" className="px-3 py-2 text-right font-medium">7 天</th>
                        <th scope="col" className="px-3 py-2 text-right font-medium">變化</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {data.trending_topics.map((t) => (
                        <tr key={t.topic}>
                          <td className="px-3 py-2">
                            <Link to={`/signals?topic=${encodeURIComponent(t.topic)}`} className="hover:text-accent">
                              {t.topic}
                            </Link>
                          </td>
                          <td className="tabular px-3 py-2 text-right">{t.last_7d}</td>
                          <td className="tabular px-3 py-2 text-right">
                            <span className={cn("inline-flex items-center gap-0.5", t.change > 0 ? "text-success" : t.change < 0 ? "text-fg-3" : "text-fg-3")}>
                              {t.change > 0 ? <ArrowUpRight size={13} aria-hidden /> : t.change < 0 ? <ArrowDownRight size={13} aria-hidden /> : <Minus size={13} aria-hidden />}
                              {t.change > 0 ? `+${t.change}` : t.change}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="px-3 py-6 text-center text-[13px] text-fg-3">還沒有足夠的資料計算趨勢。</p>
                )}
              </Panel>
            </Section>

            <Section title="追蹤項目最新變化" actions={<Link to="/watchlist" className="text-[13px] text-fg-2 hover:text-accent">追蹤清單</Link>}>
              <Panel>
                {data.watch_updates.length ? (
                  <ul className="divide-y divide-border">
                    {data.watch_updates.map((a) => (
                      <li key={a.id} className="px-3 py-2.5">
                        <p className="text-[13.5px]">{a.title}</p>
                        <TimeAgo iso={a.created_at} />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="px-3 py-6 text-center text-[13px] text-fg-3">
                    尚未追蹤任何項目。在機會或痛點頁面按「追蹤」，有新證據時會出現在這裡。
                  </p>
                )}
              </Panel>
            </Section>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Section title="新創與募資">
              <Panel>
                <SignalList items={data.startups} empty="還沒有新創發表或募資訊號。" />
              </Panel>
            </Section>
            <Section title="技術動態" actions={<Link to="/technology" className="text-[13px] text-fg-2 hover:text-accent">技術雷達</Link>}>
              <Panel>
                <SignalList items={data.technology} empty="還沒有模型、開源專案或論文訊號。" />
              </Panel>
            </Section>
            <Section title="台灣市場" actions={<Link to="/signals?region=taiwan" className="text-[13px] text-fg-2 hover:text-accent">台灣訊號</Link>}>
              <Panel>
                <SignalList items={data.taiwan} empty="還沒有台灣相關訊號。" />
              </Panel>
            </Section>
          </div>
        </div>
      ) : null}
    </div>
  );
}
