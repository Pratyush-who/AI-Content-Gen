"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import { DraftReviewCard } from "@/components/draft/draft-review-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

export default function ContentStudioPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);
  const settings = useEchoStore((s) => s.settings);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const draftsQuery = useQuery({ queryKey: ["drafts"], queryFn: echoApi.getDrafts });

  const approveMutation = useMutation({
    mutationFn: ({ draftId, versionId }: { draftId: string; versionId: string }) =>
      echoApi.approveAndPublish(draftId, versionId),
    onSuccess: (draft) => {
      queryClient.invalidateQueries({ queryKey: ["drafts"] });
      setBanner({
        tone: "success",
        message: `Approved ${draft.id} (${draft.currentVersionId}). Mock publishing operation recorded — not sent to live X.`,
      });
    },
    onError: (err) => {
      setBanner({
        tone: "error",
        message: err instanceof Error ? err.message : "Approval failed.",
      });
    },
  });

  const editMutation = useMutation({
    mutationFn: ({ draftId, content }: { draftId: string; content: string }) =>
      echoApi.editDraft(draftId, content),
    onSuccess: (draft) => {
      queryClient.invalidateQueries({ queryKey: ["drafts"] });
      setBanner({
        tone: "info",
        message: `Saved new version ${draft.currentVersionId}. Prior approvals invalidated.`,
      });
    },
  });

  const regenerateMutation = useMutation({
    mutationFn: (draftId: string) => echoApi.regenerateDraft(draftId),
    onSuccess: (draft) => {
      queryClient.invalidateQueries({ queryKey: ["drafts"] });
      setBanner({
        tone: "info",
        message: `Regenerated draft as ${draft.currentVersionId}.`,
      });
    },
  });

  const generateNewJob = useMutation({
    mutationFn: () =>
      echoApi.triggerJob("generate_drafts", "Generate candidate post in Content Studio"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      setBanner({
        tone: "info",
        message: "Draft generation job queued (mock mode).",
      });
    },
  });

  if (draftsQuery.isLoading) return <LoadingState label="Loading Content Studio..." />;
  if (draftsQuery.isError) {
    return (
      <ErrorState
        message="Failed to load drafts."
        onRetry={() => draftsQuery.refetch()}
      />
    );
  }

  const drafts = draftsQuery.data ?? [];
  const activeDraft =
    drafts.find((d) => d.id === selectedId) ??
    drafts.find((d) => d.status === "pending_review") ??
    drafts[0];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight text-zinc-100">
            Content Studio
          </h1>
          <p className="text-xs text-zinc-400">
            Inspect confidence breakdown, verify sources, edit versions, and approve for publishing
          </p>
        </div>
        <Button
          size="sm"
          variant="primary"
          disabled={generateNewJob.isPending}
          onClick={() => generateNewJob.mutate()}
        >
          <Sparkles className="h-3.5 w-3.5" />
          New Draft Job
        </Button>
      </div>

      {drafts.length === 0 ? (
        <EmptyState
          title="No drafts yet"
          description="Run a draft generation job from the Dashboard or Content Studio to review candidates."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Draft Selector List */}
          <Panel className="h-fit lg:col-span-3">
            <div className="border-b border-zinc-800/80 px-3 py-2.5 text-[11px] font-medium uppercase tracking-wider text-zinc-400">
              Drafts ({drafts.length})
            </div>
            <div className="divide-y divide-zinc-800/80">
              {drafts.map((d) => {
                const v =
                  d.versions.find((ver) => ver.id === d.currentVersionId) ??
                  d.versions[0];
                const selected = activeDraft?.id === d.id;
                return (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => setSelectedId(d.id)}
                    className={`w-full space-y-1 px-3 py-2.5 text-left transition-colors ${
                      selected
                        ? "bg-zinc-900 text-zinc-100"
                        : "text-zinc-400 hover:bg-zinc-900/40 hover:text-zinc-200"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-medium">{d.title}</span>
                      <span className="font-mono text-[11px] text-zinc-300 tabular-nums">
                        {Math.round(v.confidenceScore)}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="font-mono text-zinc-500">v{v.versionNumber}</span>
                      <Badge
                        tone={
                          d.status === "published"
                            ? "emerald"
                            : d.status === "blocked"
                            ? "red"
                            : "blue"
                        }
                      >
                        {d.status.replace("_", " ")}
                      </Badge>
                    </div>
                  </button>
                );
              })}
            </div>
          </Panel>

          {/* Active Draft Studio */}
          <div className="lg:col-span-9">
            {activeDraft ? (
              <DraftReviewCard
                key={activeDraft.currentVersionId}
                draft={activeDraft}
                maxChars={settings.maxCharacterLimit}
                onApproveAndPublish={async (draftId, versionId) => {
                  await approveMutation.mutateAsync({ draftId, versionId });
                }}
                onEdit={async (draftId, content) => {
                  await editMutation.mutateAsync({ draftId, content });
                }}
                onRegenerate={async (draftId) => {
                  await regenerateMutation.mutateAsync(draftId);
                }}
              />
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
