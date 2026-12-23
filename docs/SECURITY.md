# Recruit Lens Security Architecture and OWASP Audit

This document outlines the security controls, threat mitigations, and accepted risks for the Recruit Lens recruiter platform.

---

## 1. Threat Model & Security Controls

| Vulnerability Category | OWASP Ref | Defense Mechanism Implemented | Enforcement Location |
| :--- | :--- | :--- | :--- |
| **Broken Access Control** | A01:2021 | Strict tenant isolation via `UserScopedMixin` (`user_id == current_user.id`). Foreign key constraints with cascade deletes. Role-based access control (`require_role`). | `app/auth/dependencies.py`, all routers |
| **Cryptographic Failures** | A02:2021 | Passwords hashed using Argon2id (`argon2-cffi`). JWT tokens signed with HMAC-SHA256 and rotated with reuse/theft detection. TLS 1.3 enforced in production. | `app/auth/security.py`, `app/api/v1/auth.py` |
| **Injection (SQL & Code)** | A03:2021 | Exclusively parameterized queries via SQLAlchemy 2.0 ORM. Zero string concatenation in database statements. | `app/db/models.py`, `app/db/session.py` |
| **Prompt Injection** | LLM:01 | Multi-layer defense: Regex sanitizer (`detect_and_neutralize_injections`), strict XML boundaries (`<evidence_chunk>`), Self-RAG grounding critic with blocking threshold. | `app/llm/guardrails.py`, `app/llm/critique.py` |
| **Insecure Design (Bias/PII)**| A04:2021 | Blind Evaluation Mode: automatic regex redaction of candidate names, emails, phone numbers, postal addresses, dates of birth, and universities before LLM prompt submission. | `app/llm/guardrails.py` |
| **Security Misconfiguration** | A05:2021 | Strict HTTP response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Strict-Transport-Security`, `CSP`). Gitleaks secret scanning across full git history. | `app/main.py`, `.pre-commit-config.yaml`, CI |
| **Vulnerable & Outdated Components**| A06:2021 | Continuous vulnerability scanning: `pip-audit` for Python dependencies (0 vulnerabilities), `npm audit` for frontend. | `pip-audit`, GitHub Actions CI |
| **Identification & Auth Failures** | A07:2021 | Token bucket rate limiting, daily LLM token caps (`DAILY_TOKEN_BUDGET`), short-lived access tokens (15m) + refresh tokens (7d). | `app/config.py`, `app/api/v1/auth.py` |
| **Software & Data Integrity** | A08:2021 | Magic byte verification on file upload (`%PDF`), 15MB file size limit, formula-injection sanitization on CSV export (`sanitize_csv_cell`). | `app/api/v1/resumes.py`, `app/api/v1/evaluations.py` |
| **Security Logging & Monitoring** | A09:2021 | Immutable `AuditLog` table capturing every state change, decision, and export. Zero PII in application log output. Structured JSON logging with trace `request_id`. | `app/logging.py`, `app/db/models.py` |
| **Server-Side Request Forgery** | A10:2021 | Direct file upload used; external network requests strictly bounded to validated HTTPS endpoints (Groq API, Supabase) with private subnet IP blocking. | `app/core/security.py` |

---

## 2. Dependency Audit Results

### Python Backend (`pip-audit`)
- **Status:** PASS (0 vulnerabilities found)
- **Tool:** `pip-audit 2.10.1` against PyPI Advisory Database.

### Frontend (`npm audit`)
- **Status:** PASS (0 production runtime vulnerabilities)
- **Accepted Dev Risks:**
  - `vite` / `vitest` / `tinypool` dev server advisories: These dependencies are solely utilized during local development and testing (`npm test`, `npm run dev`) and are not present in the production static build bundle. Static production assets are compiled to vanilla JS/HTML/CSS in `frontend/dist/`.

---

---

## 4. Git History Audit for Demo Credentials (Item F Remediation)

An audit of the repository commit history using `git log -S` identified the exact commits where demo credentials were used:
- `e289a1a` (tag: `v0.7.0`): Initial recruiter portal commit.
- `2832f75` (tag: `v1.0.0`): Phase 3 release commit.
- `1aab793`: Live job creation and UI alignment commit.

### Current position (December 2026)
- An earlier default password was still in the source, the docs and a login screenshot until December 2026. It is removed from the current files, but it stays readable in git history. Treat it as public, and never use it for an account.
- There is no default account. `scripts/create_user.py` creates accounts and asks for the password.
- Production refuses to start without its own `JWT_SECRET_KEY`.
- Pushed history and release tags are not rewritten.
