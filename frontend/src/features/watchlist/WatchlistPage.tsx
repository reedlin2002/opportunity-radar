import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import { EmptyState, ErrorState, LoadingRows, PageHeader, Section, TimeAgo } from "@/components/common";
import { Badge, Button, Field, IconButton, Input, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { WATCH_KIND_LABELS } from "@/lib/labels";
import type { Alert, WatchItem } from "@/lib/types";
import { cn } from "@/lib/utils";

const TOPICS = ["AI Agents", "Edge AI", "On-device AI", "Computer Vision", "OCR", "Small Language Models", "Multimodal AI", "Private AI", "Robotics", "Physical AI", "Open-source AI", "Generative AI", "RAG & Search", "Speech & Audio", "Developer Tools", "Data & Analytics"];

function targetLink(w: WatchItem): string | null {
  if (w.kind === "opportunity" && w.target_id) return `/opportunities/${w.target_id}`;
  if (w.kind === "pain_cluster" && w.target_id) return `/pain-points/${w.target_id}`;
  if (w.kind === "keyword" && w.query) return `/signals?q=${encodeURIComponent(w.query)}`;
  if (w.kind === "technology" && w.query) return `/signals?topic=${encodeURIComponent(w.query)}`;
  return null;
}

export default function WatchlistPage() {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<"keyword" | "technology">("keyword");
  const [value, setValue] = useState("");
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: () => api<{ items: WatchItem[] }>("/watchlist") });
  const alerts = useQuery({ queryKey: ["alerts", "page"], queryFn: () => api<{ items: Alert[]; unread: number }>("/alerts?limit=100") });
  const add = useMutation({
    mutationFn: () => api<{ created: boolean }>("/watchlist", { method: "POST", json: { kind, query: value.trim() } }),
    onSuccess: (data) => {
      toast.success(data.created ? "已開始追蹤" : "這個項目已在追蹤清單中");
      setValue("");
      queryClient.invalidateQueries({ queryKey: ["watchlist"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api(`/watchlist/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("已停止追蹤");
      queryClient.invalidateQueries({ queryKey: ["watchlist"] });
    },
  });
  const read = useMutation({
    mutationFn: (id: number) => api(`/alerts/${id}/read`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["alerts"] }),
  });

  return (
    <div>
      <PageHeader icon={Bookmark} title="追蹤" description="追蹤關鍵字、技術、痛點或產品機會。每次同步與每日分析後比對變化，彙整成少量提醒，避免重複通知。" />
      <div className="grid gap-6 px-4 py-4 md:px-6 xl:grid-cols-5">
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-2">
          <Section title="新增追蹤">
            <form
              className="flex flex-col gap-3 rounded-md border border-border bg-surface p-4"
              onSubmit={(e) => {
                e.preventDefault();
                if (value.trim()) add.mutate();
              }}
            >
              <Field label="追蹤類型" htmlFor="w-kind">
                <Select id="w-kind" value={kind} onChange={(e) => { setKind(e.target.value as "keyword" | "technology"); setValue(""); }}>
                  <option value="keyword">關鍵字（標題或內容）</option>
                  <option value="technology">技術主題</option>
                </Select>
              </Field>
              {kind === "keyword" ? (
                <Field label="關鍵字" htmlFor="w-q" hint="痛點與產品機會可在各自頁面按「追蹤」。">
                  <Input id="w-q" name="watch-keyword" autoComplete="off" placeholder="例如：offline、發票、OCR…" value={value} onChange={(e) => setValue(e.target.value)} />
                </Field>
              ) : (
                <Field label="技術主題" htmlFor="w-t">
                  <Select id="w-t" value={value} onChange={(e) => setValue(e.target.value)}>
                    <option value="">選擇主題…</option>
                    {TOPICS.map((t) => <option key={t} value={t}>{t}</option>)}
                  </Select>
                </Field>
              )}
              <div className="flex justify-end">
                <Button type="submit" variant="primary" loading={add.isPending} disabled={!value.trim()}>開始追蹤</Button>
              </div>
            </form>
          </Section>
          <Section title={`追蹤清單（${watch.data?.items.length ?? 0}）`}>
            {watch.isLoading ? (
              <LoadingRows rows={3} />
            ) : watch.isError ? (
              <ErrorState error={watch.error} onRetry={() => watch.refetch()} />
            ) : watch.data?.items.length ? (
              <ul className="divide-y divide-border rounded-md border border-border bg-surface">
                {watch.data.items.map((w) => {
                  const link = targetLink(w);
                  return (
                    <li key={w.id} className="flex items-center gap-3 px-3 py-2.5">
                      <Badge>{WATCH_KIND_LABELS[w.kind] ?? w.kind}</Badge>
                      <div className="min-w-0 flex-1">
                        {link ? <Link to={link} className="line-clamp-1 text-[13.5px] hover:text-accent">{w.label}</Link> : <span className="line-clamp-1 text-[13.5px]">{w.label}</span>}
                        <p className="text-[12.5px] text-fg-3">最後檢查 <TimeAgo iso={w.last_checked_at} />{w.unread ? `，${w.unread} 則未讀` : ""}</p>
                      </div>
                      <IconButton label={`停止追蹤 ${w.label}`} size="sm" onClick={() => remove.mutate(w.id)}>
                        <Trash2 size={15} aria-hidden />
                      </IconButton>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <EmptyState icon={Bookmark} title="還沒有追蹤項目" description="新增關鍵字或技術主題，或在產品機會頁按「追蹤」。" />
            )}
          </Section>
        </div>
        <Section title={`提醒（${alerts.data?.unread ?? 0} 則未讀）`} className="xl:col-span-3">
          {alerts.isLoading ? (
            <LoadingRows rows={4} />
          ) : alerts.data?.items.length ? (
            <ul className="divide-y divide-border rounded-md border border-border bg-surface">
              {alerts.data.items.map((a) => (
                <li key={a.id} className={cn("px-4 py-3", !a.read && "bg-accent-soft")}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-[13.5px] break-words">{a.title}</p>
                      {a.body ? <p className="mt-0.5 line-clamp-2 text-[12.5px] break-words text-fg-2">{a.body}</p> : null}
                      <p className="mt-1 text-[12.5px] text-fg-3"><TimeAgo iso={a.created_at} />{a.watch ? `，追蹤：${a.watch.label}` : ""}</p>
                    </div>
                    {!a.read && <Button size="sm" variant="ghost" onClick={() => read.mutate(a.id)}>標為已讀</Button>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="還沒有提醒" description="追蹤項目有新訊號、新競品、需求增加或分數明顯變化時，會在下一次同步或每日分析後出現。" />
          )}
        </Section>
      </div>
    </div>
  );
}
