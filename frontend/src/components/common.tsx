import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bookmark, BookmarkCheck, CheckCircle2, CircleDashed, CircleSlash, Eye, EyeOff, ExternalLink as ExternalIcon, Loader2, RefreshCw, XCircle, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { formatDateTime, metricSummary, timeAgo, formatCompact } from "@/lib/format";
import { CONFIDENCE_LABELS, HEALTH_LABELS, JOB_STATUS_LABELS, SOURCE_LABELS } from "@/lib/labels";
import type { Confidence, TracePoint } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Button, IconButton, Skeleton, Tooltip } from "./ui";

export function RadarMark({ size = 24, animated = false, className }: { size?: number; animated?: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} className={cn("shrink-0", className)} aria-hidden>
      <g className={animated ? "radar-sweep" : undefined}>
        <path d="M16 16 L25.19 6.81 A13 13 0 0 0 13.74 3.2 Z" fill="var(--accent)" opacity="0.2" />
        <line x1="16" y1="16" x2="25.19" y2="6.81" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      </g>
      <path d="M26.65 8.54 A13 13 0 1 1 23.46 5.35" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      <circle cx="16" cy="16" r="7" fill="none" stroke="currentColor" strokeWidth="2" opacity="0.72" />
      <circle cx="16" cy="16" r="1.6" fill="currentColor" />
      <circle cx="23.07" cy="8.93" r="4.2" fill="none" stroke="var(--accent)" strokeWidth="1" opacity="0.45" />
      <circle cx="23.07" cy="8.93" r="2.4" fill="var(--accent)" />
    </svg>
  );
}

