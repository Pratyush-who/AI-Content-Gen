"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import { formatShortDate } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

export default function AnalyticsPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);

  const analyticsQuery = useQuery({
    queryKey: ["analytics"],
    queryFn: echoApi.getAnalytics,
  });

  const refreshMutation = useMutation({
    mutationFn: () =>
      echoApi.triggerJob("analyze_performance", "Refresh post metric snapshots"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      setBanner({
        tone: "info",
        message: "Performance snapshot refresh job queued (mock mode).",
      });
    },
  });

  if (analyticsQuery.isLoading) return <LoadingState label="Loading analytics..." />;
  if (analyticsQuery.isError) {
    return (
      <ErrorState
        message="Failed to load analytics."
        onRetry={() => analyticsQuery.refetch()}
      />
    );
  }

  const snapshots = analyticsQuery.data?.snapshots ?? [];
  const trend = analyticsQuery.data?.trend ?? [];

  // Aggregate by post type
  const byTypeMap = new Map<
    string,
    { postType: string; avgImpressions: number; count: number; totalImp: number }
  >();
  for (const s of snapshots) {
    if (s.impressions === null) continue;
    const prev = byTypeMap.get(s.postType) ?? {
      postType: s.postType.replace("_", " "),
      avgImpressions: 0,
      count: 0,
      totalImp: 0,
    };
    const totalImp = prev.totalImp + s.impressions;
    const count = prev.count + 1;
    byTypeMap.set(s.postType, {
      postType: prev.postType,
      count,
      totalImp,
      avgImpressions: Math.round(totalImp / count),
    });
  }
  const postTypeData = Array.from(byTypeMap.values());

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight text-zinc-100">
            Analytics
          </h1>
          <p className="text-xs text-zinc-400">
            Timestamped post metric snapshots · Unavailable metrics are preserved as null (—), never zero
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          disabled={refreshMutation.isPending}
          onClick={() => refreshMutation.mutate()}
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Snapshots
        </Button>
      </div>

      {snapshots.length === 0 ? (
        <EmptyState
          title="No metric snapshots yet"
          description="Publish posts and run performance analysis to capture timestamped metric snapshots."
        />
      ) : (
        <>
          {/* Charts */}
          <div className="grid gap-4 lg:grid-cols-12">
            <Panel className="lg:col-span-7">
              <PanelHeader
                title="Engagement & Impressions Trend"
                description="Captured across recent published posts"
              />
              <div className="h-64 p-4">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trend}>
                    <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="date"
                      stroke="#71717a"
                      fontSize={11}
                      tickLine={false}
                    />
                    <YAxis
                      stroke="#71717a"
                      fontSize={11}
                      tickLine={false}
                      width={48}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111114",
                        borderColor: "#27272a",
                        fontSize: "12px",
                        color: "#f4f4f5",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="impressions"
                      stroke="#3b82f6"
                      strokeWidth={2}
                      dot={{ r: 3, fill: "#3b82f6" }}
                    />
                    <Line
                      type="monotone"
                      dataKey="engagements"
                      stroke="#10b981"
                      strokeWidth={2}
                      dot={{ r: 3, fill: "#10b981" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Panel>

            <Panel className="lg:col-span-5">
              <PanelHeader
                title="Post-Type Comparison"
                description="Average impressions by post format"
              />
              <div className="h-64 p-4">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={postTypeData}>
                    <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="postType"
                      stroke="#71717a"
                      fontSize={11}
                      tickLine={false}
                    />
                    <YAxis
                      stroke="#71717a"
                      fontSize={11}
                      tickLine={false}
                      width={48}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111114",
                        borderColor: "#27272a",
                        fontSize: "12px",
                        color: "#f4f4f5",
                      }}
                    />
                    <Bar
                      dataKey="avgImpressions"
                      fill="#3b82f6"
                      radius={[3, 3, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>
          </div>

          {/* Historical Metric Snapshots Table */}
          <Panel className="overflow-hidden">
            <PanelHeader
              title="Historical Metric Snapshots"
              description={`${snapshots.length} captured snapshot(s)`}
            />
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-zinc-800/80 bg-[#0d0d10] text-[11px] text-zinc-400">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Post Excerpt</th>
                    <th className="px-4 py-2.5 font-medium">Type</th>
                    <th className="px-4 py-2.5 font-medium text-right">Impressions</th>
                    <th className="px-4 py-2.5 font-medium text-right">Likes</th>
                    <th className="px-4 py-2.5 font-medium text-right">Reposts</th>
                    <th className="px-4 py-2.5 font-medium text-right">Bookmarks</th>
                    <th className="px-4 py-2.5 font-medium text-right">Eng. Rate</th>
                    <th className="px-4 py-2.5 font-medium">Captured</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/80">
                  {snapshots.map((s) => (
                    <tr key={s.id} className="hover:bg-zinc-900/30">
                      <td className="max-w-xs px-4 py-3">
                        <p className="line-clamp-1 text-zinc-100">{s.postExcerpt}</p>
                        <span className="font-mono text-[10px] text-zinc-500">
                          {s.providerPostId}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone="neutral">{s.postType.replace("_", " ")}</Badge>
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-zinc-200">
                        {s.impressions !== null ? s.impressions.toLocaleString() : "—"}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-zinc-300">
                        {s.likes !== null ? s.likes.toLocaleString() : "—"}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-zinc-300">
                        {s.reposts !== null ? s.reposts.toLocaleString() : "—"}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-zinc-400">
                        {s.bookmarks !== null ? s.bookmarks.toLocaleString() : "—"}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-blue-400">
                        {s.engagementRate !== null ? `${s.engagementRate}%` : "—"}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-400">
                        {formatShortDate(s.capturedAt)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}
