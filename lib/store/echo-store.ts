"use client";

import { create } from "zustand";
import {
  MOCK_DRAFTS,
  MOCK_INTEGRATIONS,
  MOCK_JOBS,
  MOCK_MEMORY,
  MOCK_RESEARCH,
  MOCK_SETTINGS,
  MOCK_SNAPSHOTS,
  MOCK_TRENDS,
} from "@/lib/mock/data";
import type {
  Draft,
  DraftVersion,
  EchoSettings,
  IntegrationStatus,
  Job,
  JobType,
  MemoryEntry,
  MetricSnapshot,
  ResearchTopic,
  TrendItem,
} from "@/lib/types/echo";

export interface BannerState {
  tone: "success" | "error" | "info";
  message: string;
}

interface EchoStoreState {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  banner: BannerState | null;
  setBanner: (banner: BannerState | null) => void;

  // Isolated mock-mode state (replaced by FastAPI responses when backend is live)
  drafts: Draft[];
  jobs: Job[];
  research: ResearchTopic[];
  trends: TrendItem[];
  snapshots: MetricSnapshot[];
  memory: MemoryEntry[];
  integrations: IntegrationStatus;
  settings: EchoSettings;

  approveAndPublishMock: (draftId: string, versionId: string) => Draft;
  editDraftMock: (draftId: string, newContent: string) => Draft;
  regenerateDraftMock: (draftId: string) => Draft;
  createJobMock: (type: JobType, label: string) => Job;
  toggleSaveResearchMock: (researchId: string) => ResearchTopic;
  runResearchQueryMock: (query: string) => ResearchTopic;
  upsertMemoryMock: (entry: Omit<MemoryEntry, "id" | "updatedAt"> & { id?: string }) => MemoryEntry;
  deleteMemoryMock: (id: string) => void;
  toggleXConnectionMock: () => IntegrationStatus;
  updateSettingsMock: (next: Partial<EchoSettings>) => EchoSettings;
}

