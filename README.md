<div align="center">

# Recruit Lens

### Explainable, Evidence-Grounded AI Candidate Screening Platform

[![CI Pipeline](https://github.com/mhd-sajad/Recruit-Lens/actions/workflows/ci.yml/badge.svg)](https://github.com/mhd-sajad/Recruit-Lens/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6.svg?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-336791.svg?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Coverage](https://img.shields.io/badge/Coverage-88%25-brightgreen.svg)](docs/coverage.json)
[![Gitleaks Clean](https://img.shields.io/badge/Gitleaks-Zero%20Leaks-success.svg)](docs/SECURITY.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<p align="center">
  <b>No black-box score hallucinations. No prestige bias. Every claim cited to source text.</b><br>
  Recruit Lens splits recruitment AI into mathematical monotonic scoring and evidence-grounded agent synthesis with an audit-backed human-in-the-loop workflow.
</p>

[Product Gallery](#product-screenshots-dark-theme) • [Core Capabilities](#core-capabilities) • [Architecture](#system-architecture) • [Quickstart](#quickstart-guide) • [MCP Server](#official-model-context-protocol-mcp-server) • [Security](#security--governance)

---

</div>

## The Problem & The Recruit Lens Paradigm

Modern generative AI recruiting tools treat large language models as black-box judges. They feed entire candidate resumes into prompt templates, ask the model to rate the candidate from 1 to 100, and generate ungrounded, hallucinated evaluations. This introduces severe algorithmic flaws:

- **Score Hallucination:** Models fabricate match scores based on resume formatting quality, keyword stuffing, or random prompt seed variations.
- **Prestige Bias:** LLMs systematically over-index on elite university brands and big-tech employer logos rather than verified skill mastery.
- **Ungrounded Verdicts:** Rejection and recommendation rationales cannot be verified against the applicant's real experience.

### The Dual-Boundary Solution

Recruit Lens enforces two non-negotiable architectural boundaries:

```
┌────────────────────────────────────────────────────────────────────────┐
│ 1. MATHEMATICAL SCORING ENGINE (Deterministic & Monotonic)             │
│    - Fast layout-aware PDF extraction with magic-byte validation       │
│    - 12-feature monotonic XGBoost model trained on verified skills     │
│    - Strict exclusion of employer names to eradicate prestige bias     │
│    - LLMs are NEVER permitted to compute scores or assign fit tiers    │
└────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 2. EVIDENCE-GROUNDED AGENT SYNTHESIS (Self-RAG Grounded)               │
│    - Hybrid BM25 lexical + ONNX MiniLM dense vector retrieval          │
│    - Every generated sentence MUST cite exact resume chunks [c_01]     │
│    - Multi-turn adversarial Grounding Critic (0.0% False Acceptance)   │
│    - Human confirmation required for any stage-advancing decision      │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Product Screenshots (Dark Theme)

| 1. Secure Recruiter Login | 2. Requisitions Command Center |
| :---: | :---: |
| | ![Requisitions Screen](docs/screenshots/02_requisitions_screen.png) |
| **3. Ranked Candidates Table** | **4. Evidence-Grounded Candidate Dossier** |
| ![Ranked Table](docs/screenshots/03_candidates_table.png) | ![Candidate Dossier](docs/screenshots/04_candidate_dossier.png) |
| **5. Hiring Pipeline Kanban Board** | **6. Recruiter Settings & Blind Review Mode** |
| ![Pipeline Board](docs/screenshots/05_pipeline_board.png) | ![Settings Screen](docs/screenshots/06_settings_screen.png) |

---

## Core Capabilities

- **Explainable Monotonic Scoring:** 12 transparent features (must-have coverage, nice-to-have coverage, verified career tenure, education alignment, semantic cosine relevance). Scoring is monotonic: acquiring a required skill can never lower a candidate's score.
- **Evidence-Backed Dossiers:** Every claim in candidate summaries, interview questions, and outreach emails carries interactive citation pills linking directly to the applicant's verified text chunks.
- **Blind Review Anonymization:** One-click blind mode redacts candidate names, personal emails, phone numbers, residential addresses, graduation institutions, and file names across all API responses and UI views.
- **What-If Sensitivity Simulator:** Recruiter sandbox to simulate candidate score shifts under counterfactual scenarios (e.g., adding 2 years of Kubernetes experience or weighting Python higher).
- **Adversarial Prompt Injection Defense:** Multi-layer defense neutralizing indirect prompt injections (English, multilingual, role-spoofing, JSON-schema hijacking) concealed within submitted PDF documents.
- **Job-Scoped Immutable Audit Trail:** Cryptographic SHA-256 state tracking for every score calculation, human decision override, and webhook dispatch.

---

## System Architecture

```mermaid
flowchart TD
    subgraph Client ["Recruiter Portal (React 19 + Tailwind CSS)"]
        UI1[Requisitions Command Center]
        UI2[Ranked Candidates & Blind Review]
        UI3[Candidate Dossier with Citations]
        UI4[What-If Sensitivity Simulator]
        UI5[Pipeline Kanban & Email Center]
    end

    subgraph Core ["FastAPI Backend Engine (Python 3.11)"]
        direction TB
        A1[Auth & Tenant Isolation] --> A2[PDF Parser & Magic-Byte Gate]
        A2 --> A3[Sequential Chunk Extraction]
        A3 --> A4[Isolated Embedder - MiniLM ONNX]
        A4 --> A5[Hybrid BM25 + Dense Retrieval]
        A5 --> A6[12-Feature Monotonic XGBoost Scorer]
        A6 --> A7[Self-RAG Grounding Critic & Guardrails]
        A7 --> A8[Official Python SDK MCP Server]
    end

    subgraph Data ["Persistent Storage Layer"]
        DB[(PostgreSQL 16 / SQLite)]
        FS[Encrypted Local File Store]
        AUDIT[Immutable Audit Trail]
    end

    Client <-->|REST + SSE + OpenAPI| Core
    Core <-->|SQLAlchemy 2.0 Async| Data
```

---

## Quickstart Guide

### Option A: Docker Compose (Recommended for Production)

Run the containerized stack (PostgreSQL 16 + FastAPI Backend + Production Frontend Assets) with a single command:

```bash
# 1. Clone the repository
git clone https://github.com/mhd-sajad/Recruit-Lens.git
cd Recruit-Lens

# 2. Generate the two secrets Docker needs (kept in .env, which git ignores)
scripts/setup_docker.sh

# 3. Start PostgreSQL and the application
docker compose up -d --build

# 4. Create the first admin (asks for a password)
docker compose exec app python /app/scripts/create_user.py --email you@example.com --role admin

# 5. Open http://localhost:8000
```

There is no default account and no public sign-up. To try the app with made-up data, run
`docker compose exec app python /app/scripts/seed_demo_workspace.py --email you@example.com`.

### Option B: Local Development Setup

**Prerequisites:** Python 3.11 with [uv](https://docs.astral.sh/uv/) and Node.js v20+.

```bash
# 1. Setup and start the Backend engine
cd backend
uv sync --all-extras
uv run python ../scripts/create_user.py --email you@example.com --role admin

# Start development API server
uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --reload

# 2. In a separate terminal, start the Frontend Vite server
cd ../frontend
npm install
npm run dev
# Open http://localhost:5173
```

---

## Official Model Context Protocol (MCP) Server

Recruit Lens provides a native, specification-compliant MCP server (`backend/app/mcp/server.py`) powered by the official Python SDK. This enables AI assistants (such as Claude Desktop or custom agents) to inspect recruiting workflows safely:

- **Read-Only Tools:** `list_jobs`, `search_candidates`, `get_candidate_report`, `draft_email`.
- **Human-Gated Decision Tool:** `make_decision` advances a candidate's pipeline stage. To prevent autonomous agents from making unreviewed hiring decisions, this action **strictly requires** a single-use confirmation token (`McpConfirmationToken`) generated from the Web UI by a human recruiter.

---

## Security & Governance

- **Zero Secrets in Repository:** Pre-commit and CI automated with Gitleaks scanning.
- **Tenant Data Isolation:** Multi-tenant database design enforcing user-scoped queries across all requisitions, candidates, evaluations, and audit logs.
- **Formula Injection Mitigation:** CSV exports automatically sanitize spreadsheet formula triggers (`=`, `+`, `-`, `@`).
- **Strict File Upload Constraints:** 15 MB payload limit with PDF magic-byte validation (`%PDF-`) and malformed structure rejection.
- **No PII Logging:** Request IDs are logged with structured JSON metadata; candidate names, emails, and resume bodies are excluded from application logs.

---

## Limitations & Project Boundaries

1. **Human Decision-Making:** Recruit Lens does not automate hiring or rejection decisions; it provides mathematically ranked evidence to assist human hiring managers.
2. **Document Types:** Optimized for digital PDF resumes with embedded text streams. Low-quality bitmap scans require external OCR preprocessing.
3. **Language Scope:** Extractor rules, skill taxonomies, and LLM templates are optimized for English-language technical roles.
4. **Offline Resilience:** If third-party LLM providers are unavailable or rate-limited, Recruit Lens automatically falls back to deterministic rule-based templates with chunk citations.

---

## License & Attributions

- **Software License:** [MIT License](LICENSE)
- **Taxonomy Attribution:** This product incorporates skill, technology, and occupation taxonomies derived from **O\*NET 28.0**, sponsored by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), used under the [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) license.
