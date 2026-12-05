import { motion } from "framer-motion";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

import { cn } from "../lib/cn";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  type = "button",
  ...props
}: ButtonProps) {
  const variants = {
    primary:
      "bg-[#a78b71] text-[#0a0a0a] font-semibold border border-[#e8d5b7]/40 hover:bg-[#c9b8a0] shadow-[0_0_24px_rgba(167,139,113,0.2)] disabled:opacity-45",
    secondary:
      "bg-white/[0.06] text-[#f5f5f5] border border-white/20 hover:bg-white/[0.11] hover:border-[#a78b71]/60 disabled:opacity-45",
    ghost: "bg-transparent text-[#c9b8a0] hover:bg-white/[0.06] hover:text-[#e8d5b7] disabled:opacity-45",
    danger: "bg-[#7f1d1d]/80 text-[#fecaca] border border-[#ef4444]/30 hover:bg-[#991b1b] disabled:opacity-45",
  };
  const sizes = {
    sm: "h-9 px-3.5 text-sm rounded-xl",
    md: "h-10 px-4 text-sm rounded-xl",
    lg: "h-12 px-6 text-base rounded-2xl",
  };

  return (
    <button
      type={type}
      className={cn(
        "inline-flex items-center justify-center gap-2 font-medium transition-all duration-200 ease-[cubic-bezier(0.4,0,0.2,1)] cursor-pointer disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
    />
  );
}

export function GlassPanel({
  children,
  gold = false,
  className,
}: {
  children: ReactNode;
  gold?: boolean;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: [0.4, 0, 0.2, 1] }}
      className={cn(
        "rounded-2xl p-5 sm:p-6 shadow-[0_12px_40px_rgba(0,0,0,0.45)]",
        gold ? "kn-glass-gold" : "kn-glass",
        className,
      )}
    >
      {children}
    </motion.div>
  );
}

export function EditorialHeader({
  eyebrow,
  title,
  italicAccent,
  subtitle,
  actions,
}: {
  eyebrow?: string;
  title: string;
  italicAccent?: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between border-b border-white/10 pb-6">
      <div className="space-y-2 max-w-2xl">
        {eyebrow && (
          <p className="text-[11px] font-medium uppercase tracking-[0.2em] text-[#a78b71]">
            {eyebrow}
          </p>
        )}
        <h1 className="font-editorial text-editorial-title font-medium text-[#f5f5f5]">
          {title}{" "}
          {italicAccent && <em className="italic font-normal text-[#e8d5b7]">{italicAccent}</em>}
        </h1>
        {subtitle && <p className="text-editorial-subtitle text-[#a1a1aa]">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-3 shrink-0">{actions}</div>}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "gold" | "green" | "amber" | "red";
}) {
  const tones = {
    neutral: "bg-white/[0.04] text-[#c9b8a0] border-white/12",
    gold: "bg-[#a78b71]/15 text-[#e8d5b7] border-[#a78b71]/35",
    green: "bg-emerald-950/60 text-emerald-300 border-emerald-500/30",
    amber: "bg-amber-950/50 text-amber-200 border-amber-500/30",
    red: "bg-rose-950/60 text-rose-200 border-rose-500/35",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        tones[tone],
      )}
    >
      {children}
    </span>
  );
}

