# Recruit Lens

Checks resumes against a job, shows the exact sentence behind every result, and leaves the decision to a
person. It runs on your own computer and costs nothing to use.

[![CI](https://github.com/mhd-sajad/Recruit-Lens/actions/workflows/ci.yml/badge.svg)](https://github.com/mhd-sajad/Recruit-Lens/actions/workflows/ci.yml)

![A candidate's checklist](docs/screenshots/candidate.png)

## What it does

1. **Reads the job.** You paste the description, it lists the skills, years and education it asks for, and
   you correct the list. Your list is what counts.
2. **Checks each resume.** Every requirement is met, partly met, not found or unclear, with a quote from the
   resume. The points add up to the score. No language model is involved in this step.
3. **Helps you decide.** Compare two or three people, try other weights, ask a question about one resume,
   take questions into the interview, and move people through the pipeline with a written reason.
4. **Writes drafts.** Summaries, questions and answers come from passages of that one resume, and a sentence
   that does not match its passage is dropped. Emails are drafts until a person approves and sends them.

Blind review hides names, contact details and colleges on the server. Erasing a candidate removes the file
and everything made from it, and old resumes can be erased automatically.

| | |
| :---: | :---: |
| ![Candidates](docs/screenshots/candidates.png) | ![Compare](docs/screenshots/compare.png) |
| ![Pipeline](docs/screenshots/pipeline.png) | ![Emails](docs/screenshots/emails.png) |

## Start it with Docker

```bash
git clone https://github.com/mhd-sajad/Recruit-Lens.git
cd Recruit-Lens
scripts/setup_docker.sh          # makes the two secrets, kept in .env
docker compose up -d --build     # database, app and worker
docker compose exec app python /app/scripts/create_user.py --email you@example.com --role admin
```

Open http://localhost:8000. There is no default account and no public sign-up; an admin adds people under
Settings. To look around with made-up data, run
`docker compose exec app python /app/scripts/seed_demo_workspace.py --email you@example.com`.

**Day to day**

| To | Run in the project folder |
| --- | --- |
| Stop it, and start it again | `docker compose stop` and `docker compose up -d` |
| Set a new password | `docker compose exec app python /app/scripts/create_user.py --email you@example.com --reset-password` |
| Get a newer version | make a [backup](docs/BACKUP.md), then `git pull` and `docker compose up -d --build` |
| See what went wrong | `docker compose logs --tail 50 app worker` |

The app starts by itself with Docker. Coming from a version before December 2026? Follow the
[database password step](docs/DEPLOY_STEPS.md) once. If the build cannot find `registry-1.docker.io`, run
`sudo systemctl restart docker` and build again.

## Start it for development

You need Python 3.13 with [uv](https://docs.astral.sh/uv/) and Node.js 24.

```bash
cd backend
uv sync --all-extras
uv run python ../scripts/create_user.py --email you@example.com --role admin
uv run uvicorn app.main:app --reload
```

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

`scripts/run_checks.sh` runs the same checks as CI. The browser tests need a running app and an account
in `E2E_EMAIL` and `E2E_PASSWORD`.

## Settings

Copy `.env.example` to `.env`. The ones people ask about:

| Setting | Meaning |
| --- | --- |
| `LLM_PROVIDER` | `ollama` (default) writes text on your computer. `groq` sends resume passages without names to Groq, and needs `GROQ_API_KEY`. `off` uses the built-in templates. |
| `SMTP_HOST`, `SMTP_FROM` | Your own mail server. Until both are set, emails can be written and copied but not sent. |
| `RETENTION_DAYS` | Erase candidates this many days after upload. 0 is off. |

For AI text on your computer, install [Ollama](https://ollama.com) and run `ollama pull llama3.2:3b`. With
Docker on Linux, Ollama must also listen for the containers: see [Deployment](docs/DEPLOY_STEPS.md). Without it
the app works the same, with template text that is labelled as such.

## How it is built

```mermaid
flowchart LR
    B[Browser: React] -->|/api/v1| A[App: FastAPI]
    A --> D[(PostgreSQL or SQLite)]
    A --> F[Resume files]
    W[Worker] --> D
    W --> F
    A -. on request .-> L[Ollama or Groq]
```

A resume is cut into passages. Search inside that one resume combines keywords (BM25) with meaning (a small
model that runs on the processor). The checklist uses fixed rules, a list of about 8,900 skills and that
search. Work waits in the database, so a restart loses nothing.

## What it cannot do

- It reads English resumes in PDF or Word (`.docx`). Scans are reported, not read.
- It only sees what the resume says. A low score is a reason to ask, not a verdict.
- Its order has not been compared with people's judgement yet. `scripts/measure_quality.py` does that once
  about 50 pairs are marked. See [the log](docs/PROJECT_EXPLAINED.md#section-4b-refinement-log-from-december-2026) for what has been measured.
- Each account sees only its own jobs. Teams cannot share a job yet.
- Rules for software that helps with hiring differ by country. Check yours before using it on real applicants.

## Documents

[Project explained](docs/PROJECT_EXPLAINED.md) ·
[Specification](docs/SPEC.md) ·
[Deployment](docs/DEPLOY_STEPS.md) ·
[Backups](docs/BACKUP.md) ·
[Security](docs/SECURITY.md) ·
[Design](docs/design-system.md) ·
[Notice for candidates](docs/CANDIDATE_NOTICE.md)

The skill list uses data from **O\*NET**, sponsored by the U.S. Department of Labor, Employment and Training
Administration, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
