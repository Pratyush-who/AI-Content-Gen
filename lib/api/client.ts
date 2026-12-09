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
  PublishingOperation,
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

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

let cachedUserId: string | null = null;

async function resolveUserId(): Promise<string> {
  if (cachedUserId) return cachedUserId;
  const user = await requestJson<{ id: string }>("/users/bootstrap");
  cachedUserId = user.id;
  return user.id;
}

interface BackendDraft {
  id: string;
  title: string;
  topic: string;
  post_type: Draft["postType"];
  status: Draft["status"];
  current_version_id: string | null;
  created_at: string;
  updated_at: string;
  versions: Array<{
    id: string;
    draft_id: string;
    version_number: number;
    content: string;
    character_count: number;
    confidence_score: number;
    score_breakdown_json: Record<string, { score?: number } | number>;
    hard_gate_results_json: Array<{ gate: string; passed: boolean; reason?: string }>;
    evaluation_version: string;
    metadata_json: Record<string, unknown>;
    evidence: Array<{
      id: string;
      claim: string;
      source_url: string | null;
      source_title: string | null;
      publisher_domain: string | null;
      retrieved_at: string;
      verification_status: Draft["versions"][number]["evidence"][number]["verificationStatus"];
      evidence_note: string;
    }>;
    created_at: string;
  }>;
}

interface BackendPubOp {
  id: string;
  draft_version_id: string;
  approval_id: string;
  idempotency_key: string;
  status: PublishingOperation["status"];
  attempt_count: number;
  provider_post_id: string | null;
  provider_response_json: Record<string, unknown>;
  is_mock: boolean;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

function mapDraft(d: BackendDraft, opsByVersion: Map<string, BackendPubOp>): Draft {
  const currentId = d.current_version_id ?? d.versions[0]?.id ?? "";
  const op = opsByVersion.get(currentId) ?? null;

  return {
    id: d.id,
    title: d.title,
    topic: d.topic,
    postType: d.post_type,
    status: d.status,
    currentVersionId: currentId,
    approval: op
      ? {
          id: op.approval_id,
          draftVersionId: op.draft_version_id,
          approvedBy: "local-user",
          approvedAt: op.created_at,
          approvalAction: "approve_and_publish",
        }
      : null,
    publishingOperation: op
      ? {
          id: op.id,
          draftVersionId: op.draft_version_id,
          approvalId: op.approval_id,
          idempotencyKey: op.idempotency_key,
          status: op.status,
          attemptCount: op.attempt_count,
          providerPostId: op.provider_post_id,
          providerPostUrl:
            typeof op.provider_response_json?.provider_url === "string"
              ? op.provider_response_json.provider_url
              : null,
          errorMessage: op.error_message,
          isMock: op.is_mock,
          createdAt: op.created_at,
          updatedAt: op.updated_at,
        }
      : null,
    createdAt: d.created_at,
    updatedAt: d.updated_at,
    versions: d.versions.map((v) => {
      const bd = v.score_breakdown_json;
      const num = (key: string, alt?: string): number => {
        const val = bd[key] ?? (alt ? bd[alt] : undefined);
        if (typeof val === "number") return val;
        if (val && typeof val === "object" && typeof val.score === "number") return val.score;
        return 0;
      };
      return {
        id: v.id,
        draftId: v.draft_id,
        versionNumber: v.version_number,
        content: v.content,
        characterCount: v.character_count,
        confidenceScore: v.confidence_score,
        scoreBreakdown: {
          factual: num("factual_accuracy", "factual"),
          relevance: num("relevance"),
          voice: num("authenticity", "voice"),
          originality: num("originality"),
          clarity: num("clarity"),
        },
        hardGateResults: v.hard_gate_results_json,
        evaluationVersion: v.evaluation_version,
        audienceContext: String(
          v.metadata_json?.audience_context ?? "General technical audience"
        ),
        similarityWarning: null,
        suggestedMedia: null,
        createdAt: v.created_at,
        evidence: v.evidence.map((e) => ({
          id: e.id,
          draftVersionId: v.id,
          claim: e.claim,
          sourceUrl: e.source_url,
          sourceTitle: e.source_title,
          publisherDomain: e.publisher_domain,
          retrievedAt: e.retrieved_at,
          verificationStatus: e.verification_status,
          evidenceNote: e.evidence_note,
        })),
      };
    }),
  };
}

export const echoApi = {
  isMockMode: USE_MOCK_DATA,

  async getDrafts(): Promise<Draft[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().drafts;
    }
    const userId = await resolveUserId();
    const [rawDrafts, rawOps] = await Promise.all([
      requestJson<BackendDraft[]>(`/drafts?user_id=${userId}`),
      requestJson<BackendPubOp[]>("/publishing-operations"),
    ]);
    const opsByVersion = new Map(rawOps.map((o) => [o.draft_version_id, o]));
    return rawDrafts.map((d) => mapDraft(d, opsByVersion));
  },