export function Input({
  label,
  id,
  error,
  hint,
  className,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  id: string;
  error?: string;
  hint?: string;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-[#e8d5b7]">
        {label}
      </label>
      <input
        id={id}
        className={cn(
          "w-full rounded-xl border bg-[#111111] px-3.5 py-2.5 text-sm text-[#f5f5f5] placeholder:text-[#71717a] transition-colors",
          error ? "border-rose-500/70" : "border-white/12 focus:border-[#a78b71]",
          className,
        )}
        aria-invalid={Boolean(error)}
        {...props}
      />
      {hint && !error && <p className="text-xs text-[#a1a1aa]">{hint}</p>}
      {error && (
        <p className="text-xs font-medium text-rose-300" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function Select({
  label,
  id,
  error,
  children,
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  label: string;
  id: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-sm font-medium text-[#e8d5b7]">
          {label}
        </label>
      )}
      <select
        id={id}
        className={cn(
          "w-full rounded-xl border bg-[#111111] px-3.5 py-2.5 text-sm text-[#f5f5f5] transition-colors",
          error ? "border-rose-500/70" : "border-white/12 focus:border-[#a78b71]",
          className,
        )}
        aria-invalid={Boolean(error)}
        {...props}
      >
        {children}
      </select>
      {error && (
        <p className="text-xs font-medium text-rose-300" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function Textarea({
  label,
  id,
  error,
  className,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & {
  label: string;
  id: string;
  error?: string;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-[#e8d5b7]">
        {label}
      </label>
      <textarea
        id={id}
        className={cn(
          "w-full rounded-xl border bg-[#111111] px-3.5 py-2.5 text-sm text-[#f5f5f5] placeholder:text-[#71717a] transition-colors",
          error ? "border-rose-500/70" : "border-white/12 focus:border-[#a78b71]",
          className,
        )}
        aria-invalid={Boolean(error)}
        {...props}
      />
      {error && (
        <p className="text-xs font-medium text-rose-300" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("animate-pulse rounded-xl bg-white/[0.06]", className)}
      aria-hidden="true"
    />
  );
}

export function LoadingState({ count = 3 }: { count?: number }) {
  return (
    <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="kn-glass rounded-2xl p-6 space-y-3">
          <Skeleton className="h-3.5 w-24" />
          <Skeleton className="h-7 w-40" />
          <Skeleton className="h-4 w-full" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-[#a78b71]/30 bg-white/[0.02] p-8 text-center">
      {icon && (
        <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-2xl border border-[#a78b71]/30 bg-[#a78b71]/10 text-[#e8d5b7]">
          {icon}
        </div>
      )}
      <h3 className="font-editorial text-lg font-medium text-[#f5f5f5]">{title}</h3>
      <p className="mx-auto mt-1.5 max-w-md text-sm text-[#a1a1aa]">{description}</p>
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  );
}

export function AlertBanner({
  tone = "info",
  title,
  message,
}: {
  tone?: "info" | "error" | "success" | "warning";
  title?: string;
  message: string;
}) {
  const styles = {
    info: "border-[#a78b71]/30 bg-[#a78b71]/10 text-[#e8d5b7]",
    error: "border-rose-500/35 bg-rose-950/40 text-rose-200",
    success: "border-emerald-500/35 bg-emerald-950/40 text-emerald-200",
    warning: "border-amber-500/35 bg-amber-950/40 text-amber-200",
  };
  const Icon =
    tone === "error" || tone === "warning"
      ? AlertCircle
      : tone === "success"
        ? CheckCircle2
        : Info;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-3 rounded-2xl border px-4 py-3.5 text-sm", styles[tone])}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="space-y-0.5">
        {title && <p className="font-semibold">{title}</p>}
        <p className="opacity-95">{message}</p>
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  onConfirm,
  onCancel,
  isBusy = false,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
  isBusy?: boolean;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
    >
      <div className="w-full max-w-md rounded-2xl border border-[#a78b71]/35 bg-[#111111] p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-4">
          <h2 id="confirm-dialog-title" className="font-editorial text-xl font-medium text-[#f5f5f5]">
            {title}
          </h2>
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg p-1 text-[#a1a1aa] hover:bg-white/10 hover:text-white"
            aria-label="Close dialog"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <p className="mt-2.5 text-sm text-[#a1a1aa]">{description}</p>
        <div className="mt-6 flex justify-end gap-2.5">
          <Button variant="secondary" onClick={onCancel} disabled={isBusy}>
            {cancelLabel}
          </Button>
          <Button onClick={onConfirm} disabled={isBusy}>
            {isBusy ? "Submitting..." : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
