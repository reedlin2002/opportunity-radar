const locale = "zh-TW";

const dateFmt = new Intl.DateTimeFormat(locale, { year: "numeric", month: "2-digit", day: "2-digit" });
const dateTimeFmt = new Intl.DateTimeFormat(locale, {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});
const shortDateFmt = new Intl.DateTimeFormat(locale, { month: "numeric", day: "numeric" });
const numberFmt = new Intl.NumberFormat(locale);
const compactFmt = new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 1 });
const relativeFmt = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });

export const formatDate = (iso: string | null | undefined) => (iso ? dateFmt.format(new Date(iso)) : "—");
export const formatDateTime = (iso: string | null | undefined) => (iso ? dateTimeFmt.format(new Date(iso)) : "—");
export const formatShortDate = (iso: string | null | undefined) => (iso ? shortDateFmt.format(new Date(iso)) : "—");
export const formatNumber = (n: number | null | undefined) => (n === null || n === undefined ? "—" : numberFmt.format(n));
export const formatCompact = (n: number | null | undefined) => (n === null || n === undefined ? "—" : compactFmt.format(n));

export function timeAgo(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "—";
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 60) return relativeFmt.format(Math.round(seconds), "second");
  if (abs < 3600) return relativeFmt.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return relativeFmt.format(Math.round(seconds / 3600), "hour");
  if (abs < 86400 * 30) return relativeFmt.format(Math.round(seconds / 86400), "day");
  if (abs < 86400 * 365) return relativeFmt.format(Math.round(seconds / (86400 * 30)), "month");
  return relativeFmt.format(Math.round(seconds / (86400 * 365)), "year");
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatScore(score: number | null | undefined): string {
  return score === null || score === undefined ? "—" : Math.round(score).toString();
}

export function engagement(metrics: Record<string, number>): number {
  return (metrics.points ?? 0) + (metrics.comments ?? 0) + (metrics.reactions ?? 0) + (metrics.stars ?? 0) + (metrics.likes ?? 0);
}

export function metricSummary(metrics: Record<string, number>): { label: string; value: number }[] {
  const labels: Record<string, string> = {
    points: "分",
    comments: "留言",
    reactions: "反應",
    stars: "星",
    likes: "讚",
    downloads: "下載",
    forks: "Fork",
  };
  return Object.entries(labels)
    .filter(([key]) => (metrics[key] ?? 0) > 0)
    .map(([key, label]) => ({ label, value: metrics[key] }))
    .slice(0, 3);
}
