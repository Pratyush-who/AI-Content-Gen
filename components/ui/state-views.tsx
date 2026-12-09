"use client";

import { AlertCircle, CheckCircle2, Info, Loader2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/card";

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label={label}>
      <Panel className="flex items-center gap-2 px-4 py-3 text-xs text-zinc-400">
        <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-400" />
        <span>{label}</span>
      </Panel>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((idx) => (
          <Panel key={idx} className="space-y-2 p-3.5">
            <div className="h-3 w-20 animate-pulse rounded bg-zinc-800/80" />
            <div className="h-5 w-14 animate-pulse rounded bg-zinc-800/60" />
            <div className="h-2.5 w-28 animate-pulse rounded bg-zinc-900" />
          </Panel>
        ))}
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <Panel className="flex flex-col items-center justify-center gap-2 p-8 text-center">
      <p className="text-sm font-medium text-zinc-200">{title}</p>
      <p className="max-w-md text-xs text-zinc-400">{description}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </Panel>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <Panel className="flex items-center justify-between gap-3 border-red-900/60 bg-red-950/20 p-4">
      <div className="flex items-center gap-2 text-xs text-red-300">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry ? (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          Retry
        </Button>
      ) : null}
    </Panel>
  );
}

export function StatusBanner({
  tone,
  message,
  onDismiss,
}: {
  tone: "success" | "error" | "info";
  message: string;
  onDismiss: () => void;
}) {
  const styles =
    tone === "success"
      ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-200"
      : tone === "error"
      ? "border-red-900/60 bg-red-950/30 text-red-200"
      : "border-blue-900/60 bg-blue-950/30 text-blue-200";

  const Icon =
    tone === "success" ? CheckCircle2 : tone === "error" ? AlertCircle : Info;

  return (
    <div
      role="status"
      className={`flex items-center justify-between gap-3 rounded-md border px-3 py-2 text-xs ${styles}`}
    >
      <div className="flex items-center gap-2">
        <Icon className="h-3.5 w-3.5 shrink-0" />
        <span>{message}</span>
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="rounded p-0.5 opacity-70 hover:opacity-100"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
