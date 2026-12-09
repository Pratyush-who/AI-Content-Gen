"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Save } from "lucide-react";
import { echoApi } from "@/lib/api/client";
import { useEchoStore } from "@/lib/store/echo-store";
import type { EchoSettings } from "@/lib/types/echo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Panel, PanelHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ErrorState, LoadingState } from "@/components/ui/state-views";

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const setBanner = useEchoStore((s) => s.setBanner);

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: echoApi.getSettings,
  });

  const [overrides, setOverrides] = useState<Partial<EchoSettings>>({});

  const saveMutation = useMutation({
    mutationFn: (next: Partial<EchoSettings>) => echoApi.updateSettings(next),
    onSuccess: () => {
      setOverrides({});
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      setBanner({ tone: "success", message: "Workspace settings saved." });
    },
  });

  const form: EchoSettings | null = settingsQuery.data
    ? { ...settingsQuery.data, ...overrides }
    : null;

  const setForm = (next: EchoSettings) => setOverrides(next);

  if (settingsQuery.isLoading || !form) {
    return <LoadingState label="Loading settings..." />;
  }
  if (settingsQuery.isError) {
    return (
      <ErrorState
        message="Failed to load settings."
        onRetry={() => settingsQuery.refetch()}
      />
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-base font-semibold tracking-tight text-zinc-100">
          Settings
        </h1>
        <p className="text-xs text-zinc-400">
          Publishing thresholds, drafting defaults, and immutable confidence-gating policies
        </p>
      </div>

      {/* Immutable Policy Invariants */}
      <Panel>
        <PanelHeader
          title="Safety & Governance Invariants"
          description="Enforced at architecture level and cannot be disabled"
        />
        <div className="divide-y divide-zinc-800/80 text-xs">
          <div className="flex items-center justify-between px-4 py-3">
            <div>
              <p className="font-medium text-zinc-100">Mandatory Human Approval</p>
              <p className="text-[11px] text-zinc-400">
                Confidence scores assist review only; Echo never auto-publishes without an explicit click.
              </p>
            </div>
            <Badge tone="emerald">
              <Lock className="h-3 w-3" />
              Always Required
            </Badge>
          </div>
          <div className="flex items-center justify-between px-4 py-3">
            <div>
              <p className="font-medium text-zinc-100">Automated Replies</p>
              <p className="text-[11px] text-zinc-400">
                Disabled by default to comply with X platform automation rules.
              </p>
            </div>
            <Badge tone="neutral">
              <Lock className="h-3 w-3" />
              Disabled
            </Badge>
          </div>
        </div>
      </Panel>

      {/* Configurable Preferences */}
      <Panel>
        <PanelHeader
          title="Drafting & Evaluation Thresholds"
          description="Adjust local review guidance and platform formatting limits"
        />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMutation.mutate(form);
          }}
          className="space-y-4 p-4 text-xs"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="space-y-1.5">
              <span className="block text-zinc-300">Max Character Limit</span>
              <Input
                type="number"
                min={100}
                max={25000}
                value={form.maxCharacterLimit}
                onChange={(e) =>
                  setForm({
                    ...form,
                    maxCharacterLimit: Number(e.target.value) || 280,
                  })
                }
              />
            </label>

            <label className="space-y-1.5">
              <span className="block text-zinc-300">
                Confidence Review Hint Threshold (0–100)
              </span>
              <Input
                type="number"
                min={0}
                max={100}
                value={form.confidenceThresholdHint}
                onChange={(e) =>
                  setForm({
                    ...form,
                    confidenceThresholdHint: Number(e.target.value) || 80,
                  })
                }
              />
            </label>

            <label className="space-y-1.5">
              <span className="block text-zinc-300">
                Similarity Block Threshold (0.0–1.0)
              </span>
              <Input
                type="number"
                step="0.05"
                min={0.5}
                max={1}
                value={form.similarityBlockThreshold}
                onChange={(e) =>
                  setForm({
                    ...form,
                    similarityBlockThreshold: Number(e.target.value) || 0.85,
                  })
                }
              />
            </label>

            <label className="space-y-1.5">
              <span className="block text-zinc-300">Default Post Type</span>
              <select
                value={form.defaultPostType}
                onChange={(e) =>
                  setForm({
                    ...form,
                    defaultPostType: e.target.value as EchoSettings["defaultPostType"],
                  })
                }
                className="h-8 w-full rounded-md border border-zinc-800 bg-[#09090b] px-2.5 text-xs text-zinc-100 focus:border-blue-500/70 focus:outline-none"
              >
                <option value="insight">Insight</option>
                <option value="technical_note">Technical Note</option>
                <option value="thread_opener">Thread Opener</option>
                <option value="release_take">Release Take</option>
              </select>
            </label>
          </div>

          <label className="flex items-center gap-2 text-zinc-300">
            <input
              type="checkbox"
              checked={form.citationRequiredForClaims}
              onChange={(e) =>
                setForm({ ...form, citationRequiredForClaims: e.target.checked })
              }
              className="h-3.5 w-3.5 rounded border-zinc-700 bg-zinc-900"
            />
            <span>Require supporting evidence for material factual claims</span>
          </label>

          <div className="flex justify-end border-t border-zinc-800/80 pt-3">
            <Button type="submit" variant="primary" disabled={saveMutation.isPending}>
              <Save className="h-3.5 w-3.5" />
              {saveMutation.isPending ? "Saving..." : "Save Settings"}
            </Button>
          </div>
        </form>
      </Panel>
    </div>
  );
}
