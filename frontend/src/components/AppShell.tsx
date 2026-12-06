import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  Bookmark,
  CircleHelp,
  Cpu,
  Crosshair,
  Database,
  FileChartColumn,
  FolderKanban,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Radar,
  RefreshCw,
  Rocket,
  Search,
  Settings,
  Sun,
  WifiOff,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { Alert, Health, Job } from "@/lib/types";
import { cn, getTheme, setTheme, useOnline, type Theme } from "@/lib/utils";
import { CommandPalette } from "./CommandPalette";
import { RadarMark, TimeAgo } from "./common";
import { Button, Dialog, DialogContent, IconButton, Kbd } from "./ui";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
}

export const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "情報",
    items: [
      { to: "/", label: "總覽", icon: LayoutDashboard },
      { to: "/signals", label: "市場訊號", icon: Activity },
      { to: "/pain-points", label: "痛點", icon: Crosshair },
      { to: "/opportunities", label: "產品機會", icon: Radar },
    ],
  },
  {
    label: "探索",
    items: [
      { to: "/startups", label: "新創", icon: Rocket },
      { to: "/technology", label: "技術雷達", icon: Cpu },
    ],
  },
  {
    label: "我的研究",
    items: [
      { to: "/watchlist", label: "追蹤", icon: Bookmark },
      { to: "/reports", label: "報告", icon: FileChartColumn },
      { to: "/workspace", label: "工作區", icon: FolderKanban },
    ],
  },
  {
    label: "系統",
    items: [
      { to: "/sources", label: "資料來源", icon: Database },
      { to: "/integrations", label: "Agent 整合", icon: Plug },
      { to: "/settings", label: "設定", icon: Settings },
      { to: "/help", label: "說明中心", icon: CircleHelp },
    ],
  },
];

function SidebarNav({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  return (
    <nav aria-label="主要導覽" className="flex flex-col gap-4 px-2 py-3">
      {NAV_GROUPS.map((group) => (
        <div key={group.label} className="flex flex-col gap-0.5">
          {!collapsed && <p className="px-2 pb-1 text-[12px] font-medium text-fg-3">{group.label}</p>}
          {group.items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={onNavigate}
              title={collapsed ? item.label : undefined}
              className={({ isActive }) =>
                cn(
                  "relative flex h-8 items-center gap-2.5 rounded-sm px-2 text-[13.5px] transition-colors duration-[120ms] pointer-coarse:min-h-11",
                  collapsed && "justify-center px-0",
                  isActive ? "bg-accent-soft text-fg font-medium" : "text-fg-2 hover:bg-row-hover hover:text-fg",
                )
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && <span aria-hidden className="absolute top-1.5 bottom-1.5 left-0 w-0.5 rounded-full bg-accent" />}
                  <item.icon size={18} strokeWidth={1.75} aria-hidden className={isActive ? "text-accent" : undefined} />
                  <span className={collapsed ? "sr-only" : "truncate"}>{item.label}</span>
                </>
              )}
            </NavLink>
          ))}
        </div>
      ))}
    </nav>
  );
}

