"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Compass, RefreshCw, Sparkles } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import { formatRelativeTime } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

export default function TrendsPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);

  const trendsQuery = useQuery({ queryKey: ["trends"], queryFn: echoApi.getTrends });

  const discoverMutation = useMutation({
    mutationFn: () =>
      echoApi.triggerJob("discover_trends", "Discover trends from permitted RSS & GitHub feeds"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      setBanner({
        tone: "info",
        message: "Trend discovery job queued (mock mode).",
      });
    },
  });

  const draftFromTrendMutation = useMutation({
    mutationFn: (topic: string) =>
      echoApi.triggerJob("generate_drafts", `Generate draft from trend: ${topic}`),
    onSuccess: (_, topic) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      setBanner({
        tone: "success",
        message: `Queued draft generation for "${topic}" (mock mode).`,
      });
    },
  });

  if (trendsQuery.isLoading) return <LoadingState label="Loading discovered trends..." />;
  if (trendsQuery.isError) {
    return (
      <ErrorState
        message="Failed to load trends."
        onRetry={() => trendsQuery.refetch()}
      />
    );
  }

  const trends = trendsQuery.data ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight text-zinc-100">
            Trends
          </h1>
          <p className="text-xs text-zinc-400">
            Topics surfaced from permitted RSS feeds, release notes, and public developer sources
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          disabled={discoverMutation.isPending}
          onClick={() => discoverMutation.mutate()}
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Trends
        </Button>
      </div>

      {trends.length === 0 ? (
        <EmptyState
          title="No trends detected"
          description="Trigger a trend discovery job to scan permitted feeds and release notes."
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {trends.map((trend) => (
            <Panel key={trend.id} className="flex flex-col justify-between">
              <PanelHeader
                title={trend.topic}
                description={`${trend.category} · ${formatRelativeTime(trend.detectedAt)}`}
              />
              <div className="space-y-3 p-4">
                <p className="text-xs leading-relaxed text-zinc-300">{trend.summary}</p>
                <div className="flex flex-wrap gap-1.5">
                  {trend.permittedSources.map((src) => (
                    <Badge key={src} tone="neutral" className="font-mono">
                      {src}
                    </Badge>
                  ))}
                </div>
                <div className="flex items-center justify-between border-t border-zinc-800/80 pt-3 text-[11px] text-zinc-400">
                  <span className="font-mono tabular-nums">
                    Velocity {trend.velocityScore} · Relevance {trend.relevanceScore}
                  </span>
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={draftFromTrendMutation.isPending}
                    onClick={() => draftFromTrendMutation.mutate(trend.topic)}
                  >
                    <Sparkles className="h-3 w-3" />
                    Draft
                  </Button>
                </div>
              </div>
            </Panel>
          ))}
        </div>
      )}

      <Panel className="p-3.5 text-[11px] text-zinc-400">
        <span className="inline-flex items-center gap-1.5 font-medium text-zinc-300">
          <Compass className="h-3.5 w-3.5 text-blue-400" />
          Compliance note:
        </span>{" "}
        Trends are gathered strictly from permitted RSS, official release notes, and approved APIs—never from automated X scraping.
      </Panel>
    </div>
  );
}
