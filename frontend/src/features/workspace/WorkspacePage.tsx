import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FolderKanban } from "lucide-react";
import { Link } from "react-router";
import { toast } from "sonner";
import { ConfidenceMeter, EmptyState, ErrorState, LoadingRows, PageHeader, ScoreBar } from "@/components/common";
import { IconButton, Select } from "@/components/ui";
import { api, download } from "@/lib/api";
import { WORKSPACE_STATUSES } from "@/lib/labels";
import type { OpportunitySummary } from "@/lib/types";

export default function WorkspacePage() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["workspace"], queryFn: () => api<{ columns: { status: string; items: OpportunitySummary[] }[]; total: number }>("/workspace") });
  const move = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) =>
      api(`/opportunities/${id}`, { method: "PATCH", json: status ? { workspace_status: status } : { clear_workspace: true } }),
    onSuccess: () => {
      toast.success("已更新狀態");
      queryClient.invalidateQueries({ queryKey: ["workspace"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const label = Object.fromEntries(WORKSPACE_STATUSES.map((s) => [s.key, s.label]));

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        icon={FolderKanban}
        title="工作區"
        description="把值得研究的機會放進工作區，推進研究與驗證狀態，記錄筆記並匯出給 AI Coding Agent 使用的 Product Brief。"
      />
      {query.isLoading ? (
        <LoadingRows />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : !query.data?.total ? (
        <EmptyState
          icon={FolderKanban}
          title="工作區是空的"
          description="在產品機會頁選擇「加入工作區」，就會出現在這裡。"
          action={<Link to="/opportunities" className="text-[13.5px] text-accent hover:underline">瀏覽產品機會</Link>}
        />
      ) : (
        <div className="min-h-0 flex-1 overflow-x-auto px-4 py-4 md:px-6">
          <div className="grid min-w-[1100px] grid-cols-7 gap-3">
            {query.data.columns.map((col) => (
              <section key={col.status} aria-labelledby={`col-${col.status}`} className="flex min-w-0 flex-col rounded-md border border-border bg-surface">
                <h2 id={`col-${col.status}`} className="flex items-center justify-between border-b border-border px-3 py-2 text-[13px] font-semibold">
                  {label[col.status]}
                  <span className="tabular text-[12.5px] font-normal text-fg-3">{col.items.length}</span>
                </h2>
                <ul className="flex flex-col gap-2 p-2">
                  {col.items.map((o) => (
                    <li key={o.id} className="rounded-sm border border-border bg-bg p-2.5">
                      <Link to={`/opportunities/${o.id}`} className="line-clamp-3 text-[13px] font-medium break-words hover:text-accent">
                        {o.name}
                      </Link>
                      <div className="mt-1.5 flex items-center justify-between gap-2">
                        <ScoreBar score={o.score_total} compact />
                        <ConfidenceMeter value={o.evidence_confidence} showLabel={false} />
                      </div>
                      <p className="mt-1 text-[12px] text-fg-3">{o.note_count ? `${o.note_count} 則筆記` : "尚無筆記"}</p>
                      <div className="mt-2 flex items-center gap-1">
                        <label htmlFor={`move-${o.id}`} className="sr-only">移動「{o.name}」到其他狀態</label>
                        <Select id={`move-${o.id}`} className="h-7 flex-1 text-[12.5px]" value={o.workspace_status ?? ""} onChange={(e) => move.mutate({ id: o.id, status: e.target.value })}>
                          {WORKSPACE_STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                          <option value="">移出工作區</option>
                        </Select>
                        <IconButton label={`匯出「${o.name}」的 Product Brief`} size="sm" onClick={() => download(`/opportunities/${o.id}/brief.md`, `radar-brief-${o.id}.md`).then(() => toast.success("已匯出 Product Brief"), (e: Error) => toast.error(e.message))}>
                          <Download size={14} aria-hidden />
                        </IconButton>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
