"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Pencil,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import type { Draft, VerificationStatus } from "@/lib/types/echo";
import { formatShortDate, getConfidenceBand } from "@/lib/utils";

interface DraftReviewCardProps {
  draft: Draft;
  maxChars?: number;
  onApproveAndPublish: (draftId: string, versionId: string) => Promise<void>;
  onEdit: (draftId: string, content: string) => Promise<void>;
  onRegenerate: (draftId: string) => Promise<void>;
}

const verificationTone: Record<VerificationStatus, BadgeTone> = {
  supported: "emerald",
  partially_supported: "blue",
  contradicted: "red",
  unverified: "amber",
};

const DIMENSION_LABELS: {
  key: keyof Draft["versions"][number]["scoreBreakdown"];
  label: string;
  weight: string;
}[] = [
  { key: "factual", label: "Factual accuracy", weight: "30%" },
  { key: "relevance", label: "Audience relevance", weight: "20%" },
  { key: "voice", label: "Authenticity & voice", weight: "20%" },
  { key: "originality", label: "Originality", weight: "15%" },
  { key: "clarity", label: "Clarity", weight: "15%" },
];

export function DraftReviewCard({
  draft,
  maxChars = 280,
  onApproveAndPublish,
  onEdit,
  onRegenerate,
}: DraftReviewCardProps) {
  const version =
    draft.versions.find((v) => v.id === draft.currentVersionId) ?? draft.versions[0];

  const [isEditing, setIsEditing] = useState(false);
  const [editText, setEditText] = useState(version.content);
  const [busyAction, setBusyAction] = useState<"publish" | "edit" | "regen" | null>(
    null
  );

  const failedGates = version.hardGateResults.filter((g) => !g.passed);
  const isBlocked = draft.status === "blocked" || failedGates.length > 0;
  const isPublished = draft.status === "published";
  const band = getConfidenceBand(version.confidenceScore);

  const unverifiedClaims = version.evidence.filter(
    (e) => e.verificationStatus === "unverified" || e.verificationStatus === "contradicted"
  );

  const handleSaveEdit = async () => {
    setBusyAction("edit");
    try {
      await onEdit(draft.id, editText);
      setIsEditing(false);
    } finally {
      setBusyAction(null);
    }
  };

  const handlePublish = async () => {
    setBusyAction("publish");
    try {
      await onApproveAndPublish(draft.id, version.id);
    } finally {
      setBusyAction(null);
    }
  };

  const handleRegenerate = async () => {
    setBusyAction("regen");
    try {
      await onRegenerate(draft.id);
      setIsEditing(false);
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <Panel className="overflow-hidden">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800/80 bg-[#0d0d10] px-4 py-2.5">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="truncate text-xs font-medium text-zinc-100">
            {draft.title}
          </span>
          <Badge tone="neutral" className="font-mono">
            v{version.versionNumber}
          </Badge>
          <Badge
            tone={
              isPublished
                ? "emerald"
                : isBlocked
                ? "red"
                : "blue"
            }
          >
            {isPublished
              ? draft.publishingOperation?.isMock
                ? "Published (Mock)"
                : "Published"
              : isBlocked
              ? "Blocked by hard gate"
              : "Awaiting approval"}
          </Badge>
        </div>
        <div className="flex items-center gap-3 text-[11px] text-zinc-400">
          <span className="font-mono">{formatShortDate(version.createdAt)}</span>
          <Badge tone={band.tone} className="font-mono tabular-nums">
            {Math.round(version.confidenceScore)}/100 · {band.label}
          </Badge>
        </div>
      </div>

      {/* Body */}
      <div className="grid gap-4 p-4 lg:grid-cols-12">
        {/* Left: Post Content & Actions */}
        <div className="space-y-3 lg:col-span-7">
          {isEditing ? (
            <div className="space-y-2">
              <Textarea
                rows={5}
                value={editText}
                onChange={(e) => setEditText(e.target.value)}
                aria-label="Edit draft content"
              />
              <div className="flex items-center justify-between text-[11px]">
                <span
                  className={
                    editText.length > maxChars
                      ? "font-mono text-red-400"
                      : "font-mono text-zinc-400"
                  }
                >
                  {editText.length} / {maxChars} chars
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setEditText(version.content);
                      setIsEditing(false);
                    }}
                  >
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={busyAction !== null || editText.trim().length === 0}
                    onClick={handleSaveEdit}
                  >
                    {busyAction === "edit" ? "Saving..." : "Save as New Version"}
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-md border border-zinc-800/80 bg-[#09090b] p-3.5">
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-zinc-100">
                {version.content}
              </p>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-zinc-800/70 pt-2 text-[11px] text-zinc-500">
                <span className="font-mono tabular-nums">
                  {version.characterCount} / {maxChars} chars
                </span>
                <span>Audience: {version.audienceContext}</span>
              </div>
            </div>
          )}

          {/* Hard-gate Block Alert */}
          {isBlocked ? (
            <div className="rounded-md border border-red-900/60 bg-red-950/25 p-3 text-xs text-red-200">
              <div className="flex items-center gap-1.5 font-medium">
                <ShieldAlert className="h-3.5 w-3.5 text-red-400" />
                <span>Hard policy gate blocked approval</span>
              </div>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[11px] text-red-300/90">
                {failedGates.map((g) => (
                  <li key={g.gate}>
                    <span className="font-medium">{g.gate}:</span>{" "}
                    {g.reason ?? "Failed required check."}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {/* Similarity Warning */}
          {version.similarityWarning ? (
            <div className="rounded-md border border-amber-900/50 bg-amber-950/20 p-2.5 text-[11px] text-amber-200">
              <div className="flex items-center gap-1.5 font-medium">
                <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                <span>
                  Similarity notice ({Math.round(version.similarityWarning.similarityScore * 100)}%
                  overlap with prior post {version.similarityWarning.similarPostId})
                </span>
              </div>
              <p className="mt-1 text-amber-300/80">{version.similarityWarning.excerpt}</p>
            </div>
          ) : null}

          {/* Unverified Claims */}
          {unverifiedClaims.length > 0 ? (
            <div className="rounded-md border border-amber-900/50 bg-amber-950/15 p-2.5 text-[11px] text-amber-200">
              <span className="font-medium">Claims requiring verification:</span>
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-amber-300/85">
                {unverifiedClaims.map((c) => (
                  <li key={c.id}>{c.claim}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {/* Action Bar */}
          {!isPublished ? (
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busyAction !== null}
                  onClick={() => {
                    setEditText(version.content);
                    setIsEditing((prev) => !prev);
                  }}
                >
                  <Pencil className="h-3 w-3" />
                  Edit
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busyAction !== null}
                  onClick={handleRegenerate}
                >
                  <RefreshCw className="h-3 w-3" />
                  {busyAction === "regen" ? "Regenerating..." : "Regenerate"}
                </Button>
              </div>
              <Button
                size="sm"
                variant="primary"
                disabled={isBlocked || isEditing || busyAction !== null}
                onClick={handlePublish}
              >
                <Send className="h-3 w-3" />
                {busyAction === "publish" ? "Publishing..." : "Approve & Publish"}
              </Button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-emerald-900/50 bg-emerald-950/20 px-3 py-2 text-[11px] text-emerald-200">
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                <span>
                  Approved {formatShortDate(draft.approval?.approvedAt ?? draft.updatedAt)} · Op{" "}
                  <span className="font-mono">{draft.publishingOperation?.id}</span>
                  {draft.publishingOperation?.isMock ? " (Mock adapter — not sent to live X)" : ""}
                </span>
              </span>
              {draft.publishingOperation?.providerPostUrl ? (
                <a
                  href={draft.publishingOperation.providerPostUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-blue-300 hover:underline"
                >
                  View on X
                  <ExternalLink className="h-3 w-3" />
                </a>
              ) : null}
            </div>
          )}
        </div>

        {/* Right: Confidence Gauge, Score Breakdown, Hard Gates & Evidence */}
        <div className="space-y-3 border-t border-zinc-800/80 pt-3 lg:col-span-5 lg:border-t-0 lg:border-l lg:pl-4 lg:pt-0">
          {/* Confidence Gauge */}
          <div className="flex items-center gap-3 rounded-md border border-zinc-800/80 bg-[#09090b] p-3">
            <svg viewBox="0 0 44 44" className="h-12 w-12 shrink-0" aria-hidden="true">
              <circle
                cx="22"
                cy="22"
                r="18"
                fill="none"
                stroke="#27272a"
                strokeWidth="4"
              />
              <circle
                cx="22"
                cy="22"
                r="18"
                fill="none"
                stroke={
                  isBlocked
                    ? "#ef4444"
                    : version.confidenceScore >= 90
                    ? "#10b981"
                    : version.confidenceScore >= 80
                    ? "#3b82f6"
                    : "#f59e0b"
                }
                strokeWidth="4"
                strokeLinecap="round"
                strokeDasharray={`${Math.round((version.confidenceScore / 100) * 113.1)} 113.1`}
                transform="rotate(-90 22 22)"
              />
              <text
                x="22"
                y="25"
                textAnchor="middle"
                className="fill-zinc-100 font-mono text-[11px] font-semibold"
              >
                {Math.round(version.confidenceScore)}
              </text>
            </svg>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-zinc-100">
                  {band.label}
                </span>
                <span className="font-mono text-[10px] text-zinc-500">
                  {version.evaluationVersion}
                </span>
              </div>
              <p className="mt-0.5 text-[10px] text-zinc-400">
                Heuristic review aid only — never auto-publishes.
              </p>
            </div>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                Dimension Breakdown
              </span>
            </div>
            <div className="space-y-1.5">
              {DIMENSION_LABELS.map((dim) => {
                const value = version.scoreBreakdown[dim.key];
                return (
                  <div key={dim.key} className="space-y-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-zinc-300">
                        {dim.label}{" "}
                        <span className="text-zinc-500">({dim.weight})</span>
                      </span>
                      <span className="font-mono text-zinc-200 tabular-nums">
                        {value}
                      </span>
                    </div>
                    <div className="h-1 w-full overflow-hidden rounded-full bg-zinc-800">
                      <div
                        className="h-full bg-blue-500/80"
                        style={{ width: `${value}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="border-t border-zinc-800/80 pt-3">
            <span className="block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
              Hard Policy Gates ({version.hardGateResults.length})
            </span>
            <div className="mt-1.5 space-y-1">
              {version.hardGateResults.map((gate) => (
                <div
                  key={gate.gate}
                  className="flex items-center justify-between gap-2 text-[11px]"
                >
                  <span className="truncate text-zinc-300">{gate.gate}</span>
                  {gate.passed ? (
                    <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] text-emerald-400">
                      <ShieldCheck className="h-3 w-3" />
                      PASS
                    </span>
                  ) : (
                    <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] text-red-400">
                      <ShieldAlert className="h-3 w-3" />
                      BLOCK
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="border-t border-zinc-800/80 pt-3">
            <span className="block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
              Evidence Sources ({version.evidence.length})
            </span>
            {version.evidence.length === 0 ? (
              <p className="mt-1.5 text-[11px] text-zinc-500">
                No evidence records attached to this version.
              </p>
            ) : (
              <div className="mt-2 space-y-2">
                {version.evidence.map((ev) => (
                  <div
                    key={ev.id}
                    className="rounded border border-zinc-800/80 bg-[#09090b] p-2 text-[11px]"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-medium text-zinc-200">{ev.claim}</p>
                      <Badge tone={verificationTone[ev.verificationStatus]}>
                        {ev.verificationStatus.replace("_", " ")}
                      </Badge>
                    </div>
                    <p className="mt-1 text-zinc-400">{ev.evidenceNote}</p>
                    {ev.sourceUrl ? (
                      <a
                        href={ev.sourceUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-1 inline-flex items-center gap-1 font-mono text-[10px] text-blue-400 hover:underline"
                      >
                        {ev.publisherDomain ?? ev.sourceTitle}
                        <ExternalLink className="h-2.5 w-2.5" />
                      </a>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </Panel>
  );
}
