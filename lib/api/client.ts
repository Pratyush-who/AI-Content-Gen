import { MOCK_ENGAGEMENT_TREND } from "@/lib/mock/data";
import { useEchoStore } from "@/lib/store/echo-store";
import type {
  Draft,
  EchoSettings,
  EngagementTrendPoint,
  IntegrationStatus,
  Job,
  JobType,
  MemoryEntry,
  MetricSnapshot,
  ResearchTopic,
  TrendItem,
} from "@/lib/types/echo";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
const USE_MOCK_DATA = process.env.NEXT_PUBLIC_USE_MOCK_DATA !== "false";

async function delay(ms = 120): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export interface ApiErrorEnvelope {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: ApiErrorEnvelope | string };
      if (typeof body.detail === "string") message = body.detail;
      else if (body.detail?.message) message = body.detail.message;
    } catch {
      // Fallback to HTTP status message
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const echoApi = {
  isMockMode: USE_MOCK_DATA,

  async getDrafts(): Promise<Draft[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().drafts;
    }
    return requestJson<Draft[]>("/drafts");
  },

  async approveAndPublish(draftId: string, versionId: string): Promise<Draft> {
    if (USE_MOCK_DATA) {
      await delay(220);
      return useEchoStore.getState().approveAndPublishMock(draftId, versionId);
    }
    return requestJson<Draft>(`/drafts/${draftId}/approve-and-publish`, {
      method: "POST",
      body: JSON.stringify({ draft_version_id: versionId }),
    });
  },

  async editDraft(draftId: string, content: string): Promise<Draft> {
    if (USE_MOCK_DATA) {
      await delay(140);
      return useEchoStore.getState().editDraftMock(draftId, content);
    }
    return requestJson<Draft>(`/drafts/${draftId}/edit`, {
      method: "POST",
      body: JSON.stringify({ content }),
    });
  },

  async regenerateDraft(draftId: string): Promise<Draft> {
    if (USE_MOCK_DATA) {
      await delay(260);
      return useEchoStore.getState().regenerateDraftMock(draftId);
    }
    return requestJson<Draft>(`/drafts/${draftId}/regenerate`, {
      method: "POST",
    });
  },

  async getJobs(): Promise<Job[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().jobs;
    }
    return requestJson<Job[]>("/jobs");
  },

  async triggerJob(type: JobType, label: string): Promise<Job> {
    if (USE_MOCK_DATA) {
      await delay(180);
      return useEchoStore.getState().createJobMock(type, label);
    }
    return requestJson<Job>("/jobs", {
      method: "POST",
      body: JSON.stringify({ type, label }),
    });
  },

  async getResearch(): Promise<ResearchTopic[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().research;
    }
    return requestJson<ResearchTopic[]>("/research");
  },

  async runResearchQuery(query: string): Promise<ResearchTopic> {
    if (USE_MOCK_DATA) {
      await delay(220);
      return useEchoStore.getState().runResearchQueryMock(query);
    }
    return requestJson<ResearchTopic>("/jobs", {
      method: "POST",
      body: JSON.stringify({ type: "research_topic", query }),
    });
  },

  async toggleSaveResearch(id: string): Promise<ResearchTopic> {
    if (USE_MOCK_DATA) {
      await delay(100);
      return useEchoStore.getState().toggleSaveResearchMock(id);
    }
    return requestJson<ResearchTopic>(`/research/${id}/save`, { method: "POST" });
  },

  async getTrends(): Promise<TrendItem[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().trends;
    }
    return requestJson<TrendItem[]>("/trends");
  },

  async getAnalytics(): Promise<{
    snapshots: MetricSnapshot[];
    trend: EngagementTrendPoint[];
  }> {
    if (USE_MOCK_DATA) {
      await delay();
      return {
        snapshots: useEchoStore.getState().snapshots,
        trend: MOCK_ENGAGEMENT_TREND,
      };
    }
    return requestJson("/analytics/overview");
  },

  async getMemory(): Promise<MemoryEntry[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().memory;
    }
    return requestJson<MemoryEntry[]>("/memory");
  },

  async upsertMemory(
    entry: Omit<MemoryEntry, "id" | "updatedAt"> & { id?: string }
  ): Promise<MemoryEntry> {
    if (USE_MOCK_DATA) {
      await delay(120);
      return useEchoStore.getState().upsertMemoryMock(entry);
    }
    return requestJson<MemoryEntry>("/memory", {
      method: "POST",
      body: JSON.stringify(entry),
    });
  },

  async deleteMemory(id: string): Promise<void> {
    if (USE_MOCK_DATA) {
      await delay(100);
      useEchoStore.getState().deleteMemoryMock(id);
      return;
    }
    await requestJson(`/memory/${id}`, { method: "DELETE" });
  },

  async getIntegrations(): Promise<IntegrationStatus> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().integrations;
    }
    return requestJson<IntegrationStatus>("/integrations/status");
  },

  async toggleXConnection(): Promise<IntegrationStatus> {
    if (USE_MOCK_DATA) {
      await delay(180);
      return useEchoStore.getState().toggleXConnectionMock();
    }
    return requestJson<IntegrationStatus>("/integrations/x/connect", {
      method: "POST",
    });
  },

  async getSettings(): Promise<EchoSettings> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().settings;
    }
    return requestJson<EchoSettings>("/settings");
  },

  async updateSettings(next: Partial<EchoSettings>): Promise<EchoSettings> {
    if (USE_MOCK_DATA) {
      await delay(120);
      return useEchoStore.getState().updateSettingsMock(next);
    }
    return requestJson<EchoSettings>("/settings", {
      method: "PATCH",
      body: JSON.stringify(next),
    });
  },
};