function SyncButton() {
  const queryClient = useQueryClient();
  const jobs = useQuery({ queryKey: ["jobs", "active"], queryFn: () => api<{ items: Job[]; active: number }>("/jobs?limit=20"), refetchInterval: 5000 });
  const active = jobs.data?.active ?? 0;
  const mutation = useMutation({
    mutationFn: () => api<{ jobs: { source: string; created: boolean }[]; worker: { alive: boolean } }>("/sync", { method: "POST" }),
    onSuccess: (data) => {
      const created = data.jobs.filter((j) => j.created).length;
      toast.success(created ? `已開始同步 ${created} 個來源` : "所有來源都已在同步佇列中");
      if (!data.worker.alive) toast.warning("偵測不到執行中的 Worker：工作已排入佇列，啟動 Worker 後才會執行。");
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  return (
    <Button size="sm" onClick={() => mutation.mutate()} loading={mutation.isPending} aria-describedby="sync-status">
      <RefreshCw size={14} aria-hidden className={active ? "animate-spin text-accent" : undefined} />
      <span className="hidden sm:inline">同步全部來源</span>
      <span className="sm:hidden">同步</span>
      <span id="sync-status" className="sr-only" aria-live="polite">
        {active ? `${active} 個工作執行中` : "沒有執行中的工作"}
      </span>
    </Button>
  );
}

function NotificationsButton() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: () => api<{ items: Alert[]; unread: number }>("/alerts?limit=30"), refetchInterval: 30000 });
  const readAll = useMutation({
    mutationFn: () => api("/alerts/read-all", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["alerts"] }),
  });
  const unread = alerts.data?.unread ?? 0;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <IconButton label={unread ? `通知（${unread} 則未讀）` : "通知"} onClick={() => setOpen(true)} className="relative">
        <Bell size={16} aria-hidden />
        {unread > 0 && (
          <span aria-hidden className="tabular absolute -top-0.5 -right-0.5 min-w-4 rounded-full bg-accent px-1 text-[10.5px] leading-4 font-semibold text-on-accent">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </IconButton>
      <DialogContent side="right" title="通知" description="追蹤項目的重要變化，已彙整避免重複通知。">
        <div className="flex items-center justify-between border-b border-border px-4 py-2">
          <span className="text-[12.5px] text-fg-2">{unread} 則未讀</span>
          <Button size="sm" variant="ghost" onClick={() => readAll.mutate()} disabled={!unread}>
            全部標為已讀
          </Button>
        </div>
        {alerts.data?.items.length ? (
          <ul className="divide-y divide-border">
            {alerts.data.items.map((alert) => (
              <li key={alert.id} className={cn("px-4 py-3", !alert.read && "bg-accent-soft")}>
                <p className="text-[13.5px]">{alert.title}</p>
                {alert.body ? <p className="mt-0.5 line-clamp-2 text-[12.5px] text-fg-2">{alert.body}</p> : null}
                <div className="mt-1 flex items-center gap-2 text-[12.5px] text-fg-3">
                  <TimeAgo iso={alert.created_at} />
                  {alert.watch ? <span>追蹤：{alert.watch.label}</span> : null}
                  {typeof alert.payload.opportunity_id === "number" ? (
                    <Link to={`/opportunities/${alert.payload.opportunity_id}`} onClick={() => setOpen(false)} className="text-accent hover:underline">
                      查看機會
                    </Link>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-4 py-10 text-center text-[13px] text-fg-2">還沒有通知。到「追蹤」頁新增關鍵字或機會，有新變化時會出現在這裡。</p>
        )}
      </DialogContent>
    </Dialog>
  );
}

function ThemeToggle() {
  const [theme, setLocal] = useState<Theme>(getTheme);
  const next: Theme = theme === "dark" ? "light" : "dark";
  return (
    <IconButton
      label={theme === "dark" ? "切換為淺色主題" : "切換為深色主題"}
      onClick={() => {
        setTheme(next);
        setLocal(next);
      }}
    >
      {theme === "dark" ? <Sun size={16} aria-hidden /> : <Moon size={16} aria-hidden />}
    </IconButton>
  );
}

function StatusBanners() {
  const online = useOnline();
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<Health>("/health"), refetchInterval: 30000, retry: 1 });
  return (
    <>
      {!online && (
        <div role="status" className="flex items-center gap-2 border-b border-warning/40 bg-surface px-4 py-1.5 text-[13px] text-warning">
          <WifiOff size={14} aria-hidden /> 目前離線。顯示的是最後載入的資料，恢復連線後會自動更新。
        </div>
      )}
      {online && health.isError && (
        <div role="alert" className="border-b border-error/40 bg-surface px-4 py-1.5 text-[13px] text-error">
          無法連線到 Radar API。請確認後端已啟動，再重新整理頁面。
        </div>
      )}
      {health.data?.fixture_mode && (
        <div role="status" className="border-b border-warning/40 bg-surface px-4 py-1.5 text-[13px] text-warning">
          測試模式：資料來源讀取的是錄製的 API 回應，不是即時資料。
        </div>
      )}
      {health.data && !health.data.worker.alive && (
        <div role="status" className="border-b border-border bg-surface px-4 py-1.5 text-[13px] text-fg-2">
          背景 Worker 未執行：排程與同步工作會留在佇列中。請執行 <code className="font-mono text-[12.5px]">radar worker</code> 或 Docker Compose。
        </div>
      )}
    </>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem("radar-sidebar") === "collapsed";
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => setMobileOpen(false), [location.pathname]);

  const toggle = () => {
    setCollapsed((value) => {
      try {
        localStorage.setItem("radar-sidebar", value ? "expanded" : "collapsed");
      } catch {
        /* ignore */
      }
      return !value;
    });
  };

  return (
    <div className="flex h-dvh min-h-0 bg-bg text-fg">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-sm focus:bg-elevated focus:px-3 focus:py-2">
        跳至主要內容
      </a>
      <aside
        className={cn(
          "hidden shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200 lg:flex",
          collapsed ? "w-14" : "w-56",
        )}
      >
        <div className={cn("flex h-12 items-center gap-2 border-b border-border", collapsed ? "justify-center" : "px-4")}>
          <Link to="/" className="flex items-center gap-2 text-fg" aria-label="Radar 總覽">
            <RadarMark size={24} animated />
            {!collapsed && <span className="text-[15px] font-semibold tracking-tight">Radar</span>}
          </Link>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <SidebarNav collapsed={collapsed} />
        </div>
        <div className={cn("border-t border-border p-2", collapsed && "flex justify-center")}>
          <IconButton label={collapsed ? "展開側欄" : "收合側欄"} onClick={toggle} size="sm">
            {collapsed ? <PanelLeftOpen size={16} aria-hidden /> : <PanelLeftClose size={16} aria-hidden />}
          </IconButton>
        </div>
      </aside>

      <Dialog open={mobileOpen} onOpenChange={setMobileOpen}>
        <DialogContent side="right" title="Radar" className="right-auto left-0 max-w-[280px] border-r border-l-0">
          <SidebarNav collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </DialogContent>
      </Dialog>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-border bg-surface px-3 md:px-4">
          <IconButton label="開啟選單" className="lg:hidden" onClick={() => setMobileOpen(true)}>
            <Menu size={18} aria-hidden />
          </IconButton>
          <Link to="/" className="flex items-center gap-2 lg:hidden" aria-label="Radar 總覽">
            <RadarMark size={22} />
          </Link>
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="flex h-8 max-w-md min-w-0 flex-1 cursor-pointer items-center gap-2 rounded-sm border border-border-strong bg-sunken px-2.5 text-left text-[13px] text-fg-3 transition-colors duration-[120ms] hover:text-fg-2 pointer-coarse:min-h-11"
            aria-label="搜尋與快速操作（Ctrl+K）"
          >
            <Search size={15} aria-hidden />
            <span className="truncate">搜尋訊號、痛點、機會或頁面…</span>
            <span className="ml-auto hidden items-center gap-0.5 sm:flex" aria-hidden>
              <Kbd>Ctrl</Kbd>
              <Kbd>K</Kbd>
            </span>
          </button>
          <div className="ml-auto flex items-center gap-1">
            <SyncButton />
            <NotificationsButton />
            <ThemeToggle />
          </div>
        </header>
        <StatusBanners />
        <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto focus:outline-none">
          {children}
        </main>
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
  );
}
