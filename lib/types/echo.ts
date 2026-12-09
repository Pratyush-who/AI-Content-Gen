export type VerificationStatus =
  | "supported"
  | "partially_supported"
  | "contradicted"
  | "unverified";

export type DraftStatus =
  | "pending_review"
  | "blocked"
  | "approved"
  | "published"
  | "rejected";

export type PublishingOperationStatus =
  | "queued"
  | "validating"
  | "publishing"
  | "published"
  | "failed"
  | "unknown_outcome"
  | "cancelled";

export type JobType =
  | "analyze_account"
  | "discover_trends"
  | "research_topic"
  | "generate_drafts"
  | "analyze_performance";

export type JobStatus = "queued" | "running" | "completed" | "failed" | "interrupted";

export interface ScoreBreakdown {
  factual: number;
  relevance: number;
  voice: number;
  originality: number;
  clarity: number;
}

export interface HardGateResult {
  gate: string;
  passed: boolean;
  reason?: string;
}

export interface DraftEvidence {
  id: string;
  draftVersionId: string;
  claim: string;
  sourceUrl: string | null;
  sourceTitle: string | null;
  publisherDomain: string | null;
  retrievedAt: string;
  verificationStatus: VerificationStatus;
  evidenceNote: string;
}

export interface ApprovalRecord {
  id: string;
  draftVersionId: string;
  approvedBy: string;
  approvedAt: string;
  approvalAction: "approve_and_publish";
}

export interface PublishingOperation {
  id: string;
  draftVersionId: string;
  approvalId: string;
  idempotencyKey: string;
  status: PublishingOperationStatus;
  attemptCount: number;
  providerPostId: string | null;
  providerPostUrl: string | null;
  errorMessage: string | null;
  isMock: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface DraftVersion {
  id: string;
  draftId: string;
  versionNumber: number;
  content: string;
  characterCount: number;
  confidenceScore: number;
  scoreBreakdown: ScoreBreakdown;
  hardGateResults: HardGateResult[];
  evaluationVersion: string;
  audienceContext: string;
  similarityWarning: {
    similarPostId: string;
    similarityScore: number;
    excerpt: string;
  } | null;
  suggestedMedia: {
    label: string;
    provenance: string;
  } | null;
  evidence: DraftEvidence[];
  createdAt: string;
}

export interface Draft {
  id: string;
  title: string;
  topic: string;
  postType: "insight" | "thread_opener" | "release_take" | "technical_note";
  status: DraftStatus;
  currentVersionId: string;
  versions: DraftVersion[];
  approval: ApprovalRecord | null;
  publishingOperation: PublishingOperation | null;
  createdAt: string;
  updatedAt: string;
}

export interface Job {
  id: string;
  type: JobType;
  label: string;
  status: JobStatus;
  progress: number;
  createdAt: string;
  updatedAt: string;
  outputSummary: string | null;
  errorMessage: string | null;
}

export interface ResearchClaim {
  id: string;
  claim: string;
  verificationStatus: VerificationStatus;
  sourceTitle: string;
  sourceUrl: string;
  domain: string;
  excerpt: string;
}

export interface ResearchTopic {
  id: string;
  query: string;
  summary: string;
  retrievedAt: string;
  savedToKnowledgeBase: boolean;
  sources: {
    title: string;
    url: string;
    domain: string;
    publishedAt: string;
    reliability: "high" | "medium" | "unverified";
  }[];
  claims: ResearchClaim[];
}

export interface TrendItem {
  id: string;
  topic: string;
  category: string;
  velocityScore: number;
  relevanceScore: number;
  sourceCount: number;
  summary: string;
  permittedSources: string[];
  detectedAt: string;
}

export interface MetricSnapshot {
  id: string;
  providerPostId: string;
  postExcerpt: string;
  postType: Draft["postType"];
  publishedAt: string;
  capturedAt: string;
  impressions: number | null;
  likes: number | null;
  reposts: number | null;
  replies: number | null;
  bookmarks: number | null;
  engagementRate: number | null;
}

export interface EngagementTrendPoint {
  date: string;
  impressions: number;
  engagements: number;
  postsPublished: number;
}

export interface MemoryEntry {
  id: string;
  category: "writing_preference" | "approved_fact" | "project_interest";
  title: string;
  content: string;
  source: string;
  updatedAt: string;
}

export interface IntegrationStatus {
  x: {
    connected: boolean;
    handle: string | null;
    accountName: string | null;
    scopes: string[];
    tokenExpiresAt: string | null;
    mode: "mock" | "official_api";
    archiveLastImportedAt: string | null;
    archivedPostCount: number;
  };
  llm: {
    provider: string;
    model: string;
    configured: boolean;
    embeddingModel: string;
    status: "ready" | "mock_fallback" | "unconfigured";
  };
  api: {
    backendUrl: string;
    postgresConnected: boolean;
    pgvectorEnabled: boolean;
    redisConnected: boolean;
    celeryWorkersOnline: number;
  };
}

export interface EchoSettings {
  maxCharacterLimit: number;
  requireManualApproval: true;
  autoRepliesEnabled: false;
  confidenceThresholdHint: number;
  defaultPostType: Draft["postType"];
  similarityBlockThreshold: number;
  citationRequiredForClaims: boolean;
}
