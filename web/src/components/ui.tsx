import type { ButtonHTMLAttributes, ReactNode } from "react";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export function Card({
  title,
  count,
  children,
  className,
}: {
  title?: ReactNode;
  count?: number;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cx("rounded-2xl border border-slate-200 bg-white p-5 shadow-sm", className)}>
      {title && (
        <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-slate-900">
          {title}
          {count !== undefined && (
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">{count}</span>
          )}
        </h2>
      )}
      {children}
    </section>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-pitch-600 text-white shadow-sm hover:bg-pitch-700 disabled:bg-pitch-600/60",
  secondary: "border border-slate-300 bg-white text-slate-700 shadow-xs hover:border-pitch-500 hover:text-pitch-700",
  ghost: "text-slate-500 hover:bg-slate-100 hover:text-slate-800",
  danger: "border border-rose-200 bg-white text-rose-700 hover:bg-rose-50",
};

export function Button({
  variant = "secondary",
  size = "md",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: "sm" | "md" | "lg";
}) {
  const sizes = { sm: "px-2.5 py-1 text-xs", md: "px-3.5 py-1.5 text-sm", lg: "px-5 py-2.5 text-sm" };
  return (
    <button
      type="button"
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-semibold whitespace-nowrap transition",
        "disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-pitch-500",
        VARIANTS[variant],
        sizes[size],
        className,
      )}
      {...props}
    />
  );
}

export function IconButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className="rounded-md p-1 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
    >
      <svg viewBox="0 0 20 20" className="size-4" fill="currentColor" aria-hidden="true">
        <path d="M6.3 5.3a1 1 0 0 1 1.4 0L10 7.6l2.3-2.3a1 1 0 1 1 1.4 1.4L11.4 9l2.3 2.3a1 1 0 0 1-1.4 1.4L10 10.4l-2.3 2.3a1 1 0 0 1-1.4-1.4L8.6 9 6.3 6.7a1 1 0 0 1 0-1.4Z" />
      </svg>
    </button>
  );
}

export function Field({ label, children, className }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={cx("flex flex-col gap-1 text-xs font-medium text-slate-500", className)}>
      {label}
      {children}
    </label>
  );
}

type Tone = "slate" | "rose" | "amber" | "sky" | "pitch";

const TONES: Record<Tone, string> = {
  slate: "bg-slate-100 text-slate-600",
  rose: "bg-rose-100 text-rose-700",
  amber: "bg-amber-100 text-amber-800",
  sky: "bg-sky-100 text-sky-700",
  pitch: "bg-pitch-100 text-pitch-800",
};

export function Tag({ tone = "slate", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={cx("inline-block rounded-md px-1.5 py-0.5 text-[11px] font-semibold", TONES[tone])}>
      {children}
    </span>
  );
}

export function Chip({ on, onToggle, children }: { on: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onToggle}
      className={cx(
        "rounded-full border px-2.5 py-0.5 text-xs font-medium transition",
        on
          ? "border-amber-400 bg-amber-50 text-amber-800"
          : "border-slate-200 bg-white text-slate-600 hover:border-slate-400",
      )}
    >
      {children}
    </button>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-sm font-medium text-rose-600">{children}</p>;
}

export function Muted({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cx("text-sm text-slate-500", className)}>{children}</p>;
}

export function Row({
  highlight,
  children,
  onRemove,
  removeLabel,
}: {
  highlight?: boolean;
  children: ReactNode;
  onRemove: () => void;
  removeLabel: string;
}) {
  return (
    <li
      className={cx(
        "flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-sm",
        highlight ? "bg-rose-50 ring-1 ring-rose-200" : "odd:bg-slate-50",
      )}
    >
      <span className="min-w-0">{children}</span>
      <IconButton label={removeLabel} onClick={onRemove} />
    </li>
  );
}

export function Spinner() {
  return (
    <span className="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white" aria-hidden="true" />
  );
}
