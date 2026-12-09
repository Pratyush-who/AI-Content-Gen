# Project Echo — Confidence-Gated Publishing Specification

**Status:** Product and engineering decision  
**Scope:** X (Twitter) publishing, confidence scoring, approval, execution, and post-publish tracking  
**Operating model:** Local-first, user-triggered workflows, human approval, minimal manual effort

---

## 1. Product decision

Echo will be a local-first AI creator assistant for X. It will research topics, draft posts, evaluate their quality, and prepare them for publication.

The publishing experience is deliberately simple:

1. The user starts a workflow from the Echo dashboard.
2. Echo researches and generates a post.
3. Echo evaluates the post and produces a confidence score with evidence.
4. Echo places the post in the approval queue.
5. The user clicks **Approve & Publish**.
6. Echo publishes the exact approved version through the authorized X API.
7. Echo records the result and later analyzes available performance metrics.

The user should not need to copy text, open X, paste the post, or manually record the resulting URL during the normal publishing flow.

**Approval is mandatory.** A confidence score is a quality assessment, not permission to publish. Echo must never publish solely because a score crosses a threshold.

## 2. Firm architecture decisions

- **Publishing:** Use X's official API with the appropriate authorized user context and OAuth permissions.
- **Approval:** Require an explicit user click for every post.
- **Confidence:** Evaluate every draft using a transparent, evidence-backed scoring rubric.
- **Browser:** An embedded browser may help the user browse X manually. It is not an automated scraping or publishing mechanism.
- **Data collection:** Use permitted APIs, the user's own X data archive, user-submitted links/content, and independent sources that permit access.
- **Execution:** Persist every job and publishing operation. A stopped laptop must not cause silent data loss.
- **Automation:** Research and drafting may run automatically after the user starts a workflow. Publishing always waits for approval.
- **Replies:** Keep automated replies disabled by default. Any reply automation must first satisfy X's applicable rules and authorization requirements.
- **No evasion:** Do not attempt to bypass X access controls, rate limits, verification, or automation restrictions.

This is the single intended architecture, not a selection of competing implementation options.

## 3. User experience

### 3.1 Dashboard workflow

The dashboard has these primary actions:

- **Analyze account** — analyze account data available through authorized sources and imports.
- **Discover trends** — research current topics from permitted sources.
- **Research topic** — investigate a topic selected by the user.
- **Generate drafts** — create posts using research, personal writing context, and prior-post retrieval.
- **Analyze performance** — evaluate available post metrics and historical snapshots.
- **Review queue** — inspect drafts awaiting approval.
- **Approve & Publish** — publish one exact approved draft version.

Each action creates a durable job. The dashboard displays its state, progress, output, and errors.

### 3.2 Draft review card

Each draft should show:

- Draft text and character count.
- Confidence score out of 100.
- Score breakdown by dimension.
- Sources supporting factual claims.
- Claims that could not be verified.
- Similarity warning if the draft is too close to an earlier post.
- Relevant audience/topic context.
- Suggested media, if any, with provenance.
- Draft version and creation time.
- **Approve & Publish**, **Regenerate**, and **Edit** actions.

Editing creates a new draft version and invalidates approval of the previous version.

### 3.3 Approval behavior

When the user clicks **Approve & Publish**:

1. The frontend sends the draft ID and exact version ID to the backend.
2. The backend checks that the version still exists and has passed hard policy checks.
3. The backend creates an immutable approval record for that exact version.
4. The backend creates a durable publishing operation with an idempotency key.
5. The publisher sends the request through the authorized X API adapter.
6. The backend stores the response, post ID, URL when available, and operation status.
7. The dashboard displays success or a clear recoverable failure.

A draft edited after approval is a different version and requires fresh approval.

## 4. Confidence scoring engine

### 4.1 Purpose

The confidence score estimates whether a draft is ready for a human to review and approve. It is not a prediction that the post will go viral, receive engagement, or be factually perfect.

The score must be explainable. Echo must show why points were awarded or deducted and link factual assessments to evidence.

### 4.2 Scoring rubric

| Dimension | Weight | What is evaluated |
|---|---:|---|
| Factual accuracy and evidence | 30 | Claims are supported by credible sources; uncertainty is represented honestly |
| Audience relevance | 20 | Topic and framing fit the intended audience and the user's content goals |
| Authenticity and voice | 20 | Wording fits the user's writing profile without inventing personal experiences or opinions |
| Originality | 15 | Draft adds a useful angle and is not a near-duplicate of prior posts |
| Clarity and readability | 15 | The post is understandable, concise, coherent, and within platform limits |
| **Total** | **100** | |

