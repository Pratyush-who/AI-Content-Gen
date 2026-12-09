import * as React from "react";
import { cn } from "@/lib/utils";

export type BadgeTone = "neutral" | "blue" | "emerald" | "amber" | "red";

const toneClasses: Record<BadgeTone, string> = {
  neutral: "bg-zinc-900 text-zinc-300 border-zinc-800",
  blue: "bg-blue-950/60 text-blue-300 border-blue-900/60",
  emerald: "bg-emerald-950/60 text-emerald-300 border-emerald-900/60",
  amber: "bg-amber-950/60 text-amber-300 border-amber-900/60",
  red: "bg-red-950/60 text-red-300 border-red-900/60",
};

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium leading-none tracking-tight",
        toneClasses[tone],
        className
      )}
    >
      {children}
    </span>
  );
}
