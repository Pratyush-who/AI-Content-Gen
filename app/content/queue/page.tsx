"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import { DraftReviewCard } from "@/components/draft/draft-review-card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

export default function ApprovalQueuePage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);
  const settings = useEchoStore((s) => s.settings);
  const [filter, setFilter] = useState<"all" | "pending_review" | "blocked">("all");

  const draftsQuery = useQuery({ queryKey: ["drafts"], queryFn: echoApi.getDrafts });

  const approveMutation = useMutation({
    mutationFn: ({ draftId, versionId }: { draftId: string; versionId: string }) =>
      echoApi.approveAndPublish(draftId, versionId),
    onSuccess: (draft) => {
      queryClient.invalidateQueries({ queryKey: ["drafts"] });
      setBanner({
        tone: "success",
        message: `Approved ${draft.id} (${draft.currentVersionId}). Mock publishing operation recorded.`,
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
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["drafts"] }),
  });

  const regenerateMutation = useMutation({
    mutationFn: (draftId: string) => echoApi.regenerateDraft(draftId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["drafts"] }),
  });

  if (draftsQuery.isLoading) return <LoadingState label="Loading approval queue..." />;
  if (draftsQuery.isError) {
    return (
      <ErrorState
        message="Failed to load approval queue."
        onRetry={() => draftsQuery.refetch()}
      />
    );
  }

  const queueDrafts = (draftsQuery.data ?? []).filter((d) => {
    if (d.status === "published") return false;
    if (filter === "all") return true;
    return d.status === filter;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight text-zinc-100">
            Approval Queue
          </h1>
          <p className="text-xs text-zinc-400">
            Review confidence-scored drafts and hard-gate blocks before publishing
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          {(["all", "pending_review", "blocked"] as const).map((tab) => (
            <Button
              key={tab}
              size="sm"
              variant={filter === tab ? "primary" : "secondary"}
              onClick={() => setFilter(tab)}
            >
              {tab === "all" ? "All" : tab === "pending_review" ? "Ready" : "Blocked"}
            </Button>
          ))}
        </div>
      </div>

      {queueDrafts.length === 0 ? (
        <EmptyState
          title="Queue is clear"
          description="No drafts match the current filter. Generate new drafts from the Dashboard or Content Studio."
        />
      ) : (
        <div className="space-y-4">
          {queueDrafts.map((draft) => (
            <DraftReviewCard
              key={draft.currentVersionId}
              draft={draft}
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
          ))}
        </div>
      )}
    </div>
  );
}
