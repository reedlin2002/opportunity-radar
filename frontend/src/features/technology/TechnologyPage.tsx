import { useQuery } from "@tanstack/react-query";
import { Cpu } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { EmptyState, ErrorState, ExternalLink, LoadingRows, Metrics, PageHeader, TimeAgo } from "@/components/common";
import { Badge, Input, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { MATURITY_LABELS, TECH_KIND_LABELS } from "@/lib/labels";
import type { Paged, Technology } from "@/lib/types";
import { useDebounced, useUrlState } from "@/lib/utils";

function Hardware({ h }: { h: Technology["hardware"] }) {
  if (!h?.params_b) return <span className="text-fg-3">—</span>;
  return (
    <span className="text-[12.5px]" title={h.basis}>
      約 {h.params_b}B 參數{h.active_params_b ? `（啟用 ${h.active_params_b}B）` : ""}
      <span className="block text-fg-3">4-bit 約 {h.int4_gb} GB、FP16 約 {h.fp16_gb} GB（估算）</span>
    </span>
  );
}

export default function TechnologyPage() {
  const [f, setF] = useUrlState({ q: "", kind: "", category: "", maturity: "", open: "", sort: "recent" });
  const [search, setSearch] = useState(f.q);
  const debounced = useDebounced(search, 300);
  useEffect(() => {
    if (debounced !== f.q) setF({ q: debounced });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);
  const query = useQuery({
    queryKey: ["technologies", f],
    queryFn: () => api<Paged<Technology> & { facets: { categories: string[] } }>(`/technologies${qs({ q: f.q, kind: f.kind, category: f.category, maturity: f.maturity, open_license: f.open === "1", sort: f.sort, page_size: 100 })}`),
    placeholderData: (prev) => prev,
  });
  return (
    <div>
      <PageHeader
        icon={Cpu}
        title="技術雷達"
        description="追蹤可能改變產品可行性的新模型、開源專案與論文。授權取自來源標示；硬體需求依參數量估算；與機會的連結來自語意相似的證據。"
      />
      <form role="search" className="flex flex-wrap items-end gap-2 border-b border-border px-4 py-2.5 md:px-6" onSubmit={(e) => e.preventDefault()}>
        <div className="min-w-[200px] flex-1">
          <label htmlFor="tech-q" className="sr-only">搜尋技術</label>
          <Input id="tech-q" type="search" autoComplete="off" placeholder="搜尋模型、Repo 或論文…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <label htmlFor="tech-kind" className="sr-only">類型</label>
        <Select id="tech-kind" value={f.kind} onChange={(e) => setF({ kind: e.target.value })}>
          <option value="">全部類型</option>
          {Object.entries(TECH_KIND_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <label htmlFor="tech-cat" className="sr-only">技術主題</label>
        <Select id="tech-cat" value={f.category} onChange={(e) => setF({ category: e.target.value })}>
          <option value="">全部主題</option>
          {query.data?.facets.categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select>
        <label htmlFor="tech-mat" className="sr-only">成熟度</label>
        <Select id="tech-mat" value={f.maturity} onChange={(e) => setF({ maturity: e.target.value })}>
          <option value="">全部成熟度</option>
          {Object.entries(MATURITY_LABELS).filter(([k]) => k !== "unknown").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <label htmlFor="tech-sort" className="sr-only">排序</label>
        <Select id="tech-sort" value={f.sort} onChange={(e) => setF({ sort: e.target.value })}>
          <option value="recent">最近出現</option>
          <option value="popular">熱門程度</option>
        </Select>
        <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 text-[13px] text-fg-2">
          <input type="checkbox" className="accent-[var(--accent)]" checked={f.open === "1"} onChange={(e) => setF({ open: e.target.checked ? "1" : "" })} />
          只看開放授權
        </label>
      </form>
      <p className="px-4 py-2 text-[12.5px] text-fg-2 md:px-6" aria-live="polite">{query.data ? `共 ${formatNumber(query.data.total)} 項${query.data.total > query.data.items.length ? `，顯示前 ${query.data.items.length} 項，請用搜尋或篩選縮小範圍` : ""}` : "載入中…"}</p>
      {query.isLoading ? (
        <LoadingRows />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState icon={Cpu} title="還沒有技術資料" description="同步 Hugging Face、GitHub 與 arXiv 後會出現在這裡。" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] text-left text-[13.5px]">
            <caption className="sr-only">技術雷達</caption>
            <thead className="border-y border-border bg-surface text-[12.5px] text-fg-2">
              <tr>
                <th scope="col" className="px-3 py-2 pl-4 font-medium md:pl-6">技術</th>
                <th scope="col" className="px-3 py-2 font-medium">授權</th>
                <th scope="col" className="px-3 py-2 font-medium">硬體需求</th>
                <th scope="col" className="px-3 py-2 font-medium">成熟度</th>
                <th scope="col" className="px-3 py-2 font-medium">相關機會</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {query.data.items.map((t) => (
                <tr key={t.id} className="hover:bg-row-hover">
                  <td className="max-w-[440px] px-3 py-2.5 pl-4 align-top md:pl-6">
                    <ExternalLink href={t.url} className={t.kind === "paper" ? "font-medium" : "font-mono text-[13px] font-medium"}>{t.name}</ExternalLink>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2">
                      <Badge>{TECH_KIND_LABELS[t.kind]}</Badge>
                      <Metrics metrics={t.metrics} />
                      <TimeAgo iso={t.last_seen_at} />
                    </div>
                    {t.summary && t.kind === "paper" ? <p className="mt-1 line-clamp-2 text-[12.5px] break-words text-fg-2">{t.summary}</p> : null}
                    {t.categories.length > 0 && <p className="mt-0.5 text-[12.5px] text-fg-3">{t.categories.join("、")}</p>}
                  </td>
                  <td className="px-3 py-2.5 align-top text-[12.5px]">{t.license ?? <span className="text-fg-3">未標示</span>}</td>
                  <td className="px-3 py-2.5 align-top"><Hardware h={t.hardware} /></td>
                  <td className="px-3 py-2.5 align-top text-[12.5px] text-fg-2" title="依下載量或星數推估">{MATURITY_LABELS[t.maturity] ?? t.maturity}</td>
                  <td className="px-3 py-2.5 align-top">
                    {t.opportunities.length ? (
                      <ul className="flex flex-col gap-1">
                        {t.opportunities.map((o) => (
                          <li key={o.id} className="flex min-h-6 max-w-[240px] items-center">
                            <Link to={`/opportunities/${o.id}`} className="truncate text-[12.5px] text-accent hover:underline">{o.name}</Link>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-[12.5px] text-fg-3">—</span>
                    )}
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
