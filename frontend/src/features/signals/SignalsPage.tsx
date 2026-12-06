import { useQuery } from "@tanstack/react-query";
import { createColumnHelper, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { Activity, BookmarkPlus, ChevronLeft, ChevronRight, Columns2, Crosshair, List, Rows3, SearchX, SlidersHorizontal } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { BookmarkButton, EmptyState, ErrorState, LoadingRows, Metrics, PageHeader, SourceLabel, TimeAgo } from "@/components/common";
import { Badge, Button, Dialog, DialogContent, Input, Segmented, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { REGION_LABELS, SIGNAL_TYPES, SOURCE_LABELS } from "@/lib/labels";
import type { Paged, Signal } from "@/lib/types";
import { cn, isTypingTarget, useDebounced, useUrlState } from "@/lib/utils";
import { SignalInspector } from "./SignalInspector";

const DEFAULTS = {
  q: "",
  type: "",
  source: "",
  region: "",
  topic: "",
  from: "",
  to: "",
  sort: "recent",
  view: "table",
  bookmarked: "",
  dups: "",
  page: "1",
  selected: "",
};
type Filters = typeof DEFAULTS;
const SAVED_KEY = "radar-saved-views";

interface SavedView {
  name: string;
  params: Partial<Filters>;
}

function loadSaved(): SavedView[] {
  try {
    return JSON.parse(localStorage.getItem(SAVED_KEY) ?? "[]") as SavedView[];
  } catch {
    return [];
  }
}

const column = createColumnHelper<Signal>();

function PainQuote({ signal }: { signal: Signal }) {
  if (!signal.pain_quote || signal.pain_quote === signal.title) return null;
  return (
    <span className="mt-0.5 flex min-w-0 items-start gap-1 text-[12.5px] text-fg-2">
      <Crosshair size={13} aria-hidden className="mt-0.5 shrink-0 text-accent" />
      <span className="line-clamp-1 break-words">
        <span className="sr-only">擷取的痛點：</span>「{signal.pain_quote}」
      </span>
    </span>
  );
}

export default function SignalsPage() {
  const [f, setF] = useUrlState(DEFAULTS);
  const [search, setSearch] = useState(f.q);
  const debounced = useDebounced(search, 300);
  const [saved, setSaved] = useState<SavedView[]>(loadSaved);
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [moreOpen, setMoreOpen] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const page = Number(f.page) || 1;
  const selected = f.selected ? Number(f.selected) : null;

  useEffect(() => {
    if (debounced !== f.q) setF({ q: debounced, sort: debounced ? "relevance" : f.sort === "relevance" ? "recent" : f.sort });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  const query = useQuery({
    queryKey: ["signals", f.q, f.type, f.source, f.region, f.topic, f.from, f.to, f.sort, f.bookmarked, f.dups, page],
    queryFn: () =>
      api<Paged<Signal> & { semantic: boolean }>(
        `/signals${qs({ q: f.q, type: f.type, source: f.source, region: f.region, topic: f.topic, from: f.from, to: f.to, sort: f.sort, bookmarked: f.bookmarked === "1", include_duplicates: f.dups === "1", page, page_size: 50 })}`,
      ),
    placeholderData: (prev) => prev,
  });
  const items = useMemo(() => query.data?.items ?? [], [query.data]);
  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / 50));

  const select = (id: number | null) => setF({ selected: id ? String(id) : "" }, { replace: true });

  // Keyboard: "/" focuses search, j/k or arrows move the selection, Esc closes the panel.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "/" && !isTypingTarget(event.target)) {
        event.preventDefault();
        searchRef.current?.focus();
        return;
      }
      if (isTypingTarget(event.target) || event.metaKey || event.ctrlKey || event.altKey) return;
      const index = items.findIndex((s) => s.id === selected);
      if (event.key === "j" || (event.key === "ArrowDown" && listRef.current?.contains(document.activeElement))) {
        event.preventDefault();
        const next = items[Math.min(items.length - 1, index + 1)];
        if (next) select(next.id);
      } else if (event.key === "k" || (event.key === "ArrowUp" && listRef.current?.contains(document.activeElement))) {
        event.preventDefault();
        const prev = items[Math.max(0, index - 1)];
        if (prev) select(prev.id);
      } else if (event.key === "Escape" && selected) {
        select(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, selected]);

  useEffect(() => {
    if (!selected) return;
    document.getElementById(`signal-row-${selected}`)?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  const columns = useMemo(
    () => [
      column.accessor("title", {
        header: "訊號",
        cell: (info) => {
          const s = info.row.original;
          return (
            <div className="min-w-0">
              <span className="line-clamp-2 font-medium break-words">{s.title}</span>
              <PainQuote signal={s} />
              {s.summary && s.summary !== s.title && !s.pain_quote ? <span className="mt-0.5 line-clamp-1 text-[12.5px] break-words text-fg-3">{s.summary}</span> : null}
            </div>
          );
        },
      }),
      column.accessor("type_label", { header: "類型", cell: (info) => <span className="text-[12.5px] whitespace-nowrap text-fg-2">{info.getValue()}</span> }),
      column.display({ id: "source", header: "來源", cell: (info) => <SourceLabel sourceKey={info.row.original.source?.key} name={info.row.original.source?.name} /> }),
      column.display({ id: "time", header: "發布", cell: (info) => <TimeAgo iso={info.row.original.published_at ?? info.row.original.fetched_at} /> }),
      column.display({ id: "metrics", header: "互動", cell: (info) => <Metrics metrics={info.row.original.metrics} /> }),
      column.display({
        id: "actions",
        header: () => <span className="sr-only">收藏</span>,
        cell: (info) => <BookmarkButton type="signal" id={info.row.original.id} active={info.row.original.bookmarked} />,
      }),
    ],
    [],
  );
  const table = useReactTable({ data: items, columns, getCoreRowModel: getCoreRowModel(), getRowId: (row) => String(row.id) });

  const activeFilters = [f.type, f.source, f.region, f.topic, f.from, f.to, f.bookmarked, f.dups].filter(Boolean).length;
  const secondaryActive = [f.from, f.to, f.bookmarked, f.dups].filter(Boolean).length;
  const showMore = moreOpen || secondaryActive > 0;
  const view = f.view as "table" | "list" | "split";

  const saveView = () => {
    const name = saveName.trim();
    if (!name) return;
    const params: Partial<Filters> = Object.fromEntries(
      Object.entries(f).filter(([key, value]) => !["page", "selected"].includes(key) && value && value !== DEFAULTS[key as keyof Filters]),
    );
    const next = [...saved.filter((v) => v.name !== name), { name, params }];
    setSaved(next);
    try {
      localStorage.setItem(SAVED_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
    setSaveOpen(false);
    setSaveName("");
  };

  const rowProps = (s: Signal) => ({
    id: `signal-row-${s.id}`,
    "aria-selected": selected === s.id,
    tabIndex: 0,
    onClick: () => select(s.id),
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key === "Enter") select(s.id);
    },
  });

  const list = (
    <ul className="divide-y divide-border" role="listbox" aria-label="市場訊號">
      {items.map((s) => (
        <li
          key={s.id}
          role="option"
          {...rowProps(s)}
          className={cn("cursor-pointer px-4 py-2.5 outline-offset-[-2px] hover:bg-row-hover", selected === s.id && "bg-accent-soft")}
        >
          <div className="flex items-start gap-2">
            <div className="min-w-0 flex-1">
              <p className="line-clamp-2 text-[13.5px] font-medium break-words">{s.title}</p>
              <PainQuote signal={s} />
              {view === "list" && s.summary && s.summary !== s.title ? <p className="mt-0.5 line-clamp-2 text-[13px] break-words text-fg-2">{s.summary}</p> : null}
              <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="text-[12.5px] text-fg-2">{s.type_label}</span>
                <SourceLabel sourceKey={s.source?.key} name={s.source?.name} />
                <TimeAgo iso={s.published_at ?? s.fetched_at} />
                <Metrics metrics={s.metrics} />
                {s.region === "taiwan" && <Badge>台灣</Badge>}
                {s.duplicate_of_id && <Badge tone="warning">重複</Badge>}
              </div>
            </div>
            {view === "list" && <BookmarkButton type="signal" id={s.id} active={s.bookmarked} />}
          </div>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        icon={Activity}
        title="市場訊號"
        description="所有來源的統一資訊流。每一則都保留原始連結、發布時間與取得時間。"
        actions={
          <Segmented
            label="檢視方式"
            value={view}
            onChange={(value) => setF({ view: value })}
            options={[
              { value: "table", label: "表格", icon: <Rows3 size={14} aria-hidden /> },
              { value: "list", label: "清單", icon: <List size={14} aria-hidden /> },
              { value: "split", label: "分割", icon: <Columns2 size={14} aria-hidden /> },
            ]}
          />
        }
      />
      <form role="search" className="flex flex-wrap items-end gap-2 border-b border-border px-4 py-2.5 md:px-6" onSubmit={(e) => e.preventDefault()}>
        <div className="min-w-[200px] flex-1">
          <label htmlFor="signal-search" className="sr-only">搜尋訊號</label>
          <Input
            ref={searchRef}
            id="signal-search"
            type="search"
            name="q"
            autoComplete="off"
            placeholder="搜尋關鍵字或描述問題（按 / 聚焦）…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <label className="sr-only" htmlFor="f-type">類型</label>
        <Select id="f-type" value={f.type} onChange={(e) => setF({ type: e.target.value })}>
          <option value="">全部類型</option>
          {Object.entries(SIGNAL_TYPES).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </Select>
        <label className="sr-only" htmlFor="f-source">來源</label>
        <Select id="f-source" value={f.source} onChange={(e) => setF({ source: e.target.value })}>
          <option value="">全部來源</option>
          {Object.entries(SOURCE_LABELS).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </Select>
        <label className="sr-only" htmlFor="f-region">地區</label>
        <Select id="f-region" value={f.region} onChange={(e) => setF({ region: e.target.value })}>
          <option value="">全部地區</option>
          {Object.entries(REGION_LABELS).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </Select>
        <label className="sr-only" htmlFor="f-sort">排序</label>
        <Select id="f-sort" value={f.sort} onChange={(e) => setF({ sort: e.target.value })}>
          <option value="recent">最新</option>
          <option value="relevance" disabled={!f.q}>相關性</option>
          <option value="engagement">互動熱度</option>
        </Select>
        <Button
          type="button"
          variant="ghost"
          onClick={() => setMoreOpen((v) => !v)}
          aria-expanded={showMore}
          aria-controls="more-filters"
        >
          <SlidersHorizontal size={15} aria-hidden />
          更多篩選{secondaryActive ? `（${secondaryActive}）` : ""}
        </Button>
        {showMore && (
          <div id="more-filters" className="flex basis-full flex-wrap items-end gap-2 border-t border-border pt-2">
            <div className="flex items-center gap-1">
              <label htmlFor="f-from" className="text-[12.5px] text-fg-2">從</label>
              <Input id="f-from" type="date" className="w-[136px]" value={f.from} onChange={(e) => setF({ from: e.target.value })} />
              <label htmlFor="f-to" className="text-[12.5px] text-fg-2">至</label>
              <Input id="f-to" type="date" className="w-[136px]" value={f.to} onChange={(e) => setF({ to: e.target.value })} />
            </div>
            <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 text-[13px] text-fg-2">
              <input type="checkbox" className="accent-[var(--accent)]" checked={f.bookmarked === "1"} onChange={(e) => setF({ bookmarked: e.target.checked ? "1" : "" })} />
              只看收藏
            </label>
            <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 text-[13px] text-fg-2">
              <input type="checkbox" className="accent-[var(--accent)]" checked={f.dups === "1"} onChange={(e) => setF({ dups: e.target.checked ? "1" : "" })} />
              顯示重複
            </label>
            <div className="flex items-center gap-1">
              <label className="sr-only" htmlFor="saved-views">已存檢視</label>
              <Select
                id="saved-views"
                value=""
                onChange={(e) => {
                  const view = saved.find((v) => v.name === e.target.value);
                  if (view) {
                    setSearch(view.params.q ?? "");
                    setF({ ...DEFAULTS, ...view.params } as Filters);
                  }
                }}
              >
                <option value="">已存檢視（{saved.length}）</option>
                {saved.map((v) => (
                  <option key={v.name} value={v.name}>{v.name}</option>
                ))}
              </Select>
              <Button type="button" size="md" variant="ghost" onClick={() => setSaveOpen(true)} aria-label="儲存目前的篩選為檢視">
                <BookmarkPlus size={15} aria-hidden />
                <span className="hidden xl:inline">儲存檢視</span>
              </Button>
            </div>
          </div>
        )}
        {(activeFilters > 0 || f.q) && (
          <Button
            type="button"
            size="md"
            variant="ghost"
            onClick={() => {
              setSearch("");
              setF({ ...DEFAULTS, view: f.view });
            }}
          >
            清除篩選
          </Button>
        )}
      </form>

      <div className="flex min-h-0 flex-1">
        <div ref={listRef} className={cn("min-h-0 min-w-0 flex-1 overflow-y-auto", view === "split" && "max-w-[46%] border-r border-border max-lg:max-w-none")}>
          <div className="flex items-center justify-between px-4 py-2 text-[12.5px] text-fg-2 md:px-6" aria-live="polite">
            <span>
              {query.data ? `共 ${formatNumber(query.data.total)} 則` : "載入中…"}
              {query.data?.semantic ? "，已包含語意相近的結果" : ""}
            </span>
            <span className="hidden items-center gap-1 text-fg-3 md:flex">J／K 移動，Enter 開啟，Esc 關閉</span>
          </div>
          {query.isLoading ? (
            <LoadingRows rows={10} />
          ) : query.isError ? (
            <ErrorState error={query.error} onRetry={() => query.refetch()} />
          ) : items.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title={f.q || activeFilters ? "沒有符合條件的訊號" : "還沒有市場訊號"}
              description={f.q || activeFilters ? "試著放寬篩選條件，或改用不同的關鍵字。" : "到資料來源頁執行同步，或匯入 Markdown／URL。"}
            />
          ) : view === "table" ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-[13.5px]">
                <caption className="sr-only">市場訊號清單，選取一列可在右側查看詳細資料</caption>
                <thead className="sticky top-0 z-10 border-y border-border bg-surface text-[12.5px] text-fg-2">
                  {table.getHeaderGroups().map((group) => (
                    <tr key={group.id}>
                      {group.headers.map((header) => (
                        <th key={header.id} scope="col" className="px-3 py-2 font-medium first:pl-4 md:first:pl-6">
                          {flexRender(header.column.columnDef.header, header.getContext())}
                        </th>
                      ))}
                    </tr>
                  ))}
                </thead>
                <tbody className="divide-y divide-border">
                  {table.getRowModel().rows.map((row) => (
                    <tr
                      key={row.id}
                      {...rowProps(row.original)}
                      className={cn("cursor-pointer outline-offset-[-2px] hover:bg-row-hover", selected === row.original.id && "bg-accent-soft")}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className={cn("px-3 py-2 align-top first:pl-4 md:first:pl-6", cell.column.id === "title" ? "max-w-[520px]" : "")}>
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            list
          )}
          {items.length > 0 && (
            <nav aria-label="分頁" className="flex items-center justify-between border-t border-border px-4 py-2 md:px-6">
              <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setF({ page: String(page - 1) })}>
                <ChevronLeft size={14} aria-hidden /> 上一頁
              </Button>
              <span className="tabular text-[12.5px] text-fg-2">
                第 {page} / {totalPages} 頁
              </span>
              <Button size="sm" variant="ghost" disabled={page >= totalPages} onClick={() => setF({ page: String(page + 1) })}>
                下一頁 <ChevronRight size={14} aria-hidden />
              </Button>
            </nav>
          )}
        </div>

        {view === "split" && (
          <aside aria-label="訊號詳細資料" className="hidden min-h-0 w-[54%] overflow-y-auto bg-surface lg:block">
            {selected ? (
              <SignalInspector id={selected} onSelect={(id) => select(id)} />
            ) : (
              <EmptyState title="選擇一則訊號" description="從左側清單選取，或用 J／K 鍵移動。" />
            )}
          </aside>
        )}
      </div>

      <Dialog open={Boolean(selected) && (view !== "split" || window.innerWidth < 1024)} onOpenChange={(open) => !open && select(null)}>
        {selected ? (
          <DialogContent side="right" title="訊號詳細資料">
            <SignalInspector id={selected} onSelect={(id) => select(id)} />
          </DialogContent>
        ) : null}
      </Dialog>

      <Dialog open={saveOpen} onOpenChange={setSaveOpen}>
        <DialogContent title="儲存檢視" description="保存目前的搜尋、篩選與排序，之後可從「已存檢視」快速套用。">
          <form
            className="flex flex-col gap-3 p-4"
            onSubmit={(e) => {
              e.preventDefault();
              saveView();
            }}
          >
            <label htmlFor="view-name" className="text-[13px] font-medium">檢視名稱</label>
            <Input id="view-name" name="view-name" autoComplete="off" placeholder="例如：Edge AI 痛點…" value={saveName} onChange={(e) => setSaveName(e.target.value)} />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => setSaveOpen(false)}>取消</Button>
              <Button type="submit" variant="primary" disabled={!saveName.trim()}>儲存檢視</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
