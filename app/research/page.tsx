"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, ExternalLink, Search } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import type { VerificationStatus } from "@/lib/types/echo";
import { formatShortDate } from "@/lib/utils";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

const claimTone: Record<VerificationStatus, BadgeTone> = {
  supported: "emerald",
  partially_supported: "blue",
  contradicted: "red",
  unverified: "amber",
};

export default function ResearchPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);
  const [query, setQuery] = useState("");

  const researchQuery = useQuery({
    queryKey: ["research"],
    queryFn: echoApi.getResearch,
  });

  const runResearchMutation = useMutation({
    mutationFn: (q: string) => echoApi.runResearchQuery(q),
    onSuccess: (item) => {
      queryClient.invalidateQueries({ queryKey: ["research"] });
      setQuery("");
      setBanner({
        tone: "info",
        message: `Research completed for "${item.query}" (mock mode).`,
      });
    },
  });

  const toggleSaveMutation = useMutation({
    mutationFn: (id: string) => echoApi.toggleSaveResearch(id),
    onSuccess: (item) => {
      queryClient.invalidateQueries({ queryKey: ["research"] });
      setBanner({
        tone: "success",
        message: item.savedToKnowledgeBase
          ? "Saved research topic to local knowledge base."
          : "Removed research topic from knowledge base.",
      });
    },
  });

  if (researchQuery.isLoading) return <LoadingState label="Loading research..." />;
  if (researchQuery.isError) {
    return (
      <ErrorState
        message="Failed to load research records."
        onRetry={() => researchQuery.refetch()}
      />
    );
  }

  const items = researchQuery.data ?? [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-base font-semibold tracking-tight text-zinc-100">
          Research
        </h1>
        <p className="text-xs text-zinc-400">
          Investigate topics from permitted sources, inspect extracted claims, and save to knowledge base
        </p>
      </div>

      {/* Topic Search Form */}
      <Panel className="p-3.5">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!query.trim()) return;
            runResearchMutation.mutate(query);
          }}
          className="flex flex-col gap-2 sm:flex-row"
        >
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Enter a topic or technical question to research..."
            aria-label="Research topic query"
          />
          <Button
            type="submit"
            variant="primary"
            disabled={runResearchMutation.isPending || !query.trim()}
            className="shrink-0"
          >
            <Search className="h-3.5 w-3.5" />
            {runResearchMutation.isPending ? "Researching..." : "Run Research"}
          </Button>
        </form>
      </Panel>

      {items.length === 0 ? (
        <EmptyState
          title="No research results"
          description="Submit a topic above to gather permitted sources and extract verifiable claims."
        />
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <Panel key={item.id}>
              <PanelHeader
                title={item.query}
                description={`Retrieved ${formatShortDate(item.retrievedAt)}`}
                actions={
                  <Button
                    size="sm"
                    variant={item.savedToKnowledgeBase ? "primary" : "secondary"}
                    disabled={toggleSaveMutation.isPending}
                    onClick={() => toggleSaveMutation.mutate(item.id)}
                  >
                    {item.savedToKnowledgeBase ? (
                      <>
                        <BookmarkCheck className="h-3.5 w-3.5" />
                        Saved to KB
                      </>
                    ) : (
                      <>
                        <Bookmark className="h-3.5 w-3.5" />
                        Save to Knowledge Base
                      </>
                    )}
                  </Button>
                }
              />
              <div className="space-y-4 p-4">
                <p className="text-xs leading-relaxed text-zinc-300">{item.summary}</p>

                <div className="grid gap-4 lg:grid-cols-12">
                  {/* Extracted Claims */}
                  <div className="space-y-2 lg:col-span-7">
                    <span className="block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                      Extracted Claims ({item.claims.length})
                    </span>
                    <div className="space-y-2">
                      {item.claims.map((claim) => (
                        <div
                          key={claim.id}
                          className="rounded-md border border-zinc-800/80 bg-[#09090b] p-3 text-xs"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="font-medium text-zinc-100">{claim.claim}</p>
                            <Badge tone={claimTone[claim.verificationStatus]}>
                              {claim.verificationStatus.replace("_", " ")}
                            </Badge>
                          </div>
                          <p className="mt-1.5 text-[11px] text-zinc-400">
                            “{claim.excerpt}”
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Source References */}
                  <div className="space-y-2 lg:col-span-5">
                    <span className="block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                      Source References ({item.sources.length})
                    </span>
                    <div className="space-y-2">
                      {item.sources.map((src) => (
                        <a
                          key={src.url}
                          href={src.url}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-start justify-between gap-2 rounded-md border border-zinc-800/80 bg-[#09090b] p-2.5 text-xs hover:border-zinc-700"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-medium text-zinc-200">
                              {src.title}
                            </p>
                            <p className="mt-0.5 font-mono text-[10px] text-zinc-500">
                              {src.domain} · reliability: {src.reliability}
                            </p>
                          </div>
                          <ExternalLink className="h-3.5 w-3.5 shrink-0 text-blue-400" />
                        </a>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </Panel>
          ))}
        </div>
      )}
    </div>
  );
}
