# Recruit Lens — Project Handoff Document

> **Out of date.** This describes v1.0.9, before the work of December 2026. Read `README.md` and Section 4b of `docs/PROJECT_EXPLAINED.md` for the app as it is now.

**Snapshot date:** 2026-12-23
**Repository state:** Branch `main`, HEAD `68c0aea` (tag `v1.0.9`), working tree clean (103 commits total, 23 tags: `v0.1.0` through `v1.0.9`)
**Remote:** `git@github.com:mhd-sajad/Recruit-Lens.git`
**Scope note:** This handoff is based strictly on source code, git history, saved evaluation artifacts in `docs/`, and project documentation inspected directly in this repository. No source code was modified. Items that could not be confirmed from repo files or live checks in this session are explicitly marked **UNVERIFIED**. No real candidate data or secret values are included.

---

## 1. Purpose and Goals

Recruit Lens is an explainable, evidence-grounded recruiter screening platform designed to help invite-only recruiters evaluate batches of resumes against job descriptions (JDs) without black-box LLM scoring.

### Frozen Product Contract (`docs/SPEC.md`)
- **Users & isolation:** Invite-only recruiter accounts; each user sees only their own jobs, resumes, evaluations, decisions, emails, audit logs, and tasks.
- **Core pipeline:** JD and resumes in → parse & validate → section-aware chunking → candidate-isolated hybrid retrieval → bounded feature extraction → deterministic score + plain-language reasons → tier suggestion → grounded agents draft explanation, interview questions, and email templates → Self-RAG critique checks claims against cited evidence → human recruiter decides.
- **Non-negotiable rules:**
  1. Scoring never uses an LLM.
  2. No generated text without cited evidence chunks.
  3. No email sent without an explicit human Send action.
  4. Decisions append to an immutable audit log.
  5. Blind mode hides name, email, and photo during review and before any LLM call.
  6. A candidate missing a must-have skill cannot be assigned `Strong Fit` *(note: live code in `backend/app/core/tiers.py` diverged from this rule in `v1.0.3` — see Section 7)*.
  7. Low parse confidence triggers `Abstain` ("insufficient information") instead of automated scoring.
- **Tiers (suggestions only):** `Strong Fit`, `Interview`, `Hold`, `Reject` (plus `Abstain` guard).
- **Target workflow (17 screens in `docs/SPEC.md`):** Login/logout; dashboard; create job (text/URL); confirm requirements; bulk resume upload; batch progress; ranked table; candidate detail (score, reasons, skills, evidence, timeline, what-if); interview questions editor; copilot Q&A; compare 2–3 candidates; decision with note; email draft/edit/approve/send; post-interview scorecard & re-decision; pipeline board; reports (funnel, agreement, metrics); export (CSV/PDF), settings, blind-mode toggle.
- **Explicit non-goals (`docs/SPEC.md`):** Embedding fine-tuning, multi-company accounts, HR-platform integrations, calendar automation, video analysis, mobile app, OCR of scanned resumes.

### Global Quality Bars (`.agents/AGENTS.md`)
- Backend: typed code, Ruff clean, core logic coverage ≥ 80%, 4xx (never 5xx) on bad input, structured JSON logs with request IDs, no PII in logs.
- Performance/RAM: backend process under 400 MB RSS with one batch loaded; retrieval + scoring under 0.5 s/candidate; 200-resume batch under 5 minutes (300 s) excluding LLM text generation.
- Grounding: every generated sentence cites evidence chunks; unsupported text is rewritten or blocked.
- Frontend: strict TypeScript, keyboard-accessible, labelled inputs, loading/empty/error states.
- Security: zero secrets in repo or history (Gitleaks in pre-commit and CI).

---

## 2. Architecture: Agents, Orchestrator, and Data Flow

### 2.1 Designed vs. Actual Live Runtime Wiring
A critical distinction for anyone taking over this repo is that **several modules built in Batches 2–3 and Phase 2 exist and are unit-tested, but are bypassed by the live FastAPI background worker (`backend/app/worker/tasks.py`).**

#### Designed End-to-End Flow (`docs/SPEC.md`, `backend/app/llm/orchestrator.py`)
```text
JD (text/URL) ──► jd_scraper.py / jd_requirements.py ──► JobRequirements
PDF Resumes   ──► pdf_parser.py (gate + PII split)
              ──► experience_extractor.py + education_extractor.py
              ──► resume_chunker.py (section sliding windows)
              ──► embeddings.py (MiniLM INT8 ONNX) + retrieval.py (BM25 / RRF hybrid, isolated per candidate)
              ──► taxonomy.py + skill_extractor.py (O*NET + curated domain skills, 8,822 canonical)
              ──► features.py (12 bounded features, keyword-stuffing guard)
              ──► scoring.py (MonotonicXGBoostScorer + WeightedBaselineScorer) + reasons.py
              ──► tiers.py (Strong Fit / Interview / Hold / Reject / Abstain)
              ──► llm/orchestrator.py (state machine: PENDING → EVIDENCE_PACKED → EXPLAINING
                                       → INTERVIEW_GEN → EMAIL_GEN → CRITIQUING → COMPLETED)
                     ├── agents/explainer.py
                     ├── agents/interviewer.py
                     ├── agents/emailer.py
                     └── critique.py (Self-RAG numeric/entity + ONNX similarity check, ≤2 rewrites, else BLOCK)
              ──► Human recruiter review & decision via React UI or gated MCP tool
```

#### Actual Live Runtime Flow (`backend/app/api/v1/*`, `backend/app/worker/tasks.py`)
```text
Frontend (React 19 + Vite + TS, served from /app/frontend/dist in Docker)
   │  REST + Bearer JWT (CORS configured via CORS_ORIGINS)
   ▼
FastAPI (backend/app/main.py:create_app)
   ├─ Middleware: RequestIdMiddleware, CORSMiddleware, SecurityHeadersMiddleware
   ├─ Routers (/api/v1): auth, jobs, resumes, tasks, evaluations, copilot, audit_logs
   ├─ Probes: /health, /healthz, /ready, /metrics, /api/v1/ping, /api/v1/echo
   └─ Static mount: / → frontend/dist (if built)
         │
         ├──► POST /api/v1/resumes/upload/{job_id}
         │       validates PDF magic bytes & MAX_UPLOAD_FILE_SIZE_MB (default 10 MB),
         │       saves file via StorageBackend (local or Supabase), creates Resume + BackgroundTask,
         │       schedules worker.tasks.process_batch_ingestion(task_id)
         │
         ├──► process_batch_ingestion (backend/app/worker/tasks.py)
         │       1. parse_resume_pdf() (pdfplumber + pypdf fallback, deterministic gate, PII split)
         │       2. chunk_resume()
         │       3. get_worker_embedder() warms MiniLM ONNX (NOT used for scoring in next step!)
         │       4. extract_candidate_features(pdf_result, job_reqs, taxonomy=taxonomy)
         │          [dense_similarity_score is NOT passed → marked is_missing=True, value=0.5]
         │       5. WeightedBaselineScorer(weights=job.weights_json).score(features)
         │          [MonotonicXGBoostScorer / backend/app/data/scoring_xgb.json is NOT loaded here]
         │       6. assign_candidate_tier(...)
         │       7. Zero-wait deterministic templates (llm/templates.py) → Explanation, Questions, Emails
         │       8. Persists Evaluation, 3 EmailRecord drafts, EvidenceChunkModel rows, Resume status
         │
         └──► POST /api/v1/evaluations/{id}/generate-llm
                 calls worker.tasks.generate_on_demand_llm_text()
                 [bypasses AgentOrchestrator, bypasses run_critique_and_refine(),
                  does NOT check evidence_hash cache, does NOT pass blind_mode,
                  unconditionally sets explanation_type="llm" and llm_generated=True
                  even when FallbackLLMProvider returns template output]
```

