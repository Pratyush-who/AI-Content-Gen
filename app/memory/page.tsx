"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import type { MemoryEntry } from "@/lib/types/echo";
import { formatShortDate } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-views";

const CATEGORY_LABELS: Record<string, string> = {
  writing_preference: "Writing Preference",
  approved_fact: "Approved Personal Fact",
  project_interest: "Project & Interest",
  writing_style: "Writing Style",
  tone_preferences: "Tone Preferences",
  technical_interests: "Technical Interests",
  active_projects: "Active Projects",
  user_approved_facts: "Approved Personal Fact",
  content_preferences: "Content Preferences",
  rejected_writing_patterns: "Rejected Pattern",
};

export default function MemoryPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);

  const [editingId, setEditingId] = useState<string | undefined>(undefined);
  const [category, setCategory] =
    useState<MemoryEntry["category"]>("writing_preference");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");

  const memoryQuery = useQuery({ queryKey: ["memory"], queryFn: echoApi.getMemory });

  const upsertMutation = useMutation({
    mutationFn: (entry: Omit<MemoryEntry, "id" | "updatedAt"> & { id?: string }) =>
      echoApi.upsertMemory(entry),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["memory"] });
      setEditingId(undefined);
      setTitle("");
      setContent("");
      setBanner({
        tone: "success",
        message: `Saved memory entry "${saved.title}".`,
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => echoApi.deleteMemory(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["memory"] });
      setBanner({ tone: "info", message: "Memory entry removed." });
    },
  });

  if (memoryQuery.isLoading) return <LoadingState label="Loading structured memory..." />;
  if (memoryQuery.isError) {
    return (
      <ErrorState
        message="Failed to load memory entries."
        onRetry={() => memoryQuery.refetch()}
      />
    );
  }

  const entries = memoryQuery.data ?? [];

  const startEdit = (entry: MemoryEntry) => {
    setEditingId(entry.id);
    setCategory(entry.category);
    setTitle(entry.title);
    setContent(entry.content);
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-base font-semibold tracking-tight text-zinc-100">
          Memory
        </h1>
        <p className="text-xs text-zinc-400">
          Structured voice preferences, approved personal facts, and project context (separate from RAG)
        </p>
      </div>

      {/* Add / Edit Form */}
      <Panel>
        <PanelHeader
          title={editingId ? "Edit Memory Entry" : "Add Memory Entry"}
          description="Only user-approved facts and preferences here — Echo never invents personal experiences"
        />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!title.trim() || !content.trim()) return;
            upsertMutation.mutate({
              id: editingId,
              category,
              title: title.trim(),
              content: content.trim(),
              source: "User edited",
            });
          }}
          className="space-y-3 p-4"
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <select
              value={category}
              onChange={(e) =>
                setCategory(e.target.value as MemoryEntry["category"])
              }
              aria-label="Memory category"
              className="h-8 rounded-md border border-zinc-800 bg-[#09090b] px-2.5 text-xs text-zinc-100 focus:border-blue-500/70 focus:outline-none"
            >
              <option value="writing_preference">Writing Preference</option>
              <option value="approved_fact">Approved Personal Fact</option>
              <option value="project_interest">Project & Interest</option>
            </select>
            <div className="sm:col-span-2">
              <Input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Short title (e.g., Avoid hype adjectives)"
                aria-label="Memory title"
              />
            </div>
          </div>
          <Textarea
            rows={2}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Exact preference, approved project fact, or focus area..."
            aria-label="Memory content"
          />
          <div className="flex items-center justify-end gap-2">
            {editingId ? (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setEditingId(undefined);
                  setTitle("");
                  setContent("");
                }}
              >
                Cancel
              </Button>
            ) : null}
            <Button
              type="submit"
              size="sm"
              variant="primary"
              disabled={upsertMutation.isPending || !title.trim() || !content.trim()}
            >
              <Plus className="h-3.5 w-3.5" />
              {editingId ? "Update Entry" : "Save Entry"}
            </Button>
          </div>
        </form>
      </Panel>

      {/* Memory Entries List */}
      {entries.length === 0 ? (
        <EmptyState
          title="No memory entries"
          description="Add writing preferences or approved project facts above to guide draft generation."
        />
      ) : (
        <div className="space-y-2.5">
          {entries.map((entry) => (
            <Panel key={entry.id} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-zinc-100">
                      {entry.title}
                    </span>
                    <Badge tone="blue">{CATEGORY_LABELS[entry.category]}</Badge>
                  </div>
                  <p className="text-xs leading-relaxed text-zinc-300">
                    {entry.content}
                  </p>
                  <p className="font-mono text-[10px] text-zinc-500">
                    Source: {entry.source} · Updated {formatShortDate(entry.updatedAt)}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => startEdit(entry)}
                  >
                    <Pencil className="h-3 w-3" />
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    disabled={deleteMutation.isPending}
                    onClick={() => deleteMutation.mutate(entry.id)}
                  >
                    <Trash2 className="h-3 w-3" />
                    Remove
                  </Button>
                </div>
              </div>
            </Panel>
          ))}
        </div>
      )}
    </div>
  );
}
