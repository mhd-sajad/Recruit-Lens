# Security

## What protects the data

| Risk | Protection | Where |
| --- | --- | --- |
| Someone else's data | Every query is limited to the signed-in account. Changing things needs the recruiter or admin role | `app/auth/dependencies.py`, `app/api/v1` |
| Stolen passwords | Argon2id hashes. An account locks for 15 minutes after 5 wrong passwords | `app/auth/security.py`, `app/api/v1/auth.py` |
| Stolen sessions | Access lasts 60 minutes. A renewal token works once, and using it again ends all sessions of that login. Changing a password ends other sessions | `app/api/v1/auth.py` |
| Guessable setup | No default account and no sign-up page. Production refuses to start without its own `JWT_SECRET_KEY` | `app/config.py`, `scripts/create_user.py` |
| Database injection | All queries go through SQLAlchemy with parameters | `app/db` |
| Scripts in the page | A content policy that only allows the app's own files | `app/main.py` |
| Bad files | PDF and Word only, checked by content, 10 MB each, 200 at a time | `app/api/v1/resumes.py` |
| Formulas in exports | Cells that start with a formula sign are made harmless | `app/api/v1/exports.py` |
| Instructions hidden in a resume | They are removed before a model sees the text. The model cannot take actions or give scores, and its sentences are checked against the resume | `app/llm/guardrails.py`, `app/llm/writer.py` |
| Personal data leaving the computer | Text is written locally by default. Names and contact details are removed before any model call | `app/llm/provider.py`, `app/llm/writer.py` |
| Wrong email sent | Approval belongs to the exact text. Changing it needs a new approval. A daily limit applies | `app/api/v1/emails.py` |
| Secrets in git | Gitleaks runs before each commit and in CI | `.pre-commit-config.yaml` |

## What you still have to do

- Docker opens the app on this computer only. To reach it from others, put it behind a server with HTTPS.
- Backups and the data folder hold resumes and are not encrypted. Keep them on an encrypted disk.
- Set `RETENTION_DAYS`, and delete old backups too.

## Known limits

- Blind review and the removal of names use rules. An unusual name lower down in a resume can be missed.
- The activity log can be changed by someone with access to the database.

## The old default password

A default password was in the source, the documents and a screenshot until December 2026, first in commit
`e289a1a`. It is gone from the current files but stays readable in git history. Treat it as public. If an
account still uses it, set a new one:

```bash
cd backend && uv run python ../scripts/create_user.py --email you@example.com --reset-password
```