### 2.2 Fixed-Role Agents & LLM Support Modules (`backend/app/llm/`)
| Role / Module | File Path | Behavior in Code |
| :--- | :--- | :--- |
| Retrieval Engine | `backend/app/core/retrieval.py` | Candidate-isolated in-memory `bm25s` + L2-normalized ONNX dot-product dense search fused with RRF (`k=60`). |
| Scoring Engine | `backend/app/core/scoring.py` | `WeightedBaselineScorer` (live in worker) and `MonotonicXGBoostScorer` (offline trained model in `backend/app/data/scoring_xgb.json`, not loaded by worker). |
| Reasons Generator | `backend/app/core/reasons.py` | Deterministic plain-language `strength`/`gap`/`neutral` attribution statements. |
| Tier Engine | `backend/app/core/tiers.py` | Maps score + overrides + abstain guards to `Strong Fit`, `Interview`, `Hold`, `Reject`, `Abstain`. |
| Explainer Agent | `backend/app/llm/agents/explainer.py` | Generates 3–4 grounded sentences with `[c_XX]` citations; falls back to `templates.py`. |
| Interview Question Agent | `backend/app/llm/agents/interviewer.py` | Generates 3–5 seniority-calibrated questions probing matched/missing skills with citations; falls back to `templates.py`. |
| Email Draft Agent | `backend/app/llm/agents/emailer.py` | Generates `interview_invite`, `hold`, and score-free `rejection` drafts; falls back to `templates.py`. |
| Critique (Self-RAG) | `backend/app/llm/critique.py` | Checks citations, numbers/entities, and MiniLM cosine similarity; verdicts `PASS` / `REWRITE` (≤2 attempts) / `BLOCK` (falls back to deterministic template). |
| Copilot Q&A | `backend/app/llm/copilot.py` | On-demand grounded Q&A over one candidate's chunks; returns `"Information not found in this resume"` when evidence is absent; deterministic fallback on provider failure. |
| Orchestrator | `backend/app/llm/orchestrator.py` | Async state machine (`AgentState`) with `asyncio.Semaphore`, idempotency, token/latency tracking, per-candidate failure isolation, and abstract `AgentExecutionRepository`. Only `InMemoryAgentRepository` is implemented. |
| Guardrails | `backend/app/llm/guardrails.py` | XML `<evidence_chunk>` delimiters, regex neutralization of injection patterns, blind-mode PII redaction. |
| Evidence Packet | `backend/app/llm/evidence.py` | Compiles top-K chunks (`c_01`…) with offsets and structured features into `EvidencePacket`. |
| Schema Repair | `backend/app/llm/repair.py` | Strips markdown fences, cleans punctuation, runs up to 2-turn JSON repair. |
| LLM Provider Chain | `backend/app/llm/provider.py` | `GroqProvider` (dynamic model probing, RPM/TPM token bucket, SQLite cache) → `OllamaProvider` → `NoLLMProvider` deterministic fallback via `FallbackLLMProvider`. |
| Deterministic Templates | `backend/app/llm/templates.py` | Zero-LLM baseline templates derived from `EvidencePacket`; dynamically injects `candidate_name` and `job_title`. |
| MCP Server | `backend/app/mcp/server.py` | Official `mcp` Python SDK `MCPServer("recruit-lens-mcp")`: `list_jobs`, `search_candidates`, `get_candidate_report`, `draft_email`, and gated `make_decision` requiring a single-use `McpConfirmationToken`. |

### 2.3 Database Entities (`backend/app/db/models.py`)
14 SQLAlchemy ORM models (per-user scoped; legacy `Tenant` model was removed in migration `eab4a0bfbd5a`):
`User`, `RefreshTokenRecord`, `Job`, `Resume`, `Evaluation`, `DecisionRecord`, `InterviewFeedbackRecord`, `EmailRecord`, `EvidenceChunkModel`, `AuditLog`, `BackgroundTask`, `McpConfirmationToken`, `EvalRunRecord`, `ModelVersionRecord`.

---

## 3. Build State

Status legend: **Done** = implemented, tested, and wired end-to-end; **Partial** = implemented/tested in backend or UI, but missing wiring, persistence, or SPEC parity; **Stub** = placeholder/mock/hardcoded only; **Not started** = absent from current codebase.

### 3.1 Backend & ML Pipeline
| Component | Status | File Paths | Notes |
| :--- | :--- | :--- | :--- |
| Config & dynamic paths | **Done** | `backend/app/config.py`, `.env.example` | `pydantic-settings`; note hardcoded dev default for `JWT_SECRET_KEY` (see §7). |
| App, headers, probes, 4xx handlers | **Done** | `backend/app/main.py`, `backend/app/middleware.py`, `backend/app/logging.py` | `/health`, `/healthz`, `/ready`, `/metrics`, `/api/v1/ping`, `/api/v1/echo`; `X-Request-ID` & PII log redaction. CSP blocks Google Fonts in browser. |
| Auth & JWT rotation | **Partial** | `backend/app/auth/`, `backend/app/api/v1/auth.py` | Argon2id, access/refresh rotation, reuse detection, login throttling work. User settings (`_USER_SETTINGS`) are **in-memory only** (not persisted to DB, not shared across workers). |
| Database schema & migrations | **Done** | `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/db/base.py`, `backend/alembic/versions/` | 2 Alembic revisions (`eab4a0bfbd5a`, `f1c7d2e8b4a0`). `init_db()` also calls `create_all`. |
| Storage abstraction | **Done** | `backend/app/core/storage.py` | `LocalStorageBackend` (HMAC signed URLs, path-traversal guard) and `SupabaseStorageBackend` (REST). Live Supabase storage is **UNVERIFIED**. |
| PDF layout parser & gate | **Done** | `backend/app/core/pdf_parser.py`, `backend/app/core/models.py` | Multi-column `pdfplumber` + `pypdf` fallback, magic-byte check, deterministic resume gate, PII split. No OCR (non-goal). |
| Experience & title extractor | **Partial** | `backend/app/core/experience_extractor.py` | Overhauled multiple times (`v0.3.1`, `v0.5.4`, `v0.6.0`, `v1.0.2`). Still has duplicates on DEV Set 2 v2 (6/104) and unlabelled Holdout v3 (see §6 & §7). |
| Education extractor | **Done** | `backend/app/core/education_extractor.py` | Rule-based degree rank (0–4) including B.Tech/M.Tech/MCA/Dipl.-Ing. |
| SSRF-safe JD scraper | **Done** | `backend/app/core/jd_scraper.py` | Scheme check, DNS pre-resolve private-IP block, 10 s timeout, 2 MB limit. |
| Resume & JD chunkers | **Done** | `backend/app/core/resume_chunker.py`, `backend/app/core/jd_chunker.py` | `ftfy` + mojibake cleaning, section-aware sliding windows (150–200 words). |
| ONNX quantized embedder | **Done** | `backend/app/core/embeddings.py` | MiniLM-L6 & BGE-small INT8 ONNX (`MALLOC_ARENA_MAX=2` benchmarked); MiniLM selected. |
| Hybrid retrieval engine | **Done** | `backend/app/core/retrieval.py` | `bm25s` + dense dot product + RRF (`k=60`), isolated per candidate. Not invoked inside `worker/tasks.py` to populate `dense_similarity_score`. |
| Skill taxonomy & extractor | **Done** | `backend/app/core/taxonomy.py`, `backend/app/core/skill_extractor.py`, `backend/app/data/skills_taxonomy.json` | 8,822 canonical skills (O*NET 29.0 + curated non-tech), batched regex, aliases, inference, ambiguity stoplist. |
| JD requirement extractor | **Done** | `backend/app/core/jd_requirements.py` | Deterministic must-have/nice-to-have, min years, degree rank. Wired to `POST /api/v1/jobs/extract-requirements`. |
| Feature vector extractor | **Partial** | `backend/app/core/features.py` | 12 bounded features, keyword-stuffing guard, custom `skill_weights`. Seniority ordinal scale differs from `experience_extractor.py`; `skill_recency` uses substring check (see §7). |
| Scoring engine | **Partial** | `backend/app/core/scoring.py`, `backend/app/data/scoring_xgb.json` | Both scorers exist and are tested. Live worker uses `WeightedBaselineScorer` only and never loads `scoring_xgb.json` or passes `dense_similarity_score`. |
| Plain-language reasons | **Done** | `backend/app/core/reasons.py` | Deterministic `strength`/`gap`/`neutral` attribution statements. |
| Tier assignment engine | **Partial** | `backend/app/core/tiers.py` | Works, with knockout and abstain rules. Docstring & `docs/SPEC.md` conflict with `v1.0.3` rule allowing 1 missing must-have; tier naming (`Strong Fit`/`Interview`) conflicts with `evaluations.py` (`FastTrack`/`Review`). |
| What-if simulator | **Partial** | `backend/app/core/simulator.py`, `backend/app/api/v1/evaluations.py` | Backend module & `POST /api/v1/evaluations/{id}/what-if` exist, though route uses a simple 4-pillar formula + `"FastTrack"`/`"Review"` tier names instead of `simulator.py`. Frontend uses hardcoded client math instead of the API. |
| LLM provider, schemas, repair, guardrails, evidence, templates | **Done** | `backend/app/llm/provider.py`, `schemas.py`, `repair.py`, `guardrails.py`, `evidence.py`, `templates.py` | Complete with SQLite cache, RPM/TPM limiter, fallback chain. `config.py` defaults to `qwen/qwen3.8-27b` while `.env.example` lists `llama-3.1-8b-instant`. |
| Specialized LLM agents | **Done** | `backend/app/llm/agents/explainer.py`, `interviewer.py`, `emailer.py` | Implemented & benchmarked offline. Live worker calls `explainer` and `interviewer` on demand, not `emailer`. |
| Self-RAG critique engine | **Partial** | `backend/app/llm/critique.py` | Calibrated and used by `AgentOrchestrator` and evaluation scripts, but **not called** by `worker/tasks.py:generate_on_demand_llm_text`. |
| Multi-agent orchestrator | **Partial** | `backend/app/llm/orchestrator.py` | Full `AgentState` machine + `InMemoryAgentRepository`; **no DB-backed repository**, and **not invoked** by live API/worker. |
| Background worker | **Partial** | `backend/app/worker/tasks.py` | Resumable, cancellation-aware batch ingestion + on-demand LLM. Misses XGBoost model, `dense_similarity_score`, critique loop, `blind_mode`, evidence-hash cache check, and fallback-aware `explanation_type`. |
| Copilot Q&A | **Done (API)** | `backend/app/llm/copilot.py`, `backend/app/api/v1/copilot.py` | Backend implemented & tested. **Not wired in active frontend UI.** |
| MCP server | **Done (Backend)** | `backend/app/mcp/server.py`, `POST /api/v1/evaluations/{id}/mcp-token` | Official `mcp` SDK server with single-use confirmation token. **No UI button** to generate MCP tokens. |
| Drift monitoring & retrain | **Done (Backend/Script)** | `backend/app/core/monitoring.py`, `scripts/retrain_model.py` | PSI, KS 2-sample, `EvalRunRecord` DB helpers. No scheduled job or UI dashboard wired. |
| REST API v1 | **Partial** | `backend/app/api/v1/` (`auth`, `jobs`, `resumes`, `tasks`, `evaluations`, `copilot`, `audit_logs`, `schemas`) | ~36 routes across routers + main probes. **Email sending is simulated only** (no SMTP/provider dispatch even when `EMAIL_DRY_RUN=false`). |
| Seed script | **Partial** | `scripts/seed_demo_workspace.py` | Single HR account cleanup & idempotent job seeding. Uses **0–100 scores** (`93.4`) and `"FastTrack"`/`"Review"` tier strings instead of `0.0–1.0` and `"Strong Fit"`/`"Interview"`. Contains fallback default password & hardcoded `api_key`. |

