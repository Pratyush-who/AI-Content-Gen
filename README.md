# Project Echo

**Local-first AI content creation, confidence-gated evaluation, and human-approved publishing platform for X (Twitter).**

Echo researches topics from permitted sources, retrieves your writing context via PostgreSQL + `pgvector`, drafts candidate posts with LangGraph agents, scores each draft across 5 explainable dimensions and 9 hard policy gates, and waits for an explicit **Approve & Publish** click before publishing through the official X API.

---

## Key Principles

- **Human-gated publishing:** A confidence score is a review aid, never permission to publish. Every post requires an explicit user click bound to an immutable draft version.
- **No browser scraping:** Uses the official X API v2 (OAuth 2.0 PKCE), user-uploaded X archives, and permitted RSS/web/GitHub sources.
- **Local-first durability:** Runs locally via Docker Compose. Jobs are persisted in PostgreSQL before Celery execution and recover safely across restarts.
- **Mock-safe development:** Works end-to-end without external X or OpenAI keys, clearly labeling all simulated operations as `mock` / `simulated`.

---

## Architecture

| Layer | Technology | Location |
|---|---|---|
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind CSS, TanStack Query, Zustand, Recharts | `app/`, `components/`, `lib/` |
| Backend API | Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | `backend/app/` |
| AI & Orchestration | LangGraph `StateGraph`, provider-independent `LLMService` | `backend/app/ai/`, `backend/app/agents/`, `backend/app/workflows/` |
| Database & RAG | PostgreSQL 16 + `pgvector` (hybrid vector + FTS + reranking) | `backend/app/models/`, `backend/app/services/` |
| Background Jobs | Celery + Redis | `backend/app/workers/` |
| Containers | Docker Compose (5 services) | `docker-compose.yml` |

---

## Quick Start (Docker Compose)

```powershell
# 1. Copy environment template (optional for default local mock mode)
Copy-Item .env.example .env

# 2. Build and start postgres, redis, api (runs migrations), worker, and frontend
docker compose up --build -d

# 3. Check container health
docker compose ps
```

- **Dashboard:** [http://localhost:3000](http://localhost:3000)
- **FastAPI Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check:** [http://localhost:8000/api/health](http://localhost:8000/api/health)

Stop the stack while preserving your PostgreSQL and Redis volumes:

```powershell
docker compose down
```

---

## Local Development (Without Docker)

### Frontend
```powershell
npm install
npm run dev
```

### Backend & Tests
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend Checks
```powershell
npx.cmd tsc --noEmit
npm run lint
npm run build
```

---

## Documentation

- **Technical Reference:** [PROJECT_ECHO_COMPLETE_DOCUMENTATION.md](PROJECT_ECHO_COMPLETE_DOCUMENTATION.md)
- **Architecture & Interview Study Guide:** [PROJECT_GUIDE.md](PROJECT_GUIDE.md)
- **Original Product Specification:** [Project_Echo_Confidence_Gated_Publishing.md](Project_Echo_Confidence_Gated_Publishing.md)
