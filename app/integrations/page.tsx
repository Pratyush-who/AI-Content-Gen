"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cpu, Link2, Server, Unlink } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import { formatShortDate } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/ui/state-views";

export default function IntegrationsPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);

  const integrationsQuery = useQuery({
    queryKey: ["integrations"],
    queryFn: echoApi.getIntegrations,
  });

  const toggleXMutation = useMutation({
    mutationFn: () => echoApi.toggleXConnection(),
    onSuccess: (next) => {
      queryClient.invalidateQueries({ queryKey: ["integrations"] });
      setBanner({
        tone: "info",
        message: next.x.connected
          ? "Mock X OAuth connected. Official X API calls remain mocked until backend credentials are configured."
          : "X OAuth disconnected.",
      });
    },
  });

  if (integrationsQuery.isLoading) {
    return <LoadingState label="Checking integration status..." />;
  }
  if (integrationsQuery.isError || !integrationsQuery.data) {
    return (
      <ErrorState
        message="Failed to load integration status."
        onRetry={() => integrationsQuery.refetch()}
      />
    );
  }

  const data = integrationsQuery.data;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-base font-semibold tracking-tight text-zinc-100">
          Integrations
        </h1>
        <p className="text-xs text-zinc-400">
          Official X OAuth connection, LLM provider configuration, and local Docker infrastructure status
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* X Connection */}
        <Panel>
          <PanelHeader
            title="X (Twitter) Official API"
            description="Authorized user-context OAuth 2.0 (tokens held server-side only)"
            actions={
              <Badge tone={data.x.connected ? "emerald" : "amber"}>
                {data.x.connected ? "Connected (Mock)" : "Disconnected"}
              </Badge>
            }
          />
          <div className="space-y-3 p-4 text-xs">
            <div className="grid grid-cols-2 gap-2 rounded-md border border-zinc-800/80 bg-[#09090b] p-3">
              <div>
                <span className="text-[11px] text-zinc-500">Account</span>
                <p className="font-mono text-zinc-200">{data.x.handle ?? "—"}</p>
              </div>
              <div>
                <span className="text-[11px] text-zinc-500">Adapter Mode</span>
                <p className="font-mono text-zinc-200">{data.x.mode}</p>
              </div>
              <div>
                <span className="text-[11px] text-zinc-500">Archive Posts</span>
                <p className="font-mono text-zinc-200 tabular-nums">
                  {data.x.archivedPostCount}
                </p>
              </div>
              <div>
                <span className="text-[11px] text-zinc-500">Token Expiry</span>
                <p className="font-mono text-zinc-200">
                  {data.x.tokenExpiresAt ? formatShortDate(data.x.tokenExpiresAt) : "—"}
                </p>
              </div>
            </div>

            <div>
              <span className="text-[11px] text-zinc-400">Requested Scopes</span>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {data.x.scopes.map((scope) => (
                  <Badge key={scope} tone="neutral" className="font-mono">
                    {scope}
                  </Badge>
                ))}
              </div>
            </div>

            <div className="pt-1">
              <Button
                size="sm"
                variant={data.x.connected ? "danger" : "primary"}
                disabled={toggleXMutation.isPending}
                onClick={() => toggleXMutation.mutate()}
              >
                {data.x.connected ? (
                  <>
                    <Unlink className="h-3.5 w-3.5" />
                    Disconnect X
                  </>
                ) : (
                  <>
                    <Link2 className="h-3.5 w-3.5" />
                    Connect X via OAuth
                  </>
                )}
              </Button>
            </div>
          </div>
        </Panel>

        {/* LLM Provider */}
        <Panel>
          <PanelHeader
            title="LLM & Embeddings Provider"
            description="Configured in backend .env (never exposed to browser)"
            actions={
              <Badge tone={data.llm.configured ? "emerald" : "amber"}>
                {data.llm.status.replace("_", " ")}
              </Badge>
            }
          />
          <div className="space-y-3 p-4 text-xs">
            <div className="grid grid-cols-2 gap-2 rounded-md border border-zinc-800/80 bg-[#09090b] p-3">
              <div>
                <span className="text-[11px] text-zinc-500">Provider</span>
                <p className="flex items-center gap-1.5 font-mono text-zinc-200">
                  <Cpu className="h-3 w-3 text-blue-400" />
                  {data.llm.provider}
                </p>
              </div>
              <div>
                <span className="text-[11px] text-zinc-500">Generation Model</span>
                <p className="font-mono text-zinc-200">{data.llm.model}</p>
              </div>
              <div className="col-span-2">
                <span className="text-[11px] text-zinc-500">Embedding Model</span>
                <p className="font-mono text-zinc-200">{data.llm.embeddingModel}</p>
              </div>
            </div>
            <p className="text-[11px] text-zinc-400">
              Set <code className="font-mono text-zinc-300">OPENAI_API_KEY</code> or{" "}
              <code className="font-mono text-zinc-300">ANTHROPIC_API_KEY</code> in{" "}
              <code className="font-mono text-zinc-300">.env</code> when enabling the FastAPI backend.
            </p>
          </div>
        </Panel>
      </div>

      {/* Backend & Infra Status */}
      <Panel>
        <PanelHeader
          title="Backend & Local Infrastructure Status"
          description={`API base: ${data.api.backendUrl}`}
        />
        <div className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-md border border-zinc-800/80 bg-[#09090b] p-3 text-xs">
            <span className="text-[11px] text-zinc-500">PostgreSQL</span>
            <p className="mt-1 flex items-center justify-between font-mono">
              <span className="text-zinc-200">Local Docker</span>
              <Badge tone={data.api.postgresConnected ? "emerald" : "neutral"}>
                {data.api.postgresConnected ? "Online" : "Offline (UI Mock)"}
              </Badge>
            </p>
          </div>
          <div className="rounded-md border border-zinc-800/80 bg-[#09090b] p-3 text-xs">
            <span className="text-[11px] text-zinc-500">pgvector Extension</span>
            <p className="mt-1 flex items-center justify-between font-mono">
              <span className="text-zinc-200">RAG Store</span>
              <Badge tone={data.api.pgvectorEnabled ? "emerald" : "neutral"}>
                {data.api.pgvectorEnabled ? "Enabled" : "Pending"}
              </Badge>
            </p>
          </div>
          <div className="rounded-md border border-zinc-800/80 bg-[#09090b] p-3 text-xs">
            <span className="text-[11px] text-zinc-500">Redis</span>
            <p className="mt-1 flex items-center justify-between font-mono">
              <span className="text-zinc-200">Broker</span>
              <Badge tone={data.api.redisConnected ? "emerald" : "neutral"}>
                {data.api.redisConnected ? "Online" : "Offline (UI Mock)"}
              </Badge>
            </p>
          </div>
          <div className="rounded-md border border-zinc-800/80 bg-[#09090b] p-3 text-xs">
            <span className="text-[11px] text-zinc-500">Celery Workers</span>
            <p className="mt-1 flex items-center justify-between font-mono">
              <span className="flex items-center gap-1 text-zinc-200">
                <Server className="h-3 w-3 text-zinc-500" />
                {data.api.celeryWorkersOnline} active
              </span>
              <Badge tone={data.api.celeryWorkersOnline > 0 ? "emerald" : "neutral"}>
                {data.api.celeryWorkersOnline > 0 ? "Ready" : "Standby"}
              </Badge>
            </p>
          </div>
        </div>
      </Panel>
    </div>
  );
}