### 3.2 Frontend Portal (`frontend/src/`)
After cleanup commit `db649bc` (`v1.0.5`), 13 unused screens/modals and `Navbar.tsx` were deleted (`AnalyticsScreen`, `CandidateDetailScreen`, `CompareScreen`, `ReportsScreen`, `SettingsAndExportScreen`, `CopilotModal`, `DecisionModal`, `EmailModal`, `InterviewQuestionsModal`, `JobCreateConfirmModal`, `JobCreateModal`, `ScorecardModal`, `UploadBatchModal`, `Navbar`).

| SPEC Screen / Feature | Status | File Path(s) | Notes |
| :--- | :--- | :--- | :--- |
| Public Home & How It Works | **Done** | `HomeScreen.tsx`, `HowItWorksScreen.tsx` | Added in v2 redesign; outside sidebar. |
| 1. Login / logout | **Done** | `LoginScreen.tsx`, `AuthContext.tsx` | Unified Recruiter login UI; demo banner gated by `DEMO_MODE`. |
| 2. Dashboard / Requisitions | **Done** | `RequisitionsScreen.tsx`, `DashboardScreen.tsx` | Dynamic `applicants_count`, Close Requisition button, case-insensitive `closed` filter. |
| 3–4. Create job + confirm reqs | **Done** | `CreateRequisitionScreen.tsx` | Calls `POST /api/v1/jobs/extract-requirements`, auto-balance weights, creates job via API. |
| 5–6. Bulk upload + progress | **Done** | `AddCandidatesScreen.tsx`, `RankedTableScreen.tsx` | Real multipart PDF upload; 3-second polling in `App.tsx`. |
| 7. Ranked table | **Done** | `RankedTableScreen.tsx` | Descending score sort, blind mode masking, rejection reason badge, employer omitted. |
| 8. Candidate detail / dossier | **Partial** | `CandidateDossierScreen.tsx` | Real verbatim evidence, `[c_XX]` citations, Prev/Next nav, rate-limit empty callout, rejection rationale. **What-If simulator is hardcoded client math** (`+5` Cassandra, `+2` yr exp), not wired to backend API. |
| 9. Interview questions edit/remove | **Partial** | `CandidateDossierScreen.tsx` | Displays generated questions & empty state; edit/remove persistence **not wired**. |
| 10. Copilot Q&A UI | **Not started** (removed) | — | Standalone `CopilotModal.tsx` was deleted in `db649bc`; `api.ts` has no copilot client method. |
| 11. Compare 2–3 candidates | **Not started** (removed) | — | `CompareScreen.tsx` was deleted in `db649bc`; no route in `router.ts`. |
| 12. Decision with note | **Partial** | `PipelineBoardScreen.tsx`, `CandidateDossierScreen.tsx` | Stage transitions work; standalone `DecisionModal.tsx` was deleted in `db649bc`. |
| 13. Email draft, edit, approve, send | **Stub** | `EmailCenterScreen.tsx` | Two-step approval + score-free rejection regex work locally, but component uses `INITIAL_EMAILS` from `mockData.ts` and **never calls** `api.getEmails` / `approveEmailDraft` / `sendEmailDraft`. |
| 14. Post-interview scorecard | **Not started** (removed) | — | `ScorecardModal.tsx` deleted in `db649bc`; `api.ts` has `submitInterviewFeedback` but no screen calls it. |
| 15. Pipeline board | **Done** | `PipelineBoardScreen.tsx` | Kanban board with stage transitions & low-score Offer warning rationale. |
| 16. Reports (funnel, agreement, metrics) | **Not started** (removed) | — | `ReportsScreen.tsx` & `AnalyticsScreen.tsx` deleted in `db649bc`; `api.ts` has `getAnalytics` but no screen calls it. |
| 17. Export (CSV/PDF), settings, blind mode | **Partial** | `SettingsScreen.tsx`, `AuditLogScreen.tsx` | Blind mode & dark mode work (in-memory backend setting). **Webhook URL input is a stub** (no backend endpoint/column; webhooks not in SPEC). `api.ts` has CSV/PDF export URL helpers, but no active UI buttons verified. `AuditLogScreen.tsx` filters by `job_id` but still imports `INITIAL_AUDIT_LOGS` when `isDemo`. |
| Error screens | **Done** | `ErrorScreens.tsx` | 404 & session-expired routes wired in `App.tsx` / `router.ts`. |

### 3.3 Infrastructure, CI, and Scripts
- **Docker:** `Dockerfile` (3-stage Node 20 + uv Python 3.11 + slim non-root UID 10001 runtime), `docker-compose.yml` (`app` + `postgres:16-alpine`), `docker-entrypoint.sh`. **Done (local)**.
- **CI/CD:** `.github/workflows/ci.yml` with 4 jobs: `backend` (ruff check/format, mypy, pytest ≥80% cov, `verify_eval_provenance.py`), `frontend` (eslint, `tsc -b && vite build`, vitest), `e2e` (Docker Compose + Playwright), `gitleaks`. **Done**.
- **Pre-commit & scripts:** `.pre-commit-config.yaml`, `scripts/run_checks.sh`, `scripts/setup_dev.sh`, `scripts/make_report.py`, `scripts/verify_eval_provenance.py`, `scripts/generate_final_report.py`, plus dataset/eval/training scripts in `scripts/`. **Done**.
- **Screenshots:** 6 dark-theme PNGs in `docs/screenshots/` (`01_login_screen.png` – `06_settings_screen.png`). **Done**.

---

## 4. Timeline of Major Work and Commits

All commits span **2026-10-27 to 2026-11-02** (103 commits on `main`, 23 annotated/lightweight tags).

