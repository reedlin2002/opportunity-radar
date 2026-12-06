import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileChartColumn } from "lucide-react";
import { useEffect } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { EmptyState, ErrorState, LoadingRows, PageHeader, TimeAgo } from "@/components/common";
import { Badge, Button } from "@/components/ui";
import { api, download } from "@/lib/api";
import type { ReportSummary } from "@/lib/types";
import { cn, useUrlState } from "@/lib/utils";

const KIND_LABELS: Record<string, string> = { daily: "每日", weekly: "每週", monthly: "每月" };

export default function ReportsPage() {
  const queryClient = useQueryClient();
  const [f, setF] = useUrlState({ id: "", generate: "" });
  const list = useQuery({ queryKey: ["reports"], queryFn: () => api<{ items: ReportSummary[] }>("/reports") });
  const selectedId = f.id ? Number(f.id) : list.data?.items[0]?.id;
  const report = useQuery({
    queryKey: ["report", selectedId],
    queryFn: () => api<ReportSummary>(`/reports/${selectedId}`),
    enabled: Boolean(selectedId),
  });
  const generate = useMutation({
    mutationFn: (kind: string) => api<ReportSummary>("/reports/generate", { method: "POST", json: { kind } }),
    onSuccess: (data) => {
      toast.success(`已產生${KIND_LABELS[data.kind]}報告`);
      queryClient.invalidateQueries({ queryKey: ["reports"] });
      setF({ id: String(data.id), generate: "" });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  useEffect(() => {
    if (f.generate && !generate.isPending) generate.mutate(f.generate);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.generate]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        icon={FileChartColumn}
        title="報告"
        description="每日、每週、每月情報由排程自動產生，也可隨時手動產生最近期間的報告。每一項都連到原始來源。"
        actions={
          <>
            {(["daily", "weekly", "monthly"] as const).map((kind) => (
              <Button key={kind} size="sm" onClick={() => generate.mutate(kind)} loading={generate.isPending && generate.variables === kind}>
                產生{KIND_LABELS[kind]}報告
              </Button>
            ))}
          </>
        }
      />
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <nav aria-label="報告清單" className="max-h-56 shrink-0 overflow-y-auto border-b border-border lg:max-h-none lg:w-72 lg:border-r lg:border-b-0">
          {list.isLoading ? (
            <LoadingRows rows={4} />
          ) : list.isError ? (
            <ErrorState error={list.error} onRetry={() => list.refetch()} />
          ) : list.data?.items.length ? (
            <ul className="divide-y divide-border">
              {list.data.items.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => setF({ id: String(r.id) })}
                    aria-current={r.id === selectedId ? "page" : undefined}
                    className={cn("w-full cursor-pointer px-4 py-2.5 text-left hover:bg-row-hover", r.id === selectedId && "bg-accent-soft")}
                  >
                    <span className="line-clamp-1 text-[13.5px]">{r.title}</span>
                    <span className="mt-0.5 flex items-center gap-2 text-[12.5px] text-fg-3">
                      <Badge>{KIND_LABELS[r.kind]}</Badge>
                      {r.trigger === "manual" ? "手動" : "排程"}
                      <TimeAgo iso={r.created_at} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-4 py-6 text-[13px] text-fg-3">還沒有報告。</p>
          )}
        </nav>
        <section aria-label="報告內容" className="min-h-0 min-w-0 flex-1 overflow-y-auto">
          {!selectedId ? (
            <EmptyState icon={FileChartColumn} title="還沒有報告" description="按上方按鈕產生第一份報告，或等待每日排程。" />
          ) : report.isLoading ? (
            <LoadingRows rows={8} />
          ) : report.isError ? (
            <ErrorState error={report.error} onRetry={() => report.refetch()} />
          ) : report.data ? (
            <div className="px-4 py-4 md:px-8">
              <div className="mb-3 flex justify-end">
                <Button size="sm" onClick={() => download(`/reports/${report.data!.id}.md`, `radar-report-${report.data!.id}.md`).catch((e: Error) => toast.error(e.message))}>
                  <Download size={14} aria-hidden /> 匯出 Markdown
                </Button>
              </div>
              <article className="prose-radar max-w-3xl">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    a: ({ href, children }) => (
                      <a href={href} target="_blank" rel="noopener noreferrer" className="text-accent underline-offset-2 hover:underline">
                        {children}
                      </a>
                    ),
                    h1: ({ children }) => <h1 className="mb-2 text-[20px] font-semibold">{children}</h1>,
                    h2: ({ children }) => <h2 className="mt-6 mb-2 border-b border-border pb-1 text-[15px] font-semibold">{children}</h2>,
                    h3: ({ children }) => <h3 className="mt-4 mb-1 text-[14px] font-semibold">{children}</h3>,
                    p: ({ children }) => <p className="my-1.5 text-[13.5px] leading-relaxed">{children}</p>,
                    ul: ({ children }) => <ul className="my-1.5 list-disc pl-5 text-[13.5px]">{children}</ul>,
                    li: ({ children }) => <li className="my-0.5">{children}</li>,
                    blockquote: ({ children }) => <blockquote className="my-2 border-l-2 border-border-strong pl-3 text-[13px] text-fg-2">{children}</blockquote>,
                    table: ({ children }) => <div className="overflow-x-auto"><table className="my-2 text-[13px]">{children}</table></div>,
                    th: ({ children }) => <th className="border border-border px-2 py-1 text-left">{children}</th>,
                    td: ({ children }) => <td className="border border-border px-2 py-1 align-top">{children}</td>,
                  }}
                >
                  {report.data.markdown ?? ""}
                </ReactMarkdown>
              </article>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}