export function PageHeader({ title, description, actions, icon: Icon }: { title: string; description?: ReactNode; actions?: ReactNode; icon?: LucideIcon }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-4 py-3 md:px-6">
      <div className="min-w-0">
        <h1 className="flex items-center gap-2 text-[20px] leading-7 font-semibold">
          {Icon ? <Icon size={18} strokeWidth={1.75} className="text-fg-2" aria-hidden /> : null}
          {title}
        </h1>
        {description ? <p className="mt-0.5 max-w-3xl text-[13px] text-fg-2">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export function Section({ title, actions, children, className, id }: { title: string; actions?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section aria-labelledby={id} className={cn("min-w-0", className)}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 id={id} className="text-[14px] font-semibold">
          {title}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function EmptyState({ icon: Icon = CircleDashed, title, description, action }: { icon?: LucideIcon; title: string; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <Icon size={22} strokeWidth={1.75} className="text-fg-3" aria-hidden />
      <h2 className="text-[14px] font-medium">{title}</h2>
      {description ? <p className="max-w-md text-[13px] text-fg-2">{description}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : "發生未預期的錯誤。";
  return (
    <div role="alert" className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <XCircle size={22} strokeWidth={1.75} className="text-error" aria-hidden />
      <h2 className="text-[14px] font-medium">無法載入資料</h2>
      <p className="max-w-md text-[13px] text-fg-2">{message}</p>
      {onRetry ? (
        <Button size="sm" onClick={onRetry} className="mt-2">
          <RefreshCw size={14} aria-hidden /> 重試
        </Button>
      ) : null}
    </div>
  );
}

export function LoadingRows({ rows = 6, label = "載入中…" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-live="polite" className="divide-y divide-border">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-3 px-4 py-3">
          <Skeleton className="h-4 w-16" />
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-4 w-20" />
        </div>
      ))}
    </div>
  );
}

export function ScoreBar({ score, compact = false }: { score: number | null; compact?: boolean }) {
  if (score === null) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[12.5px] text-fg-3">
        <span className="tabular">—</span>
        {!compact && <span>證據不足</span>}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-2" aria-label={`分數 ${Math.round(score)} / 100`}>
      <span className="tabular w-7 text-right text-[13.5px] font-semibold">{Math.round(score)}</span>
      <span aria-hidden className={cn("h-1 overflow-hidden rounded-full bg-row-hover", compact ? "w-10" : "w-16")}>
        <span className="block h-full rounded-full bg-accent" style={{ width: `${Math.max(4, score)}%` }} />
      </span>
    </span>
  );
}

const confidenceLevel: Record<Confidence, number> = { insufficient: 0, low: 1, medium: 2, high: 3 };

export function ConfidenceMeter({ value, showLabel = true }: { value: Confidence; showLabel?: boolean }) {
  const level = confidenceLevel[value] ?? 0;
  return (
    <span className="inline-flex items-center gap-1.5" title={`證據可信度：${CONFIDENCE_LABELS[value]}`}>
      <span aria-hidden className="inline-flex gap-0.5">
        {[1, 2, 3].map((i) => (
          <span key={i} className={cn("h-2.5 w-1 rounded-[1px]", i <= level ? (level === 1 ? "bg-warning" : "bg-accent") : "bg-border-strong")} />
        ))}
      </span>
      {showLabel ? <span className="text-[12.5px] text-fg-2">{CONFIDENCE_LABELS[value]}</span> : <span className="sr-only">{CONFIDENCE_LABELS[value]}</span>}
    </span>
  );
}

/** Evidence Trace: one mark per evidence item on a time axis (demand ●, competition ■, feasibility ◆). */
// The trace axis is anchored at page load; minutes of drift are irrelevant on a 90-day axis.
const TRACE_ANCHOR = Date.now();

export function EvidenceTrace({ points, width = 140, height = 18, days = 90, now = TRACE_ANCHOR }: { points: TracePoint[]; width?: number; height?: number; days?: number; now?: number }) {
  const start = now - days * 86400_000;
  const dated = points.filter((p) => p.at);
  const counts = { demand: 0, competition: 0, feasibility: 0 };
  points.forEach((p) => (counts[p.kind] += 1));
  const description = `需求 ${counts.demand} 筆、競品 ${counts.competition} 筆、技術 ${counts.feasibility} 筆證據，時間軸涵蓋最近 ${days} 天`;
  const y = { demand: height / 2, competition: height / 2 - 5, feasibility: height / 2 + 5 };
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={description} className="shrink-0 overflow-visible">
      <line x1="0" x2={width} y1={height / 2} y2={height / 2} stroke="var(--border)" strokeWidth="1" />
      {dated.map((p, i) => {
        const t = Math.max(start, Math.min(now, new Date(p.at as string).getTime()));
        const x = ((t - start) / (now - start)) * (width - 6) + 3;
        if (p.kind === "competition") return <rect key={i} x={x - 2} y={y.competition - 2} width="4" height="4" fill="var(--warning)" opacity="0.9" />;
        if (p.kind === "feasibility") return <rect key={i} x={x - 2} y={y.feasibility - 2} width="4" height="4" transform={`rotate(45 ${x} ${y.feasibility})`} fill="var(--info)" opacity="0.9" />;
        return <circle key={i} cx={x} cy={y.demand} r="2.4" fill="var(--accent)" opacity="0.85" />;
      })}
    </svg>
  );
}

export function Sparkline({ values, width = 72, height = 20, label }: { values: number[]; width?: number; height?: number; label: string }) {
  if (!values.length) return null;
  const max = Math.max(1, ...values);
  const step = width / Math.max(1, values.length - 1);
  const points = values.map((v, i) => `${(i * step).toFixed(1)},${(height - 2 - (v / max) * (height - 4)).toFixed(1)}`).join(" ");
  return (
    <svg width={width} height={height} role="img" aria-label={label} className="shrink-0">
      <polyline points={points} fill="none" stroke="var(--accent)" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

const healthIcon: Record<string, { icon: LucideIcon; className: string }> = {
  healthy: { icon: CheckCircle2, className: "text-success" },
  succeeded: { icon: CheckCircle2, className: "text-success" },
  degraded: { icon: AlertTriangle, className: "text-warning" },
  failing: { icon: XCircle, className: "text-error" },
  failed: { icon: XCircle, className: "text-error" },
  disabled: { icon: CircleSlash, className: "text-fg-3" },
  cancelled: { icon: CircleSlash, className: "text-fg-3" },
  unknown: { icon: CircleDashed, className: "text-fg-3" },
  queued: { icon: CircleDashed, className: "text-info" },
  running: { icon: Loader2, className: "text-accent animate-spin" },
};

export function StatusPill({ status, kind = "health" }: { status: string; kind?: "health" | "job" }) {
  const meta = healthIcon[status] ?? healthIcon.unknown;
  const label = kind === "job" ? (JOB_STATUS_LABELS[status] ?? status) : (HEALTH_LABELS[status] ?? status);
  const Icon = meta.icon;
  return (
    <span className="inline-flex items-center gap-1.5 text-[12.5px] whitespace-nowrap">
      <Icon size={14} strokeWidth={2} className={meta.className} aria-hidden />
      <span className="text-fg-2">{label}</span>
    </span>
  );
}

export function SourceLabel({ sourceKey, name }: { sourceKey?: string | null; name?: string | null }) {
  return <span className="text-[12.5px] whitespace-nowrap text-fg-2">{name ?? SOURCE_LABELS[sourceKey ?? ""] ?? sourceKey ?? "—"}</span>;
}

export function TimeAgo({ iso, className }: { iso: string | null | undefined; className?: string }) {
  if (!iso) return <span className={cn("text-fg-3", className)}>—</span>;
  return (
    <time dateTime={iso} title={formatDateTime(iso)} className={cn("tabular text-[12.5px] whitespace-nowrap text-fg-3", className)}>
      {timeAgo(iso)}
    </time>
  );
}

export function Metrics({ metrics }: { metrics: Record<string, number> }) {
  const items = metricSummary(metrics);
  if (!items.length) return null;
  return (
    <span className="inline-flex items-center gap-2 text-[12.5px] text-fg-3">
      {items.map((m) => (
        <span key={m.label} className="tabular whitespace-nowrap">
          {formatCompact(m.value)} {m.label}
        </span>
      ))}
    </span>
  );
}

export function ExternalLink({ href, children, className, truncate = false }: { href: string | null | undefined; children: ReactNode; className?: string; truncate?: boolean }) {
  if (!href) return <span className={className}>{children}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={cn("inline-flex min-h-6 items-center gap-1 text-fg underline-offset-2 hover:text-accent hover:underline", truncate && "flex max-w-full min-w-0", className)}>
      {truncate ? <span className="min-w-0 truncate">{children}</span> : children}
      <ExternalIcon size={12} aria-hidden className="shrink-0 text-fg-3" />
      <span className="sr-only">（在新分頁開啟）</span>
    </a>
  );
}

type BookmarkType = "signal" | "opportunity" | "pain_cluster" | "startup" | "technology";

export function BookmarkButton({ type, id, active, size = "sm", invalidate }: { type: BookmarkType; id: number; active: boolean; size?: "sm" | "md"; invalidate?: string[][] }) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: () =>
      active
        ? api(`/bookmarks?target_type=${type}&target_id=${id}`, { method: "DELETE" })
        : api("/bookmarks", { method: "POST", json: { target_type: type, target_id: id } }),
    onSuccess: () => {
      toast.success(active ? "已取消收藏" : "已收藏");
      (invalidate ?? [[type === "signal" ? "signals" : type === "opportunity" ? "opportunities" : "pain-points"]]).forEach((key) =>
        queryClient.invalidateQueries({ queryKey: key }),
      );
      queryClient.invalidateQueries({ queryKey: ["signal"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  const Icon = active ? BookmarkCheck : Bookmark;
  return (
    <IconButton label={active ? "取消收藏" : "收藏"} size={size} aria-pressed={active} loading={mutation.isPending} onClick={(e) => { e.stopPropagation(); mutation.mutate(); }}>
      <Icon size={15} aria-hidden className={active ? "text-accent" : undefined} />
    </IconButton>
  );
}

export function WatchButton({ kind, targetId, query, watchId, label }: { kind: string; targetId?: number; query?: string; watchId: number | null; label?: string }) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: () =>
      watchId
        ? api(`/watchlist/${watchId}`, { method: "DELETE" })
        : api("/watchlist", { method: "POST", json: { kind, target_id: targetId, query, label } }),
    onSuccess: () => {
      toast.success(watchId ? "已停止追蹤" : "已開始追蹤，有新變化時會通知你");
      queryClient.invalidateQueries({ queryKey: ["watchlist"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  return (
    <Button size="sm" variant={watchId ? "secondary" : "secondary"} onClick={() => mutation.mutate()} loading={mutation.isPending} aria-pressed={Boolean(watchId)}>
      {watchId ? <EyeOff size={14} aria-hidden /> : <Eye size={14} aria-hidden />}
      {watchId ? "停止追蹤" : "追蹤"}
    </Button>
  );
}

export function Truncated({ text, lines = 2, className }: { text: string; lines?: 1 | 2 | 3; className?: string }) {
  const clamp = { 1: "line-clamp-1", 2: "line-clamp-2", 3: "line-clamp-3" }[lines];
  return (
    <Tooltip content={<span className="whitespace-pre-wrap">{text.slice(0, 400)}</span>}>
      <span className={cn(clamp, "break-words", className)}>{text}</span>
    </Tooltip>
  );
}