| Date | Tag | Key Commits | Summary |
| :--- | :--- | :--- | :--- |
| 2026-10-27 | — | `61c5566`, `ca016f1`–`a20c9b0` | Initial commit, `.agents/AGENTS.md`, frozen `docs/SPEC.md`, living `docs/PROJECT_EXPLAINED.md`. |
| 2026-10-27 | `v0.1.0` | `ef00b96`, `f5e4d47`, `03029e9`, `89920a9`, `dfa12dd`, `71bd927` | FastAPI backend scaffold (`uv`), Vite React TS scaffold, pre-commit & GitHub Actions CI, local gitleaks hook. |
| 2026-10-27 | `v0.2.0` | `5361a45`, `78b76a5`, `bad000a`, `8ab816d` | Batch 1: locked 34 eval pairs & stratified 300-resume/2,000-JD corpus, PDF parser, experience/education extractors, SSRF-safe JD scraper, chunkers, ONNX embedder, isolated hybrid retrieval. |
| 2026-10-28 | — | `146c1dd`–`46451e7` | Batch 1 review addendum: truth test, parser audit, embedder benchmarks. |
| 2026-10-28 | `v0.3.0` | `41f89a9`–`55e17a2` | Batch 2: O*NET taxonomy, JD req extractor, skill extractor, 12-feature vector, 1,080 weak-supervision pairs, monotonic XGBoost + weighted baseline (`6a02b5f`/`ef67d8f`), reasons, tiers/simulator, 6 metamorphic tests, eval script, CI ruff alignment. *(Tag `v0.3.0` was force-moved during setup; rule `aa9649a` later prohibited moving/deleting pushed tags.)* |
| 2026-10-28 | `v0.3.1` | `9081358`, `20d6947`, `6fde86a` | Parser `ftfy` fix, BGE CLS pooling + retrieval control experiment, taxonomy expanded to 8,822 skills. |
| 2026-10-28 | `v0.4.0` | `c1a77db`, `46a112d` | Batch 3: grounded LLM agents, Self-RAG critique, guardrails, orchestrator, templates, adversarial benchmark, experience extractor overhaul. |
| 2026-10-28 | `v0.5.0`–`v0.5.3` | `75e0971`, `dbd8810`, `40b4a5b`, `3f2e0b1`, `3e9080b`, `d51de66`, `160de1b`, `7c3f2b7`, `6d7c0b2` | Batch 4: relational DB, auth, background worker, REST API, seed script, per-user isolation migration (`eab4a0bfbd5a`), storage abstraction, state machine, integrity audit round 2. |
| 2026-10-29 | `v0.5.4` | `6b900d2`, `e7542a8`, `5186f72` | Batch 4 close-out: audit integrity rules (Rules 12–14), fresh holdouts, router coverage, DB fixture teardown, injection regex refinement. |
| 2026-10-29 | `v0.6.0` | `84c6770`, `975ad12` | Phase 0 close-out: `.coveragerc` greenlet/thread tracing, DEV Set 2 alignment, isolated embedder RSS, 200-resume benchmark compliance, live injection suite. |
| 2026-10-29 | `v0.7.0` | `e289a1a` | Phase 1: 17-screen React + Tailwind recruiter portal, Vitest, Playwright E2E, initial screenshots. |
| 2026-10-29 | `v0.8.0` | `2f10ae4` | Phase 2: MCP server, copilot backend, blind-mode redaction, PSI/KS monitoring, retrain script, `docs/SECURITY.md`, resilience tests. |
| 2026-10-29 | `v1.0.0` | `2832f75`, `f92a3c3`, `583a806`, `1aab793` | Phase 3: 3-stage `Dockerfile`, `docker-compose.yml`, `DEPLOY_STEPS.md`, `FINAL_REPORT.md`, `alembic` revision `f1c7d2e8b4a0`, live job creation/upload wiring. |
| 2026-10-30 | `v1.0.1` | `ca57f25`, `2e47e87`, `9670942` | Final verification audit, `docs/ci_runs.json`, demo credential decoupling attempt, Phase 2 tests (`test_phase2_extras.py`), CI E2E job. |
| 2026-10-30 | `v1.0.2` | `47d1d4d`–`6ad6066`, `72f220e`, `6afc10f`, `4909366`–`6804e22` | Frontend v2 redesign (contextual sidebar, public home, brand typography, live polling), experience extractor dash-loss/interval-merge fix, strict tier guardrails, taxonomy ambiguity stoplist, DEV Set 2 v2 eval & Holdout v3, Playwright CI fixes. |
| 2026-10-30 | — | `169c5a8`, `0fd6757`, `05c37af`, `2436da7`, `46ac793`, `2a6146d`, `84c7f78` | Dynamic JD requirement extraction endpoint, persistent Docker volumes, removed hardcoded demo fallbacks in transformers/ranked table, verbatim dossier evidence mapping, robust scorer weights. |
| 2026-11-01 | `v1.0.3` | `cd308ff` | Standardized sole deployment account on `hr@recruitlens.local`, removed legacy accounts/seeder, wired custom `skill_weights` into `features.py`, relaxed Strong Fit override to allow 1 missing must-have (≥75% coverage), blind-mode filename redaction, CI smoke test (`test_ci_smoke_ingestion.py`). |
| 2026-11-01 | `v1.0.4` | `39d8445` | Acceptance fixes: dynamic candidate/job names in fallback email templates, empty/rate-limit dossier callouts, descending score order + Prev/Next buttons, `applicants_count` on `JobResponse`, Close Requisition lifecycle, `<20%` must-have knockout rule + `rejection_reason`, `job_id` filter on audit logs. |
| 2026-11-01 | `v1.0.5` | `db649bc` | Cleanup: deleted 14 unused frontend files (`Navbar.tsx` + 13 unreferenced screens/modals) and duplicate root `coverage.json`. |
| 2026-11-01 | `v1.0.6` | `eeb41e6` | Regenerated 6 screenshots via Playwright against live container, deleted 4 duplicate screenshots, aligned `README.md`. |
| 2026-11-01 | `v1.0.7` | `2f40e1b` | Dark-theme screenshot capture (`colorScheme: "dark"` in `playwright.config.ts` & theme init in `recruiter-journey.spec.ts`). |
| 2026-11-01 | `v1.0.8` | `cbdd880` | Executive `README.md` overhaul with badges and dual-boundary architecture. |
| 2026-11-02 | `v1.0.9` | `68c0aea` | Removed `Key Highlights & Verified Metrics` table from `README.md` and cleaned anchor links. |

---

## 5. Decisions Made, Alternatives Rejected, and Why

| Decision | Alternatives Rejected | Rationale | Source |
| :--- | :--- | :--- | :--- |
| FastAPI + async SQLAlchemy 2.0 + `uv` | Django, Flask, Poetry/pip | Lightweight async I/O, OpenAPI generation, deterministic `uv.lock` builds. | `docs/PROJECT_EXPLAINED.md` §2 |
| Vite + React + strict TypeScript + Tailwind | Streamlit, Next.js, vanilla CSS | Complex interactive tables/boards/accessibility without SSR overhead. | `docs/PROJECT_EXPLAINED.md` §2 |
| Quantized ONNX (`all-MiniLM-L6-v2` INT8) | PyTorch + `sentence-transformers`, BGE-small, cloud embedding APIs | PyTorch uses 750–980 MB RSS (over 400 MB cap). MiniLM beat BGE-small on both corpus-wide Hit@5 (41.94% vs 38.71% hybrid) and MRR (0.3013 vs 0.2283) with lower RSS (122.78 vs 140.50 MB loaded). | `docs/eval_corpus_retrieval_report.json`, `docs/eval_embedder_footprint_report.json` |
| In-memory `bm25s` + candidate-isolated RRF; BM25 primary keyword engine | ChromaDB per candidate, Elasticsearch, claiming dense wins | Zero lock churn, zero cross-candidate leakage, BM25 highest point estimate (45.2% Hit@5, 0.3017 MRR corpus-wide) with overlapping Wilson CIs at N=31. | `docs/eval_corpus_retrieval_report.json` |
| Expand taxonomy to 8,822 skills (7,087 O*NET + 1,735 curated domain) | 2,500-skill pruned cut, zero-shot LLM extraction, bare substring matching | Pruning dropped non-tech tools and hurt non-tech resumes (e.g. `TEACHER` 33.3% ≥3 skills). Full expansion lifted lowest category to 84.6% (`APPAREL`). | `docs/taxonomy_coverage_report.json`, `docs/PROJECT_EXPLAINED.md` §4 |
| Deterministic monotonic XGBoost (offline) + weighted linear baseline (live fallback) | LLM scoring, unconstrained NN | Monotonic constraints guarantee adding a required skill never lowers score; XGBoost gained +0.0897 Spearman ρ and +0.0725 NDCG@10 vs `must_have_coverage` alone. *(Gap: live worker still uses `WeightedBaselineScorer`.)* | `backend/app/core/scoring.py`, `docs/eval_scoring_validity_report.json` |
| Per-user schema (`user_id` scoping) | Multi-company `Tenant` table | Removed unnecessary org layer while preserving anti-IDOR isolation (cross-user returns 404). | `backend/alembic/versions/eab4a0bfbd5a_per_user_schema.py` |
| Suppress employer names in tables & features; blind mode | Displaying company names, UI-only blind masking | Reduces brand/prestige bias; API-level redaction prevents filename identity leakage in network payloads. | `docs/design-decisions.md`, `backend/app/api/v1/evaluations.py` |
| Zero-wait deterministic templates + on-demand LLM + fallback chain | Blocking batch uploads on remote LLM calls | Free-tier Groq limits (30 RPM / 7,000 TPM) make bulk synchronous LLM calls impractical; templates ensure instant UI availability. | `backend/app/worker/tasks.py`, `backend/app/llm/provider.py` |
| Official Python SDK MCP server with single-use confirmation token | Autonomous agent stage transitions | Prevents unreviewed agentic rejections/advancements. | `backend/app/mcp/server.py`, `docs/SECURITY.md` |
| Single `hr@recruitlens.local` deployment account; unified Recruiter UI role | Multiple demo accounts (`admin@`, `workflow_lead@`), multi-role selector | Matches simplified single-recruiter deployment requirement (`v1.0.3`). | `scripts/seed_demo_workspace.py`, `docs/PROJECT_EXPLAINED.md` §4 |
| Remove unused prototype screens/modals (`v1.0.5`) | Leaving dead `@deprecated` stubs | Reduced CSS bundle and eliminated dead code (note: removed several SPEC screens — see §3.2). | `git show db649bc` |
| Immutable git tags & provenance metadata | Force-moving pushed tags, hand-typed metrics | Enforced by `.agents/AGENTS.md` Rules 12–14 and `scripts/verify_eval_provenance.py`. | `.agents/AGENTS.md` |