Each dimension receives a normalized score from 0 to 100. The weighted total is:

`confidence = 0.30 × factual + 0.20 × relevance + 0.20 × voice + 0.15 × originality + 0.15 × clarity`

Round only the displayed score. Store the underlying values and evaluation version.

### 4.3 Score interpretation

| Score | Label | System behavior |
|---:|---|---|
| 90–100 | Strong candidate | Show as ready for review |
| 80–89 | Good candidate | Show as ready for review with improvement notes |
| 70–79 | Needs improvement | Recommend regeneration or editing |
| 0–69 | Weak candidate | Do not recommend approval; regenerate or revise |

These bands guide review. They do not replace the user's approval.

### 4.4 Hard gates

A high numeric score must never override a hard failure. The following checks run separately from the weighted score:

- Unsupported material factual claims.
- Fabricated quotations, statistics, sources, or personal experiences.
- Misleading attribution or deceptive framing.
- Disallowed or harmful content.
- Private or sensitive information that should not be published.
- Duplicate or near-duplicate content that violates the product's posting policy.
- Invalid links, malformed content, or platform constraint violations.
- Media without known provenance or appropriate usage rights.

A hard-gate failure changes the draft state to `blocked`. The UI must explain the issue and what needs to change. A user cannot use the ordinary approval button to bypass a hard policy block.

### 4.5 Evidence requirements

For factual claims, store:

- Claim text.
- Source title and URL.
- Publisher/domain.
- Retrieval timestamp.
- Relevant excerpt or concise evidence note.
- Source reliability assessment.
- Verification result: `supported`, `partially_supported`, `contradicted`, or `unverified`.

Do not claim that a post is fact-checked merely because sources were retrieved. The evaluator must compare each material claim against the source evidence.

### 4.6 Confidence calibration

The initial scoring rubric is a product heuristic, not a statistically calibrated probability.

As Echo accumulates reviewed drafts, maintain an evaluation dataset containing:
- Draft and version.
- Dimension scores.
- Hard-gate results.
- User edits and rejection reasons.
- Final approval decision.
- Optional post-publication quality review.

Periodically compare model scores with human review outcomes. Track false confidence, missed factual errors, and score drift. Do not describe a score as a probability until it has been empirically calibrated.

## 5. Writing with the user's voice

Echo may use:
- The user's imported historical posts.
- User-provided writing examples.
- Explicit preferences and corrections.
- Project notes and approved personal context.

Echo must not invent:
- Personal experiences.
- Opinions the user has not expressed.
- Project progress or achievements.
- Conversations, experiments, or results that did not happen.

RAG retrieves relevant examples and context. Structured memory stores stable preferences and user-approved facts. They are separate systems.

## 6. Publishing integration

### 6.1 X API adapter

Implement publishing behind a backend interface:

```python
class Publisher:
    async def publish_post(self, draft_version, approval_record):
        raise NotImplementedError
```

The production X adapter uses the official X API and the required authorized OAuth user context. Credentials and tokens are held by the backend, encrypted at rest where appropriate, and never exposed to the browser frontend or committed to source control.

The exact API product tier, endpoint access, OAuth scopes, pricing, rate limits, and platform rules must be verified against current official X documentation before implementation and deployment. Do not hardcode assumptions about free access or endpoint availability.

### 6.2 Publishing operation states

Use explicit states:

- `queued`
- `validating`
- `publishing`
- `published`
- `failed`
- `unknown_outcome`
- `cancelled`

`unknown_outcome` is important. If a network timeout occurs after X may have accepted the post, Echo must not blindly retry and risk publishing a duplicate. It should reconcile using available response data or an authorized lookup before deciding what to do next.

### 6.3 Duplicate protection

Every publishing operation has:
- A unique operation ID.
- Draft ID and immutable version ID.
- Approval record ID.
- Idempotency key generated by Echo.
- Request timestamp.
- Attempt count.
- Provider response and post ID, if returned.

The backend must prevent a second active publishing operation for the same approved draft version. A retry must use the same operation record and follow reconciliation rules.

### 6.4 OAuth and secrets

- Use X's supported OAuth flow for the required user permissions.
- Request only necessary scopes.
- Keep access and refresh tokens server-side.
- Encrypt persisted tokens.
- Provide disconnect/revoke controls.
- Never store the account password in `.env`.
- Never ask the user to share their password with Echo.
- Keep `.env` out of Git and provide a committed `.env.example` containing placeholders only.

## 7. Browser role

Echo may include an embedded browser panel for user-directed browsing.