  async approveAndPublish(draftId: string, versionId: string): Promise<Draft> {
    if (USE_MOCK_DATA) {
      await delay(220);
      return useEchoStore.getState().approveAndPublishMock(draftId, versionId);
    }
    const userId = await resolveUserId();
    await requestJson(`/drafts/${draftId}/approve-and-publish`, {
      method: "POST",
      body: JSON.stringify({ draft_version_id: versionId, user_id: userId }),
    });
    const drafts = await this.getDrafts();
    const found = drafts.find((d) => d.id === draftId);
    if (!found) throw new Error("Draft not found after publishing.");
    return found;
  },

  async getPublishingOperation(operationId: string): Promise<PublishingOperation | null> {
    if (USE_MOCK_DATA) {
      await delay();
      const draft = useEchoStore
        .getState()
        .drafts.find((d) => d.publishingOperation?.id === operationId);
      return draft?.publishingOperation ?? null;
    }
    const op = await requestJson<BackendPubOp>(`/publishing-operations/${operationId}`);
    return {
      id: op.id,
      draftVersionId: op.draft_version_id,
      approvalId: op.approval_id,
      idempotencyKey: op.idempotency_key,
      status: op.status,
      attemptCount: op.attempt_count,
      providerPostId: op.provider_post_id,
      providerPostUrl:
        typeof op.provider_response_json?.provider_url === "string"
          ? op.provider_response_json.provider_url
          : null,
      errorMessage: op.error_message,
      isMock: op.is_mock,
      createdAt: op.created_at,
      updatedAt: op.updated_at,
    };
  },

  async editDraft(draftId: string, content: string): Promise<Draft> {
    if (USE_MOCK_DATA) {
      await delay(140);
      return useEchoStore.getState().editDraftMock(draftId, content);
    }
    const updated = await requestJson<BackendDraft>(`/drafts/${draftId}/edit`, {
      method: "POST",
      body: JSON.stringify({ content }),
    });
    return mapDraft(updated, new Map());
  },

  async regenerateDraft(draftId: string): Promise<Draft> {
    if (USE_MOCK_DATA) {
      await delay(260);
      return useEchoStore.getState().regenerateDraftMock(draftId);
    }
    const updated = await requestJson<BackendDraft>(`/drafts/${draftId}/regenerate`, {
      method: "POST",
    });
    return mapDraft(updated, new Map());
  },