---

## 6. Evaluation Results and How to Reproduce

All metrics below are read verbatim from saved files in `docs/`. **Do not copy older superseded numbers** from early sections of `docs/PROJECT_EXPLAINED.md` (which contained retracted figures such as `100% Hit@5`, `0.8456 MRR`, `164.2 MB`, `2.20 s`, `363.3 MB`, `87.5% pass rate`, and `96.48%` self-graded parser accuracy — see `scripts/make_report.py` retractions).

### 6.1 Test Suite & Coverage (Latest Verified Run: 2026-11-01)
| Metric | Value | Source (`file:key`) |
| :--- | :--- | :--- |
| Backend pytest tests | 165 total, 163 passed (2 skipped), 0 failures, 0 errors, 315.84 s | `docs/pytest_results.xml` (`testsuite` attrs) |
| Backend statement coverage | **87.72%** (4,384 / 4,998 statements) | `docs/coverage.json:totals.percent_covered` |
| Router module coverage (older run at `84c6770`) | `__init__` 100%, `audit_logs` 100%, `auth` 94.03%, `evaluations` 98.45%, `jobs` 100%, `resumes` 97.62%, `schemas` 100%, `tasks` 98.15% | `docs/eval_router_modules_coverage.json` |
| Frontend Vitest | **23/23 passed** (logged in `docs/PROJECT_EXPLAINED.md` for `v1.0.4`/`v1.0.5`; **not saved to a JSON/XML artifact** — UNVERIFIED from disk report) | `frontend/src/*.test.tsx` |
| Latest CI run on `68c0aea` (`v1.0.9`) | `41337058680` — all 4 jobs reported green prior to tagging (no saved JSON artifact past `v1.0.1` in `docs/ci_runs.json`) | `UNVERIFIED` in `docs/ci_runs.json` |

### 6.2 Retrieval (`docs/eval_corpus_retrieval_report.json`, N=31 gold pairs, 300 resumes, 2,275 chunks)
*3 of the original 34 gold pairs were dropped because fuzzy containment ratio was `< 0.85` after chunk cleaning.*
- **Pool stats (within-resume):** min 4, median 8, max 16, mean 8.42 chunks; random baseline Hit@5 = **65.13%**, Hit@10 = **95.92%**, MRR = **0.3460**.

| Setting | Method | Hit@1 | Hit@3 | Hit@5 (95% Wilson CI) | Hit@10 | MRR |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Within-resume | BM25 | 38.71% | 80.65% | 93.55% [79.28, 98.21] | 100.0% | 0.5874 |
| Within-resume | Dense MiniLM | 41.94% | 77.42% | 90.32% [75.10, 96.65] | 100.0% | 0.6162 |
| Within-resume | Hybrid MiniLM | 45.16% | 77.42% | 96.77% [83.81, 99.43] | 100.0% | 0.6282 |
| Within-resume | Dense BGE | 22.58% | 70.97% | 83.87% [67.37, 92.91] | 100.0% | 0.4887 |
| Within-resume | Hybrid BGE | 29.03% | 74.19% | 90.32% [75.10, 96.65] | 100.0% | 0.5317 |
| **Corpus-wide (2,275)** | **BM25** | 16.13% | 38.71% | **45.16%** [29.16, 62.23] | 54.84% | **0.3017** |
| Corpus-wide (2,275) | Dense MiniLM | 19.35% | 41.94% | 41.94% [26.42, 59.23] | 51.61% | 0.3136 |
| Corpus-wide (2,275) | Hybrid MiniLM | 19.35% | 32.26% | 41.94% [26.42, 59.23] | 61.29% | 0.3013 |
| Corpus-wide (2,275) | Dense BGE | 3.23% | 22.58% | 25.81% [13.70, 43.25] | 35.48% | 0.1355 |
| Corpus-wide (2,275) | Hybrid BGE | 12.90% | 22.58% | 38.71% [23.73, 56.18] | 51.61% | 0.2283 |

*Why the drop from legacy 64.7% Hit@5?* Per `docs/eval_corpus_retrieval_report.json:decision.drop_from_old_project_explanation`, the legacy baseline measured isolated single-candidate pools (~8 chunks), whereas corpus-wide pools pit chunks against 2,274 cross-domain distractors. (Note: `PROJECT_EXPLAINED.md` also notes sliding-window chunk size 150 vs legacy monolithic chunks up to 1,062 words.)

### 6.3 Parser & Gate Benchmarks
| Dataset / Test | Key Metrics | Source (`file:key`) |
| :--- | :--- | :--- |
| 100 real resumes gate | 0 parse failures, **100.0%** gate recall | `docs/eval_parser_100_report.json:metrics` |
| 20 new non-resumes gate | 20/20 rejected, **100.0%** precision, 0 false positives | `docs/eval_gate_precision_20_new.json:metrics` |
| Dev Set 1 (`parser_holdout_30.csv`, 153 rows, 121 real) | 136 extracted, 19/30 exact count match (63.33%), 5/136 objective defective titles (3 placeholder, 1 one-word, 1 credential); pre-fix baseline: 32 fragments (20.92%), 81.82% clean, 93.39% recoverable | `docs/eval_parser_dev30_measurement.json`, `docs/eval_parser_100_report.json` |
| Dev Set 2 (`parser_holdout_30_fresh.csv`, 171 rows, 135 real) | 130 extracted, 25/30 exact match (83.33%), 0 duplicates, 0 fragments, 5 wrong/missing (3.7%), 96.3% recoverable | `docs/eval_parser_dev30_fresh_measurement.json:metrics` |
| Dev Set 2 per-entry alignment | 126/135 matched (93.33%), 9 missed (6.67%), 2 spurious (1.54%), 4 wrong titles (2.96%), 17 duplicates dropped | `docs/eval_parser_dev2_alignment_report.json:metrics` |
| Dev Set 2 v2 (`parser_holdout_30_fresh_v2.csv`, 103 rows, 30 resumes) | 104 extracted, 104 clean/recoverable (100.0%), 0 fragments, **6 duplicates (5.77%)**, 0 wrong/missing, 0 dates lost, 0 dates wrong | `docs/eval_parser_dev2_fresh_report.json:dev2_evaluation` |
| Holdout v3 (`parser_holdout_30_fresh_v3.csv`, 123 data rows, 30 resumes) | **Unlabelled / untouched** (`sha256: b11e165d...`, seed `2027`, parser commit `84c6770`) | `data/parser_holdout_30_fresh_v3.meta.txt` |
| Chunker cleanliness (300 resumes) | Before: 994 mojibake, 147 placeholder chunks / 2,318. After: **0 / 0** across 2,275 chunks | `docs/eval_chunker_cleanliness.json` |

