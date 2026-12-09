import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatRelativeTime(isoString: string): string {
  const date = new Date(isoString);
  const diffMs = Date.now() - date.getTime();
  const diffMins = Math.floor(diffMs / 60_000);
  if (diffMins < 1) return "just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  return `${diffDays}d ago`;
}

export function formatShortDate(isoString: string): string {
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(isoString));
}

export function getConfidenceBand(score: number): {
  label: string;
  tone: "emerald" | "blue" | "amber" | "red";
} {
  if (score >= 90) return { label: "Strong candidate", tone: "emerald" };
  if (score >= 80) return { label: "Good candidate", tone: "blue" };
  if (score >= 70) return { label: "Needs improvement", tone: "amber" };
  return { label: "Weak candidate", tone: "red" };
}
