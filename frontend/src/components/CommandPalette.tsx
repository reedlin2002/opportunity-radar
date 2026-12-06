import * as DialogPrimitive from "@radix-ui/react-dialog";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Command } from "cmdk";
import { Activity, Crosshair, Cpu, FileChartColumn, Moon, Radar, RefreshCw, Rocket, Search } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { SearchResults } from "@/lib/types";
import { getTheme, setTheme, useDebounced } from "@/lib/utils";
import { NAV_GROUPS } from "./AppShell";

const itemClass =
  "flex cursor-pointer items-center gap-2.5 rounded-sm px-2.5 py-2 text-[13.5px] text-fg-2 data-[selected=true]:bg-accent-soft data-[selected=true]:text-fg";

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const debounced = useDebounced(query.trim(), 200);
  const results = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => api<SearchResults>(`/search?q=${encodeURIComponent(debounced)}`),
    enabled: open && debounced.length >= 2,
    staleTime: 30_000,
  });
  const sync = useMutation({
    mutationFn: () => api("/sync", { method: "POST" }),
    onSuccess: () => {
      toast.success("已開始同步全部來源");
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });

  const go = (path: string) => {
    onOpenChange(false);
    setQuery("");
    navigate(path);
  };
  const data = results.data;

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className="fixed top-[12vh] left-1/2 z-50 w-[min(640px,calc(100vw-24px))] -translate-x-1/2 overflow-hidden rounded-md bg-elevated shadow-pop"
        >
          <DialogPrimitive.Title className="sr-only">搜尋與快速操作</DialogPrimitive.Title>
          <Command label="搜尋與快速操作" shouldFilter={debounced.length < 2}>
            <div className="flex items-center gap-2 border-b-2 border-border px-3 focus-within:border-accent">
              <Search size={16} className="text-fg-3" aria-hidden />
              <Command.Input
                value={query}
                onValueChange={setQuery}
                placeholder="輸入關鍵字，或選擇頁面與操作…"
                className="h-11 w-full bg-transparent text-[14px] text-fg placeholder:text-fg-3 focus-visible:outline-none"
              />
            </div>
            <Command.List className="scroll-area max-h-[min(60vh,480px)] overflow-y-auto p-1.5">
              <Command.Empty className="px-3 py-8 text-center text-[13px] text-fg-2">
                {results.isFetching ? "搜尋中…" : "找不到符合的結果。"}
              </Command.Empty>
              {data && debounced.length >= 2 && (
                <>
                  {data.opportunities.length > 0 && (
                    <Command.Group heading="產品機會" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                      {data.opportunities.map((o) => (
                        <Command.Item key={`o${o.id}`} value={`opp-${o.id}-${o.name}`} onSelect={() => go(`/opportunities/${o.id}`)} className={itemClass}>
                          <Radar size={15} aria-hidden className="shrink-0" />
                          <span className="truncate">{o.name}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                  {data.pain_points.length > 0 && (
                    <Command.Group heading="痛點" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                      {data.pain_points.map((c) => (
                        <Command.Item key={`c${c.id}`} value={`pain-${c.id}-${c.title}`} onSelect={() => go(`/pain-points/${c.id}`)} className={itemClass}>
                          <Crosshair size={15} aria-hidden className="shrink-0" />
                          <span className="truncate">{c.title}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                  {data.signals.length > 0 && (
                    <Command.Group heading="市場訊號" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                      {data.signals.map((s) => (
                        <Command.Item key={`s${s.id}`} value={`sig-${s.id}-${s.title}`} onSelect={() => go(`/signals?selected=${s.id}&q=${encodeURIComponent(debounced)}`)} className={itemClass}>
                          <Activity size={15} aria-hidden className="shrink-0" />
                          <span className="truncate">{s.title}</span>
                          <span className="ml-auto shrink-0 text-[12px] text-fg-3">{s.type_label}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                  {data.startups.length > 0 && (
                    <Command.Group heading="新創" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                      {data.startups.map((s) => (
                        <Command.Item key={`st${s.id}`} value={`startup-${s.id}-${s.name}`} onSelect={() => go(`/startups?q=${encodeURIComponent(s.name)}`)} className={itemClass}>
                          <Rocket size={15} aria-hidden className="shrink-0" />
                          <span className="truncate">{s.name}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                  {data.technologies.length > 0 && (
                    <Command.Group heading="技術" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                      {data.technologies.map((t) => (
                        <Command.Item key={`t${t.id}`} value={`tech-${t.id}-${t.name}`} onSelect={() => go(`/technology?q=${encodeURIComponent(t.name)}`)} className={itemClass}>
                          <Cpu size={15} aria-hidden className="shrink-0" />
                          <span className="truncate">{t.name}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                </>
              )}
              <Command.Group heading="頁面" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                {NAV_GROUPS.flatMap((g) => g.items).map((item) => (
                  <Command.Item key={item.to} value={`page ${item.label} ${item.to}`} onSelect={() => go(item.to)} className={itemClass}>
                    <item.icon size={15} aria-hidden className="shrink-0" />
                    {item.label}
                  </Command.Item>
                ))}
              </Command.Group>
              <Command.Group heading="操作" className="text-[12px] text-fg-3 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5">
                <Command.Item value="action sync 同步全部來源" onSelect={() => { sync.mutate(); onOpenChange(false); }} className={itemClass}>
                  <RefreshCw size={15} aria-hidden /> 同步全部來源
                </Command.Item>
                <Command.Item
                  value="action theme 切換主題"
                  onSelect={() => {
                    setTheme(getTheme() === "dark" ? "light" : "dark");
                    onOpenChange(false);
                  }}
                  className={itemClass}
                >
                  <Moon size={15} aria-hidden /> 切換深色／淺色主題
                </Command.Item>
                <Command.Item value="action report 產生每日情報" onSelect={() => go("/reports?generate=daily")} className={itemClass}>
                  <FileChartColumn size={15} aria-hidden /> 產生每日情報
                </Command.Item>
              </Command.Group>
            </Command.List>
          </Command>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
