"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Compass,
  PenSquare,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import type { JobType } from "@/lib/types/echo";
import { formatRelativeTime, getConfidenceBand } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/ui/state-views";

export default function DashboardPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);

  const draftsQuery = useQuery({ queryKey: ["drafts"], queryFn: echoApi.getDrafts });
  const jobsQuery = useQuery({
    queryKey: ["jobs"],
    queryFn: echoApi.getJobs,
    refetchInterval: (query) => {
      const items = query.state.data ?? [];
      return items.some((j) => j.status === "running" || j.status === "queued")
        ? 3000
        : false;
    },
  });
  const researchQuery = useQuery({ queryKey: ["research"], queryFn: echoApi.getResearch });
  const analyticsQuery = useQuery({ queryKey: ["analytics"], queryFn: echoApi.getAnalytics });
  const integrationsQuery = useQuery({
    queryKey: ["integrations"],
    queryFn: echoApi.getIntegrations,
  });

  const triggerJobMutation = useMutation({
    mutationFn: ({ type, label }: { type: JobType; label: string }) =>
      echoApi.triggerJob(type, label),
    onSuccess: (job) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      setBanner({
        tone: "info",
        message: `Job ${job.id} (${job.label}) recorded in local queue.`,
      });
    },
    onError: (err) => {
      setBanner({
        tone: "error",
        message: err instanceof Error ? err.message : "Failed to start job.",
      });
    },
  });

  if (
    draftsQuery.isLoading ||
    jobsQuery.isLoading ||
    researchQuery.isLoading ||
    analyticsQuery.isLoading ||
    integrationsQuery.isLoading
  ) {
    return <LoadingState label="Loading Echo workspace..." />;
  }

  if (draftsQuery.isError || jobsQuery.isError || analyticsQuery.isError) {
    return (
      <ErrorState
        message="Unable to load dashboard state."
        onRetry={() => {
          draftsQuery.refetch();
          jobsQuery.refetch();
          analyticsQuery.refetch();
        }}
      />
    );
  }

  const drafts = draftsQuery.data ?? [];
  const jobs = jobsQuery.data ?? [];
  const research = researchQuery.data ?? [];
  const snapshots = analyticsQuery.data?.snapshots ?? [];
  const integrations = integrationsQuery.data;

  const pendingDrafts = drafts.filter(
    (d) => d.status === "pending_review" || d.status === "blocked"
  );
  const publishedDrafts = drafts.filter((d) => d.status === "published");
  const topPosts = [...snapshots]
    .sort((a, b) => (b.impressions ?? 0) - (a.impressions ?? 0))
    .slice(0, 3);

  return (
    <div className="space-y-5">
      {/* Header + Quick Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight text-zinc-100">
            Dashboard
          </h1>
          <p className="text-xs text-zinc-400">
            Local-first X publishing workspace · Explicit human approval required for every post
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            disabled={triggerJobMutation.isPending}
            onClick={() =>
              triggerJobMutation.mutate({
                type: "discover_trends",
                label: "Discover trends: Permitted dev feeds",
              })
            }
          >
            <Compass className="h-3.5 w-3.5 text-blue-400" />
            Discover trends
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={triggerJobMutation.isPending}
            onClick={() =>
              triggerJobMutation.mutate({
                type: "analyze_performance",
                label: "Analyze performance: Snapshot refresh",
              })
            }
          >
            <RefreshCw className="h-3.5 w-3.5 text-zinc-400" />
            Analyze performance
          </Button>
          <Button
            size="sm"
            variant="primary"
            disabled={triggerJobMutation.isPending}
            onClick={() =>
              triggerJobMutation.mutate({
                type: "generate_drafts",
                label: "Generate drafts: Voice + research RAG",
              })
            }
          >
            <Sparkles className="h-3.5 w-3.5" />
            Generate drafts
          </Button>
        </div>
      </div>

      {/* Account Overview Metrics */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Panel className="p-3.5">
          <span className="text-[11px] text-zinc-400">Account Context</span>
          <div className="mt-1 flex items-center justify-between">
            <span className="font-mono text-sm font-semibold text-zinc-100">
              {integrations?.x.handle ?? "@unconnected"}
            </span>
            <Badge tone={integrations?.x.connected ? "emerald" : "amber"}>
              {integrations?.x.connected ? "OAuth Active" : "Mock Adapter"}
            </Badge>
          </div>
          <p className="mt-1 text-[11px] text-zinc-500">
            {integrations?.x.archivedPostCount ?? 0} archived posts indexed
          </p>
        </Panel>

        <Panel className="p-3.5">
          <span className="text-[11px] text-zinc-400">Pending Approval</span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="font-mono text-xl font-semibold text-zinc-100 tabular-nums">
              {pendingDrafts.length}
            </span>
            <Link
              href="/content/queue"
              className="text-[11px] text-blue-400 hover:underline"
            >
              Open queue
            </Link>
          </div>
          <p className="mt-1 text-[11px] text-zinc-500">
            {drafts.filter((d) => d.status === "blocked").length} blocked by hard gates
          </p>
        </Panel>

        <Panel className="p-3.5">
          <span className="text-[11px] text-zinc-400">Published Posts</span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="font-mono text-xl font-semibold text-zinc-100 tabular-nums">
              {publishedDrafts.length}
            </span>
            <Link
              href="/content/history"
              className="text-[11px] text-blue-400 hover:underline"
            >
              View history
            </Link>
          </div>
          <p className="mt-1 text-[11px] text-zinc-500">
            100% version-bound human approvals
          </p>
        </Panel>

        <Panel className="p-3.5">
          <span className="text-[11px] text-zinc-400">Background Jobs</span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="font-mono text-xl font-semibold text-zinc-100 tabular-nums">
              {jobs.length}
            </span>
            <Badge tone={jobs.some((j) => j.status === "running") ? "blue" : "neutral"}>
              {jobs.filter((j) => j.status === "running").length} active
            </Badge>
          </div>
          <p className="mt-1 text-[11px] text-zinc-500">
            Persisted before execution
          </p>
        </Panel>
      </div>

      {/* Main Grid */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* Pending Drafts */}
        <Panel className="lg:col-span-7">
          <PanelHeader
            title="Pending Drafts"
            description="Drafts evaluated and awaiting your explicit approval"
            actions={
              <Link href="/content/queue">
                <Button size="sm" variant="ghost">
                  All drafts <ArrowRight className="h-3 w-3" />
                </Button>
              </Link>
            }
          />
          <div className="divide-y divide-zinc-800/80">
            {pendingDrafts.length === 0 ? (
              <p className="p-4 text-xs text-zinc-500">No drafts awaiting review.</p>
            ) : (
              pendingDrafts.map((draft) => {
                const v =
                  draft.versions.find((ver) => ver.id === draft.currentVersionId) ??
                  draft.versions[0];
                const band = getConfidenceBand(v.confidenceScore);
                return (
                  <div
                    key={draft.id}
                    className="flex items-start justify-between gap-3 px-4 py-3 hover:bg-zinc-900/30"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-2">
                        <Link
                          href="/content"
                          className="truncate text-xs font-medium text-zinc-100 hover:text-blue-400"
                        >
                          {draft.title}
                        </Link>
                        <Badge tone="neutral" className="font-mono">
                          v{v.versionNumber}
                        </Badge>
                        {draft.status === "blocked" ? (
                          <Badge tone="red">Blocked</Badge>
                        ) : null}
                      </div>
                      <p className="line-clamp-1 text-[11px] text-zinc-400">
                        {v.content}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Badge tone={band.tone} className="font-mono tabular-nums">
                        {Math.round(v.confidenceScore)}
                      </Badge>
                      <Link href="/content">
                        <Button size="sm" variant="secondary">
                          <PenSquare className="h-3 w-3" />
                          Review
                        </Button>
                      </Link>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </Panel>

        {/* Active & Completed Jobs */}
        <Panel className="lg:col-span-5">
          <PanelHeader
            title="Active & Completed Jobs"
            description="Durable background workflow execution"
          />
          <div className="divide-y divide-zinc-800/80">
            {jobs.slice(0, 5).map((job) => (
              <div key={job.id} className="space-y-1.5 px-4 py-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-medium text-zinc-200">
                    {job.label}
                  </span>
                  <Badge
                    tone={
                      job.status === "completed"
                        ? "emerald"
                        : job.status === "running"
                        ? "blue"
                        : job.status === "failed"
                        ? "red"
                        : "neutral"
                    }
                  >
                    {job.status}
                  </Badge>
                </div>
                <div className="flex items-center justify-between text-[11px] text-zinc-500">
                  <span className="font-mono">{job.id}</span>
                  <span>{formatRelativeTime(job.updatedAt)}</span>
                </div>
                {job.status === "running" ? (
                  <div className="h-1 w-full overflow-hidden rounded-full bg-zinc-800">
                    <div
                      className="h-full bg-blue-500"
                      style={{ width: `${job.progress}%` }}
                    />
                  </div>
                ) : job.outputSummary ? (
                  <p className="text-[11px] text-zinc-400">{job.outputSummary}</p>
                ) : null}
              </div>
            ))}
          </div>
        </Panel>
      </div>

      {/* Bottom Grid: Best Performing Posts + Recent Research + Recent Activity */}
      <div className="grid gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-6">
          <PanelHeader
            title="Best-Performing Posts"
            description="Ranked by latest captured impressions"
            actions={
              <Link href="/analytics">
                <Button size="sm" variant="ghost">
                  Analytics <ArrowRight className="h-3 w-3" />
                </Button>
              </Link>
            }
          />
          <div className="divide-y divide-zinc-800/80">
            {topPosts.map((post) => (
              <div
                key={post.id}
                className="flex items-center justify-between gap-3 px-4 py-3"
              >
                <p className="line-clamp-1 text-xs text-zinc-200">
                  {post.postExcerpt}
                </p>
                <div className="flex shrink-0 items-center gap-3 font-mono text-[11px] text-zinc-400 tabular-nums">
                  <span>{post.impressions?.toLocaleString() ?? "—"} imp</span>
                  <span className="text-blue-400">
                    {post.engagementRate !== null ? `${post.engagementRate}%` : "—"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </Panel>

        <Panel className="lg:col-span-6">
          <PanelHeader
            title="Recent Research & Activity"
            description="Verified source summaries and workspace events"
            actions={
              <Link href="/research">
                <Button size="sm" variant="ghost">
                  Research <ArrowRight className="h-3 w-3" />
                </Button>
              </Link>
            }
          />
          <div className="divide-y divide-zinc-800/80">
            {research.slice(0, 2).map((item) => (
              <div key={item.id} className="space-y-1 px-4 py-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-xs font-medium text-zinc-200">
                    <BookOpen className="h-3.5 w-3.5 text-blue-400" />
                    {item.query}
                  </span>
                  <Badge tone={item.savedToKnowledgeBase ? "emerald" : "neutral"}>
                    {item.savedToKnowledgeBase ? "In KB" : "Transient"}
                  </Badge>
                </div>
                <p className="line-clamp-2 text-[11px] text-zinc-400">
                  {item.summary}
                </p>
              </div>
            ))}
            <div className="flex items-center justify-between px-4 py-2.5 text-[11px] text-zinc-400">
              <span className="flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-zinc-500" />
                Last publish approval: drf_04 (v1)
              </span>
              <span className="font-mono text-zinc-500">Mock mode</span>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
}
