// Small shadcn-style primitives built on Radix. Only what the product uses.
import * as DialogPrimitive from "@radix-ui/react-dialog";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { X } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md";

const variants: Record<Variant, string> = {
  primary: "bg-accent text-on-accent hover:bg-accent-strong border border-transparent font-medium",
  secondary: "bg-surface text-fg border border-border-strong hover:bg-row-hover",
  ghost: "text-fg-2 hover:text-fg hover:bg-row-hover border border-transparent",
  danger: "bg-surface text-error border border-border-strong hover:bg-row-hover",
};
const sizes: Record<Size, string> = { sm: "h-7 px-2.5 text-[13px] gap-1.5", md: "h-8 px-3 text-[13.5px] gap-2" };

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", className, loading, disabled, children, ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-sm whitespace-nowrap transition-[background-color,color,border-color] duration-[120ms] disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer pointer-coarse:min-h-11",
        variants[variant],
        sizes[size],
        className,
      )}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {children}
    </button>
  );
});

export const IconButton = forwardRef<HTMLButtonElement, ButtonProps & { label: string; tooltip?: boolean }>(function IconButton(
  { label, tooltip = true, className, variant = "ghost", size = "md", ...props },
  ref,
) {
  const button = (
    <Button
      ref={ref}
      aria-label={label}
      variant={variant}
      size={size}
      className={cn(size === "sm" ? "w-7 px-0" : "w-8 px-0", "pointer-coarse:min-w-11", className)}
      {...props}
    />
  );
  return tooltip ? <Tooltip content={label}>{button}</Tooltip> : button;
});

export function Tooltip({ content, children, side = "top" }: { content: ReactNode; children: ReactNode; side?: "top" | "bottom" | "left" | "right" }) {
  return (
    <TooltipPrimitive.Root delayDuration={350}>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side={side}
          sideOffset={6}
          className="z-50 max-w-xs rounded-xs bg-elevated px-2 py-1 text-[12.5px] text-fg shadow-pop"
        >
          {content}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}

export const TooltipProvider = TooltipPrimitive.Provider;

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...props }, ref) {
  return (
    <input
      ref={ref}
      className={cn(
        "h-8 w-full min-w-0 rounded-sm border border-border-strong bg-sunken px-2.5 text-[13.5px] text-fg placeholder:text-fg-3 focus-visible:border-accent pointer-coarse:min-h-11",
        className,
      )}
      {...props}
    />
  );
});

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...props }, ref) {
  return (
    <textarea
      ref={ref}
      className={cn(
        "w-full min-w-0 rounded-sm border border-border-strong bg-sunken px-2.5 py-2 text-[13.5px] text-fg placeholder:text-fg-3 focus-visible:border-accent",
        className,
      )}
      {...props}
    />
  );
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...props }, ref) {
  return (
    <select
      ref={ref}
      className={cn(
        "h-8 min-w-0 cursor-pointer rounded-sm border border-border-strong bg-sunken px-2 text-[13.5px] text-fg focus-visible:border-accent pointer-coarse:min-h-11",
        className,
      )}
      {...props}
    >
      {children}
    </select>
  );
});

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: ReactNode; children: ReactNode; htmlFor: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <label htmlFor={htmlFor} className="text-[12.5px] font-medium text-fg-2">
        {label}
      </label>
      {children}
      {hint ? <p className="text-[12.5px] text-fg-3">{hint}</p> : null}
    </div>
  );
}

export function Badge({ children, tone = "neutral", className, title }: { children: ReactNode; tone?: "neutral" | "accent" | "success" | "warning" | "error" | "info"; className?: string; title?: string }) {
  const tones = {
    neutral: "border-border text-fg-2",
    accent: "border-accent/40 text-accent",
    success: "border-success/40 text-success",
    warning: "border-warning/40 text-warning",
    error: "border-error/40 text-error",
    info: "border-info/40 text-info",
  };
  return (
    <span title={title} className={cn("inline-flex max-w-full items-center gap-1 truncate rounded-xs border px-1.5 py-px text-[12px] leading-[18px]", tones[tone], className)}>
      {children}
    </span>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="rounded-xs border border-border bg-sunken px-1 font-sans text-[11.5px] leading-4 text-fg-2">{children}</kbd>;
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-xs bg-row-hover", className)} />;
}

export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (value: T) => void; options: { value: T; label: string; icon?: ReactNode }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-sm border border-border-strong bg-sunken p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="radio"
          aria-checked={value === option.value}
          onClick={() => onChange(option.value)}
          className={cn(
            "inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-xs px-2 text-[13px] transition-colors duration-[120ms] pointer-coarse:min-h-10",
            value === option.value ? "bg-elevated text-fg shadow-[0_0_0_1px_var(--border)]" : "text-fg-2 hover:text-fg",
          )}
        >
          {option.icon}
          <span>{option.label}</span>
        </button>
      ))}
    </div>
  );
}

export const Dialog = DialogPrimitive.Root;
export const DialogTrigger = DialogPrimitive.Trigger;
export const DialogClose = DialogPrimitive.Close;

export function DialogContent({ title, description, children, className, side }: { title: string; description?: string; children: ReactNode; className?: string; side?: "right" | "center" }) {
  const isSheet = side === "right";
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/50 data-[state=open]:animate-in" />
      <DialogPrimitive.Content
        className={cn(
          "scroll-area fixed z-50 flex flex-col bg-elevated text-fg shadow-pop focus:outline-none",
          isSheet
            ? "inset-y-0 right-0 w-full max-w-[560px] border-l border-border transition-transform duration-200"
            : "top-1/2 left-1/2 max-h-[85vh] w-[min(640px,calc(100vw-24px))] -translate-x-1/2 -translate-y-1/2 rounded-md",
          className,
        )}
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-4 py-3">
          <div className="min-w-0">
            <DialogPrimitive.Title className="text-[15px] font-semibold">{title}</DialogPrimitive.Title>
            {description ? <DialogPrimitive.Description className="mt-0.5 text-[13px] text-fg-2">{description}</DialogPrimitive.Description> : null}
          </div>
          <DialogPrimitive.Close asChild>
            <IconButton label="關閉" tooltip={false} size="sm">
              <X size={16} aria-hidden />
            </IconButton>
          </DialogPrimitive.Close>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}
