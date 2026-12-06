// Building blocks for long, document-style pages (Agent integration, Help Center).
import { Check, Copy, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { IconButton } from "./ui";

export function CodeBlock({ code, label, className }: { code: string; label: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      toast.success(`已複製${label}`);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      toast.error("無法存取剪貼簿：請手動選取文字複製。");
    }
  };
  return (
    <div className={cn("group relative min-w-0 rounded-sm border border-border bg-sunken", className)}>
      {/* Focusable so keyboard users can scroll long lines (WCAG 2.1.1). */}
      <pre tabIndex={0} className="overflow-x-auto rounded-sm px-3 py-2.5 pr-11 font-mono text-[12.5px] leading-5 whitespace-pre text-fg">
        <code>{code}</code>
      </pre>
      <div className="absolute top-1 right-1">
        <IconButton label={`複製${label}`} size="sm" onClick={copy}>
          {copied ? <Check size={14} aria-hidden className="text-success" /> : <Copy size={14} aria-hidden />}
        </IconButton>
      </div>
    </div>
  );
}

export interface NavEntry {
  id: string;
  label: string;
}

/** In-page navigation; highlights the section currently in view (the scroll container is <main id="main">). */
export function QuickNav({ items, label = "本頁導覽" }: { items: NavEntry[]; label?: string }) {
  const [active, setActive] = useState(items[0]?.id);
  useEffect(() => {
    const root = document.getElementById("main");
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]) setActive(visible[0].target.id);
      },
      { root, rootMargin: "0px 0px -70% 0px", threshold: 0 },
    );
    items.forEach((item) => {
      const el = document.getElementById(item.id);
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, [items]);
  return (
    <nav aria-label={label} className="min-w-0">
      <p className="mb-1.5 hidden text-[12px] font-medium text-fg-3 xl:block">{label}</p>
      <ul className="flex flex-wrap gap-1 xl:flex-col xl:gap-0.5">
        {items.map((item) => (
          <li key={item.id}>
            <a
              href={`#${item.id}`}
              aria-current={active === item.id ? "location" : undefined}
              className={cn(
                "inline-flex min-h-7 items-center rounded-sm px-2 text-[13px] transition-colors duration-[120ms] pointer-coarse:min-h-11 xl:flex",
                "max-xl:border max-xl:border-border",
                active === item.id ? "bg-accent-soft font-medium text-fg" : "text-fg-2 hover:bg-row-hover hover:text-fg",
              )}
            >
              {item.label}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Two-column document layout: sticky quick navigation on wide screens, wrapped links above content otherwise. */
export function DocLayout({ nav, children }: { nav: NavEntry[]; children: ReactNode }) {
  return (
    <div className="grid gap-4 px-4 py-4 md:px-6 xl:grid-cols-[200px_minmax(0,1fr)] xl:gap-8">
      <div className="xl:sticky xl:top-4 xl:self-start">
        <QuickNav items={nav} />
      </div>
      <div className="flex max-w-4xl min-w-0 flex-col gap-8">{children}</div>
    </div>
  );
}

export function DocSection({ id, title, description, children }: { id: string; title: string; description?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="min-w-0 scroll-mt-4">
      <h2 id={`${id}-title`} className="text-[16px] leading-6 font-semibold">
        {title}
      </h2>
      {description ? <p className="mt-0.5 text-[13.5px] text-fg-2">{description}</p> : null}
      <div className="mt-3 flex min-w-0 flex-col gap-3 text-[13.5px] leading-[22px]">{children}</div>
    </section>
  );
}

export function Callout({ icon: Icon, tone = "neutral", title, children }: { icon: LucideIcon; tone?: "neutral" | "warning" | "accent"; title: string; children: ReactNode }) {
  const tones = { neutral: "border-border text-fg-2", warning: "border-warning/40 text-warning", accent: "border-accent/40 text-accent" };
  return (
    <div role="note" className={cn("flex items-start gap-2.5 rounded-sm border bg-surface px-3 py-2.5", tones[tone])}>
      <Icon size={16} className="mt-0.5 shrink-0" aria-hidden />
      <div className="min-w-0 text-[13px] text-fg-2">
        <p className="font-medium text-fg">{title}</p>
        <div className="mt-0.5">{children}</div>
      </div>
    </div>
  );
}