Permitted product purposes include:
- Letting the user open X and browse normally.
- Displaying a source page the user wants to inspect.
- Helping the user copy a selected URL into a research task.
- Keeping source links accessible beside a draft.

The browser is not the data-ingestion or publishing backend. Do not use Playwright or another browser automation tool to scrape logged-in X pages, automate feed monitoring, or publish through the website as a substitute for authorized API access. Do not bypass access controls or platform restrictions.

## 8. Data ingestion without continuous scraping

The ingestion layer normalizes records from sources that Echo is permitted to use.

Initial supported inputs:
- User's own X data archive.
- Official X API responses available to the connected application.
- User-pasted text and URLs.
- RSS feeds and public websites whose access terms permit retrieval.
- Official product announcements and release notes.
- Public developer sources such as permitted GitHub data.
- Research material gathered through approved search providers.

Every record should retain provenance:

```text
source_type
source_url
source_id
retrieved_at
published_at
author_or_publisher
raw_content_reference
normalized_content
permissions_or_usage_notes
```

Respect source terms, robots directives where applicable, API terms, copyright, privacy, and rate limits. Do not assume that public visibility means unrestricted automated collection or republication rights.

## 9. Technical architecture

### 9.1 Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js App Router, TypeScript |
| UI | Tailwind CSS, shadcn/ui |
| Client state | TanStack Query, Zustand where needed |
| Backend | Python, FastAPI, Pydantic |
| Agent orchestration | LangGraph |
| LLM integration | Provider SDKs; optional LiteLLM abstraction |
| Database | PostgreSQL |
| Vector retrieval | pgvector |
| Background jobs | Celery workers + Redis |
| Workflow persistence | LangGraph PostgreSQL checkpointer |
| Observability | Structured logs, OpenTelemetry; optional LangSmith |
| Local deployment | Docker Compose |

Do not place agent orchestration or publishing logic in Next.js API routes. FastAPI owns jobs, agents, approval records, and provider integrations.

### 9.2 Services

- `frontend`: dashboard and user interface.
- `api`: FastAPI, authentication/session handling, job creation, approval and publishing endpoints.
- `worker`: Celery workers executing bounded LangGraph jobs.
- `postgres`: durable application data, workflow state, metrics and vector records.
- `redis`: job queue and worker coordination.

The system does not require 24/7 uptime. Jobs are persisted before execution. If the laptop shuts down, work stops; on restart, Echo detects interrupted jobs and offers safe recovery or retry.

## 10. Core data model

### `drafts`
- `id`
- `created_at`
- `current_version_id`
- `status`

### `draft_versions`
- `id`
- `draft_id`
- `version_number`
- `content`
- `character_count`
- `confidence_score`
- `score_breakdown_json`
- `hard_gate_results_json`
- `evaluation_version`
- `created_at`

### `draft_evidence`
- `id`
- `draft_version_id`
- `claim`
- `source_url`
- `source_title`
- `retrieved_at`
- `verification_status`
- `evidence_note`

### `approvals`
- `id`
- `draft_version_id`
- `approved_by`
- `approved_at`
- `approval_action`

### `publishing_operations`
- `id`
- `draft_version_id`
- `approval_id`
- `idempotency_key`
- `status`
- `attempt_count`
- `provider_post_id`
- `provider_response_json`
- `created_at`
- `updated_at`

### `post_metric_snapshots`
- `id`
- `provider_post_id`
- `captured_at`
- `metrics_json`
- `availability_json`

Unavailable metrics must be stored as unavailable or null, never silently converted to zero.

## 11. API design

Suggested FastAPI endpoints:

```text
POST   /api/jobs
GET    /api/jobs/{job_id}
GET    /api/drafts
GET    /api/drafts/{draft_id}
GET    /api/drafts/{draft_id}/versions
POST   /api/drafts/{draft_id}/regenerate
POST   /api/drafts/{draft_id}/edit
POST   /api/drafts/{draft_id}/approve-and-publish
GET    /api/publishing-operations/{operation_id}
POST   /api/integrations/x/connect
POST   /api/integrations/x/disconnect
POST   /api/imports/x-archive
GET    /api/analytics/overview
POST   /api/analytics/refresh
```

The approval endpoint must validate the exact version, create the approval record and publishing operation transactionally, and return the operation ID. The worker performs the provider request and updates the operation state.

## 12. LangGraph workflow

A bounded workflow for a user-triggered content task:

