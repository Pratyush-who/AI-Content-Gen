# Project Echo — Complete Platform Documentation

**Status:** Implemented & Locally Verified (Mock AI/X mode)  
**Scope:** Local-first AI content creation, evidence-backed confidence scoring, human-gated X (Twitter) publishing, RAG + structured memory, durable Celery jobs, and analytics

---

## 1. Project Overview

Project Echo is a local-first AI creator assistant for X (Twitter). It researches topics from permitted sources, retrieves personal writing style and prior-post context via PostgreSQL + `pgvector`, drafts candidate posts, evaluates them with a transparent 5-dimension confidence rubric and 9 hard policy gates, and waits for an explicit human **Approve & Publish** click before publishing through the official X API adapter.

**Core Product Rule:** Confidence is a review aid, never permission to publish. Echo never auto-publishes based on score, never stores account passwords, and never uses browser scraping to read X feeds or automate X publishing.

---

## 2. Final Architecture

```mermaid
flowchart LR
    UI["Next.js 16 Frontend (App Router)"] -->|REST JSON| API["FastAPI Backend"]
    API -->|Persist & Query| PG["PostgreSQL 16 + pgvector"]
    API -->|Enqueue / Revoke| REDIS["Redis 7"]
    REDIS -->|Task Queue| WORKER["Celery Worker"]
    WORKER -->|LangGraph Workflows & Agents| LLM["LLMService (Provider-Independent)"]
    WORKER -->|Persist Results & Checkpoints| PG
    API -->|Authorized Publishing Only| PUB["PublishingService"]
    PUB -->|Official API or Mock Adapter| X["X API v2 / MockXClient"]
```

---

## 3. Complete Repository Structure

```text
Twitter-Content/
├── app/                              # Next.js 16 App Router pages & layout
│   ├── analytics/page.tsx            # Engagement trends & metric snapshots
│   ├── content/                      # Content Studio, Queue, History
│   ├── dashboard/page.tsx            # Workspace overview & quick actions
│   ├── integrations/page.tsx         # X OAuth, LLM, DB/Redis status
│   ├── memory/page.tsx               # Structured memory management
│   ├── research/page.tsx             # Topic research & claim verification
│   ├── settings/page.tsx             # Thresholds & locked safety invariants
│   ├── trends/page.tsx               # Permitted trend discovery
│   ├── error.tsx                     # App Router error boundary
│   ├── globals.css                   # Dark theme tokens & color-scheme
│   └── layout.tsx                    # Root layout + QueryClientProvider + AppShell
├── components/
│   ├── draft/draft-review-card.tsx   # Confidence gauge, breakdown, hard gates, editor
│   ├── layout/app-shell.tsx          # Persistent responsive sidebar & status footer
│   ├── providers.tsx                 # TanStack Query provider
│   └── ui/                           # Button, Badge, Panel, Input, State views
├── lib/
│   ├── api/client.ts                 # Typed API client (live FastAPI or isolated mock)
│   ├── mock/data.ts                  # Isolated mock dataset for UI-only mode
│   ├── store/echo-store.ts           # Zustand UI & mock-mode state
│   ├── types/echo.ts                 # Strict TypeScript domain interfaces
│   └── utils.ts                      # Formatting & confidence band helpers
├── backend/
│   ├── alembic/                      # Alembic environment & 0001_initial_schema.py
│   ├── app/
│   │   ├── agents/                   # 7 structured agents + Role ToolRegistry
│   │   ├── ai/                       # LLMService, EmbeddingProvider, factory
│   │   ├── api/                      # FastAPI dependencies & route modules
│   │   ├── core/                     # Config, DB engine, Fernet security, logging
│   │   ├── integrations/x/           # Abstract XClient, OfficialXClient, MockXClient, OAuth
│   │   ├── models/                   # 17 SQLAlchemy 2 ORM models
│   │   ├── repositories/             # Base, Content, User, Job repositories
│   │   ├── schemas/                  # Pydantic v2 request/response schemas
│   │   ├── services/                 # Job, Ingestion, RAG, Memory, Confidence, Studio, Publishing, Analytics, Trends
│   │   ├── workers/                  # Celery app & durable task runner
│   │   └── workflows/                # LangGraph StateGraph bounded content workflow
│   ├── tests/                        # 34 pytest tests + eval_dataset.json
│   ├── Dockerfile
│   ├── entrypoint.sh                 # Runs `alembic upgrade head` on API startup
│   └── pyproject.toml
├── infra/docker-compose.yml          # Standalone DB + Redis compose file
├── docker-compose.yml                # Full 5-service Compose stack
├── Dockerfile                        # Next.js production container
├── .env.example                      # Environment variable template
└── PROJECT_ECHO_COMPLETE_DOCUMENTATION.md
```

