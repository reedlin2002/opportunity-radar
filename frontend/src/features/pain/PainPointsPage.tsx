import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Crosshair } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { EmptyState, ErrorState, LoadingRows, PageHeader, Sparkline, TimeAgo } from "@/components/common";
import { Badge, Button, Input, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { formatNumber, formatPercent } from "@/lib/format";
import type { Cluster, Paged } from "@/lib/types";
import { cn, useDebounced, useUrlState } from "@/lib/utils";

const CATEGORIES: Record<string, string> = {
  repetitive_work: "重複性工作",
  missing_features: "功能不足",
  too_expensive: "價格過高",
  too_complex: "流程過於複雜",
  offline_support: "缺少離線支援",
  privacy: "資料隱私",
  localization: "在地化不足",
  underserved_group: "特定族群未被服務",
  integration_gap: "缺少整合",
  seeking_alternative: "尋找替代方案",
};

export function Momentum({ value }: { value: number | null }) {
  if (value === null) return <span className="text-[12.5px] text-fg-3" title="觀察期不足 14 天">觀察中</span>;
  const tone = value > 0.2 ? "text-success" : value < -0.2 ? "text-fg-3" : "text-fg-2";
  return <span className={cn("tabular text-[12.5px]", tone)}>{value > 0 ? "+" : ""}{formatPercent(value)}</span>;
}

export default function PainPointsPage() {
  const [f, setF] = useUrlState({ q: "", category: "", sort: "mentions", min: "2", page: "1" });
  const [search, setSearch] = useState(f.q);
  const debounced = useDebounced(search, 300);
  useEffect(() => {
    if (debounced !== f.q) setF({ q: debounced });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);
  const page = Number(f.page) || 1;
  const query = useQuery({
    queryKey: ["pain-points", f.q, f.category, f.sort, f.min, page],
    queryFn: () => api<Paged<Cluster>>(`/pain-points${qs({ q: f.q, category: f.category, sort: f.sort, min_mentions: f.min, page, page_size: 50 })}`),
    placeholderData: (prev) => prev,
  });
  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / 50));

  return (
    <div>
      <PageHeader
        icon={Crosshair}
        title="痛點"
        description="從公開討論、Issue 與功能請求擷取的問題，依語意聚類。每一則都附原文逐字引述；AI 推測不會被當成使用者需求。"
      />
      <form role="search" className="flex flex-wrap items-end gap-2 border-b border-border px-4 py-2.5 md:px-6" onSubmit={(e) => e.preventDefault()}>
        <div className="min-w-[200px] flex-1">
          <label htmlFor="pain-search" className="sr-only">搜尋痛點</label>
          <Input id="pain-search" type="search" autoComplete="off" placeholder="搜尋痛點描述或關鍵字…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <label htmlFor="pain-cat" className="sr-only">痛點類型</label>
        <Select id="pain-cat" value={f.category} onChange={(e) => setF({ category: e.target.value })}>
          <option value="">全部類型</option>
          {Object.entries(CATEGORIES).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </Select>
        <label htmlFor="pain-min" className="sr-only">最少討論數</label>
        <Select id="pain-min" value={f.min} onChange={(e) => setF({ min: e.target.value })}>
          <option value="1">包含單則討論</option>
          <option value="2">2 則以上</option>
          <option value="3">3 則以上</option>
          <option value="5">5 則以上</option>
        </Select>
        <label htmlFor="pain-sort" className="sr-only">排序</label>
        <Select id="pain-sort" value={f.sort} onChange={(e) => setF({ sort: e.target.value })}>
          <option value="mentions">討論數</option>
          <option value="sources">獨立來源數</option>
          <option value="recent">最近出現</option>
          <option value="momentum">熱度變化</option>
        </Select>
      </form>
      <p className="px-4 py-2 text-[12.5px] text-fg-2 md:px-6" aria-live="polite">
        {query.data ? `共 ${formatNumber(query.data.total)} 個痛點群組` : "載入中…"}
      </p>
      {query.isLoading ? (
        <LoadingRows rows={8} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          icon={Crosshair}
          title={f.q || f.category ? "沒有符合條件的痛點" : "還沒有重複出現的痛點"}
          description={f.min !== "1" ? "目前只顯示 2 則以上討論的群組，可改為「包含單則討論」查看全部。" : "同步更多資料後，相似的問題會被自動歸在一起。"}
          action={f.min !== "1" ? <Button size="sm" onClick={() => setF({ min: "1" })}>包含單則討論</Button> : undefined}
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[880px] text-left text-[13.5px]">
            <caption className="sr-only">痛點群組，依{f.sort === "mentions" ? "討論數" : "選擇的方式"}排序</caption>
            <thead className="border-y border-border bg-surface text-[12.5px] text-fg-2">
              <tr>
                <th scope="col" className="px-3 py-2 pl-4 font-medium md:pl-6">問題</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">討論</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">獨立作者</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">來源</th>
                <th scope="col" className="px-3 py-2 font-medium">期間</th>
                <th scope="col" className="px-3 py-2 font-medium">12 週趨勢</th>
                <th scope="col" className="px-3 py-2 font-medium">變化</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {query.data.items.map((c) => (
                <tr key={c.id} className="hover:bg-row-hover">
                  <td className="max-w-[520px] px-3 py-2.5 pl-4 align-top md:pl-6">
                    <Link to={`/pain-points/${c.id}`} className="line-clamp-2 font-medium break-words hover:text-accent">
                      {c.title}
                    </Link>
                    {c.sample_quote && c.sample_quote !== c.title ? (
                      <p className="mt-0.5 line-clamp-1 text-[12.5px] break-words text-fg-2">
                        <span className="sr-only">代表引述：</span>「{c.sample_quote}」
                      </p>
                    ) : null}
                    <div className="mt-1 flex flex-wrap items-center gap-1">
                      {c.source_count >= 2 && <Badge tone="accent">跨 {c.source_count} 個來源</Badge>}
                      {c.categories.map((cat) => (
                        <Badge key={cat.key}>{cat.label}</Badge>
                      ))}
                      {c.audience.slice(0, 2).map((a) => (
                        <Badge key={a} tone="info">{a}</Badge>
                      ))}
                      {c.opportunity_id && (
                        <Link to={`/opportunities/${c.opportunity_id}`} className="text-[12.5px] text-accent hover:underline">
                          已形成機會
                        </Link>
                      )}
                    </div>
                  </td>
                  <td className="tabular px-3 py-2.5 text-right align-top">{c.mention_count}</td>
                  <td className="tabular px-3 py-2.5 text-right align-top">{c.author_count}</td>
                  <td className="tabular px-3 py-2.5 text-right align-top">{c.source_count}</td>
                  <td className="px-3 py-2.5 align-top whitespace-nowrap">
                    <span className="sr-only">首次出現</span>
                    <TimeAgo iso={c.first_seen_at} />
                    <span aria-hidden className="px-1 text-fg-3">–</span>
                    <span className="sr-only">最近出現</span>
                    <TimeAgo iso={c.last_seen_at} />
                  </td>
                  <td className="px-3 py-2.5 align-top">
                    <Sparkline values={c.weekly_counts.map((w) => w.count)} label={`最近 12 週每週討論數：${c.weekly_counts.map((w) => w.count).join("、")}`} />
                  </td>
                  <td className="px-3 py-2.5 align-top">
                    <Momentum value={c.momentum} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <nav aria-label="分頁" className="flex items-center justify-between border-t border-border px-4 py-2 md:px-6">
            <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setF({ page: String(page - 1) })}>
              <ChevronLeft size={14} aria-hidden /> 上一頁
            </Button>
            <span className="tabular text-[12.5px] text-fg-2">第 {page} / {totalPages} 頁</span>
            <Button size="sm" variant="ghost" disabled={page >= totalPages} onClick={() => setF({ page: String(page + 1) })}>
              下一頁 <ChevronRight size={14} aria-hidden />
            </Button>
          </nav>
        </div>
      )}
    </div>
  );
}