### 6.4 Taxonomy, Scoring, Tiers & Drift
- **Taxonomy (`docs/taxonomy_coverage_report.json`):** 8,746 raw O*NET skills → 7,087 retained (81.0%), 1,659 dropped (19.0%), +1,735 curated domain skills = **8,822** total. Across 24 resume categories, lowest `pct_ge_3` is **84.6%** (`APPAREL`) — *note: `PROJECT_EXPLAINED.md` falsely says ≥91.7% in one entry*.
- **Scoring validity (`docs/eval_scoring_validity_report.json`, 1,080 weak-supervision pairs, 5-fold GroupKFold):**
  - `must_have_coverage` alone: Spearman ρ = **0.3567**, Pearson r = **0.4415**, NDCG@10 = **0.8682**.
  - 12-feature Monotonic XGBoost: NDCG@10 = **0.9406** (+**0.0725** gain), Spearman ρ gain = +**0.0897** (total ρ ≈ 0.4463).
  - Weakest role families (Spearman ρ): Legal & Compliance **0.1559**, Technology & Engineering **0.1857**, Trades & Industrial **0.2184**; strongest: Education & Instruction **0.8663**, Finance & Accounting **0.6851**.
  - *Caveat:* labels are automated weak-supervision proxies, **not** human hiring outcomes.
- **Held-out tier precision (`docs/eval_tier_classification_report.json`):** Strong Fit precision = **60.0%** (9/15 TP, Wilson 95% CI **[35.75%, 80.18%]**), recall = **25.71%**.
- **Vocabulary-mismatch test (`docs/eval_scoring_validity_report.json:section_f1_vocabulary_mismatch`):** Dense sim Candidate A (synonyms) **0.7484** > Candidate B (conceptual) **0.5997** > Candidate C (mismatch) **0.2327**; ranking correct.
- **Retrain & drift (`docs/eval_model_retrain_report.json`):** Model `1.1.0`, ρ = **0.4582**, NDCG@10 = **0.9485**, PSI = **0.0247** (`stable`), KS = **0.07** (`p = 0.4549`, no drift).

### 6.5 Performance, Memory, Critic, Injection & LLM Agents
- **Embedder subprocess footprint (`docs/eval_embedder_footprint_report.json`, `MALLOC_ARENA_MAX=2`):** MiniLM loaded **122.78 MB** RSS (inference 133.20 MB, **3.30 ms/chunk**); BGE-small loaded **140.50 MB** (inference 158.45 MB, **6.12 ms/chunk**).
- **200-resume pipeline benchmark (`docs/eval_benchmark_200.json`, 1,528 chunks):**
  - Run 1 (cold parse cache): **216.27 s**, peak tree RSS **286.0 MB** (`parse` 79.49 s, `chunk` 1.76 s, `embed` 80.77 s, `score` 54.06 s).
  - Run 2 (warm, reported median): **137.18 s**, peak RSS **288.3 MB** (`parse` 0.22 s, `embed` 81.84 s, `score` 53.54 s).
  - Run 3 (warm): **135.21 s**, peak RSS **288.7 MB**. All pass ≤300 s and ≤400 MB RSS bars.
- **Self-RAG critic calibration (`docs/eval_critic_calibration.json`, N=60 supported / 60 unsupported, MiniLM):** Chosen `τ = 0.40` → FAR **0.0%** (0/60; Rule-of-Three 95% upper bound **5.0%**, Wilson 95% CI **[0.0%, 6.02%]**), FRR **15.0%** (9/60).
- **Live prompt injection (`docs/eval_injection_live.json`, Groq LLM):** **10/10 (100.0%)** neutralized; sanitizer altered **0/200** real chunks.
- **40-candidate LLM agents (`docs/eval_llm_agents_report.json`, `qwen/qwen3.8-27b`):** First-attempt pass **27.5%** (11/40), final pass **65.0%** (26/40), rewrite rate **37.5%** (15/40), block rate **35.0%** (14/40), avg latency **16,803 ms/candidate**, avg 3.85 sentences / 3.80 citations.
- **Model comparison (`docs/eval_model_comparison_report.json`, 20 calls each):** `qwen/qwen3.8-27b` (11/20 ok, 592.2 ms avg), `openai/gpt-oss-120b` (5/20 ok, 3,483.4 ms avg, 229.4 reasoning tokens), `openai/gpt-oss-20b` (19/20 ok, 3,329.7 ms avg, 298.7 reasoning tokens).

### 6.6 How to Reproduce Evaluations
Run from repo root (note: dataset scripts require local gitignored `data/` files; live LLM scripts require `GROQ_API_KEY`):
```bash
# Core checks, tests, and coverage
./scripts/run_checks.sh
# Or backend XML/JSON artifacts
cd backend && uv run pytest --cov=app --cov-report=json:../docs/coverage.json --junitxml=../docs/pytest_results.xml && cd ..

# Provenance & report verification (note: run with backend venv python for OpenAPI inspection)
python3 scripts/verify_eval_provenance.py
backend/.venv/bin/python scripts/make_report.py

# Individual evaluations (from repo root using backend venv)
backend/.venv/bin/python scripts/evaluate_truth_and_embedders.py
backend/.venv/bin/python scripts/measure_embedder_footprint_clean.py
backend/.venv/bin/python scripts/measure_chunk_cleanliness.py
backend/.venv/bin/python scripts/measure_taxonomy_coverage.py
backend/.venv/bin/python scripts/measure_parser.py
backend/.venv/bin/python scripts/measure_parser_audit.py
backend/.venv/bin/python scripts/measure_parser_dev_fresh.py
backend/.venv/bin/python scripts/align_parser_dev2_ground_truth.py
backend/.venv/bin/python scripts/evaluate_parser_dev2.py
backend/.venv/bin/python scripts/evaluate_scoring_validity.py
backend/.venv/bin/python scripts/generate_tier_classification_report.py
backend/.venv/bin/python scripts/generate_harder_critic_benchmark.py
backend/.venv/bin/python scripts/generate_router_coverage_report.py
backend/.venv/bin/python scripts/retrain_model.py

# Require live GROQ_API_KEY
backend/.venv/bin/python scripts/evaluate_injection_live.py
backend/.venv/bin/python scripts/evaluate_llm_agents.py
backend/.venv/bin/python scripts/compare_llm_models.py
```

---

## 7. Known Bugs, Discrepancies, and Open Flags

### 7.1 "Scoring Agent Commit 9" — **UNVERIFIED / NOT FOUND**
A full search across `git log --all`, branches, tags, `docs/`, `.agents/`, `backend/`, `frontend/`, and `scripts/` found **zero references to "Commit 9" or "Scoring Agent Commit 9"**. If this refers to an external review/checklist item, conversation note, or a different repo, it is **UNVERIFIED** here.

For reference, the actual scoring-related commits in this repository are:
- `6a02b5f` / `ef67d8f` — `feat(scoring): monotonic XGBoost and weighted baseline models with grouped cross-validation`
- `f7b5e08` / `8737c35` — unified eval runner
- `84c7f78` — `fix(ranked-table): resolve real candidate names, exact coverage ratios, and robust scorer weights`
- `cd308ff` (`v1.0.3`) — wired custom `skill_weights` into `features.py` and relaxed Strong Fit override
- `39d8445` (`v1.0.4`) — added `<20%` must-have knockout rule and explicit `rejection_reason`

### 7.2 Title Extraction & Parser Status
- **Duplicate regression on DEV Set 2 v2:** `docs/eval_parser_dev2_fresh_report.json` shows **6 duplicates (5.77%)** out of 104 extracted entries (0 fragments, 0 wrong/missing titles, 0 dates lost/wrong). Previous `eval_parser_dev30_fresh_measurement.json` had 0 duplicates.
- **Dev Set 1 objective title defects:** 5/136 defective titles (3 placeholder `"Company Name City"`, 1 single-word title without marker, 1 credential string).
- **Dev Set 2 alignment gap:** 9/135 missed real entries (6.67%), 2 spurious entries (1.54%), 4 wrong titles (2.96%).
- **Untouched Holdout v3:** `data/parser_holdout_30_fresh_v3.csv` (123 data rows, 30 resumes) has **not** been labelled by a human reviewer; blind generalization is therefore **UNVERIFIED**.
- **PDF parsing scope:** Digital PDFs only; scanned image PDFs lack OCR (by SPEC non-goal) and rely on low parse confidence triggering `Abstain`.