---

## 4. Technology Stack and Reasons

| Layer | Choice | Reason |
|---|---|---|
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind CSS, TanStack Query, Zustand, Recharts | Type-safe UI, responsive developer-tool aesthetic, clean polling & client state |
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Strong schema validation, clean separation of routes/services/repositories |
| AI & Orchestration | LangGraph `StateGraph`, provider-independent `LLMService` | Bounded workflows, parallel branches, checkpoints, no vendor lock-in |
| Database & RAG | PostgreSQL 16 + `pgvector` | Single ACID boundary for relational state, FTS, and vector embeddings |
| Background Jobs | Celery + Redis | Durable DB-backed job records with reliable queue coordination |
| Deployment | Docker Compose | Reproducible local-first environment with persistent volumes |

---

## 5. Installation Prerequisites

- **Docker & Docker Compose** (v29+ tested) for containerized local execution
- **Node.js 22+** & `npm` (for local frontend development)
- **Python 3.11+** (tested on Python 3.14.7 locally and Python 3.12 in Docker)

---

## 6. Environment Variable Reference

Defined in [.env.example](file:///d:/Pratyush/AI/Twitter-Content/.env.example):

- **Frontend:** `NEXT_PUBLIC_APP_NAME`, `NEXT_PUBLIC_API_BASE_URL` (`http://localhost:8000/api`), `NEXT_PUBLIC_USE_MOCK_DATA` (`false` in Docker, `true` for standalone UI mock mode)
- **Backend:** `ECHO_ENV`, `ECHO_LOG_LEVEL`, `ECHO_CORS_ORIGINS`, `ECHO_TOKEN_ENCRYPTION_KEY`
- **Database:** `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT` (Docker host port defaults to `5433` to avoid colliding with host Postgres on `5432`), `DATABASE_URL`
- **Redis / Celery:** `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- **AI Providers:** `ECHO_LLM_PROVIDER` (`mock` or `openai`), `OPENAI_API_KEY`
- **X Official API:** `X_CLIENT_ID`, `X_CLIENT_SECRET`, `X_REDIRECT_URI`, `X_USE_MOCK_PUBLISHER` (`true` by default)

---

## 7. Local Setup (Without Docker)

```powershell
# Frontend
npm install
npm run dev

# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

---

## 8. Docker Setup

```powershell
# Build and start all 5 services (postgres, redis, api, worker, frontend)
docker compose up --build -d

# Check status
docker compose ps

# Stop cleanly while preserving echo_pgdata and echo_redisdata volumes
docker compose down
```

---

## 9. Database Setup and Migrations

- Initial migration [0001_initial_schema.py](file:///d:/Pratyush/AI/Twitter-Content/backend/alembic/versions/0001_initial_schema.py) enables `CREATE EXTENSION IF NOT EXISTS vector` on PostgreSQL and creates all **17 tables**:
  `users`, `integration_accounts`, `posts`, `post_metric_snapshots`, `drafts`, `draft_versions`, `draft_evidence`, `approvals`, `publishing_operations`, `research_tasks`, `research_sources`, `memory_entries`, `documents`, `document_chunks`, `embeddings`, `background_jobs`, `agent_executions`.
- In Docker, `echo-api` runs `alembic upgrade head` automatically via [entrypoint.sh](file:///d:/Pratyush/AI/Twitter-Content/backend/entrypoint.sh) before starting Uvicorn.

---

## 10. Backend API Reference

| Group | Endpoints |
|---|---|
| Health & Bootstrap | `GET /api/health`, `GET /api/users/bootstrap`, `GET /api/settings`, `PATCH /api/settings` |
| Background Jobs | `POST /api/jobs`, `GET /api/jobs`, `GET /api/jobs/{job_id}`, `POST /api/jobs/{job_id}/retry`, `POST /api/jobs/{job_id}/cancel` |
| X Integration | `GET /api/integrations/x/status`, `POST /api/integrations/x/connect`, `POST /api/integrations/x/callback`, `POST /api/integrations/x/disconnect` |
| Imports & Ingestion | `POST /api/imports/x-archive`, `POST /api/imports/x-posts`, `POST /api/imports/sources` |
| Knowledge & RAG | `GET /api/documents`, `POST /api/documents/upload`, `POST /api/documents/upload-file`, `POST /api/retrieval/query` |
| Memory | `GET /api/memory`, `POST /api/memory`, `PATCH /api/memory/{entry_id}`, `POST /api/memory/{entry_id}/approve`, `POST /api/memory/{entry_id}/reject`, `DELETE /api/memory/{entry_id}` |
| Content Studio | `POST /api/drafts/generate`, `GET /api/drafts`, `GET /api/drafts/{draft_id}`, `GET /api/drafts/{draft_id}/versions`, `POST /api/drafts/{draft_id}/edit`, `POST /api/drafts/{draft_id}/regenerate` |
| Publishing | `POST /api/drafts/{draft_id}/approve-and-publish`, `GET /api/publishing-operations`, `GET /api/publishing-operations/{operation_id}`, `POST /api/publishing-operations/{operation_id}/reconcile` |
| Trends, Research & Analytics | `GET /api/trends`, `POST /api/trends/discover`, `GET /api/research`, `POST /api/research`, `POST /api/research/{task_id}/save`, `GET /api/analytics/overview`, `POST /api/analytics/snapshots` |

---

## 11. Frontend Routes

`/dashboard`, `/content`, `/content/queue`, `/content/history`, `/research`, `/trends`, `/analytics`, `/memory`, `/integrations`, `/settings` (plus `/` redirecting to `/dashboard`).

---

## 12. LangGraph Agent Architecture

```mermaid
flowchart TD
    START([START]) --> LC[load_context]
    LC --> RB[research_branch]
    LC --> VB[voice_memory_branch]
    RB --> WD[write_draft]
    VB --> WD
    WD --> EQ[evaluate_quality]
    EQ -->|hard_gate_passed = False AND iteration < max_iterations| WD
    EQ -->|hard_gate_passed = True OR iteration >= max_iterations| PFA[persist_for_approval]
    PFA --> END([END — Awaiting Human Approval])
```

- **7 Agent Modules:** `ActivityAgent`, `TrendDiscoveryAgent`, `ResearchAgent`, `WriterAgent`, `AnalyticsAgent`, `MemoryAgent`, `QualityAgent`.
- **Tool Permissions:** Enforced by `ToolRegistry` (`backend/app/agents/tools.py`). `publish_to_x` is excluded from every agent role and raises `ToolPermissionError` (`403`).
- **Execution Tracing:** Every agent run records an `AgentExecution` row in PostgreSQL.

---

## 13. AI Provider Configuration

[llm_service.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/ai/llm_service.py) abstracts LLM calls behind `LLMProvider` (`OpenAICompatibleProvider`, `MockLLMProvider`) with configurable model, temperature, `max_tokens`, timeouts, retries, Pydantic structured output validation, and token usage tracking.

---

## 14. RAG Architecture

[rag_pipeline.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/services/rag_pipeline.py) implements `Ingestion → Parsing → Cleaning → Overlapping Chunking → Metadata Extraction → Embedding → PostgreSQL Storage` across 7 knowledge source types (`historical_posts`, `uploaded_documents`, `project_descriptions`, `approved_personal_facts`, `writing_examples`, `research_documents`, `published_content`).

---

## 15. Embeddings and Retrieval

- **Embeddings:** [embeddings.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/ai/embeddings.py) provides `EmbeddingProvider` (`OpenAIEmbeddingProvider` and `DeterministicLocalEmbeddingProvider`).
- **Hybrid Retrieval:** [retrieval_service.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/services/retrieval_service.py) fuses `pgvector` cosine similarity and PostgreSQL `ts_rank_cd` full-text search with metadata filtering, document deduplication, and optional `LexicalOverlapReranker`.

---

## 16. Structured Memory Architecture

[memory_service.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/services/memory_service.py) manages 7 structured categories (`writing_style`, `tone_preferences`, `technical_interests`, `active_projects`, `user_approved_facts`, `content_preferences`, `rejected_writing_patterns`). Agent-proposed entries remain `is_active=False` (`pending_review`) until explicitly approved by the user.

---

## 17. Confidence Scoring Formula

Implemented in [confidence_engine.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/services/confidence_engine.py):

`confidence = 0.30 × factual_accuracy + 0.20 × relevance + 0.20 × authenticity + 0.15 × originality + 0.15 × clarity`

- **Bands:** `90–100` Strong candidate · `80–89` Good candidate · `70–79` Needs improvement · `< 70` Weak candidate.
- Each dimension returns `score`, `weight`, `explanation`, `evidence_or_examples`, and `improvement_suggestions`.

---

## 18. Hard-Gate Rules

9 separate hard gates run independently of the numeric score: `Unsupported material factual claims`, `Fabricated statistics`, `Fake sources`, `Invented personal experiences`, `Misleading attribution`, `Privacy violations`, `Disallowed content`, `Duplicate content`, and `Invalid links and platform constraints`. Any failure sets `is_blocked=True` and blocks publishing approval.

---

## 19. Draft Versioning

Every edit (`POST /api/drafts/{id}/edit`) or regeneration (`POST /api/drafts/{id}/regenerate`) creates a new immutable `DraftVersion` (`version_number + 1`), updates `current_version_id`, and re-evaluates confidence and hard gates.

---

## 20. Approval Workflow

`PublishingService.approve_and_create_operation()` validates 8 preconditions (draft exists, exact current version exists, all hard gates passed, approval bound to version, valid X connection, `tweet.write` scope, platform constraints, no duplicate active/final operation) before atomically writing `Approval` and `PublishingOperation`.

---

## 21. X OAuth Integration

[oauth.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/integrations/x/oauth.py) implements OAuth 2.0 PKCE S256 (`https://x.com/i/oauth2/authorize`, `POST /2/oauth2/token`, `POST /2/oauth2/revoke`) with Fernet-encrypted tokens stored server-side in `IntegrationAccount`.

---

## 22. Official X Publishing Integration

[official_client.py](file:///d:/Pratyush/AI/Twitter-Content/backend/app/integrations/x/official_client.py) implements `XClient` (`POST /2/tweets`, `GET /2/users/{id}/tweets`, `GET /2/users/me`). Timeouts transition `PublishingOperation` to `unknown_outcome` (`safe_to_retry=False`) until `reconcile_unknown_outcome()` checks authorized X user posts.

---

## 23. Mock Mode vs. Real Mode

- **Mock Mode (`X_USE_MOCK_PUBLISHER=true`, `ECHO_LLM_PROVIDER=mock`):** Uses `MockXClient`, `MockXOAuthClient`, `MockLLMProvider`, and `DeterministicLocalEmbeddingProvider`. All mock publish operations are marked `is_mock=True` (`simulated: true`) and displayed as `Published (Mock)` / `simulated (mock)` in the UI.
- **Real Mode:** Requires `X_CLIENT_ID`, `X_CLIENT_SECRET` (if confidential client), `X_USE_MOCK_PUBLISHER=false`, and `OPENAI_API_KEY` + `ECHO_LLM_PROVIDER=openai`.

---

## 24. Background Jobs and Recovery

`BackgroundJob` records are persisted in PostgreSQL (`pending` → `queued` → `running` → `completed` / `failed` / `interrupted` / `cancelled`) before Celery/Redis enqueueing. On FastAPI startup, `JobService.recover_interrupted_jobs()` marks stale `running`/`queued` jobs as `interrupted` for safe manual retry.

---

## 25. Analytics and Metric Limitations

`AnalyticsService` appends immutable `PostMetricSnapshot` rows without overwriting history. Unavailable metrics remain `None` (rendered as `—`, never `0`). Best-post ranking normalizes for post age and displays a `compatibility_warning` when comparing posts with missing metrics.

---

## 26. Security Model

- Encrypted OAuth tokens at rest (`TokenCipher` / Fernet); passwords never requested or stored.
- Tokens never exposed to Next.js or API status responses (verified by `test_security_secrets_never_appear_in_api_responses`).
- Agents cannot call `publish_to_x`; only `PublishingService` with a matching `Approval` can publish.

---

## 27. Testing Commands and Actual Results

- **Backend Lint & Unit/Integration Suite (`backend/`):**
  - `.\.venv\Scripts\python.exe -m ruff check app tests` → **All checks passed**
  - `.\.venv\Scripts\python.exe -m pytest -v` → **34 passed** (models, repositories, durable jobs, X OAuth/import/ingestion with `httpx.MockTransport`, AI/LangGraph, RAG eval dataset, confidence & 9 hard gates, publishing & 6 security invariants, analytics & E2E journey)
- **Frontend Checks (repo root):**
  - `npx.cmd tsc --noEmit` → **Passed (0 errors)**
  - `npm run lint` → **Passed (0 errors)**
  - `npm run build` → **Passed (all 10 routes + `/` compiled and prerendered)**
- **Live Docker + Playwright E2E Verification:**
  - Verified against running `docker compose up --build -d` (`http://localhost:3000` & `http://localhost:8000/api/health`) using Playwright Chromium: user bootstrap, RAG upload, Mock X connect, Celery `generate_drafts` job execution, `/research` query, Content Studio edit (`v2`), mock `Approve & Publish` (`Published (Mock)` / `simulated (mock)`), `/content/history`, `/analytics`, and persistence across `docker compose down` → `docker compose up -d`.

---

## 28. Docker Commands

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api worker
docker compose down
```

---

## 29. Known Limitations & Unverified External Integrations

- **Live X API & Live OpenAI API:** Not executed against production X or OpenAI servers because live `X_CLIENT_ID`, `X_CLIENT_SECRET`, and `OPENAI_API_KEY` credentials were not provided in this environment. Both are verified through `httpx.MockTransport` and mock adapters; live tier/rate-limit behavior requires real credentials.
- **Standalone Frontend Component Tests (Jest/Vitest):** Not added separately; frontend was verified via TypeScript, ESLint, `next build`, and live Playwright Chromium E2E tests.

---

## 30. Future Improvements

- Add LangGraph `PostgresSaver` checkpointer wiring directly into `worker` tasks for mid-graph resume across worker restarts.
- Add `mypy` strict typecheck to CI alongside `ruff` and `pytest`.
- Add scheduled Celery Beat metric snapshot polling once live X API credentials are configured.
