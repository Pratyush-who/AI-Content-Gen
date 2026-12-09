"use client";

import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { formatShortDate } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Panel, PanelHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

export default function PublishHistoryPage() {
  const draftsQuery = useQuery({ queryKey: ["drafts"], queryFn: echoApi.getDrafts });

  if (draftsQuery.isLoading) return <LoadingState label="Loading publish history..." />;
  if (draftsQuery.isError) {
    return (
      <ErrorState
        message="Failed to load publish history."
        onRetry={() => draftsQuery.refetch()}
      />
    );
  }

  const published = (draftsQuery.data ?? []).filter(
    (d) => d.publishingOperation !== null
  );

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-base font-semibold tracking-tight text-zinc-100">
          Publish History
        </h1>
        <p className="text-xs text-zinc-400">
          Immutable approval records, idempotency keys, and publishing operation outcomes
        </p>
      </div>

      {published.length === 0 ? (
        <EmptyState
          title="No publishing operations yet"
          description="Approved posts and their X API operation records will appear here."
        />
      ) : (
        <Panel className="overflow-hidden">
          <PanelHeader
            title="Operations Audit Log"
            description={`${published.length} recorded publishing operation(s)`}
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-zinc-800/80 bg-[#0d0d10] text-[11px] text-zinc-400">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Post</th>
                  <th className="px-4 py-2.5 font-medium">Version</th>
                  <th className="px-4 py-2.5 font-medium">Approval ID</th>
                  <th className="px-4 py-2.5 font-medium">Idempotency Key</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Timestamp</th>
                  <th className="px-4 py-2.5 font-medium">Provider Ref</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/80">
                {published.map((draft) => {
                  const op = draft.publishingOperation!;
                  const v =
                    draft.versions.find((ver) => ver.id === op.draftVersionId) ??
                    draft.versions[0];
                  return (
                    <tr key={op.id} className="hover:bg-zinc-900/30">
                      <td className="max-w-xs px-4 py-3">
                        <p className="truncate font-medium text-zinc-100">
                          {draft.title}
                        </p>
                        <p className="line-clamp-1 text-[11px] text-zinc-400">
                          {v.content}
                        </p>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-300">
                        v{v.versionNumber}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-400">
                        {op.approvalId}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-400">
                        {op.idempotencyKey}
                      </td>
                      <td className="px-4 py-3">
                        <Badge
                          tone={
                            op.status === "published"
                              ? op.isMock
                                ? "blue"
                                : "emerald"
                              : op.status === "failed"
                              ? "red"
                              : "amber"
                          }
                        >
                          {op.isMock ? `${op.status} (mock)` : op.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-400">
                        {formatShortDate(op.updatedAt)}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px]">
                        {op.providerPostUrl ? (
                          <a
                            href={op.providerPostUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-blue-400 hover:underline"
                          >
                            {op.providerPostId}
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : (
                          <span className="text-zinc-500">
                            {op.providerPostId ?? "—"}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
