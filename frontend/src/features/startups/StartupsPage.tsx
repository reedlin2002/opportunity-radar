import { useQuery } from "@tanstack/react-query";
import { Rocket } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { EmptyState, ErrorState, ExternalLink, LoadingRows, PageHeader, TimeAgo } from "@/components/common";
import { Badge, Input, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import type { Paged, Startup } from "@/lib/types";
import { useDebounced, useUrlState } from "@/lib/utils";

export default function StartupsPage() {
  const [f, setF] = useUrlState({ q: "", batch: "", industry: "", source: "" });
  const [search, setSearch] = useState(f.q);
  const debounced = useDebounced(search, 300);
  useEffect(() => {
    if (debounced !== f.q) setF({ q: debounced });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);
  const query = useQuery({
    queryKey: ["startups", f.q, f.batch, f.industry, f.source],
    queryFn: () => api<Paged<Startup> & { facets: { batches: string[]; industries: string[] } }>(`/startups${qs({ q: f.q, batch: f.batch, industry: f.industry, source: f.source, page_size: 100 })}`),
    placeholderData: (prev) => prev,
  });
  const facets = query.data?.facets;
  return (
    <div>
      <PageHeader
        icon={Rocket}
        title="新創"
        description="由 Hacker News 官方 API 的 Launch HN 貼文（含 YC Batch）自動偵測，以及你手動匯入的新創名單。YC 網站條款禁止自動擷取，因此不爬取 YC Directory。"
        actions={<Link to="/sources#import" className="text-[13px] text-accent hover:underline">匯入新創名單</Link>}
      />
      <form role="search" className="flex flex-wrap items-end gap-2 border-b border-border px-4 py-2.5 md:px-6" onSubmit={(e) => e.preventDefault()}>
        <div className="min-w-[200px] flex-1">
          <label htmlFor="st-q" className="sr-only">搜尋新創</label>
          <Input id="st-q" type="search" autoComplete="off" placeholder="搜尋公司名稱或產品描述…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <label htmlFor="st-batch" className="sr-only">YC Batch</label>
        <Select id="st-batch" value={f.batch} onChange={(e) => setF({ batch: e.target.value })}>
          <option value="">全部 Batch</option>
          {facets?.batches.map((b) => <option key={b} value={b}>{b}</option>)}
        </Select>
        <label htmlFor="st-ind" className="sr-only">產業</label>
        <Select id="st-ind" value={f.industry} onChange={(e) => setF({ industry: e.target.value })}>
          <option value="">全部產業</option>
          {facets?.industries.map((i) => <option key={i} value={i}>{i}</option>)}
        </Select>
        <label htmlFor="st-src" className="sr-only">資料來源</label>
        <Select id="st-src" value={f.source} onChange={(e) => setF({ source: e.target.value })}>
          <option value="">全部來源</option>
          <option value="hn_launch">Launch HN</option>
          <option value="manual">手動匯入</option>
        </Select>
      </form>
      <p className="px-4 py-2 text-[12.5px] text-fg-2 md:px-6" aria-live="polite">{query.data ? `共 ${formatNumber(query.data.total)} 間${query.data.total > query.data.items.length ? `，顯示前 ${query.data.items.length} 間，請用搜尋或篩選縮小範圍` : ""}` : "載入中…"}</p>
      {query.isLoading ? (
        <LoadingRows />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState icon={Rocket} title="還沒有新創資料" description="同步 Hacker News 後會出現 Launch HN 新創；也可以在資料來源頁匯入 CSV／JSON。" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-[13.5px]">
            <caption className="sr-only">新創清單</caption>
            <thead className="border-y border-border bg-surface text-[12.5px] text-fg-2">
              <tr>
                <th scope="col" className="px-3 py-2 pl-4 font-medium md:pl-6">公司</th>
                <th scope="col" className="px-3 py-2 font-medium">Batch</th>
                <th scope="col" className="px-3 py-2 font-medium">產業與技術</th>
                <th scope="col" className="px-3 py-2 font-medium">募資</th>
                <th scope="col" className="px-3 py-2 font-medium">資料來源</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {query.data.items.map((s) => (
                <tr key={s.id} className="hover:bg-row-hover">
                  <td className="max-w-[460px] px-3 py-2.5 pl-4 align-top md:pl-6">
                    <ExternalLink href={s.website} className="font-medium">{s.name}</ExternalLink>
                    {s.one_liner ? <p className="mt-0.5 line-clamp-2 text-[13px] break-words text-fg-2">{s.one_liner}</p> : null}
                    {s.region || s.country ? <p className="text-[12.5px] text-fg-3">{[s.region, s.country].filter(Boolean).join("，")}</p> : null}
                  </td>
                  <td className="px-3 py-2.5 align-top">{s.batch ? <Badge>{s.batch}</Badge> : <span className="text-fg-3">—</span>}</td>
                  <td className="px-3 py-2.5 align-top">
                    <div className="flex flex-wrap gap-1">
                      {[...s.industries, ...s.technologies].slice(0, 5).map((t) => <Badge key={t}>{t}</Badge>)}
                      {!s.industries.length && !s.technologies.length && <span className="text-fg-3">—</span>}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 align-top text-[12.5px] text-fg-2">
                    {s.funding ? [s.funding.stage, s.funding.amount_usd ? `US$${formatNumber(s.funding.amount_usd)}` : null, s.funding.date].filter(Boolean).join("，") : "—"}
                  </td>
                  <td className="px-3 py-2.5 align-top">
                    <ExternalLink href={s.source_url} className="text-[12.5px]">{s.source === "hn_launch" ? "Launch HN" : "手動匯入"}</ExternalLink>
                    <div><TimeAgo iso={s.updated_at} /></div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