### 7.3 Verified Code Bugs & Architectural Gaps
1. **Live worker bypasses XGBoost, dense similarity, Orchestrator, and Self-RAG critique** (`backend/app/worker/tasks.py`):
   - Instantiates `WeightedBaselineScorer` instead of loading `MonotonicXGBoostScorer` (`backend/app/data/scoring_xgb.json`).
   - Calls `get_worker_embedder()` to load MiniLM ONNX into RAM, then calls `extract_candidate_features(...)` **without** `dense_similarity_score` (so `dense_similarity` is flagged missing and filled with `0.5`).
   - `generate_on_demand_llm_text()` does not call `AgentOrchestrator` or `run_critique_and_refine()`, does not check `compute_evidence_hash()` before regenerating, does not pass `blind_mode` PII redaction, and unconditionally sets `explanation_type = "llm"` and `llm_generated = True` even when `FallbackLLMProvider` returns deterministic templates.
2. **Tier naming & rule contradictions** (`backend/app/core/tiers.py`, `backend/app/api/v1/evaluations.py`, `scripts/seed_demo_workspace.py`):
   - `tiers.py` emits `"Strong Fit" | "Interview" | "Hold" | "Reject" | "Abstain"`, whereas `evaluations.py` (`what_if_analysis`, `get_pipeline_analytics`) and `seed_demo_workspace.py` use `"FastTrack" | "Review" | "Hold" | "Reject"`. Live `"Strong Fit"` evaluations are excluded from `agreement_count` in analytics.
   - `tiers.py` lines 118–126 allow `Strong Fit` with 1 missing must-have if `must_cov >= 0.75` (`v1.0.3`), contradicting `docs/SPEC.md` and `tiers.py`'s own docstring (lines 5 & 12).
3. **Seed script score scale mismatch** (`scripts/seed_demo_workspace.py`):
   - Seeds `total_score` on a **0–100 scale** (e.g., `93.4`), whereas `scoring.py` and `worker/tasks.py` use **0.0–1.0**. `evaluations.py` formats `f"{ev.total_score:.0%}"`, producing distorted percentages (e.g., `9340%`) for seeded rejects if hit.
4. **User settings are non-persistent & worker-local** (`backend/app/api/v1/auth.py`):
   - `_USER_SETTINGS` is an in-memory dict lost on restart and unshared across the 2 Uvicorn workers launched by `docker-entrypoint.sh`.
5. **Email sending is simulated only** (`backend/app/api/v1/evaluations.py:send_approved_email`):
   - Marks `email.status = "sent"` and writes an audit row without sending via SMTP/email provider even if `EMAIL_DRY_RUN=false`.
6. **Frontend stubs & unwired features:**
   - `EmailCenterScreen.tsx` operates solely on `INITIAL_EMAILS` from `mockData.ts` and never calls backend email APIs.
   - `CandidateDossierScreen.tsx` What-If simulator uses hardcoded `+5`/`+2` math instead of `POST /api/v1/evaluations/{id}/what-if`.
   - `SettingsScreen.tsx` includes an ATS Outbound Webhook URL field with no backend endpoint or DB persistence (webhooks are not in `docs/SPEC.md`).
   - Deleted/unwired SPEC screens: Copilot UI, Compare 2–3, Post-interview Scorecard, Reports/Analytics charts, CSV/PDF export buttons, MCP token generation UI.
7. **Feature extractor inconsistencies** (`backend/app/core/features.py`):
   - `infer_seniority_level` maps `0=Entry, 1=Junior, 2=Mid, 3=Senior, 4=Staff/Director`, differing from `experience_extractor.py`'s `SENIORITY_LEVELS` (`0=entry/junior/associate/intern/trainee, 1=mid/specialist, 2=senior/sr, 3=staff/lead, 4=principal/director/head/chief/vp`).
   - `skill_recency` uses bare substring check (`if s in exp_text_lower`), prone to false positives on short tokens (`go`, `r`, `c`).
8. **Security & config discrepancies:**
   - `backend/app/config.py` has a hardcoded dev default for `JWT_SECRET_KEY` with no startup guard rejecting it when `ENVIRONMENT=production`.
   - `docker-compose.yml`, `.github/workflows/ci.yml`, and `scripts/seed_demo_workspace.py` still contain fallback defaults for `DEMO_EMAIL`/`DEMO_PASSWORD` and a hardcoded `api_key` in the seed script — contradicting `docs/SECURITY.md`.
   - `docs/SECURITY.md` states 15 MB upload limit, while `backend/app/config.py` defaults to `MAX_UPLOAD_FILE_SIZE_MB=10` (enforced by `resumes.py`).
   - `backend/app/main.py` CSP header `default-src 'self'` blocks Google Fonts loaded in `frontend/index.html` (seen as console errors in Playwright).
   - Historical demo credentials remain in immutable git commits `e289a1a`, `2832f75`, `1aab793` (documented in `docs/SECURITY.md`).
9. **Entrypoint swallows migration errors** (`docker-entrypoint.sh`):
   - `alembic upgrade head || echo ...` masks real migration failures and continues startup (`init_db()` then runs `Base.metadata.create_all`).
10. **Docs & README drift:**
    - `docs/FINAL_REPORT.md` is frozen at `v1.0.2` (`6ad6066`) and misstates Holdout v2 as unlabelled in the `v1.0.1` entry of `PROJECT_EXPLAINED.md`.
    - `README.md` badge shows `Coverage-88%` (rounded from 87.72%), claims React 19 / FastAPI 0.115+ — exact versions in lockfiles should be cross-checked (**UNVERIFIED** here).
    - `docs/DEPLOY_STEPS.md` lists stale bundle sizes (`701 KB JS / 57 KB CSS` vs latest build ~`402 KB JS / 68 KB CSS`).
    - Early sections of `docs/PROJECT_EXPLAINED.md` still contain retracted/superseded figures (e.g., `100% Hit@5`, `0.8456 MRR`, `164.2 MB`, `2.20 s`, `≥91.7%` taxonomy floor, `admin@recruitlens.local`).
    - `make_report.py` runs `docs/eval_benchmark_200.json` / `docs/pytest_results.xml` / `docs/coverage.json` checks, but fails to load OpenAPI routes if run with system `python3` instead of `backend/.venv/bin/python`.
    - `npm audit` dev-only advisories (`vite`/`vitest`/`tinypool`) accepted in `docs/SECURITY.md`; live current audit status is **UNVERIFIED**.
    - `.agents/OPEN_ITEMS.md` still has unchecked boxes even for items later resolved in `FINISH_PLAN.md` (stale checklist).

---

## 8. Deployment Migration Status (Step by Step)

### Step 1: Database Schema Migrations (Alembic)
| Step | Revision / Artifact | Status | Details |
| :--- | :--- | :--- | :--- |
| 1.1 | `eab4a0bfbd5a_per_user_schema.py` | **Done** (SQLite + local Postgres tested per docs) | Creates per-user scoped schema (`users`, `audit_logs`, `background_tasks`, `jobs`, `resumes`, `evaluations`, `decision_records`, `interview_feedback_records`, `email_records`, `evidence_chunks`, `refresh_tokens`). |
| 1.2 | `f1c7d2e8b4a0_add_api_key_and_monitoring.py` | **Done** (SQLite + Docker Postgres) | Adds `users.api_key` (unique index), `mcp_confirmation_tokens`, `eval_runs`, `model_versions` with idempotent table/column checks. |
| 1.3 | Fix `docker-entrypoint.sh` failure masking | **Not started** | Remove `\|\| echo ...` on `alembic upgrade head` once verified clean on empty Supabase Postgres. |
| 1.4 | Persist `_USER_SETTINGS` in DB migration | **Not started** | Needs a new Alembic revision moving blind mode, dark mode, export prefs out of memory. |

### Step 2: Containerization & Local Production
- **Done (verified in session history prior to restart):** `Dockerfile` builds Node 20 frontend + `uv` Python 3.11 backend + non-root runtime (`appuser`, UID 10001). `docker-compose.yml` brings up `recruit-lens-db` (`postgres:16-alpine`) and `recruit-lens-app` on port `8000` with persistent volumes `pgdata` and `appdata`. `/ready` returned `{"status":"ready","database":"connected","storage":"local","version":"0.1.0"}` during the `v1.0.5` rebuild.
- **Current live container status:** **UNVERIFIED** (not re-probed after server restart).