  async getJobs(): Promise<Job[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().jobs;
    }
    const res = await requestJson<{
      items: Array<{
        id: string;
        job_type: JobType;
        label: string;
        status: Job["status"];
        progress: number;
        created_at: string;
        updated_at: string;
        result_json: Record<string, unknown> | null;
        error_message: string | null;
      }>;
    }>("/jobs");
    return res.items.map((j) => ({
      id: j.id,
      type: j.job_type,
      label: j.label,
      status: j.status,
      progress: j.progress,
      createdAt: j.created_at,
      updatedAt: j.updated_at,
      outputSummary: j.result_json ? JSON.stringify(j.result_json) : null,
      errorMessage: j.error_message,
    }));
  },

  async triggerJob(type: JobType, label: string): Promise<Job> {
    if (USE_MOCK_DATA) {
      await delay(180);
      return useEchoStore.getState().createJobMock(type, label);
    }
    const userId = await resolveUserId();
    const j = await requestJson<{
      id: string;
      job_type: JobType;
      label: string;
      status: Job["status"];
      progress: number;
      created_at: string;
      updated_at: string;
      result_json: Record<string, unknown> | null;
      error_message: string | null;
    }>("/jobs", {
      method: "POST",
      body: JSON.stringify({
        job_type: type,
        label,
        user_id: userId,
        payload: { topic: label },
      }),
    });
    return {
      id: j.id,
      type: j.job_type,
      label: j.label,
      status: j.status,
      progress: j.progress,
      createdAt: j.created_at,
      updatedAt: j.updated_at,
      outputSummary: j.result_json ? JSON.stringify(j.result_json) : null,
      errorMessage: j.error_message,
    };
  },

  async getResearch(): Promise<ResearchTopic[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().research;
    }
    const userId = await resolveUserId();
    const rows = await requestJson<
      Array<{
        id: string;
        query: string;
        summary: string | null;
        created_at: string;
        saved_to_knowledge_base: boolean;
        sources: Array<{
          title: string;
          source_url: string;
          publisher_domain: string | null;
          retrieved_at: string;
          reliability: "high" | "medium" | "unverified";
        }>;
        claims_json: Array<{
          claim: string;
          verification_status: ResearchTopic["claims"][number]["verificationStatus"];
          source_title?: string;
          source_url?: string;
          evidence_note?: string;
        }>;
      }>
    >(`/research?user_id=${userId}`);
    return rows.map((r) => ({
      id: r.id,
      query: r.query,
      summary: r.summary ?? "",
      retrievedAt: r.created_at,
      savedToKnowledgeBase: r.saved_to_knowledge_base,
      sources: r.sources.map((s) => ({
        title: s.title,
        url: s.source_url,
        domain: s.publisher_domain ?? "source",
        publishedAt: s.retrieved_at,
        reliability: s.reliability,
      })),
      claims: r.claims_json.map((c, idx) => ({
        id: `${r.id}_c_${idx}`,
        claim: c.claim,
        verificationStatus: c.verification_status,
        sourceTitle: c.source_title ?? "Source",
        sourceUrl: c.source_url ?? "",
        domain: "source",
        excerpt: c.evidence_note ?? "",
      })),
    }));
  },

  async runResearchQuery(query: string): Promise<ResearchTopic> {
    if (USE_MOCK_DATA) {
      await delay(220);
      return useEchoStore.getState().runResearchQueryMock(query);
    }
    const userId = await resolveUserId();
    const r = await requestJson<{
      id: string;
      query: string;
      summary: string | null;
      created_at: string;
      saved_to_knowledge_base: boolean;
    }>("/research", {
      method: "POST",
      body: JSON.stringify({ user_id: userId, query }),
    });
    return {
      id: r.id,
      query: r.query,
      summary: r.summary ?? "",
      retrievedAt: r.created_at,
      savedToKnowledgeBase: r.saved_to_knowledge_base,
      sources: [],
      claims: [],
    };
  },

  async toggleSaveResearch(id: string): Promise<ResearchTopic> {
    if (USE_MOCK_DATA) {
      await delay(100);
      return useEchoStore.getState().toggleSaveResearchMock(id);
    }
    const r = await requestJson<{
      id: string;
      query: string;
      summary: string | null;
      created_at: string;
      saved_to_knowledge_base: boolean;
    }>(`/research/${id}/save`, { method: "POST" });
    return {
      id: r.id,
      query: r.query,
      summary: r.summary ?? "",
      retrievedAt: r.created_at,
      savedToKnowledgeBase: r.saved_to_knowledge_base,
      sources: [],
      claims: [],
    };
  },

  async getTrends(): Promise<TrendItem[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().trends;
    }
    const userId = await resolveUserId();
    const rows = await requestJson<
      Array<{
        id: string;
        topic: string;
        category: string;
        source_count: number;
        source_quality: string;
        why_trending: string;
        sources: Array<{ publisher: string }>;
        detected_at: string;
      }>
    >(`/trends?user_id=${userId}`);
    return rows.map((t) => ({
      id: t.id,
      topic: t.topic,
      category: t.category,
      velocityScore: t.source_quality === "high" ? 88 : 74,
      relevanceScore: 85,
      sourceCount: t.source_count,
      summary: t.why_trending,
      permittedSources: t.sources.map((s) => s.publisher),
      detectedAt: t.detected_at,
    }));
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
    const userId = await resolveUserId();
    const res = await requestJson<{
      historical_snapshots: Array<{
        id: string;
        provider_post_id: string;
        post_excerpt: string;
        post_type: Draft["postType"];
        published_at: string;
        captured_at: string;
        impressions: number | null;
        likes: number | null;
        reposts: number | null;
        replies: number | null;
        bookmarks: number | null;
        engagement_rate: number | null;
      }>;
      performance_over_time: Array<{
        date: string;
        impressions: number | null;
        engagements: number | null;
      }>;
    }>(`/analytics/overview?user_id=${userId}`);
    return {
      snapshots: res.historical_snapshots.map((s) => ({
        id: s.id,
        providerPostId: s.provider_post_id,
        postExcerpt: s.post_excerpt,
        postType: s.post_type,
        publishedAt: s.published_at,
        capturedAt: s.captured_at,
        impressions: s.impressions,
        likes: s.likes,
        reposts: s.reposts,
        replies: s.replies,
        bookmarks: s.bookmarks,
        engagementRate: s.engagement_rate,
      })),
      trend: res.performance_over_time.map((p) => ({
        date: p.date,
        impressions: p.impressions ?? 0,
        engagements: p.engagements ?? 0,
        postsPublished: 1,
      })),
    };
  },

  async getMemory(): Promise<MemoryEntry[]> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().memory;
    }
    const userId = await resolveUserId();
    const rows = await requestJson<
      Array<{
        id: string;
        category: MemoryEntry["category"];
        title: string;
        content: string;
        source: string;
        updated_at: string;
      }>
    >(`/memory?user_id=${userId}`);
    return rows.map((m) => ({
      id: m.id,
      category: m.category,
      title: m.title,
      content: m.content,
      source: m.source,
      updatedAt: m.updated_at,
    }));
  },

  async upsertMemory(
    entry: Omit<MemoryEntry, "id" | "updatedAt"> & { id?: string }
  ): Promise<MemoryEntry> {
    if (USE_MOCK_DATA) {
      await delay(120);
      return useEchoStore.getState().upsertMemoryMock(entry);
    }
    const userId = await resolveUserId();
    const categoryMap: Record<string, string> = {
      writing_preference: "writing_style",
      approved_fact: "user_approved_facts",
      project_interest: "technical_interests",
    };
    const mappedCategory = categoryMap[entry.category] ?? entry.category;
    const saved = entry.id
      ? await requestJson<{
          id: string;
          category: MemoryEntry["category"];
          title: string;
          content: string;
          source: string;
          updated_at: string;
        }>(`/memory/${entry.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            category: mappedCategory,
            title: entry.title,
            content: entry.content,
          }),
        })
      : await requestJson<{
          id: string;
          category: MemoryEntry["category"];
          title: string;
          content: string;
          source: string;
          updated_at: string;
        }>("/memory", {
          method: "POST",
          body: JSON.stringify({
            user_id: userId,
            category: mappedCategory,
            title: entry.title,
            content: entry.content,
            source: entry.source,
            proposed: false,
          }),
        });
    return {
      id: saved.id,
      category: saved.category,
      title: saved.title,
      content: saved.content,
      source: saved.source,
      updatedAt: saved.updated_at,
    };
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
    const userId = await resolveUserId();
    const [xStatus, health] = await Promise.all([
      requestJson<{
        connected: boolean;
        handle: string | null;
        scopes: string[];
        is_mock: boolean;
        token_expires_at: string | null;
      }>(`/integrations/x/status?user_id=${userId}`),
      requestJson<{
        database: { connected: boolean; pgvector: boolean };
        redis_connected: boolean;
      }>("/health"),
    ]);
    return {
      x: {
        connected: xStatus.connected,
        handle: xStatus.handle,
        accountName: xStatus.is_mock ? "Echo Mock Account" : xStatus.handle,
        scopes: xStatus.scopes,
        tokenExpiresAt: xStatus.token_expires_at,
        mode: xStatus.is_mock ? "mock" : "official_api",
        archiveLastImportedAt: null,
        archivedPostCount: 0,
      },
      llm: {
        provider: "configured-in-backend-env",
        model: "mock-echo-v1",
        configured: false,
        embeddingModel: "local-hash-v1",
        status: "mock_fallback",
      },
      api: {
        backendUrl: API_BASE_URL,
        postgresConnected: health.database.connected,
        pgvectorEnabled: health.database.pgvector,
        redisConnected: health.redis_connected,
        celeryWorkersOnline: health.redis_connected ? 1 : 0,
      },
    };
  },

  async toggleXConnection(): Promise<IntegrationStatus> {
    if (USE_MOCK_DATA) {
      await delay(180);
      return useEchoStore.getState().toggleXConnectionMock();
    }
    const userId = await resolveUserId();
    const current = await this.getIntegrations();
    if (current.x.connected) {
      await requestJson(`/integrations/x/disconnect?user_id=${userId}`, {
        method: "POST",
      });
    } else {
      const start = await requestJson<{ state: string; is_mock: boolean }>(
        `/integrations/x/connect?user_id=${userId}`,
        { method: "POST" }
      );
      if (start.is_mock) {
        await requestJson(`/integrations/x/callback?user_id=${userId}`, {
          method: "POST",
          body: JSON.stringify({ code: "mock_code", state: start.state }),
        });
      }
    }
    return this.getIntegrations();
  },

  async getSettings(): Promise<EchoSettings> {
    if (USE_MOCK_DATA) {
      await delay();
      return useEchoStore.getState().settings;
    }
    const userId = await resolveUserId();
    return requestJson<EchoSettings>(`/settings?user_id=${userId}`);
  },

  async updateSettings(next: Partial<EchoSettings>): Promise<EchoSettings> {
    if (USE_MOCK_DATA) {
      await delay(120);
      return useEchoStore.getState().updateSettingsMock(next);
    }
    const userId = await resolveUserId();
    return requestJson<EchoSettings>(`/settings?user_id=${userId}`, {
      method: "PATCH",
      body: JSON.stringify(next),
    });
  },
};
