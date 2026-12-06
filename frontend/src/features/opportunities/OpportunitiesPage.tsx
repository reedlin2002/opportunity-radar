import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Radar } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { BookmarkButton, ConfidenceMeter, EmptyState, ErrorState, EvidenceTrace, LoadingRows, PageHeader, ScoreBar, TimeAgo } from "@/components/common";
import { Badge, Button, Input, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { formatNumber, formatPercent } from "@/lib/format";
import { WORKSPACE_STATUSES, methodLabel } from "@/lib/labels";
import type { OpportunitySummary, Paged } from "@/lib/types";
import { useDebounced, useUrlState } from "@/lib/utils";

export default function OpportunitiesPage() {
  const [f, setF] = useUrlState({ q: "", sort: "score", confidence: "any", workspace: "", bookmarked: "", page: "1" });
  const [search, setSearch] = useState(f.q);
  const debounced = useDebounced(search, 300);
  useEffect(() => {
    if (debounced !== f.q) setF({ q: debounced });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);
  const page = Number(f.page) || 1;
  const query = useQuery({
    queryKey: ["opportunities", f.q, f.sort, f.confidence, f.workspace, f.bookmarked, page],
    queryFn: () =>
      api<Paged<OpportunitySummary>>(
        `/opportunities${qs({ q: f.q, sort: f.sort, confidence: f.confidence, workspace: f.workspace === "1", bookmarked: f.bookmarked === "1", page, page_size: 50 })}`,
      ),
    placeholderData: (prev) => prev,
  });
  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / 50));
  const statusLabel = Object.fromEntries(WORKSPACE_STATUSES.map((s) => [s.key, s.label]));

  return (
    <div>
      <PageHeader
        icon={Radar}
        title="產品機會"
        description="由重複出現的痛點形成，並連結競品與技術證據。先看證據可信度與獨立來源，再看分數；分數只代表研究優先順序。"
      />
      <form role="search" className="flex flex-wrap items-end gap-2 border-b border-border px-4 py-2.5 md:px-6" onSubmit={(e) => e.preventDefault()}>
        <div className="min-w-[200px] flex-1">
          <label htmlFor="opp-search" className="sr-only">搜尋產品機會</label>
          <Input id="opp-search" type="search" autoComplete="off" placeholder="搜尋機會名稱或問題描述…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <label htmlFor="opp-sort" className="sr-only">排序</label>
        <Select id="opp-sort" value={f.sort} onChange={(e) => setF({ sort: e.target.value })}>
          <option value="score">分數</option>
          <option value="evidence">證據量</option>
          <option value="recent">最近更新</option>
          <option value="momentum">需求成長</option>
        </Select>
        <label htmlFor="opp-conf" className="sr-only">證據可信度</label>
        <Select id="opp-conf" value={f.confidence} onChange={(e) => setF({ confidence: e.target.value })}>
          <option value="any">任何可信度</option>
          <option value="low">低以上</option>
          <option value="medium">中以上</option>
          <option value="high">高</option>
        </Select>
        <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 text-[13px] text-fg-2">
          <input type="checkbox" className="accent-[var(--accent)]" checked={f.workspace === "1"} onChange={(e) => setF({ workspace: e.target.checked ? "1" : "" })} />
          只看工作區
        </label>
        <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 text-[13px] text-fg-2">
          <input type="checkbox" className="accent-[var(--accent)]" checked={f.bookmarked === "1"} onChange={(e) => setF({ bookmarked: e.target.checked ? "1" : "" })} />
          只看收藏
        </label>
      </form>
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-[12.5px] text-fg-2 md:px-6">
        <span aria-live="polite">{query.data ? `共 ${formatNumber(query.data.total)} 個機會` : "載入中…"}</span>
        <span className="flex items-center gap-3 text-fg-3">
          證據時間軸：
          <span className="inline-flex items-center gap-1"><span aria-hidden className="inline-block size-2 rounded-full bg-accent" />需求</span>
          <span className="inline-flex items-center gap-1"><span aria-hidden className="inline-block size-2 bg-warning" />競品</span>
          <span className="inline-flex items-center gap-1"><span aria-hidden className="inline-block size-2 rotate-45 bg-info" />技術</span>
        </span>
      </div>
      {query.isLoading ? (
        <LoadingRows rows={8} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState
          icon={Radar}
          title={f.q || f.workspace || f.bookmarked || f.confidence !== "any" ? "沒有符合條件的機會" : "還沒有產品機會"}
          description="當同一個問題被至少 2 位不同作者提出，Radar 才會建立機會；之後的新證據會持續更新它。"
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-left text-[13.5px]">
            <caption className="sr-only">產品機會清單</caption>
            <thead className="border-y border-border bg-surface text-[12.5px] text-fg-2">
              <tr>
                <th scope="col" className="px-3 py-2 pl-4 font-medium md:pl-6">機會</th>
                <th scope="col" className="px-3 py-2 font-medium">證據可信度</th>
                <th scope="col" className="px-3 py-2 font-medium">分數</th>
                <th scope="col" className="px-3 py-2 font-medium">證據（90 天）</th>
                <th scope="col" className="px-3 py-2 font-medium">最近證據</th>
                <th scope="col" className="px-3 py-2 font-medium"><span className="sr-only">收藏</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {query.data.items.map((o) => (
                <tr key={o.id} className="hover:bg-row-hover">
                  <td className="max-w-[480px] px-3 py-2.5 pl-4 align-top md:pl-6">
                    <Link to={`/opportunities/${o.id}`} className="line-clamp-2 font-medium break-words hover:text-accent">
                      {o.name}
                    </Link>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[12.5px] text-fg-3">
                      <span className="text-fg-2">
                        需求 {o.counts.demand}
                        {o.evidence_summary ? `（${o.evidence_summary.independent_authors} 位作者、${o.evidence_summary.independent_sources} 個來源）` : ""}
                      </span>
                      <span>競品 {o.counts.competition}、技術 {o.counts.feasibility}</span>
                      {o.workspace_status && <Badge tone="accent">{statusLabel[o.workspace_status]}</Badge>}
                      <span>{methodLabel(o.narrative_method)}</span>
                    </div>
                  </td>
                  <td className="px-3 py-2.5 align-top"><ConfidenceMeter value={o.evidence_confidence} /></td>
                  <td className="px-3 py-2.5 align-top whitespace-nowrap">
                    <ScoreBar score={o.score_total} />
                    <span className="tabular block pl-9 text-[12px] text-fg-3">覆蓋 {formatPercent(o.score_coverage)}</span>
                  </td>
                  <td className="px-3 py-2.5 align-top"><EvidenceTrace points={o.trace} /></td>
                  <td className="px-3 py-2.5 align-top"><TimeAgo iso={o.last_evidence_at} /></td>
                  <td className="px-3 py-2.5 align-top"><BookmarkButton type="opportunity" id={o.id} active={o.bookmarked} /></td>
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