### Step 3: Cloud Hosting Migration (`docs/DEPLOY_STEPS.md`)
| Target | Role | Status | Blocker / Notes |
| :--- | :--- | :--- | :--- |
| **Supabase (PostgreSQL + Storage)** | Managed DB + PDF store | **UNVERIFIED / Not deployed** | Connection string & storage client coded; `test_postgres_connection.py` & `test_supabase.py` exist. No verified production Supabase project URL in repo. |
| **Hugging Face Spaces (Docker)** | Primary free-tier host candidate | **Blocked / Not deployed** | Per `docs/DEPLOY_STEPS.md`, HF Docker Spaces may require a credit card on file even on free tier (2 vCPU, 16 GB RAM, 48h sleep). |
| **Render Web Service (Docker)** | Fallback backend host | **UNVERIFIED / Not deployed** | 0.1 CPU, 512 MB RAM, 15m sleep / ~50 s cold start. `docker-compose`/app RSS stays ~286–349 MB in benchmark, but 2 Uvicorn workers (`WORKERS=2`) in `docker-entrypoint.sh` could exceed 512 MB RAM — set `WORKERS=1` on Render free tier! |
| **Cloudflare Pages / Vercel** | Static frontend | **UNVERIFIED / Not deployed** | Build `frontend/dist` with `VITE_API_URL` pointing to backend URL; lock backend `CORS_ORIGINS` to frontend origin. |

---

## 9. Setup and Run Instructions

### Prerequisites
- Python 3.11 + [uv](https://docs.astral.sh/uv/)
- Node.js 20+ + `npm`
- Docker + Docker Compose (optional, for containerized run)
- Local `data/` corpus (not in git) only if reproducing offline evaluation scripts

### Environment Variable Names Only (No Keys or Secrets)
**From `.env.example`:**
`ENVIRONMENT`, `DEBUG`, `APP_HOST`, `APP_PORT`, `CORS_ORIGINS`, `DATA_DIR`, `DATABASE_URL`, `GROQ_API_KEY`, `GROQ_MODEL`, `OLLAMA_BASE_URL`, `LOG_LEVEL`, `LOG_FORMAT`, `MAX_BATCH_RESUMES`, `MAX_UPLOAD_FILE_SIZE_MB`

**Additional variables defined in `backend/app/config.py`:**
`DATA_DIR_NAME`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `GROQ_FALLBACK_MODEL`, `OLLAMA_MODEL`, `LLM_CACHE_ENABLED`, `LLM_MAX_RPM`, `LLM_MAX_TPM`, `LLM_REQUEST_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `EMBEDDING_MODEL`, `PRIMARY_RETRIEVAL_ENGINE`, `STORAGE_BACKEND`, `SUPABASE_URL`, `SUPABASE_KEY`, `SUPABASE_STORAGE_BUCKET`, `SUPABASE_DATABASE_URL`, `DEMO_MODE`, `DEMO_EMAIL`, `DEMO_PASSWORD`, `LOGIN_MAX_FAILED_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`, `EMAIL_DRY_RUN`, `DAILY_EMAIL_CAP`, `DAILY_TOKEN_BUDGET`

**Container / runtime variables (`docker-compose.yml`, `docker-entrypoint.sh`):**
`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `PORT`, `WORKERS`

**Frontend / E2E variables (`docs/DEPLOY_STEPS.md`, `frontend/playwright.config.ts`):**
`VITE_API_URL`, `PLAYWRIGHT_BASE_URL`

*(Note: `.env.example` lists `DATA_DIR`, whereas `backend/app/config.py` reads `DATA_DIR_NAME`; also `GROQ_MODEL` differs between `.env.example` and `config.py`. Reconcile both before production deployment.)*

### Option A: Docker Compose
```bash
git clone https://github.com/mhd-sajad/Recruit-Lens.git
cd Recruit-Lens
# Create .env from .env.example and set required production variables (JWT_SECRET_KEY, DEMO_*, optional GROQ_API_KEY)
docker compose up -d --build
# Seed runs automatically in docker-entrypoint.sh; manual run:
docker compose exec app python /app/scripts/seed_demo_workspace.py
# App serves API + built frontend on http://localhost:8000 (probes: /health, /ready, /metrics)
```

### Option B: Local Development
```bash
# Backend (port 8000)
cd backend
uv sync --all-extras
uv run alembic upgrade head
uv run python ../scripts/seed_demo_workspace.py
uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --reload

# Frontend (port 5173, proxies /api to backend)
cd ../frontend
npm ci
npm run dev
```

### Verification Commands
```bash
# Full check script
./scripts/run_checks.sh

# Playwright E2E against running app on port 8000
cd frontend
PLAYWRIGHT_BASE_URL="http://localhost:8000" npx playwright test
```

---

## 10. Recommended Next Steps (Prioritized)

1. **Fix live scoring & RAG integrity gaps (highest priority):**
   - Wire `MonotonicXGBoostScorer` (with `WeightedBaselineScorer` fallback) and pass `dense_similarity_score` from `retrieval.py` into `extract_candidate_features()` inside `backend/app/worker/tasks.py`.
   - Route `generate_on_demand_llm_text()` through `AgentOrchestrator` + `run_critique_and_refine()`, enforce `evidence_hash` caching, pass `blind_mode`, and set `explanation_type = "template"` (and `llm_generated = False`) whenever fallback templates are returned.
   - Add a SQLAlchemy-backed `AgentExecutionRepository` implementation for resumable multi-agent runs.
2. **Unify tier names, score scales, and SPEC rules:**
   - Standardize on one canonical tier enum (`Strong Fit`, `Interview`, `Hold`, `Reject`, `Abstain`) across `tiers.py`, `evaluations.py` (`what-if`, `analytics`), `seed_demo_workspace.py`, and frontend `transformers.ts`.
   - Fix `seed_demo_workspace.py` scores from `0–100` to `0.0–1.0`.
   - Decide whether `Strong Fit` requires 100% must-haves (`docs/SPEC.md`) or allows 1 missing at ≥75% coverage (`v1.0.3`), then update the code/docstring/`SPEC.md` to match.
3. **Eliminate security & runtime hazards before cloud deploy:**
   - Fail startup if `ENVIRONMENT == "production"` and `JWT_SECRET_KEY` is still the dev default; remove fallback `DEMO_PASSWORD` / hardcoded `api_key` defaults from `docker-compose.yml`, `seed_demo_workspace.py`, and `ci.yml`.
   - Persist `_USER_SETTINGS` in PostgreSQL/SQLite (new Alembic migration) instead of an in-memory dict.
   - Remove `|| echo ...` error swallowing from `docker-entrypoint.sh`; set `WORKERS=1` on 512 MB RAM hosts (e.g., Render free tier).
   - Fix CSP header in `backend/app/main.py` (either self-host fonts or add Google Fonts to `style-src`/`font-src`).
   - Pass `GROQ_API_KEY` and `JWT_SECRET_KEY` explicitly in `docker-compose.yml` (via env interpolation).
   - Reconcile `.env.example` (`DATA_DIR` vs `DATA_DIR_NAME`, `GROQ_MODEL`) and `docs/SECURITY.md` upload limit (10 vs 15 MB).
4. **Wire remaining frontend stubs / restore missing SPEC screens:**
   - Wire `EmailCenterScreen.tsx` to real email CRUD/approve/send endpoints (and add real SMTP/Resend transport if live email dispatch is needed).
   - Wire `CandidateDossierScreen.tsx` What-If panel to `POST /api/v1/evaluations/{id}/what-if` (using `core/simulator.py`).
   - Remove the stub ATS Webhook URL field from `SettingsScreen.tsx` (not in `SPEC.md`).
   - Decide whether to restore removed SPEC screens (Copilot Q&A, Compare 2–3, Post-interview Scorecard, Reports/Analytics, CSV/PDF export buttons, MCP token UI) or formally descope them in `docs/SPEC.md`.
5. **Resolve parser & feature extractor issues:**
   - Fix the 6 duplicate entries on `data/parser_holdout_30_fresh_v2.csv`, align `features.py` seniority ranks with `experience_extractor.py`, and switch `skill_recency` to word-boundary regex matching.
   - Have a human reviewer label untouched Holdout v3 (`data/parser_holdout_30_fresh_v3.csv`) for an unbiased final parser benchmark.
   - Clarify the external reference to "Scoring Agent Commit 9" so it can be tracked or closed.
6. **Deploy to cloud & refresh audit docs:**
   - Complete Supabase DB + Storage setup, run `alembic upgrade head` against production Postgres, deploy backend (Render or HF Spaces) and frontend (Cloudflare Pages / Vercel), and verify `/ready`, CORS, login, upload, and E2E against live URLs.
   - Re-run `scripts/generate_final_report.py` and `docs/ci_runs.json` sync so `docs/FINAL_REPORT.md` matches the latest release tag instead of `v1.0.2`.