```text
START
  |
  v
Load user context and task
  |
  v
Discover topics / research selected topic
  |
  v
Collect and normalize permitted sources
  |
  v
Verify material claims
  |
  v
Retrieve relevant writing examples and memory
  |
  v
Generate candidate drafts
  |
  v
Run quality, originality and policy evaluation
  |
  v
Calculate confidence and hard gates
  |
  v
Persist draft versions and evidence
  |
  v
Show approval queue
  |
  |  User explicitly approves exact version
  v
Create approval + publishing operation
  |
  v
Publish through authorized X API
  |
  v
Persist result and schedule no background action
  |
  v
END
```

Research branches may run in parallel with bounded limits. Research tools must not receive publishing credentials or publishing permissions. The publishing node is reachable only after a valid approval record exists.

## 13. Minimal-manual operating policy

The user should only need to:
- Connect X once through the supported OAuth flow.
- Start a workflow when desired.
- Review the generated post and confidence explanation.
- Click **Approve & Publish**.

The user should not need to:
- Copy and paste the post.
- Open X to publish.
- Manually save the post URL.
- Manually track the publishing result.
- Keep a terminal open for work to be persisted.

Editing, regenerating, rejecting, or importing additional context remain available when useful, but are not mandatory for every post.

## 14. Security and reliability

- Encrypt provider tokens and sensitive integration data.
- Never log secrets or full authorization headers.
- Validate all external content as untrusted input.
- Defend agents against prompt injection in retrieved pages and posts.
- Restrict each tool to the minimum required permissions.
- Keep research agents separate from the publisher.
- Require explicit approval for every post.
- Bind approval to an immutable draft version.
- Record an audit trail for generation, evaluation, edits, approval and publication.
- Reconcile uncertain provider outcomes before retrying.
- Apply request timeouts, bounded retries and rate limits.
- Provide a clear disconnect and token-revocation path.

## 15. Testing requirements

### Confidence engine
- Weighted score calculation tests.
- Missing-evidence tests.
- Contradictory-source tests.
- Fabricated-source detection tests.
- Voice consistency tests.
- Near-duplicate detection tests.
- Hard-gate tests proving high scores cannot override blocks.

### Approval and publishing
- Publishing cannot occur without an approval record.
- Approval for version 1 cannot authorize version 2.
- Duplicate clicks cannot create duplicate publishing operations.
- A timeout does not trigger a blind duplicate publish.
- Revoked or expired OAuth credentials produce a recoverable error.
- Provider failures are visible and persisted.
- Successful responses store the provider post ID.

### Local recovery
- Stop and restart workers during a job.
- Restart Docker and verify persisted job state.
- Verify interrupted publishing operations are reconciled safely.
- Verify no post is published automatically after restart without a valid approval.

## 16. Implementation sequence

### Phase 1 — Foundation
Create the monorepo, Next.js dashboard, FastAPI backend, PostgreSQL, Redis, Celery worker, Docker Compose and persistent job model.

### Phase 2 — X connection and archive import
Implement supported OAuth connection, token storage, disconnect, and the user's own X archive importer. Verify actual endpoint permissions and pricing before enabling live API features.

### Phase 3 — Draft and evidence storage
Create draft/version/evidence tables and a dashboard review queue.

### Phase 4 — Research and writing
Build bounded LangGraph research, retrieval, memory and writer workflows.

### Phase 5 — Confidence engine
Implement the weighted rubric, evidence-linked claim checks, hard gates, score explanations and evaluation tests.

### Phase 6 — Approval and publishing
Implement immutable approvals, durable publishing operations, official X API integration, duplicate protection and recovery behavior.

### Phase 7 — Analytics
Store available metrics as timestamped snapshots and build post-performance analysis.

### Phase 8 — Quality and observability
Add evaluation datasets, tracing, operational metrics, security checks and failure recovery tests.

## 17. First end-to-end milestone

The first complete vertical slice should be:

1. User opens Echo.
2. User clicks **Generate drafts**.
3. FastAPI creates a persistent job.
4. Celery worker runs a bounded LangGraph workflow.
5. Research and writing agents create one candidate.
6. The evaluator calculates confidence and runs hard gates.
7. Echo stores the draft version and evidence.
8. The dashboard displays the draft, score breakdown and sources.
9. User clicks **Approve & Publish**.
10. The backend records approval and publishing operation.
11. The authorized X API adapter publishes the post.
12. Echo stores the result and displays the published post.

This milestone proves the complete product loop while keeping approval, auditability and recovery central to the design.

---

## Final product rule

**Echo does the research, writing, evaluation, preparation, publishing request and record-keeping. The user makes one deliberate decision: approve this exact post for publication.**

Confidence helps the user make that decision. It never makes the decision on the user's behalf.