export const useEchoStore = create<EchoStoreState>((set, get) => ({
  sidebarOpen: false,
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  banner: null,
  setBanner: (banner) => set({ banner }),

  drafts: MOCK_DRAFTS,
  jobs: MOCK_JOBS,
  research: MOCK_RESEARCH,
  trends: MOCK_TRENDS,
  snapshots: MOCK_SNAPSHOTS,
  memory: MOCK_MEMORY,
  integrations: MOCK_INTEGRATIONS,
  settings: MOCK_SETTINGS,

  approveAndPublishMock: (draftId, versionId) => {
    const now = new Date().toISOString();
    let updatedDraft: Draft | undefined;

    set((state) => ({
      drafts: state.drafts.map((draft) => {
        if (draft.id !== draftId) return draft;
        const version = draft.versions.find((v) => v.id === versionId);
        if (!version) throw new Error("Draft version not found.");
        if (version.hardGateResults.some((g) => !g.passed) || draft.status === "blocked") {
          throw new Error("Cannot approve a draft that failed hard policy gates.");
        }
        if (draft.publishingOperation?.status === "published") {
          throw new Error("This draft version already has a completed publishing operation.");
        }

        const approvalId = `apr_${Date.now()}`;
        const opId = `pub_${Date.now()}`;
        const mockPostId = `${Date.now()}999`;

        updatedDraft = {
          ...draft,
          status: "published",
          updatedAt: now,
          approval: {
            id: approvalId,
            draftVersionId: versionId,
            approvedBy: "local-user",
            approvedAt: now,
            approvalAction: "approve_and_publish",
          },
          publishingOperation: {
            id: opId,
            draftVersionId: versionId,
            approvalId,
            idempotencyKey: `idem_${draftId}_${versionId}`,
            status: "published",
            attemptCount: 1,
            providerPostId: mockPostId,
            providerPostUrl: null,
            errorMessage: null,
            isMock: true,
            createdAt: now,
            updatedAt: now,
          },
        };
        return updatedDraft;
      }),
    }));

    if (!updatedDraft) throw new Error("Draft not found.");
    return updatedDraft;
  },

  editDraftMock: (draftId, newContent) => {
    const now = new Date().toISOString();
    const trimmed = newContent.trim();
    if (!trimmed) throw new Error("Draft content cannot be empty.");

    let updatedDraft: Draft | undefined;
    set((state) => ({
      drafts: state.drafts.map((draft) => {
        if (draft.id !== draftId) return draft;
        const current = draft.versions.find((v) => v.id === draft.currentVersionId) ?? draft.versions[0];
        const nextVersionNumber = (draft.versions[0]?.versionNumber ?? 0) + 1;
        const nextVersionId = `${draft.id}_v${nextVersionNumber}`;
        const withinLimit = trimmed.length <= state.settings.maxCharacterLimit;

        const newVersion: DraftVersion = {
          ...current,
          id: nextVersionId,
          versionNumber: nextVersionNumber,
          content: trimmed,
          characterCount: trimmed.length,
          hardGateResults: [
            { gate: "Unsupported material factual claims", passed: true },
            { gate: "Fabricated sources or experiences", passed: true },
            {
              gate: "Platform length & format limits",
              passed: withinLimit,
              reason: withinLimit ? undefined : `Exceeds ${state.settings.maxCharacterLimit} character limit.`,
            },
          ],
          createdAt: now,
        };

        updatedDraft = {
          ...draft,
          status: withinLimit ? "pending_review" : "blocked",
          currentVersionId: nextVersionId,
          approval: null,
          publishingOperation: null,
          versions: [newVersion, ...draft.versions],
          updatedAt: now,
        };
        return updatedDraft;
      }),
    }));

    if (!updatedDraft) throw new Error("Draft not found.");
    return updatedDraft;
  },

  regenerateDraftMock: (draftId) => {
    const now = new Date().toISOString();
    let updatedDraft: Draft | undefined;

    set((state) => ({
      drafts: state.drafts.map((draft) => {
        if (draft.id !== draftId) return draft;
        const current = draft.versions.find((v) => v.id === draft.currentVersionId) ?? draft.versions[0];
        const nextVersionNumber = (draft.versions[0]?.versionNumber ?? 0) + 1;
        const nextVersionId = `${draft.id}_v${nextVersionNumber}`;
        const regeneratedContent = `${current.content.split("\n")[0]}\n\nConcrete local-first systems win by keeping state durable, verifiable, and human-gated.`;
        const clampedScore = Math.min(93, Math.max(81, current.confidenceScore + 3));

        const newVersion: DraftVersion = {
          ...current,
          id: nextVersionId,
          versionNumber: nextVersionNumber,
          content: regeneratedContent.slice(0, state.settings.maxCharacterLimit),
          characterCount: Math.min(regeneratedContent.length, state.settings.maxCharacterLimit),
          confidenceScore: clampedScore,
          hardGateResults: current.hardGateResults.map((g) => ({ ...g, passed: true, reason: undefined })),
          createdAt: now,
        };

        updatedDraft = {
          ...draft,
          status: "pending_review",
          currentVersionId: nextVersionId,
          approval: null,
          publishingOperation: null,
          versions: [newVersion, ...draft.versions],
          updatedAt: now,
        };
        return updatedDraft;
      }),
    }));

    if (!updatedDraft) throw new Error("Draft not found.");
    return updatedDraft;
  },

  createJobMock: (type, label) => {
    const now = new Date().toISOString();
    const job: Job = {
      id: `job_${Date.now().toString().slice(-4)}`,
      type,
      label,
      status: "completed",
      progress: 100,
      createdAt: now,
      updatedAt: now,
      outputSummary: "Mock workflow completed (connect FastAPI + Celery for live execution).",
      errorMessage: null,
    };
    set((state) => ({ jobs: [job, ...state.jobs] }));
    return job;
  },

  toggleSaveResearchMock: (researchId) => {
    let updated: ResearchTopic | undefined;
    set((state) => ({
      research: state.research.map((item) => {
        if (item.id !== researchId) return item;
        updated = { ...item, savedToKnowledgeBase: !item.savedToKnowledgeBase };
        return updated;
      }),
    }));
    if (!updated) throw new Error("Research item not found.");
    return updated;
  },

  runResearchQueryMock: (query) => {
    const now = new Date().toISOString();
    const item: ResearchTopic = {
      id: `res_${Date.now().toString().slice(-4)}`,
      query: query.trim(),
      summary: `Mock research summary for "${query.trim()}". Live source retrieval and claim verification will run through LangGraph once the FastAPI backend is connected.`,
      retrievedAt: now,
      savedToKnowledgeBase: false,
      sources: [
        {
          title: "Official Documentation Reference (Mock)",
          url: "https://github.com/pgvector/pgvector",
          domain: "github.com",
          publishedAt: now,
          reliability: "medium",
        },
      ],
      claims: [
        {
          id: `clm_${Date.now().toString().slice(-4)}`,
          claim: `Sample extracted claim for "${query.trim()}" awaiting live source verification.`,
          verificationStatus: "unverified",
          sourceTitle: "Official Documentation Reference (Mock)",
          sourceUrl: "https://github.com/pgvector/pgvector",
          domain: "github.com",
          excerpt: "Mock mode placeholder — connect backend research worker for live excerpts.",
        },
      ],
    };
    set((state) => ({ research: [item, ...state.research] }));
    return item;
  },

  upsertMemoryMock: (entry) => {
    const now = new Date().toISOString();
    const saved: MemoryEntry = {
      id: entry.id ?? `mem_${Date.now().toString().slice(-4)}`,
      category: entry.category,
      title: entry.title,
      content: entry.content,
      source: entry.source,
      updatedAt: now,
    };
    set((state) => {
      const exists = state.memory.some((m) => m.id === saved.id);
      return {
        memory: exists
          ? state.memory.map((m) => (m.id === saved.id ? saved : m))
          : [saved, ...state.memory],
      };
    });
    return saved;
  },

  deleteMemoryMock: (id) => {
    set((state) => ({ memory: state.memory.filter((m) => m.id !== id) }));
  },

  toggleXConnectionMock: () => {
    const current = get().integrations;
    const nextConnected = !current.x.connected;
    const updated: IntegrationStatus = {
      ...current,
      x: {
        ...current.x,
        connected: nextConnected,
        tokenExpiresAt: nextConnected ? "2026-12-10T16:00:00Z" : null,
      },
    };
    set({ integrations: updated });
    return updated;
  },

  updateSettingsMock: (next) => {
    const updated: EchoSettings = {
      ...get().settings,
      ...next,
      requireManualApproval: true,
      autoRepliesEnabled: false,
    };
    set({ settings: updated });
    return updated;
  },
}));
